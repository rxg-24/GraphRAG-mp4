# -*- coding: utf-8 -*-
"""
'태어난 곳' 판별용: 원문 358건에서 탄생 관련 문장을 모두 찾는다.
실행: python find_birth.py "heritage_raw.json 경로"
→ 화면 출력 + rule_탄생문장.csv 저장
"""
import csv
import re
import sys

from extract_rule import load_heritage, split_sentences

sys.stdout.reconfigure(errors="replace")
WORDS = r"(태어|탄생|탄강|출생|유허)"

out = []
for h in load_heritage(sys.argv[1]):
    for s in [h["name"]] + split_sentences(h["content"]):
        if re.search(WORDS, s):
            out.append([h["id"], h["name"], s])
            print(f"[{h['name']}] {s}")

with open("rule_탄생문장.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["heritage_id", "heritage_name", "문장"])
    w.writerows(out)
print(f"\n{len(out)}문장 → rule_탄생문장.csv")
