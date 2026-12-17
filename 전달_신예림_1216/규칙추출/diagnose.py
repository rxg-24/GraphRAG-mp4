# -*- coding: utf-8 -*-
"""
검산이 어긋난 곳을 찾는 진단 스크립트 (extract_rule.py를 먼저 돌린 뒤 실행)
실행: python diagnose.py "heritage_raw.json 경로"

1) 원문에 '문무'가 들어 있는데 rule 결과에서 문무왕과 이어지지 않은 유산
2) 병자호란 유산과 이어진 무열왕 행 (Q01에 왜 끼었는지)
"""
import csv
import re
import sys

from extract_rule import load_heritage

sys.stdout.reconfigure(errors="replace")
heritage = load_heritage(sys.argv[1])
rows = list(csv.DictReader(open("rule_인물유산.csv", encoding="utf-8-sig")))
masks = list(csv.DictReader(open("rule_제외로그.csv", encoding="utf-8-sig")))

print("=== 1) '문무'가 나오는데 문무왕으로 안 잡힌 유산 ===")
linked = {r["heritage_id"] for r in rows if r["person_name"] == "문무왕"}
for h in heritage:
    text = h["name"] + " " + h["content"]
    if "문무" in text and h["id"] not in linked:
        print(f"\n[{h['id']}] {h['name']}")
        for m in re.finditer(r".{0,25}문무.{0,25}", text):        # '문무' 앞뒤 25자씩
            print("   …" + m.group(0) + "…")
        for mk in masks:
            if mk["heritage_id"] == h["id"]:
                print(f"   (제외로그) {mk['지운 표기']} — {mk['이유']}")

print("\n=== 2) 병자호란 유산과 이어진 무열왕 ===")
war = {h["id"] for h in heritage if "병자호란" in h["name"] + h["content"]}
for r in rows:
    if r["heritage_id"] in war and r["person_name"] == "무열왕":
        print(f"[{r['heritage_name']}] mention={r['mention']} / {r['relation']}({r['role']})")
        print("   evidence:", r["evidence"])
