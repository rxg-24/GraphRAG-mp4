# -*- coding: utf-8 -*-
"""
유산 설명문 전체 보기 (판정할 때 원문 확인용)
실행: python show_doc.py "heritage_raw.json 경로" 유산명일부 [유산명일부 ...]
예)  python show_doc.py "...\\heritage_raw.json" 감은사지 무첨당 "경순왕 영정"
유산명에 그 글자가 들어간 유산을 모두 찍는다.
"""
import sys

from extract_rule import load_heritage

sys.stdout.reconfigure(errors="replace")
heritage = load_heritage(sys.argv[1])
for key in sys.argv[2:]:
    for h in heritage:
        if key in h["name"]:
            print(f"\n===== [{h['id']}] {h['name']} =====")
            print(h["content"])
