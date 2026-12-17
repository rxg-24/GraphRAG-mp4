# -*- coding: utf-8 -*-
r"""
제출 실행 결과(결과/4조_common.json, 4조_cq.json)를 기준 답과 대조해 판정 초안을 낸다.
실행 (노트북 폴더에서):  python 전달_신예림_1216\검색구현\judge_check.py
→ 문항마다 [맞음/일부/틀림] 제안과 이유를 출력하고, 노트북 6-2 칸에 붙일 JUDGE를 만든다.
※ 자동 대조는 '답 문장에 기준 이름·숫자가 있나'만 본다. 최종 판정은 답을 읽고 사람이 정한다.
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(errors="replace")

TEAM = "4조"   # 노트북 TEAM과 같게 (12/17 1조 → 4조, main 2f643fc)

# 문항별 기준: 꼭 있어야 할 말(must), 있으면 안 되는 말(must_not)
CHECK = {
    "C01": {"must": ["140"]},
    "C02": {"must": ["8"], "must_not": ["9건"], "rows": 8},
    "C03": {"must": ["12"], "rows": 12},   # 목록만 쓰고 숫자를 안 쓸 수 있어 Cypher 행 수도 봄
    "C04": {"must": ["김유신묘", "재매정", "천관사지", "원원사지", "서악서원", "삼층석탑", "명활성", "선덕여왕릉"]},
    "C05": {"must": ["통일신라", "106"]},
    "Q01": {"must": ["최진립", "손종로", "억부", "육의당", "충의당"],
            "must_not": ["신도비", "정려비", "용산서원", "단고사"]},
    "Q02": {"must": ["8"], "rows": 8},
    "Q03": {"must": ["17", "신라", "통일신라"]},
    "Q04": {"must": ["백률사", "초심지가위", "연유인화문"]},
    "Q05": {"must": ["감산사", "기림사", "분황사", "불국사", "석굴암", "용장사"], "must_not": ["무장사"]},
}
# 사전 5회 실행(오준서, 881ba1e)에서 흔들린 문항 — 비고로 붙인다
SHAKY = {
    "Q01": "실행마다 Cypher가 달라짐(사전 enriched 3회 중 정답 1회: 병자호란 유산 제외 누락, WITH…WHERE로 손종로 빠짐)",
    "Q03": "사전 5회 중 4회 정답(틀린 1회는 h.name CONTAINS '왕릉'으로 15건)",
    "C02": "목록은 늘 8건이나 사전 1회는 답 문장에 '9건'이라고 씀",
}


def judge(item):
    c = CHECK.get(item["id"], {})
    ans = item.get("answer", "")
    if item.get("cypher_error"):
        return "틀림", "Cypher 오류: " + item["cypher_error"][:80]
    if "알 수 없습니다" in ans:
        return "모름", "답 생성이 '알 수 없음'"
    miss = [w for w in c.get("must", []) if w not in ans]
    if "rows" in c and str(item.get("cypher_rows")) == str(c["rows"]):   # 숫자 대신 행 수가 맞으면 숫자 빠짐은 봐줌
        miss = [w for w in miss if w != str(c["rows"])]
    bad = [w for w in c.get("must_not", []) if w in ans]
    if not miss and not bad:
        return "맞음", "기준 말 모두 있음"
    if len(miss) == len(c.get("must", [])):
        return "틀림", f"기준 말이 하나도 없음 {miss}"
    return "일부", f"빠짐 {miss}" + (f" / 섞임 {bad} — 답 문장을 읽고 사람이 확인" if bad else "")


def main():
    judged = {}
    for tag in ["common", "cq"]:
        path = Path("결과") / f"{TEAM}_{tag}.json"
        if not path.exists():
            print("없음:", path)
            continue
        for item in json.loads(path.read_text(encoding="utf-8"))["results"]:
            verdict, why = judge(item)
            judged[item["id"]] = (verdict, why)
            print(f"■ {item['id']} → {verdict} ({why}) | Cypher {item.get('cypher_rows')}행, {item.get('tries')}회차")
            print("   답:", item["answer"].replace("\n", " ")[:220])
    print("\n# ✏️ 6-2 칸에 붙일 JUDGE (비고는 주석)")
    print("JUDGE = {")
    for k, (v, why) in judged.items():
        note = SHAKY.get(k, "")
        print(f'    "{k}": "{v}",   # {why}' + (f" | 비고: {note}" if note else ""))
    print("}")


if __name__ == "__main__":
    main()
