"""Когортная структура, события разработки и регистрационные шаблоны BioConnection."""
from __future__ import annotations
import re
import pandas as pd

COHORT_COLUMNS = [
    "cohort_id", "indication", "stage_or_severity", "metastatic_status",
    "hormone_sensitivity", "prior_therapy", "treatment_line", "biomarker",
    "clinical_inclusion_criteria", "population_definition", "annual_eligible_patients_rf",
    "new_or_continuing_patients", "access_to_therapy_share", "source_name_or_url",
    "source_date", "source_quote_or_table", "data_quality_note"
]

REGISTRATION_COLUMNS = [
    "molecule", "product_name", "market", "authority", "event_type", "event_date",
    "indication", "status", "source_url", "source_date", "notes"
]

PRODUCT_HYPOTHESIS_COLUMNS = [
    "molecule", "product_concept", "company_role", "technology_or_rights",
    "development_or_license_status", "possible_launch_year", "evidence_source",
    "source_date", "main_risk", "decision"
]


def make_cohort_template(indication: str = "") -> pd.DataFrame:
    return pd.DataFrame([{
        "cohort_id": "COHORT_001", "indication": indication,
        "stage_or_severity": "", "metastatic_status": "",
        "hormone_sensitivity": "", "prior_therapy": "", "treatment_line": "",
        "biomarker": "", "clinical_inclusion_criteria": "",
        "population_definition": "", "annual_eligible_patients_rf": pd.NA,
        "new_or_continuing_patients": "", "access_to_therapy_share": pd.NA,
        "source_name_or_url": "", "source_date": "", "source_quote_or_table": "",
        "data_quality_note": "Заполнить по клиническим рекомендациям/регистрам; указать источник и дату"
    }], columns=COHORT_COLUMNS)


def make_registration_template(molecules=None) -> pd.DataFrame:
    rows=[]
    for molecule in molecules or [""]:
        rows.append({"molecule":molecule,"product_name":"","market":"Россия",
          "authority":"ГРЛС / Минздрав РФ","event_type":"","event_date":"",
          "indication":"","status":"Не проверено","source_url":"","source_date":"","notes":""})
    return pd.DataFrame(rows, columns=REGISTRATION_COLUMNS)


def make_product_hypothesis_template(molecules=None) -> pd.DataFrame:
    rows=[]
    for molecule in molecules or [""]:
        for role in ["Собственная разработка", "Лицензирование", "Производство готового препарата", "Производство АФС"]:
            rows.append({"molecule":molecule,"product_concept":"","company_role":role,
              "technology_or_rights":"","development_or_license_status":"Не проверено",
              "possible_launch_year":pd.NA,"evidence_source":"","source_date":"",
              "main_risk":"","decision":"Требуется оценка"})
    return pd.DataFrame(rows, columns=PRODUCT_HYPOTHESIS_COLUMNS)


def cohort_match_score(cohort: dict, trial: dict) -> dict:
    """Прозрачное текстовое совпадение признаков; не заменяет проверку критериев включения."""
    trial_text=" ".join(str(trial.get(k,"")) for k in ["eligibility_criteria","conditions","title","phase"]).lower()
    fields=["stage_or_severity","metastatic_status","hormone_sensitivity","prior_therapy","treatment_line","biomarker"]
    checked=[]; matched=[]
    for field in fields:
        value=str(cohort.get(field,"")).strip().lower()
        if value and value not in {"nan","none"}:
            checked.append(field)
            terms=[x for x in re.split(r"[,;/| ]+",value) if len(x)>2]
            if terms and any(term in trial_text for term in terms): matched.append(field)
    score=len(matched)/len(checked) if checked else None
    return {"cohort_id":cohort.get("cohort_id",""),"trial_id":trial.get("nct_id",""),
      "molecule_or_intervention":"; ".join(trial.get("interventions",[]) or []),
      "checked_features":len(checked),"matched_features":len(matched),
      "text_match_score":score,"matched_fields":"; ".join(matched),
      "interpretation":"Текстовое совпадение для приоритизации; критерии включения необходимо проверить вручную"}
