"""Официальные базы BioConnection. Автоматически загружаются только источники с реализованным API."""
from urllib.parse import quote_plus
import pandas as pd

SOURCE_ROWS = [
    {"География":"Международная", "База данных":"PubMed", "Назначение":"Научные публикации, аннотации, PMID, DOI", "Режим в BioConnection":"API подключён · E-utilities", "Ссылка":"https://pubmed.ncbi.nlm.nih.gov/", "Поиск":"https://pubmed.ncbi.nlm.nih.gov/?term={q}"},
    {"География":"США / международная", "База данных":"ClinicalTrials.gov", "Назначение":"Клинические исследования, фазы, критерии включения, исходы, статусы", "Режим в BioConnection":"API подключён · API v2", "Ссылка":"https://clinicaltrials.gov/", "Поиск":"https://clinicaltrials.gov/search?term={q}"},
    {"География":"США", "База данных":"openFDA Drug Labeling", "Назначение":"Официальная маркировка, показания и предупреждения", "Режим в BioConnection":"API подключён", "Ссылка":"https://open.fda.gov/apis/drug/label/", "Поиск":"https://open.fda.gov/apis/drug/label/"},
    {"География":"США", "База данных":"openFDA FAERS", "Назначение":"Спонтанные сообщения о нежелательных явлениях; сигнал, не причинность", "Режим в BioConnection":"API подключён · по названиям молекул", "Ссылка":"https://open.fda.gov/apis/drug/event/", "Поиск":"https://open.fda.gov/apis/drug/event/"},
    {"География":"США", "База данных":"NCI Clinical Trials", "Назначение":"Онкологические клинические исследования", "Режим в BioConnection":"API подключён", "Ссылка":"https://clinicaltrialsapi.cancer.gov/", "Поиск":"https://www.cancer.gov/research/participate/clinical-trials-search"},
    {"География":"США", "База данных":"Drugs@FDA", "Назначение":"Одобренные FDA препараты, заявки и регуляторные решения", "Режим в BioConnection":"Официальный реестр · поиск по ссылке", "Ссылка":"https://www.accessdata.fda.gov/scripts/cder/daf/", "Поиск":"https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=BasicSearch.process"},
    {"География":"США", "База данных":"Purple Book", "Назначение":"Лицензированные биологические препараты и biosimilar/interchangeable статусы", "Режим в BioConnection":"Официальный реестр · поиск по ссылке", "Ссылка":"https://purplebooksearch.fda.gov/", "Поиск":"https://purplebooksearch.fda.gov/"},
    {"География":"Япония", "База данных":"jRCT", "Назначение":"Японский реестр клинических исследований", "Режим в BioConnection":"Официальный реестр · поиск по ссылке", "Ссылка":"https://jrct.niph.go.jp/", "Поиск":"https://jrct.niph.go.jp/"},
    {"География":"Япония", "База данных":"JPRN / WHO ICTRP", "Назначение":"Японские первичные реестры клинических исследований", "Режим в BioConnection":"Поиск через WHO ICTRP", "Ссылка":"https://trialsearch.who.int/", "Поиск":"https://trialsearch.who.int/"},
    {"География":"Япония", "База данных":"PMDA / MHLW", "Назначение":"Регистрация, одобрения и регуляторные материалы", "Режим в BioConnection":"Официальный реестр · поиск по ссылке", "Ссылка":"https://www.pmda.go.jp/english/", "Поиск":"https://www.pmda.go.jp/english/"},
    {"География":"Китай", "База данных":"ChiCTR", "Назначение":"Китайский реестр клинических исследований", "Режим в BioConnection":"Официальный реестр · поиск по ссылке", "Ссылка":"https://www.chictr.org.cn/", "Поиск":"https://www.chictr.org.cn/"},
    {"География":"Китай", "База данных":"CDE / NMPA", "Назначение":"Экспертиза и регистрация лекарственных препаратов", "Режим в BioConnection":"Официальный реестр · поиск по ссылке", "Ссылка":"https://www.cde.org.cn/", "Поиск":"https://www.cde.org.cn/"},
    {"География":"Россия", "База данных":"ГРЛС / Минздрав РФ", "Назначение":"Регистрация препаратов, инструкции и зарегистрированные показания", "Режим в BioConnection":"Официальный реестр · поиск по ссылке", "Ссылка":"https://grls.rosminzdrav.ru/", "Поиск":"https://grls.rosminzdrav.ru/"},
    {"География":"Россия", "База данных":"Рубрикатор клинических рекомендаций", "Назначение":"Клинические рекомендации и критерии выбора терапии", "Режим в BioConnection":"Официальный ресурс · поиск по ссылке", "Ссылка":"https://cr.minzdrav.gov.ru/", "Поиск":"https://cr.minzdrav.gov.ru/"},
    {"География":"Россия", "База данных":"Росздравнадзор", "Назначение":"Мониторинг безопасности и обращения лекарств", "Режим в BioConnection":"Официальный ресурс · поиск по ссылке", "Ссылка":"https://roszdravnadzor.gov.ru/", "Поиск":"https://roszdravnadzor.gov.ru/"},
    {"География":"Россия", "База данных":"ЕИС закупки", "Назначение":"Государственные закупки, контракты и цены закупки", "Режим в BioConnection":"Официальный ресурс · поиск по ссылке", "Ссылка":"https://zakupki.gov.ru/", "Поиск":"https://zakupki.gov.ru/"},
    {"География":"Международная", "База данных":"WHO ICTRP", "Назначение":"Поиск клинических исследований из участвующих первичных реестров", "Режим в BioConnection":"Официальный поисковый портал · поиск по ссылке", "Ссылка":"https://trialsearch.who.int/", "Поиск":"https://trialsearch.who.int/"},
    {"География":"Международная", "База данных":"WIPO PATENTSCOPE", "Назначение":"Международный поиск патентных публикаций", "Режим в BioConnection":"Официальный реестр · поиск по ссылке", "Ссылка":"https://patentscope.wipo.int/", "Поиск":"https://patentscope.wipo.int/"},
    {"География":"Европа / международная", "База данных":"Espacenet", "Назначение":"Патентный поиск и семейства патентов", "Режим в BioConnection":"Официальный реестр · поиск по ссылке", "Ссылка":"https://worldwide.espacenet.com/", "Поиск":"https://worldwide.espacenet.com/"},
]

def source_catalog_frame():
    return pd.DataFrame(SOURCE_ROWS)

def search_url(row, query):
    template = row.get("Поиск", "")
    if "{q}" in template:
        return template.format(q=quote_plus(str(query or "")))
    return template
