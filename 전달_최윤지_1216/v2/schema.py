"""스타터 ✏️ 4-1과 같은 이름(RELATIONS, OBJECT_KINDS, Triple, Extracted)으로 V2 추출 스키마를 정의한다.
🔒 4-2는 t.relation / t.object / t.object_kind / t.evidence 와 t.model_dump()만 쓰므로,
필드를 더해도 4-2가 그대로 돌고, 더한 필드는 결과/{TEAM}_extracted.json에 함께 저장된다.
구조화 출력 호환을 위해 더한 필드도 모두 '필수 str'(없으면 빈 문자열)로 둔다.
"""
import json
from typing import Literal

from pydantic import BaseModel, Field

from . import SCHEMA_JSON

SCHEMA = json.loads(SCHEMA_JSON.read_text(encoding="utf-8"))
REL_SPEC = SCHEMA["relations"]
REVIEW = SCHEMA["review_relation"]

PERSON_RELS = tuple(k for k, v in REL_SPEC.items() if v["group"] == "person")
EVENT_RELS = tuple(k for k, v in REL_SPEC.items() if v["group"] == "event")
RELATIONS = tuple(REL_SPEC) + (REVIEW,)
OBJECT_KINDS = ("Person", "Event", "Dispute")
KIND_OF = {**{r: "Person" for r in PERSON_RELS}, **{r: "Event" for r in EVENT_RELS},
           "PARTICIPATED_IN": "Event", "HAS_DISPUTE": "Dispute"}
CERTAINTY = tuple(SCHEMA["certainty"])
COMMON_COLUMNS = SCHEMA["common_output_columns"]


class Triple(BaseModel):
    relation: Literal[RELATIONS] = Field(description="관계 이름. 7개 인물 관계·사건 관계·이설로 정확히 표현할 수 없으면 NEEDS_REVIEW")
    object: str = Field(description="대상 이름 — 설명문에 적힌 대로. 인물이면 인물 표기, 사건이면 사건 이름, 이설이면 '무덤 주인'")
    object_kind: Literal[OBJECT_KINDS] = Field(description="대상의 종류: Person / Event / Dispute")
    evidence: str = Field(description="근거 구절 — 설명문의 글자를 바꾸지 않고 옮긴다")
    role: str = Field(description="관계 안의 역할(스키마의 role 목록 중 하나). 없으면 빈 문자열")
    person: str = Field(description="PARTICIPATED_IN일 때만: 사건에 참여한 인물 표기(설명문 그대로). 그 밖에는 빈 문자열")
    result: str = Field(description="PARTICIPATED_IN일 때 결과(순절·전사·순국·생존·미상), DAMAGED_IN일 때 피해 내용. 없으면 빈 문자열")
    year: str = Field(description="근거 구절에 적힌 연도(숫자 그대로). 없으면 빈 문자열")
    certainty: Literal[CERTAINTY] = Field(description="확정 / 전함(전해진다·전한다) / 추정(추정된다·~로 보인다). 판단 못 하면 빈 문자열")
    alternative: str = Field(description="HAS_DISPUTE에서 대안으로 거론된 무덤·장소(설명문 그대로). 없으면 빈 문자열")
    note: str = Field(description="NEEDS_REVIEW일 때 왜 7개 관계로 표현하기 어려운지 한 문장. 그 밖에는 빈 문자열")


class Extracted(BaseModel):
    triples: list[Triple] = Field(description="설명문에 근거가 있는 것만. 없으면 빈 목록")
