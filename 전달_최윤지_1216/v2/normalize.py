"""인물·사건 이름 정규화 — 신예림 '인물 별칭' 탭(매핑_최신/인물_별칭.csv, 읽기 전용)을 쓴다.
별칭표는 개체 정규화 규칙이며 정답표가 아니다. 프롬프트에는 넣지 않고 추출 뒤 정규화에만 쓴다.
"""
import csv
import json
import re

from . import ROOT, SCHEMA_JSON

ALIAS_CSV = ROOT / "매핑_최신" / "인물_별칭.csv"


def _strip_note(s):
    return re.sub(r"\s*\([^)]*\)", "", s or "").strip()


def load_alias_table(path=ALIAS_CSV):
    """① 별칭표 → persons, ②·②-2 → 인물로 보면 안 되는 표기. 준서 v1.1 persons()/not_person_terms()와 같은 해석"""
    with open(path, encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    start = next(i for i, r in enumerate(rows) if r and r[0] == "대표 이름") + 1
    persons, i = [], start
    for r in rows[start:]:
        if r and r[0].startswith("②"):
            break
        if r and r[0]:
            persons.append({"name": r[0], "ho": _strip_note(r[1]) or None, "posthumous": _strip_note(r[2]) or None,
                            "honorific": _strip_note(r[3]) or None,
                            "aliases": [_strip_note(a) for a in (r[4] or "").split(",") if _strip_note(a)]})
    banned, homonyms, on = [], [], False
    for r in rows:
        if r and r[0].startswith(("②", "③")):
            on = r[0].startswith("②")
            continue
        if on and r and r[0] and r[0] != "표기" and not r[0].startswith(("표기가", "·")):
            if len(r) > 9 and "구분" in r[9]:          # '추출할 때 구분' = 다른 실제 인물(동명이인 주의) → 버리지 않음
                homonyms.append(r[0].strip())
                continue
            for t in re.split(r"\s*/\s*|·", re.sub(r"\(.*?\)", "", r[0])):
                t = t.strip()
                if t and not t.startswith("("):
                    banned.append(t)
    return persons, banned, homonyms


class PersonNormalizer:
    """mention(원문 표기) → 대표 이름. 별칭 종류에 따라 '같은 문서에 대표 이름 필요' 여부를 돌려준다."""

    def __init__(self, persons=None, banned=None, homonyms=None):
        if persons is None:
            persons, banned, homonyms = load_alias_table()
        self.homonyms = set(homonyms or [])
        self.persons = persons
        self.banned = set(banned or [])
        self.names = {p["name"] for p in persons}
        self.map = {}                    # 표기 → (대표 이름, 종류)
        for p in persons:
            self.map[p["name"]] = (p["name"], "대표")
            for a in p["aliases"]:
                self.map.setdefault(a, (p["name"], "별칭"))
            if p["honorific"]:
                self.map.setdefault(p["honorific"], (p["name"], "존칭"))
            if p["ho"]:
                self.map.setdefault(p["ho"], (p["name"], "호"))
            if p["posthumous"]:
                self.map.setdefault(p["posthumous"], (p["name"], "시호"))

    def resolve(self, mention, content=""):
        """반환: dict(person_name, alias_kind, status, reason)
        status: ok | review | reject"""
        m = re.sub(r"\s+", " ", (mention or "").strip())
        if not m:
            return {"person_name": "", "alias_kind": "", "status": "reject", "reason": "mention_empty"}
        if m in self.banned:
            return {"person_name": "", "alias_kind": "", "status": "reject", "reason": "banned_term(인물 별칭 탭 ②)"}
        hit = self.map.get(m)
        if hit is None:
            # '문원공 회재 이언적'처럼 덩어리로 나온 경우: 대표 이름이 들어 있으면 그 인물
            # V3.2: 대표 이름이 '낱말 하나'로 들어 있을 때만 덩어리(앞뒤에 한글이 붙으면 유산·지명 이름일 수 있음: ○○왕릉)
            inside = [n for n in self.names if re.search(r"(?<![가-힣])" + re.escape(n) + r"(?![가-힣])", m)]
            if len(inside) == 1:
                return {"person_name": inside[0], "alias_kind": "덩어리", "status": "ok", "reason": ""}
            glued = [n for n in self.names if n in m]
            for n in glued:                       # '○○장군'·'○○선생'처럼 직함만 붙은 경우는 그 인물
                mt = re.search(re.escape(n) + r"([가-힣]*)", m)
                if mt and re.fullmatch(TITLES.rstrip("$"), mt.group(1)) and len(glued) == 1:
                    return {"person_name": n, "alias_kind": "덩어리", "status": "ok", "reason": ""}
            if glued:
                return {"person_name": "", "alias_kind": "", "status": "review",
                        "reason": f"name_glued_in_other_word({glued[0]}가 다른 낱말에 붙음 — 유산·지명 이름일 수 있음)"}
            clean = clean_new_name(m)
            if HERITAGE_SUFFIX.search(clean):
                return {"person_name": "", "alias_kind": "", "status": "review",
                        "reason": "mention_is_heritage_name(유산·건물·무덤 이름 형태 — 접미어를 떼어 인물로 만들지 않음)"}
            if clean in GENERIC_PERSON or not clean:
                return {"person_name": "", "alias_kind": "", "status": "generic",
                        "reason": f"generic_person({clean or m} — 식별되지 않은 일반 명칭)"}
            hit2 = self.map.get(clean)
            if hit2:
                return self.resolve(clean, content)
            return {"person_name": clean, "alias_kind": "신규", "status": "ok",
                    "reason": "별칭표에 없는 인물(원문 표기는 mention에 그대로)"}
        name, kind = hit
        needs_canonical = kind in ("호", "시호") or (kind == "별칭" and len(m) <= 2)
        if needs_canonical and name not in (content or ""):
            return {"person_name": name, "alias_kind": kind, "status": "review",
                    "reason": f"{kind}만 있고 같은 설명문에 대표 이름 '{name}'이 없음"}
        return {"person_name": name, "alias_kind": kind, "status": "ok", "reason": ""}


TITLES = r"(선생|장군|대통령|대사|선사|법사|국사|부윤|생원|진사|공주님)$"
# V3.2: 사람 이름 끝에는 거의 오지 않는 유산·장소 접미어(한 글자 접미어 '사·정·당·전' 등은 이름과 겹쳐 쓰지 않음)
HERITAGE_SUFFIX = re.compile(r"(왕릉|고분|무덤|사지|사터|절터|서원|서당|향교|사당|종택|고택|가옥|신종|석탑|삼층탑|신도비|정려비|비각|산성|읍성|궁지|궁터|릉)$")
# V3.2: 식별되지 않은 일반 명칭(친족·지위·집단). 이름이 함께 있으면(예: '동생 ○○') 마지막 낱말이 이름이라 걸리지 않는다
GENERIC_PERSON = {"동생", "동생들", "아우", "형", "형님", "누이", "아들", "아들들", "딸", "손자", "증손", "후손", "자손", "조카",
                  "아버지", "어머니", "부모", "부인", "아내", "남편", "조부", "조상", "선조들", "형제", "삼형제", "자매", "일가", "가문",
                  "왕", "임금", "국왕", "대왕", "여왕", "왕비", "왕자", "공주", "장군", "선생", "스님", "승려", "대사", "부윤", "현감",
                  "유생", "선비", "제자", "문인", "후학", "주민", "백성", "사람", "사람들", "관리", "의병", "의병장", "왜군", "일본인"}
QUANTIFIER = re.compile(r"^(한|두|세|네|다섯|여러|모든|그|그의|이|그들의)\s+")


def clean_new_name(m):
    """별칭표에 없는 인물의 대표 이름: 한자·괄호·직함을 떼고, 호+이름이면 마지막 낱말(이름)만.
    원문 표기는 mention에 그대로 남는다."""
    n = re.sub(r"\([^)]*\)", "", m)
    n = re.sub(r"[\u3400-\u9fff\uf900-\ufaff]+", "", n)
    n = re.sub(r"[^가-힣\s]", " ", n)          # V3.1: 생몰년·쉼표 등 괄호 없이 붙은 부가 표기 제거
    n = re.sub(r"\s+", " ", n).strip()
    n = QUANTIFIER.sub("", n)
    if n in GENERIC_PERSON:                    # '선생'·'장군' 단독은 직함 제거로 빈 문자열이 되지 않게 그대로 둔다
        return n
    n = re.sub(r"\s*" + TITLES, "", n).strip()
    parts = n.split(" ")
    return parts[-1] if len(parts) > 1 else n


def person_id(name):
    return "mp:" + name


_schema = json.loads(SCHEMA_JSON.read_text(encoding="utf-8"))
EVENT_ALIASES = _schema["event_aliases"]


def normalize_event(name):
    n = re.sub(r"\s+", "", name or "")
    for canon, al in EVENT_ALIASES.items():
        if n in al:
            return canon
    return n
