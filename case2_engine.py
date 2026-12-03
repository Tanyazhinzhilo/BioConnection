# BioConnection: собственный Transformer для извлечения названий лекарственных кандидатов
# Адаптация архитектуры из Кейс2(2).ipynb. Модель обучается с нуля на собранном корпусе.

from __future__ import annotations
import json, re, time, math, random
from pathlib import Path
from collections import Counter
from typing import Dict, List, Any
import requests
import numpy as np
import pandas as pd
import xml.etree.ElementTree as ET
import torch
import torch.nn as nn
from external_sources import collect_openfda_labels, collect_openfda_adverse_events, collect_nci_trials, safe_collect
from torch.utils.data import Dataset, DataLoader

SEED = 42
MAX_LEN = 256
MAX_VOCAB = 30000
SPECIAL = ["[PAD]", "[UNK]", "[CLS]", "[SEP]"]
METRIC_PATTERNS = {
    "ORR": r"\b(?:ORR|objective response rate)\b[^.;]{0,120}",
    "PFS": r"\b(?:PFS|progression[- ]free survival)\b[^.;]{0,120}",
    "OS": r"\b(?:OS|overall survival)\b[^.;]{0,120}",
    "DOR": r"\b(?:DOR|duration of response)\b[^.;]{0,120}",
    "CR": r"\b(?:complete response|CR)\b[^.;]{0,120}",
    "PR": r"\b(?:partial response|PR)\b[^.;]{0,120}",
    "SAFETY": r"\b(?:grade\s*[3-5]|serious adverse events|treatment[- ]related adverse events)\b[^.;]{0,120}"
}
BASE_DRUGS = [
    "pembrolizumab", "nivolumab", "ipilimumab", "atezolizumab", "durvalumab",
    "osimertinib", "gefitinib", "erlotinib", "imatinib", "trastuzumab",
    "bevacizumab", "olaparib", "niraparib", "rucaparib", "palbociclib",
    "ribociclib", "abemaciclib", "docetaxel", "paclitaxel", "cisplatin",
    "carboplatin", "doxorubicin", "tamoxifen", "letrozole", "anastrozole",
    "enzalutamide", "abiraterone"
]

# Термины, которые обозначают диагностику, процедуры или медицинские технологии,
# а не лекарственные вещества. Это фильтр качества, а не клиническая классификация.
NON_DRUG_PATTERNS = [
    r"\bcomputed tomography\b", r"\bpositron emission tomography\b", r"\bpet[- ]?ct\b",
    r"\bmagnetic resonance imaging\b", r"\bmri\b", r"\bct scan\b", r"\bultrasound\b",
    r"\bdiagnostic imaging\b", r"\bimaging\b", r"\bbiopsy\b", r"\bsurgery\b",
    r"\bradiotherapy\b", r"\bradiation therapy\b", r"\bexternal beam radiation\b",
    r"\bprostatectomy\b", r"\bchemotherapy administration\b", r"\bplacebo\b",
    r"\bstandard of care\b", r"\busual care\b", r"\bwatchful waiting\b",
    r"\bactive surveillance\b", r"\bquality of life\b", r"\bquestionnaire\b",
]
NON_DRUG_TYPES = {"PROCEDURE", "DEVICE", "DIAGNOSTIC_TEST", "RADIATION", "BEHAVIORAL", "OTHER"}
DRUG_TYPES = {"DRUG", "BIOLOGICAL"}


def is_non_drug_candidate(name: str, intervention_type: str = "") -> bool:
    value = str(name or "").strip()
    if not value:
        return True
    kind = str(intervention_type or "").strip().upper().replace(" ", "_")
    if kind in NON_DRUG_TYPES:
        return True
    if any(re.search(pattern, value, flags=re.I) for pattern in NON_DRUG_PATTERNS):
        return True
    if value.lower() in {"placebo", "other", "no intervention", "standard of care", "usual care"}:
        return True
    return False


def normalize_candidate(name: str) -> str:
    """Сопоставляет название из текста с исходным названием из реестра."""
    return re.sub(r"[^a-zа-яё0-9]+", "", str(name or "").lower())


def tokenize(text: str) -> List[str]:
    return re.findall(r"[A-Za-z]+(?:[-'][A-Za-z]+)*|[А-Яа-яЁё]+|\d+(?:[.,]\d+)?|[^\w\s]", str(text).lower())


def _request(url, params=None, want_json=True, retries=4):
    headers = {"User-Agent": "BioConnection/1.0 (academic research prototype)"}
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, headers=headers, timeout=45)
            r.raise_for_status()
            return r.json() if want_json else r.text
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))


def collect_pubmed(disease: str, start_year: int, end_year: int, limit: int = 500):
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    query = (f'("{disease}"[Title/Abstract]) AND '
             f'("{start_year}/01/01"[Date - Publication] : "{end_year}/12/31"[Date - Publication])')
    result = _request(base + "esearch.fcgi", {"db":"pubmed", "term":query, "retmode":"json", "retmax":0})
    total = int(result.get("esearchresult", {}).get("count", 0))
    ids, records = [], []
    batch = 200
    for offset in range(0, min(total, limit), batch):
        data = _request(base + "esearch.fcgi", {"db":"pubmed", "term":query, "retmode":"json", "retstart":offset, "retmax":min(batch, limit-offset)})
        ids.extend(data.get("esearchresult", {}).get("idlist", []))
    for offset in range(0, len(ids), 100):
        xml_text = _request(base + "efetch.fcgi", {"db":"pubmed", "id":",".join(ids[offset:offset+100]), "rettype":"xml", "retmode":"text"}, want_json=False)
        root = ET.fromstring(xml_text)
        for article in root.findall(".//PubmedArticle"):
            pmid = article.findtext(".//PMID", default="")
            title_node = article.find(".//ArticleTitle")
            title = "".join(title_node.itertext()) if title_node is not None else ""
            abstract = " ".join("".join(x.itertext()) for x in article.findall(".//Abstract/AbstractText"))
            doi = ""
            for ident in article.findall(".//ArticleId"):
                if ident.attrib.get("IdType") == "doi": doi = ident.text or ""
            year = article.findtext(".//PubDate/Year", default="")
            records.append({"source_type":"scientific_article", "source_id":"PMID:"+str(pmid), "pmid":str(pmid), "doi":doi,
                            "title":title, "abstract":abstract, "year":year,
                            "url":"https://pubmed.ncbi.nlm.nih.gov/"+str(pmid)+"/"})
        time.sleep(0.34)
    return records, total


def collect_clinical_trials(disease: str, start_year: int, end_year: int, limit: int = 500):
    url = "https://clinicaltrials.gov/api/v2/studies"
    params = {"query.cond":disease, "format":"json", "pageSize":100, "countTotal":"true",
              "filter.advanced":f"AREA[StudyFirstPostDate]RANGE[{start_year}-01-01,{end_year}-12-31]"}
    records, token = [], None
    while len(records) < limit:
        if token: params["pageToken"] = token
        else: params.pop("pageToken", None)
        data = _request(url, params)
        for study in data.get("studies", []):
            p = study.get("protocolSection", {})
            ident = p.get("identificationModule", {})
            design = p.get("designModule", {})
            arms = p.get("armsInterventionsModule", {}).get("interventions", [])
            conditions = p.get("conditionsModule", {}).get("conditions", [])
            status_module = p.get("statusModule", {})
            eligibility = p.get("eligibilityModule", {})
            outcomes = p.get("outcomesModule", {}).get("primaryOutcomes", [])
            primary_outcomes = [x.get("measure", "") for x in outcomes if x.get("measure")]
            nct = ident.get("nctId", "")
            intervention_details = [{"name": x.get("name", ""), "type": x.get("type", "")}
                                    for x in arms if x.get("name")]
            interventions = [x["name"] for x in intervention_details
                             if not is_non_drug_candidate(x["name"], x.get("type", ""))]
            records.append({"source_type":"clinical_trial", "source_id":nct, "nct_id":nct,
                "title":ident.get("briefTitle", ""), "abstract":" ".join([ident.get("briefTitle", ""), "; ".join(interventions), "; ".join(conditions)]),
                "interventions":interventions, "intervention_details":intervention_details,
                "phase":", ".join(design.get("phases", [])), "conditions":conditions,
                "overall_status":status_module.get("overallStatus", ""),
                "study_first_posted":status_module.get("studyFirstPostDateStruct", {}).get("date", ""),
                "start_date":status_module.get("startDateStruct", {}).get("date", ""),
                "primary_completion_date":status_module.get("primaryCompletionDateStruct", {}).get("date", ""),
                "study_completion_date":status_module.get("completionDateStruct", {}).get("date", ""),
                "eligibility_criteria":eligibility.get("eligibilityCriteria", ""),
                "sex":eligibility.get("sex", ""), "minimum_age":eligibility.get("minimumAge", ""),
                "maximum_age":eligibility.get("maximumAge", ""),
                "healthy_volunteers":eligibility.get("healthyVolunteers", ""),
                "enrollment":design.get("enrollmentInfo", {}).get("count", ""),
                "primary_outcomes":"; ".join(primary_outcomes),
                "has_results":bool(study.get("resultsSection")), "url":"https://clinicaltrials.gov/study/"+str(nct)})
            if len(records) >= limit: break
        token = data.get("nextPageToken")
        if not token: break
    return records


class DrugDataset(Dataset):
    def __init__(self, examples): self.examples = examples
    def __len__(self): return len(self.examples)
    def __getitem__(self, i):
        x,y=self.examples[i]
        return torch.tensor(x,dtype=torch.long), torch.tensor(y,dtype=torch.long)


def _collate(batch, pad_id):
    xs,ys=zip(*batch); n=max(len(x) for x in xs)
    xx=[]; yy=[]; masks=[]
    for x,y in zip(xs,ys):
        k=n-len(x); xx.append(torch.cat([x,torch.full((k,),pad_id)]))
        yy.append(torch.cat([y,torch.full((k,),-100)]))
        masks.append(torch.cat([torch.ones(len(x),dtype=torch.long),torch.zeros(k,dtype=torch.long)]))
    return torch.stack(xx),torch.stack(yy),torch.stack(masks)


class DrugRadarTransformer(nn.Module):
    def __init__(self, vocab_size, pad_id, embedding_dim=128, heads=4, layers=3, max_length=MAX_LEN, dropout=0.15):
        super().__init__(); self.pad_id=pad_id
        self.token_embedding=nn.Embedding(vocab_size,embedding_dim,padding_idx=pad_id)
        self.position_embedding=nn.Embedding(max_length,embedding_dim)
        layer=nn.TransformerEncoderLayer(d_model=embedding_dim,nhead=heads,dim_feedforward=embedding_dim*4,
            dropout=dropout,activation="gelu",batch_first=True,norm_first=True)
        self.encoder=nn.TransformerEncoder(layer,num_layers=layers)
        self.norm=nn.LayerNorm(embedding_dim); self.dropout=nn.Dropout(dropout); self.classifier=nn.Linear(embedding_dim,3)
    def forward(self,input_ids,attention_mask):
        b,n=input_ids.shape
        pos=torch.arange(n,device=input_ids.device).unsqueeze(0).expand(b,n)
        x=self.token_embedding(input_ids)+self.position_embedding(pos)
        x=self.encoder(x,src_key_padding_mask=attention_mask==0)
        return self.classifier(self.dropout(self.norm(x)))


def _drug_spans(tokens, names):
    labels=[0]*len(tokens)
    for drug in names:
        dt=tokenize(drug)
        if not dt: continue
        for i in range(len(tokens)-len(dt)+1):
            if tokens[i:i+len(dt)]==dt:
                labels[i]=1
                for j in range(i+1,i+len(dt)): labels[j]=2
    return labels


def _extract_with_model(text, model, vocab, device):
    """Извлекает цельные BIO-спаны, а не отдельные токены."""
    toks=tokenize(text)[:MAX_LEN-2]
    ids=[vocab["[CLS]"]]+[vocab.get(t,vocab["[UNK]"]) for t in toks]+[vocab["[SEP]"]]
    x=torch.tensor([ids],dtype=torch.long,device=device); mask=torch.ones_like(x)
    model.eval()
    with torch.inference_mode(): pred=model(x,mask).argmax(-1)[0].cpu().tolist()
    labels=pred[1:1+len(toks)]
    spans=[]; current=[]
    for token,label in zip(toks,labels):
        if label==1:
            if current: spans.append(" ".join(current))
            current=[token]
        elif label==2:
            if current: current.append(token)
            else: current=[token]
        else:
            if current: spans.append(" ".join(current)); current=[]
    if current: spans.append(" ".join(current))
    return list(dict.fromkeys(x.strip() for x in spans if x.strip()))


def _make_economics(molecules):
    rows=[]
    currencies={"Россия":"RUB","США":"USD","ЕС":"EUR"}
    for m in molecules:
        for market,currency in currencies.items():
            rows.append({"molecule":m,"market":market,"currency":currency,"annual_patients":np.nan,
                "price_per_patient":np.nan,"market_share":np.nan,"annual_cost":np.nan,
                "development_investment":np.nan,"probability_of_success":np.nan,"discount_rate":0.12,
                "calculation_status":"missing_inputs","missing_inputs":"Не заполнены подтверждённые рыночные и финансовые данные",
                "annual_revenue":np.nan,"annual_profit":np.nan,"NPV_5y":np.nan,"rNPV_5y":np.nan})
    return pd.DataFrame(rows)


def run_analysis(disease: str, start_year: int, end_year: int, sources=None, model_dir="bioconnection_data/model", max_records=500, epochs=5):
    if not disease or start_year>end_year: raise ValueError("Проверьте заболевание и период анализа.")
    sources=sources or ["PubMed","ClinicalTrials.gov"]
    model_dir=Path(model_dir); model_dir.mkdir(parents=True,exist_ok=True)
    device=torch.device("cuda" if torch.cuda.is_available() else "cpu")
    pubmed=[]; trials=[]; extra_records=[]; source_errors=[]; pubmed_total=0
    if "PubMed" in sources: pubmed,pubmed_total=collect_pubmed(disease,start_year,end_year,max_records)
    if "ClinicalTrials.gov" in sources: trials=collect_clinical_trials(disease,start_year,end_year,max_records)
    if "NCI Clinical Trials" in sources:
        rows,err=safe_collect(collect_nci_trials,disease,max_records); extra_records.extend(rows)
        if err: source_errors.append(err)
    if "FDA Drug Labels" in sources:
        rows,err=safe_collect(collect_openfda_labels,disease,min(max_records,100)); extra_records.extend(rows)
        if err: source_errors.append(err)
    if "FDA Adverse Events" in sources:
        faers_terms=sorted(set(BASE_DRUGS+[x for t in trials for x in t.get("interventions",[]) if x]))
        for term in faers_terms[:min(20,max(1,max_records//10))]:
            rows,err=safe_collect(collect_openfda_adverse_events,term,20); extra_records.extend(rows)
            if err: source_errors.append(err)
    all_sources=pubmed+trials+extra_records
    all_trials=trials+[r for r in extra_records if r.get('source_type')=='clinical_trial']
    # Deduplicate using stable identifiers and normalized title.
    seen=set(); unique=[]
    for r in all_sources:
        key=(r.get("pmid") or r.get("nct_id") or re.sub(r"\W+","",r.get("title"," ").lower()))
        if key and key not in seen: seen.add(key); unique.append(r)
    all_sources=unique
    drug_names=set(BASE_DRUGS)
    for t in all_trials:
        for n in t.get("interventions",[]):
            n=str(n).strip()
            if len(n)>=3 and not is_non_drug_candidate(n): drug_names.add(n)
    drug_names=sorted(drug_names,key=len,reverse=True)
    # Transformer обучается на слабой BIO-разметке из подтверждённых названий:
    # сохраняем каноническое написание и не принимаем случайные фрагменты текста.
    allowed_drug_names = {normalize_candidate(name): name for name in drug_names
                          if not is_non_drug_candidate(name)}
    corpus=[(str(r.get("title") or "")+" "+str(r.get("abstract") or "")).strip() for r in all_sources]
    counter=Counter(tok for text in corpus for tok in tokenize(text))
    vocab={t:i for i,t in enumerate(SPECIAL+[w for w,_ in counter.most_common(MAX_VOCAB-len(SPECIAL))])}
    examples=[]
    for r in pubmed:
        txt=str(r.get("abstract") or "")
        if len(txt)<40: continue
        toks=tokenize(txt)[:MAX_LEN-2]
        if not toks: continue
        labs=_drug_spans(toks,drug_names)
        ids=[vocab["[CLS]"]]+[vocab.get(t,vocab["[UNK]"]) for t in toks]+[vocab["[SEP]"]]
        labels=[0]+labs+[0]
        examples.append((ids,labels))
    if len(examples)<5:
        raise RuntimeError(f"Для обучения Transformer найдено только {len(examples)} подходящих аннотаций. Нужно минимум 5; увеличьте период или выберите заболевание с большим корпусом. Поиск PubMed вернул {len(pubmed)} записей, ClinicalTrials.gov — {len(trials)}.")
    random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
    model=DrugRadarTransformer(len(vocab),vocab["[PAD]"]).to(device)
    loader=DataLoader(DrugDataset(examples),batch_size=8,shuffle=True,collate_fn=lambda b:_collate(b,vocab["[PAD]"]))
    opt=torch.optim.AdamW(model.parameters(),lr=2e-4,weight_decay=0.01); loss_fn=nn.CrossEntropyLoss(ignore_index=-100)
    losses=[]
    for ep in range(max(1,int(epochs))):
        model.train(); total=0
        for x,y,mask in loader:
            x,y,mask=x.to(device),y.to(device),mask.to(device); opt.zero_grad()
            logits=model(x,mask); loss=loss_fn(logits.reshape(-1,3),y.reshape(-1)); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.0); opt.step(); total+=float(loss.item())
        losses.append(total/max(len(loader),1))
    model_path=model_dir/"bioconnection_transformer.pt"; vocab_path=model_dir/"vocabulary.json"
    torch.save({"model_state_dict":model.state_dict(),"vocab_size":len(vocab),"pad_id":vocab["[PAD]"],"embedding_dim":128,"heads":4,"layers":3,"max_length":MAX_LEN},model_path)
    vocab_path.write_text(json.dumps(vocab,ensure_ascii=False,indent=2),encoding="utf-8")
    molecule_rows=[]; evidence_rows=[]
    for r in all_sources:
        text=str(r.get("title") or "")+" "+str(r.get("abstract") or "")
        for m in _extract_with_model(text,model,vocab,device):
            # Принимаем только цельное название, которое совпадает с лекарственным
            # кандидатом из слабой разметки/реестра; случайные токены отбрасываются.
            canonical = allowed_drug_names.get(normalize_candidate(m))
            if not canonical or is_non_drug_candidate(canonical):
                continue
            molecule_rows.append({"molecule":canonical,"source_id":r.get("source_id"),"source_type":r.get("source_type"),"title":r.get("title"),"year":r.get("year"),"url":r.get("url"),"extraction_method":"own_transformer"})
        metrics={k:" | ".join(dict.fromkeys(re.findall(p,text,flags=re.I))) for k,p in METRIC_PATTERNS.items()}
        if any(metrics.values()): evidence_rows.append({"source_id":r.get("source_id"),"title":r.get("title"),"source_type":r.get("source_type"),"year":r.get("year"),"url":r.get("url"),**metrics})
    # Add exact intervention names from trial registry as independently sourced candidates.
    for t in all_trials:
        allowed_types = {str(x.get("name", "")): str(x.get("type", "")) for x in t.get("intervention_details", [])}
        for name in t.get("interventions",[]):
            kind = allowed_types.get(name, "")
            if name and not is_non_drug_candidate(name, kind):
                molecule_rows.append({"molecule":name,"source_id":t.get("source_id"),"source_type":"clinical_trial_intervention","title":t.get("title"),"year":"","url":t.get("url"),"intervention_type":kind,"extraction_method":"clinical_trial_registry_name"})
    molecules=pd.DataFrame(molecule_rows)
    if not molecules.empty:
        molecules = molecules[~molecules["molecule"].astype(str).apply(is_non_drug_candidate)].copy()
        molecules = molecules[molecules["molecule"].astype(str).str.len() >= 4].copy()
    if not molecules.empty:
        molecules["normalized"]=molecules["molecule"].astype(str).str.lower().str.strip()
        molecules=molecules.drop_duplicates(["normalized","source_id"])
        counts=molecules.groupby("normalized").agg(molecule=("molecule","first"),number_of_sources=("source_id","nunique")).reset_index(drop=True)
        counts=counts.sort_values("number_of_sources",ascending=False).reset_index(drop=True)
        counts.insert(0,"rank",range(1,len(counts)+1))
        molecules=counts.merge(molecules.drop(columns=["molecule"]),left_on="molecule",right_on="normalized",how="left") if False else molecules
        ranking=counts.rename(columns={"number_of_sources":"source_count"})
        dossiers=counts.copy()
    else:
        ranking=pd.DataFrame(columns=["rank","molecule","source_count"]); dossiers=pd.DataFrame()
    sources_df=pd.DataFrame(all_sources); publications_df=pd.DataFrame(pubmed); trials_df=pd.DataFrame(all_trials)
    # Расширяем досье каждого кандидата клиническим контекстом из реестра.
    if not dossiers.empty and not trials_df.empty:
        enriched=[]
        for _, candidate_row in dossiers.iterrows():
            molecule_name=str(candidate_row.get("molecule", ""))
            linked=trials_df[trials_df["interventions"].apply(
                lambda vals: any(normalize_candidate(v)==normalize_candidate(molecule_name) for v in (vals or []))
            )] if "interventions" in trials_df.columns else pd.DataFrame()
            item=candidate_row.to_dict()
            item["clinical_trial_count"]=len(linked)
            item["clinical_trial_ids"]="; ".join(linked.get("nct_id", pd.Series(dtype=str)).dropna().astype(str).tolist())
            item["clinical_phases"]="; ".join(sorted(set(linked.get("phase", pd.Series(dtype=str)).dropna().astype(str))))
            item["clinical_statuses"]="; ".join(sorted(set(linked.get("overall_status", pd.Series(dtype=str)).dropna().astype(str))))
            item["trial_primary_outcomes"]=" | ".join(linked.get("primary_outcomes", pd.Series(dtype=str)).dropna().astype(str).tolist())
            item["trial_eligibility_criteria"]=" | ".join(linked.get("eligibility_criteria", pd.Series(dtype=str)).dropna().astype(str).tolist())
            item["trial_source_urls"]="; ".join(linked.get("url", pd.Series(dtype=str)).dropna().astype(str).tolist())
            enriched.append(item)
        dossiers=pd.DataFrame(enriched)
    evidence_df=pd.DataFrame(evidence_rows); economics_df=_make_economics(ranking["molecule"].tolist() if not ranking.empty else [])
    summary={"disease":disease,"start_year":start_year,"end_year":end_year,"pubmed_total":pubmed_total,"pubmed_downloaded":len(pubmed),
             "clinical_trials":len(all_trials),"extra_source_records":len(extra_records),"source_errors":source_errors,"unique_sources":len(all_sources),"training_examples":len(examples),"epochs":len(losses),
             "final_loss":losses[-1],"device":str(device),"model_path":str(model_path),"vocab_size":len(vocab),"loss_history":losses}
    # Дополнительные структуры для связки когорт, клинических исследований и продуктовых гипотез.
    from cohort_model import make_cohort_template, make_registration_template, make_product_hypothesis_template, cohort_match_score
    cohort_df = make_cohort_template(disease)
    reg_df = make_registration_template(ranking["molecule"].tolist() if not ranking.empty else [])
    product_df = make_product_hypothesis_template(ranking["molecule"].tolist() if not ranking.empty else [])
    match_rows=[]
    if not trials_df.empty:
        for _, cr in cohort_df.iterrows():
            for _, tr in trials_df.iterrows():
                match_rows.append(cohort_match_score(cr.to_dict(), tr.to_dict()))
    cohort_trial_matches=pd.DataFrame(match_rows)
    # События I/II фаз формируются из дат и статусов ClinicalTrials.gov; регистрация — отдельный подтверждаемый реестр.
    development_events = trials_df[[c for c in ["nct_id","title","phase","overall_status","study_first_posted","start_date","primary_completion_date","study_completion_date","interventions","url"] if c in trials_df.columns]].copy() if not trials_df.empty else pd.DataFrame()
    return {"sources":sources_df,"publications":publications_df,"clinical":trials_df,"molecules":molecules,"ranking":ranking,"source_errors":source_errors,
            "dossiers":dossiers,"evidence":evidence_df,"economics":economics_df,"summary":summary,
            "cohorts":cohort_df,"registration_events":reg_df,"product_hypotheses":product_df,
            "cohort_trial_matches":cohort_trial_matches,"development_events":development_events}
