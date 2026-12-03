import streamlit as st
from bioconnection_backend import start_analysis, calculate_economic_report
from dossier_builder import build_molecule_dossier
import pandas as pd
import numpy as np
import plotly.express as px
from pathlib import Path

st.set_page_config(
    page_title="BioConnection",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ----------------------------- STYLE -----------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap');

:root {
    --bc-bg: #0b1420;
    --bc-panel: #111f2e;
    --bc-panel-2: #152638;
    --bc-border: rgba(155, 184, 205, .15);
    --bc-text: #edf5f8;
    --bc-muted: #9aafbd;
    --bc-teal: #55d6c2;
    --bc-blue: #66b8e8;
}
html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
.stApp { background: radial-gradient(circle at 85% 0%, #173044 0%, #0b1420 38%, #0b1420 100%); color: var(--bc-text); }
[data-testid="stHeader"] { background: rgba(11,20,32,.85); }
[data-testid="stSidebar"] { background: #0e1a28; border-right: 1px solid var(--bc-border); }
[data-testid="stSidebar"] * { color: var(--bc-text); }
.block-container { padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1500px; }
h1, h2, h3 { font-family: 'Manrope', sans-serif !important; letter-spacing: -.03em; color: #f3f8fb; }
p, label, span { color: inherit; }
.bc-brand { display:flex; align-items:center; gap:12px; margin: 4px 0 24px 0; }
.bc-logo { width:44px; height:44px; border-radius:14px; display:flex; align-items:center; justify-content:center; background:linear-gradient(135deg,#1c5260,#17364a); color:#62e0ce; font-size:24px; box-shadow:0 8px 30px rgba(44,190,176,.13); }
.bc-name { font-family:'Manrope',sans-serif; font-weight:800; font-size:23px; color:#f3f8fb; line-height:1.05; }
.bc-sub { color:#8ea7b7; font-size:10px; letter-spacing:.14em; text-transform:uppercase; margin-top:5px; }
.bc-eyebrow { color:var(--bc-teal); font-size:11px; font-weight:700; letter-spacing:.15em; text-transform:uppercase; margin-bottom:8px; }
.bc-hero { background:linear-gradient(120deg,rgba(26,61,78,.92),rgba(17,32,47,.96)); border:1px solid rgba(104,190,204,.2); border-radius:22px; padding:30px 32px; margin-bottom:22px; box-shadow:0 18px 50px rgba(0,0,0,.16); }
.bc-hero h1 { font-size:36px; margin:0 0 9px 0; }
.bc-hero p { color:#b2c6d1; max-width:760px; margin:0; font-size:15px; line-height:1.6; }
.bc-card { background:linear-gradient(145deg,rgba(21,38,56,.96),rgba(16,30,45,.96)); border:1px solid var(--bc-border); border-radius:17px; padding:19px 20px; min-height:112px; }
.bc-metric-label { color:#91a9b9; font-size:12px; font-weight:600; margin-bottom:12px; }
.bc-metric-value { color:#f4f8fa; font-family:'Manrope',sans-serif; font-size:27px; font-weight:800; line-height:1.1; }
.bc-metric-note { color:#6fd9c9; font-size:11px; margin-top:8px; }
.bc-section { display:flex; align-items:center; gap:10px; margin:25px 0 12px 0; }
.bc-section-mark { width:4px; height:22px; border-radius:5px; background:var(--bc-teal); }
.bc-section-title { font-family:'Manrope',sans-serif; font-size:18px; font-weight:700; color:#eaf3f7; }
.bc-muted { color:#94aaba; font-size:13px; }
div[data-testid="stDataFrame"] { border:1px solid var(--bc-border); border-radius:12px; overflow:hidden; }
.stButton > button, .stDownloadButton > button { border-radius:10px; border:1px solid rgba(85,214,194,.35); background:linear-gradient(135deg,#1b6670,#20516a); color:white; font-weight:700; padding:.55rem 1rem; }
.stButton > button:hover, .stDownloadButton > button:hover { border-color:#65e0ce; color:white; background:linear-gradient(135deg,#237b82,#276582); }
.stTextInput input, .stNumberInput input, .stSelectbox div[data-baseweb="select"], .stMultiSelect div[data-baseweb="select"], .stTextArea textarea { background:#122235 !important; color:#eef6f8 !important; border-color:rgba(155,184,205,.22) !important; border-radius:10px !important; }
.stTabs [data-baseweb="tab"] { color:#9fb4c2; }
.stTabs [aria-selected="true"] { color:#63ddca !important; }
hr { border-color:var(--bc-border); }
small { color:#8fa7b7; }
</style>
""", unsafe_allow_html=True)

# ----------------------------- HELPERS -----------------------------
def section(title):
    st.markdown(f'<div class="bc-section"><div class="bc-section-mark"></div><div class="bc-section-title">{title}</div></div>', unsafe_allow_html=True)

def metric_card(label, value, note=""):
    st.markdown(
        f'<div class="bc-card"><div class="bc-metric-label">{label}</div>'
        f'<div class="bc-metric-value">{value}</div>'
        f'<div class="bc-metric-note">{note}</div></div>',
        unsafe_allow_html=True
    )

def normalize_name(value):
    return str(value).strip().lower() if pd.notna(value) else ""

def find_sheet(sheets, candidates):
    for candidate in candidates:
        for name, df in sheets.items():
            if candidate.lower() in name.lower():
                return df
    return pd.DataFrame()

def first_existing_column(df, candidates):
    if df.empty:
        return None
    lower = {str(c).lower(): c for c in df.columns}
    for candidate in candidates:
        for low, original in lower.items():
            if candidate.lower() in low:
                return original
    return None

def clean_table_for_display(df):
    """Убирает None/NaN и скрывает полностью пустые столбцы только в просмотре."""
    if df is None:
        return pd.DataFrame()
    out = df.copy()
    out = out.replace({None: pd.NA, "None": pd.NA, "none": pd.NA, "NONE": pd.NA,
                       "nan": pd.NA, "NaN": pd.NA, "<NA>": pd.NA, "NaT": pd.NA})
    out = out.dropna(axis=1, how="all")
    for col in out.columns:
        if pd.api.types.is_numeric_dtype(out[col]):
            out[col] = out[col].where(out[col].notna(), "—")
        else:
            out[col] = out[col].where(out[col].notna(), "")
    return out

def clean_editor_text_fields(df):
    """Очищает текстовые поля редактора; NaN в числовых столбцах остаётся пустым."""
    out = df.copy()
    for col in out.columns:
        if not pd.api.types.is_numeric_dtype(out[col]):
            out[col] = out[col].replace({None: "", "None": "", "none": "", "NONE": "", "nan": "", "NaN": "", "<NA>": "", "NaT": ""})
            out[col] = out[col].where(out[col].notna(), "")
    return out

def show_table(df, height=420):
    if df is None or df.empty:
        st.info("В этой таблице пока нет данных. Заполните необходимые исходные данные или запустите анализ.")
    else:
        st.dataframe(clean_table_for_display(df), use_container_width=True, height=height, hide_index=True)

def read_workbook(uploaded_file):
    try:
        return pd.read_excel(uploaded_file, sheet_name=None)
    except Exception as exc:
        st.error(f"Не удалось прочитать Excel-файл: {exc}")
        return {}

# ----------------------------- SIDEBAR -----------------------------
with st.sidebar:
    st.markdown("""
    <div class="bc-brand">
      <div class="bc-logo">⌬</div>
      <div><div class="bc-name">BioConnection</div>
      <div class="bc-sub">Biotechnology intelligence</div></div>
    </div>
    """, unsafe_allow_html=True)
    st.markdown('<div class="bc-eyebrow">WORKSPACE</div>', unsafe_allow_html=True)
    page = st.radio(
        "Навигация",
        ["Обзор", "Новый анализ", "Молекулы", "Досье молекулы", "Клиническая аналитика", "Экономика", "Источники и отчёты"],
        label_visibility="collapsed"
    )
    st.markdown("---")
    st.markdown("---")
    st.caption("BioConnection · Prototype interface")

sheets = st.session_state.get("bc_workbook", {})
all_dfs = [df for df in sheets.values() if isinstance(df, pd.DataFrame) and not df.empty]
total_rows = sum(len(df) for df in all_dfs)
molecules_df = find_sheet(sheets, ["molecule", "молекул", "candidate"])
clinical_df = find_sheet(sheets, ["clinical", "trial", "исследован"])
sources_df = find_sheet(sheets, ["source", "publication", "публикац", "article"])
economics_df = find_sheet(sheets, ["economic", "эконом", "scenario", "финанс"])
dossier_df = find_sheet(sheets, ["dossier", "досье"])

# ----------------------------- PAGES -----------------------------
if page == "Обзор":
    st.markdown("""
    <div class="bc-hero">
      <div class="bc-eyebrow">INTELLIGENCE WORKSPACE</div>
      <h1>Научные открытия.<br>Клинические перспективы. Коммерческие решения.</h1>
      <p>BioConnection объединяет научные публикации, клинические данные и экономическую аналитику, помогая оценивать перспективность лекарственных молекул.</p>
    </div>
    """, unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    with c1: metric_card("ЗАГРУЖЕННЫХ ТАБЛИЦ", str(len(sheets)), "Листы Excel")
    with c2: metric_card("СТРОК ДАННЫХ", f"{total_rows:,}".replace(",", " "), "Во всех непустых листах")
    with c3: metric_card("МОЛЕКУЛЫ", str(len(molecules_df)), "Если лист молекул найден")
    with c4: metric_card("КЛИНИЧЕСКИЕ ЗАПИСИ", str(len(clinical_df)), "Если лист исследований найден")
    section("Рабочее пространство")
    left, right = st.columns([1.2, 1])
    with left:
        st.markdown('<div class="bc-card"><div class="bc-metric-label">CURRENT WORKFLOW</div><h3>От публикации к решению</h3><p class="bc-muted">Поиск источников → извлечение молекул → клиническое досье → оценка коммерческого потенциала.</p></div>', unsafe_allow_html=True)
    with right:
        st.markdown('<div class="bc-card"><div class="bc-metric-label">PROJECT STATUS</div><h3>Подключение данных</h3><p class="bc-muted">Запустите новый анализ, чтобы автоматически собрать источники и заполнить рабочее пространство.</p></div>', unsafe_allow_html=True)
    section("Последние данные")
    if sheets:
        summary = pd.DataFrame([{"Лист": name, "Количество строк": len(df), "Количество столбцов": len(df.columns)} for name, df in sheets.items()])
        show_table(summary, 250)
    else:
        st.info("Пока нет результатов. Перейдите во вкладку «Новый анализ» и запустите поиск.")

elif page == "Новый анализ":
    st.markdown('<div class="bc-eyebrow">NEW WORKFLOW</div>', unsafe_allow_html=True)
    st.title("Новый анализ")
    st.markdown('<p class="bc-muted">Поиск источников и обучение собственного Transformer для извлечения лекарственных кандидатов.</p>', unsafe_allow_html=True)
    with st.form("new_analysis"):
        disease = st.text_input("Заболевание или терапевтическое направление", placeholder="Например: prostate cancer")
        col1, col2 = st.columns(2)
        with col1: start_year = st.number_input("Год начала", min_value=1990, max_value=2026, value=2020)
        with col2: end_year = st.number_input("Год окончания", min_value=1990, max_value=2026, value=2026)
        sources = st.multiselect("Источники", ["PubMed", "ClinicalTrials.gov", "NCI Clinical Trials", "FDA Drug Labels", "FDA Adverse Events"], default=["PubMed", "ClinicalTrials.gov", "NCI Clinical Trials", "FDA Drug Labels"])
        max_records = st.select_slider("Максимум записей на источник для прототипа", options=[100, 200, 300, 500], value=200)
        epochs = st.select_slider("Эпохи обучения Transformer", options=[2, 3, 5], value=3)
        submitted = st.form_submit_button("Запустить поиск и нейросеть", type="primary", use_container_width=True)
    if submitted:
        if not disease.strip():
            st.error("Укажите заболевание.")
        elif int(start_year) > int(end_year):
            st.error("Год начала не может быть больше года окончания.")
        elif not sources:
            st.error("Выберите хотя бы один источник.")
        else:
            try:
                with st.status("BioConnection выполняет анализ...", expanded=True) as status:
                    st.write("1/4. Сбор научных публикаций и клинических исследований")
                    st.write("2/4. Подготовка словаря и слабой разметки корпуса")
                    st.write("3/4. Обучение собственного Transformer Encoder")
                    st.write("4/4. Извлечение кандидатов, клинических показателей и формирование Excel")
                    result = start_analysis(disease, int(start_year), int(end_year), sources, max_records, epochs)
                    status.update(label="Анализ завершён", state="complete", expanded=False)
                st.session_state["bc_analysis_result"] = result
                st.session_state["bc_workbook"] = {
                    "Sources": result["sources"], "Publications": result["publications"],
                    "Clinical trials": result["clinical"], "Molecules": result["molecules"],
                    "Ranking": result["ranking"], "Molecule dossiers": result["dossiers"],
                    "Clinical evidence": result["evidence"], "Economic inputs": result["economic_inputs"],
                    "Economic results": result["economic_results"], "Cash flows": result["economic_cashflows"],
                    "Data validation": result["economic_validation"], "Market ranking": result["economic_ranking"],
                    "Patient cohorts": result.get("cohorts", pd.DataFrame()),
                    "Cohort-trial matches": result.get("cohort_trial_matches", pd.DataFrame()),
                    "Development events": result.get("development_events", pd.DataFrame()),
                    "Registration events": result.get("registration_events", pd.DataFrame()),
                    "Product hypotheses": result.get("product_hypotheses", pd.DataFrame()),
                    "Database catalog": result.get("database_catalog", pd.DataFrame())
                }
                st.session_state["bc_filename"] = "BioConnection_analysis.xlsx"
                sm = result["summary"]
                st.success("Собственный Transformer обучен и применён к собранному корпусу.")
                a,b,c,d = st.columns(4)
                a.metric("Публикации", sm["pubmed_downloaded"])
                b.metric("Клинические исследования", sm["clinical_trials"])
                c.metric("Обучающих примеров", sm["training_examples"])
                d.metric("Кандидатов", len(result["ranking"]))
                if sm.get("source_errors"):
                    for source_error in sm["source_errors"]:
                        st.warning(f"Не удалось получить данные из одного API: {source_error}")
                st.caption(f"Получено дополнительных записей из API FDA/NCI: {sm.get('extra_source_records', 0)}")
                st.caption(f"Архитектура: Transformer Encoder · 3 слоя · 4 attention heads · 128 embedding · устройство: {sm['device']}")
                st.caption(f"Финальный training loss: {sm['final_loss']:.4f}. Это значение ошибки обучения, а не точность модели.")
                st.subheader("Ранжирование кандидатов по числу независимых источников")
                show_table(result["ranking"], 360)
                st.subheader("Экономическая оценка")
                st.info("Финансовые поля оставлены пустыми до получения подтверждённых данных о пациентах, цене, затратах и вероятности успеха. Выручка и NPV не выдумываются.")
                show_table(result["economics"], 300)
                with open(result["excel_path"], "rb") as f:
                    st.download_button("Скачать полный Excel-отчёт", f, file_name="BioConnection_analysis.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            except Exception as exc:
                st.error(f"Анализ не завершён: {exc}")
                st.exception(exc)

elif page == "Молекулы":
    st.markdown('<div class="bc-eyebrow">MOLECULE INTELLIGENCE</div>', unsafe_allow_html=True)
    st.title("Каталог молекул")
    st.markdown('<p class="bc-muted">Поиск и сравнение кандидатов, найденных в загруженном отчёте.</p>', unsafe_allow_html=True)
    if not molecules_df.empty:
        search_col = first_existing_column(molecules_df, ["molecule", "молекул", "name", "название", "drug"])
        query = st.text_input("Поиск по названию", placeholder="Введите название молекулы")
        filtered = molecules_df.copy()
        if query and search_col:
            filtered = filtered[filtered[search_col].astype(str).str.contains(query, case=False, na=False)]
        show_table(filtered)
        if search_col:
            names = filtered[search_col].dropna().astype(str).unique().tolist()
            if names:
                chosen = st.selectbox("Выберите молекулу для просмотра", names)
                st.session_state["bc_selected_molecule"] = chosen
    else:
        st.info("Не найден лист с молекулами. Проверьте, что Excel содержит лист с названием вроде Molecules / Молекулы / Candidates.")
        for name, df in sheets.items():
            if not df.empty:
                with st.expander(f"Лист: {name}"):
                    show_table(df, 260)

elif page == "Досье молекулы":
    st.markdown('<div class="bc-eyebrow">MOLECULE DOSSIER</div>', unsafe_allow_html=True)
    st.title("Досье молекулы")
    if not molecules_df.empty:
        name_col = first_existing_column(molecules_df, ["molecule", "молекул", "name", "название", "drug"])
        if name_col:
            names = molecules_df[name_col].dropna().astype(str).unique().tolist()
            default_name = st.session_state.get("bc_selected_molecule", names[0] if names else "")
            idx = names.index(default_name) if default_name in names else 0
            selected = st.selectbox("Молекула", names, index=idx if names else 0)
            row_df = molecules_df[molecules_df[name_col].astype(str) == selected]
            if not row_df.empty:
                row = row_df.iloc[0]
                st.markdown(f'<div class="bc-hero"><div class="bc-eyebrow">SELECTED CANDIDATE</div><h1>{selected}</h1><p>Досье сформировано на основании полей, присутствующих в загруженном Excel-отчёте.</p></div>', unsafe_allow_html=True)
                cols = st.columns(2)
                for i, (key, value) in enumerate(row.items()):
                    with cols[i % 2]:
                        st.markdown(f'<div class="bc-card" style="margin-bottom:10px"><div class="bc-metric-label">{key}</div><div style="font-size:15px;color:#eaf3f7;overflow-wrap:anywhere">{value if pd.notna(value) else "Нет данных"}</div></div>', unsafe_allow_html=True)
                if not dossier_df.empty:
                    section("Дополнительные сведения из досье")
                    show_table(dossier_df)
                section("Клинические исследования и альтернативы")
                trial_data = analysis_trials = st.session_state.get("bc_analysis_result", {}).get("clinical", pd.DataFrame())
                if isinstance(trial_data, pd.DataFrame) and not trial_data.empty:
                    intervention_col = "interventions" if "interventions" in trial_data.columns else None
                    if intervention_col:
                        matched_trials = trial_data[trial_data[intervention_col].astype(str).str.contains(str(selected), case=False, na=False)]
                    else:
                        matched_trials = pd.DataFrame()
                    show_table(matched_trials if not matched_trials.empty else trial_data.head(30), 300)
                cohort_data = st.session_state.get("bc_analysis_result", {}).get("cohorts", pd.DataFrame())
                if isinstance(cohort_data, pd.DataFrame) and not cohort_data.empty:
                    section("Когорта пациентов")
                    show_table(cohort_data, 260)
                product_data = st.session_state.get("bc_analysis_result", {}).get("product_hypotheses", pd.DataFrame())
                if isinstance(product_data, pd.DataFrame) and not product_data.empty:
                    section("Продуктовая гипотеза: разработка, лицензия или производство")
                    show_table(product_data[product_data["molecule"].astype(str) == str(selected)], 260)
                # Полное связанное досье по критериям презентации
                current_analysis = st.session_state.get("bc_analysis_result", {})
                dossier = build_molecule_dossier(selected, current_analysis)
                section("Итоговая оценка и рекомендуемое действие")
                show_table(dossier["summary"], 260)
                section("Проверка полноты данных: пробелы и подтверждения")
                show_table(dossier["data_gaps"], 260)
                section("1. Когорта пациентов и критерии включения")
                st.caption("Стадия/тяжесть, метастазы, гормональная чувствительность, предшествующая терапия, линия и биомаркер. Текстовое совпадение с критериями исследования не заменяет ручную проверку протокола.")
                show_table(dossier["cohorts"], 260)
                section("2. Препарат, схема лечения и клинические исследования")
                show_table(dossier["trials"], 320)
                section("Проверка соответствия когорты критериям исследования")
                show_table(dossier["cohort_matches"], 260)
                section("3. Публикации и клинические доказательства")
                show_table(dossier["publications"], 300)
                show_table(dossier["evidence"], 300)
                section("4. Конкуренты и альтернативы в найденных исследованиях")
                st.caption("Другие вмешательства из найденных исследований показаны как кандидаты для сравнения. Конкурентами они становятся только после проверки показания, когорты и линии терапии.")
                show_table(dossier["competitors"], 300)
                section("5. Российская практика и регистрационные события")
                show_table(dossier["registration"], 260)
                section("6. Патенты, права и возможности компании")
                show_table(dossier["product_hypotheses"], 300)
                section("7. Годовая потребность и финансовые сценарии")
                show_table(dossier["economic_inputs"], 300)
                show_table(dossier["economic_results"], 320)
                section("8. Лента событий разработки")
                show_table(dossier["development_events"], 300)
                st.caption("Для каждой связи должны быть указаны источник и дата. Пустые поля означают отсутствие подтверждённых данных, а не нулевое значение.")
        else:
            show_table(molecules_df)
    else:
        st.info("Сначала запустите анализ во вкладке «Новый анализ» или загрузите ранее сформированный Excel-отчёт.")

elif page == "Клиническая аналитика":
    st.markdown('<div class="bc-eyebrow">CLINICAL INTELLIGENCE</div>', unsafe_allow_html=True)
    st.title("Клиническая аналитика")
    st.markdown('<p class="bc-muted">Клинические исследования, фазы разработки и показатели эффективности и безопасности.</p>', unsafe_allow_html=True)
    if not clinical_df.empty:
        show_table(clinical_df)
        phase_col = first_existing_column(clinical_df, ["phase", "фаза"])
        if phase_col:
            phase_counts = clinical_df[phase_col].fillna("Не указана").astype(str).value_counts().reset_index()
            phase_counts.columns = ["Фаза", "Количество"]
            section("Распределение исследований по фазам")
            fig = px.bar(phase_counts, x="Фаза", y="Количество", color="Фаза", template="plotly_dark")
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", showlegend=False)
            st.plotly_chart(fig, use_container_width=True)
        events = st.session_state.get("bc_analysis_result", {}).get("development_events", pd.DataFrame())
        if isinstance(events, pd.DataFrame) and not events.empty:
            section("Изменения, которые должен отслеживать радар")
            show_table(events, 300)
        reg = st.session_state.get("bc_analysis_result", {}).get("registration_events", pd.DataFrame())
        if isinstance(reg, pd.DataFrame) and not reg.empty:
            section("Регистрационные события (требуют заполнения по официальным реестрам)")
            show_table(reg, 260)
    else:
        st.info("Не найден лист клинических исследований. Проверьте названия листов Excel.")

elif page == "Экономика":
    st.markdown('<div class="bc-eyebrow">COMMERCIAL & ECONOMIC INTELLIGENCE</div>', unsafe_allow_html=True)
    st.title("Экономическая аналитика")
    st.markdown('<p class="bc-muted">Когорта пациентов → годовая потребность в РФ → продуктовая стратегия → 10-летняя экономика по рынкам, NPV/rNPV и сценарии.</p>', unsafe_allow_html=True)
    analysis = st.session_state.get("bc_analysis_result")
    if analysis is not None and isinstance(analysis.get("economic_inputs"), pd.DataFrame):
        st.info("Экономическая модель теперь связана с когортой пациентов и продуктовой стратегией. Укажите источник и дату для каждого значения; неизвестные данные оставляйте пустыми.")
        cohort_df = analysis.get("cohorts", pd.DataFrame()).copy()
        if cohort_df.empty:
            from cohort_model import make_cohort_template
            cohort_df = make_cohort_template(analysis.get("summary", {}).get("disease", ""))
        section("1. Когорта пациентов и годовая потребность в РФ")
        cohort_df = clean_editor_text_fields(cohort_df)
        edited_cohorts = st.data_editor(cohort_df, use_container_width=True, hide_index=True, num_rows="dynamic", key="bc_cohort_editor")
        st.caption("Опишите стадию, метастазы, гормональную чувствительность, предшествующую терапию, линию и биомаркер. Годовую численность подтвердите источником, датой и цитатой/таблицей.")
        reg_df = analysis.get("registration_events", pd.DataFrame()).copy()
        if not reg_df.empty:
            section("2. Регистрационные события и статус продукта")
            reg_df = clean_editor_text_fields(reg_df)
            edited_reg = st.data_editor(reg_df, use_container_width=True, hide_index=True, num_rows="dynamic", key="bc_registration_editor")
        else:
            edited_reg = reg_df
        product_df = analysis.get("product_hypotheses", pd.DataFrame()).copy()
        if not product_df.empty:
            section("3. Продуктовая гипотеза и возможности компании")
            product_df = clean_editor_text_fields(product_df)
            edited_product = st.data_editor(product_df, use_container_width=True, hide_index=True, num_rows="dynamic", key="bc_product_editor")
        else:
            edited_product = product_df
        section("4. Финансовые допущения по молекуле, когорте и рынку")
        input_df = analysis["economic_inputs"].copy()
        # Текстовые None заменяем пустыми строками; числовые NaN оставляем пустыми ячейками.
        input_df = clean_editor_text_fields(input_df)
        numeric_input_columns = [c for c in input_df.columns if c not in {
            "molecule", "product_name", "indication", "market", "currency", "cohort_id", "stage_or_severity", "metastatic_status",
            "hormone_sensitivity", "prior_therapy", "treatment_line", "biomarker", "commercial_strategy", "registration_status",
            "patent_status", "competitor_notes", "russian_access_notes", "product_rights_notes", "data_source", "source_date",
            "patient_source", "patient_source_date", "patient_source_quote", "assumption_notes"
        }]
        for col in numeric_input_columns:
            input_df[col] = pd.to_numeric(input_df[col], errors="coerce")
        edited = st.data_editor(input_df, use_container_width=True, hide_index=True, num_rows="fixed", key="bc_economic_editor",
            column_config={
                "patient_growth": st.column_config.NumberColumn("Рост пациентов", help="0,03 = 3%", format="%.3f"),
                "uptake_year1": st.column_config.NumberColumn("Охват в первый год", min_value=0.0, max_value=1.0, format="%.2f"),
                "uptake_increment": st.column_config.NumberColumn("Прирост охвата", format="%.3f"),
                "uptake_cap": st.column_config.NumberColumn("Максимальный охват", min_value=0.0, max_value=1.0, format="%.2f"),
                "probability_of_approval": st.column_config.NumberColumn("Вероятность успеха", min_value=0.0, max_value=1.0, format="%.2f"),
                "discount_rate": st.column_config.NumberColumn("Ставка дисконтирования", min_value=0.0, format="%.3f"),
                "royalty_rate": st.column_config.NumberColumn("Роялти правообладателю", min_value=0.0, max_value=1.0, format="%.2f"),
                "eligible_patients_year1": st.column_config.NumberColumn("Подходящие пациенты/год", min_value=0.0, format="%.0f"),
                "commercial_strategy": st.column_config.SelectboxColumn("Стратегия компании", options=["Собственная разработка", "Лицензирование", "Производство готового препарата", "Производство АФС"]),
            })
        if st.button("Рассчитать экономику и обновить Excel", type="primary", use_container_width=True):
            try:
                updated = calculate_economic_report(analysis, edited, edited_cohorts, edited_reg, edited_product)
                st.session_state["bc_analysis_result"] = updated
                st.session_state["bc_workbook"] = updated["workbook_sheets"]
                st.success("Экономические расчёты выполнены. Excel-отчёт обновлён.")
                st.rerun()
            except Exception as exc:
                st.error(f"Не удалось выполнить расчёт: {exc}")
        latest = st.session_state.get("bc_analysis_result", analysis)
        st.subheader("Проверка исходных данных")
        show_table(latest.get("economic_validation", pd.DataFrame()), 260)
        st.subheader("Экономические результаты по сценариям")
        show_table(latest.get("economic_results", pd.DataFrame()), 360)
        st.subheader("Рейтинг коммерческой перспективности по рынкам")
        show_table(latest.get("economic_ranking", pd.DataFrame()), 300)
        st.subheader("Денежные потоки")
        show_table(latest.get("economic_cashflows", pd.DataFrame()), 360)
        if latest.get("excel_path") and Path(latest["excel_path"]).exists():
            with open(latest["excel_path"], "rb") as f:
                st.download_button("Скачать обновлённый Excel-отчёт", f, file_name="BioConnection_analysis.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    elif not economics_df.empty:
        show_table(economics_df)
        st.caption("Для интерактивного заполнения предположений сначала запустите анализ во вкладке «Новый анализ».")
    else:
        st.warning("Сначала запустите поиск и Transformer во вкладке «Новый анализ». После этого здесь появится таблица экономических входных данных.")

elif page == "Источники и отчёты":
    st.markdown('<div class="bc-eyebrow">SOURCES & REPORTS</div>', unsafe_allow_html=True)
    st.title("Источники и отчёты")
    st.markdown('<p class="bc-muted">Научные источники, клинические реестры, регуляторные базы и сформированные отчёты.</p>', unsafe_allow_html=True)
    from source_catalog import source_catalog_frame, search_url
    catalog = source_catalog_frame()
    section("Официальные базы данных")
    st.caption("Автоматические API: PubMed, ClinicalTrials.gov, NCI Clinical Trials, openFDA Drug Labeling и openFDA FAERS. Другие официальные реестры доступны для проверки/импорта; они не обозначаются как автоматические коннекторы.")
    db_query = st.text_input("Поисковый термин для открытия реестра", value=st.session_state.get("bc_analysis_params", {}).get("disease", ""), placeholder="Название заболевания или молекулы")
    geo_filter = st.multiselect("География баз", sorted(catalog["География"].unique().tolist()), default=sorted(catalog["География"].unique().tolist()), key="bc_db_geo")
    catalog_view = catalog[catalog["География"].isin(geo_filter)].copy()
    show_table(catalog_view.drop(columns=["Поиск"], errors="ignore"), 360)
    for _, dbrow in catalog_view.iterrows():
        target = search_url(dbrow, db_query)
        st.markdown(f'**{dbrow["База данных"]}** · {dbrow["География"]} · {dbrow["Режим в BioConnection"]} — [Открыть реестр]({target})')
    if sheets:
        for name, df in sheets.items():
            with st.expander(f"{name} · {len(df)} строк · {len(df.columns)} столбцов", expanded=False):
                show_table(df, 350)
        if st.button("Подготовить Excel для скачивания"):
            from io import BytesIO
            output = BytesIO()
            with pd.ExcelWriter(output, engine="openpyxl") as writer:
                export_sheets = dict(sheets)
                export_sheets.setdefault("Database catalog", catalog)
                for name, df in export_sheets.items():
                    safe_name = str(name)[:31] or "Sheet"
                    df.to_excel(writer, sheet_name=safe_name, index=False)
            st.download_button("Скачать Excel", data=output.getvalue(), file_name="BioConnection_report.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    else:
        st.info("Сначала запустите анализ во вкладке «Новый анализ».")

st.markdown("---")
st.markdown('<div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;color:#8198a8;font-size:11px"><span>BioConnection · Biotechnology & Pharmaceutical Intelligence</span><span>Research prototype · Data quality depends on source files</span></div>', unsafe_allow_html=True)
