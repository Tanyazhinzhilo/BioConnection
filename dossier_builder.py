"""Связанное досье кандидата по критериям презентации BioConnection.
Все выводы строятся только из переданных таблиц; отсутствующие сведения маркируются.
"""
from __future__ import annotations
import pandas as pd


def _df(x):
    return x.copy() if isinstance(x, pd.DataFrame) else pd.DataFrame()


def _norm(x):
    return str(x or '').strip().lower()


def _has(v):
    return pd.notna(v) and str(v).strip() not in ('', 'nan', 'None', 'NaT')


def _contains_any(series, name):
    target = _norm(name)
    if not target:
        return pd.Series([False] * len(series), index=series.index)
    return series.apply(lambda v: target in _norm(v) or _norm(v) in target if _has(v) else False)


def build_molecule_dossier(molecule, analysis):
    """Returns a structured, source-traceable dossier for one molecule."""
    molecule = str(molecule)
    molecules = _df(analysis.get('molecules'))
    trials = _df(analysis.get('clinical'))
    pubs = _df(analysis.get('publications'))
    evidence = _df(analysis.get('evidence'))
    cohorts = _df(analysis.get('cohorts'))
    matches = _df(analysis.get('cohort_trial_matches'))
    registrations = _df(analysis.get('registration_events'))
    products = _df(analysis.get('product_hypotheses'))
    economic_inputs = _df(analysis.get('economic_inputs'))
    economic_results = _df(analysis.get('economic_results'))
    events = _df(analysis.get('development_events'))

    # Trials linked by intervention name; never treat an unrelated study as molecule evidence.
    if 'interventions' in trials:
        linked_trials = trials[trials['interventions'].apply(
            lambda vals: any(_norm(v) == _norm(molecule) or _norm(molecule) in _norm(v) for v in (vals if isinstance(vals, (list, tuple, set)) else [vals]))
        )].copy()
    else:
        linked_trials = pd.DataFrame()

    # Publications linked by title/abstract text; label as text association, not confirmed trial linkage.
    pub_mask = pd.Series(False, index=pubs.index)
    for col in ('title', 'abstract', 'mesh_terms', 'keywords'):
        if col in pubs:
            pub_mask |= _contains_any(pubs[col], molecule)
    linked_pubs = pubs[pub_mask].copy() if not pubs.empty else pd.DataFrame()

    def select_by_molecule(df):
        if df.empty or 'molecule' not in df:
            return pd.DataFrame()
        return df[df['molecule'].astype(str).str.casefold() == molecule.casefold()].copy()

    reg = select_by_molecule(registrations)
    product = select_by_molecule(products)
    econ = select_by_molecule(economic_inputs)
    econ_out = select_by_molecule(economic_results)

    # Competitor candidates: other intervention names in studies for the same indication.
    competitor_rows = []
    disease = str(analysis.get('summary', {}).get('disease', '') or '')
    if not trials.empty:
        for _, tr in trials.iterrows():
            cond = _norm(tr.get('conditions', ''))
            if disease and disease.lower() not in cond and not linked_trials.empty and tr.name not in linked_trials.index:
                continue
            interventions = tr.get('interventions', [])
            if not isinstance(interventions, (list, tuple, set)):
                interventions = [interventions]
            for intervention in interventions:
                if _norm(intervention) and _norm(intervention) != _norm(molecule):
                    competitor_rows.append({
                        'candidate_or_alternative': str(intervention),
                        'study_id': tr.get('nct_id', ''), 'phase': tr.get('phase', ''),
                        'status': tr.get('overall_status', ''), 'study_title': tr.get('title', ''),
                        'source_url': tr.get('url', ''),
                        'interpretation': 'Другой intervention в найденном исследовании; конкурентность требует проверки линии терапии и показания'
                    })
    competitors = pd.DataFrame(competitor_rows).drop_duplicates() if competitor_rows else pd.DataFrame(
        columns=['candidate_or_alternative','study_id','phase','status','study_title','source_url','interpretation'])

    # Development timeline from trial registry; registration rows remain separately source-confirmed.
    molecule_events = pd.DataFrame()
    if not events.empty and 'interventions' in events:
        molecule_events = events[events['interventions'].apply(
            lambda vals: any(_norm(v) == _norm(molecule) or _norm(molecule) in _norm(v) for v in (vals if isinstance(vals, (list, tuple, set)) else [vals]))
        )].copy()

    # Cohort match table only includes matches to this molecule's trial IDs.
    molecule_matches = matches.copy()
    trial_ids = set(linked_trials.get('nct_id', pd.Series(dtype=str)).dropna().astype(str))
    if not molecule_matches.empty and 'trial_id' in molecule_matches:
        molecule_matches = molecule_matches[molecule_matches['trial_id'].astype(str).isin(trial_ids)].copy()

    # Evidence table: restrict by molecule text where possible; do not invent missing outcomes.
    molecule_evidence = evidence.copy()
    if not molecule_evidence.empty:
        text_cols = [c for c in molecule_evidence.columns if molecule_evidence[c].dtype == object]
        mask = pd.Series(False, index=molecule_evidence.index)
        for col in text_cols:
            mask |= _contains_any(molecule_evidence[col], molecule)
        if mask.any():
            molecule_evidence = molecule_evidence[mask].copy()

    # Source and data-gap audit.
    checks = [
        ('Когорта: стадия/тяжесть', not cohorts.empty and any(_has(v) for c in ['stage_or_severity'] if c in cohorts for v in cohorts[c])),
        ('Когорта: метастазы и гормональная чувствительность', not cohorts.empty and any(_has(v) for c in ['metastatic_status','hormone_sensitivity'] if c in cohorts for v in cohorts[c])),
        ('Предшествующая терапия и линия', not cohorts.empty and any(_has(v) for c in ['prior_therapy','treatment_line'] if c in cohorts for v in cohorts[c])),
        ('Биомаркер и критерии включения', not cohorts.empty and any(_has(v) for c in ['biomarker','clinical_inclusion_criteria'] if c in cohorts for v in cohorts[c])),
        ('Годовая численность когорты РФ с источником', not cohorts.empty and any(_has(r.get('annual_eligible_patients_rf')) and _has(r.get('source_name_or_url')) and _has(r.get('source_date')) for _,r in cohorts.iterrows())),
        ('Клинические результаты и безопасность', not molecule_evidence.empty or (not linked_trials.empty and any(c in linked_trials for c in ['primary_outcomes','results']))),
        ('Конкуренты на той же линии терапии', not competitors.empty),
        ('Регистрационный статус с официальным источником', not reg.empty and any(_has(r.get('source_url')) and _has(r.get('source_date')) for _,r in reg.iterrows())),
        ('Патенты/права и срок охраны', not product.empty and any(_has(r.get('technology_or_rights')) and _has(r.get('evidence_source')) for _,r in product.iterrows())),
        ('Экономические входы с источником', not econ.empty and any(_has(r.get('data_source')) and _has(r.get('source_date')) for _,r in econ.iterrows())),
    ]
    gaps = pd.DataFrame([{'criterion':label, 'status':'Есть подтверждённые данные' if ok else 'Пробел данных / требуется проверка'} for label,ok in checks])
    missing_count = sum(not ok for _,ok in checks)

    # Decision is a transparent rule, not a clinical or investment recommendation.
    if linked_trials.empty:
        decision = 'Недостаточно данных для приоритизации: не найдено связанное клиническое исследование в выбранных источниках.'
        action = 'Наблюдать и проверить идентичность молекулы/синонимы и другие реестры.'
    elif missing_count >= 7:
        decision = 'Предварительная гипотеза: данных недостаточно для надёжной оценки перспективности.'
        action = 'Сначала закрыть пробелы по когорте, результатам, регистрации, правам и экономике.'
    elif missing_count >= 3:
        decision = 'Кандидат для дальнейшей проверки; часть ключевых критериев не подтверждена.'
        action = 'Продолжить сбор доказательств и ручную проверку источников.'
    else:
        decision = 'Досье относительно полно по заполненным критериям; требуется экспертная проверка.'
        action = 'Сопоставить клинические исходы, конкурентов и сценарии экономики перед решением.'

    summary = pd.DataFrame([
        {'Показатель':'Молекула','Значение':molecule,'Статус':'Из результатов анализа'},
        {'Показатель':'Связанные клинические исследования','Значение':len(linked_trials),'Статус':'По совпадению intervention'},
        {'Показатель':'Связанные публикации','Значение':len(linked_pubs),'Статус':'Текстовое совпадение; связь требует проверки'},
        {'Показатель':'Альтернативные interventions','Значение':len(competitors),'Статус':'Кандидаты для проверки конкурентности'},
        {'Показатель':'Непокрытые критерии','Значение':missing_count,'Статус':'Из '+str(len(checks))+' проверок'},
        {'Показатель':'Рекомендуемое действие','Значение':action,'Статус':'Автоматическая предварительная оценка'},
        {'Показатель':'Итог','Значение':decision,'Статус':'Не является медицинским/инвестиционным заключением'},
    ])
    return {
        'summary': summary, 'cohorts': cohorts, 'trials': linked_trials,
        'publications': linked_pubs, 'evidence': molecule_evidence,
        'cohort_matches': molecule_matches, 'competitors': competitors,
        'registration': reg, 'product_hypotheses': product,
        'economic_inputs': econ, 'economic_results': econ_out,
        'development_events': molecule_events, 'data_gaps': gaps,
    }


def build_all_dossiers(analysis):
    ranking = _df(analysis.get('ranking'))
    if ranking.empty or 'molecule' not in ranking:
        return pd.DataFrame()
    rows=[]
    for molecule in ranking['molecule'].dropna().astype(str).unique():
        d=build_molecule_dossier(molecule, analysis)
        row={'molecule':molecule}
        for _, r in d['summary'].iterrows():
            row[str(r['Показатель'])]=r['Значение']
        rows.append(row)
    return pd.DataFrame(rows)
