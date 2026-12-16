"""근거 검증 — 스타터 노트북 🔒 4-2와 **같은 기준**.
4-2:  squash = lambda s: re.sub(r"\\s+", "", s or "")
      ok = bool(t.evidence.strip()) and squash(t.evidence) in squash(h["content"])
적재 여부는 starter_ok만으로 정한다. nfkc_ok는 시트 근거문 진단용이며 적재 판단에 쓰지 않는다(기준 완화 금지).
"""
import re
import unicodedata


def starter_squash(s):
    return re.sub(r"\s+", "", s or "")


def starter_ok(evidence, content):
    return bool((evidence or "").strip()) and starter_squash(evidence) in starter_squash(content)


def nfkc_ok(evidence, content):
    """진단 전용: 호환 한자(예: U+F92B) 차이로만 실패하는지 확인"""
    n = lambda s: starter_squash(unicodedata.normalize("NFKC", s or ""))
    return bool((evidence or "").strip()) and n(evidence) in n(content)


def in_text(needle, text):
    """언급어·연도가 근거문에 있는지(공백 무시). 4-2 기준과 같은 squash"""
    return bool((needle or "").strip()) and starter_squash(needle) in starter_squash(text)
