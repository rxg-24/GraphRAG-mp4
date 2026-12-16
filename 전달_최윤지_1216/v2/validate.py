"""LLM 트리플 → 검증 → (적재 후보 accepted / 검토 목록 review / 실패 로그 failed)
1단계는 스타터 4-2와 같은 근거 검사(공백만 제거). 그 뒤 검사는 모두 '더 엄격하게'만 걸러 낸다(완화 없음).
적재는 accepted만. review는 사람이 본 뒤 결정, failed는 버리되 로그로 남긴다.
"""
import re

from .evidence import starter_ok, in_text, starter_squash
from .normalize import PersonNormalizer, normalize_event, person_id, EVENT_ALIASES
from .schema import SCHEMA, REL_SPEC, REVIEW, PERSON_RELS, EVENT_RELS, KIND_OF

PARTICIPATION_CUE = re.compile(SCHEMA["participation_cue"])
DISPUTE_CUE = re.compile(SCHEMA["dispute_strong_cue"])
PATRON_CUE = re.compile(SCHEMA["patron_cue"])
DAMAGE_CUE = re.compile(SCHEMA["physical_damage_cue"])
CAPTURE_CUE = re.compile(SCHEMA["capture_cue"])
REBUILD_CUE = re.compile(SCHEMA["rebuild_cue"])
VALIDATOR_VERSION = "V3.3.2-step07g"
MAKER_CUE = re.compile(r"만들|만든|조성|제작|세웠|세운|지었|지은|창건|건립|중건|새겼|주조")
HANGUL = re.compile(r"[가-힣]")
# V3.1: WRITTEN_BY는 글을 쓴 행위가 근거에 있어야 한다(기록 '되어 있다'·실록 이름만으로는 안 됨)
AUTHOR_CUE = re.compile(r"썼|쓴|쓰고|쓰신|지은|지었|짓고|저술|저작|글씨|편찬|엮|새긴|새겼|적은|적었|필사|작성|그린|그렸")
PARTIAL_AUTHOR_CUE = re.compile(r"발문|서문|제문|제발|題")


def verbatim_mention(mention, evidence):
    """LLM이 mention에 공백을 넣거나 뺀 경우, 근거문 속 원문 표기 그대로를 찾아 돌려준다(공백 차이만 허용).
    근거문 검사(4-2)는 건드리지 않는다. 못 찾으면 원래 값."""
    m = (mention or "").strip()
    if not m or m in (evidence or ""):
        return m
    pat = r"\s*".join(re.escape(c) for c in re.sub(r"\s+", "", m))
    mt = re.search(pat, evidence or "")
    return mt.group(0) if mt else m
PARTICLES = ("은", "는", "이", "가", "을", "를", "의", "에", "와", "과", "도", "로", "께", "이다", "에게", "께서", "과의", "와의",
             "으로", "에서", "이며", "이고", "이라", "라는", "이었",      # V3.2: '○○으로' 등도 낱말 경계
             "등")                                                       # V3.3: '○○등과 함께'의 '등'(나열 끝)
# V3.3: PARTICIPATED_IN 역할이 목록 밖 자유문이면 역할 글자 속 단서로만 목록 값에 맞춘다(근거문이 아니라 LLM이 쓴 역할 글자만 봄).
# 원래 역할은 note에 '원래 역할: …'으로 보존. 순서가 우선순위(예: '의병을 일으켜 공을 세움' → 의병)
PART_ROLE_CUE = [(re.compile(a), b) for a, b in SCHEMA.get("participation_role_cue") or
                 [["순절", "순절"], ["의병|창의", "의병"], ["관군", "관군"], ["싸우|싸움|싸워|전투|참가|참전|출전", "전투"], ["공", "공훈"]]]
# V3.3: 주어 생략 근거 확장 — 문장 경계(마침표 뒤 공백)와, 한 문단 안에서 거슬러 올라갈 최대 문장 수
SENT_END = re.compile(r"(?<=[.!?])\s+")
MAX_BACK_SENTENCES = 3          # 사이 문장이 다른 주어로 시작하면 그 전에 멈춘다
TOPIC = r"(은|는|이|가|께서)"
# V3.3.1: '○○을 봉향·제향·추모하기 위하여 … 창건된'처럼 인물이 기리는 대상으로 적힌 경우 — 세운 주체가 아니다
# V3.3.2: 자동 교정은 원문 의미가 뒷받침될 때만 — 바꾼 관계·역할의 단서가 근거문에 있어야 한다
REL_SUPPORT_CUE = {
    "WRITTEN_BY": AUTHOR_CUE, "BUILT_BY": MAKER_CUE,
    "HONORS": re.compile(r"기리|추모|제향|향사|봉향|배향|모시|위패|제사|기념"),
    "LIVED_IN": re.compile(r"살았|살던|사는|거주|은거|머물|거처|살림"),
    "BURIES": re.compile(r"무덤|능|묘|묻|장사|안장"),
    "RELIC_OF": re.compile(r"유품|쓰던|사용하던|소장|남긴|지니"),
    "MENTIONS_PERSON": re.compile(r"."),
}
PART_ROLE_SUPPORT = {"의병": re.compile(r"의병|창의"), "관군": re.compile(r"관군|군사|부대"),
                     "전투": re.compile(r"싸우|싸움|싸워|전투|참가|참전|출전|격퇴"), "순절": re.compile(r"순절"),
                     "공훈": re.compile(r"공을|공훈|공신|전공")}
# V3.3.2: 근거 확장 구간에 다른 인물의 행위가 끼면 확장하지 않는다(대명사·친족 지칭 주어)
OTHER_SUBJECT_REF = re.compile(r"(그의|그|이들의|그들의)\s*(아들|딸|동생|형|아우|누이|부인|아내|남편|손자|후손|제자|아버지|어머니|조카)")
RESULT_CUE = r"(순국|순절|전사)"
HONOREE_AFTER = re.compile(r"^[^.]{0,30}?(을|를)\s*(봉향|제향|향사|배향|추모|기리|기념|모시)")
# V3.2: 다른 사람의 본명·자·호로 소개된 이름(예: 'X는 본명이 Y로') — 독립 인물로 만들지 않고 별칭 후보로
ALIAS_INTRO = r"(?<![가-힣])(본명|본래 이름|원래 이름|이름|휘|아명|자|호|시호|법명)(은|는|이|가)\s*"
# V3.2: 사건 근거가 '이 유산'에 관한 것인지 — 유산을 가리키는 말
HERITAGE_REF = re.compile(r"이\s?(건물|성|절|사찰|탑|정자|집|서원|서당|사당|비|무덤|능|곳|누각|전각|문)|이곳|"
                          r"건물|사당|사찰|정자|서원|서당|향교|성곽|성문|성벽|전각|누각|당우|불전|법당|가람|본당")


def _get(t, k):
    return (t.get(k) if isinstance(t, dict) else getattr(t, k, "")) or ""


def _as_dict(t):
    if isinstance(t, dict):
        return dict(t)
    return t.model_dump() if hasattr(t, "model_dump") else dict(vars(t))


def boundary(mention, evidence, heritage_name=""):
    """mention이 근거문에서 어떻게 나오는지.
    ok: 앞뒤가 띄어쓰기·문장부호·조사 / attached: 뒤에 다른 글자가 붙음(예: '○○왕릉', '○○대왕신종')
    inside: 앞에 한글이 붙어 다른 낱말의 일부(예: '집대성'의 '대성') — 가장 좋은 경우를 돌려준다"""
    ev, m = evidence or "", (mention or "").strip()
    best = "inside"
    for mt in re.finditer(re.escape(m), ev) if m else []:
        before = ev[mt.start() - 1] if mt.start() > 0 else " "
        if HANGUL.match(before):
            continue
        after = ev[mt.end():]
        if not after or not HANGUL.match(after[0]) or after.startswith(PARTICLES):
            return "ok"
        if m.endswith("왕") and re.match(r"대(인|에|의|부터|까지|이|\s|,|$)", after):
            return "ok"                      # V3.3.1: '○○왕대인 …' — 재위 시대 표기
        glued = m + re.match(r"[가-힣]+", after).group(0)
        if glued in (heritage_name or "").replace(" ", ""):
            return "ok"                      # 유산 자기 이름 속 표기(예: 자기 무덤 이름)
        best = "attached"
    return best


def certainty_from_text(ev):
    if re.search(r"추정|것으로 보|듯하|짐작", ev):
        return "추정"
    if re.search(r"전해|전한다|전하는|전하고", ev):
        return "전함"
    return "확정"


def attribution_from_text(ev):
    if re.search(r"전해|전한다|전하는|전하고", ev):
        return "전승"
    if re.search(r"추정|것으로 보|짐작", ev):
        return "추정"
    return "확정"


def _hname(n):
    return starter_squash(re.sub(r"^(경주|포항|감은사지)\s*", "", n or ""))


class Validator:
    def __init__(self, normalizer=None, heritage_names=None):
        self.norm = normalizer or PersonNormalizer()
        if heritage_names is None:
            from .pipeline import load_heritage
            heritage_names = [h["ccbaMnm1"] for h in load_heritage()]
        self.hnames = {_hname(n) for n in heritage_names if _hname(n)}

    def other_subject(self, evidence, current):
        """BUILT_BY 근거문에 이 유산의 고유 낱말(이름 마지막 낱말)이 없고 다른 유산 이름이 있으면 그 이름"""
        toks = [t for t in re.sub(r"^경주\s*", "", current).split() if len(t) >= 2]
        own = starter_squash(toks[-1]) if toks else ""
        ev = starter_squash(evidence)
        if own and own in ev:
            return ""
        cur = _hname(current)
        hits = [n for n in self.hnames if len(n) >= 3 and n != cur and n in ev]
        return max(hits, key=len) if hits else ""

    def other_heritage_name(self, mention, evidence, current):
        """mention 뒤 글자까지 이어 붙이면 '다른 유산 이름'이 되는지 (예: '○○대왕 신종', '○○왕릉')"""
        m, cur = starter_squash(mention), _hname(current)
        ev = evidence or ""
        for mt in re.finditer(re.escape(mention.strip()), ev):
            window = starter_squash(ev[mt.start():mt.start() + len(mention) + 15])
            for n in self.hnames:
                if n != m and n != cur and n.startswith(m) and window.startswith(n):
                    return n
        return ""

    def known_heritage_mention(self, mention):
        """V3.2: mention 자체가 (한자·괄호를 뺀 뒤) 데이터에 있는 유산 이름이면 그 이름"""
        m = starter_squash(re.sub(r"\([^)]*\)|[\u3400-\u9fff\uf900-\ufaff]", "", mention or ""))
        return m if len(m) >= 3 and m in self.hnames else ""

    @staticmethod
    def only_inside_heritage_name(mention, evidence, hname):
        """V3.2: 근거문 안의 mention이 모두 유산 이름(hname) 속에만 있으면 True — 이름 밖 서술이 있으면 정상 관계 유지"""
        m, ev = mention.strip(), evidence or ""
        for mt in re.finditer(re.escape(m), ev):
            window = starter_squash(ev[mt.start():mt.start() + len(m) + 15])
            if not window.startswith(hname):
                return False
        return True

    def check(self, heritage, triple, source="llm", run_id=""):
        """heritage: raw dict(id, ccbaMnm1, content, mcodeName). 반환 (bucket, row)"""
        t = _as_dict(triple)
        content = heritage.get("content", "")
        rel, ev = _get(t, "relation"), _get(t, "evidence")
        row = {"heritage_id": heritage["id"], "heritage_name": heritage["ccbaMnm1"], "person_name": "",
               "mention": "", "relation": rel, "role": _get(t, "role"), "evidence": ev, "source": source,
               # 내부·추가 검증 속성
               "person_id": "", "object": _get(t, "object"), "object_kind": _get(t, "object_kind"),
               "event": "", "result": _get(t, "result"), "year": _get(t, "year"),
               "certainty": _get(t, "certainty"), "alternative": _get(t, "alternative"), "note": _get(t, "note"),
               "person_mention": _get(t, "person"), "evidence_more": [],
               "alias_kind": "", "evidence_ok": False, "check": "", "run_id": run_id}

        # 1) 스타터 4-2와 같은 근거 검사 — 통과 못 하면 어떤 경우에도 적재하지 않는다
        row["evidence_ok"] = starter_ok(ev, content)
        if not row["evidence_ok"]:
            return "failed", {**row, "check": "evidence_not_in_content(4-2 기준)"}

        # 2) 관계·대상 종류
        if rel == REVIEW:
            return "review", {**row, "mention": row["object"], "check": "needs_review(7개 관계로 표현 곤란)"}
        if rel not in REL_SPEC:
            return "failed", {**row, "check": "unknown_relation"}
        if row["object_kind"] != KIND_OF[rel]:
            return "failed", {**row, "check": f"object_kind_mismatch(기대 {KIND_OF[rel]})"}
        roles = REL_SPEC[rel]["roles"]
        if rel in PERSON_RELS and row["role"] and row["role"] not in roles:
            owners = [k for k in PERSON_RELS if row["role"] in REL_SPEC[k]["roles"]]
            if len(owners) == 1 and REL_SUPPORT_CUE[owners[0]].search(row["evidence"]):
                # V3.3.1: 인물 관계끼리 역할이 다른 관계 하나에만 속하면 관계 이름을 그 관계로 고친다
                # V3.3.2: 단, 바꿀 관계의 단서(예: WRITTEN_BY ← 썼·쓴·글씨)가 근거문에 있을 때만
                row["note"] = (row["note"] + f" | 관계-역할 불일치 교정: {rel}→{owners[0]}(role {row['role']})").strip(" |")
                rel = row["relation"] = owners[0]
                roles = REL_SPEC[rel]["roles"]
        syn = SCHEMA.get("role_synonyms", {}).get(rel, {})
        if row["role"] in syn:
            row["note"] = (row["note"] + f" | role_synonym:{row['role']}→{syn[row['role']]}").strip(" |")
            row["role"] = syn[row["role"]]
        if not row["role"] and rel in SCHEMA.get("default_role", {}):
            row["role"] = SCHEMA["default_role"][rel]
            row["note"] = (row["note"] + " | role_default").strip(" |")
        if rel == "PARTICIPATED_IN" and row["role"] and row["role"] not in roles:
            for cue, val in PART_ROLE_CUE:
                if cue.search(row["role"]) and PART_ROLE_SUPPORT[val].search(row["evidence"]):   # V3.3.2: 근거문도 뒷받침
                    row["note"] = (row["note"] + f" | 원래 역할: {row['role']}").strip(" |")
                    row["role"] = val
                    break
        if row["role"] and row["role"] not in roles:
            return "review", {**row, "check": f"role_not_in_schema({row['role']})"}

        # 3) 연도: 근거문에 없는 연도는 지운다(값을 만들어 내지 않음)
        if row["year"] and not in_text(re.sub(r"\D", "", row["year"]) or row["year"], ev):
            row["note"] = (row["note"] + " | year_removed:" + row["year"]).strip(" |")
            row["year"] = ""
        if not row["certainty"]:
            row["certainty"] = certainty_from_text(ev)

        if rel in PERSON_RELS:
            return self._person(heritage, row)
        if rel == "PARTICIPATED_IN":
            return self._participation(heritage, row)
        if rel in EVENT_RELS:
            return self._event(row, heritage)
        if rel == "HAS_DISPUTE":
            return self._dispute(heritage, row)
        return "failed", {**row, "check": "unhandled"}

    # ── 유산 → 인물 ──
    def _resolve_person(self, mention, row, content):
        mention = verbatim_mention(mention, row["evidence"])
        row["mention"] = mention
        if not in_text(mention, row["evidence"]):
            ext = self.extend_to_subject(row["evidence"], content, mention)
            if not ext:
                return "failed", {**row, "check": "mention_not_in_evidence"}
            if ext != row["evidence"]:
                row["evidence_llm"], row["evidence"] = row["evidence"], ext
                row["note"] = (row["note"] + " | 근거 확장(주어 생략: 이름이 나오는 앞 문장부터 원문 그대로)").strip(" |")
            else:                                # 근거는 그대로, 인물 표기만 근거와 다름(예: 첫 문장 표기) → 대표 이름으로 대조
                row["note"] = (row["note"] + " | 인물 표기를 대표 이름으로 근거와 대조").strip(" |")
            mention = verbatim_mention(mention, ext)
            row["mention"] = mention
            if not in_text(mention, ext):
                name = self.norm.resolve(mention, content).get("person_name") or ""
                if not (name and in_text(name, ext)):
                    return "failed", {**row, "check": "mention_not_in_evidence"}
                row["mention"] = mention = name
        b = boundary(mention, row["evidence"], row["heritage_name"])
        if b == "inside":
            return "failed", {**row, "check": "mention_inside_other_word(낱말 일부)"}
        if b == "attached":
            return "review", {**row, "check": "mention_attached_to_other_name(건물·유물·지명 이름 일부일 수 있음)"}
        other = self.other_heritage_name(mention, row["evidence"], row["heritage_name"])
        if other and self.only_inside_heritage_name(mention, row["evidence"], other):
            pass                                  # V3.2: 모든 관계에서, 유산 이름 밖 서술이 없을 때만 막는다(아래에서 review)
        else:
            other = ""
        other = other or self.known_heritage_mention(mention)
        if other:
            return "review", {**row, "check": f"mention_is_part_of_other_heritage_name({other})"}
        r = self.norm.resolve(mention, content)
        if r["status"] == "generic":            # V3.2: 일반 명칭은 Person 노드로 만들지 않고 NEEDS_REVIEW로 보존
            return "review", {**row, "relation": REVIEW, "person_name": "",
                              "note": (row["note"] + f" | 원래 관계: {row['relation']}").strip(" |"), "check": r["reason"]}
        if r["alias_kind"] == "신규" and re.search(ALIAS_INTRO + re.escape(mention.strip()), row["evidence"]):
            return "review", {**row, "person_name": r["person_name"],
                              "check": "alias_of_other_person(본명·자·호로 소개된 이름 — 별칭 후보)"}
        row["person_name"], row["alias_kind"] = r["person_name"], r["alias_kind"]
        row["person_id"] = person_id(r["person_name"]) if r["person_name"] else ""
        if r["status"] == "reject":
            return "failed", {**row, "check": r["reason"]}
        if r["status"] == "review":
            return "review", {**row, "check": r["reason"]}
        return None, row

    def extend_to_subject(self, evidence, content, mention):
        """V3.3: 근거문에 인물 이름이 없을 때(주어 생략), 같은 문단에서 근거 바로 앞으로 최대 3문장까지 거슬러 올라가
        '이름 + 은/는/이/가'로 시작하는 문장을 찾으면, 그 문장 처음부터 원래 근거 끝까지의 원문 연속 구간을 돌려준다.
        - 원문을 잘라 붙이지 않고 content의 연속 부분 문자열만 돌려준다(4-2 검사를 그대로 통과).
        - 사이 문장이 다른 주어('○○은/는')로 시작하면 멈춘다. 못 찾으면 ''."""
        if not content or not evidence or not mention:
            return ""
        names = {mention.strip()}
        r = self.norm.resolve(mention, content)
        if r.get("person_name"):
            names.add(r["person_name"])
        i = content.find(evidence)
        L = len(evidence)
        if i < 0:
            pat = r"\s*".join(re.escape(c) for c in re.sub(r"\s+", "", evidence))
            mt = re.search(pat, content)
            if not mt:
                return ""
            i, L = mt.start(), mt.end() - mt.start()
        pstart = content.rfind("\n", 0, i) + 1
        starts = [pstart] + [pstart + m.end() for m in SENT_END.finditer(content[pstart:i])]
        starts = [s for s in starts if s <= i]
        cur = max(starts)
        cand = sorted({s for s in starts if s < i}, reverse=True)
        back = 0
        for s in cand:
            if s < cur:
                back += 1
            if back > MAX_BACK_SENTENCES:
                break
            head = content[s:s + 40].lstrip()
            for n in names:
                if re.match(re.escape(n) + r"(\s*[\u3400-\u9fff\uf900-\ufaff]+)?(\s*,?\s*[\d～~\-]+)?" + TOPIC, head):
                    span = content[s:i + L].strip()
                    return span if not self._other_actor(span, names) else ""
            if s < i and re.match(r"[가-힣]{2,}(은|는)\s", head):
                return ""                     # 다른 주어로 시작하는 문장을 넘어가지 않는다
        return ""

    def _other_actor(self, span, names):
        """V3.3.2: 확장 구간(첫 문장 = 이름 문장 제외)에 다른 사람이 주어로 나오거나 대명사·친족 지칭 주어가 있으면 True"""
        parts = SENT_END.split(span, maxsplit=1)
        rest = parts[1] if len(parts) > 1 else ""
        if not rest:
            return False
        if OTHER_SUBJECT_REF.search(rest):
            return True
        for m in self.norm.map:
            if len(m) >= 2 and m not in names and not any(m in n or n in m for n in names):
                if re.search(r"(?<![가-힣])" + re.escape(m) + r"(\s*[\u3400-\u9fff\uf900-\ufaff]+)?" + r"(은|는|이|가|께서)\s", rest):
                    return True
        return False

    def _person(self, h, row):
        bucket, row = self._resolve_person(row["object"], row, h.get("content", ""))
        if bucket:
            return bucket, row
        if not row["role"]:
            return "review", {**row, "check": "role_missing"}
        if row["relation"] == "BUILT_BY" and PATRON_CUE.search(row["evidence"]) and (
                not MAKER_CUE.search(row["evidence"]) or re.search(r"지시|명으로|명을 받", row["evidence"])):
            return "review", {**row, "check": "patron_not_maker(발원·시주·후원·관리·지시 — 만든 주체 근거 없음)"}
        if row["relation"] == "BUILT_BY":
            i = row["evidence"].find(row["mention"])
            after = row["evidence"][i + len(row["mention"]):] if i >= 0 else ""
            if i >= 0 and not re.match(r"\s*(이|가|께서)\s", after) and HONOREE_AFTER.search(after):   # 'A가 B를 기리어 세움'의 A는 막지 않음
                return "review", {**row, "check": "honoree_not_builder(기리는 대상으로 적힌 인물 — 세운 주체 근거 없음)"}
        if row["relation"] == "BUILT_BY" and not MAKER_CUE.search(row["evidence"]):
            return "review", {**row, "check": "no_maker_verb(건립·창건·조성 주체 근거 없음 — 종택·가문 표현 등)"}
        if row["relation"] == "WRITTEN_BY":
            i = row["evidence"].find(row["mention"])
            if i >= 0 and PARTIAL_AUTHOR_CUE.search(row["evidence"][i:i + len(row["mention"]) + 8]):
                return "review", {**row, "check": "partial_authorship(발문·서문 등 일부만 씀 — 저자 여부 사람 판단)"}
            if not AUTHOR_CUE.search(row["evidence"]):
                return "review", {**row, "check": "no_author_verb(쓴 행위 근거 없음 — 기록·실록 언급 등)"}
        if row["relation"] == "BUILT_BY":
            other = self.other_subject(row["evidence"], h["ccbaMnm1"])
            if other:
                return "review", {**row, "check": f"subject_may_be_other_heritage({other})"}
        return "accepted", {**row, "check": "ok"}

    # ── 인물 → 사건 ──
    def _participation(self, h, row):
        pm = verbatim_mention(row["person_mention"], row["evidence"])
        if pm and not in_text(pm, row["evidence"]):          # V3.3: 주어 생략이면 사건 이름 판단 전에 근거를 이름 문장부터로 넓힌다
            ext = self.extend_to_subject(row["evidence"], h.get("content", ""), pm)
            if ext:
                row = {**row, "evidence_llm": row["evidence"], "evidence": ext,
                       "note": (row["note"] + " | 근거 확장(주어 생략: 이름이 나오는 앞 문장부터 원문 그대로)").strip(" |")}
        if not in_text(row["object"], row["evidence"]):
            return "failed", {**row, "check": "event_not_in_evidence"}
        row = canonical_event(row)
        if not row["event"]:
            return "review", {**row, "check": "event_not_in_schema_list(정해진 사건 이름 아님 — 사건 노드를 새로 만들지 않음)"}
        if not row["person_mention"]:
            return "failed", {**row, "check": "participant_missing"}
        bucket, row = self._resolve_person(row["person_mention"], row, h.get("content", ""))
        if bucket:
            return bucket, row
        if not PARTICIPATION_CUE.search(row["evidence"]):
            return "review", {**row, "check": "no_participation_cue(동시 언급일 수 있음)"}
        return "accepted", {**row, "check": "ok", "note": (row["note"] + f" | via_heritage_id={h['id']}").strip(" |")}

    def refers_to_heritage(self, ev, h):
        if HERITAGE_REF.search(ev):
            return True
        if not h:
            return False
        toks = [t for t in re.sub(r"^경주\s*", "", h["ccbaMnm1"]).split() if len(t) >= 2]
        return any(starter_squash(t) in starter_squash(ev) for t in toks)

    # ── 유산 → 사건 ──
    def _event(self, row, h=None):
        ev = row["evidence"]
        if not in_text(row["object"], ev):
            return "failed", {**row, "check": "event_not_in_evidence"}
        row = canonical_event(row)
        if not row["event"]:
            return "review", {**row, "check": "event_not_in_schema_list(정해진 사건 이름 아님 — 사건 노드를 새로 만들지 않음)"}
        # V3.2 C: 인물의 참여 서술만 있고 이 유산을 가리키는 말이 없으면 유산–사건 관계가 아니다
        if PARTICIPATION_CUE.search(ev) and not self.refers_to_heritage(ev, h):
            return "review", {**row, "check": "event_subject_is_person(인물 참여 사실 — Person–Event로 표현)"}
        if row["relation"] == "RELATED_TO_EVENT" and not (self.refers_to_heritage(ev, h) or CAPTURE_CUE.search(ev)):
            return "review", {**row, "check": "event_not_about_heritage(유산 자체의 전투·기록·공훈 근거 없음)"}
        if row["relation"] == "DAMAGED_IN" and not DAMAGE_CUE.search(ev):
            if CAPTURE_CUE.search(ev):
                return "review", {**row, "check": "capture_not_damage(점령·탈환 → RELATED_TO_EVENT 전투)"}
            return "review", {**row, "check": "no_physical_damage_cue"}
        if row["relation"] == "REBUILT_AFTER" and not (REBUILD_CUE.search(ev) and DAMAGE_CUE.search(ev)):
            return "review", {**row, "check": "rebuild_without_damage_link(사건 피해와 중건이 한 구간에 없음)"}
        return "accepted", {**row, "check": "ok"}

    # ── 유산 → 이설 ──
    def _dispute(self, h, row):
        row["certainty"] = attribution_from_text(row["evidence"])     # 이설은 전승·추정·확정(주인 귀속 표현)
        if row["alternative"] and not in_text(row["alternative"], h.get("content", "")):
            return "failed", {**row, "check": "alternative_not_in_content"}
        if not row["role"]:
            return "review", {**row, "check": "dispute_kind_missing"}
        if not DISPUTE_CUE.search(row["evidence"]):
            return "review", {**row, "check": "weak_dispute_cue(주인 미상·추정·지목 내력일 수 있음)"}
        if h.get("mcodeName") != "왕실무덤" and not re.search(r"릉|묘|총|고분|무덤", h.get("ccbaMnm1", "")):
            return "review", {**row, "check": "not_a_tomb"}
        return "accepted", {**row, "check": "ok"}

    def run(self, heritage, triples, source="llm", run_id=""):
        out = {"accepted": [], "review": [], "failed": []}
        for t in triples:
            b, r = self.check(heritage, t, source, run_id)
            out[b].append(r)
        out["accepted"] = drop_redundant_mentions(dedup(out["accepted"]))
        out["accepted"] += derive_damage(out["accepted"], out["review"])
        enrich_result(out["accepted"], heritage.get("content", ""))
        return out


def derive_damage(accepted, review):
    """V3.3: 승인된 REBUILT_AFTER는 검증에서 '사건 피해 + 중건'이 한 근거 구간에 있음을 이미 확인했다.
    같은 (유산, 사건)의 DAMAGED_IN이 승인·검토 어디에도 없으면, 그 같은 원문 근거로 DAMAGED_IN을 하나 만든다.
    source='rule(REBUILT_AFTER 근거)'로 표시하여 LLM 출력과 구분한다(4-2 부분집합 검사는 LLM 출력만 대상)."""
    have = {(r["heritage_id"], r.get("event")) for r in accepted + review if r["relation"] == "DAMAGED_IN"}
    out = []
    for r in accepted:
        if r["relation"] == "REBUILT_AFTER" and (r["heritage_id"], r.get("event")) not in have and DAMAGE_CUE.search(r["evidence"]):
            d = {**r, "relation": "DAMAGED_IN", "role": "피해", "roles": ["피해"], "year": "", "source": "rule(REBUILT_AFTER 근거)",
                 "note": (r.get("note", "") + " | REBUILT_AFTER 근거문에서 피해 사실 분리").strip(" |"), "evidence_more": [], "check": "ok(derived)"}
            d.pop("dup_kind", None)
            out.append(d)
            have.add((r["heritage_id"], r.get("event")))
    return out


def enrich_result(accepted, content):
    """V3.3.2: 승인된 PARTICIPATED_IN에 result가 비어 있으면, 같은 설명문에서 '사건 … 순국/순절/전사한 (그) 인물'처럼
    결과가 그 인물을 직접 꾸미는 원문 구절이 있을 때만 result를 채우고 그 문장을 evidence_more에 원문 그대로 보존한다."""
    sents = [x for x in re.split(r"(?<=[.!?])\s+|\n", content or "") if x.strip()]
    for r in accepted:
        if r["relation"] != "PARTICIPATED_IN" or r.get("result") or not r.get("event") or not r.get("person_name"):
            continue
        al = "|".join(map(re.escape, EVENT_ALIASES.get(r["event"], [r["event"]])))
        pat = re.compile(r"(" + al + r")(?:(?!" + RESULT_CUE + r")[^.!?]){0,40}?"
                         + r"(?P<outcome>순국|순절|전사)(?:한|하신)\s*(?:그\s+)?"
                         + re.escape(r["person_name"]) + r"(?=$|[^가-힣]|(?:은|는|이|가|을|를|의|께서)(?![가-힣]))")
        for snt in sents:
            mt = pat.search(snt)
            if mt:
                r["result"] = mt["outcome"]
                r.setdefault("evidence_more", [])
                if snt.strip() not in r["evidence_more"] and snt.strip() != r["evidence"]:
                    r["evidence_more"].append(snt.strip())
                r["note"] = (r.get("note", "") + f" | 결과 보완: {mt['outcome']}(원문 '{mt.group(0)}')").strip(" |")
                break


def drop_redundant_mentions(rows):
    strong = {(r["heritage_id"], r["person_name"]) for r in rows
              if r["relation"] in PERSON_RELS and r["relation"] != "MENTIONS_PERSON"}
    return [r for r in rows if not (r["relation"] == "MENTIONS_PERSON" and (r["heritage_id"], r["person_name"]) in strong)]


def dedup(rows):
    """V3.2: 같은 (유산, 관계, 대상)은 관계 하나로 합친다 — MERGE 키와 같음.
    - role까지 같으면 단순 중복: 근거만 evidence_more에 원문 그대로 보존
    - role이 다르면 의미가 다른 사실: roles 목록에 모두 남기고(정보 손실 없음), 근거도 보존
    - 대표 role은 처음 것. 연도·결과가 다르면 years·results 목록에 남긴다"""
    seen, out = {}, []
    for r in rows:
        tgt = r["person_name"] if r["relation"] in PERSON_RELS or r["relation"] == "PARTICIPATED_IN" else r["event"] or r["object"]
        key = (r["heritage_id"], r["relation"], tgt, r.get("event", ""))
        r.setdefault("roles", [r["role"]] if r["role"] else [])
        if key in seen:
            prev = seen[key]
            if r["role"] and r["role"] not in prev["roles"]:
                prev["roles"].append(r["role"])
                prev["dup_kind"] = "다른 역할(합침)"
            elif "dup_kind" not in prev:
                prev["dup_kind"] = "단순 중복"
            for k in ("year", "result"):
                if r.get(k) and r[k] != prev.get(k):
                    prev.setdefault(k + "s", [prev[k]] if prev.get(k) else []).append(r[k])
            for part in (r.get("note") or "").split(" | "):       # V3.3: 세부 사건뿐 아니라 모든 메모(공훈 내용 등)를 보존
                if part and part not in (prev.get("note") or ""):
                    prev["note"] = ((prev.get("note") or "") + " | " + part).strip(" |")
            if r["evidence"] != prev["evidence"] and r["evidence"] not in prev["evidence_more"]:
                prev["evidence_more"].append(r["evidence"])      # 근거문은 원문 그대로 하나씩 보존
            continue
        seen[key] = r
        out.append(r)
    return out


def canonical_event(row):
    """V3.2: 사건 이름을 스키마 사건으로. 세부 전투 이름이면 근거에 함께 적힌 상위 전쟁으로 잇고 세부 이름은 note에 남긴다"""
    ev_name = normalize_event(row["object"])
    if ev_name in EVENT_ALIASES:
        return {**row, "event": ev_name}
    for canon, al in EVENT_ALIASES.items():
        if any(a in row["evidence"] for a in al):
            return {**row, "event": canon, "note": (row["note"] + f" | 세부 사건: {row['object']}").strip(" |")}
    return {**row, "event": ""}
