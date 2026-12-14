#!/usr/bin/env python3
"""
spine_abstracts.py — 척추 논문 오늘의 초록 10편

매일 한 번 실행하면:
  1) 이번 달 호(출판일 기준) 척추 논문 중 10편을 무작위로 골라
  2) docs/ 폴더에 웹페이지를 만들고 (GitHub Pages가 이 폴더를 그대로 공개)
  3) SMTP_PASSWORD가 설정돼 있으면 메일로도 보냅니다.

- 한 번 올린 논문은 다시 고르지 않습니다 (docs/data/*.json 이 곧 기록).
- 같은 날 두 번 실행해도 새로 뽑지 않습니다 (--force 로 다시 뽑기).
- 표준 라이브러리만 사용 (pip 설치 필요 없음).
- 메일 주소·비밀번호는 파일에 적지 말고 환경변수(GitHub Secrets)로 넣으세요.

  미리보기만:  python spine_abstracts.py --dry-run
  실제 실행:   python spine_abstracts.py
"""
import argparse
import calendar
import json
import os
import random
import re
import smtplib
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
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

# 아래 값은 모두 환경변수(GitHub Secrets)로 넣습니다. 비워두면 기본값 사용.
DEFAULTS = {
    "SMTP_HOST": "smtp.gmail.com",
    "SMTP_PORT": "465",
}
# EMAIL_TO, EMAIL_FROM, SMTP_USER, SMTP_PASSWORD : 메일(선택). SMTP_PASSWORD 없으면 메일 생략
# SITE_URL       : 예) https://spine-daily.netlify.app  (메일 속 링크용)
# CONTACT_EMAIL  : Crossref/OpenAlex/NCBI에 알려줄 연락처(선택, 있으면 더 안정적)
# NCBI_API_KEY   : 선택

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


# ============================================================
# 웹사이트
# ============================================================
CSS = """
:root{--fg:#1d2433;--muted:#6b7280;--line:#e5e7eb;--accent:#1f5fa8;--bg:#fafaf8;--card:#fff}
@media(prefers-color-scheme:dark){:root{--fg:#e6e6e6;--muted:#9aa0a6;--line:#2e3440;--accent:#7fb0ff;--bg:#16181d;--card:#1e2128}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:16px/1.6 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic","Segoe UI",sans-serif}
.wrap{max-width:780px;margin:0 auto;padding:28px 18px 60px}
header{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}
h1{font-size:24px;margin:0}h1 a{color:inherit;text-decoration:none}
.date{color:var(--muted);margin:4px 0 14px}
nav a,.nav a{color:var(--accent);text-decoration:none;font-size:15px}
.nav{display:flex;justify-content:space-between;margin:18px 0}
.tools{text-align:right;margin-bottom:6px}.tools button{background:none;border:1px solid var(--line);
color:var(--muted);border-radius:6px;padding:4px 10px;cursor:pointer;font-size:13px}
details{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:10px 0}
summary{cursor:pointer;list-style:none}summary::-webkit-details-marker{display:none}
.no{font-size:12px;color:var(--muted)}.t{font-weight:600;font-size:17px;line-height:1.4;margin:2px 0 4px}
.meta{font-size:13px;color:var(--muted)}.meta i{color:var(--fg)}
.abs{font-size:15px;margin-top:10px;border-top:1px solid var(--line);padding-top:8px}
.abs p{margin:6px 0}.link{font-size:14px;margin-top:8px}.link a{color:var(--accent)}
.month{margin-top:22px}.month h2{font-size:17px;margin:0 0 6px}
.month a{display:inline-block;margin:3px 10px 3px 0;color:var(--accent);text-decoration:none}
footer{margin-top:40px;color:var(--muted);font-size:12px}
"""


def page(title, body, rel=""):
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title><style>{CSS}</style></head><body><div class="wrap">
<header><h1><a href="{rel}index.html">{escape(SITE_TITLE)}</a></h1>
<nav><a href="{rel}archive.html">지난 날짜 보기</a></nav></header>
{body}
<footer>매일 아침 7시(KST) 척추 관련 저널의 이번 달 호에서 무작위로 {N_ARTICLES}편을 고릅니다.
한 번 실린 논문은 다시 실리지 않습니다. 초록 출처: PubMed · Crossref · OpenAlex.
저작권은 각 저자와 출판사에 있으며, 전문은 원문 링크에서 확인하세요.</footer>
</div><script>function toggleAll(o){{document.querySelectorAll('details').forEach(d=>d.open=o)}}</script>
</body></html>"""


def day_body(d, arts, prev_d, next_d, rel):
    cards = []
    for i, a in enumerate(arts, 1):
        abs_html = "".join(f"<p><b>{escape(l)}.</b> {escape(t)}</p>" if l else f"<p>{escape(t)}</p>"
                           for l, t in a["abstract"])
        cards.append(f"""<details><summary><div class="no">{i} / {len(arts)}</div>
<div class="t">{escape(a['title'])}</div>
<div class="meta"><i>{escape(a['journal'])}</i> {escape(a['year'])} · {escape(a['authors'])}</div></summary>
<div class="abs">{abs_html}</div>
<div class="link"><a href="{escape(a['url'])}" target="_blank" rel="noopener">원문 보기 →</a></div></details>""")
    nav = ('<div class="nav"><span>'
           + (f'<a href="{rel}days/{prev_d}.html">← {prev_d}</a>' if prev_d else "")
           + "</span><span>"
           + (f'<a href="{rel}days/{next_d}.html">{next_d} →</a>' if next_d else "")
           + "</span></div>")
    wd = "월화수목금토일"[datetime.strptime(d, "%Y-%m-%d").weekday()]
    return (f'<p class="date">{d} ({wd}) · 제목을 누르면 초록이 펼쳐집니다</p>'
            '<div class="tools"><button onclick="toggleAll(true)">모두 펼치기</button> '
            '<button onclick="toggleAll(false)">모두 접기</button></div>'
            + "".join(cards) + nav)


def build_site():
    days = sorted(f.stem for f in (SITE / "data").glob("*.json"))
    (SITE / "days").mkdir(parents=True, exist_ok=True)
    for i, d in enumerate(days):
        arts = json.loads((SITE / "data" / f"{d}.json").read_text())["articles"]
        prev_d = days[i - 1] if i > 0 else None
        next_d = days[i + 1] if i + 1 < len(days) else None
        (SITE / "days" / f"{d}.html").write_text(
            page(f"{SITE_TITLE} · {d}", day_body(d, arts, prev_d, next_d, "../"), "../"))
        if next_d is None:
            (SITE / "index.html").write_text(page(SITE_TITLE, day_body(d, arts, prev_d, None, "")))
    by_month = {}
    for d in reversed(days):
        by_month.setdefault(d[:7], []).append(d)
    body = "".join(f'<div class="month"><h2>{mo}</h2>'
                   + "".join(f'<a href="days/{d}.html">{int(d[8:])}일</a>' for d in ds) + "</div>"
                   for mo, ds in by_month.items())
    (SITE / "archive.html").write_text(page(f"{SITE_TITLE} · 지난 날짜", body or "<p>아직 없음</p>"))


# ============================================================
# 메일 (선택)
# ============================================================
def send_email(d, arts):
    msg = EmailMessage()
    msg["Subject"] = f"[{SITE_TITLE}] {d}"
    msg["From"], msg["To"] = cfg("EMAIL_FROM"), cfg("EMAIL_TO")
    lines = [f"{SITE_TITLE} — {d}", cfg("SITE_URL"), ""]
    for i, a in enumerate(arts, 1):
        lines += [f"[{i}] {a['title']}", f"{a['journal']} {a['year']} · {a['authors']}", a["url"], ""]
        lines += [f"{l}: {t}" if l else t for l, t in a["abstract"]] + ["", "-" * 50, ""]
    msg.set_content("\n".join(lines))
    base = (cfg("SITE_URL").rstrip("/") + "/") if cfg("SITE_URL") else ""
    msg.add_alternative(page(d, day_body(d, arts, None, None, base), base)
                        .replace("<details>", "<details open>"), subtype="html")
    port = int(cfg("SMTP_PORT"))
    ctx = ssl.create_default_context()
    smtp = (smtplib.SMTP_SSL(cfg("SMTP_HOST"), port, context=ctx, timeout=60) if port == 465
            else smtplib.SMTP(cfg("SMTP_HOST"), port, timeout=60))
    with smtp as s:
        if port != 465:
            s.starttls(context=ctx)
        s.login(cfg("SMTP_USER") or cfg("EMAIL_FROM"), cfg("SMTP_PASSWORD"))
        s.send_message(msg)


# ============================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="저장·발송 없이 화면에만 출력")
    ap.add_argument("--force", action="store_true", help="오늘 것을 이미 뽑았어도 다시 뽑기")
    args = ap.parse_args()

    d = datetime.now(KST).strftime("%Y-%m-%d")
    out = SITE / "data" / f"{d}.json"
    if out.exists() and not (args.force or args.dry_run):
        log(f"{d}는 이미 뽑았습니다. 페이지만 다시 만듭니다.")
        build_site()
        return

    arts, months = pick(N_ARTICLES, used_ids(exclude_day=d))
    if not arts:
        sys.exit("고를 논문이 없습니다.")
    if args.dry_run:
        for i, a in enumerate(arts, 1):
            print(f"[{i}] {a['title']}\n    {a['journal']} {a['year']} · {a['authors']}\n    {a['url']}")
        return

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"date": d, "months": months, "articles": arts},
                              ensure_ascii=False, indent=1))
    build_site()
    log(f"{d}: {len(arts)}편 저장, 사이트 갱신 완료")
    if cfg("SMTP_PASSWORD") and cfg("EMAIL_TO") and cfg("EMAIL_FROM"):
        send_email(d, arts)
        log("메일 발송 완료")


if __name__ == "__main__":
    main()
