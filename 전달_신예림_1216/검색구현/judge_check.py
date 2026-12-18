# -*- coding: utf-8 -*-
r"""
제출 실행 결과(결과/4조_common.json, 4조_cq.json, 4조_hidden.json)를 기준 답과 대조해 판정 초안을 낸다.
실행 (노트북 폴더에서):  python 전달_신예림_1216\검색구현\judge_check.py
→ 문항마다 [맞음/일부/틀림] 제안과 이유를 출력하고, 노트북 6-2 칸에 붙일 JUDGE를 만든다.
※ 자동 대조는 '답 문장에 기준 이름·숫자가 있나'만 본다. 최종 판정은 답을 읽고 사람이 정한다.

숨은 질문(H01~) 판정 순서 (12/18)
  1) 이 스크립트를 한 번 돌린다 → H 문항은 '확인 필요'로 답 · Cypher · 행 수를 통째로 보여 준다
  2) 노트북 3-1 칸에서 Cypher를 직접 써서 정답(이름 · 숫자)을 확인한다
  3) 아래 HIDDEN_CHECK에 must / must_not을 적고 다시 돌린다 → 맞음 · 일부 · 틀림 제안이 나온다
  4) 출력된 JUDGE를 노트북 6-2 칸에 붙인다 (판정을 못 정한 줄은 주석으로 나오니 그대로 두면 원래 값 유지)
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
# ✏️ 숨은 질문 기준 — 질문을 받고 3-1에서 직접 정답을 확인한 뒤 채운다
#   예: "H01": {"must": ["불국사", "12"], "must_not": ["석굴암"], "rows": 12},
#   정답 근거: 숨은질문_정답.md (12/18, 원본 heritage_raw.json · 최종 적재 파일로 직접 셈)
HIDDEN_CHECK = {
    # H01 대릉원 일원 1km 안 국보·보물 6건 (좌표 없는 국보·보물 26건은 셀 수 없음)
    "H01": {"must": ["첨성대", "손시양", "대성전", "명륜당", "동무", "석빙고"], "rows": 6},
    # H02 1960년대 지정 106건 = 사적 52 · 보물 32 · 국보 20 · 천연기념물 2
    "H02": {"must": ["106", "52", "32", "20", "천연기념물"]},
    # H03 이언적 관련 17건 (그래프 17건 = 설명문에 이름이 나오는 17건)
    "H03": {"must": ["무첨당", "향단", "독락당", "사마방목", "원조오잠", "속대학혹문", "옥산서원",
                     "조각자나무", "송첨종택", "두곡고택", "수졸당 고택", "손소선생분재기", "신도비", "수졸당파"]},
    # H04 박혁거세 관련 유산 중 숭덕전에 있는 것 = 경주 숭덕전 제기 (KEPT_AT 숭덕전)
    "H04": {"must": ["제기"], "must_not": ["오릉", "나정", "금척리", "남산"]},
    # H05 소유 유형: 국가 152 · 개인 75 · 지자체 56 · 사찰 38 · 문중·종중 18 · 향교·서원 7 · 보존회 7 …
    "H05": {"must": ["국가", "152", "개인", "75", "지자체", "56", "사찰", "38", "문중", "18"]},
}
CHECK.update(HIDDEN_CHECK)

# 사전 5회 실행(오준서, 881ba1e)에서 흔들린 문항 — 비고로 붙인다
SHAKY = {
    "Q01": "실행마다 Cypher가 달라짐(사전 enriched 3회 중 정답 1회: 병자호란 유산 제외 누락, WITH…WHERE로 손종로 빠짐)",
    "Q03": "사전 5회 중 4회 정답(틀린 1회는 h.name CONTAINS '왕릉'으로 15건)",
    "C02": "목록은 늘 8건이나 사전 1회는 답 문장에 '9건'이라고 씀",
}
# 판정 이유 메모 — 6-2 칸 주석에 그대로 붙는다 (정재우 0920b56 메모)
MEMO = {
    "Q01": "인물 3명은 맞으나 '다른 유산'에 병자호란 유산(신도비·정려비·용산서원·단고사강당)이 섞임. 억부 → 손종로정충비각도 섞임(12/17 재실행)",
}


def judge(item):
    c = CHECK.get(item["id"])
    ans = item.get("answer", "")
    if "알 수 없습니다" in ans:
        return "모름", "답 생성이 '알 수 없음'"
    if c is None:   # 기준을 아직 안 적은 문항(숨은 질문) — 사람이 읽고 정한다
        return "확인 필요", "기준 없음 — 답 · Cypher를 읽고 3-1에서 직접 확인"
    if item.get("cypher_error"):
        return "틀림", "Cypher 오류: " + item["cypher_error"][:80]
    miss = [w for w in c.get("must", []) if w not in ans]
    # 답이 숫자 없이 목록만 쓸 수 있어, Cypher 행 수나 답의 목록 줄 수(- 로 시작)가 맞으면 숫자 빠짐은 봐줌
    bullets = sum(1 for line in ans.splitlines() if line.strip().startswith("- "))
    if "rows" in c and c["rows"] in (item.get("cypher_rows"), bullets):
        miss = [w for w in miss if w != str(c["rows"])]
    bad = [w for w in c.get("must_not", []) if w in ans]
    if not miss and not bad:
        return "맞음", "기준 말 모두 있음"
    if len(miss) == len(c.get("must", [])):
        return "틀림", f"기준 말이 하나도 없음 {miss}"
    return "일부", f"빠짐 {miss}" + (f" / 섞임 {bad} — 답 문장을 읽고 사람이 확인" if bad else "")


def show_detail(item):
    """숨은 질문처럼 기준이 없는 문항은 판단 재료를 통째로 보여 준다."""
    if item.get("expect"):
        print("   기대(expect):", item["expect"])
    print("   답 전문:")
    for line in item["answer"].splitlines():
        print("     ", line)
    print("   Cypher:")
    for line in (item.get("cypher") or "(없음)").splitlines():
        print("     ", line)
    if item.get("cypher_error"):
        print("   Cypher 오류:", item["cypher_error"])


def main():
    judged = {}
    for tag in ["common", "cq", "hidden"]:
        path = Path("결과") / f"{TEAM}_{tag}.json"
        if not path.exists():
            print("없음:", path)
            continue
        for item in json.loads(path.read_text(encoding="utf-8"))["results"]:
            verdict, why = judge(item)
            judged[item["id"]] = (verdict, why)
            print(f"■ {item['id']} → {verdict} ({why}) | Cypher {item.get('cypher_rows')}행, {item.get('tries')}회차")
            print("   질문:", item["question"])
            if verdict == "확인 필요":
                show_detail(item)
            else:
                print("   답:", item["answer"].replace("\n", " ")[:220])
    print("\n# ✏️ 6-2 칸에 붙일 JUDGE (비고는 주석)")
    print("JUDGE = {")
    for k, (v, why) in judged.items():
        note = MEMO.get(k) or SHAKY.get(k, "")
        if v == "확인 필요":   # 빈 값이 들어가지 않게 주석으로 — 정한 뒤 # 를 지우고 판정을 적는다
            print(f'    # "{k}": "맞음/일부/틀림/모름",   # {why}')
        else:
            print(f'    "{k}": "{v}",   # ' + (note or why))
    print("}")


if __name__ == "__main__":
    main()
