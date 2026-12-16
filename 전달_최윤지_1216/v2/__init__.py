"""최윤지 V2 — LLM 추출 파이프라인 (스타터 4-1/4-3 호환). 원본·준서 v1.1 코드는 읽기만 한다."""
import os
from pathlib import Path

V2_DIR = Path(__file__).resolve().parents[1]          # V2_최윤지
ROOT = V2_DIR.parent                                   # GraphRAG_미니프로젝트
# 프로필: P2(기본, STEP07-B/C 실행판 — 바꾸지 않음) | P3(STEP07-D 준비판, 미호출). 프롬프트와 스키마는 항상 짝으로 바뀐다
PROFILE = os.environ.get("V2_PROFILE", "P2")
if PROFILE not in ("P2", "P3", "P31"):
    raise ValueError(f"V2_PROFILE은 P2, P3 또는 P31: {PROFILE}")
# STEP07-F: P31 = P3.1 프롬프트 + schema_v31.json
SCHEMA_JSON = V2_DIR / "02_스키마" / {"P2": "schema_v2.json", "P3": "schema_v3.json", "P31": "schema_v31.json"}[PROFILE]
