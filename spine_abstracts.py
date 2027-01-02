#!/usr/bin/env python3
"""
spine_abstracts.py — 척추 논문 오늘의 초록 10편

매일 한 번 실행하면:
  1) 후보 척추 논문 중 분야·색인별 몫(GROUP_QUOTA)을 채우고 나머지는 무작위로 10편을 골라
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
LIBRARY_NAME = "가톨릭대 도서관"          # 홈 화면 로그인 버튼
LIBRARY_URL = "https://lib.cuk.ac.kr"
LIBRARY_SESSION_MIN = 120
# 안드로이드 앱(APK) 받는 주소 (GitHub Actions의 Android APK 작업이 Releases에 올림). 비우면 링크를 숨김
ANDROID_APK_URL = "https://github.com/DonghunKim205/spine-daily/releases/latest/download/spine-daily-10.apk"   # 로그인 버튼을 누른 뒤 "로그인됨"으로 표시할 시간(분)
# 도서관 PubMed 입구 (기관 원문 버튼). otool=학교 고유 이름 → PubMed에 원문 찾기 버튼이 붙음
LIBRARY_PUBMED = "https://pubmed.ncbi.nlm.nih.gov/?otool=ikrcumlib"
N_ARTICLES = 10      # 하루에 올릴 초록 수
MAX_MONTHS_BACK = 1  # (예전 방식용, 지금은 안 씀)
# 후보 = ① 출판일이 'MONTHS_BACK달 전 1일 ~ 이번 달 말'인 논문 (12월이면 10/1~12/31, 1월이면 11/1~1/31)
#        ② + 최근 WINDOW_DAYS일 안에 PubMed·Crossref에 새로 올라온 논문
#           (출판일을 연도만 적는 저널(Turk Neurosurg 등)이나 늦게 등록되는 논문도 빠지지 않게)
#   분기·월말 발행 저널(Neurospine, JCJS, JMISST 등)도 호가 나온 뒤 2~3달 동안 후보가 됨. 한 번 나온 논문은 다시 안 나옴.
MONTHS_BACK = 2
WINDOW_DAYS = 30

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
    # 추가 (2026-12): 다학제·종합의학·신경과 주요 저널 — 척추 논문만
    "Medicina (Kaunas)", "Front Surg", "N Engl J Med", "JAMA", "Lancet", "BMJ", "Ann Intern Med", "Nat Med", "JAMA Surg", "Ann Surg", "JAMA Neurol", "Lancet Neurol", "Neurology", "JAMA Netw Open", "Yonsei Med J",
    # 외상·척수손상·뇌졸중 (척추 관련 논문만)
    "Injury", "J Neurotrauma", "Top Spinal Cord Inj Rehabil", "Neurotrauma Rep", "J Trauma Inj", "Trauma Surg Acute Care Open",
    "Neural Regen Res", "Korean J Neurotrauma", "Stroke", "J Stroke",
    # 재활의학·물리치료 (척추 관련 논문만)
    "J Back Musculoskelet Rehabil", "Disabil Rehabil", "Arch Phys Med Rehabil", "Musculoskelet Sci Pract",
    "Am J Phys Med Rehabil", "Physiother Theory Pract", "Musculoskeletal Care", "J Neuroeng Rehabil",
    "Spinal Cord Ser Cases", "PM R", "J Man Manip Ther", "Chiropr Man Therap", "Ann Phys Rehabil Med", "J Rehabil Med",
    # 골다공증 (척추골절 위주 저널만, 척추 관련 논문만)
    "Osteoporos Int", "Arch Osteoporos", "J Bone Miner Res",
    # 스포츠 (척추 관련 논문만)
    "BMC Sports Sci Med Rehabil", "Front Sports Act Living", "J Funct Morphol Kinesiol", "Orthop J Sports Med",
    # 류마티스 (척추 관련 논문만)
    "Clin Rheumatol", "J Rheumatol", "Rheumatology (Oxford)", "RMD Open", "Rheumatol Int", "Ann Rheum Dis", "Arthritis Rheumatol", "Joint Bone Spine",
    # 소아 정형·신경외과 (척추 관련 논문만)
    "J Pediatr Orthop", "Childs Nerv Syst", "J Pediatr Orthop B", "J Neurosurg Pediatr",
    # 신경과 (척추 관련 논문만)
    "Front Neurol", "J Neurol", "BMC Neurol", "Neurol Sci", "Eur J Neurol",
    # 영상 (척추 관련 논문만)
    "AJNR Am J Neuroradiol", "Skeletal Radiol", "Eur J Radiol", "Eur Radiol", "Neuroradiology",
    # 종합·일반외과 (척추 관련 논문만)
    "Front Med (Lausanne)", "BMJ Open", "BMC Surg", "Healthcare (Basel)", "Diagnostics (Basel)", "J Robot Surg", "Ann Med", "J Int Med Res",
    "Eur J Med Res", "BMC Med", "Int J Surg", "Intern Med", "Ir J Med Sci", "Int J Gen Med", "J Korean Med Sci",
    "Biomedicines", "PeerJ", "Life (Basel)", "Med Sci Monit",
    # 외상·응급, 척추 감염 (척추 관련 논문만)
    "J Trauma Acute Care Surg", "Eur J Trauma Emerg Surg", "Am J Emerg Med",
    # 말초신경 포착·손상·수술 (척추·말초신경 논문만)
    "Muscle Nerve", "J Hand Surg Am", "J Hand Surg Eur Vol", "J Peripher Nerv Syst", "J Reconstr Microsurg",
    "Microsurgery", "Clin Neurophysiol", "Hand (N Y)", "J Brachial Plex Peripher Nerve Inj",
    # 종양·방사선종양 (척추·말초신경 논문만)
    "J Neurooncol", "Neuro Oncol", "Neurooncol Adv", "Int J Radiat Oncol Biol Phys", "Pract Radiat Oncol",
    "Radiother Oncol", "J Bone Oncol",
]

# (C) PubMed에 없는 저널 — Crossref에서 가져오고, 초록이 없으면 OpenAlex에서 보충
#     (Crossref 저널명, 척추 전문지 여부, 알고 있는 ISSN 또는 None=자동 검색)
EXTRA_JOURNALS = [
    ("Journal of Minimally Invasive Spine Surgery and Technique", True, "2508-2043"),
    ("Indian Spine Journal", True, None),
    ("Interdisciplinary Neurosurgery", False, "2214-7519"),
    ("Indian Journal of Neurotrauma", False, "0973-0508"),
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

# 하루 10편 고르는 방식: 분야·색인별 몫을 먼저 채우고, 나머지는 전체에서 무작위
#   (그 분야에 남은 후보가 없으면 그 몫도 무작위로 채움). 색인은 2026-12 Web of Science 기준.
JOURNAL_GROUPS = {
    "SS": ("척추 SCIE", [
        "Eur Spine J", "Spine (Phila Pa 1976)", "Global Spine J", "Spine J", "J Neurosurg Spine",
        "Clin Spine Surg", "Neurospine", "Spinal Cord", "J Spinal Cord Med", "JOR Spine"]),
    "SE": ("척추 ESCI", [
        "Spine Deform", "Int J Spine Surg", "Asian Spine J", "N Am Spine Soc J", "Spine Surg Relat Res",
        "J Spine Surg", "J Craniovertebr Junction Spine", "Spinal Cord Ser Cases", "Top Spinal Cord Inj Rehabil",
        "Journal of Minimally Invasive Spine Surgery and Technique", "Indian Spine Journal"]),
    "NS": ("신경외과 SCIE", [
        "World Neurosurg", "Neurosurgery", "J Neurosurg", "J Clin Neurosci", "Acta Neurochir (Wien)",
        "Clin Neurol Neurosurg", "Oper Neurosurg", "Neurosurg Rev", "Neurosurg Focus", "Br J Neurosurg",
        "Neurol India", "Turk Neurosurg", "J Neurol Surg A Cent Eur Neurosurg", "Neurochirurgie",
        "J Korean Neurosurg Soc", "J Neurosurg Sci", "Neurosurg Clin N Am", "Neurol Med Chir (Tokyo)",
        "J Neurosurg Pediatr", "Childs Nerv Syst"]),
    "NE": ("신경외과 ESCI", [
        "Brain Spine", "World Neurosurg X", "Chin Neurosurg J", "J Neurol Surg Rep", "J Neurosurg Case Lessons",
        "Neurosurg Pract", "Korean J Neurotrauma", "Interdisciplinary Neurosurgery", "Indian Journal of Neurotrauma",
        "Arquivos Brasileiros de Neurocirurgia", "Indian Journal of Neurosurgery", "Egyptian Journal of Neurosurgery"]),
    "OS": ("정형외과 SCIE", [
        "BMC Musculoskelet Disord", "J Orthop Surg Res", "Orthop Surg", "J Am Acad Orthop Surg", "J Orthop Sci",
        "J Bone Joint Surg Am", "Int Orthop", "Arch Orthop Trauma Surg", "Orthop Traumatol Surg Res",
        "Acta Chir Orthop Traumatol Cech", "Acta Orthop", "Acta Orthop Belg", "Acta Orthop Traumatol Turc",
        "Acta Ortop Bras", "Bone Joint J", "Clin Orthop Relat Res", "Clin Orthop Surg", "Curr Rev Musculoskelet Med",
        "EFORT Open Rev", "Geriatr Orthop Surg Rehabil", "HSS J", "Indian J Orthop", "Jt Dis Relat Surg",
        "J Orthop Surg (Hong Kong)", "J Orthop Traumatol", "Oper Orthop Traumatol", "Orthopadie (Heidelb)",
        "Orthop Clin North Am", "Orthopedics", "Z Orthop Unfall", "J Pediatr Orthop", "J Pediatr Orthop B",
        "Orthop J Sports Med"]),
    "OE": ("정형외과 ESCI", [
        "J Orthop", "J Am Acad Orthop Surg Glob Res Rev", "Adv Orthop", "Arch Bone Jt Surg", "Bone Jt Open",
        "Bull Hosp Jt Dis (2013)", "Case Rep Orthop", "Eur J Orthop Surg Traumatol", "JBJS Essent Surg Tech",
        "JB JS Open Access", "JBJS Rev", "Malays Orthop J", "Orthop Res Rev", "Orthop Rev (Pavia)",
        "Rev Bras Ortop (Sao Paulo)", "SICOT J", "World J Orthop", "Minerva Orthopedics", "Techniques in Orthopaedics",
        "Current Orthopaedic Practice", "Journal of Musculoskeletal Surgery and Research",
        "Journal of Orthopaedics, Trauma and Rehabilitation", "Operative Techniques in Orthopaedics",
        "Traumatology and Orthopedics of Russia"]),
}
GROUP_QUOTA = [("SS", 2), ("SE", 1), ("NS", 1), ("OS", 1), ("NE", 1), ("OE", 1)]   # 나머지 3편은 전체 무작위
OTHER_GROUP = "기타 (종합·신경과·재활·통증·말초신경·종양 등)"


def _jkey(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())


_GKEYS = {_jkey(j): g for g, (_, js) in JOURNAL_GROUPS.items() for j in js}


def journal_group(name):
    """PubMed 저널 약어나 Crossref 저널 이름 → 분야 코드 (없으면 'X')"""
    return _GKEYS.get(_jkey(name), "X")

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
# 말초신경 질환·손상·수술 (MeSH 주제어)
PN_MESH = ["Nerve Compression Syndromes", "Peripheral Nerve Injuries", "Mononeuropathies",
              "Brachial Plexus Neuropathies", "Nerve Transfer", "Peripheral Nervous System Neoplasms",
              "Nerve Sheath Neoplasms", "Peripheral Nervous System Diseases/surgery", "Peripheral Nerves/surgery"]
# 말초신경 제목 용어
PN_NOT_TITLE = ["laryngeal", "facial nerve", "optic nerve", "trigeminal", "lingual nerve", "alveolar nerve",
                "phrenic", "vagus", "vagal", "cavernous nerve", "hypoglossal", "accessory nerve", "cochlear",
                "vestibular", "auditory", "olfactory", "retina*", "corneal", "dental", "mandibular", "thyroid*",
                "parotid*", "cardiac", "prostatectomy", "hysterectomy", "optic", "ocular", "cranial nerve",
                "microvascular decompression", "nerve block*", "plexus block*", "interscalene", "supraclavicular block"]
PN_TITLE_TERMS = [
    "peripheral nerve injur*", "peripheral nerve surg*", "peripheral nerve repair", "peripheral nerve regenerat*",
    "peripheral nerve tumo*", "peripheral nerve sheath", "nerve injur*", "nerve repair", "nerve transfer*",
    "nerve graft*", "nerve conduit*", "nerve entrapment", "entrapment neuropath*", "compression neuropath*",
    "carpal tunnel", "cubital tunnel", "tarsal tunnel", "radial tunnel", "Guyon", "thoracic outlet",
    "meralgia paresthetica", "pronator syndrome", "piriformis syndrome", "neurolysis", "brachial plexus",
    "lumbosacral plexus", "ulnar neuropath*", "median neuropath*", "peroneal neuropath*", "fibular neuropath*",
    "ulnar nerve", "median nerve", "radial nerve", "peroneal nerve", "common fibular nerve", "sciatic nerve",
    "schwannoma*", "neurofibroma*", "nerve sheath tumo*", "neuroma*",
]
# 뇌혈관(척추동맥 박리·동맥류 등) 논문: PubMed는 따로 검색해 빼고, Crossref는 제목으로 뺌
NEUROVASC_TITLE = ["vertebral artery dissection", "vertebral artery aneurysm", "vertebral artery stenosis",
                   "vertebral artery occlusion", "vertebral artery stent", "vertebrobasilar", "basilar artery", "flow diverter",
                   "flow diversion", "intracranial aneurysm", "dissecting aneurysm"]
NOT_SPINE_TITLE = ["spinocerebellar", "Friedreich", "vestibular schwannoma", "acoustic neuroma", "spinal anesthesia", "spinal anaesthesia", "spinal muscular atrophy",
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
def http(url, data=None, retries=6, pause=0.4):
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
            if e.code == 429:            # 요청이 많다고 거절하면 더 오래 쉬었다가 다시
                time.sleep(15 * (i + 1))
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
# 척추가 '측정 부위'로만 나오는 논문이 많은 저널: 척추골절·척추 수술·변형 논문만 받음
FRACTURE_ONLY_JOURNALS = ["Bone", "J Clin Densitom"]
# 척추 전문지가 아닌 저널에서는 운동신경 질환(루게릭병·척수성 근위축증 등) 논문을 뺌
#   (단, 측만·유합·척수병증·신경근병증·협착 등 척추 질환과 함께 다룬 논문은 남김)
MND_TERMS = ('("Motor Neuron Disease"[mh] OR amyotrophic[tiab] OR "motor neuron disease"[tiab] OR "motor neurone disease"[tiab]'
             ' OR "motor neuron diseases"[tiab] OR "spinal muscular atrophy"[tiab] OR spinobulbar[tiab] OR bulbospinal[tiab]'
             ' OR "Kennedy disease"[tiab])')
MND_KEEP = ('(scoliosis[tiab] OR kyphosis[tiab] OR "spinal fusion"[tiab] OR "spine surgery"[tiab] OR "spinal surgery"[tiab]'
            ' OR myelopathy[tiab] OR radiculopathy[tiab] OR spondyl*[tiab] OR stenosis[tiab] OR "disc herniation"[tiab]'
            ' OR "Spinal Fusion"[mh] OR "Spinal Curvatures"[mh] OR "Spinal Stenosis"[mh] OR "Radiculopathy"[mh]'
            ' OR "Spinal Cord Compression"[mh] OR "Spondylosis"[mh])')
EXCLUDE_RULES_A = [f"({MND_TERMS} NOT {MND_KEEP})"]
# 건선성·반응성·소아 관절염은 PubMed 분류상 '척추 질환' 아래라 걸려 들어옴 → 척추(축성) 침범을 다룬 논문만 남김
PSA_TERMS = ('("Arthritis, Psoriatic"[mh] OR "psoriatic arthritis"[tiab] OR "Arthritis, Reactive"[mh]'
             ' OR "reactive arthritis"[tiab] OR "Arthritis, Juvenile"[mh])')
PSA_KEEP = ('(axial[tiab] OR spine[tiab] OR spinal[tiab] OR sacroiliac[tiab] OR sacroiliitis[tiab] OR vertebra*[tiab]'
            ' OR "back pain"[tiab] OR ankylosing[tiab] OR "Spondylitis, Ankylosing"[mh] OR "Axial Spondyloarthritis"[mh])')
EXCLUDE_RULES_A.append(f"({PSA_TERMS} NOT {PSA_KEEP})")
# '요추(lumbar)'가 제목에 있어도 척추가 아닌 것: 옆구리 탈장, 요추천자, 두개저 수술 뒤 요추 배액 등
REGION_ONLY = ('("incisional hernia"[ti] OR "lumbar hernia"[ti] OR "abdominal wall"[ti] OR "lumbar puncture"[ti]'
               ' OR "lumbar punctures"[ti] OR "lumbar drain"[ti] OR "lumbar drainage"[ti])')
REGION_KEEP = ('(spine[tiab] OR "spinal surgery"[tiab] OR "spine surgery"[tiab] OR vertebra*[tiab] OR "disc herniation"[tiab]'
               ' OR spondyl*[tiab] OR myelopathy[tiab] OR radiculopathy[tiab] OR laminectomy[tiab] OR "spinal fusion"[tiab])')
EXCLUDE_RULES_A.append(f"({REGION_ONLY} NOT {REGION_KEEP})")
# 가려움(소양증)·아토피 피부염 연구는 '척수 후각' 등으로 걸려 들어와도 척추외과·통증 조절과 무관 → 뺌
ITCH_TERMS = '(itch*[tiab] OR pruritus[tiab] OR pruritic[tiab] OR pruritogen*[tiab] OR "atopic dermatitis"[tiab] OR "Pruritus"[mh])'
EXCLUDE_RULES_A.append(ITCH_TERMS)
EXCLUDE_RULES_A.append("(" + " OR ".join(f'"{t}"[ti]' for t in NEUROVASC_TITLE)
                       + ' OR "Vertebral Artery Dissection"[majr] OR "Vertebrobasilar Insufficiency"[majr] OR "Intracranial Aneurysm"[majr])')
# 신경과·류마티스 내과 논문(다발경화증 등 탈수초 질환, 척추관절염)은 수술·골절·변형·압박성 척수병증을 다룰 때만 받음
DEMYEL_TERMS = ('("Multiple Sclerosis"[mh] OR "multiple sclerosis"[tiab] OR "Neuromyelitis Optica"[mh] OR neuromyelitis[tiab]'
                ' OR NMOSD[tiab] OR MOGAD[tiab] OR "Demyelinating Diseases"[mh] OR "transverse myelitis"[tiab]'
                ' OR "Myelitis, Transverse"[mh])')
SPA_TERMS = ('("Spondylarthritis"[mh] OR "Spondylitis, Ankylosing"[mh] OR spondyloarthritis[tiab] OR spondylarthritis[tiab]'
             ' OR "ankylosing spondylitis"[tiab] OR axSpA[tiab])')
SURGICAL_KEEP = ('(surgery[tiab] OR surgical[tiab] OR operative[tiab] OR fracture*[tiab] OR osteotomy[tiab] OR kyphosis[tiab]'
                 ' OR kyphotic[tiab] OR fusion[tiab] OR instrumentation[tiab] OR deformity[tiab] OR decompression[tiab]'
                 ' OR "degenerative cervical myelopathy"[tiab] OR "cervical spondylotic"[tiab] OR compressive[tiab] OR stenosis[tiab]'
                 ' OR "Orthopedic Procedures"[mh] OR "Neurosurgical Procedures"[mh])')
EXCLUDE_RULES_B = [f"(({DEMYEL_TERMS} OR {SPA_TERMS}) NOT {SURGICAL_KEEP})"]
# 척수마취·산과 마취(제왕절개 저혈압 등)는 척추 수술 마취를 다룰 때만 받음
ANES_TERMS = ('("spinal hypotension"[tiab] OR cesarean[tiab] OR caesarean[tiab]'
              ' OR "Cesarean Section"[mh] OR "Anesthesia, Spinal"[mh] OR "Anesthesia, Obstetrical"[mh] OR "Analgesia, Obstetrical"[mh]'
              ' OR "Anesthesia, Epidural"[mh] OR "subarachnoid block"[tiab] OR "labor analgesia"[tiab])')
SPINE_SURG_KEEP = ('("spine surgery"[tiab] OR "spinal surgery"[tiab] OR "lumbar surgery"[tiab] OR laminectomy[tiab]'
                   ' OR discectomy[tiab] OR "spinal fusion"[tiab] OR "Spinal Fusion"[mh] OR "Laminectomy"[mh] OR "Diskectomy"[mh]'
                   ' OR instrumentation[tiab] OR deformity[tiab] OR myelopathy[tiab] OR "spinal cord injury"[tiab]'
                   ' OR "spinal cord stimulation"[tiab] OR "Neurosurgical Procedures"[mh]'
                   ' OR "back pain"[tiab] OR "lumbar spine"[tiab])')
EXCLUDE_RULES_B.append(f"({ANES_TERMS} NOT {SPINE_SURG_KEEP})")
# 내과적 말초신경병(다발신경병증·아밀로이드·길랭-바레·CIDP·당뇨병성 등)은 수술·포착·손상을 다룰 때만 받음
NEUROPATHY_MED = ('(polyneuropath*[tiab] OR amyloid*[tiab] OR "Guillain-Barre"[tiab] OR CIDP[tiab] OR "chronic inflammatory demyelinating"[tiab]'
                  ' OR "diabetic neuropathy"[tiab] OR "diabetic peripheral neuropathy"[tiab] OR "chemotherapy-induced"[tiab]'
                  ' OR "Charcot-Marie-Tooth"[tiab] OR "small fiber"[tiab] OR "small fibre"[tiab] OR vasculitic[tiab]'
                  ' OR "neuralgic amyotrophy"[tiab] OR "Polyneuropathies"[mh] OR "Guillain-Barre Syndrome"[mh])')
NERVE_SURG_KEEP = ('(surgery[ti] OR surgical[ti] OR release[ti] OR decompression[ti] OR "nerve transfer"[tiab] OR "nerve graft"[tiab]'
                   ' OR entrapment[tiab] OR "carpal tunnel"[tiab] OR "cubital tunnel"[tiab] OR "nerve injury"[ti] OR spine[ti] OR spinal[ti]'
                   ' OR "tarsal tunnel"[tiab] OR "cauda equina"[tiab] OR myelopathy[tiab] OR "spinal stenosis"[tiab] OR fusion[tiab])')
EXCLUDE_RULES_B.append(f"({NEUROPATHY_MED} NOT {NERVE_SURG_KEEP})")
# 척추 옆 신경차단(척추세움근 평면 차단·척추옆 차단)은 척추 수술 진통일 때만 받음
PLANE_BLOCK = '("erector spinae"[ti] OR "paravertebral block*"[ti] OR "plane block*"[ti])'
EXCLUDE_RULES_B.append(f"({PLANE_BLOCK} NOT (spine[ti] OR spinal[ti] OR lumbar[ti] OR thoracolumbar[ti] OR scoliosis[ti]"
                       " OR fusion[ti] OR laminectomy[ti] OR discectomy[ti] OR spondyl*[ti] OR vertebra*[ti] OR \"back pain\"[ti]))")
# 감염 저널: 척추 감염(척추염·추간판염·경막외 농양·척추 수술 감염, 척추 관련 수막염·요추 배액관 감염 등)만 받음
INFECTION_ONLY_JOURNALS = ["Front Cell Infect Microbiol"]
INFECTION_TERMS = ('(infection*[tiab] OR infectious[tiab] OR infected[tiab] OR spondylitis[tiab] OR spondylodiscitis[tiab]'
                   ' OR discitis[tiab] OR osteomyelitis[tiab] OR abscess*[tiab] OR tubercul*[tiab] OR brucell*[tiab]'
                   ' OR meningitis[tiab] OR ventriculitis[tiab] OR sepsis[tiab] OR septic[tiab] OR pathogen*[tiab]'
                   ' OR "Infections"[mh] OR "Spondylitis"[mh] OR "Discitis"[mh] OR "Epidural Abscess"[mh]'
                   ' OR "Surgical Wound Infection"[mh] OR "Tuberculosis, Spinal"[mh] OR "Osteomyelitis"[mh] OR "Meningitis"[mh])')
FRACTURE_TERMS = ('("Spinal Fractures"[mh] OR vertebral fracture*[tiab] OR spine fracture*[tiab] OR spinal fracture*[tiab]'
                  ' OR vertebral compression[tiab] OR kyphoplasty[tiab] OR vertebroplasty[tiab] OR vertebral augmentation[tiab]'
                  ' OR "Spinal Fusion"[mh] OR spine surgery[tiab] OR spinal surgery[tiab] OR spinal fusion[tiab]'
                  ' OR scoliosis[tiab] OR kyphosis[tiab] OR pedicle screw*[tiab] OR "Spinal Diseases"[majr])')


def build_queries(chunk=25):
    """PubMed는 너무 긴 검색어를 거부하므로 저널을 묶음으로 나눠 검색어 여러 개를 만듦"""
    def ta(js):
        return "(" + " OR ".join(f'"{j}"[ta]' for j in js) + ")"
    def ti(t):
        return f'"{t}"[ti]' if (" " in t or "*" not in t) else f'{t}[ti]'
    notpart = (" NOT (" + " OR ".join(f'"{t}"[ti]' for t in NOT_SPINE_TITLE)
               + ' OR "Anesthesia, Spinal"[majr] OR "Neuroma, Acoustic"[majr] OR "Cranial Nerve Neoplasms"[majr] OR "Spinocerebellar Degenerations"[majr]'
               ' OR "vestibular schwannoma*"[ti] OR "acoustic neuroma*"[ti])')
    # 척추 / 말초신경을 따로 검색해 합침 (한 검색어에 다 넣으면 PubMed 길이 제한을 넘음)
    spine = ("(" + " OR ".join(f'"{m}"[majr]' for m in SPINE_MESH) + " OR "
             + " OR ".join(ti(t) for t in SPINE_TITLE_TERMS) + ")" + notpart)
    nerve = ("(" + " OR ".join(f'"{m}"[majr]' for m in PN_MESH) + " OR "
             + " OR ".join(ti(t) for t in PN_TITLE_TERMS) + ") NOT ("
             + " OR ".join(ti(t) for t in PN_NOT_TITLE)
             + ' OR "Cranial Nerve Diseases"[majr] OR "Nerve Block"[majr] OR "Optic Nerve Diseases"[majr])' + notpart)
    tail = " AND hasabstract NOT (" + " OR ".join(f'"{t}"[pt]' for t in EXCLUDE_TYPES) + ")"
    queries = [ta(SPINE_JOURNALS) + tail]
    for i in range(0, len(OTHER_JOURNALS), chunk):
        for f in (spine, nerve):
            queries.append(f"{ta(OTHER_JOURNALS[i:i + chunk])} AND ({f}){tail}")
    if FRACTURE_ONLY_JOURNALS:
        queries.append(f"{ta(FRACTURE_ONLY_JOURNALS)} AND ({spine}) AND {FRACTURE_TERMS}{tail}")
    if INFECTION_ONLY_JOURNALS:
        queries.append(f"{ta(INFECTION_ONLY_JOURNALS)} AND ({spine}) AND {INFECTION_TERMS}{tail}")
    return queries


def exclude_queries(chunk=25):
    """척추 전문지가 아닌 저널에서 뺄 논문을 찾는 검색어 (검색어가 길면 PubMed가 거부해서 따로 검색해 빼 줌)"""
    def ta(js):
        return "(" + " OR ".join(f'"{j}"[ta]' for j in js) + ")"
    js = OTHER_JOURNALS + FRACTURE_ONLY_JOURNALS + INFECTION_ONLY_JOURNALS
    queries = []
    for i in range(0, len(js), chunk):
        for rules in (EXCLUDE_RULES_A, EXCLUDE_RULES_B):
            queries.append(f"{ta(js[i:i + chunk])} AND (" + " OR ".join(rules) + ")")
    return queries


def pubmed_window(days):
    """최근 days일 안에 PubMed에 새로 올라온(Entry date) 논문. 오래된 논문을 뒤늦게 올린 것은 빼려고
    출판 연도는 작년~내년으로 제한"""
    t = datetime.now(KST).date()
    d0 = t - timedelta(days=days)
    years = f" AND ({t.year - 1}:{t.year + 1}[dp])"
    return _search(years, {"datetype": "edat", "mindate": d0.strftime("%Y/%m/%d"), "maxdate": t.strftime("%Y/%m/%d")})


def _search(suffix, dates):
    """척추 검색어로 찾은 id − 뺄 논문 id"""
    def run(qs):
        ids = []
        for q in qs:
            res = json.loads(eutils("esearch.fcgi", dict({"db": "pubmed", "term": q + suffix, "retmode": "json",
                                                          "retmax": 10000}, **dates)))
            ids += res.get("esearchresult", {}).get("idlist", [])
        return ids
    drop = set(run(exclude_queries()))
    return list(dict.fromkeys("pmid:" + p for p in run(build_queries()) if p not in drop))


def pubmed_pdat(d0, d1):
    """출판일(인쇄·온라인 중 하나)이 d0~d1인 논문"""
    return _search("", {"datetype": "pdat", "mindate": d0.strftime("%Y/%m/%d"), "maxdate": d1.strftime("%Y/%m/%d")})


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
    pn = re.compile("|".join(pat(t) for t in PN_TITLE_TERMS), re.I)
    pn_no = re.compile("|".join(pat(t) for t in PN_NOT_TITLE), re.I)
    no = re.compile("|".join(re.escape(t) for t in NOT_SPINE_TITLE + NEUROVASC_TITLE), re.I)
    return lambda title: bool(yes.search(title) or (pn.search(title) and not pn_no.search(title))) and not no.search(title)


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


def extra_window(days, cache):
    """PubMed 밖 저널: 최근 days일 안에 Crossref에 새로 등록된 논문 (출판 연도는 작년부터)"""
    t = datetime.now(KST).date()
    d0 = t - timedelta(days=days)
    return extra_month(0, 0, cache, filt=f"from-created-date:{d0.isoformat()},until-created-date:{t.isoformat()},"
                                         f"from-pub-date:{t.year - 1}-01-01,")


def extra_month(y, m, cache, filt=None):
    """PubMed 밖 저널의 y년 m월 논문 → {id: article}"""
    last = calendar.monthrange(y, m)[1] if not filt else 0
    is_spine = spine_title_check()
    found = {}
    for title, spine_only, issn in EXTRA_JOURNALS:
        try:
            issn = issn or crossref_issn(title, cache)
            if not issn:
                log(f"  [건너뜀] {title}: Crossref에서 저널을 못 찾음")
                continue
            url = f"https://api.crossref.org/journals/{issn}/works?" + with_contact({
                "filter": (filt or f"from-pub-date:{y}-{m:02d}-01,until-pub-date:{y}-{m:02d}-{last},")
                          + "type:journal-article",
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
        for a in ok:
            a["src"] = title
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


def gemini(prompt, models, max_tokens=4096, json_mode=False):
    gc = {"temperature": 0.3, "maxOutputTokens": max_tokens}
    if json_mode:
        gc["responseMimeType"] = "application/json"
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}], "generationConfig": gc}).encode()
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
                if e.code == 429:
                    try:
                        msg = e.read().decode("utf-8", "ignore")
                    except Exception:
                        msg = ""
                    if re.search(r"per ?day|PerDay|daily", msg, re.I):   # 하루 한도를 다 씀 → 이 모델은 오늘 그만
                        log(f"  {model}: 오늘 무료 한도 소진 → 다른 모델 시도")
                        models.remove(model)
                        break
                    time.sleep(35)             # 분당 제한 → 잠깐 쉬었다가 다시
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
# 주제 52개 (사용자가 최대 3개 고르면, 하루 10편 중 무작위 3편을 그 주제 논문으로 바꿔 보여 줌)
# ============================================================
TOPICS = [
    ("Degenerative cervical myelopathy & cervical decompression", r"myelopath|cervical (spondylotic|decompression|laminoplasty|laminectomy|corpectomy)|\bACDF\b|anterior cervical discectomy|OPLL|ossification of the posterior longitudinal|cervical disc arthroplasty"),
    ("Adolescent idiopathic scoliosis", r"adolescent idiopathic scoliosis|\bAIS\b"),
    ("Spinal cord injury & rehabilitation", r"spinal cord injur|\bSCI\b|tetrapleg|parapleg|quadripleg"),
    ("Health policy, costs & disparities", r"cost[- ]effective|\bcosts?\b|reimburse|disparit|health ?care utili|insurance|medicare|medicaid|socioeconomic|health policy|economic"),
    ("Minimally invasive & lateral/oblique lumbar interbody fusion", r"\b(MIS|minimally invasive)[- ]TLIF|\bOLIF\b|\bLLIF\b|\bXLIF\b|\bATP\b|lateral (lumbar )?interbody|oblique (lumbar )?interbody|prepsoas|transpsoas|minimally invasive .*fusion"),
    ("Craniovertebral junction (odontoid, atlantoaxial, Chiari)", r"craniovertebral|odontoid|atlantoaxial|atlanto-axial|\bC1[- ]C2\b|chiari|basilar invagination|occipitocervical"),
    ("Endoscopic lumbar discectomy", r"endoscop\w* .*discectom|\bPELD\b|full[- ]endoscop\w* .*disc|percutaneous endoscopic lumbar"),
    ("Robotics, navigation & pedicle screw accuracy", r"robot|navigation|navigated|screw (placement )?accuracy|pedicle screw (placement|accuracy)|augmented reality"),
    ("Sagittal alignment & spinopelvic parameters", r"sagittal (alignment|balance|vertical axis)|spinopelvic|pelvic incidence|lumbar lordosis|\bSVA\b|\bPI-LL\b|pelvic tilt"),
    ("Chronic low back & neck pain (nonoperative)", r"(chronic|nonspecific|non-specific) (low back|neck) pain|physiotherap|exercise therap|manual therap|acupunct|chiropract|low back pain|neck pain"),
    ("Osteoporotic vertebral fractures & vertebral augmentation", r"osteoporotic (vertebral )?(compression )?fracture|vertebroplast|kyphoplast|vertebral augmentation|\bOVCF\b|\bOVF\b"),
    ("Patient-reported outcomes, MCID & recovery", r"patient[- ]reported|\bPROMs?\b|\bMCID\b|minimal clinically important|\bODI\b|oswestry|\bPROMIS\b|\bNDI\b|return to work"),
    ("Spondylolisthesis", r"spondylolisthesis|spondylolysis|pars defect"),
    ("Intradural spinal cord tumors", r"intradural|intramedullary|ependymoma|schwannoma|meningioma|spinal cord (tumou?r|astrocytoma)|nerve sheath tumou?r"),
    ("Education, bibliometrics & AI chatbots", r"bibliometric|chatgpt|large language model|\bLLMs?\b|chatbot|residen(cy|ts?)\b|education|training program|citation analysis|gpt-4"),
    ("Endoscopic & minimally invasive lumbar decompression", r"endoscop\w* .*(decompression|laminotomy|stenosis)|\bUBE\b|biportal|unilateral laminotomy for bilateral|minimally invasive (lumbar )?decompression|tubular"),
    ("Spinal metastases", r"spinal metasta|metastatic spin|metastases to the spine|epidural spinal cord compression|\bSINS\b|vertebral metasta"),
    ("Spinal cord stimulation & neuromodulation", r"spinal cord stimulat|neuromodulat|dorsal root ganglion stimulat|\bSCS\b"),
    ("Thoracolumbar fractures", r"thoracolumbar (burst )?fracture|burst fracture|\bTLICS\b|AOSpine thoracolumbar|chance fracture"),
    ("Bone density & osteoporosis assessment", r"bone mineral density|\bBMD\b|hounsfield|\bHU\b|\bDXA\b|\bDEXA\b|osteopor|vertebral bone quality|\bVBQ\b"),
    ("Surgical site infection", r"surgical site infection|\bSSI\b|wound infection|postoperative infection|vancomycin powder"),
    ("Proximal junctional kyphosis & failure", r"proximal junctional|\bPJK\b|\bPJF\b|junctional failure"),
    ("Sacroiliac joint & pelvic fixation", r"sacroiliac|\bSIJ\b|pelvic fixation|iliac screw|S2AI|S2-alar-iliac"),
    ("Epidural injections & radiofrequency procedures", r"epidural (steroid )?injection|transforaminal injection|radiofrequency|facet (joint )?injection|medial branch|nerve block"),
    ("Opioid use & prescribing", r"opioid|opiate|narcotic|buprenorphine"),
    ("Interbody cages & implant materials", r"\bcages?\b|\bPEEK\b|titanium|3D[- ]printed|implant material|porous"),
    ("Spondylodiscitis & DISH", r"spondylodiscitis|discitis|vertebral osteomyelitis|\bDISH\b|diffuse idiopathic skeletal hyperostosis|pyogenic spond"),
    ("Disc degeneration on imaging", r"(disc|disk) degeneration.*(MRI|imaging|pfirrmann)|pfirrmann|modic|\bMRI\b.*(disc|disk)"),
    ("Disc degeneration biology & genetics", r"nucleus pulposus|annulus fibrosus|intervertebral disc (cell|degeneration)|(\bgenes?\b|genetic|\bmRNA|microRNA|miRNA|pyroptosis|ferroptosis|senescen|stem cells?|exosome)"),
    ("Paraspinal muscles", r"paraspinal|multifidus|erector spinae|psoas (muscle|cross-sectional)|sarcopeni|fatty infiltration"),
    ("Machine learning prediction models", r"machine learning|random forest|xgboost|prediction model|predictive model|nomogram|gradient boost"),
    ("Regional anesthesia & perioperative analgesia", r"regional an(a)?esthes|erector spinae plane|\bESP block\b|thoracolumbar interfascial|\bTLIP\b|analgesi|\bERAS\b|enhanced recovery"),
    ("Blood loss, tranexamic acid & venous thromboembolism", r"blood loss|tranexamic|\bTXA\b|transfusion|venous thromboembol|\bVTE\b|deep vein thrombosis|pulmonary embol"),
    ("Cauda equina syndrome & spinal epidural hematoma", r"cauda equina|epidural h(a)?ematoma"),
    ("Deep learning & image analysis", r"deep learning|convolutional|neural network|segmentation|computer vision|radiomic|artificial intelligence"),
    ("Primary spinal bone tumors (chordoma, sarcoma)", r"chordoma|sarcoma|chondrosarcoma|osteosarcoma|giant cell tumou?r|primary (spinal|bone) tumou?r|en bloc"),
    ("Cervical pedicle & posterior cervical screws", r"cervical pedicle screw|lateral mass screw|posterior cervical (fusion|fixation)|subaxial"),
    ("Intraoperative neuromonitoring", r"neuromonitoring|neurophysiolog\w* monitoring|\bIONM\b|motor evoked potential|\bMEPs?\b|somatosensory evoked|\bSSEP"),
    ("Spinal cysts (Tarlov, synovial, arachnoid)", r"tarlov|perineural cyst|synovial cyst|arachnoid (cyst|web)|juxtafacet cyst"),
    ("Frailty", r"frail"),
    ("Coronal alignment in adult spinal deformity", r"coronal (alignment|balance|malalignment|imbalance)|adult spinal deformity|\bASD\b"),
    ("Vertebral body tethering", r"vertebral body tether|\bVBT\b|anterior vertebral tether"),
    ("CSF leaks & intracranial hypotension", r"cerebrospinal fluid leak|\bCSF leak|intracranial hypotension|dural tear|durotomy|CSF-venous fistula"),
    ("Spinal vascular malformations", r"arteriovenous (malformation|fistula)|dural arteriovenous|\bAVF\b|\bAVM\b|cavernous malformation|cavernoma|spinal vascular"),
    ("Bone grafts & osteobiologics", r"bone graft|allograft|autograft|osteobiolog|\bBMP\b|rhBMP|demineralized bone|fusion rate"),
    ("Early-onset scoliosis & growing rods", r"early[- ]onset scoliosis|\bEOS\b|growing rod|magnetically controlled|\bMCGR\b|\bVEPTR\b"),
    ("Spinal tuberculosis", r"tubercul|pott'?s disease"),
    ("Obesity", r"obes|body mass index|\bBMI\b|bariatric"),
    ("Depression, anxiety & mental health", r"depress|anxiety|mental health|psychiatric|psycholog|catastrophi"),
    ("Hip–spine relationship", r"hip[- ]spine|spine[- ]hip|total hip arthroplasty|\bTHA\b|hip osteoarthritis"),
    ("Peripheral nerve entrapment (carpal/cubital tunnel etc.)", r"carpal tunnel|cubital tunnel|tarsal tunnel|radial tunnel|entrapment|compression neuropath|thoracic outlet|meralgia|ulnar neuropath|median neuropath|peroneal neuropath|piriformis"),
    ("Peripheral nerve injury, repair & brachial plexus", r"nerve injur|nerve repair|nerve transfer|nerve graft|nerve conduit|nerve regenerat|brachial plexus|neurolysis|neuroma|schwannoma|neurofibroma|nerve sheath"),
]
_TOPIC_RE = [re.compile(p, re.I) for _, p in TOPICS]


def rule_topics(a):
    """제목(가중) + 초록에서 규칙으로 주제 번호 최대 3개 (Gemini가 못 붙였을 때)"""
    title = a.get("title", "")
    body = " ".join(t for _, t in (a.get("abstract") or []))
    scored = []
    for i, rx in enumerate(_TOPIC_RE, 1):
        sc = 3 * len(rx.findall(title)) + len(rx.findall(body))
        if sc:
            scored.append((sc, i))
    scored.sort(reverse=True)
    return [i for sc, i in scored if sc >= 2][:3]


# 후보 논문 요약 저장소: docs/papers/XX.json (XX = id 해시 끝 2자리). 한 번 요약한 논문은 다시 요약하지 않음
BACKFILL_PER_RUN = 240     # 한 번 실행에 새로 요약할 후보 최대 수 (무료 키 한도 안에서 천천히 채움)
BATCH = 8                  # Gemini 한 번 요청에 묶는 논문 수


def paper_bucket(pid):
    h = 2166136261
    for ch in pid.encode():
        h = ((h ^ ch) * 16777619) & 0xFFFFFFFF
    return f"{h & 0xFF:02x}"


def store_load():
    st = {}
    for f in (SITE / "papers").glob("*.json"):
        try:
            st.update(json.loads(f.read_text()))
        except Exception:
            pass
    return st


def store_save(st, ids):
    """바뀐 논문이 든 묶음 파일만 다시 씀"""
    (SITE / "papers").mkdir(parents=True, exist_ok=True)
    for b in {paper_bucket(i) for i in ids}:
        part = {i: v for i, v in st.items() if paper_bucket(i) == b}
        (SITE / "papers" / f"{b}.json").write_text(json.dumps(part, ensure_ascii=False, separators=(",", ":")))


def store_entry(a, ko="", topics=None):
    return {"id": a["id"], "title": a.get("title", ""), "journal": a.get("journal", ""), "year": a.get("year", ""),
            "authors": a.get("authors", ""), "abstract": a.get("abstract", []), "url": a.get("url", ""),
            "doi": a.get("doi", "") or "", "ko": ko or a.get("ko", ""),
            "topics": topics if topics is not None else rule_topics(a)}


BATCH_PROMPT = """아래 척추 관련 논문 {n}편의 초록을 각각 척추 전문의가 아침에 훑어볼 수 있게 한국어로 요약하고 주제를 붙여라.
각 논문의 요약(ko)은 반드시 아래 4줄 형식, 각 줄 1~2문장, '~했다/~이다' 체.
배경: 연구를 한 이유와 목적
방법: 연구 설계, 대상과 수, 비교군·주요 측정 항목
결과: 핵심 결과 (중요한 수치·통계 포함)
결론: 저자의 결론과 임상적 의미
- 의학 용어는 한국어로 쓰되 필요하면 괄호 안에 영어 병기
- 초록에 없는 내용은 지어내지 말고, 정보가 없으면 '초록에 기재 없음'
- 주제(t)는 아래 주제 목록에서 해당 번호를 중요한 순으로 최대 3개 (없으면 빈 목록)
- 출력은 JSON 배열 하나만: [{{"n":1,"ko":"배경: ...\\n방법: ...\\n결과: ...\\n결론: ...","t":[3,7]}}, ...]

주제 목록:
{topics}

{papers}"""


def summarize_batch(arts, models):
    """여러 편을 한 번에 요약 → {id: (ko, [주제])}"""
    papers = "\n\n".join(
        f"[{k}] 제목: {a['title']}\n초록: " + " ".join(f"{l}: {t}" if l else t for l, t in a["abstract"])
        for k, a in enumerate(arts, 1))
    text = gemini(BATCH_PROMPT.format(n=len(arts), topics="\n".join(f"{i}. {t}" for i, (t, _) in enumerate(TOPICS, 1)),
                                      papers=papers), models, max_tokens=8192, json_mode=True)
    out = {}
    try:
        m = re.search(r"\[.*\]", text, re.S)
        for r in json.loads(m.group(0) if m else text):
            k = int(r.get("n", 0))
            if 1 <= k <= len(arts) and str(r.get("ko", "")).strip():
                t = [int(x) for x in r.get("t", []) if str(x).isdigit() and 1 <= int(x) <= len(TOPICS)][:3]
                out[arts[k - 1]["id"]] = (str(r["ko"]).strip(), t)
    except Exception as e:
        log("  묶음 요약을 읽지 못함:", e)
    return out


def backfill(cand, st, history_arts):
    """후보 중 아직 요약이 없는 논문을 BACKFILL_PER_RUN편까지 요약해 저장소에 넣음. 바뀐 id 목록을 돌려줌"""
    every, extra, info = cand
    changed = []
    for i in every:                        # 이미 하루 10편으로 나온 논문은 그 요약을 그대로 씀
        if i not in st and history_arts.get(i, {}).get("ko"):
            st[i] = store_entry(history_arts[i]); changed.append(i)
    todo = [i for i in every if i not in st]
    random.shuffle(todo)
    todo = todo[:BACKFILL_PER_RUN]
    if not todo or not cfg("GEMINI_API_KEY"):
        return changed
    try:
        models = gemini_models()
    except Exception as e:
        log("Gemini 모델 목록을 못 받음:", e)
        return changed
    details = {}
    pm = [i[5:] for i in todo if i.startswith("pmid:")]
    for k in range(0, len(pm), 100):
        try:
            details.update(pubmed_fetch(pm[k:k + 100]))
        except Exception as e:
            log("  상세 정보 일부 실패:", e)
    details.update({i: extra[i] for i in todo if i in extra and extra[i].get("abstract")})
    for i in todo:
        if i not in details:               # 초록 없는 논문: 다시 시도하지 않게 표시만
            st[i] = {"id": i, "noabs": 1}; changed.append(i)
    arts = [details[i] for i in todo if i in details]
    done = 0
    for k in range(0, len(arts), BATCH):
        if not models:
            log("  요약 한도 소진 → 나머지는 다음 실행에")
            break
        if k:
            time.sleep(13)
        part = arts[k:k + BATCH]
        res = summarize_batch(part, models)
        for a in part:
            if a["id"] in res:
                ko, t = res[a["id"]]
                st[a["id"]] = store_entry(a, ko, t or rule_topics(a)); changed.append(a["id"]); done += 1
    have = sum(1 for i in every if st.get(i, {}).get("ko"))
    log(f"후보 요약 +{done}편 → 후보 {len(every)}편 중 {have}편 요약됨")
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
    cache_file = ROOT / "extra_issn_cache.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    t = datetime.now(KST).date()
    y, m = t.year, t.month - MONTHS_BACK
    while m < 1:
        y, m = y - 1, m + 12
    d0 = t.replace(year=y, month=m, day=1)                                   # 2달 전 1일
    d1 = t.replace(day=calendar.monthrange(t.year, t.month)[1])              # 이번 달 말
    months = [f"{d0.isoformat()}~{d1.isoformat()} 출판", f"최근 {WINDOW_DAYS}일 등록"]
    log(f"출판일 {d0}~{d1} + 최근 {WINDOW_DAYS}일 등록 논문 검색 중…")
    pm = pubmed_pdat(d0, d1) + pubmed_window(WINDOW_DAYS)
    extra = extra_month(0, 0, cache, filt=f"from-pub-date:{d0.isoformat()},until-pub-date:{d1.isoformat()},")
    extra.update(extra_window(WINDOW_DAYS, cache))
    every = list(dict.fromkeys(pm + list(extra)))
    pool = [i for i in every if i not in history]
    log(f"  PubMed {len(set(pm))}편 + 기타 {len(extra)}편 → 아직 안 실린 후보 {len(pool)}편")
    cache_file.write_text(json.dumps(cache, ensure_ascii=False, indent=1))

    info = candidate_info(every, extra)
    random.shuffle(pool)
    chosen, used = [], set()

    def take(ids, want):
        """ids(무작위 순서)에서 초록이 있는 논문을 want편까지 가져옴"""
        got = []
        ids = [i for i in ids if i not in used]
        while ids and len(got) < want:      # 초록이 비어 있는 경우를 대비해 조금 넉넉히 가져옴
            k = want - len(got) + 3
            batch, ids = ids[:k], ids[k:]
            used.update(batch)
            details = pubmed_fetch([i[5:] for i in batch if i.startswith("pmid:")])
            details.update({i: extra[i] for i in batch if i in extra})
            got += [details[i] for i in batch if i in details][: want - len(got)]
        return got

    if n:
        for g, q in GROUP_QUOTA:
            got = take([i for i in pool if info.get(i, [None, None, None, None, "X"])[4] == g], q)
            log(f"  {JOURNAL_GROUPS[g][0]}: {len(got)}/{q}편")
            for a in got:
                a["slot"] = g
            chosen += got
        rest = take(pool, n - len(chosen))          # 나머지(+채우지 못한 몫)는 전체에서 무작위
        for a in rest:
            a["slot"] = "R"                          # 주제를 고른 사람에게는 이 자리가 '내 주제' 논문으로 바뀜
        chosen += rest
        random.shuffle(chosen)
    return chosen, months, (every, extra, info)


def candidate_info(every, extra):
    """후보 id → [제목, 저널, 날짜, (비움), 분야 코드] (PubMed esummary로 한꺼번에)"""
    info = {}
    pm = [i[5:] for i in every if i.startswith("pmid:")]
    for k in range(0, len(pm), 200):
        try:
            r = json.loads(eutils("esummary.fcgi", {"db": "pubmed", "id": ",".join(pm[k:k + 200]), "retmode": "json"}))
        except Exception as e:
            log("후보 목록 일부 실패:", e)
            continue
        res = r.get("result", {})
        for u in res.get("uids", []):
            d = res.get(u, {})
            info["pmid:" + u] = [clean(d.get("title", "")), d.get("source", ""),
                                 (d.get("sortpubdate", "") or "")[:10].replace("/", "-"),
                                 None, journal_group(d.get("source", ""))]
    for i, a in extra.items():
        info[i] = [a.get("title", ""), a.get("journal", ""), a.get("year", ""), None,
                    journal_group(a.get("src") or a.get("journal"))]
    return info


def write_candidates(cand, history, today, months, st=None):
    """오늘 뽑을 때 본 후보 논문 전체 목록(제목·저널·날짜)을 candidates.json으로 저장 → 후보 논문 화면"""
    every, extra, info = cand
    today = set(today)
    st = st or {}

    def tp(i):
        e = st.get(i)
        return e["topics"] if e and "topics" in e else rule_topics({"title": info[i][0]})
    # [id, 제목, 저널, 날짜, 상태(0 후보·1 나옴·2 오늘), 분야, 주제 번호들, 한글 요약 있음]
    items = [[i] + info[i][:3] + [2 if i in today else 1 if i in history else 0, info[i][4], tp(i),
              1 if st.get(i, {}).get("ko") else 0] for i in every if i in info]
    (SITE / "candidates.json").write_text(json.dumps(
        {"updated": datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "range": months, "items": items},
        ensure_ascii=False, separators=(",", ":")))
    log(f"후보 목록 {len(items)}편 저장")


MANIFEST = {
    "name": "Spine Daily 10", "short_name": "Spine 10", "lang": "ko",
    "start_url": "./", "scope": "./", "display": "standalone", "orientation": "any",
    "background_color": "#0a1a33", "theme_color": "#0a1a33",
    "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"}],
}
# 네트워크 우선, 오프라인이면 마지막으로 본 페이지를 보여줌
SW_JS = """const C='spine-daily-v7';
self.addEventListener('install',e=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==C).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{if(e.request.method!=='GET')return;
const u=new URL(e.request.url);
if(u.hostname==='cdnjs.cloudflare.com'){e.respondWith(caches.open(C).then(c=>c.match(e.request).then(hit=>hit||fetch(e.request).then(r=>{if(r.ok)c.put(e.request,r.clone());return r}))));return}
const same=u.origin===location.origin;
const req=same?new Request(e.request.url,{cache:'no-cache',credentials:'same-origin'}):e.request;
e.respondWith(fetch(req).then(r=>{if(same&&r.ok){const c=r.clone();caches.open(C).then(x=>x.put(e.request,c))}return r})
.catch(()=>caches.match(e.request)))});
"""
ICONS = {
    "icon-512.png": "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",
    "icon-192.png": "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",
    "icon-180.png": "iVBORw0KGgoAAAANSUhEUgAAALQAAAC0CAIAAACyr5FlAABqPklEQVR42tW9d7xlx1Umutaq2ifc3EnRauXYig6SLNtYtpFt2WNwIAy2wTAwmIHHDGaY937AMG+GMISZARMHY/gRDDwMNjhbxpITDpIcJFmSZWXJklqdu2/fcMKuWuv9UWFX7b3Pvee2xMxv2vcn3959zj777Kpdtda3vu9beOarfhX8H4T6H2z8C1a/NF8OWD8LTj5n+kLc7ALaryF5o0jtnQICEn6NByT8DgwAwCIgIAwgIuL/KwzCIgLAwgwi4o+wAIOIsACwCAOzf7uI+yf3I8D+44XDJ3P9utyVC4bLw8b9Q3Q32d9DTF4T/4rJvzRflt9qTMdjwmuyIUPKzjjlzMDmzMD/JTMDs6vK3tgyVSd9LayfHOPAuUkm7l+l+TAgSJhtMmnqxn8Iv6AAYjZ42Pak1WfGxAHOvnL9CIZ319+Im84MzGYGANCEUdlwZkwYRUxvd/1l2DZJtzozJs+VjeYfNmYGTDVrIT7WABjXIajNDP//MvlZTH+R2nAm0y6dGdg+wFMckXyAMZzvBE4FFL9voVX65YlQF5R8K9FakaL0jhZapQOlCHX6AoFCEyafioiF1uk6qhUpUpPOCQDkzpkMjNZEhPlb0vVPFJFSJH4c0J0TkapFBrHQCpInXClS1Pxqklw5FVr7zQtREAqtiKj6JgSdQqfXqRTpQglUy1JRaKT0CcJC63gGAdFaaVKYnKVT6HQ3IcJCa5FqphVaEWEyNalTpOcEpajQSiS5G4VGpOQqsIifAiCCWrkbCHjmq35t2j1+yjXjGW0l068Z9RCj9sBLEmoA+v0CRMCHHv6vIuyPuCDDBQ3CPpIQdgdj2AHsQgoXYbjXh1jEn5xD+OI+Pe5VElcigcbWM3ErSXcczMci31yaYUdYgxpBAk4e1mwV0f9Hhp/Z3yVf/5vnlPadpC2ETf4BBSWLGaV2vhDcYu01CChJpBnegwjZWerfZfLMwEk3qW0ocIvh50ZLAP0fG37WTo7TrESNADadDtg6O6XxeGBtj88fIWkGLtgWEuchxcSZ0X4EG7Nn64kJNpYfqAWkSM9C+An/G8PPjRITbElMqid+8mKCYb+OKcxGT/zkJao9MfELUrX2PJPws3kLZNrEZKNUpbZyIJDKHkpEpDxGI0TEbOoSYbquoH9BkigT1Qa4dk5ErIIjBEAgysYZCah2TqTatwjxaXXlITz3R/IzQDiSRJO1Kxcgd1Xit3xEpCqYRPehmO0U8QZWUzN8Vwzfvf7oK3/pmNxhSkMKIsoWA8Tq/qC/n9WVIwCiogyeQELKAQtS9dQ3v+fuDiOES4HmK8J1JN82fLlkVKhxO/JEObvniFgfWP/V0tmTzxUErJ+T8sQs+1AI0xrDwy/VZcT9I3w1AfQbAyFh9uATJZAGAAIQVWEGgPg5KkniV6VdKO46iaTas4BIYQoxISpF6f6FRMk9FoDwAoz7OBIqCbNHAAgJ861EpfMJgRCRqsXKXWc2KoSkVLzjAoKERCgAaun8G9yLrJVqoBAEwIqkK7KLv9PEJH8BiKBItlBYkdq6alkw2SYcqJietHqBB6LQSraGWpHadm4Z8uv0SUn8Y2224IuklwEIYllEIvQlAGKsIEqCroplxmSdsMwi6e4j1nKFYyCwCItgDG4wvQz34ZLecwRkj+BWj7UVTgaS/KAkb7EsYQNwR9FaqP4dUASqy0AEQGtrKA1aK1XUg8TiUivUUEt6ECdlL83wEzcLPxE3P1I7PTZCE2xsrflhxBpClaUiCCBYOwEmuYR/DKX2RqTqn5JIROpZUJonubQluZja10aU/OtgdjcQmlBVCkg0XpNA3EmQgZuBrUl6234kzk16VsNPfFbDz8lvR5wEl09OvyeHoZAHiOk5RNqT3nrGJu3pkiC0PkQIk6CFrRzBBhodc+YthZ8tqQrm8DlK435LHj5J446LbJKv5ttOdc6Js6eeCmJjaFBaxhTzqpT4J7jtOgUqMCx8oiQDXmUomAHe6WU0cx70RT3JX1ObGVIPSP16Hy5fGsNZXXn9NRizkxpSLvUj8Z43PiW9w9UiVq0nFCdKUdRyEyoaYHkdty5ULVRMIiyHW6cBKCKiP2c4qIiqgB0BAAqlaiFtchn+nLWotlOkCbkQkVL160wXcKwQ9xQ+z8+pCZIanLsbkmxFWinCbAvpVHcDBEQp0opEqhy46HgUP8bF+VtAKxVuIFbwebJEEWKhtCThZ4Xih0nWKVS6fitSWpFkd0NndwMxIO7+0VcBPtdxojBLPptEONvgmUWyvdy9BdMHVHI8gEOIFZ8DzkNUlvoCGy4jPujCnG0T+WUAArCVFOOsxZYAwP6k/kFzAWm6RfjrRBeIiQBY9queu34GQZYAzCOAcHyPP4A2fgoKCLD4NS1+Y3aRXrLY2CoaR3QMglpAypzdYQAWxiryQH83MAv507WHRUDiO9DfDam2EgGwzGm5Op6ggs/TUXGzgzNQKF465G9Jgv6MqpC+ZeIRP47Jd2NpnXDVdpZeBoYb1Igc0kQC8ukEgFKblOKrJNUHM3MaYYiIVEfSc0oyw7KKrbDbZhCr2ZMg8JheOTZIKRgfyDQUcHcjjVvDw4bZoGB6h9MAIb1OSNeFNB+Oq52GTYB7nAA/T1EKedbCzw2q7BhT4UCoCcsDhLCjSkhFmrWYNEOBmK0nb5SWqkqaCdWjEWlUdppVlRMLP7EtZZhcNpue1IMTTkXNcgk28OepyyUbMoaevZmBzWcNpXEGaanWupkhFZwl6czI62/1Yp7ghrWv5vdMEK96OnNiSHmzxNo45xZTFWyZGVVsqyfnq1MwYra2YGwMnWxhZoT8IaFaTSxzyOTCR+sRaa+5SITHYPJKUkvz0pchJBtMEgymW1ltpGVyiRXrBb/WOj605qstABIiStt8qphgHZ2gvwhEqHWMz1EEtSYikgStSlg2IAKKXHxeHSl0RMPRYS2FJkl2UK1IEaUZb6EprqICQFiRfdyTrxURoQ8GEQCh0BWnRgQUAbn4PFA4iiLNbwQRioJifCQimogIJVlXtKYkwnV3Q8WoREQKTYiYxttFodKtQymllIrUDQEpCp0WC5BQR+YOoABo7dKEKiDtdBSEupwAEFGh4zlRBAqtHdQd8SufeqAPNpUirVSIIhAAC60o4YYhkdaqGjWXNBGJAJ55439/BpX3/x1BRlwzalV1yXKWJLqTwLbhEHpEgF182CiOKiye0RNIQBLJxhXxJ1KOPT8o0nzElw9i0hY4PrUFRmDDEmsOJ1L8ngST1v8sCacp9ilI0PTa3c2OaPhn4mTAsxxkpOWWDSZQA6xKx6QRh9a2hVDaEODGtiPuMCQMn4zUIzUafEpCjjU8TCCorQcZrQjpZgM8aSvZGCENWNezyfCDf6bwM58ZNSRzAjqO+XIi2fjnbJ0aUi4VE13yI9WQVyQx2eDJqGZGDTvd6szACTEf1pfwDYF5nA47hwwhBQRE2frMkM0I69KYK7LZzJD2rQT9UGGVNMhEiUqeqsT8FMNTL1JFmJ7uGf6Kkm1FIUdJC73uxZysPdiCUrTM1ngd2SrXxvCLSYRIfTglH05pKBKyT8kC4xqano5j+1ypwGyd0SYQMWGaBDJLzuWJb0mYATnvRlNaeEQE0LVzRpYN1s5ZXQchpkGGi6aSWy/hLWHtRiDM2Bgq0jtC6KsJ0zILYcXkcRGG9lQVCZUH1JHhgQDiLiN75HWMtUUAgXxloEortErpQoiIWlON3ZKwahAAtaa8oEr+y4bbqiNHJAxNdU5EzxqhjPOh/V+DaqHSDITdRPkCBSW1mPraVZuaNeJTI6uGBt0tJkM4Sc/iD6A0yQBYK4BhW/Wu7crRn1SyZQMSkAMD4BVTBaytF8nD76ZUHklIvn5JbblIUIT00Q8XlhxJ6YOBw4ZZyT6bK66CJekqgvG2t+rkABEJYjqDyf2poV+hbof+DAKols5/ZSxqYD5yniSCk7HwipiDfuGXDAdkqe8gCf8lBaGyc1IeDKYIsmTlGP9QsueqJMAWJ1WPiIWLJySBCGe1FREWjhoCEMflwbjrAIiwg6WrDYy5trNZlnTT8CwbrCKPqlASXmP9PXdjjGHrqvDQQErCWOZlrh4fzKoN/jUJG8jNTncZmNKpaiGm5WqGYVWOAZ0sxpPjQ2nn9/gjG+GiuFHMiVmdvkrFJHs5Ntg7GQzlp05a+JH0Ka8HhLUiXT7A8SBCE/WKIaq4jbuajIFSJDFKzarvEWXAGgUkRT1aE5Pkma4dwQYVFnPeThVk1DhE2AhIG2tPFpCmD3L4iTtudltlisoLTqFVjKfHZu7ZDFGl/jaMM6MK9Wpopl/7JcktRdJ5k2awEhFQbplhtSP5bPUxSHUNsmFW0gzlcSJZHDdLVWQSYJ0qgqdKTFqP6AbM3ExrZTKuUC/DAoonamN1I8X/aTlVzk7HGn2G28l/SFSFqCJhVwHxrGD0WQ0H1CuOIAgQgYhnFib7oBC6Zz8Wlx19F1m8msA9gShoxeNoySMEICiVKFFgk6oKbqiGqbBzSfOGaQe4OTPaVOMbnCpG0HGeF5qMYQGfCxChQiwtx2VJK+Jqt/aBsTEcE/9CExGurpfD8ci9rNDKWNGKZnpaK2IBpdBYjlHOaGwF4vC6k6jSMCJoTYVWhSYQGBub8h3X1sfMggQi0il0v6tKY0VkdW0sIkohAjDzTK9gBgDRmqyxLqpYXS9FWCssx4YIeh3FLIWm9eFoPC49kMpcaCqNEWeywBYRicCUJYBoRZ2CtFLMbNnGSdDRqixNwERREyJgaWws+BVaGZswXAgLpUpj4yQqtBIfmlAk+8QXgCApJKLScmQtF5qYKxoDAhZalSaSjEERoRvHcMQNiogEZitqRaXhWFxwtCbDUhXejKN1++URmX2MHuNyw1xbx1JWt1a4PixLw+edsf2qC08574ztczMdy7zv0Nq9jxy845v7j64MluZ7kQLCLLP94uKzd9ZCAvdQj0s+eGzw1IHjx1eHC7NdRegIKsby0lz3qgtOdiONSN/at3zgyBoRdjRdefnpPgdDWFkf3/PQ/k6hRMCaKgB93sWn9rvaAd7HV4f3P3qACEpj9px7yvxMx5M2hN2aJHGTRXEEH0LYu//o408dQg1hZfLjZDwLHl3CzCwQFiN3E6uZEULU8Jz4VckGCkjMTozlWoAvLCmXOAxBFf2ZELJGNlBeIMZ0ZrhQwtgsqLQhj9B13g3UeCIua8eoBM74LCFUVoqOr43O3739Z77/ule98JyZXlHbDx564ugfvv+r7/nY3TO9DiIg4mBk9py76/2/8aZJKOvaoHzg8cPv/9T9f3nTvaOx6XY0AAxH44svP/29//X18WU//z8/+wd/99X5mWL7ttn3/fp3Rf5fafj1P/03t9/75PxMxy1vAoIg7/5Pr999ypJ7ze33PPHqH//j+X5nbb38tXe89trLzoQp/vz+X93yb3/5L3dtm2OTQ26xllJj2eQYbBohSo1fJdLgkEpt/ReRtM4ija1kQywunCHfSmpH4lUR+IKBl5+HuE1ybFqSXL++OSmFK2ujF152+off+S/f8LILZ3pFaXhUWmPZ/cIs552x7b//1Lf/+k++YjAcJ9Tu+GSKo+6Vho1lY9iyzPaLqy465Zd//KXv+7U37FyaGY2NiygcP8+9WETYqUUEBGBcWsfYspYLTb/yEy/Xiiyzj3tFAGBcsoiUpRWR0nBESd0RY62IsIix3PwZjo0xNtkIpKKdZXE7JnVRzLWKTauMTa1XsB3wJqyT8VtO1TAGmjYghaZ5C25AZ/GDKDHAFAEGlNHY7to28+5feN32hb5bOQtN3UJpRe4XImQWY/gHX3f5W19z2dGVkQpQhovUHfSjCAtNWpHWpAhFhFlKw8+/5NQ/+YXXIGK1swY8KRFc+JzWn0qRtXzlhae8/Y3PO7o80Ar9xBfBiDVhQPkkfa+X5WlFzZ9eR2ut+t1CJOeHYQ0Pr6XVKeoFk82ZAKaxf5lYHIENqBtbC0gjWp2mVJLagrjYPMGtEbOU0e1kiujo+vq/+e7nnbR91lh2wOv9jx/+nb+5/ZGnjnUL9cprz/3Xb7jKKcCM4X/9xuf+3S33WeY0o2MRQvz6gwe+/uCBXldblrNPW7x6z2lOX1kaft7Fp37XKy56z8fuDnBy4/s20mwiYpZ///3XffTz9z+xf7lbKGBuUV/4mSFpuWhtML79649yrRSHYI0tCnXvQ091HAEit91Ip2/cwVPEgxBr20S4pVX9IdlrPOdDcgZaesTNZ6nj2phuE+gLLtkRkZraCjMZYUAQNAjH3SGulwKgEAnR2KoWpShkK2GlchF7oenay54Tg/BDx9bf8vN//8ATR2d6hVb08S8+vP/I6n95+0tBAQBcuHv7nrN33fnAfsKqhsYspPAfPnP/f37XP522a244NgD45lfv+c13fLtWSAgi8toXn/fXn7hHRKghmtMElUdK8q1ZZH62+4v/5uXf/wvv63eVNQ3moE9KmcgrvFlEATy5/+ibfuqPRuMS3SrJrBCQoCwtoBQK52Z6rtjkie/is7mxm3+CAEyoAMEyuxVKRHSVJvhR1EqNS+t2AwHQRCJgk8hDq5iteF01KSpL62pB7pwsUEshY+rhRBWIUNpqimkVkqYqW1FlaWN900kZjGUd18TScCYaYGGwafZsrK1xFsqyRCStaWG26+4AIqysj588sDLXL2Z6hSLq7Jr/h0/f/+Irz+ho5VYIjJLBvBI80y12LPXmZopeT4PAn3/k62942QUvf/5ZLKIQzzx1Ya5fLK+OIvoRA6LScKcj0lBQEZJlvvFFF3znt130vpvvWZrvcZV5pkojMMZaW91QRTTb7850NXqKkN+S3EwxxjKzsRxpRe5d49KkKiPDAiKhoieI6McsCTZLYyNs6nIxv9GHjWNsDCbhJ4tYw1EWjlThAnE+jQ2n24NlBsQUi/WJLkZhFZTGVh9CYJxSAUEDJIC/R3Ek51zVdqPMsogIx2Nz6Ni6SzVZ5OzTln7nP7zqnX9927f2HV8blACwuj5688//faGUZRCRXlf3enp1MJbGEm9ZWICtdArSCvcdWkslVYqoJitL1At1vMxY1opQUAT+y795xWe+8sj6cFSTaVXEsPyc1vKhI8dDRYajjSSDaMT52W6DGCDp9pbyzusklCnJ4tXqWCeA0SZhB+IJoF4TYhudjXX1PGOVhqXfWTCvtXg2xMc+/+CrrzuvFNZAAPA9N+x548suvveRg/c+fPDuhw7c/fD++x8/cmR5MDvT6RaqNNxg8vmVaTQqR6PSsiyvmoXZ7jWXnRZh4uOro+Fo3Da4VckjRDCskD74mfuuu2L3KTvmreXnnLz4s//qpf/uNz60a9ustM2MOD/caJ66a+FPfvkHRDIEnZkJ8fG9h37jjz/qqLIt6gZpjf02ThNwchTZZOs0yYK0FehzCzMjBKQVsh2TcPFQUM6laDxzYC0vznXed/O9r3nx+a++7jx3hEUKra644OQrLjjZ4xxPHv3w5x74sw/duffQ6sJsV9rcdZbm+uectrRtsW+tnLJz7h1vvvrc07fFkvsd9z+9NhgHY7zGdQBXuAwDENz/2KE7v/n0L/3Etztp0A+9/nnvu/nrt939LeWdOWr1tqx2vzDXf/O/uLoV5HjgsX2/+q4Pa0UhVJOoXhFfcJbsyUqGPO7yFUqRH5GK2oXNykUcGMwxiVrZrHEkIb9XuBXWCHXYZodJEeTQCj1Nyst3UWmSyn9PyNOtK5KF1hSEo/Sjv/yhP/6HrxnLztvQ1aNHpR2XVgTOe862d7z5mo//7ptffMUZK2sjRZgWRB3Z5EffcNVX/vJHPvkHb/nUu9769//tu15y1W4PTiKyyHs+dne3o5m5UT4WrfxFp/+ya9vMH7z3S08dOO7iaEX0iz/+SgJIY4toL6xU5iojAg7PMMa6X0pjx+OyNPbo8XX3Lp1Idt038e6UmJhkOjsXTJXDGb1D60zXqpXKDHKQov8nBjWy1pmW2EkCMi1xQZkLMTl+UMrvV5gvJZVy2NO+vICZJIGiQmoXkCnOFH8SadYR6WAXy0unIEX4c793843/13v+x3u+eOvXnzyyPFCE3UJ1CgUhjz1t1/yf/ufvOOPk+eHYJNYoFZOq19W9ju51tLE8Li0zE6Ei/KV3f+6r9+2d7Wlmrm1G4q9TasLbbkcfObb2K3/8KRd7WZarLz3jTTdcdvDoaj63vGN1LdPRWhVaaa3cL4VWnU5RaNXrFlDdprRk7/4fKwaCBKJyYvFZ3zgk3QIosIgwwUMzjEsgSm+xgYFGhBRr7AbB1JoMpaHyqR2JcKeO4ZKxFhOtutfsJsxptlJz7DbWEqGxdvnYAJGI8At3fuvWu5+cn+ns2jZ71mlLl5138rdfc87LXnA2IpLG0til+d73vfrS//on/9TvFhtYZmhFLvV9+tDqb/z5F/7io3ctzXatSxCasSdbAFVDOqy1C/O9937irje8fM8N155vDAvi//2D13vRcGS1eZmrdVUVZlEET+w78qO/8BdWhMJz42IZRFhdHxVKibP+8fAqxtoTJnOFRWo2o8Yve9VcMcyJea5TsUpqymBjwSzAFabaFNDlRJjb8xmbfQpXcvVwncIpGCACRjgl00VBuHYLt0A7DFyzzMliVQBCNMZuX5z5rldc6kZNK/rCnY/vO7R69Phg36GVz3/t8d9/7+1vfs1l7/yZG906LAKXnXuSdqokTDiXCN/at/zEvmWtlYiMS/vkgeO33fPUzbc+svfg8aX5HjMrQvegt0ekUncYEWGtip//3Zuuu+LMfrcAkPN278zCMp+CcG0RWx+OP/+1B61lQudxH3xtWZTCblcLN5kpfofewA42J9pR8OWpC1UysjhuomttSg0QNwk/W43XW/WHuq7/aVKvoq1AWkcSz14cl3bn0sw7/8ON8aU/97s3v/Ovv7j7lKVeVxGiZf6bm+7+mR940TmnbytFFIJDOSUJOiyzVvQXH7nrl9792Z1LM8YyizjwZ67f2bbQc4GC1NlH0YalxlGqMtK5fnHPg3v/x1989j+9/QZrufKnS+tljbyJELudQtg6qin6mgEgCAtbK5StO94RqsWQcgsUmzoDo42TsTVhwUYlEZzmF6kQ0oYKCBIPIUm8eaO8D4Wlo+mJfceeOnD85B1zzEKEP/qm53/6yw/f/dABrQkBxiV/76sufc5JC+LNKuTJ/cdLY7Wq98EoNPW7ut/VrvaN2EERZrHGVol2G86RNMGozRoujV1a6P/eX//T61+25/ILTrMsCrGBknBCAPPQ+7aFPju4kyXVriHCYDgeDMcYllGUJul665r6TISCGynSmgbDzwDJmHAwJByBJxmoKA4TE3D+OGXJiJHLg8wVOwsRtCJCPHBk9XNfffT7bryiFKuIzjpt6aY/eNuHPvPNh5480uuoS889+cYXXxA0tIKIN9/2sFYNzwwnPmRWCseGo+SMCJTCMqB+Ioz1dEUK1QqO+Y4nCmHM/LO//dEP/+6P1BthhOA6mgG5KP2s03fc9rf/sRkJGcudQv3Pv77l53/zb0/ZuTgyhm1VgetoGnuoWwBAkUKC0nAcz6LQxnCsuSe4tdcNOYzOmhh2QKdQ45JT7YK7PzGt7RTKsrCVSCjvaDWOiLuA0g4+5zghw0BXnCOtKJCSQEAK7cg+rCss3Ji00MjseTlR5FVRkiL6Wwoi9rv6f7zn8ze++IKl+b4xjASLc73v/xdXZis8iyNcfer2Rz7xpQfn+t3VwTigTxGYdqVzk67QzOLrFSIiBCLMVpI/IFKWplMQSPaHw0ZjrJ3pFbfcev+ffuC2H37jtaWxzo2pStMArDXG2PhGQty+ONsG7AAizPW7IlJaFiuJaE7GhpOSLFpmEEwxiTgP4tn8kIRFwUbSTXhNmBn+CIuwyZjDAZKvZvw4qcW44k5tqSqtzbIZkdLaqjMIOhQfEIHCVs2uYZFfpYEBGJjz7VyqbbrKZ7nfUY8+efgtP/veJ/cva+17U5TGjks7Lq37JFeO/9Ttj/zYr3xQk1uLOVbJC60QUWuUeAESZc3JKAoDsMMIFJF7FxFyaKzU7WhELAqFnuvmqVzG2oXZzi//4U17Dyz7z1LKeWFFMXSn0O44ISK2M2YTHQZiC+d5kooVN9Iq4omoWIMv+aZEja0FGXX4PC8eNQLSyt9UMuwcyJdgBN2tv/Xr33rlj/3Jv3r981/7kovOPWNHaoW2vDq8+6H9773prr/75L1E2NGKLaPAeGz2Hjwu4Lg56tjKkADEmb8iN3jaPlMajc3eg8c5LEUra0Ny4hVrH997dKZXGMNFoQ4fW3PH3QzrFmr/4eM/984P/cpPvY6tCIhW6umDxxDBbWFPH1zee+CYsdZhSgi5JDoEzoVWR5fXCGui/q3SJhrhZwVZUts8qHuNToeUb3FmNE9w+st+IXMLqT802BIWZVoIjL1nRqVdXR8vzvd2n7J06s6FmX7BLMurwycPHH/qwPFxaRfneklmIKmdnitaGmtxgjdoVd1B7IQiPQI4HNNbU3TIrZMIYKwtS+vdNhyTDaEszUy/gx7CAcvW7WIM0tHK237ExLUygvIiSfecO8C03qNtCzppTJWuWGnUWpuqZPd8Kw4tWw4/W9o9nH79f6zYMSkJBB1unVmfS+YWiI7iVRUMiRRh5AgyCxEhQqFVt9BIyMyIlUtapR7zBRRnuF7Fqs4czTEzUjoPc1W6QwRCYmYAp1uTCmMKughyOagwooPPHQGYAcB9J0K0bNlGAw8gQofGSjgVon8LeiExMmTqCaL0doEr1rNk98eTnJIjIVlE51NeCWC89pESfzdAci7Yma41yD7iEazMEwNrjlPOEaWkJCfrxWAz51/gHintLU0QkUAMVwZYTsDM6REV9D8uixNEFcrlPrZx97PXUc5QSmtlLVsWFivW2bajFY6VXpfFODc78Ybzyo99CM4IMRZEBKRQlMww92UkjDRIkE0bG4eWSSnDHEbddRyj0jAE0iMSKqJUxqYVGeONJ905CbE0nh0nIEQkNnOwVIrYcOKgCoAktmJXEJJQlXETkkJlwEYbIySFIjaZT4rIMwcoGOMTWRcIY6WsSdm9iojZJiMNgCi28vgmInE+mV5Ci0TEYhN/fkQHxZ76bT/bZk2e6/YDywNbS4IJHUSgVmasu3VXJcGWrVocQpxxBBqFcZG6cY9kVm+Sdulyb2FhjF47wqnLjyu8ReNSiTJJ7zoqiXkpJBx8ZEkkTFmJFVLrYMyXb8RaiRV9uwb0vve5YyB6lWsCb0jMgJKNqaYUxXp1pVl0lRZn5cbrNQin/JSaGbxU9V7xAWhFsJfM1UPqNqDg9VF1VVzio1VzXkOXjDQjQZCaD4skvhzpXJFEIFA1WgtXEYuLCUmwqo5w5V/qZ4CkRiQJzwmlMTPqWuJc5Jq3aEyB7rRfZH1mVH160sJ/5lSACFsGS2szowmfY8Ln4DwNwfovSXkwOYFTgUhFecLU86buNJ80QYqeOCBpnBwFrnFKhTVepCGYldQiMo62s+rKmyxVJWVOwfbqJPGxj73a8vwtEaK4vIHEr34YLJ6nBLOxURypxZtTkMSylz174eeEN+qILUbCeTVX/BYQyoyQODIIxoARAJ0fgbQJw4mIXHneSeg4LIeSmDsixiOxKB/XCaS0hiqpg4pzRoiZhZ+hnkkQv5dg9QkS5CaVYJrZSt5KGAmBJTUL9Ci9lejNISJKU5YL1rg8kG6yGHaEbGaIxLbPWJfVIiUvwDoTJ9u461ZYLUeSmSGNxgpS4xGEy9HxNgUlp385KVIKjUdqRQQKrRy6EMJJLLQyxgJip1Mg+ZZSNqgCXTg3WB+Mx0YVqtvtklOcGg6jKJqUgNjQQEZYet0CkGJgQYTGmHFpIpOg0MjsJHuitVJKKUJjLQiMxyNHT9eF9qVmF3JYNqVh4Gi7o5UypQUUEe72+lqhsFhmQDBlaYzpFnpcmrQUR4pIa7dqiEinWwzWBsba6FTQKVRK0laEgGQ4wufYKZRNnckRC61Ka/08cEQFQZvoGTuFKm2FgRIikaq0sgiFEzAnnjMdr5WNZGkEQmOj2BiKQlmuhJkOMIywqSBoheC1skHNYW262aOwZcFEJImWA68+hB3WAqAYU37v2966++znjMdMWEVqImKtPb68/NQT37rvnvsee+hRpajb7aSbQhAiS+z7+r1ve+tJp+4aj6xLJmdm9e1f+OpH//5DMzMzLl+1jG4GDNbXX/k9b3zeNVcN1w0pNVgf/Mnv/f5wfTAYDF788utveN0r19cMESqi97zrXY8/9lin05GQB7FlQEak4XB08WWXf/fb3jpYGwOC1uro4cPvfudvlqaMsRcRra+tve57vveF1794sG5AoD+rv/7VO//2z/6s0+3FIMzmpuNc0XsSR/q8j2RI3PyhwOeodpya0YoAMku6NHNyM0PfKk5XBcdSSbcslqwjlIDYuI4ixAwV0SGk4tkx6S4ighYSDimItWHfCXs9MyOSMM/Mzi4szg9HPniSpDi386Tt51989ouuf+kD3/jGx/7hIwf3H+jP9NlnyA4mcFEXjkaj3eecdfZ5Z1uGft8/5LqAPVdc8ZlP3FyWxj2i7IAKUszc780sLM4r4qJDSndcHGDZ6KKzuDSvtRChUgCIPskOU9ACu9vQ7XbvueNrL37FDedffM5wAACw86SFa7/t+n/80AfmFubZCiKOx+OTTjv1upe/otvtdjqABML8hU99urZXZyb2XiYkaVtCllpKkDoftatYWVqM8bOxbzQQqh2RGvcEIYU0sp4IGM1u/JQgEAu+ATMDc2zG7GM3X90I5qy+c5kIxDbMDMLWWmPFGmONtZaRAMmhRjIYlKsrZVnaS6645O3v+Imzzjt7sL6OiImGnZ02xJTjiy+9RGsox6Ujb1prhwOzY+fSmeecNR4NyE0nD3gyADNbY8RaY4xYYySUh4StMWKMMcYak1TpUltAD5tiWZYfff/fjkeW2Vhr1tf422545Y5du8px6Uo/49HopTfcODfXHQ3Lsiw7Hfinm29+7OGHuv1eJn3GDZDyNu1rS1fpEy2X4HThJ278xrromuLYixdocKioWXEhhtjwAhtKcb4mJ1wRKbzKlNBac3Df/oP79x8+eHA0HMzMFt1uAQLrq6Y/O/uWH/nBHbt2lKMhBh6G+0RrTX+md+HFl5QGXOyitPfJIwUXX36Z009L9RaG5HOD8lVCT5eopw3HoWpULlCJxZm5PzPz0Dfv+8oXb52Z1QBgDG/fOf9tN7x6NBySUqPh6DlnnvX86144WGci6nT04YPLn/nHm3r9vrC0ePG0pSrYbByMMEE8vTGpRzafIrjFxAQTGn0epUacAwERAvSDjbTT7YUV3BD66olQDGmFWXeK/XsP/NFv/RYSIVG/1z/j7LNf8ZobTzr1pPHIjobl4tLsq7/jO/7y3e/WhZaw4yLCeDA898ILTjrtpHJskcgac3D/vpNPPVUEyzGcf+FFC4vzw+GAUFW+XU0OR2Abt+meauBYIkgS7nY6N3/kg3uuurLX61srg3V+4fUvvf3znz104KCx9qWvunFmtrO2agCg08VPffxjRw8fmptfSIjsG5gJt3nNJg7BsgE0gW1rxlSELgFo79ndeoY2VrJfOdzyzoWjZnlWFSOKi+H9ssHiOaDJvqM1+b/WYyJrrbXjcri+eudtt737t377wNP7i4KIaH3NXnT5JWecdeZoOHAyV6eAt6a8+PJLiwIc32d15fjnPnmzw4DK0mzftXD2eeeOhyMnRPAqReGGWZiIiEJ0YoWYLmqtECEpx6AO+hcEEMu9fu/Qgf2fvummXp9ExFqeneu+/DWvWz1+/Oxzz33uNVcP1hkQul39+CNP3vq5z/ZmZgkxc6TPenI5R3qllQoRG4pAUShMZASIqAuVAm069M+KyGVH65QjToSFptjBSEQKrUhVZsDoGhxgNca+m1gCNxVaJUVgQQRdKEkC2NjGizzPXGQ8LmNs4bL/sjSe0CsMKKUp2Vq/6TCL8HhcBpONOpjpHLas5dn5uWNHD3/ywx9xVCsR6Xbpwj2XlOOxK5May9aYmbnZCy6+pBy7Bmywf+/T3/j6XasrK1o7Dy/Yc8UVbsqWpWG2GKMHzIwsAcSFK5h0tiuNYYlmxcAipTGIlWXNeFx2ur0vfurmJx57uttViDBY5+dee/Xuc8+55qXX92c0MyMgKfjEhz4wGo2UUqXxKtRYbRiXNgk/ybIYyzHRRSJnKBJ2EHQGIQkohsayZUi7+45TNhC5K7dVDZ+wtDbNXwRkbE1aULfMJslWXFVZIgTsSVsWE8DDWHZNdCnQfBhiwBGjzvhfSCMPHz+G9YMTAD4hdYYlx5hxr9d99MEHjh4+7gQ5zHD67t1KkbB102g8Gpx59lm7TtnpuFJI8NhDDx49fOiJxx4rCgCA8UjOvfCibdu3mXGZSGi4hsgmzvUNs+s02kjdzaN4WqnB+vonPvgPpNBxihHpzT/y9kuvfO5wIADQ76t77rjnnjvumJmZZSdfxg2YODX+DrX4g+NmrhuycaQplRdePchI/hVyrlYlUOKEwCW1ZhLuF0podVxRwiQZe6h4WeFIlsXU934/EhyRSkQYrK0dO3pEKZdJwPzioi40s3XDaa295IortAZH5xys24cfuJ+IHvjGvUgAiMbYpe2z51544Wg4QIQwO9t8ZjwW2yq2TgppjXjFRaZ3ffn2e+64Z2ZWiUg55jPOPLPXn7FWiGg8tv/4oQ+EQOzEZkYSfiJOdnHZKo/LfRf2E6KlCexU4Wfz/BQjf2G3QlRzhSUe4XwV4bQ1SY267eWqPutxeTJYa8ajYdScF7og8qC7Kcv5hfnzL75kPAIA6HRo3969B57eOzMz8+iDD66vGeWaiQrsueJKRPTsUOcr1BJ5NpnL4RBK4JBIW3NaBxvTJz74/tHQOBGD84IS4f4M3fq5zz/60EPdft8DgY2ZIRvPjKpNADXct1pTlawZVS1UzAc1mRAItSaCzUS3hpSIg1va/GMpZqdeK8AO8BCMpijhhxxHOnSmEWFF6FeIlhES9wIAEbGIoLWOj7q1hq0FEEVUjkdnnXvujpO2laUFAKXhvrvuPH7sGCLs/dbjTz72WNFBABiN5ZwLLti+cwdz6ZgmLSUyEWEghJr+QHuDUr/JIoImSstzzjlVWLr93mMPP/Slz352ZlY5apKI6EItH1v7zCc+1ul243f17Y4SLFw3dK2U9shF9xZKC6pap7pWIMoku+A0PpLY4yJqhbmuNfH0D0rXbICd2X5iJl/586Mvo+hcKxveIhREsRxYDNlDGXEFFwwGpMBvV5htXXlgmCBpzLbT7cwvbnNYORKsrq6U41HYgXjPlVcqFRxOxnLk0KHTz9h9ymmn7di1a9/ep1yAb41dWOqff8kl49EIMdoONwV5Aig15ZL3bUvrq+n2LIKB0SAi3V7/lo999MC+o0Wh3Cra6eCnb7rp8IGDRacTTKIwlOArFSs2SH7VHtT0Ko4krYTdm7cIB2j0ZMR0vQlCK0xmD8TCV+6RLGlLcedkV20l6SQPZXEUqbSy4mx6IpMUmNla68+LzsfHhMK8522NjSj3ENfivyB6L43RWo9Ho9PPPGvHru3OW0gp2Pfkk2U57va6o+FwbmHhvIv3jEcesCpLecNbvp8CU0REhgMmImZmhkuveu6tn/0MWwuI0tjOXFhhrZhESo8APk1I1Cxl5J6J9+7EkBzqojh88OAdt932qu989fg4F0WxfHTtK1/8kup0JCm8mmikhJU1Uuiy4dB0EOBg+YvxBZWg2R+piBymajQQZQS5ilWk4nSh8yTiWom1zI8wiyDXpAmpBYOTWYShd5dhfDOTEExI0v0sYJH+iH8BQl2MT9WmAzU5IRESAhGOBuvC9uWveS0pR5oga+GBe+926+d4NDz3wgu371zwM09EhH09KVyVpwASjUdy1nnnn3TKKePxuNUkLj5BNZY0UdLPggCJyBfCqUGlQBBAQmNMHHpjDIDkvWbCJEgGO7SOyY7EmRGc5jGXtGWqhfDoSZ3cjQ26dxrAtFhXxkRGwK0RyREP+STpTNI7RTzo6Ur2ILlrrtSXaRCsteaNZgOCAkK1wFCY19dWUBEAaa127Dr51W/6rosvv3Q0tADQ7avHH37swW/c2+12ma2A7LnyuRW9UamZfhYuIgIzDAfsSoNz850LL7306Zs+1uv3oNUCJmZiyfwoR+PRYIixx3YAw0iRLnQrxSYVpmR9UloSUWoomLEtnaFGiLoB10a2KiOYnMhsGNJueFqdVG8ZJNN4Ny2Lg+e8i0zdY5G2tEFrZGnHzh/4yX/naD7zC0un7T6zP1MMB9aRM0TkY+9/rynHupgx4/G27TvOu+hit6cohSvLyzd/5NOYAEPGmKXtO69+8Uvd+mEt7Lnyuf90yyeZrTQ7jwW1vSSPNzO/4a0/MFwfkKrYvSLS7ekH77v/Ex/8h06vJywbNp+DvAV168zIzGkb/fYINmmx2z5ggo3OaZvRtyTtOA9t+Wprk4qaY2ViwQAgUhRFaazft1EUkiIqoyO9SFFoyxxieNdJVZfWpow9ttKfnXveC6+JhhPjEa+vloDQ6RZFAe//87+8/+6vz87Ng8hoOLziBdcsbZ9bXzMA0umq++6+6yPv/atOt8+eMQQCMj8/f+Glly1t2y4i4xHvPuecU047/cDTT6Ngs9cGiyhVtaJ1E+as884hyjAlZpiZhcHakJlB0JHgE5YNElIapThLHa4yT9FaO84RhbnS0ao0nLQbU0jgOwsElk1Fp/IJDnmRKYLTygp4AaN7U8exgcKFkELyLvcRFIj+n5BwjmycRk7BV7KNj3eulUUkyLWy/jKMZR35GSZqZQNZw/o4wx9ybKtwBAWlNCZlerpwja1dX+Uo3VBKdedIKTjw9KEP/c1f3/Xl2/qzs5YtIQHCnqueF5IOZIZvfv3OXn+273g9CCKglFpbXX30gfuvfskLy7Ew8Nx8cfFllz/1+GNEFGPfyHV0PAFHuIqeDKOhqT0zzIyox6Ox20FCDyWMay5ntVtkAcuSVEbIFRJSSrCxadMkYGGn+IwLSjoz3JzzgXNYcCqeTtqMIHmy2TW6SrBw6zCcZHkw1noRH2S06ciQNjaVtYg4f/7snMFqMjASJDUrdtGE10KGyEO8I0xInjzGjCBCinQBtlQh51bRIWNt9fiBp5+8946vfe2LX1w5fqw/O+t8vcrx6KRTTr1wzx62qLXWBR49fPyxBx8kpUpjUpIwW/vNu++69voX6lDZuuIFV3/+lk8O1tfd52pNWoOKyboIImid+mVRc3IUHVKhrNXoJ+raRfsz++7UIokFMfo0MueQ1lhbScs3afje15oR5N1nq51daltJzvuS2hkS9ylInH0SRQFmndag6kKU07XdZS7u+Z4JvBKs61mw6QfjEYddp57W6/eCNinJmkbl6sry8WPLpiy7/b4utPcsQGTLM7OzO0852dGQiHA4GB58+mlMdoSk0Xdx8mmnJV6Ysn/v3vF4vPOkXXPz89aK01/t37uXmZl5fnFp245tlgUnOIuLAClcX10/fOBg9YkhwWOWpW3bFpcWXQ82tnbfvn0B/qJJNj2+OCI1XSvVRToN0cJmZHHZCstcUvmATHpZw0us9Rdc3PPdba2EMkJKQ/RUf01ZGmGuqyAQEFAprbRGwpiaxrSeWcrxOBq5kiLd6TTDCF/AHI/TTy46HUIsS8OWY2fFoijc8FhrPWlZ0k6AoWukROWg0rpokSkj2NJG2jMiFp3OCc0MnNClO63ObJCDyFbE0JJKnrPsctMsZsLLtFM3YugkWGlVUDAwyKMle9ZGJBJMATqdAhLtSsY0cwisTVBCHwIjIfb7/bSC4Kw8fcdDrPRUANDt94LuGF17RxEoigI6GDUEjuiDCEWn0FIkMt+0RaDHI1iqhR0RswVZoOgUGjo5zkqR85aYyWfWkZn/PNX7EronJC/FZM75iPXmceGcWTOC6ogAElYGzl5ClACkKKEPaIad1Eo2mBsKxstwPUfFkVMkQcURUangQ4rCIEpFLy8/RbSiwNn0fU8IgR25kFmsOFC8avaHznS98jZFD/y5NIhFRClK/boIUZEScdYMzJYJU1GLq+CAJJ5DTinDibeHIorFOneEiDwPBVEEFRFRZt+pKHWDAQzWP/EBUCoENAEK00pV/VoRCcldeUxvtSKktCQXuv0mxBwi8o2hotMrZuiiIqwaHIK4U0ZQC1G0JgnwFwiQQqUSe0kRrShoITwm5sfRzwRRyvGYGBcueVMi9cuVd5u5z0UsrL1PfeNgeC2278Ft/fLaHC/84yGQim4nu6Ns0LUEJjr/5Y09sR3myo28pEXPeAJObbmKtdk1pb771ENamdjSTzYPWfI9Ticap2Qlr6FeUPfDrxAaqf0TZHt8JriK4b3khnRVg8VccdroaVU3YKq7Lk41M6az4sOJ02IST3izmTFl+NniNTcJD23HuLY8MyYjsDqt9k0C8QA2BA/bR6WG2qXenxnYWmszkE4yqXrl1W9Yo3n5Rq00N3X1k2q0QXLFAG4gNcBNJ+K0qtRMZTzVWFbBoEwNogtE7wapLUiSrYBRSB0uy9ngxzVD0NcUITWXzANiAUaktJ2773MdCOsiQLENsySPfL0BXmjd6mLS6G/pYxzOC1QNO0Gprx6SqQFAoKFilRAwpnB31ZLNn3OCnzxWvayy1nw1g9g2DeokFatzbZH6kxlvVzIPpHaGJgSCDVwEMW1KKW3WF5WiPV4Vid+oUGsdyFLOUIeUJomBCjoON1W+cQha61rxM9BGJOpvgZLego72jRV3UZEiIkn4hYVWKbuT0F9YRWZRFbvFpQnBPb4yu/GBHmBiBZ8WSyu+tUMwfUCabFUdR3KPFjxI/sti1WWX8t4DRWVZD84uRytKn+BCE+Z6pUJToNIJCGhCUljzg0+81IEQVNZVRJSOpgReL5663LuItWKfh0ZMPjoJeFeSJYS4GFFijzeExCwQc2eDqlt8Kst0IbVIEhlIYqRSO0VSz5V02ldpmESNbva4SdXpNoGd87BGamu75CZuiLGbSoUrSa5VR0wcWmqPJ0K0IkmtMqS+50uD0yrNpxwzbz5hTpdxwchWDH/N4AqRNAqJEGfNekUyg4toSCII9d6iqXcBZuaT/u7MX/Kmyi0QaxF7BoxKow923rkjdUCL1+HYQpjuq7hhHCD16M8fwXo/kcxhvnYENr1OSbkULWaPUiNzIiSbRnIGbG5eE2OLaj1P2ihgo2SKVYUHfLafxQ3tbRfyrUrqnbUwmwyYLgEYrDQwcexBQACdUhhq36m2kWOzcRDWtz6sjGOw+tx6tNvaNRPrNoUJ0JplnAQt19muNmskH4mseQMLnqSvaoWZ1oLMfG/buCd8Mo45+okNwnDaLSvhfkgtzpb2/AIBhVqgVZmMCUgjJ6pmsN4oGZI2d6A6GwihFl3hFFbfG8X2klv8n9ip2pWJLaSejftq4YQxx+k5GdJa/pDpZYwNJKOWyeXDIRNzFpksm57Y460pXZDWJLY+DxqvQcTNsKaJnXbbfV5xoy660yMZ2MS4NpwWsMX+BJNoQe0jLRswuzbncQlOnIubZb9Ywxo3wcFiV3Tnwa6zXiqEVUM19BpL8ox+f7s7To8Wik5KkdY6qa5JUeiMjI9YJLQ8EdBKKZXRIDtFUSWXAkRUaCXB0sSrQ5P2WFhduSNVo1KklQqqHRTEQmvMFQCdQqXSBOcQlNSVoNNReTMsLLSqKU6JssS101HVoLK7G1S1cRYoCkplBCGzqOzrnDl44k4HnYIizu06qWl3N0JM7C8DqyS2o1UNknfJSMXlKQKKT56cUBQqnRNakUshceGS756MX027kudrxlYedGyses3VfpPuMTjldeLG5hk4ka4wGVJr4362rQFShWCQ+PPKJiD6FhRv04HiUywwkmRUerNxmuKO48ZVlWlPBQ27xtaqR/5daRo8tMVzXioj0AS0xuqIJJBuRgnGyQCxNBmgMUhPrO4aQs76GSTLfbEqb5zIzICtbD1Z3iR66sgAWwtpzyD83DhVwWcQZLT2vYJcXhgRfU6e7mSupOF51XMPNxzUVm6wSKZZq+wI80qUSIJbJCivBHFDtG7ELY30ZmHNJKFlLLxNfPQ3LLGeSPi5QRLbWmJtx1emnCsI2KK4T6oSmRcvQu6NKkmGnCTkzW4bIjXj37AGSSUPERFMDLspNO71dgQBB3Tu5kieHBJb91V8TUyA/SnsWSK6NCltaZkZaW0l3F8i4swHER1ZK95kz4GokMlgjF8hEFhRdSqT9uwqcvd4JKfLS1z3VG62724VJ0Z9RN4iIT2SuMdnXJ7Ksj5cKBFaax1dqJIbEAJEu3gEQFJko1s/kSKFGGQvzsSe0LujYTQdR08Arqgq4j3FUZzNZlma0WhsSyPASlHR0UqTLlzDBmBmU5qyNNZaEVBadftd8lULd05EomhX7wclJ4HWXO5RgR+UShyEnGdSFecIJNxhEBAdKz+qckfH4EivLDhpgvNgJ/ZcK/+ayrbdN4skQJBKJwhEKjPJJCSlOLQSEgBUiAI2yfoVEUs6oZAIIxvUXwakfQJQkeLI2xanbyO2NnJ03f1yfNfVY+vz22ZnZnqVtymAVs4OtcKItfcMJUQajYwIEykIj4p3pEeRTH9Mlk3syhE6XwsRmNKsrw21wtnF/hnnnn7GuSefduZJu07dvrhjvtfvFl3tHjxr7HAwXjm2euTg8r4nDj752L79Txw6sO9IaWyn1+30OkSIyIajHS+4JhOuCTdEL31J1Awhy0NoGOMH9JmI2FggqYzxQQwDLlz6vYlfNU4w4E12wQy3jmrhVid8TEqsacvuJhaZulNBHcXHjG8pDTC3bvOb2HtHyxZFOFgbiPC3vf7q1/7g9d2ZrnBVXxFJcOvkmwhDf7bzrv/0/q99/oGZuX7ojoLNEmvovOH1pM7FhAjHo9FofbS0Y27P1edded3F51925o5TtvX6HXCumJZDy7FgCERIvgoIxpjlIyvfenjv3bfff+et9z31+H4k6s/NoFspEZFQMLZrwczxJfFurxvjJ4XxKMluaVcOoJNgkOqodb41YWvYkTcXwjzr8erQZPakyFYbDNWcMBvwbsKRpJIZezU6mS2IEJEty+Vj6+ddvvt7/t1rr3zJxeXY0ZInK9tCQscsMzM9XRBY67qW1DlzWIUkghxnBhHa0qwcWz/trF0v/c5XXPvtV5yyeycijkdlWdqV5TWpvMRauhaGMBRn5vuXX33RVS+85PU/+Mp7vnz/pz70pXvueJCI+nMz1vcHSgwXqgxBNvK9p3r4iRNyTT1lzIjYKC9uHpBSi4tAHn6eeCTbYvqZzAyQ0EEHV4+tzC32v+/fv+6Vb31Jr989vrw+uYkbNOQtUlrLbIMtVr6aYmSwSXCnsABCCGvLK3NLM//yJ1/z8jdeu7RjYTgcrx4fxLAMFeFkxWUK6BrDZTlw8cc1r7jq+S+9/M4vfeMD7/nHB+99fHZhlpRmR8MR9D2PEbMsZsMUtzXZz7SybWSWRokVc4g70GBaWDbN0mVb0RVhIu+y1mEiKw43OTWBS0CQqO5FAEQRDteHZjy++pVXfNdPvuaM809bW1lfOz4gRbC1P177H/oSUUWGqiyk3N5gCUGEV46tPu/6S978U99xxjmnrq8Nlo+tkQtH81YO036874okq8vriPjcF1225/kXfvy9n/7gX32yLMvuTM86m8GkUz1ic7CxxjBCmLjvQLPw1il0kGUigLi9z0TLeoBCqUSWiYksE0O4rgAr33vXSdUF3pUARJExlXO+1gRQeekHdWjV/Y+IiLDkqpNqobUjqlfu8Vo7xwRHhC80ieXlQ8vPueCUN/3kjVe/6ipb2uWjK6QJUyPHKf4EKzVLKFphaTyr28WwzC5aEBELwN2ChsORGY++99++5nU/+Apr+djRFVLkpqPAM/2DigBgdWWdFL3xh2688Mpz/+jX/urIoeX+3GxpGbzNBBVal8wRPFMKETAaCjrg39nYe4iFsIha2cgGAjDMqnvyZYmLWNbXI3VXxeA3Ao1gMGleBxJ3nPCmStyJkAhbquK7NCKPKgdAbACy6KNNxDTudNJYRCGCteU1UvCaH7r+R37p+86+bPfayro1vPUFwxuHFx19201f2/vI/qLb8VITwKQtiLd9JpRyXALYH/vFN9/wPS9ZW1k3xpIiQHh2/7jqzGB9eOruk5//kssfvOeRp5882Ot3ommz2198nIpVDV6qQRGJe32QSoS2I97HxI1AmByYwbDYBswK1DoYUuKqSa1WRQl+4cdZJK1oROl7JQARacwV/1eKpKwafsMMgKIUjIfjwfH1S687/1//6lu+7Y0vZObh+pgUAZ7gEIlI0Sluu+lrex/eV/S6br4KIlE0J2RgRhRrSgD+yd942wtefsXy0RWqHMP+Wf4g0Xg4nl2YfcFLr3jonof3PXmgO9MVECCUaCiCWO0fyV+9dQVB6mULmO6ZPmKkpKKdV7YmECDyI8kn+FNh8rHhFyTMrO0w75mbahSSN2J8GbWC7hjUVYiCwscPH1/YPvPDv/K9P/2ut+++5DnHj61ae4ILxgQMNGp1vb7ZtQZwOakZj9/+S2++8sV7jh1dUSmZ9J/tDykaDkbdXvcn/8sP7z731MFq6HYbnyAUd+ckGxOBbOogkFs/wn/jQUwQ0qnLJVuu3+KJKEcAJmig03qTAyPMuGRrXvHmF73ux27Yfsq2teV1t0PLM97p2ZdeqqZPjjgbiiMCwkSycnz1LT/z+he84qpjR48rrRj+F/0hRcPhuD8/8/aff9uv/8zvDYdj3e2IsDhsEeMWnFph4dRqGqQ4qfxs2XzBqK0rG1XMsVF8R5ySUDPx5FjV0ARAbGkWts++4w9/5G3/+btnFvorx1ZdQ4/Um/cZ/yT8TxHAYNwLTEpWj65cd+NVr/r+lx4/dlxpelY/d5MfASGFg/XB6Wed8pafeKMzaMSaYoFCe/VsVch+cdWDahsKPxV+VRS6suUGJFKFdw4lF3AUuggyAp8bebIPesWHUqS1ksoYCYMmoHJM04WShM3iyD6ppUmnYgOht4JPZQSChVLBdQMQsRyVp52965LrLlw+uupiwODV/ez9iKBy/H3vEiwihUKFMB6Mdp6+9N3v+I7hcCyEJ3Zyy2LZdd+VEzgDKnV8ee3qlz33Ja+6Zv34arfjOxy4AVZEWpOE7VoQCifuSPZ8rbUQuMXBaVCUVuJSWfQWhSZF2liEkwZmCD7bwYTzOi5tygS3NoTzYTUoDdcAibKMPoehNXBOAB4bm3KJWYB9nzkvOSl9h0CMeuzBYDRYGznhicizunBHuyIWYw0gxeaqpSkRYTwYfOfb37D95G0rx9ZU5iwyDcLGAKC1VoV2tS5rrClLYdkIJWvHQnCwPnrdW1997x33r6ys617XSxQQrbDrIB3zv5I5lUKLQMlhUMjlvQIoSKTbN3jYnMyxQa0fJ/Z23yBeaRK0JrF1st6RAowoSCj/DJt6sq+kB3wAPVhdu+gF51396uetHl9HRQzT5q1Out+b7ZOi5YPHju4/PFwbqE6xuGNp+yk7im4xWFm3zJ6rN93sGI/N9pO23/DG6//6D/9hfqYrMTKlJI7EtoI+tfKNEQA0Thl+TjczcCrG0MbhZ0NY0CqKr/yQgrXCFI+tiLSUMzZZOCRpQoCZEb3YG956vSrUaDCaHukSFlLUn5m57/Z7Pvf3n3r4rgdWjq5YY5GwP98/7ZznXP2qF177mhd3+t3R+pCmRu1I4dra+rWveP7nbvrSwQNHO/1+xWajGhWy2SEolxMFzkcNPm8ruoZ6ZaMzdqNdeTTTTmqjdd1BA3Fv2sunBzCWM9LrzMrAbUbXrcu4tbrTARA2POUzLskSlTmcogxW18+78qxLrr1ofXUwPfAqLLrQzPyeX/njz7zvFmu5O9NXRVF0uwAyHJn773jg3tvv+fyHP/vWn/vh3Recub6yPn02zsbOLc6+6FXX/O0ff7Az28+IqIgNgS4m+TnWDcEpD0i16/CTBo9KVdlE6j3io9zg6+5BLFSEpCmZjxjc4zGJfVTK6SVFnsMd4uTqnOg9UHL3eFTOHDnR8inaJKx3xjBz2xZWjiyvLa+hpsjdm/IHyZUvfBkFgcHa6153TdEtmGXKk7AIaVUa8/s//Vuf/KtP9BfmF0/aqft9LDqgC9Cdotef3ba4cNLOR+97/Dd/4lcfvOv+/vyMd0ac6iJxOBg997ortu9aMuOxz2AJPVAbMhStFRIBBUQ03GF0HvuIWjvIP6JYWCdJuOUo7e4CmX1zsPmNoxh+kXgdwYMdmkfcybE6Q2qelNk4+1QoePgF1lZSl/c61knZnjW2M9PrzPY++ze3/Pp3/b9Hnj6siiI2iZkqka1M8ASAEaQcjXeevn3Piy4erI+QaPrUU3eK9/zSn3z983ctnXoSkBYkUAXqAnUBWmPREaUZaHb74nBo3vVzv7f/iX1Frzvt/EMcj822k7fted5Fo+Ew8R1yvt6Bf0ihXyLFg+T62rhOSP6fKYE1vcGqWwcQGcAYSbEIY5lzn7/ScrqLMIthTpGM0khqkyUCpZG0M55hjkZz/pyG0/CTBYzhmHghKmNduYuifYKzXG3+WGtR4dz2+Sfue/x3f+g3/vQdf7B8cFl1tOOzTf/jghUT+lMhwXh9eN7zz1vYtViWpeA0JwFr7czizOfef8utH/vS0sk7rQBozaSx8JODig4rDUpTUTCo3uLcsaMrf/Nbf4kI032ET1+Z5fJrLlWKRMR1/rKuz4hb8gmNI7RS5SVhgD0eQghEBoRRgKhCSGuUrQbvpoWBQY1gE5sY20a6VmwGm4Q4UZEbFhUBArARWc8s0sLWLiKzS7NrR1c/+usf/PSffnK0PpjdsSjOdwymTXhTv4noECDCSHDpiy7m6WIdd0Gqow8/ffjjf/qR/uI8I6FSoBSSAiLIzBxYmFEss5nbvnTPbfd8+ZZbr3n1i9aOr00VfBAOh6Mzzz9j58nbjx5bLfp9f5MqmCuXNCI2hQCpJ/f0KtZMCIQZiIl5TQ7r5ZUEc6kXebARNSFuJmWo+V5mGgFruOgV/YWZr37sy//tu//rx373w6j0zNKiCEn2fbee1aIggh2Xi7vmd+85czwqcTo8wrJ0Z/pf/NA/Hd53pDPTA1KgNSoNWqPWpLVbPFBrUAUW7ngBShf93mf+/lPDwWj6tMVaO7c4f9YFu8vx2BPx3P8owqQ+vEDC2B46+697MSVa2ab9zQZzBVusap4dgUme2bfqzyRwEznONk/dZCaiue1zT93/1Ed++4Nf+/hXdFHM79rBlhkYSGHeF2SaipvUfC4IxqPReVeeubhrcTwYI04FuymlVo8e/8onb+vMzggqUAqVAqWRCEnFAB/E9dRCZARGsKY7N/uth5548I77L7n2ssHqOhFNc82AePZFZ93++TswFc+hANFE+/9awy+Xo6RaWW/S7oJchaSoNDaWTQutmDPWe0er0tg4wIoIEcsEVy20MraSMyCiVuRhUwQBLIIjfdxC/DnjykZECmMg4tShzGyticGWLrQVttbOLMyMBqNP/OHHb/mTf1w+tDK7tOgIF7rQlq2wFbFxekyPcwgwIWpFY2MRkMvyjIvPUIXmteE0Sz0z9+dmHvjCfYefOtSdm2NCJAVKK62VLowwErmgWysSYWstEopFQegovb6yeucX7tjzwsvrPVonL3FlWZ5+9mndXsey1VqjQgseHXdGSMZybE6LgFrRmONAQ6FIRAw7xRuC80tPtx0WJzKokgbLnPpEeNv25NF3EydVToeZEQNSMVbS8MN5tKe8SWMZsoBUxKZmymidMCF6kSEZA6rQRa9z3z/d9+F3fvixux6dWZiZ3bHE1i+hDOIZI9IEPafCOVjYsnUBKSk87YLTnRBGpiz4K/rm7feNDRdaIRAoRYoEyQLElQPRecsjagL/mxixnZn+I994ZGV5RRdaplmmCEtjt+/avrBtfnlloIBFCFRVbDOuqpxIuk1iooYIVry8Sickroa1Y+7hJ9IiI5hoERLPUMO4akekviuJ1FG82pHsOlGJkOoWxw+vfPS3P377h74MIPO7trEVEURFgcfE4GimifPV1kAw764sbG13prNz9y5jbOKgswm9b7g+fOy+x1S3I4CoFCgCUqBcXZR8VO0qA4QgCMhIIlaxFd3rHj14bN8T+8666OzRYDRNlGOt7c31t5207cjRFfH1eodNBHIYYYvgsGbLUjdvmRwrTLbKOEHzDJyWzNFGN/dTikS46HUOPXHsd972R/sf2z+7NIMAzI5dlDbFIRGLQMJ0ApNDImSOwMYu7Jib37FojG1pb9MG2OuiOHbgyKG9h3S3iy43IQL/g0AQi16hpU+QUXoNV7G+svrUo0+dc+l57KnUm21kIqrQO07a/uB9jxKGfoiUyFuwtYwmNW2J3kohbSomzoY2/Jspcqcq4kTXcARBVRQrR9ZFeH7nIlsrAqjizEBP2XFyI6GQ2W8t5kiXGzZmdvtcb65nrW1ZLtvHiQ4/fWiwNujOzXmlLJHjA0PsPZdggwQgQMAOyyEQQEX7n9gvMHUJCQQQlnYuudVe0KsXECvSKGCz/wDVTKR0qnStbRPuSLJ6oOTeQYlJe4WU1I6I1PxeM2PaypE+UbqKZIl49L2vzhnriYTAXHQ7LCxsAbV7ELHiQrtTsbBEm9UtMcQEMiNra+38tnnV1WZtiFPlDoKKDu87bA2TVowERIAEhKgQ3WNNIe4i9M02/R4giAoYSOvDB44YY2G64rOD6he2LbjAAmt0LmpxXeOGqEiqvB9BJx1yBYCItFKpDr2ygg+nCVWPyqzT27aHI1opTBjkiFgoFZBNFHG+7hHrdPbyGRRBhEph2mpAOS8bv40ikOupg94CnpRShdKFoAI/EqiVjo70J0S6EkJQhALCzDNLc6QUT1+dQVw+eEwAlNbo6lPKJ1q6UB6pdEUNpYiUuEWFCBQprQGROnrl+Mp4PN6oUJATDJhldn7G8aIUEqBEDMMzsDweCoioXFktEE6dK6ukHNKxz1pDMxQRMbZSx2KezgAAwthwutO4LlSp0jUkulVBsDQWKH4KGSs1f+rqnL59nwQRRuAHOZifvKuKCJY2ZPACgGB9EkO+qyGgYRbZpLffpruD8Z3FuL/Q3xKdXURWj62iIiMsqEOBgwSxdOleKFoZZvDyJwFhYDJcAiFpNVwfjYdlp9floEDZOAhmke5MXyllmJEYI3GH4ofGxx5KZqzIdWDBae1JtxJqcDoCMD7L4Sdu5Ns4oZFUhcdH3kpV9Q8t0WIje3Td1YVFcCoQTDjrkIIA0Ol33RmmQeEZhC0P1gao3G4SLjihevsiQ1WhdJr2wOkXJqXK0ozH406/y8K42Rx3K5wuNGkK4pScZd6ENDHHNLHmJviskcWncF2aeq60ewC10ogor9gEXo9ULlf4zEhhflMqusVWtJTIwuW4BNfomNAnKYgQSuRQq11XMYDXmaAiy2xKM/03EBFVKFLKew9HzRJVrLBaUwJomFvpmtEtTjQTjtbBWHekr3dCySAKwglmwnWj4Eruhht2YJEG5h4d/NO2cIgVOJN2QxIA64H36SK7al55thNpCpKFKbckMNZiRVuJFY6wQITBSzo/uoK6MGI0bDHMgjjNlTt6APq+25UZT+xWXVsBAhGibsFQBaSFVphb8OhKnOPDzzwgxaLIxGREpPNIuPD28klAGs/pwk9KzokI4NwXq7lCFF3uIXrFZ4706Bzpq9yVCLVSoQojLsjFZyJuQkFEUgRZb5AtICVuXJRj2cT6qAv5k+milSLlaRZuaSm08tsBwZa408EuHoNYt9IcaB+Q+izGD0oiIitcW6pgwdCCcUmF/2FmUZIhpAi5M54gZnuZNNy/6/01oWabXJ0zeqRIjoukrj55Y47Ehk9ig4imR/AJIaQSl0W2dvqTSOg06BYGCOQrqLGcgiwAAlIKCMAYDFhdjYl4KvzcA3fOIEnSRSCEHUiVmQFiwtuqGncgOg5ptIKoGKOe3iIp38Kw1JzLjW+NjFV/W8m8OxLujx/p2pHgQoZJOYZrjFHDkmY8/q/JcNeOsAgIp21hjOVAPYXpoaTkxa7kK0AIKOW43AoexUCgu4UAWAZQQCF3FYRQdfOjxLFZFXr3luBEhUoTaZq69iYAYoxxzVzZAUOB62WEq/qXI/uIpOCHtz4j1PUUBSe6umIjGKyzi6fIejaNdrGhgUPcyHa8xWc7b5PmUCDhSkG5pZWDGyzt0WA0/UkYAJC6s30A8QFpAommM8OjAJiRFxyZT0B0t6s6hfOHkqlWDhyXhoV1RMAg7mi5shyzPsnNbOUZmn5u1FnhGbdb21wjAVlXOIG8v3Ky3SDgCW0rmHkmDVbXp+eAuVxpZnFWPLYLyWxItFoBJI3F0sDvQFea7s70im7BzILT1YGJRoORI7hIqoWcRiub8Dlw2o5o09rBPgunmrp7Xr0tTUvjtMo/UqKD3NbJPtFXgNaPrVnDtZ6xG609DPM7FhETI5NUkkqBtp0sG9l8RhTmucU5VRTlqJxGdePm7vraOjMHgmCDlJctudJq/lT1Ne0UKn1GgiN9NQhFoYmSGBMzXSsKeK1stZuhl2UmcocikSZ4Y/zIkoZcK5v68ycbZLCCTxzptUqWxMSRPnxyETtXebumLeqVxaH4igFI0erR46YsQ+Fm8x9mu3TyNlVoTa6YUhEmi0JVxiTolcOYWAMWSiEiMy/uXFRKid8dNxdYI8LK8gojkCKlgpgaERDdhcSZQIgdrSCw0t2HugyxEjWNS063CWbhYLbkajOeoJU831HX6iaiE1ikQWuZI+4iUiY2fh6Sx/ycpU1XCC/ZTdag4E1VTaCxNekRy+yrTUGlVlobiU/RWGF6nAMQGMQyI4Iq1OrRleHaoNPvspVNzyKIpbGLJ2/vzfbGpcEuxdhZEAxzzFwQ0UbLy5CvGWtdOWXHqTsFpwVXHP9t+chx8j35pFKVkJPChkZhCAJScmU1iYRGvICZYONuNJMK9EmUilvYJhqC2FZ17vQdN2HjpjICG3/g9DBn9KbVen15bfXICsbWFptJnG1pFnYuLZ60rSzDpkASzFWxpuuBbPdxzlOsO/qkM06xlqdWzqKx9tjho6SVYKj2UkoFT8c693JJjtAUw4mb6Juxjagx5VzBxsmn7COBwWceYfM3VkDFiblzVN+INI3Wh0f2HiKtp1RGWebOTO/U855jSwMIglwxI6kKThOoNPZpE0Awxsxvm9952q6yNE4vPoX0jYbrw2NHlpXbo2OW5J0X8hCkdleTf6ItD+emMoJNhAUbSA0aTzlu3HVXWs7Q3p6omkZbkjP5n5TBQsSW9z/yFCoU2cJJzr78XPRV4lANreCpZGZEZWHQ8plxefo5p88szhljpvkgFiZNy0ePrSyvqKKQTHGAWYdZnLBmVClvGE7Ki3VIRDnYRIoqW8BwJNtpELPmRe6ceUhRKWMDBQSrAoCPQGszrRZ+EtaEm+EtIXkJl1GFqBTc207U18cTlT0FSqu993/LBprg5s8x0mg4PmPP2dtP2WbGZdrShAgDRyqQfQgT3Ta7jeW8Ky+M8PKUitwDTx0Yj8ZUKH/OxJWNFNa6t1Dq2Ra/LAClwoKE84ToHfkDUo5eFJOuND7RqBIcxMr6x4O+ebdfJKK0CTOmomhnZqqoBpsRVfCAgJCC3LESFGXESiJI7DoEvIUr1kCwrW0r5K9cAHSvs//hp1aPHEetpxJkIxhj5rYvXHTtpeVgRBTyaTfRg2xfALxEHDi21bRlufO0nWddcs5wtBVRLsCTjzwhhK44RaQS387k6fLKV0wnhyCQ8kVBStIErqUJpePdBJTSWK4R0MelTYfRshibKV1Lp4+omOWS5C/gzmklq9iMnVtqOMIipeWUXFxaZsm6XI2j3AZ90hRwff+y0ti0ydnWftjXio3330fdKZYPHnv6wSd1t2CZSgIPiONRuef6584s9O24DBkylwkRFRGsdQIIAGFgBoTB2uCKF1/Vn52xhqfUaiOpwdpg72NP6W4XEBnRgng0BRAQS98SoCrSlhy7tiMiWmaWQF+sLGPz8LOq/U8IPxE3IfVgI/zEPPzcYooj7X4wWO9cVNMMZFbwEsxepvwDkkQGCASoyBp+5MvfQCLm6c4BMB6Ndz7npOe/+trhyhoRCLNjSCc9vANYLyzMiDBaW3/O2adeet3lg/WBa4my6R8W1oXe/8S+IweOFN2ORD+4hGGEDZAUs8i0evBoIxATNgg/Md2DTihVOdHwswUGbbY9q/difUZcnwzWRAHs9LsPf+Wba8dWKGkZuamt7HBt8ILXvujsy89dO3ZcKRBmYPaLhFgQ9vU9ZkSw43Gh8GXfc4MqNE9drRcR0vTQPQ8Ya1FRxf7CnKuzUapSvZ5Sm57aAEv+ZArihghDm+mxNJ59qTcvbXbbrs0Vaem6mxlxS+MSBLNOKOnMOAG7vkgvchiiAOh+9/ATBx6784Gi33UmEtOchEUE8cYfff0pu09eO3ocvXcUg1hgBmax1vmsl4Mhj8ev+v7XnnLW6aPhCBGndxZcXV59+J4Hi35PkJzQMvLOo6FgA6lrr7BU9PEAn1ctuQpVrSuCWCiXv1SLQYC6Q0hbwef+ZUWhsApaERE7aQtTBK1J1bDwQqXTjwgKTRl8rmIaBcEYX0GV/4NSqAMxx+mRguPliS8eSFg40yIXNCJpre/9xy8z8xZOiliOTX9h9o0//ebzr7pgePy4HQy5LJEZhIWtApbReO3I8vx8/zt/7I3nXXnhYH0QYvyp7Ak7ve4j9zx49NAx3esCgSAppZRWSRsh7Li0M6DphNQhlTpDaeUHpSqO2Jxa4WKxNCDldHXDQDfPjVYgUkBiBSgNSEGscLo8pbps94uNDbk8ZiW5MyI0CS9WUuAf6nVtdKaO4WzhZ2r43KtkxCdCziKai9n+o1+7/4l7Hjn90nPG68MpvRiQcDwaFzPd1/74Gx/8yn3f+OLdB546MF5fY9e9oNAL2xeueumVl7/kypn52cH6gIh4epEN4Wg0+voXv6aKAshpNQgIJbR58WSlpEem+2YsFSEGPSEGMC3ZZ/r5IDDNdNINXWvadi9TsSbCgtqDVZsNAlIzXQgvkKrxZt7ckEMeWM2GMPYVQyfnhlXz6URXDnHd/5AcCO1a3hljv/L3n37OZecICE53asfWtMZYAxdes+e85120fPDo8cPL4+FYaTW7OLftpG29uf54OB4ORkQoU88MZu7Pznzjtruefmxvf9sioBddim+ZhdkNzLkvXNvZxUPJeos19BMux09DIJhQE9mkna6098xNGYzYdAXcqrMPpg3enEy3tzD34K33PnTbvedee+lwK7Z/7iSDtQEizu9cWjp5h1MTimVjzPrqwOE/W5LloVKDtfWvfPKLutdxgijXCTHAGq3xvrQMa9JHgU60kLYlpHzTKkkjlZqmOze2tPWWjaaUIGwZ6uBK2RFdDMJDSUSF/vyffXS4NkCttmRC5yoggGhKMxqMBuvD0fpoPC4lyLG2dpGWuzO9r978pUNPHypm+kJOxU+gKLM5b3aNzpLNeo9ZSptm4ZbrLDAhrZ1YSMNN81WcmvdVy2KqmYFtM0mqtJa3VlyJOIdvZBo18kid2ZkDj+z94ns+3p3ts+Wtl21iMSVAUls/g7Xcnel9676H7/j0bb2FOUBERagpSWU3RA1gYs5f6QCKpiO9Vt5OA9FZ6hBFEg1imuD4jlGkvct91TEqTROcD2kMCEREK1KK0se943SbUcOmHNmnagVauBa9UDX+7BQJGwhFEWqFXtGGKCiFJqzamp3ICDpnHwk7ixDqoiCtGKC/beGOD33uG7fc3l+as8bAiZz/xH+csm1teeXT/99HhRQVWnc6oL0PnSAqIq1U6pXpCERpfb9QShKWiSavedZx1SxLm0KfzMCOilIZ43OKfErGD0IEcISDOBvQa2UTQEKkNLZiPhMaR8xJ1oAKPkefzrDY/JwmhVYFYWRsGgJZEeDQ31vEXYZUPVO2HHO4XtSOKS7+OUcrLIQoSgT1TP+W33/f/EnbT73k7OHxNfpf0ownOmUzyCf/4gPHDi/3ti0IkUFA5QQySIgsko0jQsk2B5bEHYk0LeM1z0LTFehbaD4nHmTUowFpX/fao406UVSmjU7qMeYWa285Kcap7kmhUkCkul3L8tFf+7MDDz/ZW5i1odbzz9dqxaUnpBVpdfOff+CJBx7rLc4LEhbaXZI3enD1eqKJvGKo95hNsUR6RuFnO3a+lZmxtSADJswMqZPWmmhtDpieANlHMGnOTOhzRaVQKUEqZvqDteEHf/HdT37jkf7SvLF2q/Hpln6Mtbrbscyf+OO/e+jO+/pLi0JhZgR7UwfWbRTmt86MJIuhtF9rbWYINBvxZXNFJiSXzbi37YhA8wTYBqjnXy8p30Psdtnosy7ppJG0PnIiMySJ1EKPNKGQtiiFWgtSMTszGow//Ivv/sYtt/YX51ARWyvPencmYWHuzc8sHzzykd95zyN3P9DftuiAZFAKlPJ5ClEFeaK0JHTJl5La2gyx6XA4gVZkOcVEUWEGm2oijgBTOGITx2tHC0hhLq2Iq07tgAiKyCaYlePpJDYHkFyGj0sUprApaIVWQBL2gNbunP5GOGo1u2beKCCgFVnrad8n5AmGRKQIOUE7tCLxJppO7wwIrPt9Lsc3//Z7n/7mY9d836tnti2MVtetyDT+oVN2aen0uoj4zS/ccesHbh4Ox7Pbl5jImd26H6W1jX27AEiFOxxvlwtEkkVWkeM2S2oizSB6I+NpRAngmgQTJ4Fayb7ejFZQMOuaginYglhrhIw1kBQpk9960W54BgQdY1rqFed8K0FAqSDhtCkdiniLDoQp/Tki6QhjM+fgIO9uh79FBIoBFHVVoe/+x1ufvOeh57/p28990RXdbmc8GLG16Og9JzQnELHodkipA48+8bWPfe7xex4sZme6C3OgNGklzg9Zud2EqliTMDrspfmJSC3Oc2ZTlaeB68BeIaSlzVWsImIlFUkaw7UJVPojWSUlhUwrng5WZJ+UBGKYaxBrfk5hAeHknAImOYM7WEZqT6ikSMLvBwSfExGKECpCpShP5yaj5kKKUJGguK7gng9BaJ0ajUjQ+dajEYtaA1sh6G9fWj26dvPvv/eem2/dc8O1u5978cziPFtrxiVbDnepYTAf2kDEX1GRKgpVaFuafQ9/65uf/9qjd37TWO4tLYJSoBVr5RYM74pMZCQYcoRVuVbCKJlrZp8mONT6QQkVC72BZ0vD5R5bektuCKY3dK2C07RoygMezPdFhNbQWTZyLXQec4iANFodDJZXzajcfG4gCos1pbWMpLzEtOp663/3ObMzOhUGRhASZj1LxUz34GNP3/IHf7vttF27r7rojCsv2HHmaf2FOVIkLMwsliWl+3iMjTzUJjIeDI88tf/p+x99/Ov3H3jsKcvSmZ/tdQpBQq1RK1QatAKtvYmlT6ay1kxYA9ob4SdOGETc9sJ//wyqKg2q95QSEtjy66W1kpKFnzVxX7TVYxARMWCtsCl6CoGFjS+UR4V1usZ6/x1CpVBp45RYhUbSoJUzcEKq2TbG3l6uzMkYCF0gbIYjMxxSoeZ3LG3ffcr23acsnbprdvtib25GdztUaEIUELZsxuV4fThYXlk+cOTo3gNHntq/fOBIORpTp+jM9LEoANGtGd49XWtUBPWZ0TJGMinVn2z2iduu+xnIm0JPj2TIBEumjUZ6s5nkG7hOKpdIs4e61J+G9DXCDkgDtsiWxUpZChthi9KYHKnE2TuUEypFnQ5ohaRRK1CUGM1i0jBCGIBcS+LQjxiAgV1nJ0EUtmzLksclW4uEqqN1p9CdggrfDNVatsbYsfHuCYqoU+heR2ntSjlIys9Ob62vYqEneoxKbkfckq9uPDOSlyXG+Fql7F8iInJRBUYsnFmqZAQhmNhXLHAkKG0VRhRaGddQNGxMWvkWpJUHu4NWQ0PSjlZR8CgIRKgI/TkBBKFQxCKccDiyy5BwGTF2EexobYwIMDJBp1CiFEppTOA2iGtdY1n8NkGgC20FgMgNgFKaCm2ci1WwxGQEThy3OloZawPBiBVpADHWIAAKi0hRIHUKmI09GAQBRqWF0riNXblSaq/bUTOonEmmMiB+YSBFWimtDQBqQlJCVGjNiCwSDYo7ikpOxhEREcvYegCgUGTYpp7hmsJbHJ2KyLmzVAGp4UzX6rrWYFKttVYkXwO8+WQVkDJwFkYYn+hXAamxnK5HnqdTtaoNl5EGuZxQnAVceSud5uk5AcNlUBV8WxfTIoECZNebSFApEAUggsLgG757PjaiBWcm7xcJ9mZlFZPURoOhoDqx7DqYhpp+9NoSARAUYTfMIGkmpTuSWI9jbv2DVkXhiXIzlclpffyF2ehlHjsL5FwodrMwWa1N2nDLO+pkEZ4XG1dugoh1PgzWGb31/KdxRGrtUrCFYlMb1xBJS+2cUvuUrBbADdqp1BwxQLLNy42rEDm7HAQUiRw2wUBTxSCmAQAJQpUARTvj3sDUpvChqfldKLuElDv6GEQIQTAY7GMC6GFqgohEVG1tVTBReaVXfw3K24wDLkmHmFauTBtvV1qjE/3ssHW2FH62grVTczI2+mhpYPNVZOQfMfG3gqK9AkR7hjAz0sgjIOUIUY5FWAvSKop+0N4RYoW4B1dwiaBu5aCW1hzCsoHgPXcxMaVEqjwqM8f0emfQTUHxzVlXWEdItzgzYHKAiTLVFcAWZwaGNWJar5/wvLqF3Qm4nOdAbclBaWhrHVJOwVwFIZV+OFJgfWbkUwSTFncomUkWpsk5OqvCtHkqRPpW5WIbOm9ASz/N9nJJu3PdFmZGRjDGeveQ1PceAoiUwwnxCDQUDhEwraOZ6RHvBFcxPCJmWkcpJHFPzC+jcSTa86d2PG7HDy8gBOBI/ETBur4BUAVBYM2/K7iRojf/q/vJxykS7LySjgVxQlA0gqwwaKD4mrACEfnvHqSoGCUjiQ1gnWeKKSRd7d7puEoNFoLsSJy7Ud0CoelwhcYER3r/UkVY0zRrlbQYFiGFSiWWOhL6FCczIzEVFccPik6qEgol6TbhLyOMvQgolVxGKMekhTciVEjpuqoUYsKWQyRV6NAsEwRRKaWcJah/Ril46Qd5T7RDdeMnoCj1gPX2nUn5UIi8iFfId2sttCalMCTDpJX21TICTc7hn5T2N1oREhXu21YWkaSiFMUrnJHCU+10uTpTojtLf0qnvibMFSbhLSEMUkTunLjtRf/PBDPhzVdvgaYR3TRvrMcNNQ0StgI1TeMvTDveNYxDk/cyCLWU+DMKe3NbqRbwaEUQXXjivCFAzL2qKXgopH+N2QTFZo2VdhmTgKPaXyjhbabWCRtU3reIcU2Hc7ToWqcKP3FL4WfrzGgEGbjhNGo9P8Yhl3a9JGLz9m2Iy2EDVcs9CzaiSUPVJDuvFSDUvGnT9S+dFukr650z28O3ZyX8bP6TfqY8ro3DzylB8WkWmLbOoi2XMXmRm8g9a40rJxPcN/MPgsz7eeJMwlqSkuRB2O5uhZu0C3p2ZwYkKvu6ijWNEyfoWnM33TZ2T3KGijWTEp3blLEN5GPSSlMZYssEfhA0UnsA5CY/SCYG99IyBpheRrpbS80ZR9rLQ9Vszr8aSmNmSIOtIy0muLkpX0PCLDDhy066XdDCPqeagY7W2RHvSJ8cKdLg0TvSZ0cKTaklHRIUKjNa0Q3ha6EpnRmUxbAQvPQzqUWR+72QQk2UDkl1GaFlQHXlIbKuxdqF099i21cDT3TC1AsJQSuVyCOACHVuWqSr7+rHS1N2u3RqjeRuYO5Lg/k5xXn+59lskZ+TEGvdCjRSIyCt3WF/Gbr+lKeBYSMYDKb1kuObDQA0naQCuVYxRz/rK7xI7jUrSQIYPYqr3mKt62qioJRWqmljOxOpG89lgtyW5cr5mWLs5R2h1g38ASrvy9qahjhB7V4vFITPTRbgrFdQC6DcBpUmiws2ltZEvaLTCkX6lAuIqRVKPHtKEo96bjjSZ+PkWSSYwvh56YQlr3on5wxf3uSdaL0/f7KVmKqhNVSkw2TSGLZ1ekv+ZTm7oQLOsj6H8GuXYVmCh7iPHrznf1IVQshadRrJWw+kjvTplWeXIfkNFM73euvrJtXoGsm8MrhWXWg5ZxzZ5DIQAOD/B0DYCa4Ibz2LAAAAAElFTkSuQmCC",
}


USERSCRIPT = r"""// ==UserScript==
// @name         Spine Daily 10 · 도서관 로그인 확인
// @namespace    spine-daily
// @version      1.0
// @description  가톨릭대 도서관 상단의 로그인/로그아웃 글자를 보고 Spine Daily 10 앱의 로그인 버튼 색을 바꿉니다. 아이디·비밀번호는 읽지도 저장하지도 않습니다.
// @match        __APPMATCH__
// @match        https://lib.cuk.ac.kr/*
// @grant        GM.xmlHttpRequest
// @grant        GM.getValue
// @grant        GM.setValue
// @connect      lib.cuk.ac.kr
// @run-at       document-idle
// ==/UserScript==
(async () => {
  const LIB = 'https://lib.cuk.ac.kr/', EVERY = 10 * 60 * 1000;
  // 상단 메뉴 글자로 판단: "로그아웃"이 있으면 로그인된 상태, "로그인"만 있으면 로그아웃 상태
  function judge(doc) {
    const t = [...doc.querySelectorAll('a,button,span,li')].map(e => (e.textContent || '').replace(/\s+/g, '')).filter(x => x && x.length < 12);
    if (t.includes('로그아웃') || t.some(x => /^logout$/i.test(x))) return true;
    if (t.includes('로그인') || t.some(x => /^login$/i.test(x))) return false;
    return null;
  }
  if (location.hostname.endsWith('lib.cuk.ac.kr')) {          // 도서관 화면을 직접 열었을 때
    const run = async () => { const r = judge(document); if (r !== null) await GM.setValue('lib', { on: r, t: Date.now() }); };
    run(); setTimeout(run, 2500); setTimeout(run, 7000);
    return;
  }
  const xhr = () => new Promise(res => {
    try { GM.xmlHttpRequest({ method: 'GET', url: LIB + '?sd=' + Date.now(), timeout: 15000,
      onload: r => res(r.responseText || ''), onerror: () => res(''), ontimeout: () => res('') }); } catch (e) { res(''); }
  });
  async function check() {
    let v = null;
    const html = await xhr();
    if (html) { const r = judge(new DOMParser().parseFromString(html, 'text/html')); if (r !== null) v = { on: r, t: Date.now(), via: 'check' }; }
    if (v && v.on) await GM.setValue('xhrOk', true);
    const seen = await GM.getValue('lib', null), xhrOk = await GM.getValue('xhrOk', false);
    // 백그라운드 확인에 로그인 쿠키가 안 실리는 기기라면, 도서관 화면에서 직접 본 결과를 씀
    if (seen && (!v || (!xhrOk && !v.on && seen.on && Date.now() - seen.t < 3 * 3600 * 1000))) v = { on: seen.on, t: seen.t, via: 'page' };
    window.postMessage({ sdLib: 1, on: v ? v.on : null, t: v ? v.t : 0, via: v ? v.via : '' }, location.origin);
  }
  window.addEventListener('message', e => { if (e.source === window && e.data && e.data.sdLibAsk) check(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) check(); });
  check(); setInterval(() => { if (!document.hidden) check(); }, EVERY);
})();
"""


def write_app_files():
    (SITE / "manifest.webmanifest").write_text(json.dumps(MANIFEST, ensure_ascii=False, indent=1))
    site = (cfg("SITE_URL") or "https://*.github.io/").rstrip("/") + "/*"
    (SITE / "spine-daily-lib.user.js").write_text(USERSCRIPT.replace("__APPMATCH__", site))
    (SITE / "sw.js").write_text(SW_JS)
    for name, b64 in ICONS.items():
        (SITE / name).write_bytes(base64.b64decode(b64))


# ============================================================
# 웹 앱 화면
# ============================================================
ACCENTS = ["#3b82f6", "#14b8a6", "#8b5cf6", "#f59e0b", "#ef4444",
           "#06b6d4", "#22c55e", "#ec4899", "#6366f1", "#f97316"]

CSS = r"""
*{box-sizing:border-box}[hidden]{display:none!important}html{-webkit-text-size-adjust:100%}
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
.wrap{position:relative;max-width:1480px;margin:0 auto;
padding:max(28px,env(safe-area-inset-top)) max(22px,env(safe-area-inset-right)) 50px max(22px,env(safe-area-inset-left))}
a{color:inherit}
/* 상단 메뉴 */
.nav{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:22px}
.brand{font-weight:800;font-size:19px;color:#fff;text-decoration:none;margin-right:auto;letter-spacing:-.01em;display:flex;align-items:center;gap:9px}
.brand img{width:34px;height:34px;border-radius:9px;box-shadow:0 2px 8px rgba(0,0,0,.3)}
.tabs{display:flex;gap:4px;flex-wrap:wrap}
html{background:#0b2547}
.nav a.tab{display:inline-flex;align-items:center;gap:6px;padding:8px 13px;border-radius:999px;font-size:14px;color:#cbd5e1;
text-decoration:none;border:1px solid transparent;transition:background .15s}
.nav a.tab:hover{background:rgba(255,255,255,.10)}
.nav a.tab.on{color:#fff;background:rgba(255,255,255,.14);border-color:rgba(255,255,255,.22)}
.nav svg{width:16px;height:16px;flex:0 0 auto}
.head{display:flex;justify-content:space-between;align-items:flex-end;gap:14px;flex-wrap:wrap;color:#fff;margin-bottom:20px}
h1{margin:0;font-size:32px;line-height:1.15;font-weight:800;letter-spacing:-.02em}
.sub{color:#cbd5e1;font-size:15px;margin-top:4px}
.pills{display:flex;gap:8px;flex-wrap:wrap}
.pill{display:inline-flex;align-items:center;gap:6px;padding:8px 14px;border-radius:999px;font-size:14px;
color:#e2e8f0;text-decoration:none;background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.18);
backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);transition:background .15s;font-family:inherit;cursor:pointer}
html,body{overscroll-behavior-x:none}
body[data-mode=day] .grid{touch-action:pan-y}
.pill:hover{background:rgba(255,255,255,.20)}.pill.off{opacity:.35;pointer-events:none}
.pill.on{background:#fff;color:#0f172a;border-color:#fff}
/* 홈 */
.hero{color:#fff;padding:26px 0 30px}
.hero .date{font-size:15px;color:#93c5fd;font-weight:600;letter-spacing:.02em}
.hero h1{font-size:clamp(40px,7vw,76px);margin:6px 0 10px;letter-spacing:-.035em;
background:linear-gradient(90deg,#fff 0%,#bfdbfe 60%,#99f6e4 100%);-webkit-background-clip:text;background-clip:text;color:transparent}
.stats{display:flex;gap:22px;flex-wrap:wrap;color:#cbd5e1;font-size:14px}
.librow{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:14px}
.libbtn{background:rgba(255,255,255,.16);font-weight:700}
.libbtn.on{background:#16a34a;border-color:#22c55e;color:#fff;box-shadow:0 0 0 3px rgba(34,197,94,.25)}
.libx{font:inherit;font-size:12px;cursor:pointer;padding:6px 10px;border-radius:999px;color:#cbd5e1;background:none;border:1px dashed rgba(255,255,255,.3)}
.btn.inst.on{background:#16a34a;color:#fff}
.dirtip{font-style:normal;color:#cbd5e1;font-size:12px}
.libhow,.apklink{font-size:12px;color:#cbd5e1;text-decoration:underline dotted}
.tsel{display:flex;flex-wrap:wrap;gap:6px;padding:12px 16px 4px;min-height:44px}
.tsel.full{animation:shake .3s}@keyframes shake{25%{transform:translateX(-5px)}75%{transform:translateX(5px)}}
.tchip{font:inherit;font-size:12.5px;cursor:pointer;border:0;border-radius:999px;padding:5px 10px;background:#ccfbf1;color:#115e59;font-weight:600}
.tchip i{font-style:normal;background:#0f766e;color:#fff;border-radius:50%;width:18px;height:18px;display:inline-flex;align-items:center;justify-content:center;font-size:11px;margin-right:5px}
.tnone{font-size:13px;color:#64748b;padding:5px 0}
.tlist{flex:1;min-height:0;overflow:hidden;display:flex;flex-direction:column;gap:5px;padding:8px 16px}
.titem{font:inherit;text-align:left;cursor:pointer;display:flex;align-items:center;gap:10px;padding:8px 10px;border:1px solid #e2e8f0;border-radius:10px;background:#fff;color:#0f172a;font-size:13.5px;line-height:1.3;flex:none}
.titem b{flex:none;width:24px;height:24px;border-radius:50%;background:#f1f5f9;color:#64748b;font-size:12px;display:flex;align-items:center;justify-content:center}
.titem.on{border-color:#14b8a6;background:#f0fdfa}.titem.on b{background:#0f766e;color:#fff}
.tnav{display:flex;align-items:center;gap:6px;margin-right:auto}.tpg{font-size:12.5px;color:#64748b;min-width:44px;text-align:center}
.tbox{display:flex;flex-direction:column}.tbox .hfoot{align-items:center}
html.L .tbox .altip,html.short .tbox .altip{display:none}html.L .tsel{padding:6px 14px 0;min-height:0}html.L .titem{padding:5px 8px;font-size:13px}
.mine-tag{color:#0f766e;font-weight:800;margin-right:4px}
.kwbtn{font:inherit;font-size:12.5px;cursor:pointer;background:rgba(20,184,166,.18);color:#ccfbf1;border:1px solid rgba(94,234,212,.45)}
.helpbtn,.alarmbtn{font:inherit;font-size:12.5px;cursor:pointer;background:rgba(255,255,255,.1);color:#e2e8f0;border:1px solid rgba(255,255,255,.25)}
.help{position:fixed;inset:0;z-index:80;background:rgba(2,6,23,.6);display:flex;align-items:center;justify-content:center;padding:14px}
.helpbox{background:#fff;color:#0f172a;border-radius:18px;width:min(560px,100%);max-height:100%;display:flex;flex-direction:column;box-shadow:0 20px 60px rgba(0,0,0,.45);overflow:hidden}
.hhead{display:flex;align-items:center;gap:10px;padding:14px 16px;background:linear-gradient(120deg,#0f2a4a,#0f766e);color:#fff}
.hhead b{font-size:16px}.hpage{flex:1;font-size:12.5px;opacity:.8}
.hx{font:inherit;font-size:16px;background:rgba(255,255,255,.15);color:#fff;border:0;border-radius:999px;width:32px;height:32px;cursor:pointer}
.hcards{flex:1;min-height:0;overflow:auto;padding:16px 18px}
.hcards section{display:none}.hcards section.on{display:block}
.hcards h3{margin:0 0 10px;font-size:17px}
.hcards ul{margin:0;padding-left:18px;display:flex;flex-direction:column;gap:9px;font-size:14.5px;line-height:1.55}
.hfoot{display:flex;justify-content:space-between;gap:8px;padding:10px 16px 14px;border-top:1px solid #e2e8f0}
.hfoot .btn:disabled{opacity:.35}
html:not(.app) .only-app,html.app .not-app,html:not(.ios) .only-ios,html.ios .not-ios{display:none}
.bkmsg{font-size:12px;color:#cbd5e1}
.alarmbtn.on{background:#16a34a;border-color:#22c55e;color:#fff}
.alarmbox{width:min(420px,100%)}
.alrow{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 18px;border-bottom:1px solid #eef2f7;font-size:15px}
.alrow input[type=time]{font:inherit;font-size:17px;font-weight:700;padding:6px 10px;border:1px solid #cbd5e1;border-radius:10px;color:#0f172a;background:#f8fafc}
.sw{position:relative;width:50px;height:30px;flex:none}.sw input{opacity:0;width:0;height:0}
.sw i{position:absolute;inset:0;background:#cbd5e1;border-radius:999px;transition:.2s;cursor:pointer}
.sw i:before{content:"";position:absolute;width:24px;height:24px;left:3px;top:3px;background:#fff;border-radius:50%;transition:.2s;box-shadow:0 1px 3px rgba(0,0,0,.3)}
.sw input:checked+i{background:#16a34a}.sw input:checked+i:before{transform:translateX(20px)}
.seg{display:flex;background:#f1f5f9;border-radius:10px;padding:3px}.seg label{cursor:pointer}.seg input{display:none}
.seg b{display:block;padding:6px 12px;border-radius:8px;font-size:14px;font-weight:600;color:#475569}.seg input:checked+b{background:#fff;color:#0f172a;box-shadow:0 1px 3px rgba(0,0,0,.15)}
.altip{margin:0;padding:10px 18px;font-size:12.5px;color:#64748b}
.alarmbox .al-save{background:var(--c,#2563eb);color:#fff}
.updbtn{font:inherit;font-size:12.5px;cursor:default;background:rgba(255,255,255,.08);color:#94a3b8;border:1px solid rgba(255,255,255,.15)}
.updbtn.on{cursor:pointer;font-weight:800;background:#16a34a;color:#fff;border-color:#22c55e;box-shadow:0 0 0 3px rgba(34,197,94,.3);animation:updpulse 1.6s ease-in-out infinite}
@keyframes updpulse{50%{box-shadow:0 0 0 6px rgba(34,197,94,.12)}}
.updchk{font-size:12px;padding:3px 9px;margin-left:4px}
.pdfbar .bt{margin-left:4px}@media (max-width:380px){.pdfbar .bt{display:none}}
html.app .libhow,html.app .apklink,html.ios .apklink{display:none!important}
.stats b{display:block;color:#fff;font-size:24px;font-weight:800;letter-spacing:-.02em}
.tiles{display:grid;gap:16px;grid-template-columns:2fr 1fr 1fr;grid-template-rows:auto auto}
.tile{position:relative;display:flex;flex-direction:column;gap:8px;padding:22px;border-radius:22px;text-decoration:none;
color:#0f172a;background:rgba(255,255,255,.94);box-shadow:0 12px 34px rgba(2,8,23,.30);overflow:hidden;
transition:transform .18s ease,box-shadow .18s ease;min-height:150px}
.tile:hover{transform:translateY(-4px);box-shadow:0 18px 44px rgba(2,8,23,.4)}
.tile .ic{width:42px;height:42px;border-radius:12px;display:grid;place-items:center;color:#fff;background:var(--c)}
.tile .ic svg{width:22px;height:22px}
.tile h2{margin:4px 0 0;font-size:21px;letter-spacing:-.01em}
.tile p{margin:0;color:#64748b;font-size:14px}
.tile .go{margin-top:auto;font-weight:700;font-size:14px;color:var(--c)}
.tile.big{grid-row:span 2;background:linear-gradient(150deg,#ffffff 0%,#eef4ff 100%)}
.tile.wide{grid-column:span 2}
.tile.big h2{font-size:28px}
.tile ol{margin:6px 0 4px;padding:0;list-style:none;display:flex;flex-direction:column;gap:10px}
.tile li{display:flex;gap:10px;font-size:14.5px;font-weight:600;line-height:1.4;color:#1e293b}
.tile li span{flex:0 0 auto;font-weight:800;color:var(--c);min-width:22px}
.tile li b{font-weight:600;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.tile li em{display:block;font-style:normal;font-weight:500;font-size:12px;color:#64748b;margin-top:2px}
@media(max-width:900px){.tiles{grid-template-columns:1fr 1fr}.tile.big{grid-column:span 2;grid-row:auto}}

/* 카드 */
.grid{display:grid;gap:16px;grid-template-columns:repeat(5,minmax(0,1fr))}
@media(max-width:1280px){.grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:900px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}

.card{box-sizing:border-box;cursor:pointer;display:flex;flex-direction:column;gap:10px;min-height:250px;outline:none;
padding:18px 18px 16px;border-radius:18px;background:rgba(255,255,255,.94);position:relative;overflow:hidden;
box-shadow:0 10px 30px rgba(2,8,23,.28);transition:transform .18s ease,box-shadow .18s ease}
.card:before{content:"";position:absolute;left:0;top:0;right:0;height:4px;background:var(--c)}
.card:hover,.card:focus-visible{transform:translateY(-4px);box-shadow:0 16px 40px rgba(2,8,23,.38)}
.card:focus-visible{outline:3px solid #93c5fd;outline-offset:2px}
.top{display:flex;align-items:center;gap:8px}
.num{font-size:24px;font-weight:800;color:var(--c);letter-spacing:-.03em;line-height:1}
.jr{font-size:11.5px;font-weight:600;padding:4px 9px;border-radius:999px;color:var(--c);min-width:0;
background:color-mix(in srgb,var(--c) 12%,transparent);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.star{all:unset;cursor:pointer;margin-left:auto;font-size:22px;line-height:1;color:#94a3b8;padding:2px 2px 2px 6px;transition:transform .12s}
.star:hover{transform:scale(1.15)}.star.on{color:#f59e0b}
.ttl{font-size:15.5px;font-weight:700;line-height:1.4;color:#0f172a;
display:-webkit-box;-webkit-line-clamp:6;-webkit-box-orient:vertical;overflow:hidden}
.au{margin-top:auto;font-size:12.5px;color:#64748b}
.more{font-size:13px;font-weight:600;color:var(--c)}
/* 검색 */
.sbar{display:flex;gap:10px;margin-bottom:12px}
.search{flex:1;min-width:0;display:block;width:100%;padding:14px 18px;border:0;border-radius:14px;
font:inherit;font-size:16px;background:rgba(255,255,255,.95);box-shadow:0 10px 30px rgba(2,8,23,.28);outline:none}
.search:focus{box-shadow:0 0 0 3px #93c5fd,0 10px 30px rgba(2,8,23,.28)}
.sbtn{border:0;border-radius:14px;padding:0 20px;font:inherit;font-weight:700;font-size:15px;color:#fff;cursor:pointer;
background:linear-gradient(135deg,#3b82f6,#14b8a6);box-shadow:0 10px 30px rgba(2,8,23,.28)}
.opts{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:16px;color:#cbd5e1;font-size:14px}
.opts label{display:inline-flex;align-items:center;gap:6px;cursor:pointer}
.opts select{font:inherit;font-size:14px;border-radius:999px;padding:7px 12px;border:1px solid rgba(255,255,255,.18);
background:rgba(255,255,255,.10);color:#e2e8f0}
.opts select option{color:#0f172a}
.count{color:#cbd5e1;font-size:14px;margin:-4px 0 12px}
.opts .sh{display:none}
.ftools{display:flex;gap:8px;align-items:center;margin:-4px 0 12px}
.selbar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:0 0 10px;padding:8px 10px;border-radius:14px;background:rgba(15,118,110,.35);color:#fff}
.selbar b{font-size:13px;margin-right:4px}.selbar .pill{padding:5px 10px;font-size:12.5px}.selbar .pill:disabled{opacity:.4}
.selbar .warn{background:rgba(225,29,72,.85);border-color:#fb7185;color:#fff}
#fselect.on{background:#0f766e;color:#fff;border-color:#14b8a6}
body.selecting .card{position:relative}
body.selecting .card::after{content:"";position:absolute;top:8px;right:8px;width:22px;height:22px;border-radius:50%;border:2px solid #94a3b8;background:#fff}
body.selecting .card.sel{outline:3px solid #14b8a6;outline-offset:-3px}
body.selecting .card.sel::after{content:"✓";background:#14b8a6;border-color:#14b8a6;color:#fff;font-weight:800;font-size:14px;display:flex;align-items:center;justify-content:center}
body.selecting .card .star,body.selecting .card .fold{visibility:hidden}
html.P .selbar{padding:6px 8px;gap:5px;margin-bottom:6px}html.P .selbar .pill{padding:4px 8px;font-size:11.5px}html.P .selbar b{font-size:12px}
html.L .selbar{padding:4px 8px;gap:5px;margin-bottom:6px}html.L .selbar .pill{padding:3px 8px;font-size:11.5px}
.ftools select{flex:0 1 auto;min-width:0;font:inherit;font-size:14px;border-radius:999px;padding:8px 12px;border:1px solid rgba(255,255,255,.22);
background:rgba(255,255,255,.10);color:#e2e8f0}.ftools select option{color:#0f172a}
.ftools .pill{flex:0 0 auto}
.fold{all:unset;cursor:pointer;font-size:15px;line-height:1;opacity:.75;padding:2px}.fold:hover{opacity:1}
.ftag{font-weight:600;color:var(--c)}
.sheetbg{display:none;position:fixed;inset:0;z-index:40;background:rgba(2,8,23,.55)}.sheetbg.on{display:block}
.sheet{display:none;position:fixed;z-index:41;left:50%;top:50%;transform:translate(-50%,-50%);width:min(440px,92%);max-height:86%;overflow:auto;
background:#fff;border-radius:20px;padding:20px;box-shadow:0 30px 80px rgba(0,0,0,.5);color:#0f172a}
.sheet.on{display:block}.sheet h3{margin:0 0 4px;font-size:18px}
.sub2{color:#64748b;font-size:13px;margin-bottom:12px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.flist{display:flex;flex-direction:column;gap:8px;margin-bottom:12px}
.fbtn{font:inherit;font-size:15px;text-align:left;padding:11px 14px;border-radius:12px;border:1px solid #e2e8f0;background:#f8fafc;cursor:pointer;color:#0f172a}
.fbtn.on{border-color:#3b82f6;background:#eff6ff;font-weight:700}
.frow{display:flex;align-items:center;gap:6px;padding:8px 10px;border-radius:12px;background:#f8fafc;border:1px solid #e2e8f0}
.frow span{flex:1;min-width:0;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.frow em{font-style:normal;font-weight:500;color:#64748b;font-size:12.5px}
.frow .btn{padding:6px 10px;font-size:12.5px}.frow .btn.warn{background:#fee2e2;color:#b91c1c}
.frow input.rn{width:100%;font:inherit;font-size:15px;padding:6px 8px;border-radius:8px;border:1px solid #93c5fd}
.fnew{display:flex;gap:8px}.fnew input{flex:1;min-width:0;font:inherit;font-size:15px;padding:9px 12px;border-radius:10px;border:1px solid #cbd5e1}
.btn.go2{background:#3b82f6;color:#fff}.sheet-end{display:flex;justify-content:flex-end;margin-top:12px}
html.P .ftools{gap:6px;margin:0 0 8px}html.P .ftools select{flex:1 1 0;font-size:12.5px;padding:6px 8px}html.P .ftools .pill{padding:6px 9px;font-size:12px}
html.P body[data-mode=search] .ttl,html.P body[data-mode=fav] .ttl{-webkit-line-clamp:3}
html.P.short body[data-mode=search] .ttl,html.P.short body[data-mode=fav] .ttl{-webkit-line-clamp:2}
html.D body[data-mode=search] .ttl,html.D body[data-mode=fav] .ttl{-webkit-line-clamp:4}
html.D body[data-mode=fav] .au{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
html.L body[data-mode=search] .ttl,html.L body[data-mode=fav] .ttl{-webkit-line-clamp:4}
html.P .librow{margin-top:10px}html.P .libbtn{padding:6px 12px;font-size:12.5px}html.L .librow{margin:0}html.L .libbtn{padding:5px 11px;font-size:12px}html.P .libx,html.L .libx{padding:4px 8px;font-size:11px}
html.L .ftools{margin:0 0 6px}html.L .ftools select{font-size:12.5px;padding:5px 9px}html.L .ftools .pill{padding:5px 10px;font-size:12px}
.advbtn{font:inherit;font-size:13.5px;font-weight:700;cursor:pointer;padding:7px 13px;border-radius:999px;color:#e2e8f0;
background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.22)}.advbtn.on{background:#fbbf24;color:#422006;border-color:#fbbf24}
.advp{display:none;margin:-4px 0 16px;padding:16px;border-radius:16px;background:rgba(255,255,255,.95);box-shadow:0 10px 30px rgba(2,8,23,.28)}
.advp.open{display:block}
.advp .row{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px}
.advp label{flex:0 0 46px;font-weight:700;font-size:13.5px;color:#334155}
.advp input{flex:1;min-width:0;font:inherit;font-size:15px;padding:9px 12px;border-radius:10px;border:1px solid #cbd5e1;background:#fff;color:#0f172a}
.advp #a-from,.advp #a-to{flex:0 1 160px;min-width:130px}
.advp .yrs{display:flex;gap:6px;flex-wrap:wrap}.advp .yrs button{font:inherit;font-size:12.5px;padding:6px 10px;border-radius:999px;border:1px solid #cbd5e1;background:#f8fafc;cursor:pointer;color:#334155}
.advp .row.end{justify-content:flex-end;margin:4px 0 0}.sbtn.small{padding:10px 16px;font-size:14px}
.engines{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:-6px 0 12px;color:#cbd5e1;font-size:13px}
.chip{display:inline-flex;align-items:center;gap:7px;padding:7px 13px 7px 8px;border-radius:999px;font:inherit;font-size:14px;cursor:pointer;
color:#cbd5e1;background:rgba(255,255,255,.06);border:1px dashed rgba(255,255,255,.28);transition:all .15s}
.chip i{font-style:normal}.chip.on{color:#0f172a;background:#fff;border:1px solid #fff}
.chip:not(.on) i{opacity:.45}
.engines i,.srcs i{display:inline-grid;place-items:center;width:18px;height:18px;border-radius:50%;font-size:10.5px;font-weight:800;color:#fff;font-style:normal}
.s-D{background:#8b5cf6}.s-P{background:#2563eb}.s-O{background:#0d9488}
.srcs{display:inline-flex;gap:3px;flex:0 0 auto}.srcs i{width:16px;height:16px;font-size:9.5px}
.empty{display:none;color:#cbd5e1;text-align:center;padding:50px 10px;font-size:15px}
.morebtn{display:none;margin:22px auto 0}
.backup{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:center;margin-top:30px;color:#94a3b8;font-size:13px}
/* 팝업 */
.ov{position:fixed;inset:0;z-index:20;display:none;align-items:center;justify-content:center;padding:20px;
background:rgba(2,8,23,.62);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}
.ov.on{display:flex}
.panel{position:relative;width:min(780px,100%);max-height:88vh;max-height:min(88vh,calc(100dvh - 40px));overflow:auto;overscroll-behavior:contain;touch-action:pan-y;-webkit-overflow-scrolling:touch;background:#fff;border-radius:22px;
padding:26px 28px 22px;box-shadow:0 30px 80px rgba(0,0,0,.45)}
.panel:before{content:"";position:sticky;display:block;top:-26px;margin:-26px -28px 18px;height:6px;background:var(--c)}
.x{position:sticky;float:right;top:8px;z-index:6;margin:-12px -14px 0 8px;width:36px;height:36px;border-radius:50%;border:0;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.18);
background:#f1f5f9;color:#334155;font-size:20px;line-height:36px}
.p-top{display:flex;gap:10px;align-items:center;margin-bottom:8px;margin-right:44px}
.p-ttl{font-size:21px;line-height:1.35;font-weight:800;margin:0 40px 6px 0;color:#0f172a}
.p-meta{color:#64748b;font-size:13.5px;margin:0 40px 10px 0}
.p-tools{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:12px}
.p-tools .btn{padding:7px 12px;font-size:13px}.p-tools .sel{background:var(--c);color:#fff}
.p-hint{font-size:12.5px;color:#64748b}
.p-sel{-webkit-user-select:text;user-select:text}
.p-sel .p-ttl{margin-bottom:12px}
.p-abs p{margin:0 0 10px;font-size:15.5px;line-height:1.7;color:#1e293b}
.p-abs b{color:var(--c)}
.p-ko{margin-top:6px;padding:14px 16px;border-radius:14px;background:color-mix(in srgb,var(--c) 9%,transparent);
border:1px solid color-mix(in srgb,var(--c) 22%,transparent)}
.p-ko:empty{display:none}
.p-ko b{display:block;font-size:12.5px;color:var(--c);margin-bottom:4px;letter-spacing:.02em}
.p-ko p{margin:0 0 6px;font-size:15.5px;line-height:1.7;color:#1e293b;display:flex;gap:10px}.p-ko p:last-child{margin:0}
.p-ko i{font-style:normal;font-weight:700;color:var(--c);flex:0 0 auto;min-width:34px}
.p-foot{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-top:18px;padding-top:14px;border-top:1px solid #e2e8f0}
.p-foot>div{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.p-foot .btn,.p-tools .btn{white-space:nowrap;display:inline-flex;align-items:center;justify-content:center}
.btn{border:0;cursor:pointer;padding:9px 14px;border-radius:10px;background:#f1f5f9;color:#334155;font:inherit;font-size:14px;font-weight:600}
.btn.go{background:var(--c);color:#fff;text-decoration:none}
.btn.inst{text-decoration:none;background:#0f172a;color:#fff}
.p-tools .pdfadd,.p-tools .pdfopen{background:#fef3c7;color:#92400e}.p-tools .pdfdel{padding:7px 9px}
.haspdf{font-size:13px;flex:0 0 auto}.pdfuse{color:#fbbf24;font-weight:700}
.pdfv{display:none;position:fixed;inset:0;z-index:60;background:#1e293b;flex-direction:column}.pdfv.on{display:flex}
.pdfbar{display:flex;align-items:center;gap:8px;padding:max(10px,env(safe-area-inset-top)) 12px 10px;background:#0f172a;color:#e2e8f0}
.pdfbar .pdft{flex:1;min-width:0;font-size:13.5px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pdfbar .btn{padding:7px 11px;font-size:13px;background:#1e293b;color:#e2e8f0;text-decoration:none;flex:0 0 auto}
.pdfpages{flex:1;overflow:auto;-webkit-overflow-scrolling:touch;position:relative;touch-action:pan-x pan-y;padding:12px;display:flex;flex-direction:column;align-items:flex-start;gap:10px}
.pdfpages canvas{background:#fff;box-shadow:0 4px 18px rgba(0,0,0,.4);max-width:none;flex:none;margin:0 auto;will-change:transform}
.pdfmsg{color:#cbd5e1;margin-top:40px}.pdfif{width:100%;height:100%;border:0;background:#fff}
.btn.fav.on{background:#fef3c7;color:#b45309}

/* 지난 날짜 */
.arch{flex:1;min-height:0;display:flex;flex-direction:column}
.argrid{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));align-content:start}
.argrid.ms{grid-template-columns:repeat(4,1fr)}
.artile{font:inherit;cursor:pointer;text-decoration:none;border:0;border-radius:16px;padding:16px 12px;background:rgba(255,255,255,.94);color:#0f172a;
 display:flex;flex-direction:column;align-items:center;gap:4px;box-shadow:0 8px 24px rgba(2,8,23,.25)}
.artile b{font-size:24px}.artile span{font-size:12.5px;color:#64748b}.artile:disabled{opacity:.35;cursor:default}
.artile.favt b{color:#f59e0b}
.cal{display:grid;grid-template-columns:repeat(7,1fr);gap:6px;background:rgba(255,255,255,.94);border-radius:18px;padding:12px;box-shadow:0 10px 30px rgba(2,8,23,.28)}
.cal .dow{font-style:normal;text-align:center;font-size:12px;color:#64748b;font-weight:700;padding:2px 0}.cal .sun{color:#e11d48}.cal .sat{color:#2563eb}
.cday{font:inherit;position:relative;aspect-ratio:1/1;max-height:56px;border:0;border-radius:12px;background:#eff6ff;color:#1d4ed8;cursor:pointer;display:flex;align-items:center;justify-content:center;font-size:15px}
.cday b{font-weight:700}.cday.off{background:none;color:#cbd5e1;cursor:default}
.cday.today{box-shadow:inset 0 0 0 2px #2563eb}.cday.fav{background:#fef3c7;color:#92400e}
.cday em{position:absolute;top:1px;right:4px;font-style:normal;font-size:10px;color:#f59e0b}
.cday u{position:absolute;bottom:4px;left:50%;transform:translateX(-50%);width:6px;height:6px;border-radius:50%;background:#16a34a}
.cday.ed{outline:1px dashed #94a3b8}.cday.ed.sv{background:#dcfce7;color:#166534}.cday.busy{opacity:.4}
.arfoot{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:10px;min-height:20px}
.arfoot .use{font-size:12px;color:#cbd5e1}
.fpg{display:flex;gap:10px;align-items:center;justify-content:center;margin-top:12px;color:#e2e8f0}
.dayfav.on{background:#f59e0b;color:#fff;border-color:#fbbf24}
#aredit.on{background:#16a34a;color:#fff}
html.P .argrid{gap:8px;grid-template-columns:repeat(2,1fr)}html.P .argrid.ms{grid-template-columns:repeat(3,1fr)}
html.P .artile{padding:12px 8px;border-radius:14px}html.P .artile b{font-size:20px}
html.P .cal{gap:4px;padding:8px}html.P .cday{font-size:13.5px;border-radius:9px}
html.L .argrid{grid-template-columns:repeat(4,1fr);gap:8px}html.L .argrid.ms{grid-template-columns:repeat(6,1fr)}html.L .artile{padding:8px}html.L .artile b{font-size:18px}
html.L .cal{gap:3px;padding:6px 10px;grid-auto-rows:auto;flex:1;min-height:0;grid-template-rows:auto;align-content:stretch}html.L .cday{aspect-ratio:auto;max-height:none;font-size:12.5px;border-radius:7px;min-height:0}html.L .cal .dow{font-size:10.5px;padding:0}
@media(prefers-color-scheme:dark){.artile,.cal{background:rgba(15,23,42,.9);color:#e2e8f0}.cday{background:#1e293b;color:#93c5fd}.cday.off{color:#334155}.cday.fav{background:#451a03;color:#fcd34d}}
.months{display:grid;gap:16px;grid-template-columns:repeat(auto-fill,minmax(300px,1fr))}
.month{background:rgba(255,255,255,.94);border-radius:18px;padding:18px;box-shadow:0 10px 30px rgba(2,8,23,.28)}
.month h2{margin:0 0 10px;font-size:18px}
.month a{display:inline-block;margin:0 6px 8px 0;padding:6px 11px;border-radius:10px;background:#eff6ff;color:#1d4ed8;
text-decoration:none;font-size:14px;font-weight:600}
/* 휴대폰 가로 화면 */

@media(prefers-color-scheme:dark){
.card,.month,.tile{background:rgba(15,23,42,.88);box-shadow:0 10px 30px rgba(0,0,0,.45);color:#e2e8f0}
.tile.big{background:linear-gradient(150deg,rgba(15,23,42,.92),rgba(30,41,59,.92))}.tile li{color:#e2e8f0}
.ttl,.month h2{color:#e2e8f0}.au,.tile p{color:#94a3b8}.month a{background:#1e293b;color:#93c5fd}
.panel{background:#0f172a}.p-ttl{color:#f1f5f9}.p-abs p{color:#cbd5e1}.p-meta{color:#94a3b8}
.search{background:rgba(15,23,42,.9);color:#e2e8f0}
.sheet{background:#0f172a;color:#e2e8f0}.fbtn,.frow{background:#1e293b;border-color:#334155;color:#e2e8f0}.fbtn.on{background:#1e3a8a}
.fnew input,.frow input.rn{background:#0f172a;border-color:#334155;color:#e2e8f0}
.advp{background:rgba(15,23,42,.94)}.advp label{color:#cbd5e1}.advp input{background:#0f172a;border-color:#334155;color:#e2e8f0}
.advp .yrs button{background:#1e293b;border-color:#334155;color:#cbd5e1}
.btn,.x{background:#1e293b;color:#cbd5e1}.p-ko p{color:#e2e8f0}.p-foot{border-color:#1e293b}
.btn.fav.on{background:#422006;color:#fbbf24}}

/* ===== 휴대폰: 스크롤 없이 한 화면 ===== */




/* ===== 휴대폰 세로(P) / 가로(L) — 앱이 정한 방향에 따라 ===== */
html.P .tiles{grid-template-columns:1fr 1fr;gap:12px}
html.P .tile{min-height:0;padding:18px}
html.P .tile h2{font-size:19px}
html.P .tile.big,html.P .tile.wide{grid-column:span 2}
html.P .tile.big h2{font-size:24px}
html.P .grid{grid-template-columns:1fr}
html.P h1{font-size:27px}
html.P .card{min-height:0}
html.P .wrap{padding-bottom:calc(90px + env(safe-area-inset-bottom))}
html.P .tabs{position:fixed;z-index:15;left:0;right:0;bottom:0;display:grid;grid-template-columns:repeat(5,1fr);gap:0;
padding:6px 4px max(8px,env(safe-area-inset-bottom));background:rgba(8,20,40,.92);border-top:1px solid rgba(255,255,255,.12);
backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px)}
html.P .nav a.tab{flex-direction:column;gap:3px;padding:6px 0;font-size:10.5px;border-radius:12px;color:#94a3b8;justify-content:center}
html.P .nav a.tab.on{background:none;border-color:transparent;color:#fff}
html.P .nav a.tab.on svg{color:#60a5fa}
html.P .nav svg{width:22px;height:22px}
html.P .ov{padding:0;align-items:flex-end}
html.P .panel{max-height:92vh;max-height:calc(var(--ah,100dvh) - 24px);border-radius:22px 22px 0 0;padding:22px 18px 18px}
html.P .panel:before{top:-22px;margin:-22px -18px 16px}
html.P .p-ttl{font-size:19px}
html.P .nav{margin-bottom:10px}
html.P .brand{font-size:16px}
html.P .brand img{width:26px;height:26px}
html.P .head{margin-bottom:10px;align-items:center}
html.P h1{font-size:22px}
html.P .sub{font-size:12.5px;margin-top:2px}
html.P .head .pill{padding:6px 10px;font-size:12.5px}
html.P .grid{grid-template-columns:1fr 1fr;gap:9px}
html.P .card{min-height:0;padding:10px 11px 9px;gap:5px;border-radius:13px;overflow:hidden}
html.P .card:before{height:3px}
html.P .num{font-size:16px}
html.P .jr{font-size:10px;padding:2px 7px}
html.P .star{font-size:18px;padding-left:2px}
html.P .ttl{font-size:12.5px;line-height:1.32;-webkit-line-clamp:5}
html.P .au,html.P .more{display:none}
html.P body[data-mode=day] .wrap{height:100%;display:flex;flex-direction:column;
 padding-top:max(14px,env(safe-area-inset-top));padding-bottom:calc(76px + env(safe-area-inset-bottom))}
html.P body[data-mode=day] .grid{flex:1;min-height:0;grid-template-rows:repeat(5,minmax(0,1fr))}
/* 세로 화면 Today: 10×1 줄, 번호 | 제목 3줄 | ☆ (저널은 눌렀을 때 창에서) */
html.P body[data-mode=day] .grid{grid-template-columns:1fr;grid-template-rows:repeat(10,minmax(0,1fr));gap:5px}
html.P body[data-mode=day] .card{display:grid;grid-template-columns:30px 1fr 22px;grid-template-rows:1fr 1fr;column-gap:8px;row-gap:0;padding:4px 10px 4px 8px;align-items:center}
html.P body[data-mode=day] .card:before{height:auto;width:3px;top:0;bottom:0;right:auto}
html.P body[data-mode=day] .card .top{display:contents}
html.P body[data-mode=day] .card .num{grid-column:1;grid-row:1/3;font-size:17px;text-align:center}
html.P body[data-mode=day] .card .jr{display:none}
.ttlj{display:none}
html.P body[data-mode=day] .card .ttlj{display:inline;color:var(--c);font-weight:800;margin-right:5px}
html.P body[data-mode=day] .card .ttlj:after{content:' ·';color:#94a3b8;font-weight:700}
html.P body[data-mode=day] .card .star{grid-column:3;grid-row:1/3;font-size:17px;padding:0;justify-self:center}
html.P body[data-mode=day] .card .haspdf{grid-column:3;grid-row:1;font-size:11px;justify-self:center;align-self:end}
html.P body[data-mode=day] .card:has(.haspdf) .star{grid-row:2;align-self:start}
html.P body[data-mode=day] .card .ttl{grid-column:2;grid-row:1/3;font-size:12px;line-height:1.28;-webkit-line-clamp:3;margin:0}
html.P body[data-mode=home] .wrap{padding-top:max(14px,env(safe-area-inset-top))}
html.P .hero{padding:4px 0 14px}
html.P .hero .date{font-size:13px}
html.P .hero h1{font-size:38px;margin:2px 0 8px}
html.P .stats{gap:16px;font-size:12px}
html.P .stats b{font-size:20px}
html.P .tiles{grid-template-columns:repeat(3,1fr);gap:10px}
html.P .tile{padding:14px;gap:6px;border-radius:16px}
html.P .tile.big{grid-column:span 3}
html.P .tile.wide{grid-column:auto}
html.P .tile .go{display:none}
html.P .tile.big .go{display:block}
html.P .tile .ic{width:34px;height:34px;border-radius:10px}
html.P .tile .ic svg{width:18px;height:18px}
html.P .tile h2{font-size:15px}
html.P .tile.big h2{font-size:21px}
html.P .tile p{font-size:11.5px}
html.P .tile ol{gap:8px}
html.P .tile li{font-size:13px}
html.P .sbar{margin-bottom:8px}
html.P .search{padding:12px 14px}
html.P .sbtn{padding:0 14px}
html.P body[data-mode=search] .engines{flex-wrap:nowrap;overflow:hidden;margin:0 0 8px;padding:0;gap:6px}html.P body[data-mode=search] .engines>span{display:none}html.P body[data-mode=search] .chip{flex:1 1 0;min-width:0;justify-content:center;padding:6px 4px;font-size:12.5px;gap:5px;white-space:nowrap}
html.P body[data-mode=search] .engines span{flex:0 0 auto}
html.P .chip{flex:0 0 auto;font-size:13px;padding:6px 11px 6px 7px}
html.P .opts{margin-bottom:10px;font-size:12.5px;gap:10px}
html.P .count{font-size:12.5px}
html.L .wrap{padding-top:max(14px,env(safe-area-inset-top));padding-bottom:28px}
html.L .nav{margin-bottom:12px}
html.L .head{margin-bottom:12px}
html.L h1{font-size:22px}
html.L .sub{font-size:13px;margin-top:2px}
html.L .nav a.tab span{display:inline}
html.L .grid{grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:12px}
html.L .card{min-height:0;padding:13px 14px 12px;gap:7px;border-radius:14px}
html.L .num{font-size:19px}
html.L .ttl{font-size:14px;-webkit-line-clamp:4}
html.L .au{font-size:11.5px}
html.L .hero{padding:6px 0 14px}
html.L .hero h1{font-size:40px;margin:2px 0 6px}
html.L .stats b{font-size:19px}
html.L .tiles{grid-template-columns:1.6fr 1fr 1fr 1fr;grid-template-rows:auto}
html.L .tile.big,html.L .tile.wide{grid-row:auto;grid-column:auto}
html.L .tile{min-height:0;padding:16px;border-radius:18px}
html.L .tile.big h2,html.L .tile h2{font-size:18px}
html.L .tile ol{gap:6px}
html.L .tile li{font-size:13px}
html.L .tile li em{display:none}
html.L .tile p{font-size:12.5px}
html.L .ov{padding:10px}
html.L .panel{max-height:96vh;max-height:calc(var(--ah,100dvh) - 20px);padding:18px 22px 16px}
html.L .panel:before{top:-18px;margin:-18px -22px 12px}
html.L .nav{margin-bottom:6px}
html.L .brand{font-size:16px}
html.L .brand img{width:26px;height:26px}
html.L .nav a.tab{padding:6px 10px;font-size:13px}
html.L .head{margin-bottom:8px;align-items:center}
html.L h1{font-size:20px}
html.L .sub{font-size:12px}
html.L .head .pill{padding:5px 10px;font-size:12.5px}
html.L .card{min-height:0;padding:9px 11px 8px;gap:5px;border-radius:12px;overflow:hidden}
html.L .card:before{height:3px}
html.L .num{font-size:15px}
html.L .jr{font-size:10px;padding:2px 7px}
html.L .star{font-size:17px}
html.L .ttl{font-size:12.5px;line-height:1.3;-webkit-line-clamp:5}
html.L .au,html.L .more{display:none}
html.L .grid{grid-template-columns:repeat(5,minmax(0,1fr));gap:9px}
html.L body[data-mode=day] .wrap{height:100%;display:flex;flex-direction:column;
 padding-top:max(10px,env(safe-area-inset-top));padding-bottom:max(10px,env(safe-area-inset-bottom))}
html.L body[data-mode=day] .grid{flex:1;min-height:0;grid-template-rows:repeat(2,minmax(0,1fr))}
html.L body[data-mode=home] .wrap{height:100%;display:flex;flex-direction:column;padding-top:max(10px,env(safe-area-inset-top));padding-bottom:10px}
html.L .hero{display:flex;align-items:flex-end;gap:26px;padding:0 0 10px;flex-wrap:wrap}
html.L .hero .date{width:100%;font-size:12.5px}
html.L .hero h1{font-size:32px;margin:0}
html.L .stats{gap:16px;font-size:11.5px}
html.L .stats b{font-size:17px}
html.L .tiles{flex:1;min-height:0;grid-template-columns:1.7fr 1fr 1fr 1fr;grid-template-rows:minmax(0,1fr);gap:10px}
html.L .tile{min-height:0;padding:13px;gap:5px;border-radius:15px}
html.L .tile .ic{width:30px;height:30px;border-radius:9px}
html.L .tile .ic svg{width:16px;height:16px}
html.L .tile.big h2,html.L .tile h2{font-size:16px;margin:0}
html.L .tile p{font-size:11.5px}
html.L .tile ol{gap:6px;margin:2px 0}
html.L .tile li{font-size:12px}
html.L .tile li:nth-child(3),html.L .tile li em{display:none}
html.L .tile .go{font-size:12.5px}
html.L .sbar{margin-bottom:6px}
html.L .search{padding:10px 14px}
html.L .opts{margin-bottom:6px;font-size:12.5px}
html.L .count{margin:0 0 8px;font-size:12.5px}
html.P.short .hero{padding-bottom:8px}
html.P.short .hero h1{font-size:30px;margin:0 0 6px}
html.P.short .stats b{font-size:17px}
html.P.short .stats{font-size:11px}
html.P.short .tile{padding:11px}
html.P.short .tile.big h2{font-size:18px}
html.P.short .tile li:nth-child(3),html.P.short .tile li em{display:none}
html.P.short .tile ol{gap:6px}
html.P.short .tile .ic{width:30px;height:30px}
html.P.short .tile p{display:none}
html.P.short .ttl{font-size:12px;line-height:1.3;-webkit-line-clamp:3}

/* 앱 화면 틀: 페이지 전체는 움직이지 않고 한 화면에 고정 */
html.P body,html.L body{position:fixed;top:0;left:0;margin:0;min-height:0;width:var(--aw,100vw);height:var(--ah,100vh);overflow:hidden}
html.P .wrap,html.L .wrap{height:100%;overflow-y:auto;display:flex;flex-direction:column;-webkit-overflow-scrolling:touch}
html.rot body{transform-origin:0 0}
html.rot.r90 body{transform:rotate(90deg) translateY(-100%)}
html.rot.rm90 body{transform:rotate(-90deg) translateX(-100%)}
/* 컴퓨터(D): 모든 페이지를 한 화면에 */
html.D body{height:100vh;min-height:0;overflow:hidden}
html.D .wrap{height:100vh;display:flex;flex-direction:column;overflow-y:auto;padding-top:22px;padding-bottom:18px}
html.D .nav{margin-bottom:14px}
html.D .card{min-height:0;overflow:hidden}
html.D body[data-mode=day] .grid{flex:1;min-height:0;grid-template-columns:repeat(5,minmax(0,1fr));grid-template-rows:repeat(2,minmax(0,1fr))}
html.D body[data-mode=day] .head{margin-bottom:14px}
html.D body[data-mode=home] .hero{padding:4px 0 18px}
html.D body[data-mode=home] .tiles{flex:1;min-height:0;grid-template-rows:minmax(0,1fr) minmax(0,1fr)}
html.D body[data-mode=home] .tile{min-height:0;overflow:hidden}
html.D body[data-mode=search] .grid,html.D body[data-mode=fav] .grid{flex:1;min-height:0;align-content:stretch}
html.D body[data-mode=search] .head{display:none}
html.D .pager{display:flex}html.D .morebtn{display:none!important}
html.D .advp.open{position:fixed;z-index:30;left:50%;top:50%;transform:translate(-50%,-50%);width:min(720px,92%);max-height:90%;
overflow:auto;margin:0;box-shadow:0 30px 80px rgba(0,0,0,.5)}
html.D .advbg.on{display:block}
html.D body[data-mode=fav] .backup{margin-top:10px}
@media(max-height:760px){html.D body[data-mode=home] .hero h1{font-size:54px}html.D body[data-mode=home] .tile li em{display:none}
html.D .ttl{-webkit-line-clamp:4}}
/* 화면 방향 버튼 */
.orient{display:none;align-items:center;gap:5px;font:inherit;font-size:12.5px;font-weight:700;cursor:pointer;padding:6px 11px;border-radius:999px;
color:#e2e8f0;background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.22);margin-left:8px}
html.P .orient,html.L .orient{display:inline-flex}
html.P .nav{flex-wrap:nowrap}
/* 검색·즐겨찾기: 결과를 한 화면에 맞추고 페이지로 넘김 */
.pager{display:none;align-items:center;justify-content:center;gap:12px;margin-top:9px;color:#e2e8f0;font-size:13.5px}
.pager button{font:inherit;font-size:13.5px;font-weight:700;cursor:pointer;padding:7px 16px;border-radius:999px;color:#e2e8f0;
background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.22)}
.pager button:disabled{opacity:.3}
html.P .pager,html.L .pager{display:flex}
html.P .morebtn,html.L .morebtn{display:none!important}
html.P body[data-mode=search] .grid,html.P body[data-mode=fav] .grid,
html.L body[data-mode=search] .grid,html.L body[data-mode=fav] .grid{flex:1;min-height:0;align-content:stretch}
html.P body[data-mode=search] .head,html.L body[data-mode=search] .head{display:none}
html.L body[data-mode=fav] .head{margin-bottom:6px}
html.P body[data-mode=fav] .backup,html.L body[data-mode=fav] .backup{margin-top:8px;font-size:11.5px;gap:6px}
html.P body[data-mode=fav] .backup span,html.L body[data-mode=fav] .backup span{display:none}
html.P body[data-mode=fav] .backup .pill,html.L body[data-mode=fav] .backup .pill{padding:5px 11px;font-size:12px}html.P body[data-mode=fav] .dirtip,html.L body[data-mode=fav] .dirtip{font-size:11px}html.P .empty,html.L .empty{padding:8px 10px;font-size:13px}html.P .libhow,html.L .libhow,html.P .apklink,html.L .apklink{font-size:11px}html.P .updbtn,html.L .updbtn,html.P .helpbtn,html.L .helpbtn,html.P .alarmbtn,html.L .alarmbtn{font-size:11.5px;padding:4px 9px}html.P .hcards ul{font-size:14px}html.L .hcards ul{font-size:13px;gap:6px}html.L .hcards{padding:10px 16px}html.L .hhead{padding:8px 14px}html.P .lhow{display:none}html.P .librow{gap:6px}
html.L .sbar{margin-bottom:6px}html.L .opts{margin-bottom:6px}html.L .engines{margin:0 0 6px}
html.L body[data-mode=search] .engines,html.L body[data-mode=search] .opts{display:inline-flex;vertical-align:middle;margin-right:10px}
html.P .count,html.L .count{margin:0 0 6px;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
html.P .opts{gap:6px;font-size:11.5px;flex-wrap:nowrap;overflow:hidden}html.P #pmopts{gap:6px!important;flex-wrap:nowrap!important}html.P .opts .lg{display:none}html.P .opts .sh{display:inline}html.P .opts select{padding:5px 8px;font-size:12px}
html.P .advbtn,html.L .advbtn{padding:5px 11px;font-size:12.5px;flex:0 0 auto}
/* Advanced 조건 창: 화면을 밀지 않고 위에 뜸 */
.advbg{display:none;position:fixed;inset:0;z-index:29;background:rgba(2,8,23,.55)}
html.P .advp.open,html.L .advp.open{position:fixed;z-index:30;left:50%;top:50%;transform:translate(-50%,-50%);
width:min(680px,92%);max-height:90%;overflow:auto;margin:0;box-shadow:0 30px 80px rgba(0,0,0,.5)}
html.P .advbg.on,html.L .advbg.on{display:block}
html.L .advp .row{margin-bottom:6px}html.L .advp input{padding:6px 10px;font-size:14px}
"""

ICON = {
    "home": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/></svg>',
    "today": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M8 3v4M16 3v4M3 10h18"/></svg>',
    "fav": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/></svg>',
    "archive": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="5" rx="1.5"/><path d="M5 9v10a2 2 0 002 2h10a2 2 0 002-2V9M10 13h4"/></svg>',
    "search": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>',
}

JS = r"""
const A=__ACCENTS__,KEY='sd-favs',MODE=document.body.dataset.mode,SPINE_J=__SPINEJ__;
const grid=document.getElementById('grid'),q=document.getElementById('q'),empty=document.getElementById('empty');
const ov=document.getElementById('ov'),pn=ov?ov.querySelector('.panel'):null;
let D=[],cur=-1;
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function favs(){try{return JSON.parse(localStorage.getItem(KEY))||{}}catch(e){return{}}}
function setFavs(f){try{localStorage.setItem(KEY,JSON.stringify(f))}catch(e){console.log('favorites not saved',e)}}
const PKEY='sd-proxy',LIBPM=__LIBPM__,LKEY='sd-lib-login',LMIN=__LIBMIN__;
const LIVE={has:false,on:null,t:0};
function libOn(){if(LIVE.on!==null)return LIVE.on?(LIVE.t||Date.now()):0;
 try{const t=+localStorage.getItem(LKEY)||0;return t&&Date.now()-t<LMIN*60000?t:0}catch(e){return 0}}
window.addEventListener('message',e=>{if(e.source!==window||!e.data||!e.data.sdLib)return;LIVE.has=true;
 if(e.data.on!==null){LIVE.on=!!e.data.on;LIVE.t=e.data.t||Date.now();if(!LIVE.on){try{localStorage.removeItem(LKEY)}catch(x){}}}paintLib()});
function paintLib(){const t=libOn(),hm=t?new Date(t).toTimeString().slice(0,5):'';
 document.querySelectorAll('.libbtn').forEach(b=>{b.classList.toggle('on',!!t);const l=b.querySelector('.lt');
  if(l)l.textContent=t?(LIVE.on?'✓ 도서관 로그인됨 · 확인 '+hm:'✓ 도서관 로그인됨 · '+hm):b.dataset.label});
 document.querySelectorAll('.libx').forEach(x=>x.hidden=!t||LIVE.on!==null);}
function proxyPrefix(){try{return localStorage.getItem(PKEY)||''}catch(e){return''}}
function pmidOf(a){const m=/^pmid:(\d+)/.exec(a&&a.id||'')||/pubmed\.ncbi\.nlm\.nih\.gov\/(\d+)/.exec(a&&a.url||'');return m?m[1]:''}
function proxied(a){if(!a)return'';
 if(LIBPM){/* 도서관 PubMed 입구와 같은 방식: PubMed 주소에 학교 otool을 붙여서 연다 */
  const om=/[?&]otool=([^&#]+)/.exec(LIBPM),otool=om?om[1]:'',at=LIBPM.search(/https?:\/\/(pubmed\.ncbi|www\.ncbi)/),pre=at>0?LIBPM.slice(0,at):'';
  const pm=pmidOf(a),q=a.doi?a.doi+'[doi]':'"'+String(a.title||'').replace(/"/g,'')+'"[ti]';
  let u=pm?'https://pubmed.ncbi.nlm.nih.gov/'+pm+'/':'https://pubmed.ncbi.nlm.nih.gov/?term='+encodeURIComponent(q);
  if(otool)u+=(u.includes('?')?'&':'?')+'otool='+otool;
  return pre+u}
 const p=proxyPrefix();if(!p)return'';
 if(/\{(doi|doi_enc|pmid)\}/.test(p)){/* 도서관 원문찾기(Full Text Finder) 주소 틀 */
  const doi=a.doi||'',pm=pmidOf(a);
  if((/\{doi|\{doi_enc/.test(p)&&!doi)&&!(/\{pmid\}/.test(p)&&pm))return a.url;
  return p.replace(/\{doi_enc\}/g,encodeURIComponent(doi)).replace(/\{doi\}/g,doi).replace(/\{pmid\}/g,pm)}
 if(p.includes('{hostpath}')){/* lib.cuk.ac.kr/pubmed.ncbi.nlm.nih.gov/… 처럼 주소 뒤에 사이트 주소를 붙이는 방식 */
  const t=String(a.url||'').startsWith('https://pubmed.ncbi.nlm.nih.gov/')||!a.doi?a.url:'https://doi.org/'+a.doi;
  return p.replace('{hostpath}',t.replace(/^https?:\/\//,''))}
 const t=a.doi?'https://doi.org/'+a.doi:a.url;return p.includes('{url}')?p.replace('{url}',t):p+t}
function normProxy(v,a){v=String(v||'').trim();if(!v)return'';
 if(a){const doi=String(a.doi||''),pm=pmidOf(a);let t=v,hit=false;
  if(doi){const forms=[[encodeURIComponent(doi),'{doi_enc}'],[encodeURIComponent(doi).toLowerCase(),'{doi_enc}'],[doi,'{doi}']];
   const rx=x=>new RegExp(x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),'gi');
   for(const [f,ph] of forms){if(f&&rx(f).test(t)){t=t.replace(rx(f),ph);hit=true}}}
  if(pm){const r=new RegExp('(^|[^0-9])'+pm+'(?![0-9])','g');if(r.test(t)){t=t.replace(new RegExp('(^|[^0-9])'+pm+'(?![0-9])','g'),'$1{pmid}');hit=true}}
  if(hit)return t}
 if(/link\.n2s\?url=|_Lib_Proxy_Url|\{url\}|\{hostpath\}|login\?url=/i.test(v))return v;
 const m=/^(https?:\/\/[^/]+\/)((?:[a-z0-9-]+\.)+[a-z]{2,}(?:[\/?#].*)?)$/i.exec(v);   /* 예시 주소 전체를 붙여넣은 경우 */
 return m?m[1]+'{hostpath}':v}
function askProxy(){const cur=proxyPrefix();
 const v=prompt('도서관 교외접속 주소를 붙여넣으세요.\n도서관 홈페이지 > 교외접속 안내에 있는 "주소 앞에 붙이는 주소"예요.\n예) https://○○○.cuk.ac.kr/link.n2s?url=\n예) https://○○○.cuk.ac.kr/_Lib_Proxy_Url/\n이 팝업의 논문을 도서관 「원문 찾기」 화면으로 연 주소를 통째로 붙여넣으면, 다른 논문도 같은 화면으로 열려요.\n(지우려면 빈칸으로 확인)',cur);
 if(v===null)return false;const nv=normProxy(v,cur>=0?D[cur]:null);try{nv?localStorage.setItem(PKEY,nv):localStorage.removeItem(PKEY)}catch(e){}return !!nv}
function md(d){if(!d)return'';const p=d.split('-');return (+p[1])+'/'+(+p[2])}
function label(i){const a=D[i];if(a.__n)return a.__n;return MODE==='day'?String(i+1).padStart(2,'0'):(a.date?md(a.date):(a.year||''))}
function counts(){const n=Object.keys(favs()).length;document.querySelectorAll('.fc').forEach(e=>e.textContent=n)}
function toggle(a,fromModal){if(!a)return;const f=favs();
 if(f[a.id])delete f[a.id];else{f[a.id]=Object.assign({},a,{saved:Date.now()});delete f[a.id].__n}
 setFavs(f);if(MODE==='fav'&&!fromModal)load();else paint()}
function paint(){const f=favs();
 document.querySelectorAll('[data-star]').forEach(b=>{const a=D[+b.dataset.star],on=!!(a&&f[a.id]);
  b.classList.toggle('on',on);b.textContent=on?'★':'☆';b.setAttribute('aria-pressed',on)});
 if(pn){const fb=pn.querySelector('.fav');if(cur>=0&&D[cur]){const on=!!f[D[cur].id];fb.classList.toggle('on',on);fb.textContent=on?'★ 저장됨':'☆ 즐겨찾기'}}
 counts()}
function srcs(a){if(MODE!=='search'||!a.src)return'';const L={'보관함':'D','PubMed':'P','OpenAlex':'O'};
 return '<span class="srcs">'+a.src.map(s=>'<i class="s-'+L[s]+'" title="'+s+'">'+L[s]+'</i>').join('')+'</span>'}
let PG=0,PS=0,CANMORE=false;
const de=document.documentElement;
function paged(){return (MODE==='search'||MODE==='fav')&&!!grid&&['P','L','D'].some(c=>de.classList.contains(c))}
function calcPS(){if(!paged()){PS=0;if(grid)grid.style.gridTemplateRows='';return}
 const P=de.classList.contains('P'),Dk=de.classList.contains('D');
 const cols=P?2:(Dk?Math.max(1,getComputedStyle(grid).gridTemplateColumns.split(' ').length):5);
 const gap=Dk?16:9,minH=P?(de.classList.contains('short')?82:98):(Dk?(innerHeight<760?170:205):100);
 grid.style.gridTemplateRows='';const keep=grid.innerHTML;grid.innerHTML='';
 const h=grid.clientHeight;grid.innerHTML=keep;
 const rows=Math.max(1,Math.min(Dk?3:6,Math.floor((h+gap)/(minH+gap))));PS=rows*cols;
 grid.style.gridTemplateRows=`repeat(${rows},minmax(0,1fr))`}
function pager(){const pg=document.getElementById('pager');if(!pg)return;
 const pages=Math.max(1,Math.ceil(D.length/(PS||1)));
 document.getElementById('pinfo').textContent=D.length?`${PG+1} / ${pages}${CANMORE?'+':''}`:'0';
 document.getElementById('pprev').disabled=PG<=0;
 document.getElementById('pnext').disabled=!(PG<pages-1||CANMORE)}
function render(){if(!grid)return;
 let idx=D.map((a,i)=>i);
 if(PS){const pages=Math.max(1,Math.ceil(D.length/PS));if(PG>pages-1)PG=pages-1;if(PG<0)PG=0;idx=idx.slice(PG*PS,(PG+1)*PS)}
 grid.innerHTML=idx.map(i=>[D[i],i]).map(([a,i])=>`<div class="card" tabindex="0" role="button" style="--c:${A[i%A.length]}" data-i="${i}">
<div class="top"><span class="num">${esc(label(i))}</span><span class="jr">${esc(a.journal)}</span>${srcs(a)}${MODE==='fav'?`<button class="fold" data-fold="${i}" aria-label="폴더 옮기기" title="${esc(a.folder||'미분류')}">📁</button>`:''}<button class="star" data-star="${i}" aria-label="즐겨찾기">☆</button></div>
<div class="ttl">${a.mine?`<span class="mine-tag">🎯</span>`:''}<span class="ttlj">${esc(a.journal)}</span>${esc(a.title)}</div><div class="au">${MODE==='fav'?`<b class="ftag">📁 ${esc(a.folder||'미분류')}</b> `:''}${esc([a.year,a.authors].filter(Boolean).join(' · '))}</div>
<div class="more">초록 보기 →</div></div>`).join('');
 if(empty)empty.style.display=D.length?'none':'block';pager();paint();markPdf();fitTtl()}
// 세로 Today: 카드 높이에 들어가는 줄 수만큼만 보여 주고, 넘치면 마지막 줄 끝에 … (줄이 반쯤 잘리지 않게)
function fitTtl(){if(!(MODE==='day'&&document.documentElement.classList.contains('P')))return;
 document.querySelectorAll('.grid .card .ttl').forEach(t=>{t.style.cssText='';
  const c=t.closest('.card'),cs=getComputedStyle(c),room=c.clientHeight-parseFloat(cs.paddingTop)-parseFloat(cs.paddingBottom);
  // 3줄(글자 11px 이상)이 들어가면 3줄, 아니면 2줄은 꼭 보이게 글자를 맞춤(최소 9.5px). 넘치면 마지막 줄 끝에 …
  let n=3,f=Math.min(12,room/(3*1.28));if(f<11){n=2;f=Math.max(9.5,Math.min(12,room/(2*1.28)))}
  f=Math.floor(f*10)/10;t.style.fontSize=f+'px';t.style.lineHeight='1.28';t.style.webkitLineClamp=n;t.style.maxHeight=(n*f*1.28+.5)+'px'})}
/* 날짜 화면: 목록을 좌우로 밀어 전날(오른쪽으로) / 다음날(왼쪽으로) */
if(MODE==='day'&&grid)(function(){const de=document.documentElement;let S=null;
 const local=(dx,dy)=>de.classList.contains('r90')?[dy,-dx]:de.classList.contains('rm90')?[-dy,dx]:[dx,dy];
 const reset=()=>{grid.style.transition='transform .18s ease,opacity .18s ease';grid.style.transform='';grid.style.opacity=''};
 grid.addEventListener('touchstart',e=>{S=null;if(e.touches.length!==1||(ov&&ov.classList.contains('on')))return;const t=e.touches[0];S={x:t.clientX,y:t.clientY,t:performance.now(),h:null,lx:0}},{passive:true});
 grid.addEventListener('touchmove',e=>{if(!S)return;if(e.touches.length!==1){S=null;reset();return}const t=e.touches[0];const [lx,ly]=local(t.clientX-S.x,t.clientY-S.y);
  if(S.h===null&&Math.hypot(lx,ly)>10)S.h=Math.abs(lx)>Math.abs(ly)*1.4;
  if(S.h){const to=document.querySelector(lx<0?'.dnext':'.dprev');S.lx=lx;grid.style.transition='none';grid.style.transform=`translateX(${lx*(to?.45:.12)}px)`;grid.style.opacity=String(Math.max(.5,1-Math.abs(lx)/500))}},{passive:true});
 grid.addEventListener('touchend',()=>{if(!S)return;const {h,lx}=S,fast=Math.abs(lx)/Math.max(1,performance.now()-S.t)>.45;S=null;if(!h)return;
  const to=document.querySelector(lx<0?'.dnext':'.dprev');
  if(to&&(Math.abs(lx)>80||(fast&&Math.abs(lx)>40))){grid.style.transition='transform .15s ease,opacity .15s ease';grid.style.transform=`translateX(${lx<0?-120:120}px)`;grid.style.opacity='0';setTimeout(()=>{location.href=to.href},120)}
  else reset()});
 grid.addEventListener('touchcancel',()=>{S=null;reset()});
 addEventListener('pageshow',reset)})();
try{new ResizeObserver(()=>fitTtl()).observe(grid)}catch(e){addEventListener('resize',fitTtl)}
function match(a,words){const s=[a.title,a.journal,a.authors,a.year,a.ko,(a.abstract||[]).map(x=>x[1]).join(' ')].join(' ').toLowerCase();
 return words.every(w=>s.includes(w))}
function words(){return (q.value||'').toLowerCase().trim().split(/\s+/).filter(Boolean)}
function show(i){if(!D.length||!pn)return;cur=(i+D.length)%D.length;const a=D[cur];pn.style.setProperty('--c',A[cur%A.length]);
 pn.querySelector('.num').textContent=label(cur);
 pn.querySelector('.jr').textContent=a.journal;pn.querySelector('.p-ttl').textContent=a.title;
 pn.querySelector('.p-meta').textContent=[a.year,a.authors,a.date?md(a.date)+' 소개':'',a.src&&MODE==='search'?'출처: '+a.src.join(' + '):''].filter(Boolean).join(' · ');
 pn.querySelector('.p-abs').innerHTML=(a.abstract||[]).length?(a.abstract).map(([l,t])=>'<p>'+(l?'<b>'+esc(l)+'.</b> ':'')+esc(t)+'</p>').join(''):'<p>초록이 없습니다.</p>';
 pn.querySelector('.p-ko').innerHTML=a.ko?'<b>한글 요약 · AI</b>'+a.ko.split(/\n+/).filter(x=>x.trim()).map(x=>{
  const m=x.replace(/^[-*\s]+/,'').replace(/\*\*/g,'').match(/^(배경|방법|결과|결론)\s*[:：]\s*(.*)$/);
  return m?'<p><i>'+m[1]+'</i>'+esc(m[2])+'</p>':'<p>'+esc(x)+'</p>'}).join(''):'';
 pn.querySelector('.go').href=(LIBPM&&pmidOf(a)?proxied(a):'')||a.url;pdfBtns(a);paintLib();pn.querySelector('.p-hint').textContent='';
 window.getSelection().removeAllRanges();ov.classList.add('on');document.body.style.overflow='hidden';pn.scrollTop=0;paint()}
/* 기기 안 PDF 보관 (IndexedDB) — 서버로 올라가지 않음 */
let PDFKEYS=new Set(),_pdb=null;
function pdb(){if(_pdb)return _pdb;_pdb=new Promise((res,rej)=>{const r=indexedDB.open('sd-pdf',2);
 r.onupgradeneeded=()=>{const db=r.result;if(!db.objectStoreNames.contains('pdf'))db.createObjectStore('pdf');if(!db.objectStoreNames.contains('meta'))db.createObjectStore('meta')};
 r.onsuccess=()=>res(r.result);r.onerror=()=>{_pdb=null;rej(r.error)}});return _pdb}
function storeReq(name,mode,fn){return pdb().then(db=>new Promise((res,rej)=>{const tx=db.transaction(name,mode),st=tx.objectStore(name),rq=fn(st);
 tx.oncomplete=()=>res(rq&&rq.result);tx.onerror=()=>rej(tx.error)}))}
function pdbReq(mode,fn){return storeReq('pdf',mode,fn)}
/* PDF 보관 폴더 (컴퓨터 크롬·엣지에서만: 폴더를 고르면 PDF를 그 안에 복사) */
const HAS_FS=typeof window.showDirectoryPicker==='function';
async function dirHandle(){try{return await storeReq('meta','readonly',st=>st.get('dir'))||null}catch(e){return null}}
async function pickDir(){const h=await window.showDirectoryPicker({id:'spine-daily-pdf',mode:'readwrite'});await storeReq('meta','readwrite',st=>st.put(h,'dir'));paintDir();return h}
async function paintDir(){const b=document.getElementById('pdfdir'),tip=document.getElementById('pdfdirtip');if(!b)return;
 if(!HAS_FS||window.SDApp){b.hidden=true;if(tip){tip.hidden=false;if(window.SDApp)tip.textContent='📱 앱에서 받은 PDF는 다운로드/spine 10 폴더에도 저장돼요'}return}b.hidden=false;const h=await dirHandle();b.textContent='💾 PDF 보관 폴더: '+(h?h.name:'지정 안 함')}
function pdfFileName(a){const first=String(a.authors||'').split(/[\s,]+/)[0]||'paper';
 return (first+'_'+(a.year||'')+'_'+String(a.title||'').slice(0,80)).replace(/[\\/:*?"<>|]+/g,' ').replace(/\s+/g,' ').trim()+'.pdf'}
async function copyToDir(a,file,folder){const h=await dirHandle();if(!h)return'';
 let p=await h.queryPermission({mode:'readwrite'});if(p!=='granted')p=await h.requestPermission({mode:'readwrite'});if(p!=='granted')return'';
 const sub=await h.getDirectoryHandle(folder||'미분류',{create:true}),name=pdfFileName(a),fh=await sub.getFileHandle(name,{create:true});
 const w=await fh.createWritable();await w.write(file);await w.close();return h.name+'/'+(folder||'미분류')+'/'+name}
const pdfPut=(id,rec)=>pdbReq('readwrite',st=>st.put(rec,id)),pdfGet=id=>pdbReq('readonly',st=>st.get(id)),pdfDel=id=>pdbReq('readwrite',st=>st.delete(id));
async function refreshPdfKeys(){try{PDFKEYS=new Set(await pdbReq('readonly',st=>st.getAllKeys()))}catch(e){PDFKEYS=new Set()}}
async function pdfUsage(){try{const all=await pdbReq('readonly',st=>st.getAll());return{n:all.length,mb:all.reduce((t,r)=>t+(r.size||0),0)/1048576}}catch(e){return{n:0,mb:0}}}
function pdfBtns(a){const has=a&&PDFKEYS.has(a.id);pn.querySelector('.pdfopen').hidden=!has;pn.querySelector('.pdfdel').hidden=!has;
 pn.querySelector('.pdfadd').textContent=has?'📎 PDF 바꾸기':'📎 PDF 저장'}
async function savePdf(a,file){if(!a||!file)return;const hint=pn.querySelector('.p-hint');
 if(!/pdf$/i.test(file.type)&&!/\.pdf$/i.test(file.name)){hint.textContent='PDF 파일만 저장할 수 있어요';return}
 try{try{navigator.storage&&navigator.storage.persist&&navigator.storage.persist()}catch(e){}
  await pdfPut(a.id,{blob:file,name:file.name,size:file.size,t:Date.now(),title:a.title});PDFKEYS.add(a.id);
  const f=favs();if(!f[a.id]){f[a.id]=Object.assign({},a,{saved:Date.now()});delete f[a.id].__n;setFavs(f)}
  let copied='';if(HAS_FS){try{copied=await copyToDir(a,file,(favs()[a.id]||{}).folder||'')}catch(e){console.log(e)}}
  hint.textContent=`PDF 저장됨 (${(file.size/1048576).toFixed(1)}MB) · 즐겨찾기에도 추가했어요`+(copied?` · 보관 폴더: ${copied}`:'');pdfBtns(a);paint();markPdf()}
 catch(e){hint.textContent='저장하지 못했어요: 기기 저장 공간을 확인해주세요'}}
/* 안드로이드 앱: 앱 안 브라우저에서 받은 PDF를 마지막으로 원문을 연 논문에 붙임 */
function lastOpen(a){if(a&&window.SDApp)try{localStorage.setItem('sd-last-open',JSON.stringify({a,t:Date.now()}))}catch(e){}}
function appToast(m){try{window.SDApp?SDApp.toast(m):console.log(m)}catch(e){}}
async function attachPdf(a,file){await pdfPut(a.id,{blob:file,name:file.name,size:file.size,t:Date.now(),title:a.title});PDFKEYS.add(a.id);
 const f=favs();if(!f[a.id]){f[a.id]=Object.assign({},a,{saved:Date.now()});delete f[a.id].__n;setFavs(f)}
 try{if(pn&&ov.classList.contains('on')&&D[cur]&&D[cur].id===a.id){pdfBtns(a);pn.querySelector('.p-hint').textContent='📥 받은 PDF를 붙였어요'}}catch(e){}
 try{markPdf();if(typeof paint==='function')paint()}catch(e){}}
window.sdAppPdf=async function(name){try{const r=await fetch('__app_pdf__/'+encodeURIComponent(name)+'?t='+Date.now(),{cache:'no-store'});if(!r.ok)return;
 const file=new File([await r.blob()],name,{type:'application/pdf'});let a=null;
 try{const w=JSON.parse(localStorage.getItem('sd-last-open')||'null');if(w&&Date.now()-w.t<3*3600000)a=w.a}catch(e){}
 if(!a){appToast('PDF는 다운로드/spine 10에 저장했어요. 논문 창의 📎로 붙여 주세요');return}
 await attachPdf(a,file);try{localStorage.removeItem('sd-last-open')}catch(e){}
 appToast('📎 PDF를 붙였어요: '+String(a.title||'').slice(0,50))}catch(e){console.log(e)}};
function markPdf(){document.querySelectorAll('.card').forEach(c=>{const a=D[+c.dataset.i],has=a&&PDFKEYS.has(a.id);
 let b=c.querySelector('.haspdf');if(has&&!b){b=document.createElement('span');b.className='haspdf';b.textContent='📄';b.title='PDF 저장됨';
  c.querySelector('.top .jr').after(b)}else if(!has&&b)b.remove()})}
/* PDF 뷰어: pdf.js로 모든 페이지를 그려서 아이폰에서도 전체가 보이게 */
const PDFJS='https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/';let _pdfjs=null,PV={doc:null,zoom:1,url:''};
function loadPdfJs(){if(_pdfjs)return _pdfjs;_pdfjs=new Promise((res,rej)=>{if(window.pdfjsLib)return res(window.pdfjsLib);
 const sc=document.createElement('script');sc.src=PDFJS+'pdf.min.js';
 sc.onload=()=>{window.pdfjsLib.GlobalWorkerOptions.workerSrc=PDFJS+'pdf.worker.min.js';res(window.pdfjsLib)};
 sc.onerror=()=>{_pdfjs=null;rej(new Error('viewer'))};document.head.appendChild(sc)});return _pdfjs}
const pv=document.getElementById('pdfv');
async function drawPdf(){if(!PV.doc)return;const box=pv.querySelector('.pdfpages');box.innerHTML='';
 const cw=Math.max(200,Math.min(900,box.clientWidth-24)),dpr=Math.min(2.5,window.devicePixelRatio||1);
 for(let i=1;i<=PV.doc.numPages;i++){const pg=await PV.doc.getPage(i),v1=pg.getViewport({scale:1}),sc=cw*PV.zoom/v1.width,vp=pg.getViewport({scale:sc*dpr});
  const css=v1.width*sc,ed=Math.min(dpr,4096/css),vq=ed===dpr?vp:pg.getViewport({scale:sc*ed});
  const cv=document.createElement('canvas');cv.width=vq.width;cv.height=vq.height;cv.style.width=(vq.width/ed)+'px';cv.style.height=(vq.height/ed)+'px';
  box.appendChild(cv);await pg.render({canvasContext:cv.getContext('2d'),viewport:vq}).promise}}
async function openPdf(a){const rec=a&&await pdfGet(a.id).catch(()=>null);if(!rec)return;
 if(PV.url)URL.revokeObjectURL(PV.url);PV.url=URL.createObjectURL(rec.blob);PV.zoom=1;PV.rec=rec;PV.title=a.title||'';
 pv.querySelector('.pdft').textContent=a.title;const dl=pv.querySelector('.pdfdl');dl.href=PV.url;dl.download=rec.name||'paper.pdf';const sv=pv.querySelector('.pdfsave');sv.href=PV.url;sv.download=rec.name||'paper.pdf';
 const box=pv.querySelector('.pdfpages');box.innerHTML='<div class="pdfmsg">PDF 여는 중…</div>';pv.classList.add('on');
 try{const lib=await loadPdfJs();PV.doc=await lib.getDocument({data:new Uint8Array(await rec.blob.arrayBuffer())}).promise;await drawPdf()}
 catch(e){PV.doc=null;box.innerHTML='<iframe class="pdfif" title="PDF"></iframe>';box.querySelector('iframe').src=PV.url}}
/* PDF 손가락 확대: 두 손가락으로 벌리면 그 자리를 중심으로 확대, 손을 떼면 선명하게 다시 그림 */
(function(){const box=pv&&pv.querySelector('.pdfpages');if(!box)return;let st=null;
 const dist=t=>Math.hypot(t[0].clientX-t[1].clientX,t[0].clientY-t[1].clientY);
 const cvs=()=>[...box.querySelectorAll('canvas')];
 box.addEventListener('touchstart',e=>{if(e.touches.length!==2||!PV.doc)return;const r=box.getBoundingClientRect();
  const cx=(e.touches[0].clientX+e.touches[1].clientX)/2-r.left,cy=(e.touches[0].clientY+e.touches[1].clientY)/2-r.top;
  st={d:dist(e.touches),cx,cy,ox:box.scrollLeft+cx,oy:box.scrollTop+cy,s:1};
  cvs().forEach(c=>{c.style.transformOrigin=`${st.ox-c.offsetLeft}px ${st.oy-c.offsetTop}px`})},{passive:true});
 box.addEventListener('touchmove',e=>{if(!st||e.touches.length!==2)return;e.preventDefault();
  st.s=Math.min(4/PV.zoom,Math.max(.5/PV.zoom,dist(e.touches)/st.d));cvs().forEach(c=>c.style.transform=`scale(${st.s})`)},{passive:false});
 const end=async()=>{if(!st)return;const {s,ox,oy,cx,cy}=st;st=null;
  if(Math.abs(s-1)<.03){cvs().forEach(c=>c.style.transform='');return}
  const old=PV.zoom;PV.zoom=Math.min(4,Math.max(.5,old*s));const k=PV.zoom/old;
  await drawPdf();box.scrollLeft=ox*k-cx;box.scrollTop=oy*k-cy};
 box.addEventListener('touchend',e=>{if(e.touches.length<2)end()});box.addEventListener('touchcancel',end)})();
/* 화면 방향 고정(돌린 화면)에서 손가락 스크롤: 휴대폰 브라우저는 돌린 화면 안의 스크롤 방향을 제대로 못 맞춰서
   (위로 쓸어도 옆으로 밀리는 식) 직접 계산해서 움직임. 관성도 흉내냄 */
(function(){const de=document.documentElement;let T=null,raf=0;
 const scroller=el=>{for(;el&&el!==document.body;el=el.parentElement){const cs=getComputedStyle(el);
   if((/(auto|scroll)/.test(cs.overflowY)&&el.scrollHeight>el.clientHeight+1)||(/(auto|scroll)/.test(cs.overflowX)&&el.scrollWidth>el.clientWidth+1))return el}return null};
 const local=(dx,dy)=>de.classList.contains('r90')?[dy,-dx]:de.classList.contains('rm90')?[-dy,dx]:[dx,dy];
 addEventListener('touchstart',e=>{cancelAnimationFrame(raf);T=null;if(!de.classList.contains('rot')||e.touches.length!==1)return;
  const el=scroller(e.target);if(!el)return;const t=e.touches[0];T={el,x:t.clientX,y:t.clientY,vx:0,vy:0,t:performance.now(),moved:false}},{passive:true,capture:true});
 addEventListener('touchmove',e=>{if(!T)return;if(e.touches.length!==1){T=null;return}const t=e.touches[0],now=performance.now();
  const [lx,ly]=local(t.clientX-T.x,t.clientY-T.y);if(!T.moved&&Math.hypot(lx,ly)<4)return;T.moved=true;e.preventDefault();
  T.el.scrollLeft-=lx;T.el.scrollTop-=ly;const dt=Math.max(1,now-T.t);T.vx=.8*(lx/dt)+.2*T.vx;T.vy=.8*(ly/dt)+.2*T.vy;T.x=t.clientX;T.y=t.clientY;T.t=now},{passive:false,capture:true});
 addEventListener('touchend',()=>{if(!T||!T.moved){T=null;return}let {el,vx,vy}=T,last=performance.now();T=null;
  const step=now=>{const dt=now-last;last=now;el.scrollLeft-=vx*dt;el.scrollTop-=vy*dt;vx*=Math.pow(.95,dt/16);vy*=Math.pow(.95,dt/16);
   if(Math.abs(vx)+Math.abs(vy)>.02)raf=requestAnimationFrame(step)};raf=requestAnimationFrame(step)},{capture:true});})();
/* 휴대폰 뒤로 가기: 열린 창부터 닫기 (앱에서 부름) */
window.sdBack=function(){
 const pvv=document.querySelector('.pdfv.on');if(pvv){closePdf();return true}
 for(const id of ['help','alarm','kwbox']){const m=document.getElementById(id);if(m&&!m.hidden){m.hidden=true;return true}}
 const sh=document.querySelector('.sheet.on');if(sh){document.querySelectorAll('.sheet.on,.sheetbg.on').forEach(x=>x.classList.remove('on'));return true}
 if(ov&&ov.classList.contains('on')){hide();return true}
 if(window.sdCandBack&&sdCandBack())return true
 return false};
/* PDF 보내기: 앱이면 안드로이드 공유창, 브라우저면 기기 공유창(아이폰·안드로이드·윈도우·맥), 안 되면 파일로 내려받기 */
function b64chunks(buf,fn){const N=786432;for(let i=0;i<buf.length;i+=N){let s='';const c=buf.subarray(i,i+N);
 for(let j=0;j<c.length;j+=8192)s+=String.fromCharCode.apply(null,c.subarray(j,j+8192));fn(btoa(s))}}
async function sharePdf(){const rec=PV.rec;if(!rec)return false;const name=rec.name||'paper.pdf',title=PV.title||'';
 if(window.SDApp&&SDApp.shareBegin){SDApp.shareBegin(name);b64chunks(new Uint8Array(await rec.blob.arrayBuffer()),c=>SDApp.shareChunk(c));SDApp.shareEnd(title);return true}
 const file=new File([rec.blob],name,{type:'application/pdf'});
 try{if(navigator.canShare&&navigator.canShare({files:[file]})){await navigator.share({files:[file],title:title});return true}}
 catch(e){if(e&&e.name==='AbortError')return true}
 return false}
/* 💾 저장: 앱이면 안드로이드 '저장 위치 선택' 창, 브라우저면 파일로 내려받기(위치는 브라우저 설정) */
async function savePdfAs(){const rec=PV.rec;if(!rec)return false;
 if(window.SDApp&&SDApp.saveAsEnd){SDApp.shareBegin(rec.name||'paper.pdf');b64chunks(new Uint8Array(await rec.blob.arrayBuffer()),c=>SDApp.shareChunk(c));SDApp.saveAsEnd();return true}
 return false}
/* 🔔 알림 설정 (안드로이드 앱에서만) */
(function(){const w=document.getElementById('alarm');if(!w||!window.SDApp||!SDApp.getAlarm)return;
 const on=w.querySelector('#al-on'),tm=w.querySelector('#al-time'),btn=document.querySelector('.alarmbtn');
 const read=()=>{try{return JSON.parse(SDApp.getAlarm())}catch(e){return {on:false,h:7,m:30,wk:false}}};
 const pad=n=>String(n).padStart(2,'0');
 const paintBtn=()=>{const a=read();if(!btn)return;btn.classList.toggle('on',!!a.on);btn.textContent=a.on?'🔔 '+pad(a.h)+':'+pad(a.m):'🔕 알림'};
 const load=()=>{const a=read();on.checked=!!a.on;tm.value=pad(a.h)+':'+pad(a.m);w.querySelector('input[name=al-wk][value="'+(a.wk?1:0)+'"]').checked=true};
 const close=()=>{w.hidden=true};
 if(btn)btn.onclick=()=>{load();w.hidden=false};
 w.querySelector('.hx').onclick=close;w.addEventListener('click',e=>{if(e.target===w)close()});
 w.querySelector('.al-test').onclick=()=>SDApp.testAlarm();
 w.querySelector('.al-save').onclick=()=>{const [h,m]=(tm.value||'07:30').split(':').map(Number);
  const wk=w.querySelector('input[name=al-wk]:checked').value==='1';SDApp.setAlarm(on.checked,h||0,m||0,wk);paintBtn();close()};
 paintBtn()})();
/* 첫 화면 업데이트 버튼: 앱이 새 버전을 찾으면 sdUpd(최신, 내 버전, 이름)를 부름 */
window.sdUpd=function(latest,mine,name){document.querySelectorAll('.updbtn').forEach(b=>{const on=!!(window.SDApp&&SDApp.startUpdate&&latest>mine);
 let cur='';try{cur=SDApp.appVersion?SDApp.appVersion():''}catch(e){}
 b.disabled=false;b.classList.toggle('on',on);
 b.textContent=on?'⬆ 업데이트 '+(name||''):'✓ 최신 '+cur;b.title=on?'새 버전이 있어요. 누르면 받아서 설치 화면을 열어요':'최신 버전이에요. 누르면 지금 다시 확인해요';
 b.onclick=on?()=>{b.textContent='⬇ 받는 중…';b.disabled=true;SDApp.startUpdate()}:()=>{b.textContent='확인 중…';try{SDApp.checkUpdate()}catch(e){}}})};
(function(){if(window.SDApp)try{window.sdUpd(0,0,'')}catch(e){}})();
/* 앱 버전 · 업데이트 확인 */
(function(){if(!window.SDApp)return;try{const v=SDApp.appVersion?SDApp.appVersion():'';document.querySelectorAll('.appver').forEach(x=>x.textContent=v||'')}catch(e){}
 document.querySelectorAll('.updchk').forEach(b=>{if(!SDApp.checkUpdate){b.hidden=true;return}b.onclick=()=>SDApp.checkUpdate()})})();
/* 사용법 창 */
(function(){const h=document.getElementById('help');if(!h)return;const cards=[...h.querySelectorAll('.hcards section')];let i=0;
 const show=k=>{i=Math.max(0,Math.min(cards.length-1,k));cards.forEach((c,j)=>c.classList.toggle('on',j===i));
  h.querySelector('.hpage').textContent=(i+1)+' / '+cards.length;h.querySelector('.hprev').disabled=i===0;
  const n=h.querySelector('.hnext');n.textContent=i===cards.length-1?'닫기':'다음 ▶'};
 const close=()=>{h.hidden=true};
 document.querySelectorAll('.helpbtn').forEach(b=>b.onclick=()=>{show(0);h.hidden=false});
 h.querySelector('.hx').onclick=close;h.querySelector('.hprev').onclick=()=>show(i-1);
 h.querySelector('.hnext').onclick=()=>{if(i===cards.length-1)close();else show(i+1)};
 h.addEventListener('click',e=>{if(e.target===h)close()});
 sdSwipe(h.querySelector('.helpbox'),h.querySelector('.hprev'),()=>i===cards.length-1?null:h.querySelector('.hnext'));
 document.addEventListener('keydown',e=>{if(h.hidden)return;if(e.key==='Escape')close();if(e.key==='ArrowRight')show(i+1);if(e.key==='ArrowLeft')show(i-1)})})();
function closePdf(){pv.classList.remove('on');pv.querySelector('.pdfpages').innerHTML='';if(PV.doc){PV.doc.destroy&&PV.doc.destroy();PV.doc=null}}
if(pv){pv.querySelector('.pdfclose').onclick=closePdf;
 pv.querySelector('.pdfsave').onclick=e=>{if(window.SDApp&&SDApp.saveAsEnd){e.preventDefault();savePdfAs()}};
 pv.querySelector('.pdfdl').onclick=e=>{if(e.currentTarget.dataset.dl){delete e.currentTarget.dataset.dl;return}e.preventDefault();const a=e.currentTarget;
  sharePdf().then(ok=>{if(!ok){a.dataset.dl='1';a.click()}}).catch(()=>{a.dataset.dl='1';a.click()})};
 const keepZoom=async f=>{const b=pv.querySelector('.pdfpages'),rx=(b.scrollLeft+b.clientWidth/2)/Math.max(1,b.scrollWidth),ry=(b.scrollTop+b.clientHeight/2)/Math.max(1,b.scrollHeight);
  PV.zoom=Math.min(4,Math.max(.5,PV.zoom*f));await drawPdf();b.scrollLeft=rx*b.scrollWidth-b.clientWidth/2;b.scrollTop=ry*b.scrollHeight-b.clientHeight/2};
 pv.querySelector('.pzin').onclick=()=>keepZoom(1.25);
 pv.querySelector('.pzout').onclick=()=>keepZoom(1/1.25)}
function selAll(){const el=pn.querySelector('.p-sel'),r=document.createRange();r.selectNodeContents(el);
 const sl=window.getSelection();sl.removeAllRanges();sl.addRange(r);
 pn.querySelector('.p-hint').textContent='선택됨 · 선택 부분을 한 번 누르면 번역 메뉴가 나와요'}
function plain(){const a=D[cur];return a.title+'\n\n'+(a.abstract||[]).map(([l,t])=>(l?l+': ':'')+t).join('\n\n')}
async function copyAll(){const t=plain();let ok=false;
 try{await navigator.clipboard.writeText(t);ok=true}catch(e){selAll();try{ok=document.execCommand('copy')}catch(x){}}
 pn.querySelector('.p-hint').textContent=ok?'복사됨 · 번역 앱에 붙여넣으세요':'복사가 안 되면 전체 선택 후 직접 복사해주세요'}
function hide(){ov.classList.remove('on');window.getSelection().removeAllRanges();document.body.style.overflow='';cur=-1;if(MODE==='fav')load()}
if(grid){
 grid.addEventListener('click',e=>{const fb=e.target.closest('[data-fold]');
  if(fb){e.stopPropagation();openMove(D[+fb.dataset.fold]);return}
  const s=e.target.closest('[data-star]');
  if(s){e.stopPropagation();toggle(D[+s.dataset.star]);return}
  const c=e.target.closest('.card');if(!c)return;
  if(window.SELMODE){const id=D[+c.dataset.i].id;SEL.has(id)?SEL.delete(id):SEL.add(id);markSel();return}
  show(+c.dataset.i)});
 grid.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.classList.contains('card')){e.preventDefault();show(+e.target.dataset.i)}});}
if(ov){ov.addEventListener('click',e=>{if(e.target===ov)hide()});
 ov.querySelector('.x').onclick=hide;ov.querySelector('.prev').onclick=()=>show(cur-1);ov.querySelector('.next').onclick=()=>show(cur+1);
 /* 논문 창을 손가락으로 좌우로 밀어 이전/다음 논문 (돌린 화면이면 방향을 맞춰 계산) */
 (function(){const de=document.documentElement;let S=null;
  const local=(dx,dy)=>de.classList.contains('r90')?[dy,-dx]:de.classList.contains('rm90')?[-dy,dx]:[dx,dy];
  const reset=()=>{pn.style.transition='transform .18s ease,opacity .18s ease';pn.style.transform='';pn.style.opacity=''};
  pn.addEventListener('touchstart',e=>{S=null;if(e.touches.length!==1||e.target.closest('input,textarea,select,.pdfv'))return;
   const t=e.touches[0];S={x:t.clientX,y:t.clientY,t:performance.now(),h:null}},{passive:true});
  pn.addEventListener('touchmove',e=>{if(!S)return;if(e.touches.length!==1){S=null;reset();return}const t=e.touches[0];
   const [lx,ly]=local(t.clientX-S.x,t.clientY-S.y);
   if(S.h===null&&Math.hypot(lx,ly)>10)S.h=Math.abs(lx)>Math.abs(ly)*1.4;
   if(S.h){S.lx=lx;pn.style.transition='none';pn.style.transform=`translateX(${lx*.45}px)`;pn.style.opacity=String(Math.max(.55,1-Math.abs(lx)/600))}},{passive:true});
  const end=()=>{if(!S)return;const {h,lx=0}=S,fast=Math.abs(lx)/Math.max(1,performance.now()-S.t)>.45;S=null;
   if(!h){return}if(Math.abs(lx)>70||(fast&&Math.abs(lx)>35)){const d=lx<0?1:-1;show(cur+d);
     pn.style.transition='none';pn.style.transform=`translateX(${d*60}px)`;pn.style.opacity='.35';requestAnimationFrame(()=>requestAnimationFrame(reset))}
   else reset()};
  pn.addEventListener('touchend',end);pn.addEventListener('touchcancel',()=>{S=null;reset()})})();
 pn.querySelector('.fav').onclick=()=>toggle(D[cur],true);
 pn.querySelector('.sel').onclick=selAll;
 const pfile=pn.querySelector('.pdffile');
 pn.querySelector('.pdfadd').onclick=()=>{pfile.value='';pfile.click()};
 pfile.onchange=()=>{if(pfile.files[0])savePdf(D[cur],pfile.files[0])};
 pn.querySelector('.pdfopen').onclick=()=>openPdf(D[cur]);
 pn.querySelector('.pdfdel').onclick=async e=>{const b=e.currentTarget;if(!b.dataset.sure){b.dataset.sure='1';b.textContent='정말 지울까요?';return}
  delete b.dataset.sure;b.textContent='🗑';await pdfDel(D[cur].id).catch(()=>{});PDFKEYS.delete(D[cur].id);pdfBtns(D[cur]);markPdf();
  pn.querySelector('.p-hint').textContent='이 기기에서 PDF를 지웠어요';if(MODE==='fav')load()};
 pn.querySelector('.go').addEventListener('click',()=>lastOpen(D[cur]));pn.querySelector('.cp').onclick=copyAll;
 document.addEventListener('keydown',e=>{if(pv&&pv.classList.contains('on')){if(e.key==='Escape')closePdf();return}if(!ov.classList.contains('on'))return;
  if(e.key==='Escape')hide();if(e.key==='ArrowLeft')show(cur-1);if(e.key==='ArrowRight')show(cur+1)});}
window.addEventListener('storage',e=>{if(e.key===KEY){if(MODE==='fav')load();else paint()}});

/* ---------- 페이지별 ---------- */
/* ===== 백업: 즐겨찾기·폴더·PDF를 zip 하나로 ===== */
const CRCT=(()=>{const t=new Uint32Array(256);for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=c&1?0xEDB88320^(c>>>1):c>>>1;t[n]=c>>>0}return t})();
function crc32(u){let c=0xFFFFFFFF;for(let i=0;i<u.length;i++)c=CRCT[(c^u[i])&255]^(c>>>8);return (c^0xFFFFFFFF)>>>0}
function makeZip(files){const enc=new TextEncoder(),parts=[],cen=[];let off=0;
 for(const f of files){const nm=enc.encode(f.name),d=f.data,crc=crc32(d),h=new DataView(new ArrayBuffer(30));
  h.setUint32(0,0x04034b50,true);h.setUint16(4,20,true);h.setUint16(6,0x0800,true);h.setUint16(12,0x21,true);
  h.setUint32(14,crc,true);h.setUint32(18,d.length,true);h.setUint32(22,d.length,true);h.setUint16(26,nm.length,true);
  parts.push(h.buffer,nm,d);const c=new DataView(new ArrayBuffer(46));
  c.setUint32(0,0x02014b50,true);c.setUint16(4,20,true);c.setUint16(6,20,true);c.setUint16(8,0x0800,true);c.setUint16(14,0x21,true);
  c.setUint32(16,crc,true);c.setUint32(20,d.length,true);c.setUint32(24,d.length,true);c.setUint16(28,nm.length,true);c.setUint32(42,off,true);
  cen.push(c.buffer,nm);off+=30+nm.length+d.length}
 const csz=cen.reduce((t,x)=>t+x.byteLength,0),e=new DataView(new ArrayBuffer(22));
 e.setUint32(0,0x06054b50,true);e.setUint16(8,files.length,true);e.setUint16(10,files.length,true);e.setUint32(12,csz,true);e.setUint32(16,off,true);
 return new Blob(parts.concat(cen,[e.buffer]),{type:'application/zip'})}
function readZip(buf){const v=new DataView(buf),out={},dec=new TextDecoder();let p=0;
 while(p+30<=buf.byteLength&&v.getUint32(p,true)===0x04034b50){const meth=v.getUint16(p+8,true),size=v.getUint32(p+18,true),nl=v.getUint16(p+26,true),xl=v.getUint16(p+28,true);
  const name=dec.decode(new Uint8Array(buf,p+30,nl)),st=p+30+nl+xl;if(meth===0)out[name]=new Uint8Array(buf,st,size);p=st+size}return out}
async function exportBackup(){const msg=document.getElementById('bkmsg');if(msg)msg.textContent='백업 만드는 중…';
 const enc=new TextEncoder(),files=[],pdfs=[];
 try{const keys=await pdbReq('readonly',st=>st.getAllKeys()),vals=await pdbReq('readonly',st=>st.getAll());
  for(let i=0;i<keys.length;i++){const r=vals[i];if(!r||!r.blob)continue;const fn='pdf/'+String(i+1).padStart(4,'0')+'.pdf';
   files.push({name:fn,data:new Uint8Array(await r.blob.arrayBuffer())});pdfs.push({id:keys[i],file:fn,name:r.name||'',title:r.title||'',t:r.t||0})}}catch(e){console.log(e)}
 const meta={app:'spine-daily',version:4,exported:new Date().toISOString(),favs:favs(),folders:folders(),pdfs,topics:lsj('sd-topics',[]),mine:mineRecs()};
 files.unshift({name:'backup.json',data:enc.encode(JSON.stringify(meta))});
 const zip=makeZip(files),name='spine-daily-backup-'+new Date().toISOString().slice(0,10)+'.zip';
 if(window.SDApp&&SDApp.saveDownload){SDApp.shareBegin(name);b64chunks(new Uint8Array(await zip.arrayBuffer()),c=>SDApp.shareChunk(c));SDApp.saveDownload('application/zip')}
 else{const u=URL.createObjectURL(zip),l=document.createElement('a');l.href=u;l.download=name;document.body.appendChild(l);l.click();l.remove();setTimeout(()=>URL.revokeObjectURL(u),4000)}
 if(msg)msg.textContent=`백업: 즐겨찾기 ${Object.keys(meta.favs).length}편 · PDF ${pdfs.length}개`}
async function importBackup(fl){const msg=document.getElementById('bkmsg');let n=null,zip=null;
 try{if(/\.zip$/i.test(fl.name)||fl.type==='application/zip'){zip=readZip(await fl.arrayBuffer());n=JSON.parse(new TextDecoder().decode(zip['backup.json']))}
  else n=JSON.parse(await fl.text())}catch(e){if(msg)msg.textContent='백업 파일을 읽지 못했어요';return}
 if(!n||typeof n!=='object')return;const f=favs();
 if(n.favs||n.version){Object.assign(f,n.favs||{});setFolders(folders().concat(n.folders||[]))}else Object.assign(f,n);setFavs(f);
 try{if(Array.isArray(n.topics)&&n.topics.length)localStorage.setItem('sd-topics',JSON.stringify(n.topics.slice(0,3)));if(n.mine&&typeof n.mine==='object')setMineRecs(Object.assign(mineRecs(),n.mine))}catch(e){}
 let np=0;
 if(zip)for(const p of n.pdfs||[]){const d=zip[p.file];if(!d)continue;const blob=new Blob([d],{type:'application/pdf'});
  try{await pdfPut(p.id,{blob,name:p.name||'paper.pdf',size:blob.size,t:p.t||Date.now(),title:p.title||''});np++}catch(e){console.log(e)}}
 await refreshPdfKeys();if(msg)msg.textContent=`불러옴: 즐겨찾기 ${Object.keys(n.favs||n).length}편 · PDF ${np}개`;
 if(typeof renderManage==='function')try{renderManage()}catch(e){}load()}
/* ===== 날짜 즐겨찾기 ===== */
const DFK='sd-favdays';
function favDays(){try{const v=JSON.parse(localStorage.getItem(DFK)||'[]');return Array.isArray(v)?v:[]}catch(e){return[]}}
function setFavDays(a){try{localStorage.setItem(DFK,JSON.stringify([...new Set(a)].sort().reverse()))}catch(e){}}
document.querySelectorAll('.dayfav').forEach(b=>{const d=b.dataset.day;
 const paintB=()=>{const on=favDays().includes(d);b.classList.toggle('on',on);b.textContent=on?'★ 이 날':'☆ 이 날';b.title=on?'날짜 즐겨찾기 해제':'이 날짜를 즐겨찾기'};
 b.onclick=()=>{const f=favDays();setFavDays(f.includes(d)?f.filter(x=>x!==d):f.concat(d));paintB()};paintB()});
/* ===== Archive: 연도 → 월 → 달력, 기기 저장 관리 ===== */
(function(){const box=document.getElementById('arch');if(!box)return;
 const DAYS=JSON.parse(document.getElementById('days').textContent),HAS=new Set(DAYS);
 const sub=document.getElementById('arsub'),back=document.getElementById('arback'),edit=document.getElementById('aredit'),foot=document.getElementById('arfoot');
 const CN='spine-daily-v7',url=d=>new URL('days/'+d+'.html',location.href).href;
 let st={v:'years',y:0,m:0,edit:false,fp:0},saved=new Set();
 async function scan(){saved=new Set();try{const c=await caches.open(CN);for(const d of DAYS)if(await c.match(url(d)))saved.add(d)}catch(e){}}
 const MB=b=>(b/1048576).toFixed(b<1048576?2:1)+'MB';
 // 무엇이 공간을 쓰는지 나눠서 보여 줌 (PDF 저장소 · 화면 저장 · 기타)
 async function usage(){let tot=0,det={};try{const e=await navigator.storage.estimate();tot=e.usage||0;det=e.usageDetails||{}}catch(e){}
  let pdfN=0,pdfB=0;try{const v=await pdbReq('readonly',st=>st.getAll());for(const r of v||[])if(r&&r.blob){pdfN++;pdfB+=r.blob.size}}catch(e){}
  let orN=0,orB=0;try{const fv=favs();await pdbReq('readonly',st=>new Promise(res=>{const q=st.openCursor();q.onsuccess=()=>{const c=q.result;if(!c)return res();if(!fv[c.key]&&c.value&&c.value.blob){orN++;orB+=c.value.blob.size}c.continue()}}))}catch(e){}ORPH=orN;
  let cN=0,cB=0;try{const c=await caches.open(CN);for(const k of await c.keys()){cN++;try{const r=await c.match(k);if(r&&r.type!=='opaque')cB+=(await r.clone().blob()).size}catch(x){}}}catch(e){}
  const idb=det.indexedDB||0,cache=det.caches||0,other=Math.max(0,tot-idb-cache);
  return `전체 ${MB(tot)} = PDF ${pdfN}개 ${MB(pdfB)}`+(orN?` (그중 즐겨찾기 밖 ${orN}개 ${MB(orB)})`:'')+` · 화면 저장 ${cN}개 ${MB(cB)}`+(idb||cache?` · (브라우저 집계: 데이터 ${MB(idb)}, 캐시 ${MB(cache)}${other>1048576?', 기타 '+MB(other):''})`:'')}
 let ORPH=0;
 async function delOrphans(){try{const fv=favs(),ks=await pdbReq('readonly',st=>st.getAllKeys());for(const k of ks||[])if(!fv[k]){await pdfDel(k);try{PDFKEYS.delete(k)}catch(x){}}}catch(e){}}
 async function cleanup(){try{const c=await caches.open(CN);for(const k of await c.keys()){const u=new URL(k.url);const m=u.pathname.match(/days\/(\d{4}-\d{2}-\d{2})\.html$/);
   if(!(m&&saved.has(m[1])))await c.delete(k)}}catch(e){}
  try{for(const k of await caches.keys())if(k!==CN)await caches.delete(k)}catch(e){}}
 async function getDay(d){const c=await caches.open(CN),r=await fetch(url(d),{cache:'no-cache'});if(r.ok){await c.put(url(d),r.clone());saved.add(d)}}
 async function delDay(d){const c=await caches.open(CN);await c.delete(url(d));saved.delete(d)}
 const pad=n=>String(n).padStart(2,'0'),KDOW=['일','월','화','수','목','금','토'];
 function years(){const ys=[...new Set(DAYS.map(d=>+d.slice(0,4)))].sort((a,b)=>b-a),fd=favDays().filter(d=>HAS.has(d));
  return `<div class="argrid ys">${ys.map(y=>`<button class="artile" data-y="${y}"><b>${y}</b><span>${DAYS.filter(d=>+d.slice(0,4)===y).length}일</span></button>`).join('')}
   <button class="artile favt" data-fav="1"${fd.length?'':' disabled'}><b>★</b><span>즐겨찾기 날짜 ${fd.length}</span></button></div>`}
 function months(y){return `<div class="argrid ms">${Array.from({length:12},(_,k)=>{const m=k+1,n=DAYS.filter(d=>d.startsWith(y+'-'+pad(m))).length;
  return `<button class="artile" data-m="${m}"${n?'':' disabled'}><b>${m}월</b><span>${n?n+'일':'–'}</span></button>`}).join('')}</div>`}
 function cal(y,m){const first=new Date(y,m-1,1).getDay(),last=new Date(y,m,0).getDate(),fd=new Set(favDays()),today=DAYS[DAYS.length-1];let h=KDOW.map((w,i)=>`<i class="dow${i===0?' sun':i===6?' sat':''}">${w}</i>`).join('');
  for(let k=0;k<first;k++)h+='<span></span>';
  for(let d=1;d<=last;d++){const ds=`${y}-${pad(m)}-${pad(d)}`,has=HAS.has(ds);
   h+=has?`<button class="cday${fd.has(ds)?' fav':''}${saved.has(ds)?' sv':''}${ds===today?' today':''}${st.edit?' ed':''}" data-d="${ds}"><b>${d}</b>${fd.has(ds)?'<em>★</em>':''}${saved.has(ds)?'<u></u>':''}</button>`:`<span class="cday off">${d}</span>`}
  return `<div class="cal">${h}</div>`}
 function favList(){const fd=favDays().filter(d=>HAS.has(d)),P=12,pages=Math.max(1,Math.ceil(fd.length/P));st.fp=Math.max(0,Math.min(pages-1,st.fp));
  return `<div class="argrid fl">${fd.slice(st.fp*P,st.fp*P+P).map(d=>`<a class="artile" href="days/${d}.html"><b>★ ${+d.slice(5,7)}/${+d.slice(8)}</b><span>${d.slice(0,4)}</span></a>`).join('')}</div>`
   +(pages>1?`<div class="fpg"><button class="pill" data-fp="-1">◀</button><span>${st.fp+1} / ${pages}</span><button class="pill" data-fp="1">▶</button></div>`:'')}
 async function paint(){back.hidden=st.v==='years';edit.hidden=st.v!=='cal';edit.classList.toggle('on',st.edit);edit.textContent=st.edit?'✓ 관리 끝내기':'📥 기기 저장 관리';
  if(st.v==='years'){sub.textContent='연도를 고르세요';box.innerHTML=years();foot.textContent=''}
  else if(st.v==='months'){sub.textContent=st.y+'년 · 월을 고르세요';box.innerHTML=months(st.y);foot.textContent=''}
  else if(st.v==='fav'){sub.textContent='★ 즐겨찾기한 날짜';box.innerHTML=favList();foot.textContent=''}
  else{sub.textContent=st.edit?`${st.y}년 ${st.m}월 · 날짜를 누르면 기기에 저장 ↔ 삭제`:`${st.y}년 ${st.m}월 · 날짜를 고르세요`;box.innerHTML=cal(st.y,st.m);
   const ms=DAYS.filter(d=>d.startsWith(st.y+'-'+pad(st.m)));
   foot.innerHTML=st.edit?`<button class="pill" data-all="get">📥 이 달 모두 저장</button><button class="pill" data-all="del">🗑 이 달 모두 지우기</button><button class="pill" data-all="clean">🧹 임시 파일 정리</button><span class="use">● 기기에 저장됨 ${ms.filter(d=>saved.has(d)).length}/${ms.length} · ${await usage()}</span>`+(ORPH?`<button class="pill" data-all="orph">🗑 즐겨찾기 밖 PDF ${ORPH}개 지우기</button>`:'')
    :`<span class="use">★ 즐겨찾기한 날 · ● 기기에 저장된 날 (인터넷 없이도 열림)</span>`}}
 box.addEventListener('click',async e=>{const t=e.target.closest('button');if(!t||t.disabled)return;
  if(t.dataset.y){st={...st,v:'months',y:+t.dataset.y}}else if(t.dataset.fav){st={...st,v:'fav',fp:0}}
  else if(t.dataset.m){st={...st,v:'cal',m:+t.dataset.m,edit:false}}else if(t.dataset.fp){st.fp+=+t.dataset.fp}
  else if(t.dataset.d){const d=t.dataset.d;if(!st.edit){location.href='days/'+d+'.html';return}
   t.classList.add('busy');try{saved.has(d)?await delDay(d):await getDay(d)}catch(err){console.log(err)}}
  paint()});
 foot.addEventListener('click',async e=>{const t=e.target.closest('[data-all]');if(!t)return;t.disabled=true;
  if(t.dataset.all==='orph'){if(!t.dataset.sure){t.dataset.sure=1;t.disabled=false;t.textContent='한 번 더 누르면 지웁니다';setTimeout(()=>{if(t.isConnected){delete t.dataset.sure;t.textContent=`🗑 즐겨찾기 밖 PDF ${ORPH}개 지우기`}},3000);return}
   t.textContent='지우는 중…';await delOrphans();paint();return}
  if(t.dataset.all==='clean'){t.textContent='정리 중…';await cleanup();await scan();paint();return}
  const ms=DAYS.filter(d=>d.startsWith(st.y+'-'+pad(st.m)));for(const d of ms){try{t.dataset.all==='get'?(saved.has(d)||await getDay(d)):await delDay(d)}catch(err){}}paint()});
 back.onclick=()=>{if(st.v==='cal')st={...st,v:'months',edit:false};else st={...st,v:'years'};paint()};
 edit.onclick=()=>{st.edit=!st.edit;paint()};
 // 처음엔 연도가 하나뿐이면 바로 그 해의 월로
 const ys=[...new Set(DAYS.map(d=>+d.slice(0,4)))];if(ys.length===1)st={...st,v:'months',y:ys[0]};
 scan().then(paint);paint()})();
/* ===== 즐겨찾기 여러 개 선택: 옮기기 · PDF만 지우기 · 삭제 ===== */
window.SELMODE=false;const SEL=new Set();
function markSel(){document.querySelectorAll('#grid .card').forEach(c=>{const a=D[+c.dataset.i];c.classList.toggle('sel',!!(a&&SEL.has(a.id)))});
 const n=document.getElementById('seln');if(n)n.textContent=SEL.size+'개 선택';
 ['selpdf','seldel','selmove'].forEach(k=>{const b=document.getElementById(k);if(b){b.disabled=!SEL.size;delete b.dataset.sure;b.textContent=b.dataset.label||b.textContent}})}
(function(){const btn=document.getElementById('fselect'),bar=document.getElementById('selbar');if(!btn||!bar)return;
 ['selpdf','seldel','selmove'].forEach(k=>{const b=document.getElementById(k);b.dataset.label=b.textContent});
 const setMode=on=>{window.SELMODE=on;SEL.clear();bar.hidden=!on;btn.classList.toggle('on',on);btn.textContent=on?'✓ 선택 끝':'☑ 선택';
  document.body.classList.toggle('selecting',on);try{calcPS();render()}catch(e){}markSel()};
 btn.onclick=()=>setMode(!window.SELMODE);
 new MutationObserver(()=>{if(window.SELMODE)markSel()}).observe(document.getElementById('grid'),{childList:true});
 document.getElementById('selall').onclick=()=>{D.forEach(a=>SEL.add(a.id));markSel()};
 document.getElementById('selnone').onclick=()=>{SEL.clear();markSel()};
 const sure=(b,txt)=>{if(b.dataset.sure)return true;b.dataset.sure='1';b.textContent=txt;setTimeout(()=>{if(b.dataset.sure){delete b.dataset.sure;b.textContent=b.dataset.label}},4000);return false};
 document.getElementById('selpdf').onclick=async e=>{const b=e.currentTarget,ids=[...SEL].filter(i=>PDFKEYS.has(i));
  if(!ids.length){b.textContent='PDF 없음';setTimeout(()=>b.textContent=b.dataset.label,1500);return}
  if(!sure(b,`PDF ${ids.length}개 지울까요? 한 번 더`))return;
  for(const id of ids){try{await pdfDel(id)}catch(x){}PDFKEYS.delete(id)}SEL.clear();load();markSel()};
 document.getElementById('seldel').onclick=async e=>{const b=e.currentTarget,ids=[...SEL];if(!ids.length)return;
  if(!sure(b,`${ids.length}편 삭제할까요? 한 번 더`))return;
  const f=favs();for(const id of ids){delete f[id];if(PDFKEYS.has(id)){try{await pdfDel(id)}catch(x){}PDFKEYS.delete(id)}}
  setFavs(f);SEL.clear();load();markSel()};
 document.getElementById('selmove').onclick=()=>{if(!SEL.size)return;openMove({id:'__multi__',title:SEL.size+'편 한꺼번에 옮기기'})};
})();
function load(){
 if(MODE==='day'){D=JSON.parse(document.getElementById('data').textContent);render();mineInit()}
 else if(MODE==='fav'){const all=favs(),w=words();fillFolderSel(all);
  const cf=$f('fsel').value||'__all',so=$f('fsort').value||'saved_desc';
  const yr=a=>parseInt(a.year)||0,txt2=s=>String(s||'').toLowerCase();
  const cmp={saved_desc:(a,b)=>(b.saved||0)-(a.saved||0),saved_asc:(a,b)=>(a.saved||0)-(b.saved||0),
   year_desc:(a,b)=>yr(b)-yr(a)||(b.saved||0)-(a.saved||0),year_asc:(a,b)=>yr(a)-yr(b)||(a.saved||0)-(b.saved||0),
   journal:(a,b)=>txt2(a.journal).localeCompare(txt2(b.journal))||yr(b)-yr(a),title:(a,b)=>txt2(a.title).localeCompare(txt2(b.title))}[so];
  D=Object.values(all).filter(a=>cf==='__all'||(cf==='__pdf'?PDFKEYS.has(a.id):cf==='__none'?!a.folder:a.folder===cf)).filter(a=>match(a,w)).sort(cmp);
  pdfUsage().then(u=>{const el=document.getElementById('pdfuse');if(el)el.textContent=u.n?`PDF ${u.n}개 · ${u.mb.toFixed(1)}MB (이 기기)`:''});
  empty.textContent=Object.keys(all).length?'검색 결과가 없어요.':'아직 즐겨찾기한 논문이 없어요. 카드의 ☆를 누르면 여기에 모여요.';
  document.getElementById('n').textContent=Object.keys(all).length+'편 저장됨';render()}
 else if(MODE==='search'){search(false)}
 else counts()}

/* 검색: 여러 곳을 골라 한꺼번에 + Advanced 조건 */
const ENAME={archive:'보관함',pubmed:'PubMed',openalex:'OpenAlex'};
let ON=(()=>{try{const v=(JSON.parse(localStorage.getItem('sd-engines'))||[]).filter(x=>ENAME[x]);if(v.length)return new Set(v)}catch(e){}return new Set(['archive','pubmed','openalex'])})();
let tok=0,busy=false,ALL=null,pm={ids:[],total:0,shown:0},oa={page:0,total:0},stat={};
const cnt=document.getElementById('cnt'),moreBtn=document.getElementById('more');
const $=id=>document.getElementById(id);
function adv(){const v=id=>($(id)?$(id).value:'').trim();
 const a={from:v('a-from'),to:v('a-to'),au:v('a-au'),jr:v('a-jr'),doi:v('a-doi').replace(/^https?:\/\/(dx\.)?doi\.org\//i,'').toLowerCase(),ti:v('a-ti')};
 a.n=['au','jr','doi','ti'].filter(k=>a[k]).length+((a.from||a.to)?1:0);return a}
function hasQuery(){return words().length>0||adv().n>0}
function ym(v){const m=/^(\d{4})\D*(\d{1,2})?/.exec(String(v||'').trim());if(!m)return null;
 const mo=m[2]?Math.min(12,Math.max(1,+m[2])):null;return{y:+m[1],m:mo}}
const pad=n=>String(n).padStart(2,'0');
function range(a){let f=ym(a.from),t=ym(a.to);
 if(f&&t&&(f.y*12+(f.m||1))>(t.y*12+(t.m||12))){const x=f;f=t;t=x}
 return{f:f?{y:f.y,m:f.m||1}:null,t:t?{y:t.y,m:t.m||12,d:new Date(t.y,t.m||12,0).getDate()}:null}}
async function getAll(){if(!ALL){const r=await fetch('all.json',{cache:'no-cache'});ALL=await r.json()}return ALL}
async function eutils(ep,params){
 const u='https://eutils.ncbi.nlm.nih.gov/entrez/eutils/'+ep+'?'+new URLSearchParams(Object.assign({tool:'spine_daily_web'},params));
 for(let t=0;t<4;t++){const r=await fetch(u);if(r.status===429){await new Promise(z=>setTimeout(z,1200*(t+1)));continue}
  if(!r.ok)throw new Error('PubMed '+r.status);return r}
 throw new Error('PubMed가 잠시 바빠요')}
function txt(el){return el?el.textContent.replace(/\s+/g,' ').trim():''}
function parsePM(xml){const doc=new DOMParser().parseFromString(xml,'text/xml');
 return [...doc.querySelectorAll('PubmedArticle')].map(pa=>{
  const pmid=txt(pa.querySelector('MedlineCitation>PMID')),art=pa.querySelector('Article');
  const pd=art.querySelector('JournalIssue PubDate');const year=(txt(pd&&pd.querySelector('Year'))||txt(pd&&pd.querySelector('MedlineDate'))).slice(0,4);
  const au=[...art.querySelectorAll('AuthorList>Author')].map(x=>{const l=txt(x.querySelector('LastName'));return l?(l+' '+txt(x.querySelector('Initials'))).trim():txt(x.querySelector('CollectiveName'))}).filter(Boolean);
  const doi=txt(pa.querySelector('PubmedData ArticleId[IdType="doi"]')).toLowerCase();
  return{id:'pmid:'+pmid,doi,title:txt(art.querySelector('ArticleTitle')),
   journal:txt(art.querySelector('Journal>ISOAbbreviation'))||txt(art.querySelector('Journal>Title')),year,
   authors:au.slice(0,3).join(', ')+(au.length>3?' et al.':''),
   abstract:[...art.querySelectorAll('Abstract>AbstractText')].map(x=>[x.getAttribute('Label')||'',txt(x)]).filter(x=>x[1]),
   url:'https://pubmed.ncbi.nlm.nih.gov/'+pmid+'/',src:['PubMed']}})}
function oaAbs(inv){if(!inv)return'';const pos=[];for(const [w,ps] of Object.entries(inv))for(const p of ps)pos[p]=w;return pos.filter(x=>x!=null).join(' ')}
function parseOA(r){return (r.results||[]).map(w=>{const doi=(w.doi||'').replace('https://doi.org/','').toLowerCase();
 const loc=w.primary_location||{},src=loc.source||{},au=(w.authorships||[]).map(a=>a.author&&a.author.display_name).filter(Boolean);
 return{id:doi?'doi:'+doi:w.id,doi,title:w.display_name||'',journal:src.display_name||'',year:String(w.publication_year||''),
  authors:au.slice(0,3).join(', ')+(au.length>3?' et al.':''),abstract:w.abstract_inverted_index?[['',oaAbs(w.abstract_inverted_index)]]:[],
  url:doi?'https://doi.org/'+doi:(loc.landing_page_url||w.id),src:['OpenAlex']}})}
const SPINE_WORDS='(spine OR spinal OR vertebral OR lumbar OR cervical OR thoracolumbar OR scoliosis OR disc OR myelopathy)';
function opt(id){return $(id)&&$(id).checked}
async function fetchPM(first,my){
 if(first){const a=adv(),parts=[];const kw=q.value.trim();if(kw)parts.push('('+kw+')');
  if(a.au)parts.push(a.au.split(/[;,]/).map(x=>'"'+x.trim()+'"[au]').filter(x=>x!=='""[au]').join(' AND '));
  if(a.jr)parts.push('"'+a.jr+'"[journal]');if(a.ti)parts.push('('+a.ti+')[ti]');if(a.doi)parts.push('"'+a.doi+'"[aid]');
  if(opt('spineOnly')&&!a.jr&&!a.doi)parts.push('('+SPINE_J.map(j=>'"'+j+'"[ta]').join(' OR ')+')');
  if(opt('absOnly')&&!a.doi)parts.push('hasabstract');
  const prm={db:'pubmed',retmode:'json',retmax:200,sort:$('sort').value,term:parts.join(' AND ')};
  if(a.from||a.to){const r=range(a);prm.datetype='pdat';
   prm.mindate=r.f?`${r.f.y}/${pad(r.f.m)}/01`:'1800/01/01';prm.maxdate=r.t?`${r.t.y}/${pad(r.t.m)}/${pad(r.t.d)}`:'3000/12/31'}
  const r=await(await eutils('esearch.fcgi',prm)).json();if(my!==tok)return[];
  pm={ids:r.esearchresult.idlist||[],total:+r.esearchresult.count||0,shown:0}}
 const next=pm.ids.slice(pm.shown,pm.shown+20);if(!next.length)return[];
 const xml=await(await eutils('efetch.fcgi',{db:'pubmed',retmode:'xml',id:next.join(',')})).text();
 if(my!==tok)return[];pm.shown+=next.length;const by=Object.fromEntries(parsePM(xml).map(a=>[a.id,a]));
 return next.map(i=>by['pmid:'+i]).filter(Boolean)}
const srcCache={};
async function oaSource(name){if(name in srcCache)return srcCache[name];
 const r=await fetch('https://api.openalex.org/sources?'+new URLSearchParams({search:name,'per-page':1,select:'id,display_name'}));
 const j=r.ok?await r.json():{};const id=((j.results||[])[0]||{}).id||'';return srcCache[name]=id.split('/').pop()}
async function fetchOA(first,my){
 const page=first?1:oa.page+1;const a=adv(),kw=q.value.trim(),f=[];
 const clean=s=>s.replace(/[,|:]/g,' ').trim();
 if(opt('absOnly')&&!a.doi)f.push('has_abstract:true');
 {const r=range(a);if(r.f)f.push(`from_publication_date:${r.f.y}-${pad(r.f.m)}-01`);if(r.t)f.push(`to_publication_date:${r.t.y}-${pad(r.t.m)}-${pad(r.t.d)}`)}
 if(a.au)a.au.split(/[;,]/).map(clean).filter(Boolean).forEach(x=>f.push('raw_author_name.search:'+x));
 if(a.ti)f.push('title.search:'+clean(a.ti));if(a.doi)f.push('doi:https://doi.org/'+a.doi);
 if(a.jr){const sid=await oaSource(a.jr);if(sid)f.push('primary_location.source.id:'+sid)}
 const prm={'per-page':25,page,select:'id,doi,display_name,publication_year,primary_location,authorships,abstract_inverted_index'};
 let search=kw;if(opt('spineOnly')&&!a.jr&&!a.doi)search=kw?'('+kw+') AND '+SPINE_WORDS:SPINE_WORDS;
 if(search)prm.search=search;if(f.length)prm.filter=f.join(',');
 if($('sort').value==='pub_date'||!search)prm.sort='publication_date:desc';
 const r=await fetch('https://api.openalex.org/works?'+new URLSearchParams(prm));if(!r.ok)throw new Error('OpenAlex '+r.status);
 const j=await r.json();if(my!==tok)return[];oa={page,total:(j.meta&&j.meta.count)||0};return parseOA(j)}
function key(a){const d=String(a.doi||'').toLowerCase().trim();return d?'doi:'+d:a.id}
function merge(list){const seen=new Map(D.map((a,i)=>[key(a),i]));
 for(const a of list){const k=key(a);
  if(seen.has(k)){const b=D[seen.get(k)];b.src=[...new Set([...(b.src||[]),...(a.src||[])])];
   if(!(b.abstract||[]).length&&(a.abstract||[]).length)b.abstract=a.abstract}
  else{seen.set(k,D.length);D.push(a)}}}
function interleave(...ls){const r=[],n=Math.max(0,...ls.map(l=>l.length));for(let i=0;i<n;i++)for(const l of ls)if(l[i])r.push(l[i]);return r}
function remoteOn(){return ON.has('pubmed')||ON.has('openalex')}
function archMatch(a,w,ad){if(!match(a,w))return false;const low=s=>String(s||'').toLowerCase();
 const y=parseInt(a.year)||0,r=range(ad);if(r.f&&y&&y<r.f.y)return false;if(r.t&&y&&y>r.t.y)return false;
 if(ad.au&&!ad.au.split(/[;,]/).every(x=>low(a.authors).replace(/\./g,'').includes(low(x).replace(/\./g,'').trim())))return false;
 if(ad.jr&&!low(a.journal).includes(low(ad.jr)))return false;if(ad.ti&&!ad.ti.toLowerCase().split(/\s+/).every(x=>low(a.title).includes(x)))return false;
 if(ad.doi&&low(a.doi)!==ad.doi)return false;return true}
function paintChips(){document.querySelectorAll('[data-eng]').forEach(b=>b.classList.toggle('on',ON.has(b.dataset.eng)));
 $('pmopts').style.display=remoteOn()?'flex':'none';
 q.placeholder=remoteOn()?'검색어 (예: ACDF subsidence)':'제목 · 저널 · 저자 · 초록 · 요약에서 검색';
 const n=adv().n;$('advbtn').textContent='Advanced'+(n?' ('+n+')':'')+($('advp').classList.contains('open')?' ▴':' ▾');$('advbtn').classList.toggle('on',n>0)}
async function search(more){
 if(MODE!=='search'||(more&&busy))return;const w=words(),ad=adv(),my=++tok;
 if(!more){D=[];stat={};PG=0;CANMORE=false;pm={ids:[],total:0,shown:0};oa={page:0,total:0}}
 if(!hasQuery()){moreBtn.style.display='none';
  if(ON.has('archive')){const all=await getAll();if(my!==tok)return;
   D=all.slice().reverse().map(a=>Object.assign({},a,{src:['보관함']}));render();
   cnt.textContent=`보관함 전체 ${all.length}편 · 최근 순`+(remoteOn()?' — 검색어나 Advanced 조건을 넣고 검색을 누르면 고른 곳에서 함께 찾아요':'');return}
  render();empty.style.display='none';cnt.textContent='검색어나 Advanced 조건을 넣고 검색을 누르세요.';return}
 busy=true;cnt.textContent='검색 중… '+[...ON].map(e=>ENAME[e]).join(' · ');
 try{
  if(!more&&ON.has('archive')){const all=await getAll();
   const hit=all.filter(a=>archMatch(a,w,ad)).map(a=>Object.assign({},a,{src:['보관함']}));stat.archive=hit.length;merge(hit)}
  stat.err='';
  const err=n=>e=>{console.log(e);stat.err=(stat.err||'')+' · '+n+' 연결 오류';return[]};
  const P=ON.has('pubmed')?fetchPM(!more,my).catch(err('PubMed')):Promise.resolve([]);
  const O=ON.has('openalex')?fetchOA(!more,my).catch(err('OpenAlex')):Promise.resolve([]);
  const [pl,ol]=await Promise.all([P,O]);if(my!==tok){busy=false;return}
  merge(interleave(pl,ol));
  const parts=[];if(ON.has('archive'))parts.push('보관함 '+(stat.archive||0));
  if(ON.has('pubmed'))parts.push('PubMed '+pm.total.toLocaleString());
  if(ON.has('openalex'))parts.push('OpenAlex '+oa.total.toLocaleString());
  cnt.textContent=parts.join(' · ')+`건 중 ${D.length}건 표시 (같은 논문은 하나로)`+(stat.err||'');
  empty.textContent='검색 결과가 없어요.';render();
  CANMORE=(ON.has('pubmed')&&pm.shown<pm.ids.length)||(ON.has('openalex')&&oa.page*25<Math.min(oa.total,500));
  moreBtn.style.display=CANMORE?'block':'none';pager()
 }catch(e){cnt.textContent=String(e.message||e)}
 busy=false}
if(MODE==='search'){
 const p=new URLSearchParams(location.search);
 if(p.get('eng')){const v=p.get('eng').split(',').filter(x=>ENAME[x]);if(v.length)ON=new Set(v)}
 if(p.get('q'))q.value=p.get('q');
 document.querySelectorAll('[data-eng]').forEach(b=>b.onclick=()=>{const e=b.dataset.eng;
  if(ON.has(e)){if(ON.size>1)ON.delete(e)}else ON.add(e);
  try{localStorage.setItem('sd-engines',JSON.stringify([...ON]))}catch(x){}
  paintChips();if(!remoteOn()||!hasQuery())search(false);
  else cnt.textContent='검색할 곳을 바꿨어요. 검색을 누르면 반영돼요.'});
 const advClose=()=>{$('advp').classList.remove('open');$('advbg').classList.remove('on');paintChips()};
 $('advbtn').onclick=()=>{const o=$('advp').classList.toggle('open');$('advbg').classList.toggle('on',o);paintChips()};
 $('advbg').onclick=advClose;
 document.querySelectorAll('[data-yr]').forEach(b=>b.onclick=()=>{const n=+b.dataset.yr,y=new Date().getFullYear();
  const now=new Date(),cy=now.getFullYear(),cm=now.getMonth()+1;
  $('a-from').value=n?`${cy-n}-${pad(cm===12?1:cm+1)}`.replace(/^(\d+)-01$/,'$1-01'):'';
  if(n&&cm===12)$('a-from').value=`${cy-n+1}-01`;
  $('a-to').value=n?`${cy}-${pad(cm)}`:'';paintChips();if(!remoteOn())search(false)});
 $('advclear').onclick=()=>{['a-from','a-to','a-au','a-jr','a-doi','a-ti'].forEach(i=>$(i).value='');paintChips();
  if(!remoteOn())search(false);else{tok++;busy=false;cnt.textContent='조건을 지웠어요. 검색을 누르면 반영돼요.'}};
 $('advp').addEventListener('input',()=>{paintChips();if(!remoteOn())search(false)});
 $('advp').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();search(false)}});
 $('sform').onsubmit=e=>{e.preventDefault();if(paged())advClose();search(false);q.blur()};
 q.addEventListener('input',()=>{if(!remoteOn())search(false)});
 moreBtn.onclick=()=>search(true);
 paintChips();if(p.get('q')&&remoteOn()){search(false)}}

function $f(id){return document.getElementById(id)}
const FKEY='sd-folders',VKEY='sd-favview';
function folders(){try{const v=JSON.parse(localStorage.getItem(FKEY));return Array.isArray(v)?v:[]}catch(e){return[]}}
function setFolders(a){try{localStorage.setItem(FKEY,JSON.stringify([...new Set(a.filter(Boolean))]))}catch(e){}}
function fillFolderSel(all){const sel=$f('fsel');if(!sel)return;const cur=sel.value||(()=>{try{return JSON.parse(localStorage.getItem(VKEY)).f}catch(e){return'__all'}})()||'__all';
 const list=Object.values(all),cnt=f=>list.filter(a=>f==='__all'||(f==='__none'?!a.folder:a.folder===f)).length;
 const fs=folders();list.forEach(a=>{if(a.folder&&!fs.includes(a.folder))fs.push(a.folder)});
 const pc=list.filter(a=>PDFKEYS.has(a.id)).length;
 sel.innerHTML=[['__all','📁 전체',cnt('__all')],['__none','📁 미분류',cnt('__none')],['__pdf','📄 PDF 저장됨',pc],...fs.map(f=>['','📁 '+f,cnt(f),f])].map(([v,t,n,f])=>
  `<option value="${esc(f||v)}">${esc(t)} (${n})</option>`).join('');
 sel.value=[...sel.options].some(o=>o.value===cur)?cur:'__all'}
function saveView(){try{localStorage.setItem(VKEY,JSON.stringify({f:$f('fsel').value,s:$f('fsort').value}))}catch(e){}}
let MV=null;
function openSheet(id){$f('sheetbg').classList.add('on');$f(id).classList.add('on')}
function closeSheets(){$f('sheetbg').classList.remove('on');document.querySelectorAll('.sheet').forEach(x=>x.classList.remove('on'))}
function moveTo(name){const f=favs();if(MV&&MV.id==='__multi__'){SEL.forEach(id=>{if(f[id])f[id].folder=name||''});setFavs(f);SEL.clear()}else if(MV&&f[MV.id]){f[MV.id].folder=name||'';setFavs(f)}
 if(name){setFolders(folders().concat(name))}closeSheets();load()}
function openMove(a){if(!a)return;MV=a;$f('mvtitle').textContent=a.title;
 const cur=(favs()[a.id]||{}).folder||'';
 $f('mvlist').innerHTML=[['','미분류'],...folders().map(f=>[f,f])].map(([v,t])=>
  `<button type="button" class="fbtn${v===cur?' on':''}" data-to="${esc(v)}">📁 ${esc(t)}${v===cur?' ✓':''}</button>`).join('');
 $f('mvnew').value='';openSheet('mvsheet')}
function renderManage(){const all=Object.values(favs());
 $f('mglist').innerHTML=folders().map(f=>`<div class="frow" data-f="${esc(f)}"><span>📁 ${esc(f)} <em>${all.filter(a=>a.folder===f).length}편</em></span>
  <button type="button" class="btn" data-ren>이름 바꾸기</button><button type="button" class="btn" data-del>삭제</button></div>`).join('')||'<div class="sub2">아직 폴더가 없어요. 아래에서 만들어보세요.</div>'}
if(MODE==='fav'){q.addEventListener('input',()=>{PG=0;load()});
 try{const v=JSON.parse(localStorage.getItem(VKEY))||{};if(v.s)$f('fsort').value=v.s}catch(e){}
 $f('fsel').onchange=()=>{PG=0;saveView();load()};$f('fsort').onchange=()=>{PG=0;saveView();load()};
 $f('sheetbg').onclick=closeSheets;document.querySelectorAll('[data-close]').forEach(b=>b.onclick=closeSheets);
 $f('mvlist').onclick=e=>{const b=e.target.closest('[data-to]');if(b)moveTo(b.dataset.to)};
 $f('mvadd').onclick=()=>{const n=$f('mvnew').value.trim();if(n)moveTo(n)};
 $f('mvnew').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$f('mvadd').click()}};
 $f('fmanage').onclick=()=>{renderManage();$f('mgnew').value='';openSheet('mgsheet')};
 $f('mgadd').onclick=()=>{const n=$f('mgnew').value.trim();if(!n)return;setFolders(folders().concat(n));$f('mgnew').value='';renderManage();load()};
 $f('mgnew').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$f('mgadd').click()}};
 $f('mglist').onclick=e=>{const row=e.target.closest('.frow');if(!row)return;const name=row.dataset.f;
  if(e.target.closest('[data-ren]')){const span=row.querySelector('span');
   span.innerHTML=`<input class="rn" value="${esc(name)}" maxlength="30">`;const inp=span.querySelector('input');inp.focus();inp.select();
   const done=()=>{const nn=inp.value.trim();if(nn&&nn!==name){const f=favs();Object.values(f).forEach(a=>{if(a.folder===name)a.folder=nn});setFavs(f);
     setFolders(folders().map(x=>x===name?nn:x));if($f('fsel').value===name){$f('fsel').value='__all'}}renderManage();load()};
   inp.onkeydown=ev=>{if(ev.key==='Enter')done()};inp.onblur=done;return}
  const db=e.target.closest('[data-del]');if(db){if(!db.dataset.sure){db.dataset.sure='1';db.textContent='정말 삭제?';db.classList.add('warn');return}
   const f=favs();Object.values(f).forEach(a=>{if(a.folder===name)a.folder=''});setFavs(f);setFolders(folders().filter(x=>x!==name));
   renderManage();load()}};
 const dirb=document.getElementById('pdfdir');if(dirb)dirb.onclick=()=>{pickDir().catch(e=>console.log(e))};paintDir();
 const pfold=document.createElement('button');pfold.className='btn pfold';pfold.type='button';pfold.textContent='📁 폴더';
 pn.querySelector('.fav').before(pfold);pfold.onclick=()=>{if(D[cur]&&favs()[D[cur].id])openMove(D[cur])};
 const ex=document.getElementById('ex'),im=document.getElementById('im');
 ex.onclick=()=>{exportBackup().catch(e=>{console.log(e);const m=document.getElementById('bkmsg');if(m)m.textContent='백업을 만들지 못했어요'})};
 im.onchange=()=>{const fl=im.files[0];if(!fl)return;importBackup(fl).catch(e=>console.log(e));im.value=''}}
/* 좌우로 밀어 이전/다음 (즐겨찾기·검색·사용법·포함 저널 등 ◀ ▶ 버튼이 있는 곳 공통). 돌린 화면이면 방향을 맞춰 계산 */
function sdSwipe(el,prev,next){if(!el)return;const de=document.documentElement;let S=null;
 const local=(dx,dy)=>de.classList.contains('r90')?[dy,-dx]:de.classList.contains('rm90')?[-dy,dx]:[dx,dy];
 const get=f=>typeof f==='function'?f():f,ok=b=>b&&!b.disabled&&!b.classList.contains('off');
 const reset=()=>{el.style.transition='transform .18s ease,opacity .18s ease';el.style.transform='';el.style.opacity=''};
 el.style.touchAction='pan-y';
 el.addEventListener('touchstart',e=>{S=null;if(e.touches.length!==1||e.target.closest('input,textarea,select'))return;const t=e.touches[0];S={x:t.clientX,y:t.clientY,t:performance.now(),h:null,lx:0}},{passive:true});
 el.addEventListener('touchmove',e=>{if(!S)return;if(e.touches.length!==1){S=null;reset();return}const t=e.touches[0];const [lx,ly]=local(t.clientX-S.x,t.clientY-S.y);
  if(S.h===null&&Math.hypot(lx,ly)>10)S.h=Math.abs(lx)>Math.abs(ly)*1.4;
  if(S.h){S.lx=lx;el.style.transition='none';el.style.transform=`translateX(${lx*(ok(get(lx<0?next:prev))?.45:.12)}px)`;el.style.opacity=String(Math.max(.55,1-Math.abs(lx)/600))}},{passive:true});
 el.addEventListener('touchend',()=>{if(!S)return;const {h,lx}=S,fast=Math.abs(lx)/Math.max(1,performance.now()-S.t)>.45;S=null;if(!h)return;
  const b=get(lx<0?next:prev);if(ok(b)&&(Math.abs(lx)>70||(fast&&Math.abs(lx)>35))){b.click();const d=lx<0?1:-1;
   el.style.transition='none';el.style.transform=`translateX(${d*60}px)`;el.style.opacity='.35';requestAnimationFrame(()=>requestAnimationFrame(reset))}else reset()});
 el.addEventListener('touchcancel',()=>{S=null;reset()})}
window.sdSwipe=sdSwipe;
const pp=document.getElementById('pprev'),pn2=document.getElementById('pnext');
if(pp&&pn2&&grid&&(MODE==='fav'||MODE==='search'))sdSwipe(grid,pp,pn2);
if(pp)pp.onclick=()=>{if(PG>0){PG--;render()}};
if(pn2)pn2.onclick=async()=>{if((PG+1)*PS<D.length){PG++;render();return}
 if(CANMORE&&MODE==='search'){const before=D.length;await search(true);if(D.length>before){PG++;render()}}};
function paintOrient(){const b=document.getElementById('orient');if(!b)return;
 b.textContent={auto:'⟳ 자동',port:'▯ 세로',land:'▭ 가로'}[de.dataset.orient||'auto']||'⟳ 자동'}
const ob=document.getElementById('orient');
if(ob)ob.onclick=()=>{const o=['auto','port','land'],m=de.dataset.orient||'auto',n=o[(o.indexOf(m)+1)%3];
 try{localStorage.setItem('sd-orient',n)}catch(e){}window.__applyOrient&&window.__applyOrient();paintOrient();
 window.dispatchEvent(new Event('layoutchange'))};
paintOrient();
window.addEventListener('layoutchange',()=>{paintOrient();if(MODE==='search'||MODE==='fav'){calcPS();render()}});
document.querySelectorAll('.libbtn').forEach(b=>b.addEventListener('click',()=>{try{localStorage.setItem(LKEY,String(Date.now()))}catch(e){}setTimeout(paintLib,400)}));
document.querySelectorAll('.libx').forEach(x=>x.onclick=()=>{try{localStorage.removeItem(LKEY)}catch(e){}paintLib()});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)paintLib()});setInterval(paintLib,60000);paintLib();
document.querySelectorAll('.libbtn').forEach(b=>b.addEventListener('click',()=>{const ask=()=>window.postMessage({sdLibAsk:1},location.origin);setTimeout(ask,20000);setTimeout(ask,60000)}));
calcPS();

/* ===== 🎯 내 주제 (최대 3개) : 주제 논문 위주 10편, 모자라면 공통 10편으로 채움. 기록은 이 기기에만 ===== */
const TOPICS=__TOPICS__;
const REL=(()=>{try{return new URL('./',document.querySelector('link[rel=manifest]').href).href}catch(e){return ''}})();   // 사이트 맨 위 주소
function lsj(k,d){try{const v=JSON.parse(localStorage.getItem(k)||'null');return v==null?d:v}catch(e){return d}}
function myTopics(){return lsj('sd-topics',[]).map(Number).filter(n=>n>=1&&n<=TOPICS.length).slice(0,3)}
function tshort(n){return String(TOPICS[n-1]||'').split(/\s*[(&,]\s*/)[0]}
function mineRecs(){const v=lsj('sd-mine',{});return v&&typeof v==='object'?v:{}}
function setMineRecs(v){try{localStorage.setItem('sd-mine',JSON.stringify(v))}catch(e){}}
function pbucket(id){let h=2166136261>>>0;for(const ch of new TextEncoder().encode(id)){h=Math.imul(h^ch,16777619)>>>0}return (h&255).toString(16).padStart(2,'0')}
const PB={};async function paperOf(id){const b=pbucket(id);
 if(!PB[b])PB[b]=fetch(REL+'papers/'+b+'.json',{cache:'no-cache'}).then(r=>r.ok?r.json():{}).catch(()=>({}));const e=(await PB[b])[id];return e&&!e.noabs?e:null}
async function livePM(ids){const out={};const pm=ids.filter(i=>i.startsWith('pmid:')).map(i=>i.slice(5));
 if(pm.length)try{for(const a of parsePM(await(await eutils('efetch.fcgi',{db:'pubmed',retmode:'xml',id:pm.join(',')})).text()))out[a.id]=a}catch(e){}return out}
async function buildMine(day,common,topics){let C;
 try{const r=await fetch(REL+'candidates.json',{cache:'no-cache'});if(!r.ok)return null;C=await r.json()}catch(e){return null}
 const used=new Set(common.map(a=>a.id));for(const [d,r] of Object.entries(mineRecs()))if(d!==day)(r.ids||[]).forEach(i=>used.add(i));
 // 주제마다 후보를 따로 모아(요약 있는 것 먼저, 그다음 무작위) 1→2→3 순서로 번갈아 뽑음 → 한 주제로 쏠리지 않게
 const per=topics.map(()=>[]),hitOf={};
 for(const x of C.items||[]){if(x[4]>0||used.has(x[0]))continue;const tp=(x[6]||[]).map(Number),hit=topics.filter(t=>tp.includes(t));
  if(!hit.length)continue;hitOf[x[0]]=hit;per[topics.indexOf(hit[0])].push({x,k:(x[7]?0:1)+Math.random()*.9})}
 per.forEach(l=>l.sort((a,b)=>a.k-b.k));
 const top=[],seen=new Set();for(let r=0;top.length<10&&per.some(l=>l.length);r++)for(const l of per){const o=l.shift();if(o&&!seen.has(o.x[0])&&top.length<10){seen.add(o.x[0]);o.hit=hitOf[o.x[0]];top.push(o)}}
 return {sig:topics.join(','),ids:top.map(o=>o.x[0]),why:Object.fromEntries(top.map(o=>[o.x[0],o.hit])),
  meta:Object.fromEntries(top.map(o=>[o.x[0],[o.x[1],o.x[2],o.x[3]]]))}}
async function mineArticles(rec,day){const ids=rec.ids||[],got={};
 await Promise.all(ids.map(async i=>{const e=await paperOf(i);if(e)got[i]=e}));
 const miss=ids.filter(i=>!got[i]);if(miss.length)Object.assign(got,await livePM(miss));
 return ids.map(i=>{const m=(rec.meta||{})[i]||[],a=got[i]||{id:i,title:m[0]||'',journal:m[1]||'',year:String(m[2]||'').slice(0,4),abstract:[],url:i.startsWith('pmid:')?'https://pubmed.ncbi.nlm.nih.gov/'+i.slice(5)+'/':'https://doi.org/'+i.slice(4)};
  return Object.assign({},a,{date:day,mine:((rec.why||{})[i]||[]).map(tshort).join(', ')||'내 주제'})})}
let COMMON=null,VIEW=null;
async function mineInit(){if(MODE!=='day'||!grid)return;COMMON=D.slice();const day=(COMMON[0]||{}).date;if(!day)return;
 const t=myTopics(),recs=mineRecs(),isLatest=!document.querySelector('.dnext');let rec=recs[day];
 if(isLatest&&t.length&&(!rec||rec.sig!==t.join(','))){const r=await buildMine(day,COMMON,t);if(r){rec=r;recs[day]=r;setMineRecs(recs)}}
 if(rec&&t.length)applyView(rec,day)}      // 주제를 고른 사람: 내 주제 위주 10편 / 안 고른 사람: 공통 10편 그대로
async function applyView(rec,day){const sub=document.querySelector('.head .sub');
 const mine=await mineArticles(rec,day),need=10-mine.length;
 const fill=COMMON.filter(a=>a.slot!=='R').concat(COMMON.filter(a=>a.slot==='R')).slice(0,Math.max(0,need));   // 모자라면 공통 10편으로
 D=mine.concat(fill);PG=0;render();
 if(sub)sub.textContent=mine.length?`🎯 내 주제 ${mine.length}편`+(fill.length?` + 공통 ${fill.length}편`:''):'🎯 내 주제에 맞는 새 논문이 없어 공통 10편입니다'}
(function(){const b=document.getElementById('kwbox');if(!b)return;let sel=[],pg=0;
 let fit=8;const per=()=>fit;addEventListener('resize',()=>{fit=8;if(!b.hidden)paint()});
 const paint=()=>{const P=per(),pages=Math.ceil(TOPICS.length/P);pg=Math.max(0,Math.min(pages-1,pg));
  b.querySelector('.tsel').innerHTML=sel.length?sel.map((n,i)=>`<button type="button" class="tchip" data-n="${n}"><i>${i+1}</i>${esc(tshort(n))} ✕</button>`).join('')
   :'<span class="tnone">아래에서 관심 주제를 고르세요 (최대 3개)</span>';
  b.querySelector('.tlist').innerHTML=TOPICS.slice(pg*P,pg*P+P).map((t,k)=>{const n=pg*P+k+1,i=sel.indexOf(n);
   return `<button type="button" class="titem${i>=0?' on':''}" data-n="${n}"><b>${i>=0?i+1:n}</b><span>${esc(t)}</span></button>`}).join('');
  b.querySelector('.tpg').textContent=(pg+1)+' / '+pages;
  const l=b.querySelector('.tlist');if(l.scrollHeight>l.clientHeight+2&&P>3){fit=P-1;paint()}};
 const open=()=>{sel=myTopics();pg=0;fit=8;b.hidden=false;paint()},close=()=>{b.hidden=true};
 b.addEventListener('click',e=>{if(e.target===b){close();return}const x=e.target.closest('[data-n]');if(!x)return;
  const n=+x.dataset.n,i=sel.indexOf(n);if(i>=0)sel.splice(i,1);else if(sel.length<3)sel.push(n);
  else{const c=b.querySelector('.tsel');c.classList.remove('full');void c.offsetWidth;c.classList.add('full')}paint()});
 b.querySelector('.hx').onclick=close;b.querySelector('.tprev').onclick=()=>{pg--;paint()};b.querySelector('.tnext').onclick=()=>{pg++;paint()};
 b.querySelector('.kwclear').onclick=()=>{sel=[];paint()};
 b.querySelector('.kwsave').onclick=()=>{try{localStorage.setItem('sd-topics',JSON.stringify(sel))}catch(e){}close();
  const k=document.querySelector('.kwbtn');if(k)k.textContent=sel.length?`🎯 내 주제 ${sel.length}`:'🎯 내 주제'};
 sdSwipe(b.querySelector('.helpbox'),b.querySelector('.tprev'),b.querySelector('.tnext'));
 const k=document.querySelector('.kwbtn');if(k){const t=myTopics();if(t.length){k.textContent=`🎯 내 주제 ${t.length}`;k.title=t.map(tshort).join(' · ')}}
 document.querySelectorAll('.kwbtn').forEach(x=>x.onclick=open)})();
refreshPdfKeys().then(load);
"""

MODAL = """<div class="ov" id="ov" role="dialog" aria-modal="true"><div class="panel">
<button class="x" aria-label="닫기">×</button>
<div class="p-top"><span class="num"></span><span class="jr"></span></div>
<div class="p-meta"></div>
<div class="p-tools"><button class="btn sel">전체 선택</button><button class="btn cp">복사</button>
<button class="btn pdfadd" type="button">📎 PDF 저장</button><button class="btn pdfopen" type="button" hidden>📄 PDF 열기</button>
<button class="btn pdfdel" type="button" hidden title="이 기기에서 PDF 지우기">🗑</button>
<input type="file" accept="application/pdf,.pdf" class="pdffile" hidden><span class="p-hint"></span></div>
<div class="p-sel"><h2 class="p-ttl"></h2><div class="p-abs"></div></div><div class="p-ko"></div>
<div class="p-foot"><div><button class="btn prev">← 이전</button> <button class="btn next">다음 →</button></div>
<div><button class="btn fav">☆ 즐겨찾기</button> <a class="btn go" target="_blank" rel="noopener">원문 보기 ↗</a></div></div></div></div>
<div class="pdfv" id="pdfv"><div class="pdfbar"><button class="btn pdfclose" type="button">✕ 닫기</button><span class="pdft"></span>
<button class="btn pzout" type="button" aria-label="축소">－</button><button class="btn pzin" type="button" aria-label="확대">＋</button>
<a class="btn pdfdl" download="paper.pdf" title="메일·카카오톡·텔레그램·네이버 웍스 등으로 보내기">📤<span class="bt">보내기</span></a><a class="btn pdfsave" download="paper.pdf" title="원하는 폴더에 파일로 저장">💾<span class="bt">저장</span></a></div><div class="pdfpages"></div></div>"""


HEAD_JS = "<script>(function(){try{if(window.SDApp)document.documentElement.classList.add('app');if(/iPhone|iPad|iPod|Macintosh.*Mobile/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1))document.documentElement.classList.add('ios')}catch(e){}})();(function(){var K='sd-orient',de=document.documentElement;\nfunction ang(){var a=(screen.orientation&&typeof screen.orientation.angle==='number')?screen.orientation.angle:(typeof window.orientation==='number'?window.orientation:0);return((a%360)+360)%360}\nfunction apply(){var m='auto';try{m=localStorage.getItem(K)||'auto'}catch(e){}de.dataset.orient=m;\n try{if(window.SDApp&&SDApp.setOrientation){if(window.__sdOri!==m){SDApp.setOrientation(m);window.__sdOri=m}m='auto'}}catch(e){}\n if(window.__sdTyping)m='auto';\n var w=innerWidth,h=innerHeight,phone=Math.min(w,h)<=560,wl=w>h,c=de.classList;\n ['P','L','D','rot','r90','rm90','short'].forEach(function(x){c.remove(x)});if(!phone){c.add('D');return}\n var lay=m==='auto'?(wl?'L':'P'):(m==='land'?'L':'P'),rot=(lay==='L')!==wl,aw=w,ah=h;\n if(rot){aw=h;ah=w;c.add('rot');c.add(wl&&ang()===90?'rm90':'r90')}\n c.add(lay);if(lay==='P'&&ah<720)c.add('short');de.style.setProperty('--aw',aw+'px');de.style.setProperty('--ah',ah+'px')}\nwindow.__applyOrient=apply;apply();\nfunction again(){apply();window.dispatchEvent(new Event('layoutchange'))}\naddEventListener('resize',again);addEventListener('orientationchange',function(){setTimeout(again,150)});\naddEventListener('focusin',function(e){var t=e.target;if(t&&/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)&&!/^(checkbox|radio|button|file)$/.test(t.type||'')&&de.classList.contains('rot')){window.__sdTyping=1;again();setTimeout(function(){try{t.focus()}catch(x){}},60)}});\naddEventListener('focusout',function(){if(!window.__sdTyping)return;setTimeout(function(){var a=document.activeElement;if(a&&/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName))return;window.__sdTyping=0;again()},200)})})();</script>"


def kdate(d):
    dt = datetime.strptime(d, "%Y-%m-%d")
    return f"{dt.year}년 {dt.month}월 {dt.day}일 {'월화수목금토일'[dt.weekday()]}요일"


def nav(active, rel):
    items = [("home", "index.html", "Home"), ("today", "today.html", "Today"),
             ("fav", "favorites.html", "즐겨찾기"), ("archive", "archive.html", "Archive"),
             ("search", "search.html", "Search")]
    tabs = "".join(f'<a class="tab{" on" if k == active else ""}" href="{rel}{href}">{ICON[k]}<span>{label}</span></a>'
                   for k, href, label in items)
    return (f'<nav class="nav"><a class="brand" href="{rel}index.html"><img src="{rel}icon-192.png" alt="">'
            f'{escape(SITE_TITLE)}</a><div class="tabs">{tabs}</div>'
            f'<button class="orient" id="orient" type="button" aria-label="화면 방향">⟳ 자동</button></nav>')


def page(title, mode, active, body, rel="", extra=""):
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{escape(title)}</title>
<link rel="manifest" href="{rel}manifest.webmanifest"><meta name="theme-color" content="#0a1a33">
<link rel="icon" href="{rel}icon-192.png"><link rel="apple-touch-icon" href="{rel}icon-180.png">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Spine 10">
{HEAD_JS}
<style>{CSS}</style></head><body data-mode="{mode}"><div class="wrap">
{nav(active, rel)}
{body}
</div>{extra}<script>{JS.replace("__ACCENTS__", json.dumps(ACCENTS)).replace("__SPINEJ__", json.dumps(SPINE_JOURNALS)).replace("__LIBPM__", json.dumps(LIBRARY_PUBMED)).replace("__LIBMIN__", str(int(LIBRARY_SESSION_MIN))).replace("__TOPICS__", json.dumps([t for t, _ in TOPICS], ensure_ascii=False))}</script>
<script>if('serviceWorker' in navigator){{navigator.serviceWorker.register('{rel}sw.js').catch(()=>{{}})}}</script>
</body></html>"""


def day_page(d, arts, prev_d, next_d, rel, active):
    def pill(day, label, cls):
        return (f'<a class="pill {cls}" href="{rel}days/{day}.html">{label}</a>' if day
                else f'<span class="pill off">{label}</span>')
    body = f"""<div class="head"><div><h1>{"Today's Articles" if active == "today" else kdate(d)}</h1>
<div class="sub">{kdate(d) if active == "today" else "Spine Daily 10"}</div></div>
<div class="pills"><button class="pill dayfav" type="button" data-day="{d}">☆ 이 날</button>{pill(prev_d, '← 전날', 'dprev')}{pill(next_d, '다음날 →', 'dnext')}</div></div>
<div class="grid" id="grid"></div>{MODAL}"""
    data = json.dumps([dict({k: a.get(k, "") for k in
                             ("id", "doi", "title", "journal", "year", "authors", "abstract", "url", "ko", "slot")}, date=d)
                       for a in arts], ensure_ascii=False).replace("</", "<\\/")
    return page(f"{SITE_TITLE} · {d}", "day", active, body, rel,
                f'<script id="data" type="application/json">{data}</script>')


def home_page(d, arts, total, ndays):
    top = "".join(f'<li><span>{i:02d}</span><div><b>{escape(a["title"])}</b>'
                  f'<em>{escape(a["journal"])}</em></div></li>' for i, a in enumerate(arts[:3], 1))
    body = f"""<section class="hero"><div class="date">{kdate(d)}</div><h1>Spine Daily 10</h1>
<div class="stats"><div><b>{len(arts)}</b>오늘의 논문</div><div><b>{total:,}</b>누적 논문</div>
<div><b>{ndays}</b>일째</div><div><b class="fc">0</b>즐겨찾기</div></div>
<div class="librow"><a class="pill libbtn" href="{LIBRARY_URL}" target="_blank" rel="noopener" data-label="🏛 {escape(LIBRARY_NAME)} 로그인 ↗"><span class="lt">🏛 {escape(LIBRARY_NAME)} 로그인 ↗</span></a>
<button class="libx" type="button" hidden>로그아웃 표시</button>
{(f'<a class="apklink" href="{ANDROID_APK_URL}">📱 <span class="lhow">안드로이드 </span>앱</a>' if ANDROID_APK_URL else "")}
<button class="pill alarmbtn only-app" type="button">🔔 알림</button><button class="pill kwbtn" type="button">🎯 내 주제</button><button class="pill helpbtn" type="button">❓ 사용법</button><button class="pill updbtn only-app" type="button" disabled>✓ 최신 버전</button></div></section>
<div class="help" id="alarm" hidden><div class="helpbox alarmbox" role="dialog" aria-label="알림 설정">
<div class="hhead"><b>🔔 알림</b><span class="hpage">새 논문이 올라오면 알려 드립니다</span><button class="hx" type="button" aria-label="닫기">✕</button></div>
<div class="alrow"><span>알림 받기</span><label class="sw"><input type="checkbox" id="al-on"><i></i></label></div>
<div class="alrow"><span>시간</span><input type="time" id="al-time" value="07:30" step="300"></div>
<div class="alrow"><span>요일</span><div class="seg"><label><input type="radio" name="al-wk" value="0" checked><b>매일</b></label><label><input type="radio" name="al-wk" value="1"><b>평일만</b></label></div></div>
<p class="altip">논문은 매일 새벽 5~7시 사이에 올라옵니다. 7시 이후로 맞추십시오.</p>
<div class="hfoot"><button class="btn al-test" type="button">미리 보기</button><button class="btn al-save" type="button">저장</button></div>
</div></div>
<div class="help" id="kwbox" hidden><div class="helpbox alarmbox tbox" role="dialog" aria-label="내 주제">
<div class="hhead"><b>🎯 내 주제</b><span class="hpage">최대 3개 · 고른 순서가 우선순위</span><button class="hx" type="button" aria-label="닫기">✕</button></div>
<div class="tsel"></div><div class="tlist"></div>
<p class="altip">주제를 고르면 다음부터 Today 10편이 그 주제 논문 위주로 바뀝니다. 맞는 논문이 모자라면 공통 10편으로 채우고, 주제를 모두 지우면 공통 10편으로 돌아갑니다. 주제와 기록은 이 기기에만 저장됩니다.</p>
<div class="hfoot"><div class="tnav"><button class="btn tprev" type="button">◀</button><span class="tpg"></span><button class="btn tnext" type="button">▶</button></div>
<button class="btn kwclear" type="button">지우기</button><button class="btn al-save kwsave" type="button">저장</button></div>
</div></div>
<div class="help" id="help" hidden><div class="helpbox" role="dialog" aria-label="사용법">
<div class="hhead"><b>사용법</b><span class="hpage"></span><button class="hx" type="button" aria-label="닫기">✕</button></div>
<div class="hcards">
<section><h3>📰 오늘의 10편</h3><ul>
<li>매일 새벽(보통 5~7시 사이)에 척추 논문 10편이 새로 올라옵니다. 한 번 나온 논문은 다시 나오지 않습니다.</li>
<li>척추 전문지와 정형외과·신경외과·통증·영상·종합의학지 ·말초신경·종양 저널 등 235개 저널에서, 지난 두 달 1일부터 이번 달 말까지 출판되었거나 최근 30일 안에 등록된 척추·말초신경 논문 중에서 고릅니다.</li>
<li>10편 = 척추 전문지 SCIE 2 · ESCI 1, 신경외과 SCIE 1 · ESCI 1, 정형외과 SCIE 1 · ESCI 1 + 나머지 3편은 전체에서 무작위.</li>
<li>카드를 누르면 한글 4줄 요약(배경·방법·결과·결론)과 영문 초록이 나옵니다.</li>
<li>첫 화면 <b>🎯 내 주제</b>에서 주제를 3개까지 고르면 Today 10편이 그 주제 논문 위주로 바뀝니다(🎯 표시). 모자라면 공통 10편으로 채웁니다.</li>
<li>논문 목록을 좌우로 밀면 전날·다음날로 갑니다. 즐겨찾기·검색 결과·이 사용법도 좌우로 밀어 넘길 수 있습니다. 논문 창은 <b>← 이전 / 다음 →</b>을 누르거나 좌우로 밀어서 넘기고, <b>전체 선택·복사</b>로 번역기에 붙여 넣을 수 있습니다.</li></ul></section>
<section><h3>🏛 원문 보기 · 도서관</h3><ul>
<li>첫 화면의 <b>🏛 도서관 로그인</b>을 먼저 눌러 로그인하십시오. 버튼이 <b>초록색</b>이 되면 준비가 끝난 것입니다.</li>
<li>논문 창의 <b>원문 보기 ↗</b>는 가톨릭대 도서관과 연결된 PubMed 페이지로 열립니다. 그곳에서 원문 찾기로 구독 원문에 들어갑니다.</li>
<li class="only-app">앱에서는 <b>✕ 닫기</b>를 눌러도 도서관 로그인이 유지됩니다.</li></ul></section>
<section><h3>📎 PDF</h3><ul>
<li class="only-app">원문 페이지에서 PDF를 받으면 <b>다운로드/spine 10</b> 폴더에 저장되고, 해당 논문에 자동으로 붙습니다.</li>
<li class="not-app">PDF를 받은 뒤 논문 창의 <b>📎 PDF 저장</b>을 눌러 받은 파일을 고르면 붙습니다.</li>
<li><b>📄 PDF 열기</b>로 보고 <b>＋ / －</b>로 확대·축소합니다.</li>
<li><b>📤 보내기</b>: 메일·카카오톡·텔레그램·네이버 웍스 등으로 보냅니다. <b>💾 저장</b>: 원하는 곳에 파일로 저장합니다.</li>
<li>PDF는 이 기기에만 저장되며, 사이트에는 올라가지 않습니다.</li></ul></section>
<section><h3>☆ 즐겨찾기</h3><ul>
<li>논문 창의 <b>☆ 즐겨찾기</b>로 담고, <b>📁 폴더</b>로 주제별로 나눕니다.</li>
<li>즐겨찾기 화면에서 폴더별로 보고, 정렬·검색할 수 있습니다.</li>
<li><b>☑ 선택</b>으로 여러 편을 골라 한꺼번에 옮기거나, PDF만 지우거나, 삭제할 수 있습니다.</li>
<li>즐겨찾기에서 빼도 PDF는 지워지지 않습니다. 그 논문을 다시 열면 PDF를 볼 수 있습니다.</li>
<li>즐겨찾기 화면 아래 <b>💾 백업 내보내기</b>로 즐겨찾기·폴더·PDF를 파일 하나(zip)로 저장하고, 다시 설치하거나 기기를 바꾼 뒤 <b>📂 백업 불러오기</b>로 되살립니다.</li></ul></section>
<section><h3>🔎 검색 · Archive</h3><ul>
<li><b>Search</b>: 보관함(지금까지 나온 논문)·PubMed·OpenAlex 중 골라 검색합니다.</li>
<li><b>고급</b>에서 기간(년·월 ~ 년·월), 저자, 저널, 제목, DOI로 좁힙니다.</li>
<li><b>Archive</b>에서 연도 › 월 › 달력으로 지난 날짜의 10편을 다시 보고, <b>☆ 이 날</b>로 날짜를 즐겨찾기합니다.</li>
<li>달력의 <b>📥 기기 저장 관리</b>에서 날짜별로 기기에 저장하거나 지우고, 사용량을 항목별로 확인합니다. <b>🧹 임시 파일 정리</b>로 불필요한 파일을 지웁니다(PDF는 지우지 않습니다). 즐겨찾기 밖 PDF가 있으면 지우는 버튼이 따로 나옵니다.</li>
<li>Archive의 <b>📋 포함 저널</b>에서 논문을 고르는 235개 저널과 저널별 현재 후보 논문 수를 봅니다. 저널을 누르면 그 저널의 후보 논문이 나옵니다.</li></ul></section>
<section><h3>📱 설치 · 화면</h3><ul>
<li class="only-ios">사파리 아래 <b>공유</b> 버튼 › <b>홈 화면에 추가</b>를 누르면 앱처럼 쓸 수 있습니다.</li>
<li class="not-app not-ios">안드로이드 폰은 첫 화면의 <b>📱 앱</b>으로 앱을 설치할 수 있습니다.</li>
<li class="only-app">첫 화면의 <b>🔔 알림</b>에서 매일 알림 시간을 정하면 "새 논문 10개가 추가되었습니다" 알림이 옵니다.</li>
<li>위쪽 <b>⟳ 자동 / ▯ 세로 / ▭ 가로</b> 버튼으로 화면 방향을 고정합니다.</li>
<li>모든 화면은 스크롤 없이 한 화면입니다. 넘칠 때는 <b>◀ ▶</b>로 넘깁니다.</li>
<li class="only-app">앱 버전 <b class="appver"></b> · 새 버전이 나오면 앱을 열 때 알려 드립니다. <button class="btn updchk" type="button">업데이트 확인</button></li></ul></section>
</div>
<div class="hfoot"><button class="btn hprev" type="button">◀ 이전</button><button class="btn hnext" type="button">다음 ▶</button></div>
</div></div>
<div class="tiles">
<a class="tile big" href="today.html" style="--c:#3b82f6"><div class="ic">{ICON['today']}</div><h2>Today's Articles</h2>
<ol>{top}</ol><div class="go">10편 모두 보기 →</div></a>
<a class="tile" href="favorites.html" style="--c:#f59e0b"><div class="ic">{ICON['fav']}</div><h2>즐겨찾기</h2>
<p><span class="fc">0</span>편 저장됨</p><div class="go">열기 →</div></a>
<a class="tile" href="archive.html" style="--c:#8b5cf6"><div class="ic">{ICON['archive']}</div><h2>Archive</h2>
<p>지난 {ndays}일의 논문</p><div class="go">열기 →</div></a>
<a class="tile wide" href="search.html" style="--c:#14b8a6"><div class="ic">{ICON['search']}</div><h2>Search</h2>
<p>보관함 · PubMed · OpenAlex</p><div class="go">검색하기 →</div></a>
</div>"""
    return page(SITE_TITLE, "home", "home", body)


def favorites_page():
    body = f"""<div class="head"><div><h1>즐겨찾기</h1><div class="sub" id="n"></div></div></div>
<div class="sbar"><input id="q" class="search" type="search" placeholder="제목 · 저널 · 저자 · 초록 · 요약에서 검색" autocomplete="off"></div>
<div class="ftools"><select id="fsel" aria-label="폴더"></select><select id="fsort" aria-label="정렬">
<option value="saved_desc">저장 최신순</option><option value="saved_asc">저장 오래된순</option>
<option value="year_desc">출판연도 최신순</option><option value="year_asc">출판연도 오래된순</option>
<option value="journal">저널명순</option><option value="title">제목순</option></select>
<button type="button" class="pill" id="fmanage">📁 폴더 관리</button><button type="button" class="pill" id="fselect">☑ 선택</button></div>
<div class="selbar" id="selbar" hidden><b id="seln">0개 선택</b><button type="button" class="pill" id="selall">전체 선택</button><button type="button" class="pill" id="selnone">해제</button>
<button type="button" class="pill" id="selmove">📁 옮기기</button><button type="button" class="pill warn" id="selpdf">🗑 PDF만 지우기</button><button type="button" class="pill warn" id="seldel">🗑 즐겨찾기 삭제</button></div>
<div id="empty" class="empty"></div><div class="grid" id="grid"></div>
<div class="pager" id="pager"><button id="pprev" type="button">◀ 이전</button><span id="pinfo">1 / 1</span><button id="pnext" type="button">다음 ▶</button></div>{MODAL}
<div class="sheetbg" id="sheetbg"></div>
<div class="sheet" id="mvsheet"><h3>폴더로 옮기기</h3><div class="sub2" id="mvtitle"></div><div class="flist" id="mvlist"></div>
<div class="fnew"><input id="mvnew" placeholder="새 폴더 이름" maxlength="30"><button type="button" class="btn go2" id="mvadd">새 폴더로</button></div>
<div class="sheet-end"><button type="button" class="btn" data-close>닫기</button></div></div>
<div class="sheet" id="mgsheet"><h3>폴더 관리</h3><div class="flist" id="mglist"></div>
<div class="fnew"><input id="mgnew" placeholder="새 폴더 이름" maxlength="30"><button type="button" class="btn go2" id="mgadd">만들기</button></div>
<div class="sheet-end"><button type="button" class="btn" data-close>닫기</button></div></div>
<div class="backup"><span id="pdfuse" class="pdfuse"></span><button id="pdfdir" class="pill" type="button" hidden>💾 PDF 보관 폴더: 지정 안 함</button>

<em id="pdfdirtip" class="dirtip" hidden title="아이폰: 설정 › 앱 › Safari › 다운로드에서 PDF 받을 폴더를 고를 수 있어요">📱 PDF 받을 폴더: 설정 › 앱 › Safari › 다운로드</em>
<span>즐겨찾기·PDF는 이 기기에만 저장돼요. 다시 설치하거나 기기를 바꿀 때:</span>
<button id="ex" class="pill">💾 백업 내보내기</button><label class="pill">📂 백업 불러오기<input id="im" type="file" accept=".zip,.json,application/zip,application/json" hidden></label><span id="bkmsg" class="bkmsg"></span></div>"""
    return page(f"{SITE_TITLE} · 즐겨찾기", "fav", "fav", body)


def search_page():
    body = f"""<div class="head"><div><h1>Search</h1><div class="sub">여러 곳을 골라 한 번에 찾을 수 있어요</div></div>
</div>
<div class="engines"><span>검색할 곳</span><button class="chip" data-eng="archive"><i class="s-D">D</i>보관함</button>
<button class="chip" data-eng="pubmed"><i class="s-P">P</i>PubMed</button><button class="chip" data-eng="openalex"><i class="s-O">O</i>OpenAlex</button>
</div>
<form id="sform"><div class="sbar"><input id="q" class="search" type="search" enterkeyhint="search"
placeholder="제목 · 저널 · 저자 · 초록 · 요약에서 검색" autocomplete="off"><button class="sbtn">검색</button></div>
<div class="opts"><button type="button" class="advbtn" id="advbtn">Advanced ▾</button>
<span id="pmopts" style="display:none;gap:10px;align-items:center;flex-wrap:wrap"><label><input type="checkbox" id="spineOnly" checked> <span class="lg">척추 전문지만</span><span class="sh">척추지</span></label>
<label><input type="checkbox" id="absOnly" checked> <span class="lg">초록 있는 것만</span><span class="sh">초록有</span></label>
<select id="sort"><option value="relevance">관련도순</option><option value="pub_date">최신순</option></select></span></div>
<div class="advp" id="advp">
<div class="row"><label>기간</label><input id="a-from" type="month" placeholder="2024-03" title="시작 (연-월)"> <span>~</span>
<input id="a-to" type="month" placeholder="2026-12" title="끝 (연-월)">
<span class="yrs"><button type="button" data-yr="1">1년</button><button type="button" data-yr="3">3년</button><button type="button" data-yr="5">5년</button><button type="button" data-yr="10">10년</button><button type="button" data-yr="0">전체</button></span></div>
<div class="row"><label>저자</label><input id="a-au" placeholder="예: Kim DH (여러 명은 ; 로 구분)"></div>
<div class="row"><label>저널</label><input id="a-jr" placeholder="예: Spine J, European Spine Journal"></div>
<div class="row"><label>제목</label><input id="a-ti" placeholder="제목에 들어갈 단어"></div>
<div class="row"><label>DOI</label><input id="a-doi" placeholder="예: 10.1007/s00586-025-12345-6"></div>
<div class="row end"><button type="button" class="btn" id="advclear">조건 지우기</button><button class="sbtn small">이 조건으로 검색</button></div>
</div></form>
<div class="count" id="cnt"></div><div id="empty" class="empty"></div><div class="grid" id="grid"></div>
<button class="pill morebtn" id="more">더 보기</button>
<div class="pager" id="pager"><button id="pprev" type="button">◀ 이전</button><span id="pinfo">1 / 1</span><button id="pnext" type="button">다음 ▶</button></div>
<div class="advbg" id="advbg"></div>{MODAL}"""
    return page(f"{SITE_TITLE} · Search", "search", "search", body)


CAND_CSS = """
.cstat{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}
.cstat .pill.on{background:#fff;color:#0b2547;border-color:#fff}
.csel{font:inherit;font-size:13px;font-weight:700;color:#0b2547;background:#fff;border:0;border-radius:999px;padding:8px 12px;max-width:100%}
.clist{--rj:42;--rp:60;flex:1;min-height:0;overflow:hidden;display:flex;flex-direction:column;gap:6px}
body[data-mode=cand] .ctool{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
body[data-mode=cand] .ctool .sbar{flex:1 1 240px;margin:0}body[data-mode=cand] .ctool .cstat{margin:0}
body[data-mode=cand] .search{padding:9px 12px;font-size:14px}
body[data-mode=cand] .cstat .pill{padding:6px 10px;font-size:12.5px}
body[data-mode=cand] .csub2{color:#cbd5e1;font-size:12.5px;margin:0 0 6px;height:17px;line-height:17px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
html.L body[data-mode=cand] .nav,html.L body[data-mode=cand] .head{margin-bottom:6px}
html.L body[data-mode=cand] h1{font-size:19px}
html.L body[data-mode=cand] .clist{--rj:36;--rp:50;gap:5px}html.L .crow.j{height:36px}html.L .crow.p{height:50px}
html.L .crow .ct b{-webkit-line-clamp:1;white-space:nowrap;text-overflow:ellipsis;display:block}
html.L body[data-mode=cand] .pager{margin-top:6px}
.crow{display:flex;align-items:center;gap:10px;flex:0 0 auto;box-sizing:border-box;width:100%;border:0;font:inherit;text-align:left;cursor:pointer;
background:rgba(255,255,255,.94);color:#0f172a;border-radius:12px;padding:0 12px;text-decoration:none;overflow:hidden}
.crow.j{height:42px}.crow.p{height:60px}
.crow .cj{flex:1;min-width:0;font-weight:700;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.crow .cn{font-size:12.5px;color:#475569;white-space:nowrap}.crow .cn b{color:#0f172a}
.crow .ct{flex:1;min-width:0}
.crow .ct b{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:13px;line-height:1.3}
.crow .ct em{display:block;font-style:normal;font-size:11.5px;color:#64748b;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cbadge{font-size:11px;font-weight:700;padding:2px 7px;border-radius:999px;background:#e2e8f0;color:#475569;white-space:nowrap}
.cbadge.t{background:#dbeafe;color:#1d4ed8}
.cempty{color:#cbd5e1;font-size:14px;padding:20px 4px}
.crow.j:disabled{opacity:.6;cursor:default}.cx{font-style:normal;font-size:10.5px;font-weight:700;color:#7c3aed;background:#ede9fe;border-radius:999px;padding:1px 6px;margin-left:4px}
body[data-mode=cand] .pager{display:flex}
"""
CAND_JS = r"""(()=>{
const $=s=>document.getElementById(s),list=$('clist'),info=$('cinfo');
const esc=t=>String(t||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const JL=JSON.parse($('jlist').textContent),GL=JSON.parse($('jgroups').textContent);   // JL: [이름, 분야 코드, PubMed 밖이면 1]
const N=t=>String(t||'').toLowerCase().replace(/[^a-z0-9]/g,'');
let ALL=[],BY=new Map(),view='j',jsel=null,grp='all',q='',pg=0,pages=1,upd='',jpg=0;   // jpg: 저널 목록에서 보던 쪽
function link(id){return id.startsWith('pmid:')?'https://pubmed.ncbi.nlm.nih.gov/'+id.slice(5)+'/?otool=ikrcumlib':'https://doi.org/'+id.slice(4)}
function per(k){const cs=getComputedStyle(list),h=+cs.getPropertyValue(k)||50,gap=parseFloat(cs.rowGap)||6,box=list.clientHeight;return Math.max(1,Math.floor((box+gap)/(h+gap)))}
function paint(){let html='',n;$('cback').hidden=view!=='p';
 if(view==='j'){let v=JL.filter(j=>grp==='all'||j[1]===grp);if(q){const w=q.toLowerCase();v=v.filter(j=>j[0].toLowerCase().includes(w))}
  n=per('--rj');pages=Math.max(1,Math.ceil(v.length/n));pg=Math.min(pg,pages-1);
  html=v.slice(pg*n,pg*n+n).map(j=>{const c=(BY.get(N(j[0]))||[]).length;return `<button class="crow j" type="button" data-j="${esc(j[0])}"${c?'':' disabled'}><span class="cj">${esc(j[0])}${j[2]?' <i class="cx">PubMed 밖</i>':''}</span><span class="cn">${esc(GL[j[1]]||'')} · 후보 <b>${c}</b>편</span></button>`}).join('');
  $('csub2').textContent=`${v.length}개 저널`+(upd?` · 후보 수는 ${upd} 기준`:'');if(!v.length)html='<div class="cempty">해당하는 저널이 없습니다.</div>'}
 else{const w=BY.get(N(jsel))||[];n=per('--rp');pages=Math.max(1,Math.ceil(w.length/n));pg=Math.min(pg,pages-1);
  html=w.slice(pg*n,pg*n+n).map((x,k)=>`<a class="crow p" href="${link(x[0])}" data-k="${k}"><span class="ct"><b>${esc(x[1])}</b><em>${esc(x[3])}</em></span>${x[4]===2?'<span class="cbadge t">오늘</span>':x[4]===1?'<span class="cbadge">나옴</span>':''}</a>`).join('');
  $('csub2').textContent=`${jsel} · 후보 ${w.length}편`}
 list.innerHTML=html;info.textContent=(pg+1)+' / '+pages;$('cprev').disabled=pg===0;$('cnext').disabled=pg>=pages-1}
/* 논문을 누르면 초록 카드: 이미 나온 논문은 보관함(한글 요약 포함), 아직 안 나온 논문은 PubMed·OpenAlex 초록 */
let ARCH=null;
async function openCard(k){const n=per('--rp'),w=(BY.get(N(jsel))||[]).slice(pg*n,pg*n+n);if(!w[k])return;
 $('csub2').textContent='초록 불러오는 중…';
 if(!ARCH){ARCH={};try{for(const a of await(await fetch('all.json',{cache:'no-cache'})).json())ARCH[a.id]=a}catch(e){}}
 const got={},pmid=w.filter(x=>!ARCH[x[0]]&&x[0].startsWith('pmid:')).map(x=>x[0].slice(5)),dois=w.filter(x=>!ARCH[x[0]]&&x[0].startsWith('doi:')).map(x=>x[0].slice(4));
 try{if(pmid.length)for(const a of parsePM(await(await eutils('efetch.fcgi',{db:'pubmed',retmode:'xml',id:pmid.join(',')})).text()))got[a.id]=a}catch(e){}
 try{if(dois.length){const r=await fetch('https://api.openalex.org/works?'+new URLSearchParams({filter:'doi:'+dois.map(d=>'https://doi.org/'+d).join('|'),'per-page':50,
   select:'id,doi,display_name,publication_year,primary_location,authorships,abstract_inverted_index'}));if(r.ok)for(const a of parseOA(await r.json()))got[a.id]=a}}catch(e){}
 const tot=(BY.get(N(jsel))||[]).length;
 D=w.map((x,i)=>{const a=ARCH[x[0]]||got[x[0]]||{id:x[0],title:x[1],journal:x[2],year:String(x[3]||'').slice(0,4),abstract:[],url:link(x[0])};
  return Object.assign({},a,{journal:a.journal||x[2],__n:(pg*n+i+1)+' / '+tot})});
 paint();show(k)}
list.addEventListener('click',e=>{const a=e.target.closest('a.crow.p');if(a){e.preventDefault();openCard(+a.dataset.k);return}});
list.addEventListener('click',e=>{const b=e.target.closest('[data-j]');if(!b||b.disabled)return;jsel=b.dataset.j;jpg=pg;view='p';pg=0;paint()});
const back=()=>{view='j';jsel=null;pg=jpg;paint()};$('cback').onclick=back;
window.sdCandBack=()=>{if(view!=='p')return false;back();return true};   // 안드로이드 뒤로 버튼
$('cprev').onclick=()=>{if(pg>0){pg--;paint()}};$('cnext').onclick=()=>{if(pg<pages-1){pg++;paint()}};
$('cq').addEventListener('input',e=>{q=e.target.value.trim();view='j';pg=0;paint()});
$('cg').innerHTML=`<option value="all">전체 ${JL.length}개</option>`+Object.keys(GL).map(g=>`<option value="${g}">${esc(GL[g])} ${JL.filter(j=>j[1]===g).length}개</option>`).join('');
$('cg').onchange=e=>{grp=e.target.value;view='j';pg=0;paint()};
let rt;addEventListener('resize',()=>{clearTimeout(rt);rt=setTimeout(paint,120)});
addEventListener('DOMContentLoaded',()=>{if(window.sdSwipe)sdSwipe(list,$('cprev'),$('cnext'))});
paint();
fetch('candidates.json',{cache:'no-cache'}).then(r=>{if(!r.ok)throw 0;return r.json()}).then(d=>{ALL=d.items||[];upd=d.updated||'';
 const keys=JL.map(j=>N(j[0]));
 for(const x of ALL){let k=N(x[2]);if(!keys.includes(k))k=keys.find(y=>y&&(k.startsWith(y)||y.startsWith(k)))||k;if(!BY.has(k))BY.set(k,[]);BY.get(k).push(x)}
 $('csub').textContent='후보 기간: '+(d.range||[]).join(' + ');paint()})
 .catch(()=>{$('csub').textContent='후보 수는 내일 아침 새 논문이 올라온 뒤부터 보입니다.'});
})();"""


def candidates_page():
    order = {g: k for k, g in enumerate(list(JOURNAL_GROUPS) + ["X"])}
    jl = sorted([[j, journal_group(j), 0] for j in SPINE_JOURNALS + OTHER_JOURNALS + FRACTURE_ONLY_JOURNALS + INFECTION_ONLY_JOURNALS]
                + [[t, journal_group(t), 1] for t, _, _ in EXTRA_JOURNALS], key=lambda x: order[x[1]])
    groups = {g: lab for g, (lab, _) in JOURNAL_GROUPS.items()}
    groups["X"] = OTHER_GROUP
    body = """<div class="head"><div><h1>포함 저널</h1><div class="sub" id="csub">분야별 몫을 채운 뒤 나머지는 무작위로 고릅니다</div></div>
<div class="pills"><button class="pill" id="cback" type="button" hidden>← 저널 목록</button><a class="pill" href="archive.html">← Archive</a></div></div>
<div class="ctool"><div class="sbar"><input id="cq" class="search" type="search" placeholder="저널 이름으로 찾기" autocomplete="off"></div>
<div class="cstat"><select id="cg" class="csel" aria-label="분야"></select></div></div>
<div class="csub2" id="csub2"></div>
<div class="clist" id="clist"></div>
<div class="pager" id="cpager"><button id="cprev" type="button">◀ 이전</button><span id="cinfo">1 / 1</span><button id="cnext" type="button">다음 ▶</button></div>""" + MODAL
    data = json.dumps(jl, ensure_ascii=False).replace("</", "<\\/")
    gdata = json.dumps(groups, ensure_ascii=False)
    return page(f"{SITE_TITLE} · 포함 저널", "cand", "archive", body, "",
                f'<style>{CAND_CSS}</style><script id="jlist" type="application/json">{data}</script>'
                f'<script id="jgroups" type="application/json">{gdata}</script><script>{CAND_JS}</script>')


def build_site():
    write_app_files()
    days = sorted(f.stem for f in (SITE / "data").glob("*.json"))
    (SITE / "days").mkdir(parents=True, exist_ok=True)
    everything = []
    for i, d in enumerate(days):
        arts = json.loads((SITE / "data" / f"{d}.json").read_text())["articles"]
        everything += [dict({k: a.get(k, "") for k in
                             ("id", "doi", "title", "journal", "year", "authors", "abstract", "url", "ko")}, date=d)
                       for a in arts]
        prev_d = days[i - 1] if i > 0 else None
        next_d = days[i + 1] if i + 1 < len(days) else None
        (SITE / "days" / f"{d}.html").write_text(day_page(d, arts, prev_d, next_d, "../", "archive"))
        if next_d is None:
            (SITE / "today.html").write_text(day_page(d, arts, prev_d, None, "", "today"))
            (SITE / "index.html").write_text(home_page(d, arts, 0, 0))  # 아래에서 숫자 채워 다시 씀
            last = (d, arts)
    if days:
        (SITE / "index.html").write_text(home_page(last[0], last[1], len(everything), len(days)))
    (SITE / "all.json").write_text(json.dumps(everything, ensure_ascii=False))
    (SITE / "favorites.html").write_text(favorites_page())
    (SITE / "search.html").write_text(search_page())
    (SITE / "candidates.html").write_text(candidates_page())
    body = ('<div class="head"><div><h1>Archive</h1><div class="sub" id="arsub">연도를 고르세요</div></div>'
            '<div class="pills"><button class="pill" id="arback" type="button" hidden>← 뒤로</button>'
            '<button class="pill" id="aredit" type="button" hidden>📥 기기 저장 관리</button>'
            '<a class="pill" href="candidates.html">📋 포함 저널</a></div></div>'
            '<div class="arch" id="arch"></div><div class="arfoot" id="arfoot"></div>')
    daylist = json.dumps(days).replace("</", "<\\/")
    (SITE / "archive.html").write_text(page(f"{SITE_TITLE} · Archive", "archive", "archive", body, "",
                                            f'<script id="days" type="application/json">{daylist}</script>'))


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
        msg["click"] = cfg("SITE_URL").rstrip("/") + "/today.html"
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
        try:                                   # 다시 실행하면 후보 요약을 더 채우고 후보 목록도 새로 만듦
            history = used_ids(exclude_day=d)
            _, months, cand = pick(0, history)
            refresh_candidates(cand, history, data["articles"], months)
        except Exception as e:
            log("후보 목록 저장 실패:", e)
        build_site()
        return

    history = used_ids(exclude_day=d)
    arts, months, cand = pick(N_ARTICLES, history)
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
    try:
        refresh_candidates(cand, history, arts, months)
    except Exception as e:
        log("후보 목록 저장 실패:", e)
    build_site()
    log(f"{d}: {len(arts)}편 저장, 사이트 갱신 완료")
    notify(d, arts)


def refresh_candidates(cand, history, today_arts, months):
    """오늘 10편과 지난 논문을 요약 저장소에 넣고, 후보 요약을 더 채운 뒤 candidates.json을 씀"""
    st = store_load()
    hist = {}
    for f in (SITE / "data").glob("*.json"):
        for a in json.loads(f.read_text())["articles"]:
            hist[a["id"]] = a
    changed = []
    for a in today_arts:
        if a.get("ko") and not st.get(a["id"], {}).get("ko"):
            st[a["id"]] = store_entry(a); changed.append(a["id"])
    changed += backfill(cand, st, hist)
    store_save(st, changed)
    write_candidates(cand, history, [a["id"] for a in today_arts], months, st)


if __name__ == "__main__":
    main()
