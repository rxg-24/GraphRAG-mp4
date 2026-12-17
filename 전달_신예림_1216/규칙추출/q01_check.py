# -*- coding: utf-8 -*-
"""
Q01 정답 확인 (평가용 — 추출·적재에는 쓰지 않음)
질문: 병자호란 관련 인물 → 그 인물과 관련된 다른 유산

실행: python q01_check.py "C:\\...\\heritage_raw.json"   (extract_rule.py를 먼저 돌려 rule_인물유산.csv가 있어야 함)
하는 일: ① 원문에 '병자호란'이 나오는 유산 → ② 그 유산과 이어진 인물(rule 결과) → ③ 그 인물의 다른 유산
         그리고 손으로 만든 정답(Q01_정답.csv와 같은 내용)과 비교해 출력한다.
"""
import csv
import sys

from extract_rule import load_heritage

EXPECTED_WAR = {"최진립전적및유품", "경주 최진립 신도비", "경주 최진립 정려비",
                "용산서원", "손종로정충비각", "경주단고사강당"}
EXPECTED_ANSWER = {"최진립": {"육의당", "충의당"}, "손종로": set()}
# 억부(손종로의 노비)도 병자호란 인물이지만 별칭표 21명 밖이라 rule 결과에는 없음 → 여기서는 확인하지 않음


def main(json_path):
    heritage = load_heritage(json_path)
    war = {h["id"]: h["name"] for h in heritage if "병자호란" in h["content"] + h["name"]}
    print("① 병자호란 유산:", sorted(war.values()))
    print("   손정답과 다른 것:", sorted(set(war.values()) ^ EXPECTED_WAR) or "없음")

    rows = list(csv.DictReader(open("rule_인물유산.csv", encoding="utf-8-sig")))
    # 병자호란 유산과 '언급(MENTIONS_PERSON)'으로만 이어진 인물은 병자호란 인물로 보지 않는다.
    # 이유: 경주 최진립 신도비 설명문에 "'태종무열왕릉비'를 포함한 신라 석조미술의 영향"이 있어
    #       무열왕이 언급으로 잡히는데, 이건 비석 양식 비교라 병자호란과 관계없다.
    war_rows = [r for r in rows if r["heritage_id"] in war]
    persons = {r["person_name"] for r in war_rows if r["relation"] != "MENTIONS_PERSON"}
    mention_only = {r["person_name"] for r in war_rows} - persons
    print("② 인물:", sorted(persons))
    if mention_only:
        print("   (언급으로만 이어져서 뺀 인물:", sorted(mention_only), ")")
    extra = persons - set(EXPECTED_ANSWER)
    if extra:
        print("   ⚠ 정답에 없는 인물이 끼었음:", sorted(extra))
    lack = set(EXPECTED_ANSWER) - persons
    if lack:
        print("   ⚠ 정답 인물이 빠졌음:", sorted(lack))

    for p in sorted(persons):
        others = {r["heritage_name"] for r in rows
                  if r["person_name"] == p and r["heritage_id"] not in war}
        exp = EXPECTED_ANSWER.get(p, set())
        # 유산명에 '경주 '가 붙어 있을 수 있어서 포함 여부로 비교
        missing = [e for e in exp if not any(e in o for o in others)]
        wrong = [o for o in others if not any(e in o for e in exp)]
        print(f"③ {p}: {sorted(others)}  / 정답 {sorted(exp)}")
        print(f"   빠진 것 {missing or '없음'} / 정답에 없는 것 {wrong or '없음'}")


if __name__ == "__main__":
    main(sys.argv[1])
