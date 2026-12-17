# -*- coding: utf-8 -*-
"""
최종 적재본 만들기 (유산–인물 관계)

실행 (규칙추출 폴더에서, merge_rule_llm.py를 먼저 돌려 병합_인물유산.csv가 있어야 함):
  python make_final.py ..\\..\\_data\\heritage_raw.json 병합_인물유산.csv ..\\..\\전달_최윤지_1216\\02_통합\\heritage_person_relations.csv
  → 최종_인물유산.csv  : 적재용 (8칸)
  → 최종_변경로그.csv  : 이 스크립트가 role을 바꾼 행과 확인이 필요한 행

어떻게 합치나 (12/16 팀 합의안)
  - 별칭표 21명: 병합 스크립트 결과(rule 기준 + 병합_넣을쌍.csv)를 쓴다. 정답셋과 같은 기준이라서.
  - 21명 밖 인물: 윤지님 통합 결과(원문 대조 검토 끝난 것)를 그대로 쓴다.
  - 21명 중 윤지님이 원문 대조로 고친 판단을 쓰기로 한 쌍은 최종_윤지채택.csv에 적는다
    (칸: heritage_id, person_name). 그 쌍은 윤지님 통합 결과의 행을 쓴다. 예) 천관사지–김유신 BUILT_BY
  - 관계를 언급으로 낮추기로 한 쌍은 최종_언급으로.csv에 적는다 (칸: heritage_id, person_name, 이유).
    예) 종덕재정당–조계룡: 묘소 보호용 재사라 무덤 자체가 아님 (STEP09-B 판단 채택)
  - 두 결과 모두 놓친 관계는 최종_추가.csv에 적는다 (칸: 8칸 + 이유). 근거 문장을 원문과 대조한 뒤 넣는다.
    예) 손종로정충비각–억부 HONORS: 비문이 손종로와 노비 억부의 충절을 함께 기림 (12/17 옥석현 확인)
  - role 이름은 시트 ③ 표에 맞춘다(아래 fix_role). 바꾼 행은 모두 로그에 남긴다.
"""
import csv
import json
import os
import re
import sys

from merge_rule_llm import COLUMNS, build_alias_map, check_evidence, normalize_person
from rule_config import PERSONS

sys.stdout.reconfigure(errors="replace")

SHRINE_NAME = re.compile(r"(서원|서당|사당|부조묘|사우|사\(祠\))")   # 위패를 모시는 곳 → 제향
STELE_NAME = re.compile(r"비(각|부)?$|비\s|정려|묘비|신도비")            # 비석 → 기념
CHECK_ROLES = {("BURIES", "무덤 부속")}                                  # ③ 표에 없는 조합 → 확인 요청
ADOPT_FILE = "최종_윤지채택.csv"   # 21명 중 윤지님 통합 결과를 쓸 쌍 (없으면 건너뜀)
MENTION_FILE = "최종_언급으로.csv"  # MENTIONS_PERSON(언급)으로 낮출 쌍 (없으면 건너뜀)
ADD_FILE = "최종_추가.csv"         # 두 결과 모두 놓쳐서 직접 넣는 행 (없으면 건너뜀)


def read(path):
    return list(csv.DictReader(open(path, encoding="utf-8-sig")))


def fix_role(r):
    """③ 표에 맞게 role을 고친다. (바꾼 role, 이유)를 돌려준다. 안 바꾸면 (None, None)."""
    rel, role, name = r["relation"], r["role"], r["heritage_name"]
    if rel == "MENTIONS_PERSON" and role != "언급":
        return "언급", "③ 표: MENTIONS_PERSON의 role은 '언급'"
    if rel == "HONORS" and role == "추모" and SHRINE_NAME.search(name):
        return "제향", "③ 표: 서원·사당·부조묘는 제향 (추모는 신종 같은 물건)"
    if rel == "HONORS" and role == "추모" and STELE_NAME.search(name):
        return "기념", "③ 표: ○○비·정려비는 기념"
    return None, None


def main(json_path, merged_path, yunji_path):
    raw = {str(d["id"]): d.get("content") or "" for d in json.load(open(json_path, encoding="utf-8"))}
    alias = build_alias_map()
    log = []

    adopt = set()
    if os.path.exists(ADOPT_FILE):
        adopt = {(r["heritage_id"].strip(), r["person_name"].strip()) for r in read(ADOPT_FILE)}

    # 1. 21명: 병합 결과에서 (윤지채택 쌍은 2에서 윤지님 행으로 채움)
    part21 = [dict(r) for r in read(merged_path)
              if r["person_name"] in PERSONS and (r["heritage_id"], r["person_name"]) not in adopt]

    # 2. 21명 밖 + 윤지채택 쌍: 윤지님 통합 결과에서
    rest = []
    for r in read(yunji_path):
        r = dict(r)
        r["person_name"] = normalize_person(r["person_name"], alias)
        key = (r["heritage_id"], r["person_name"])
        if r["person_name"] in PERSONS:
            if key not in adopt:
                continue
            log.append({**r, "바꾼 것": "윤지님 판단 채택",
                        "이유": f"{ADOPT_FILE}: 원문 대조로 고친 판단(규칙은 놓침)"})
            r["source"] = "llm"          # 규칙은 놓쳤고 LLM + 윤지님 원문 대조로 정한 판단
            part21.append(r)
            continue
        status, ev = check_evidence(r["evidence"], raw.get(r["heritage_id"], ""))
        if status == "FAIL":
            log.append({**r, "바꾼 것": "뺌", "이유": "근거 문장이 원문에 없음"})
            continue
        r["evidence"] = ev
        rest.append(r)

    final = part21 + rest

    # 2-1. 두 결과 모두 놓친 행 추가 (근거가 원문에 없으면 넣지 않음)
    if os.path.exists(ADD_FILE):
        have = {(r["heritage_id"], r["person_name"], r["relation"]) for r in final}
        for x in read(ADD_FILE):
            x = {k: v.strip() for k, v in x.items()}
            status, ev = check_evidence(x["evidence"], raw.get(x["heritage_id"], ""))
            if status == "FAIL":
                log.append({**x, "바꾼 것": "넣지 않음", "이유": f"{ADD_FILE}: 근거 문장이 원문에 없음"})
                continue
            if (x["heritage_id"], x["person_name"], x["relation"]) in have:
                continue                      # 이미 있으면 그대로 둠
            x["evidence"] = ev
            log.append({**x, "바꾼 것": "추가", "이유": f"{ADD_FILE}: {x['이유']}"})
            final.append(x)

    # 3. 언급으로 낮출 쌍 → MENTIONS_PERSON 언급
    if os.path.exists(MENTION_FILE):
        lower = {(x["heritage_id"].strip(), x["person_name"].strip()): x["이유"] for x in read(MENTION_FILE)}
        for r in final:
            why = lower.get((r["heritage_id"], r["person_name"]))
            if why and r["relation"] != "MENTIONS_PERSON":
                log.append({**r, "바꾼 것": f"{r['relation']} {r['role']} → MENTIONS_PERSON 언급",
                            "이유": f"{MENTION_FILE}: {why}"})
                r["relation"], r["role"] = "MENTIONS_PERSON", "언급"

    # 4. role 맞추기 + 확인 필요 표시
    for r in final:
        new, why = fix_role(r)
        if new:
            log.append({**r, "바꾼 것": f"role {r['role']} → {new}", "이유": why})
            r["role"] = new
        if (r["relation"], r["role"]) in CHECK_ROLES:
            log.append({**r, "바꾼 것": "(그대로)", "이유": "③ 표에 없는 조합 — 담당자 확인 필요"})

    final.sort(key=lambda r: (r["heritage_id"], r["person_name"], r["relation"]))
    with open("최종_인물유산.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(final)
    with open("최종_변경로그.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["heritage_id", "heritage_name", "person_name", "relation",
                                          "role", "바꾼 것", "이유", "evidence"], extrasaction="ignore")
        w.writeheader()
        w.writerows(log)

    # 5. 확인 출력
    from collections import Counter
    pairs = Counter((r["heritage_id"], r["person_name"]) for r in final)
    bad = [r for r in final
           if "".join(r["evidence"].split()) not in "".join(raw[r["heritage_id"]].split())]
    print(f"21명 {len(part21)}행 + 21명 밖 {len(rest)}행 = 최종 {len(final)}행")
    print(f"  인물 {len({r['person_name'] for r in final})}명, 유산 {len(pairs and {k[0] for k in pairs})}건")
    print("  relation별:", dict(Counter(r["relation"] for r in final)))
    print("  source별:", dict(Counter(r["source"] for r in final)))
    print(f"  한 쌍에 관계 2개: {[k for k, v in pairs.items() if v > 1]}")
    print(f"  근거 불일치(스타터 방식): {len(bad)}")
    print(f"변경로그 {len(log)}행:", dict(Counter(x['이유'][:20] for x in log)))
    print("→ 최종_인물유산.csv, 최종_변경로그.csv 저장")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("실행: python make_final.py <heritage_raw.json> <병합_인물유산.csv> <윤지님 통합 heritage_person_relations.csv>")
    main(*sys.argv[1:])
