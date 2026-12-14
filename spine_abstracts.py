#!/usr/bin/env python3
"""
spine_abstracts.py — 척추 논문 오늘의 초록 10편

매일 한 번 실행하면:
  1) 이번 달 호(출판일 기준) 척추 논문 중 10편을 무작위로 골라
  2) docs/ 폴더에 웹페이지를 만들고 (GitHub Pages가 이 폴더를 그대로 공개)
  3) 휴대폰 홈 화면에 설치할 수 있는 웹 앱(PWA)으로 보여줍니다.

- 한 번 올린 논문은 다시 고르지 않습니다 (docs/data/*.json 이 곧 기록).
- 같은 날 두 번 실행해도 새로 뽑지 않습니다 (--force 로 다시 뽑기).
- 표준 라이브러리만 사용 (pip 설치 필요 없음).

  미리보기만:  python spine_abstracts.py --dry-run
  실제 실행:   python spine_abstracts.py
"""
import argparse
import base64
import calendar
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from html import escape, unescape
from pathlib import Path

# ============================================================
# 설정
# ============================================================
SITE_TITLE = "Spine Daily 10"
N_ARTICLES = 10      # 하루에 올릴 초록 수
MAX_MONTHS_BACK = 1  # 이번 달 호로 모자라면 지난달 호까지 몇 달 거슬러 올라갈지

# PubMed 저널 약어(NLM Title Abbreviation)
# (A) 척추 전문지 — 실린 논문 전부가 후보
SPINE_JOURNALS = [
    "Eur Spine J", "Spine (Phila Pa 1976)", "Global Spine J", "Spine J",
    "Spine Deform", "J Neurosurg Spine", "Clin Spine Surg", "Int J Spine Surg",
    "Neurospine", "Spinal Cord", "J Spinal Cord Med", "Asian Spine J",
    "N Am Spine Soc J", "Spine Surg Relat Res", "J Spine Surg",
    "J Craniovertebr Junction Spine", "JOR Spine",
]

# (B) 정형외과·신경외과·통증 종합지 + 다학제지 — 척추 논문만 (척추 필터 적용)
OTHER_JOURNALS = [
    "World Neurosurg", "BMC Musculoskelet Disord", "J Orthop Surg Res", "Orthop Surg",
    "Neurosurgery", "J Clin Neurosci", "Acta Neurochir (Wien)", "Clin Neurol Neurosurg",
    "Brain Spine", "Oper Neurosurg", "Neurosurg Rev", "Neuromodulation",
    "J Am Acad Orthop Surg", "J Orthop Sci", "Neurosurg Focus", "Br J Neurosurg",
    "J Bone Joint Surg Am", "Pain Med", "Pain Physician", "Neurol India", "Pain Pract",
    "J Orthop", "Turk Neurosurg", "J Neurol Surg A Cent Eur Neurosurg",
    "Reg Anesth Pain Med", "Int Orthop", "Arch Orthop Trauma Surg", "Neurochirurgie",
    "World Neurosurg X", "Orthop Traumatol Surg Res", "J Korean Neurosurg Soc",
    "J Neurosurg Sci", "Neurosurg Clin N Am", "J Am Acad Orthop Surg Glob Res Rev",
    "Acta Chir Orthop Traumatol Cech", "Acta Orthop", "Acta Orthop Belg",
    "Acta Orthop Traumatol Turc", "Acta Ortop Bras", "Adv Orthop", "Anesth Pain Med",
    "Arch Bone Jt Surg", "Bone Joint J", "Bone Jt Open", "Br J Pain",
    "Bull Hosp Jt Dis (2013)", "Can J Pain", "Case Rep Orthop", "Chin Neurosurg J",
    "Clin J Pain", "Clin Orthop Relat Res", "Clin Orthop Surg",
    "Curr Rev Musculoskelet Med", "EFORT Open Rev", "Eur J Orthop Surg Traumatol",
    "Eur J Pain", "Front Pain Res (Lausanne)", "Geriatr Orthop Surg Rehabil", "HSS J",
    "Indian J Orthop", "JBJS Essent Surg Tech", "JB JS Open Access", "JBJS Rev",
    "Jt Dis Relat Surg", "J Neurol Surg Rep", "J Neurosurg", "J Neurosurg Case Lessons",
    "J Orthop Surg (Hong Kong)", "J Orthop Traumatol", "J Pain", "J Pain Res",
    "Korean J Pain", "Malays Orthop J", "Neurol Med Chir (Tokyo)", "Neurosurg Pract",
    "Oper Orthop Traumatol", "Orthopadie (Heidelb)", "Orthop Clin North Am",
    "Orthop Res Rev", "Orthop Rev (Pavia)", "Orthopedics", "Pain", "Pain Ther",
    "Pain Manag", "Pain Rep", "Pain Res Manag", "Rev Bras Ortop (Sao Paulo)",
    "Scand J Pain", "SICOT J", "World J Orthop", "Z Orthop Unfall",
    # 다학제 대형지
    "Sci Rep", "J Clin Med", "Medicine (Baltimore)", "PLoS One",
]

# (C) PubMed에 없는 저널 — Crossref에서 가져오고, 초록이 없으면 OpenAlex에서 보충
#     (Crossref 저널명, 척추 전문지 여부, 알고 있는 ISSN 또는 None=자동 검색)
EXTRA_JOURNALS = [
    ("Journal of Minimally Invasive Spine Surgery and Technique", True, "2508-2043"),
    ("Indian Spine Journal", True, None),
    ("Interdisciplinary Neurosurgery", False, "2214-7519"),
    ("Arquivos Brasileiros de Neurocirurgia", False, None),
    ("Indian Journal of Neurosurgery", False, None),
    ("Egyptian Journal of Neurosurgery", False, None),
    ("Minerva Orthopedics", False, "2784-871X"),
    ("Techniques in Orthopaedics", False, None),
    ("Current Orthopaedic Practice", False, None),
    ("Journal of Musculoskeletal Surgery and Research", False, None),
    ("Journal of Orthopaedics, Trauma and Rehabilitation", False, None),
    ("Operative Techniques in Orthopaedics", False, None),
    ("Traumatology and Orthopedics of Russia", False, None),
]

# 척추 논문 판별: MeSH 주제어 또는 '제목'의 척추 용어
SPINE_TITLE_TERMS = [
    "spine", "spinal", "vertebra*", "intervertebral", "interbody", "lumbar",
    "lumbosacral", "thoracolumbar", "cervicothoracic", "sacroiliac", "spondyl*",
    "scoliosis", "kyphosis", "kyphotic", "kyphoplasty", "vertebroplasty",
    "myelopathy", "radiculopathy", "laminectomy", "laminoplasty", "laminotomy",
    "discectomy", "diskectomy", "foraminotomy", "sciatica", "disc herniation",
    "disc degeneration", "back pain", "neck pain", "odontoid", "atlantoaxial",
    "craniovertebral", "facet joint", "pedicle screw", "OPLL",
    "posterior longitudinal ligament", "ligamentum flavum",
]
SPINE_MESH = ["Spine", "Spinal Diseases", "Spinal Injuries", "Spinal Cord Diseases",
              "Spinal Fusion", "Back Pain", "Neck Pain"]
NOT_SPINE_TITLE = ["spinal anesthesia", "spinal anaesthesia", "spinal muscular atrophy",
                   "lumbar puncture", "lumbar plexus", "lumbar drain", "cervical cancer",
                   "uterine cervical"]
EXCLUDE_TYPES = ["Comment", "Editorial", "Letter", "Published Erratum",
                 "Retracted Publication", "Retraction of Publication"]

# 선택 환경변수(GitHub Secrets): CONTACT_EMAIL(API 예절용 연락처), NCBI_API_KEY
#   NTFY_TOPIC : 있으면 매일 새 10편이 올라갈 때 ntfy 앱으로 휴대폰 알림을 보냄
#   SITE_URL   : 알림을 눌렀을 때 열 주소
#   GEMINI_API_KEY : 있으면 초록마다 한글 요약을 붙임 (Google AI Studio 무료 키)
#   GEMINI_MODEL   : 비워두면 쓸 수 있는 최신 Flash 모델을 자동 선택
DEFAULTS = {}

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "docs"   # GitHub Pages가 이 폴더를 공개
KST = timezone(timedelta(hours=9))
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"


def cfg(key):
    return os.environ.get(key) or DEFAULTS.get(key, "")


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def clean(s):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", s or "")).split())


def with_contact(params):
    if cfg("CONTACT_EMAIL"):
        params["mailto"] = cfg("CONTACT_EMAIL")
    return urllib.parse.urlencode(params)


# ============================================================
# HTTP
# ============================================================
def http(url, data=None, retries=4, pause=0.4):
    ua = "spine-daily/1.0" + (f" (mailto:{cfg('CONTACT_EMAIL')})" if cfg("CONTACT_EMAIL") else "")
    for i in range(retries):
        try:
            time.sleep(pause)
            req = urllib.request.Request(url, data=data, headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404) or i == retries - 1:
                raise
        except Exception:
            if i == retries - 1:
                raise
        time.sleep(3 * (i + 1))


def eutils(endpoint, params):
    p = dict(params, tool="spine_daily")
    if cfg("CONTACT_EMAIL"):
        p["email"] = cfg("CONTACT_EMAIL")
    if cfg("NCBI_API_KEY"):
        p["api_key"] = cfg("NCBI_API_KEY")
    return http(EUTILS + endpoint, data=urllib.parse.urlencode(p).encode(),
                pause=0.12 if cfg("NCBI_API_KEY") else 0.4)


# ============================================================
# PubMed
# ============================================================
def build_queries(chunk=25):
    """PubMed는 너무 긴 검색어를 거부하므로 저널을 묶음으로 나눠 검색어 여러 개를 만듦"""
    def ta(js):
        return "(" + " OR ".join(f'"{j}"[ta]' for j in js) + ")"
    spine = ("(" + " OR ".join(f'"{m}"[majr]' for m in SPINE_MESH) + " OR "
             + " OR ".join(f'{t}[ti]' if "*" in t else f'"{t}"[ti]' for t in SPINE_TITLE_TERMS)
             + ") NOT (" + " OR ".join(f'"{t}"[ti]' for t in NOT_SPINE_TITLE)
             + ' OR "Anesthesia, Spinal"[majr])')
    tail = " AND hasabstract NOT (" + " OR ".join(f'"{t}"[pt]' for t in EXCLUDE_TYPES) + ")"
    queries = [ta(SPINE_JOURNALS) + tail]
    for i in range(0, len(OTHER_JOURNALS), chunk):
        queries.append(f"{ta(OTHER_JOURNALS[i:i + chunk])} AND ({spine}){tail}")
    return queries


def pubmed_month(y, m):
    last = calendar.monthrange(y, m)[1]
    ids = []
    for q in build_queries():
        res = json.loads(eutils("esearch.fcgi", {
            "db": "pubmed", "term": q, "retmode": "json", "retmax": 10000,
            "datetype": "pdat", "mindate": f"{y}/{m:02d}/01", "maxdate": f"{y}/{m:02d}/{last}",
        }))
        ids += res.get("esearchresult", {}).get("idlist", [])
    return list(dict.fromkeys("pmid:" + p for p in ids))


def _text(el):
    return " ".join("".join(el.itertext()).split()) if el is not None else ""


def pubmed_fetch(pmids):
    if not pmids:
        return {}
    root = ET.fromstring(eutils("efetch.fcgi", {
        "db": "pubmed", "id": ",".join(pmids), "retmode": "xml"}))
    out = {}
    for pa in root.findall(".//PubmedArticle"):
        pmid = pa.findtext("MedlineCitation/PMID")
        a = pa.find("MedlineCitation/Article")
        if a is None:
            continue
        sections = [(ab.get("Label") or "", _text(ab)) for ab in a.findall("Abstract/AbstractText")]
        sections = [[l, t] for l, t in sections if t]
        if not sections:
            continue
        pd = a.find("Journal/JournalIssue/PubDate")
        year = (pd.findtext("Year") or pd.findtext("MedlineDate") or "")[:4] if pd is not None else ""
        authors = []
        for au in a.findall("AuthorList/Author"):
            if au.findtext("LastName"):
                authors.append(f'{au.findtext("LastName")} {au.findtext("Initials") or ""}'.strip())
            elif au.findtext("CollectiveName"):
                authors.append(au.findtext("CollectiveName"))
        doi = next((x.text for x in pa.findall("PubmedData/ArticleIdList/ArticleId")
                    if x.get("IdType") == "doi"), None)
        out["pmid:" + pmid] = {
            "id": "pmid:" + pmid,
            "title": _text(a.find("ArticleTitle")),
            "journal": a.findtext("Journal/ISOAbbreviation") or a.findtext("Journal/Title") or "",
            "year": year,
            "authors": ", ".join(authors[:3]) + (" et al." if len(authors) > 3 else ""),
            "abstract": sections,
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            "doi": doi,
        }
    return out


# ============================================================
# PubMed 밖 저널: Crossref (+ OpenAlex 보충)
# ============================================================
def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def spine_title_check():
    def pat(t):
        return r"\b" + re.escape(t).replace(r"\*", r"\w*") + ("" if t.endswith("*") else r"\b")
    yes = re.compile("|".join(pat(t) for t in SPINE_TITLE_TERMS), re.I)
    no = re.compile("|".join(re.escape(t) for t in NOT_SPINE_TITLE), re.I)
    return lambda title: bool(yes.search(title)) and not no.search(title)


def crossref_issn(title, cache):
    if title in cache:
        return cache[title]
    url = "https://api.crossref.org/journals?" + with_contact({"query": title, "rows": 5})
    issn = None
    for it in json.loads(http(url))["message"]["items"]:
        t = _norm(it.get("title"))
        if t == _norm(title) or t.startswith(_norm(title)):
            issn = (it.get("ISSN") or [None])[0]
            break
    cache[title] = issn
    return issn


def jats_sections(raw):
    out = []
    for s in re.findall(r"<jats:sec[^>]*>(.*?)</jats:sec>", raw or "", re.S):
        m = re.search(r"<jats:title>(.*?)</jats:title>", s, re.S)
        body = clean(re.sub(r"<jats:title>.*?</jats:title>", " ", s, flags=re.S))
        if body:
            out.append([clean(m.group(1)) if m else "", body])
    if not out:
        body = re.sub(r"^(Abstract|ABSTRACT|Summary)\s*[:.]?\s*", "", clean(raw))
        if body:
            out = [["", body]]
    return out


def openalex_abstracts(dois):
    """DOI 목록 → {doi: 초록} (OpenAlex abstract_inverted_index 복원)"""
    got = {}
    for i in range(0, len(dois), 40):
        part = dois[i:i + 40]
        url = "https://api.openalex.org/works?" + with_contact({
            "filter": "doi:" + "|".join("https://doi.org/" + d for d in part),
            "select": "doi,abstract_inverted_index", "per-page": 50})
        try:
            res = json.loads(http(url, retries=2))
        except Exception as e:
            log("    OpenAlex 실패:", e)
            continue
        for w in res.get("results", []):
            inv = w.get("abstract_inverted_index")
            if inv and w.get("doi"):
                pos = sorted((p, word) for word, ps in inv.items() for p in ps)
                got[w["doi"].replace("https://doi.org/", "").lower()] = " ".join(x for _, x in pos)
    return got


def extra_month(y, m, cache):
    """PubMed 밖 저널의 y년 m월 논문 → {id: article}"""
    last = calendar.monthrange(y, m)[1]
    is_spine = spine_title_check()
    found = {}
    for title, spine_only, issn in EXTRA_JOURNALS:
        try:
            issn = issn or crossref_issn(title, cache)
            if not issn:
                log(f"  [건너뜀] {title}: Crossref에서 저널을 못 찾음")
                continue
            url = f"https://api.crossref.org/journals/{issn}/works?" + with_contact({
                "filter": f"from-pub-date:{y}-{m:02d}-01,until-pub-date:{y}-{m:02d}-{last},"
                          "type:journal-article",
                "rows": 500, "select": "DOI,title,abstract,author,container-title,issued"})
            items = json.loads(http(url))["message"]["items"]
        except Exception as e:
            log(f"  [건너뜀] {title}: {e}")
            continue
        arts = []
        for it in items:
            t = clean((it.get("title") or [""])[0])
            if not t or (not spine_only and not is_spine(t)):
                continue
            if re.match(r"(erratum|correction|corrigendum|editorial|letter to)", t, re.I):
                continue
            au = [f'{a["family"]} {"".join(x[0] for x in a.get("given", "").split())}'.strip()
                  for a in it.get("author", []) if a.get("family")]
            doi = it["DOI"].lower()
            arts.append({
                "id": "doi:" + doi, "title": t,
                "journal": clean((it.get("container-title") or [title])[0]),
                "year": str(((it.get("issued") or {}).get("date-parts") or [[""]])[0][0] or ""),
                "authors": ", ".join(au[:3]) + (" et al." if len(au) > 3 else ""),
                "abstract": jats_sections(it.get("abstract")),
                "url": "https://doi.org/" + doi, "doi": doi,
            })
        missing = [a["doi"] for a in arts if not a["abstract"]]
        if missing:
            oa = openalex_abstracts(missing)
            for a in arts:
                if not a["abstract"] and a["doi"] in oa:
                    a["abstract"] = [["", oa[a["doi"]]]]
        ok = [a for a in arts if a["abstract"]]
        log(f"  {title}: 척추 논문 {len(arts)}편 중 초록 확보 {len(ok)}편")
        found.update({a["id"]: a for a in ok})
    return found


# ============================================================
# 한글 요약 (Gemini 무료 API)
# ============================================================
KO_PROMPT = """다음 척추 관련 의학 논문의 초록을 척추 전문의가 아침에 훑어볼 수 있게 한국어로 요약하라.
반드시 아래 4줄 형식으로만 출력하라. 각 줄은 1~2문장, '~했다/~이다' 체로 쓴다.
배경: 연구를 한 이유와 목적
방법: 연구 설계, 대상과 수, 비교군·주요 측정 항목
결과: 핵심 결과 (중요한 수치·통계 포함)
결론: 저자의 결론과 임상적 의미
- 의학 용어는 한국어로 쓰되 필요하면 괄호 안에 영어 병기
- 초록에 없는 내용은 지어내지 말고, 해당 정보가 없으면 '초록에 기재 없음'이라고 쓴다
- 위 4줄 외에 다른 말은 출력하지 않는다

제목: {title}

초록:
{abstract}"""
GEMINI = "https://generativelanguage.googleapis.com/v1beta/"


def gemini_models():
    """이 키로 쓸 수 있는 텍스트 모델을 '가벼운 최신 Flash' 순으로"""
    if cfg("GEMINI_MODEL"):
        return [cfg("GEMINI_MODEL")]
    req = urllib.request.Request(GEMINI + "models?pageSize=200",
                                 headers={"x-goog-api-key": cfg("GEMINI_API_KEY")})
    with urllib.request.urlopen(req, timeout=60) as r:
        models = json.loads(r.read()).get("models", [])
    bad = ("preview", "exp", "image", "tts", "audio", "live", "embedding", "vision", "thinking")
    names = [m["name"].split("/")[-1] for m in models
             if "generateContent" in m.get("supportedGenerationMethods", [])
             and "flash" in m["name"] and not any(b in m["name"] for b in bad)]
    def key(n):
        ver = [int(x) for x in re.findall(r"(\d+)", n.split("flash")[0])] or [0]
        return (0 if "lite" in n else 1, [-v for v in ver], n.endswith("latest"))
    names.sort(key=key)
    return names


def gemini(prompt, models):
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                       "generationConfig": {"temperature": 0.3, "maxOutputTokens": 4096}}).encode()
    for model in list(models):
        for attempt in range(3):
            try:
                req = urllib.request.Request(GEMINI + f"models/{model}:generateContent", data=body, headers={
                    "x-goog-api-key": cfg("GEMINI_API_KEY"), "content-type": "application/json"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    res = json.loads(r.read())
                parts = (res.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                if text:
                    return text
                break
            except urllib.error.HTTPError as e:
                if e.code == 429:              # 무료 등급 분당 제한 → 잠깐 쉬었다가 다시
                    time.sleep(35)
                    continue
                log(f"  {model}: {e.code} → 다른 모델 시도")
                models.remove(model)           # 이 키로 못 쓰는 모델은 이후 건너뜀
                break
            except Exception as e:
                log(f"  {model}: {e}")
                time.sleep(10)
    return ""


def add_summaries(arts):
    """한글 요약이 없는 논문에만 붙임. 새로 붙인 게 있으면 True"""
    todo = [a for a in arts if not a.get("ko")]
    if not todo:
        return False
    if not cfg("GEMINI_API_KEY"):
        log("GEMINI_API_KEY가 없어 한글 요약은 건너뜁니다.")
        return False
    try:
        models = gemini_models()
    except Exception as e:
        log("Gemini 모델 목록을 못 받음:", e)
        return False
    log("요약 모델 후보:", ", ".join(models[:4]) or "없음")
    changed = False
    for i, a in enumerate(todo):
        if not models:
            break
        if i:
            time.sleep(13)                     # 무료 등급: 분당 5회 안쪽으로
        abstract = "\n".join(f"{l}: {t}" if l else t for l, t in a["abstract"])
        a["ko"] = gemini(KO_PROMPT.format(title=a["title"], abstract=abstract), models)
        changed = changed or bool(a["ko"])
    log(f"한글 요약 {sum(1 for a in arts if a.get('ko'))}/{len(arts)}편")
    return changed


# ============================================================
# 고르기
# ============================================================
def used_ids(exclude_day=None):
    ids = set()
    for f in (SITE / "data").glob("*.json"):
        if f.stem != exclude_day:
            ids.update(a["id"] for a in json.loads(f.read_text())["articles"])
    return ids


def pick(n, history):
    today = datetime.now(KST).date()
    y, m = today.year, today.month
    cache_file = ROOT / "extra_issn_cache.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    pool, extra, months = [], {}, []
    for _ in range(MAX_MONTHS_BACK + 1):
        months.append(f"{y}-{m:02d}")
        log(f"{y}-{m:02d}호 검색 중…")
        pm = pubmed_month(y, m)
        ex = extra_month(y, m, cache)
        extra.update(ex)
        pool += [i for i in pm + list(ex) if i not in history and i not in pool]
        log(f"  PubMed {len(pm)}편 + 기타 {len(ex)}편 → 아직 안 실린 후보 {len(pool)}편")
        if len(pool) >= n + 5:
            break
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    cache_file.write_text(json.dumps(cache, ensure_ascii=False, indent=1))

    random.shuffle(pool)
    chosen = []
    while pool and len(chosen) < n:      # 초록이 비어 있는 경우를 대비해 조금 넉넉히 가져옴
        k = n - len(chosen) + 3
        batch, pool = pool[:k], pool[k:]
        details = pubmed_fetch([i[5:] for i in batch if i.startswith("pmid:")])
        details.update({i: extra[i] for i in batch if i in extra})
        chosen += [details[i] for i in batch if i in details][: n - len(chosen)]
    return chosen, months


MANIFEST = {
    "name": "Spine Daily 10", "short_name": "Spine 10", "lang": "ko",
    "start_url": "./", "scope": "./", "display": "standalone",
    "background_color": "#0a1a33", "theme_color": "#0a1a33",
    "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}],
}
# 네트워크 우선, 오프라인이면 마지막으로 본 페이지를 보여줌
SW_JS = """const C='spine-daily-v2';
self.addEventListener('install',e=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',e=>{if(e.request.method!=='GET')return;
e.respondWith(fetch(e.request).then(r=>{const c=r.clone();caches.open(C).then(x=>x.put(e.request,c));return r})
.catch(()=>caches.match(e.request)))});
"""
ICONS = {
    "icon-512.png": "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",
    "icon-192.png": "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",
    "icon-180.png": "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",
}


def write_app_files():
    (SITE / "manifest.webmanifest").write_text(json.dumps(MANIFEST, ensure_ascii=False, indent=1))
    (SITE / "sw.js").write_text(SW_JS)
    for name, b64 in ICONS.items():
        (SITE / name).write_bytes(base64.b64decode(b64))


# ============================================================
# 웹 앱 화면
# ============================================================
ACCENTS = ["#3b82f6", "#14b8a6", "#8b5cf6", "#f59e0b", "#ef4444",
           "#06b6d4", "#22c55e", "#ec4899", "#6366f1", "#f97316"]

CSS = """
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;min-height:100vh;color:#0f172a;
font:15px/1.55 "Pretendard","Apple SD Gothic Neo","Malgun Gothic",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
background:
 radial-gradient(900px 520px at 8% -8%,rgba(59,130,246,.55),transparent 60%),
 radial-gradient(800px 480px at 105% 5%,rgba(20,184,166,.45),transparent 60%),
 radial-gradient(900px 700px at 50% 115%,rgba(139,92,246,.40),transparent 60%),
 linear-gradient(160deg,#0a1a33 0%,#11305a 55%,#0b2547 100%);
background-attachment:fixed}
body:before{content:"";position:fixed;inset:0;pointer-events:none;opacity:.07;
background-image:radial-gradient(#fff 1px,transparent 1px);background-size:22px 22px}
.wrap{position:relative;max-width:1480px;margin:0 auto;padding:34px 22px 50px}
header{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;color:#fff;margin-bottom:26px}
.eyebrow{font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:#93c5fd;font-weight:600}
h1{margin:4px 0 2px;font-size:34px;line-height:1.15;font-weight:800;letter-spacing:-.02em}
h1 a{color:inherit;text-decoration:none}
.sub{color:#cbd5e1;font-size:15px}
.pills{display:flex;gap:8px;flex-wrap:wrap}
.pill{display:inline-flex;align-items:center;gap:6px;padding:8px 14px;border-radius:999px;font-size:14px;
color:#e2e8f0;text-decoration:none;background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.18);
backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);transition:background .15s}
.pill:hover{background:rgba(255,255,255,.20)}
.pill.off{opacity:.35;pointer-events:none}
.grid{display:grid;gap:16px;grid-template-columns:repeat(5,minmax(0,1fr))}
@media(max-width:1280px){.grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:900px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:560px){.grid{grid-template-columns:1fr}h1{font-size:28px}.wrap{padding:24px 14px 40px}.card{min-height:0}}
.card{all:unset;box-sizing:border-box;cursor:pointer;display:flex;flex-direction:column;gap:10px;min-height:260px;
padding:18px 18px 16px;border-radius:18px;background:rgba(255,255,255,.94);position:relative;overflow:hidden;
box-shadow:0 10px 30px rgba(2,8,23,.28);transition:transform .18s ease,box-shadow .18s ease}
.card:before{content:"";position:absolute;left:0;top:0;right:0;height:4px;background:var(--c)}
.card:hover,.card:focus-visible{transform:translateY(-4px);box-shadow:0 16px 40px rgba(2,8,23,.38)}
.card:focus-visible{outline:3px solid #93c5fd;outline-offset:2px}
.top{display:flex;align-items:center;justify-content:space-between;gap:8px}
.num{font-size:26px;font-weight:800;color:var(--c);letter-spacing:-.03em;line-height:1}
.jr{font-size:11.5px;font-weight:600;padding:4px 9px;border-radius:999px;color:var(--c);
background:color-mix(in srgb,var(--c) 12%,transparent);max-width:70%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ttl{font-size:15.5px;font-weight:700;line-height:1.4;color:#0f172a;
display:-webkit-box;-webkit-line-clamp:6;-webkit-box-orient:vertical;overflow:hidden}
.au{margin-top:auto;font-size:12.5px;color:#64748b}
.more{font-size:13px;font-weight:600;color:var(--c)}
footer{margin-top:34px;color:#94a3b8;font-size:12px;text-align:center;line-height:1.7}
/* 팝업 */
.ov{position:fixed;inset:0;z-index:20;display:none;align-items:center;justify-content:center;padding:20px;
background:rgba(2,8,23,.62);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}
.ov.on{display:flex}
.panel{position:relative;width:min(780px,100%);max-height:88vh;overflow:auto;background:#fff;border-radius:22px;
padding:26px 28px 22px;box-shadow:0 30px 80px rgba(0,0,0,.45)}
.panel:before{content:"";position:sticky;display:block;top:-26px;margin:-26px -28px 18px;height:6px;background:var(--c)}
.x{position:absolute;top:14px;right:14px;width:36px;height:36px;border-radius:50%;border:0;cursor:pointer;
background:#f1f5f9;color:#334155;font-size:20px;line-height:36px}
.p-top{display:flex;gap:10px;align-items:center;margin-bottom:8px}
.p-ttl{font-size:21px;line-height:1.35;font-weight:800;margin:0 40px 6px 0;color:#0f172a}
.p-meta{color:#64748b;font-size:13.5px;margin-bottom:14px}
.p-abs p{margin:0 0 10px;font-size:15.5px;line-height:1.7;color:#1e293b}
.p-abs b{color:var(--c)}
.p-ko{margin-top:6px;padding:14px 16px;border-radius:14px;background:color-mix(in srgb,var(--c) 9%,transparent);
border:1px solid color-mix(in srgb,var(--c) 22%,transparent)}
.p-ko:empty{display:none}
.p-ko b{display:block;font-size:12.5px;color:var(--c);margin-bottom:4px;letter-spacing:.02em}
.p-ko p{margin:0 0 6px;font-size:15.5px;line-height:1.7;color:#1e293b;display:flex;gap:10px}.p-ko p:last-child{margin:0}
.p-ko i{font-style:normal;font-weight:700;color:var(--c);flex:0 0 auto;min-width:34px}
.p-foot{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-top:18px;padding-top:14px;border-top:1px solid #e2e8f0}
.btn{border:0;cursor:pointer;padding:9px 14px;border-radius:10px;background:#f1f5f9;color:#334155;font-size:14px;font-weight:600}
.btn.go{background:var(--c);color:#fff;text-decoration:none}
@media(max-width:560px){.ov{padding:0;align-items:flex-end}.panel{max-height:92vh;border-radius:22px 22px 0 0;padding:22px 18px 18px}
.panel:before{top:-22px;margin:-22px -18px 16px}.p-ttl{font-size:19px}}
/* 지난 날짜 */
.months{display:grid;gap:16px;grid-template-columns:repeat(auto-fill,minmax(300px,1fr))}
.month{background:rgba(255,255,255,.94);border-radius:18px;padding:18px;box-shadow:0 10px 30px rgba(2,8,23,.28)}
.month h2{margin:0 0 10px;font-size:18px}
.month a{display:inline-block;margin:0 6px 8px 0;padding:6px 11px;border-radius:10px;background:#eff6ff;color:#1d4ed8;
text-decoration:none;font-size:14px;font-weight:600}
@media(prefers-color-scheme:dark){
.card,.month{background:rgba(15,23,42,.88);box-shadow:0 10px 30px rgba(0,0,0,.45)}
.ttl,.month h2{color:#e2e8f0}.au{color:#94a3b8}.month a{background:#1e293b;color:#93c5fd}
.panel{background:#0f172a}.p-ttl{color:#f1f5f9}.p-abs p{color:#cbd5e1}.p-meta{color:#94a3b8}
.btn,.x{background:#1e293b;color:#cbd5e1}.p-ko p{color:#e2e8f0}.p-foot{border-color:#1e293b}}
"""

JS = """
const D=JSON.parse(document.getElementById('data').textContent),A=%s;
const ov=document.getElementById('ov'),pn=ov.querySelector('.panel');let cur=-1;
function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function show(i){cur=(i+D.length)%%D.length;const a=D[cur];pn.style.setProperty('--c',A[cur%%A.length]);
pn.querySelector('.num').textContent=String(cur+1).padStart(2,'0');
pn.querySelector('.jr').textContent=a.journal;pn.querySelector('.p-ttl').textContent=a.title;
pn.querySelector('.p-meta').textContent=[a.year,a.authors].filter(Boolean).join(' · ');
pn.querySelector('.p-abs').innerHTML=a.abstract.map(([l,t])=>'<p>'+(l?'<b>'+esc(l)+'.</b> ':'')+esc(t)+'</p>').join('');
pn.querySelector('.p-ko').innerHTML=a.ko?'<b>한글 요약 · AI</b>'+a.ko.split(/\\n+/).filter(x=>x.trim()).map(x=>{const m=x.replace(/^[-*\\s]+/,'').replace(/\\*\\*/g,'').match(/^(배경|방법|결과|결론)\\s*[:：]\\s*(.*)$/);return m?'<p><i>'+m[1]+'</i>'+esc(m[2])+'</p>':'<p>'+esc(x)+'</p>'}).join(''):'';pn.querySelector('.go').href=a.url;ov.classList.add('on');document.body.style.overflow='hidden';pn.scrollTop=0}
function hide(){ov.classList.remove('on');document.body.style.overflow=''}
document.querySelectorAll('.card').forEach((c,i)=>c.addEventListener('click',()=>show(i)));
ov.addEventListener('click',e=>{if(e.target===ov)hide()});
ov.querySelector('.x').onclick=hide;ov.querySelector('.prev').onclick=()=>show(cur-1);ov.querySelector('.next').onclick=()=>show(cur+1);
document.addEventListener('keydown',e=>{if(!ov.classList.contains('on'))return;
if(e.key==='Escape')hide();if(e.key==='ArrowLeft')show(cur-1);if(e.key==='ArrowRight')show(cur+1)});
"""

MODAL = """<div class="ov" id="ov" role="dialog" aria-modal="true"><div class="panel">
<button class="x" aria-label="닫기">×</button>
<div class="p-top"><span class="num"></span><span class="jr"></span></div>
<h2 class="p-ttl"></h2><div class="p-meta"></div><div class="p-abs"></div><div class="p-ko"></div>
<div class="p-foot"><div><button class="btn prev">← 이전</button> <button class="btn next">다음 →</button></div>
<a class="btn go" target="_blank" rel="noopener">원문 보기 ↗</a></div></div></div>"""


def kdate(d):
    dt = datetime.strptime(d, "%Y-%m-%d")
    return f"{dt.year}년 {dt.month}월 {dt.day}일 {'월화수목금토일'[dt.weekday()]}요일"


def page(title, header_html, body, rel="", script=""):
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{escape(title)}</title>
<link rel="manifest" href="{rel}manifest.webmanifest"><meta name="theme-color" content="#0a1a33">
<link rel="icon" href="{rel}icon-192.png"><link rel="apple-touch-icon" href="{rel}icon-180.png">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Spine 10">
<style>{CSS}</style></head><body><div class="wrap">
<header>{header_html}</header>
{body}
</div>{script}
<script>if('serviceWorker' in navigator){{navigator.serviceWorker.register('{rel}sw.js').catch(()=>{{}})}}</script>
</body></html>"""


def day_page(d, arts, prev_d, next_d, rel):
    cards = []
    for i, a in enumerate(arts):
        c = ACCENTS[i % len(ACCENTS)]
        cards.append(f"""<button class="card" style="--c:{c}">
<div class="top"><span class="num">{i + 1:02d}</span><span class="jr">{escape(a['journal'])}</span></div>
<div class="ttl">{escape(a['title'])}</div>
<div class="au">{escape(a['year'])} · {escape(a['authors'])}</div>
<div class="more">초록 보기 →</div></button>""")
    def pill(day, label):
        return (f'<a class="pill" href="{rel}days/{day}.html">{label}</a>' if day
                else f'<span class="pill off">{label}</span>')
    header = f"""<div><h1><a href="{rel}index.html">{escape(SITE_TITLE)}</a></h1><div class="sub">{kdate(d)}</div></div>
<div class="pills">{pill(prev_d, '← 전날')}{pill(next_d, '다음날 →')}
<a class="pill" href="{rel}archive.html">Archive</a></div>"""
    data = json.dumps([{k: a.get(k, "") for k in ("title", "journal", "year", "authors", "abstract", "url", "ko")}
                       for a in arts], ensure_ascii=False).replace("</", "<\\/")
    script = (f'<script id="data" type="application/json">{data}</script>'
              f"<script>{JS % json.dumps(ACCENTS)}</script>")
    return page(f"{SITE_TITLE} · {d}", header, f'<div class="grid">{"".join(cards)}</div>{MODAL}', rel, script)


def build_site():
    write_app_files()
    days = sorted(f.stem for f in (SITE / "data").glob("*.json"))
    (SITE / "days").mkdir(parents=True, exist_ok=True)
    for i, d in enumerate(days):
        arts = json.loads((SITE / "data" / f"{d}.json").read_text())["articles"]
        prev_d = days[i - 1] if i > 0 else None
        next_d = days[i + 1] if i + 1 < len(days) else None
        (SITE / "days" / f"{d}.html").write_text(day_page(d, arts, prev_d, next_d, "../"))
        if next_d is None:
            (SITE / "index.html").write_text(day_page(d, arts, prev_d, None, ""))
    by_month = {}
    for d in reversed(days):
        by_month.setdefault(d[:7], []).append(d)
    body = '<div class="months">' + "".join(
        f'<div class="month"><h2>{int(mo[:4])}년 {int(mo[5:])}월</h2>'
        + "".join(f'<a href="days/{d}.html">{int(d[8:])}일</a>' for d in ds) + "</div>"
        for mo, ds in by_month.items()) + "</div>"
    header = f"""<div><h1><a href="index.html">{escape(SITE_TITLE)}</a></h1><div class="sub">Archive</div></div>
<div class="pills"><a class="pill" href="index.html">Today →</a></div>"""
    (SITE / "archive.html").write_text(page(f"{SITE_TITLE} · 지난 날짜", header, body))


# ============================================================
# 휴대폰 알림 (ntfy — 무료 알림 앱)
# ============================================================
def notify(d, arts):
    topic = cfg("NTFY_TOPIC")
    if not topic:
        return
    lines = [f"{i}. {a['title'][:70]}{'…' if len(a['title']) > 70 else ''}" for i, a in enumerate(arts[:3], 1)]
    msg = {"topic": topic, "title": f"{SITE_TITLE} · {kdate(d)}",
           "message": "\n".join(lines) + (f"\n+{len(arts) - 3}" if len(arts) > 3 else ""),
           "tags": ["books"]}
    if cfg("SITE_URL"):
        msg["click"] = cfg("SITE_URL")
    try:
        http("https://ntfy.sh/", data=json.dumps(msg, ensure_ascii=False).encode(), retries=3)
        log("휴대폰 알림 보냄")
    except Exception as e:
        log("알림 실패:", e)


# ============================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="저장 없이 화면에만 출력")
    ap.add_argument("--force", action="store_true", help="오늘 것을 이미 뽑았어도 다시 뽑기")
    args = ap.parse_args()

    d = datetime.now(KST).strftime("%Y-%m-%d")
    out = SITE / "data" / f"{d}.json"
    if out.exists() and not (args.force or args.dry_run):
        log(f"{d}는 이미 뽑았습니다. 빠진 한글 요약만 채우고 페이지를 다시 만듭니다.")
        data = json.loads(out.read_text())
        if add_summaries(data["articles"]):
            out.write_text(json.dumps(data, ensure_ascii=False, indent=1))
        build_site()
        return

    arts, months = pick(N_ARTICLES, used_ids(exclude_day=d))
    if not arts:
        sys.exit("고를 논문이 없습니다.")
    if args.dry_run:
        for i, a in enumerate(arts, 1):
            print(f"[{i}] {a['title']}\n    {a['journal']} {a['year']} · {a['authors']}\n    {a['url']}")
        return

    add_summaries(arts)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"date": d, "months": months, "articles": arts},
                              ensure_ascii=False, indent=1))
    build_site()
    log(f"{d}: {len(arts)}편 저장, 사이트 갱신 완료")
    notify(d, arts)


if __name__ == "__main__":
    main()
