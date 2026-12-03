"""Дополнительные публичные API BioConnection.
Реализованы openFDA (маркировка и FAERS) и NCI Clinical Trials API.
Реестры без стабильного открытого API не имитируются.
"""
from __future__ import annotations
import requests
UA={"User-Agent":"BioConnection/1.0 academic research prototype"}
def _get(url, params=None):
    r=requests.get(url,params=params,headers=UA,timeout=35); r.raise_for_status(); return r.json()
def collect_openfda_labels(term,limit=100):
    data=_get('https://api.fda.gov/drug/label.json',{'search':f'indications_and_usage:"{term}"','limit':min(limit,100)})
    out=[]
    for i,x in enumerate(data.get('results',[])):
        f=x.get('openfda',{}) or {}; indication=' '.join((x.get('indications_and_usage') or [])[:2])
        generic='; '.join(f.get('generic_name',[])[:5]); brand='; '.join(f.get('brand_name',[])[:5])
        out.append({'source_type':'regulatory_label','source_name':'openFDA Drug Labeling','source_id':'openFDA_LABEL:'+str(x.get('id') or i),'title':'FDA label: '+(generic or brand or 'Drug label'),'abstract':indication,'year':'','url':'https://open.fda.gov/apis/drug/label/','generic_name':generic,'brand_name':brand,'manufacturer':'; '.join(f.get('manufacturer_name',[])[:3]),'source_confidence':'official_regulatory_record'})
    return out
def collect_openfda_adverse_events(term,limit=100):
    data=_get('https://api.fda.gov/drug/event.json',{'search':f'patient.drug.medicinalproduct:"{term}"','limit':min(limit,100),'count':'patient.reaction.reactionmeddrapt.exact'})
    out=[]
    for i,x in enumerate(data.get('results',[])):
        out.append({'source_type':'pharmacovigilance_signal','source_name':'openFDA FAERS','source_id':f'openFDA_FAERS:{term}:{i}','title':f"FAERS reaction count: {x.get('term','')}",'abstract':f"Reported count: {x.get('count','')}. Spontaneous reports do not establish causality.",'year':'','url':'https://open.fda.gov/apis/drug/event/','reaction_term':x.get('term',''),'reported_count':x.get('count',''),'source_confidence':'spontaneous_report_signal_not_causality'})
    return out
def collect_nci_trials(term,limit=100):
    data=_get('https://clinicaltrialsapi.cancer.gov/api/v2/trials',{'q':term,'from':0,'size':min(limit,100)})
    out=[]
    for x in data.get('trials',[]):
        nct=x.get('nct_id') or x.get('protocol_id') or ''; title=x.get('brief_title') or x.get('official_title') or ''
        out.append({'source_type':'clinical_trial','source_name':'NCI Clinical Trials API','source_id':'NCI:'+str(nct or title),'nct_id':nct,'title':title,'abstract':x.get('brief_summary') or x.get('detailed_description') or '', 'phase':x.get('phase') or '', 'overall_status':x.get('current_trial_status') or '', 'year':'','url':f'https://www.cancer.gov/research/participate/clinical-trials-search/v?id={nct}' if nct else 'https://www.cancer.gov/research/participate/clinical-trials-search','interventions':x.get('interventions') or [],'eligibility_criteria':x.get('eligibility') or '', 'source_confidence':'official_nci_trial_registry'})
    return out
def safe_collect(fn,*args,**kwargs):
    try:return fn(*args,**kwargs),''
    except Exception as exc:return [],f'{fn.__name__}: {type(exc).__name__}: {exc}'
