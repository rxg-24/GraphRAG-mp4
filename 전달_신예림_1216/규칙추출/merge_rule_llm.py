# -*- coding: utf-8 -*-
"""
rule 결과 + LLM 결과 합치기 → 적재용 파일 하나

실행 (규칙추출 폴더에서):
  python merge_rule_llm.py ..\\..\\_data\\heritage_raw.json rule_v2_인물유산.csv llm_인물유산.csv
  → 병합_인물유산.csv : 적재용. 칸은 두 파일과 같은 8칸, source는 rule / llm / rule+llm
  → 병합_검토.csv     : 사람이 봐야 할 행(충돌, 근거 고침·탈락, rule이 일부러 뺀 쌍 등)

두 파일 모두 칸이 같아야 한다:
  heritage_id / heritage_name / person_name / mention / relation / role / evidence / source

합치는 기준 (왜 이렇게 했나)
  1. 별칭표 21명은 rule이 기준.
     rule은 정답셋(21명, 138행)으로 검증했기 때문(v2 쌍 F1 0.993).
     - 두 쪽 relation이 같음      → 한 줄로 합치고 source = rule+llm
     - 두 쪽 relation이 다름      → rule을 남기고, LLM 판단은 검토 파일로
     - LLM에만 있음               → 넣는다(source = llm). 단 rule이 일부러 뺀 쌍
                                    (연호 단독·다른 유산 이름 등, rule_v2_제외로그.csv)이면
                                    넣지 않고 검토 파일로 보낸다. 사람이 보고 정한다.
                                    넣기로 정한 쌍은 병합_넣을쌍.csv에 적고 다시 돌리면 들어간다.
     - relation 충돌인데 LLM이 맞는 쌍(예: 천관사지 김유신 BUILT_BY)도 병합_넣을쌍.csv에 적으면 LLM 판단을 쓴다.
  2. 21명 밖 인물은 rule이 찾지 않으므로 LLM 결과를 그대로 쓴다(source = llm).
  3. LLM의 근거 문장(evidence)은 원문과 대조한다(팀 스타터와 같은 방식: 공백만 빼고 글자 그대로).
     - 통과                          → 그대로
     - 호환 한자만 달라서 떨어짐      → 원문 글자로 되돌려 넣는다(예: 狼 U+F92B)
     - 원문에 없음                    → 넣지 않고 검토 파일로
  4. LLM 인물 이름이 별칭이면 대표 이름으로 바꾼다(김춘추 → 무열왕). 원래 표기는 mention에 남긴다.
"""
import csv
import os
import sys
import unicodedata

from extract_rule import load_heritage
from rule_config import PERSONS

sys.stdout.reconfigure(errors="replace")

COLUMNS = ["heritage_id", "heritage_name", "person_name", "mention",
           "relation", "role", "evidence", "source"]

# role 이름 맞추기 (LLM 쪽 이름 → ③표 이름)
# 띄어쓰기 차이만 넣어 둠. C04와 다른 이름(살던 집↔거주 등)은 팀이 정하면 여기에 추가.
ROLE_MAP = {
    "무덤 주인": "무덤주인",
    "창건발원": "창건 발원",
    "창건건의": "창건 건의",
}

EXCLUDE_LOG = "rule_v2_제외로그.csv"   # rule이 일부러 뺀 표기 목록 (같은 폴더)
FORCE_FILE = "병합_넣을쌍.csv"         # 검토 후 넣기로 정한 쌍 (칸: heritage_id, person_name). 없으면 건너뜀


# ─────────────────────────────────────────────
# 1. 파일 읽기·쓰기
# ─────────────────────────────────────────────
def read_rows(path):
    """CSV를 읽고, 8칸이 다 있는지 확인한다."""
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    if rows:
        missing = [c for c in COLUMNS if c not in rows[0]]
        if missing:
            sys.exit(f"[오류] {path}에 없는 칸: {missing}")
    return rows


def save_csv(path, rows, columns):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


# ─────────────────────────────────────────────
# 2. 인물 이름·role 맞추기
# ─────────────────────────────────────────────
def build_alias_map():
    """별칭 → 대표 이름 사전. 띄어쓰기는 빼고 비교한다('태종 무열왕' = '태종무열왕')."""
    alias = {}
    for rep, d in PERSONS.items():
        for kind in ("main", "strong", "weak"):
            for a in d.get(kind, []):
                alias[a.replace(" ", "")] = rep
    return alias


def normalize_person(name, alias):
    """LLM 인물 이름을 대표 이름으로 바꾼다.
    ① 별칭과 똑같으면 그 인물
    ② '문원공 회재 이언적'처럼 덩어리 안에 대표 이름이 하나만 들어 있으면 그 인물 (시트 전달사항 2)
    ③ 아니면 그대로 둔다 (21명 밖 인물)"""
    key = name.replace(" ", "")
    if key in alias:
        return alias[key]
    found = {rep for rep, d in PERSONS.items() if any(m in key for m in d["main"])}
    if len(found) == 1:
        return found.pop()
    return name.strip()


def normalize_role(role):
    role = role.strip()
    return ROLE_MAP.get(role, role)


# ─────────────────────────────────────────────
# 3. 근거 문장 대조
# ─────────────────────────────────────────────
def strip_spaces_with_index(text):
    """공백을 뺀 글자 목록과, 각 글자가 원문 몇 번째 글자인지 함께 돌려준다."""
    chars, idx = [], []
    for i, ch in enumerate(text):
        if not ch.isspace():
            chars.append(ch)
            idx.append(i)
    return chars, idx


def check_evidence(evidence, content):
    """근거 문장을 원문과 대조한다.
    돌려주는 값: (상태, 넣을 근거)
      'PASS'      : 공백만 빼고 글자 그대로 원문에 있음 (팀 스타터 기준 통과)
      'FIXED'     : 호환 한자 때문에만 달라서, 원문 글자로 되돌림
      'FAIL'      : 원문에 없음"""
    ev = "".join(evidence.split())
    body = "".join(content.split())
    if ev and ev in body:
        return "PASS", evidence

    # NFKC 정규화(호환 한자 → 표준 한자)를 양쪽에 하고 다시 찾는다.
    # 찾으면 원문에서 같은 구간을 잘라 근거로 쓴다 → 스타터 기준으로도 통과하게 됨
    chars, idx = strip_spaces_with_index(content)
    norm, owner = [], []          # 정규화한 글자, 그 글자가 나온 chars 위치
    for k, ch in enumerate(chars):
        for n in unicodedata.normalize("NFKC", ch):
            norm.append(n)
            owner.append(k)
    norm_body = "".join(norm)
    norm_ev = "".join(unicodedata.normalize("NFKC", ev).split())
    pos = norm_body.find(norm_ev) if norm_ev else -1
    if pos < 0:
        return "FAIL", evidence
    start = idx[owner[pos]]
    end = idx[owner[pos + len(norm_ev) - 1]]
    return "FIXED", content[start:end + 1]


# ─────────────────────────────────────────────
# 4. rule이 일부러 뺀 쌍 찾기 (제외로그)
# ─────────────────────────────────────────────
def load_excluded_pairs(path, alias):
    """제외로그의 '지운 표기'에 들어 있는 인물 이름으로 (유산id, 인물) 쌍을 만든다.
    예) 부산성 '문무왕 3년' → (부산성 id, 문무왕), 이유 '연호 단독 표기'"""
    pairs = {}
    if not os.path.exists(path):
        print(f"(참고) {path}가 없어서 '일부러 뺀 쌍' 확인은 건너뜀")
        return pairs
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        text = r["지운 표기"].replace(" ", "")
        for a, rep in alias.items():
            if a in text:
                pairs[(r["heritage_id"], rep)] = r["이유"]
    return pairs


def load_force_pairs(path):
    """검토 후 '넣음'으로 정한 (유산id, 인물) 쌍. 파일이 없으면 빈 집합."""
    if not os.path.exists(path):
        return set()
    return {(r["heritage_id"].strip(), r["person_name"].strip())
            for r in csv.DictReader(open(path, encoding="utf-8-sig"))}


# ─────────────────────────────────────────────
# 5. LLM 결과 정리 (이름·role 맞추기, 근거 대조, 같은 쌍 여러 줄 정리)
# ─────────────────────────────────────────────
def clean_llm(llm_rows, contents, alias, review):
    """LLM 행을 정리해 {(유산id, 인물): 행} 으로 돌려준다."""
    out = {}
    for r in llm_rows:
        r = dict(r)
        original = r["person_name"]
        r["person_name"] = normalize_person(original, alias)
        if not r["mention"].strip():
            r["mention"] = original          # 원래 표기를 언급호칭으로 남김
        r["role"] = normalize_role(r["role"])
        r["source"] = "llm"

        status, ev = check_evidence(r["evidence"], contents.get(r["heritage_id"], ""))
        if status == "FAIL":
            review.append(make_review(r, None, r, "근거 탈락", "뺌",
                                      "근거 문장이 원문에 없음(LLM이 바꿔 쓴 듯)"))
            continue
        if status == "FIXED":
            r["evidence"] = ev
            review.append(make_review(r, None, r, "근거 고침", "넣음",
                                      "호환 한자만 달라서 원문 글자로 되돌림"))

        key = (r["heritage_id"], r["person_name"])
        if key in out:
            # 같은 쌍이 여러 줄이면 언급(MENTIONS_PERSON)보다 구체적인 관계를 남긴다
            keep, drop = (r, out[key]) if out[key]["relation"] == "MENTIONS_PERSON" else (out[key], r)
            out[key] = keep
            review.append(make_review(drop, None, drop, "LLM 중복", "뺌",
                                      f"같은 쌍에 {keep['relation']}을 남김"))
        else:
            out[key] = r
    return out


# ─────────────────────────────────────────────
# 6. 합치기
# ─────────────────────────────────────────────
def make_review(base, rule_row, llm_row, kind, action, reason):
    return {
        "heritage_id": base["heritage_id"], "heritage_name": base["heritage_name"],
        "person_name": base["person_name"], "구분": kind,
        "rule_relation": rule_row["relation"] if rule_row else "",
        "rule_role": rule_row["role"] if rule_row else "",
        "llm_relation": llm_row["relation"] if llm_row else "",
        "llm_role": llm_row["role"] if llm_row else "",
        "처리": action, "이유": reason,
        "llm_evidence": llm_row["evidence"] if llm_row else "",
    }


def merge(rule_rows, llm, excluded, forced, review):
    merged = []
    rule_keys = set()
    for r in rule_rows:                                   # ① rule 행은 모두 남긴다
        key = (r["heritage_id"], r["person_name"])
        rule_keys.add(key)
        row = dict(r)
        l = llm.get(key)
        if l is None:
            row["source"] = "rule"
        elif l["relation"] == r["relation"]:
            row["source"] = "rule+llm"
            if l["role"] != r["role"]:
                review.append(make_review(r, r, l, "role 다름", "rule 남김",
                                          "relation은 같고 role 이름만 다름"))
        elif key in forced:
            row = dict(l)                                 # 사람이 LLM 쪽으로 정한 쌍
            review.append(make_review(r, r, l, "넣을쌍으로 LLM 채택", "LLM 남김",
                                      f"{FORCE_FILE}에 있어서 LLM 판단을 씀"))
        else:
            row["source"] = "rule"
            review.append(make_review(r, r, l, "relation 충돌", "rule 남김",
                                      "21명은 rule 기준. LLM이 맞으면 병합_넣을쌍.csv에 적고 다시 실행"))
        merged.append(row)

    for key, l in llm.items():                            # ② LLM에만 있는 행
        if key in rule_keys:
            continue
        in_21 = l["person_name"] in PERSONS
        if in_21 and key in excluded and key not in forced:
            review.append(make_review(l, None, l, "rule이 뺀 쌍", "뺌",
                                      f"rule 제외 이유: {excluded[key]}. "
                                      "왕이 직접 한 일이면(예: 황룡사지) 넣기"))
            continue
        merged.append(l)
        if key in forced:
            review.append(make_review(l, None, l, "넣을쌍으로 넣음", "넣음",
                                      f"{FORCE_FILE}에 있어서 넣음"))
        elif in_21:
            review.append(make_review(l, None, l, "LLM에만 있음(21명)", "넣음",
                                      "rule이 놓친 쌍인지, LLM 오탐인지 확인"))
    return merged


# ─────────────────────────────────────────────
# 7. 실행
# ─────────────────────────────────────────────
def main(json_path, rule_path, llm_path):
    # 근거는 설명문(content)에서만 찾는다. 유산 이름은 넣지 않음(팀 스타터 4-2와 같게, 12/16 윤지님 지적)
    contents = {h["id"]: h["content"] for h in load_heritage(json_path)}
    alias = build_alias_map()
    rule_rows = read_rows(rule_path)
    llm_rows = read_rows(llm_path)
    excluded = load_excluded_pairs(EXCLUDE_LOG, alias)
    forced = load_force_pairs(FORCE_FILE)

    review = []
    llm = clean_llm(llm_rows, contents, alias, review)
    merged = merge(rule_rows, llm, excluded, forced, review)
    merged.sort(key=lambda r: (r["heritage_id"], r["person_name"]))

    save_csv("병합_인물유산.csv", merged, COLUMNS)
    save_csv("병합_검토.csv", review,
             ["heritage_id", "heritage_name", "person_name", "구분", "rule_relation", "rule_role",
              "llm_relation", "llm_role", "처리", "이유", "llm_evidence"])

    # 요약 출력
    from collections import Counter
    print(f"rule {len(rule_rows)}행 + LLM {len(llm_rows)}행 → 병합 {len(merged)}행")
    print("  source별:", dict(Counter(r["source"] for r in merged)))
    print("  relation별:", dict(Counter(r["relation"] for r in merged)))
    print(f"검토할 행 {len(review)}개:", dict(Counter(r["구분"] for r in review)))
    print("→ 병합_인물유산.csv, 병합_검토.csv 저장")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("실행: python merge_rule_llm.py <heritage_raw.json> <rule 결과.csv> <LLM 결과.csv>")
    main(*sys.argv[1:])
