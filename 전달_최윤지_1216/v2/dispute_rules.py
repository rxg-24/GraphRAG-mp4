"""STEP07-H. 원문과 저장 판정만 사용한다. 평가표에는 접근하지 않는다."""
import re
from .cross_dispute import _short, TOMB

DATE = re.compile(
    r"(?:세기|시대|당시|재위|초기|후기).{0,55}?(?:무덤|봉분|묘제).{0,12}?형식은\s*아니다"
    r"|(?:위치|형태|규모|구조|양식).{0,45}?보아.{0,24}?(?:초기|후기|세기|시대|당시).{0,16}?"
    r"(?:만든|조성된|축조된)\s*것으로\s*볼\s*수는\s*없다")
LIST = re.compile(r"(?:무덤|고분)의\s*주인.{0,200}?(?:으로|로)\s*(?:추정하기도|보기도)\s*한다")
ITEM = re.compile(r"(?:[가-힣\d]+\s*번째|제?\d+호)\s*(?:무덤|고분)?[은는]\s*([가-힣]+릉)")

def sentences(h):
    return (s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", h["content"]))

def recover(h, rows, validator):
    if any(r["relation"] == "HAS_DISPUTE" for r in rows):
        return []
    if h.get("mcodeName") != "왕실무덤":
        return []
    for s in sentences(h):
        if DATE.search(s) and re.search("무덤|묘제|봉분", s):
            triple = dict(relation="HAS_DISPUTE", role="연대 불일치", evidence=s,
                          object="무덤 주인", object_kind="Dispute")
            bucket, row = validator.check(h, triple, "rule_date", "step07h")
            if bucket == "accepted":
                return [row]
    return []

def group_links(heritage):
    targets = {}
    for h in heritage:
        if h.get("mcodeName") == "왕실무덤":
            targets.setdefault(_short(h["ccbaMnm1"]), []).append(h)
    for h in heritage:
        if not TOMB.search(h["ccbaMnm1"]):
            continue
        for s in sentences(h):
            if not LIST.search(s):
                continue
            items = ITEM.findall(s)
            if len(set(items)) < 2:
                continue
            for item in items:
                matches = targets.get(item, [])
                if len(matches) != 1 or matches[0]["id"] == h["id"]:
                    continue
                t = matches[0]
                # 목록만으로 귀속 충돌을 단정하지 않는다. 독립적인 귀속 서술이 필요하다.
                claim = re.compile(re.escape(item[:-1]) + r"(?:\([^)]*\))?의\s*(?:무덤|능|묘)이다")
                supported = any(claim.search(line) for line in sentences(t))
                yield dict(target_heritage_id=t["id"], target_name=t["ccbaMnm1"],
                           source_heritage_id=h["id"], source_name=h["ccbaMnm1"],
                           matched_in="ordinal_owner_list", source_kind="대안 견해",
                           alternative=item, evidence=s, target_is_tomb=True,
                           status="후보(사람 확인 필요)" if supported else "보류(대상 귀속문 없음)")
