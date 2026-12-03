# BioConnection: 10-летняя экономическая модель с проверкой данных и сценариями.
from __future__ import annotations
import math
import numpy as np
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

MARKETS = {"Россия":"RUB", "США":"USD", "Япония":"JPY", "ЕС":"EUR", "Китай":"CNY"}
MODEL_YEARS = 10
INPUT_COLUMNS = [
    "molecule", "product_name", "indication", "market", "currency",
    "cohort_id", "stage_or_severity", "metastatic_status", "hormone_sensitivity", "prior_therapy", "treatment_line", "biomarker",
    "eligible_patients_year1", "annual_new_patients", "annual_continuing_patients", "patient_growth", "uptake_year1", "uptake_increment", "uptake_cap",
    "net_price_per_course", "cogs_per_course", "annual_fixed_opex", "launch_cost",
    "remaining_development_cost", "years_to_launch", "probability_of_approval", "discount_rate", "exclusivity_years",
    "commercial_strategy", "royalty_rate", "license_upfront", "manufacturing_capex",
    "registration_status", "patent_status", "competitor_notes", "russian_access_notes", "product_rights_notes",
    "data_source", "source_date", "patient_source", "patient_source_date", "patient_source_quote", "assumption_notes"
]
FIELD_HELP = {
"molecule":"МНН/название действующего вещества; не торговое название",
"product_name":"Торговое название, если известно",
"indication":"Показание/заболевание",
"market":"Рынок; расчёты выполняются отдельно по каждой валюте",
"currency":"Валюта рынка: RUB, USD, JPY, EUR или CNY",
"cohort_id":"Идентификатор когорты пациентов; должен совпадать с листом Patient cohorts",
"stage_or_severity":"Стадия/тяжесть заболевания в выбранной когорте",
"metastatic_status":"Статус метастазирования в выбранной когорте",
"hormone_sensitivity":"Чувствительность к гормональной терапии, если применимо",
"prior_therapy":"Предшествующая терапия и ответ на неё",
"treatment_line":"Линия терапии",
"biomarker":"Биомаркер/молекулярный критерий отбора",
"eligible_patients_year1":"Число подходящих пациентов за первый год в выбранной когорте, человек",
"annual_new_patients":"Новые пациенты в год; справочно, не суммировать с когортой без проверки",
"annual_continuing_patients":"Продолжающие лечение пациенты; учитывать отдельно от новых пациентов",
"patient_growth":"Годовой темп изменения числа пациентов (0,03 = 3%)",
"uptake_year1":"Доля пациентов на терапии в первый коммерческий год (0–1)",
"uptake_increment":"Ежегодное увеличение доли охвата рынка (доля, не проценты)",
"uptake_cap":"Максимальная доля охвата рынка (0–1)",
"net_price_per_course":"Чистая цена одного курса лечения в валюте рынка",
"cogs_per_course":"Себестоимость одного курса в валюте рынка",
"annual_fixed_opex":"Постоянные годовые операционные расходы в валюте рынка",
"launch_cost":"Разовые расходы на запуск в валюте рынка",
"remaining_development_cost":"Оставшиеся расходы на разработку в валюте рынка",
"years_to_launch":"Количество лет до коммерческого запуска",
"probability_of_approval":"Вероятность регистрации/успеха (0–1)",
"discount_rate":"Ставка дисконтирования (0,12 = 12%); обосновать отдельно для рынка",
"exclusivity_years":"Число лет коммерческой эксклюзивности после запуска",
"data_source":"Ссылка или название источника исходных значений",
"source_date":"Дата актуальности источника",
"commercial_strategy":"Собственная разработка / лицензирование / производство готового препарата / производство АФС",
"royalty_rate":"Роялти правообладателю (0,08 = 8% выручки); только для лицензирования",
"license_upfront":"Первоначальный лицензионный платёж в валюте рынка",
"manufacturing_capex":"Капитальные затраты на производственную подготовку",
"registration_status":"Статус регистрации по официальному реестру; не выводить из клинической фазы",
"patent_status":"Статус патентов и сроков охраны; требует патентного источника",
"competitor_notes":"Доступные/разрабатываемые альтернативы на той же линии терапии",
"russian_access_notes":"Доступность в РФ, финансирование, закупки и ограничения",
"product_rights_notes":"Права, технология, лицензия, возможность запуска",
"patient_source":"Источник размера когорты и годовой потребности",
"patient_source_date":"Дата актуальности источника пациентских данных",
"patient_source_quote":"Цитата/таблица/страница, подтверждающая размер когорты",
"assumption_notes":"Пояснение к допущениям; отличать от подтверждённых данных"
}
SCENARIOS = {
    "Пессимистичный": {"price":0.85,"uptake":0.70,"cogs":1.15,"opex":1.10,"launch":1.15,"development":1.10,"probability":0.80,"delay":1},
    "Базовый": {"price":1.0,"uptake":1.0,"cogs":1.0,"opex":1.0,"launch":1.0,"development":1.0,"probability":1.0,"delay":0},
    "Оптимистичный": {"price":1.10,"uptake":1.20,"cogs":0.95,"opex":0.95,"launch":0.95,"development":0.95,"probability":1.05,"delay":0},
}

def make_input_template(molecules, indication=""):
    rows=[]
    for mol in sorted(set(str(x).strip() for x in molecules if str(x).strip())):
        for market,currency in MARKETS.items():
            row={c:np.nan for c in INPUT_COLUMNS}
            row.update(molecule=mol, product_name="", indication=indication, market=market, currency=currency,
                       cohort_id="COHORT_001", stage_or_severity="", metastatic_status="", hormone_sensitivity="",
                       prior_therapy="", treatment_line="", biomarker="", commercial_strategy="Собственная разработка",
                       royalty_rate=np.nan, license_upfront=np.nan, manufacturing_capex=np.nan,
                       registration_status="Не проверено", patent_status="Не проверено", competitor_notes="",
                       russian_access_notes="", product_rights_notes="", data_source="", source_date="",
                       patient_source="", patient_source_date="", patient_source_quote="", assumption_notes="")
            rows.append(row)
    return pd.DataFrame(rows, columns=INPUT_COLUMNS)

def validate_row(r):
    required=["eligible_patients_year1","patient_growth","uptake_year1","uptake_increment","uptake_cap","net_price_per_course","cogs_per_course","annual_fixed_opex","launch_cost","remaining_development_cost","years_to_launch","probability_of_approval","discount_rate","exclusivity_years"]
    missing=[x for x in required if pd.isna(r.get(x))]
    if missing: return [f"Не заполнено: {x}" for x in missing]
    errors=[]
    for col,msg in [("eligible_patients_year1","Число пациентов не может быть отрицательным"),("cogs_per_course","Себестоимость не может быть отрицательной"),("annual_fixed_opex","Операционные расходы не могут быть отрицательными"),("launch_cost","Расходы на запуск не могут быть отрицательными"),("remaining_development_cost","Расходы на разработку не могут быть отрицательными"),("years_to_launch","Срок до запуска не может быть отрицательным")]:
        if float(r[col])<0: errors.append(msg)
    if float(r["net_price_per_course"])<=0: errors.append("Цена курса должна быть больше нуля")
    if float(r["exclusivity_years"])<=0: errors.append("Срок эксклюзивности должен быть больше нуля")
    for col in ["uptake_year1","uptake_cap","probability_of_approval"]:
        if not 0<=float(r[col])<=1: errors.append(f"{col}: значение должно быть от 0 до 1")
    if float(r["uptake_year1"])>float(r["uptake_cap"]): errors.append("Начальный охват выше максимального")
    royalty=pd.to_numeric(r.get("royalty_rate",0),errors="coerce")
    if pd.notna(royalty) and not 0<=float(royalty)<=1: errors.append("Роялти должно быть от 0 до 1")
    for col in ["license_upfront","manufacturing_capex"]:
        value=pd.to_numeric(r.get(col,0),errors="coerce")
        if pd.notna(value) and float(value)<0: errors.append(f"{col}: значение не может быть отрицательным")
    if float(r["patient_growth"])<=-1: errors.append("Рост числа пациентов должен быть больше -100%")
    if float(r["uptake_increment"])<0: errors.append("Ежегодное увеличение охвата не может быть отрицательным")
    if float(r["discount_rate"])<0: errors.append("Ставка дисконтирования не может быть отрицательной")
    if float(r["cogs_per_course"])>float(r["net_price_per_course"]): errors.append("Себестоимость выше чистой цены; проверьте значения")
    return errors

def irr_bisection(cashflows):
    vals=np.asarray(cashflows,dtype=float)
    if not (np.any(vals>0) and np.any(vals<0)): return np.nan
    def npv(rate): return sum(cf/((1+rate)**i) for i,cf in enumerate(vals))
    lo,hi=-0.9999,10.0
    if npv(lo)*npv(hi)>0: return np.nan
    for _ in range(250):
        mid=(lo+hi)/2; v=npv(mid)
        if abs(v)<1e-7: return mid
        if npv(lo)*v<=0: hi=mid
        else: lo=mid
    return (lo+hi)/2

def calculate_one(r, scenario_name, years=MODEL_YEARS):
    s=SCENARIOS[scenario_name]
    launch=int(math.ceil(float(r.years_to_launch)))+s["delay"]
    exclusivity=int(r.exclusivity_years)
    probability=min(1.0,float(r.probability_of_approval)*s["probability"])
    disc=float(r.discount_rate)
    dev_total=float(r.remaining_development_cost)*s["development"]
    dev_per_year=dev_total/launch if launch>0 else dev_total
    rows=[]
    for year in range(1,years+1):
        commercial_year=year-launch
        active=1<=commercial_year<=exclusivity
        if active:
            eligible=float(r.eligible_patients_year1)*((1+float(r.patient_growth))**(commercial_year-1))
            uptake=min(float(r.uptake_cap),float(r.uptake_year1)+float(r.uptake_increment)*(commercial_year-1))*s["uptake"]
            uptake=min(uptake,1.0)
            treated=eligible*uptake
            revenue=treated*float(r.net_price_per_course)*s["price"]
            cogs=treated*float(r.cogs_per_course)*s["cogs"]
            opex=float(r.annual_fixed_opex)*s["opex"]
            launch_exp=float(r.launch_cost)*s["launch"] if commercial_year==1 else 0.0
        else:
            eligible=uptake=treated=revenue=cogs=opex=launch_exp=0.0
        dev=dev_per_year if (launch>0 and year<=launch) else (dev_total if launch==0 and year==1 else 0.0)
        royalty_raw=pd.to_numeric(r.get("royalty_rate",0),errors="coerce")
        royalty_rate=0.0 if pd.isna(royalty_raw) else float(royalty_raw)
        royalty=revenue*royalty_rate if str(r.get("commercial_strategy",""))=="Лицензирование" else 0.0
        license_raw=pd.to_numeric(r.get("license_upfront",0),errors="coerce")
        capex_raw=pd.to_numeric(r.get("manufacturing_capex",0),errors="coerce")
        license_upfront=(0.0 if pd.isna(license_raw) else float(license_raw)) if year==1 else 0.0
        manufacturing_capex=(0.0 if pd.isna(capex_raw) else float(capex_raw)) if year==1 else 0.0
        operating=revenue-cogs-opex-launch_exp-royalty-license_upfront-manufacturing_capex
        total=operating-dev
        risk=operating*probability-dev
        rows.append({"Год модели":year,"Коммерческий год":commercial_year if active else "До запуска / вне эксклюзивности",
          "Подходящие пациенты, чел.":eligible,"Охват рынка, доля":uptake,"Пациенты на терапии, чел.":treated,
          "Выручка":revenue,"Себестоимость":cogs,"Роялти":royalty,"Лицензионный платёж":license_upfront,
          "Производственная подготовка":manufacturing_capex,"Постоянные расходы":opex,"Запуск":launch_exp,"Разработка":dev,
          "Денежный поток":total,"Риск-скорректированный поток":risk,
          "Дисконтированный поток":total/((1+disc)**year),
          "Риск-скорректированный дисконтированный поток":risk/((1+disc)**year)})
    cf=pd.DataFrame(rows)
    if cf.empty: return None,cf
    total_rev=cf["Выручка"].sum(); total_cogs=cf["Себестоимость"].sum(); total_dev=cf["Разработка"].sum()
    total_launch=cf["Запуск"].sum(); total_opex=cf["Постоянные расходы"].sum()
    total_royalty=cf["Роялти"].sum(); total_license=cf["Лицензионный платёж"].sum(); total_capex=cf["Производственная подготовка"].sum()
    npv=cf["Дисконтированный поток"].sum()
    rnpv=cf["Риск-скорректированный дисконтированный поток"].sum()
    investment=total_dev+total_launch+total_opex+total_license+total_capex
    net_value=total_rev-total_cogs-total_opex-total_launch-total_dev-total_royalty-total_license-total_capex
    roi=net_value/investment if investment>0 else np.nan
    irr=irr_bisection([0.0]+cf["Денежный поток"].tolist())
    cum=cf["Риск-скорректированный дисконтированный поток"].cumsum()
    payback=np.where(cum>=0)[0]
    peak_idx=cf["Выручка"].idxmax()
    summary={"Молекула":r.molecule,"Продуктовая концепция":r.product_name,"Показание":r.indication,"Рынок":r.market,"Валюта":r.currency,"Сценарий":scenario_name,
      "Когорта пациентов":r.get("cohort_id",""),"Стадия/тяжесть":r.get("stage_or_severity",""),
      "Линия терапии":r.get("treatment_line",""),"Биомаркер":r.get("biomarker",""),
      "Стратегия компании":r.get("commercial_strategy",""),"Вероятность успеха":probability,
      "Выручка за период":total_rev,"Себестоимость":total_cogs,"Роялти":total_royalty,
      "Лицензионные платежи":total_license,"Производственная подготовка":total_capex,"Валовая прибыль":total_rev-total_cogs,
      "Разработка":total_dev,"Запуск":total_launch,"Операционные расходы":total_opex,"NPV":npv,"rNPV":rnpv,"ROI":roi,"IRR":irr,
      "Дисконтированный срок окупаемости, год":int(payback[0]+1) if len(payback) else np.nan,
      "Пиковая годовая выручка":float(cf.loc[peak_idx,"Выручка"]),"Год пиковой выручки":int(cf.loc[peak_idx,"Год модели"]),"Год запуска":launch}
    return summary,cf

def run_economics(inputs, years=MODEL_YEARS):
    results=[]; flows=[]; validation=[]
    for _,r in inputs.iterrows():
        errors=validate_row(r)
        validation.append({"Молекула":r.get("molecule"),"Рынок":r.get("market"),"Статус":"Готово" if not errors else "Не рассчитано","Причина / недостающие данные":"; ".join(errors) if errors else "Все обязательные поля заполнены"})
        if errors: continue
        for scenario in SCENARIOS:
            summary,cf=calculate_one(r,scenario,years)
            if summary:
                results.append(summary)
                cf.insert(0,"Молекула",r.molecule); cf.insert(1,"Рынок",r.market); cf.insert(2,"Валюта",r.currency); cf.insert(3,"Сценарий",scenario)
                flows.append(cf)
    res=pd.DataFrame(results); cash=pd.concat(flows,ignore_index=True) if flows else pd.DataFrame(); val=pd.DataFrame(validation)
    if not res.empty:
        base=res[res["Сценарий"]=="Базовый"].copy()
        base["Коммерческий рейтинг"] = base.groupby("Рынок")["rNPV"].rank(ascending=False,method="min")
        base=base.sort_values(["Рынок","Коммерческий рейтинг"])
    else: base=pd.DataFrame()
    return res,cash,val,base

def style_workbook(path):
    wb=load_workbook(path); navy="14263D"; white="FFFFFF"
    for ws in wb.worksheets:
        ws.freeze_panes="A2"; ws.auto_filter.ref=ws.dimensions; ws.sheet_view.showGridLines=False
        for c in ws[1]: c.fill=PatternFill("solid",fgColor=navy); c.font=Font(color=white,bold=True); c.alignment=Alignment(wrap_text=True,vertical="center")
        ws.row_dimensions[1].height=34
        for col in ws.columns:
            letter=get_column_letter(col[0].column); maxlen=max((len(str(c.value)) if c.value is not None else 0 for c in col[:150]),default=10)
            ws.column_dimensions[letter].width=min(max(maxlen+2,14),38)
        headers={str(c.value):c.column for c in ws[1] if c.value is not None}
        percent_names={"patient_growth","uptake_year1","uptake_increment","uptake_cap","probability_of_approval","discount_rate","royalty_rate","Вероятность успеха","Ставка дисконтирования","Охват рынка, доля","ROI","IRR"}
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment=Alignment(vertical="top",wrap_text=True)
        for name, idx in headers.items():
            if name in percent_names:
                for cells in ws.iter_rows(min_row=2,min_col=idx,max_col=idx):
                    cells[0].number_format="0.0%"
            elif name in {"Выручка","Себестоимость","Валовая прибыль","Разработка","Запуск","Операционные расходы","NPV","rNPV","Пиковая годовая выручка","net_price_per_course","cogs_per_course","annual_fixed_opex","launch_cost","remaining_development_cost"}:
                for cells in ws.iter_rows(min_row=2,min_col=idx,max_col=idx):
                    cells[0].number_format='#,##0.00;[Red]-#,##0.00;–'
    wb.save(path)

def field_guide():
    return pd.DataFrame([{"Поле":k,"Пояснение":v} for k,v in FIELD_HELP.items()])
