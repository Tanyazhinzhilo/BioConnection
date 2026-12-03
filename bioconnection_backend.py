"""Связующий модуль Streamlit, Transformer и экономической модели BioConnection."""
from pathlib import Path
import pandas as pd
from case2_engine import run_analysis
from economics_engine import make_input_template, run_economics, field_guide, style_workbook
from cohort_model import make_cohort_template, make_registration_template, make_product_hypothesis_template, cohort_match_score
from source_catalog import source_catalog_frame
from dossier_builder import build_all_dossiers

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "bioconnection_data"


def _write_report(result, economic_inputs=None, economic_results=None, cashflows=None, validation=None, ranking=None):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    output = DATA_DIR / "BioConnection_analysis.xlsx"
    sheets = {
        "Summary": pd.DataFrame([result["summary"]]),
        "Sources": result["sources"], "Publications": result["publications"],
        "Clinical trials": result["clinical"], "Molecules": result["molecules"],
        "Ranking": result["ranking"], "Molecule dossiers": result["dossiers"],
        "Clinical evidence": result["evidence"],
        "Economic inputs": economic_inputs if economic_inputs is not None else pd.DataFrame(),
        "Economic results": economic_results if economic_results is not None else pd.DataFrame(),
        "Cash flows": cashflows if cashflows is not None else pd.DataFrame(),
        "Data validation": validation if validation is not None else pd.DataFrame(),
        "Market ranking": ranking if ranking is not None else pd.DataFrame(),
        "Patient cohorts": result.get("cohorts", pd.DataFrame()),
        "Cohort-trial matches": result.get("cohort_trial_matches", pd.DataFrame()),
        "Development events": result.get("development_events", pd.DataFrame()),
        "Registration events": result.get("registration_events", pd.DataFrame()),
        "Product hypotheses": result.get("product_hypotheses", pd.DataFrame()),
        "Dossier completeness": result.get("dossier_completeness", pd.DataFrame()),
        "Field guide": field_guide(),
        "Database catalog": source_catalog_frame(),
    }
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        for name, df in sheets.items():
            (df if isinstance(df, pd.DataFrame) else pd.DataFrame()).to_excel(writer, sheet_name=name[:31], index=False)
    style_workbook(output)
    result["excel_path"] = str(output)
    result["workbook_sheets"] = sheets
    return result


def start_analysis(disease, start_year, end_year, sources, max_records=500, epochs=5):
    result = run_analysis(disease=disease, start_year=int(start_year), end_year=int(end_year),
        sources=sources, model_dir=str(DATA_DIR / "model"), max_records=int(max_records), epochs=int(epochs))
    candidates = result["ranking"]["molecule"].dropna().astype(str).unique().tolist() if not result["ranking"].empty else []
    inputs = make_input_template(candidates, indication=disease)
    result.setdefault("cohorts", make_cohort_template(disease))
    result.setdefault("registration_events", make_registration_template(candidates))
    result.setdefault("product_hypotheses", make_product_hypothesis_template(candidates))
    result["database_catalog"] = source_catalog_frame()
    result["economic_inputs"] = inputs
    empty_results, empty_flows, validation, market_ranking = run_economics(inputs)
    result["economic_results"] = empty_results
    result["economic_cashflows"] = empty_flows
    result["economic_validation"] = validation
    result["economic_ranking"] = market_ranking
    result["dossier_completeness"] = build_all_dossiers(result)
    return _write_report(result, inputs, empty_results, empty_flows, validation, market_ranking)


def calculate_economic_report(result, inputs, cohorts=None, registration_events=None, product_hypotheses=None):
    if cohorts is not None: result["cohorts"] = cohorts
    if registration_events is not None: result["registration_events"] = registration_events
    if product_hypotheses is not None: result["product_hypotheses"] = product_hypotheses
    if cohorts is not None and not cohorts.empty and not result.get("clinical", pd.DataFrame()).empty:
        match_rows=[]
        for _, cr in cohorts.iterrows():
            for _, tr in result["clinical"].iterrows():
                match_rows.append(cohort_match_score(cr.to_dict(), tr.to_dict()))
        result["cohort_trial_matches"] = pd.DataFrame(match_rows)
    # Подтягиваем когорту в экономические строки по cohort_id; размер популяции остаётся источниковым вводом.
    if cohorts is not None and not cohorts.empty:
        cohort_lookup = cohorts.drop_duplicates("cohort_id").set_index("cohort_id").to_dict("index")
        for idx, row in inputs.iterrows():
            cohort = cohort_lookup.get(str(row.get("cohort_id", "")), {})
            for src, dst in [("stage_or_severity","stage_or_severity"),("metastatic_status","metastatic_status"),
                             ("hormone_sensitivity","hormone_sensitivity"),("prior_therapy","prior_therapy"),
                             ("treatment_line","treatment_line"),("biomarker","biomarker")]:
                if cohort.get(src) not in [None, ""] and pd.notna(cohort.get(src)):
                    inputs.at[idx, dst] = cohort[src]
            pop = pd.to_numeric(cohort.get("annual_eligible_patients_rf"), errors="coerce")
            if pd.notna(pop): inputs.at[idx, "eligible_patients_year1"] = float(pop)
            for src, dst in [("source_name_or_url","patient_source"),("source_date","patient_source_date"),("source_quote_or_table","patient_source_quote")]:
                if cohort.get(src) not in [None, ""] and pd.notna(cohort.get(src)):
                    inputs.at[idx, dst] = cohort[src]
    results, flows, validation, ranking = run_economics(inputs)
    result["economic_inputs"] = inputs
    result["economic_results"] = results
    result["economic_cashflows"] = flows
    result["economic_validation"] = validation
    result["economic_ranking"] = ranking
    result["economics"] = results
    result["dossier_completeness"] = build_all_dossiers(result)
    return _write_report(result, inputs, results, flows, validation, ranking)
