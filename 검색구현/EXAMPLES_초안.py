# 스타터 노트북 5-3 칸의 EXAMPLES 초안 (김태희, 12/16)
#
# 쓰는 법: 아래 EXAMPLES 목록을 5-3 칸의 EXAMPLES 자리에 그대로 붙여 넣는다(SCHEMA_NOTES_초안.py와 같은 칸).
#
# 규칙(노트북 5-3): 공통 질문(C01~C05)·우리 역량 질문(Q01~Q05)과 다른 질문으로 3개까지.
#   피한 것: 김유신(C04), 불교 건수(C01), 불국사 국보(C02), 거리(C03), 시대 최다(C05),
#           병자호란 인물(Q01), 임진왜란 피해·중건(Q02), 박물관·원래 절(Q03),
#           8세기·같은 관리 기관(Q04), 탑·불상이 함께 있는 절(Q05)
#
# 예문마다 '숨은 질문에서 틀리기 쉬운 쿼리 모양'을 하나씩 가르친다.
#   1. 인물: '관련된'이 아니라 '기리는(모신)'처럼 구체적인 관계만 고르고, role·근거를 함께 돌려준다
#   2. 이설: 유산 → Dispute 노드로 건너가 노드 속성(견해 종류·다른 견해·이유)을 읽는다
#   3. 이름 속 정보: 유산 속성(material, pose)으로 거르고 묶어 센다
#
# 로컬 그래프(v1.1)에서 5-4 칸과 같은 방식(EXPLAIN → 읽기 전용 실행)으로 확인:
#   1. EXPLAIN 통과, 결과 0행 — 인물 관계는 STEP09-B 적재 전이라 비어 있음.
#      STEP09-B CSV 기준 기대 결과 2행: 경주 옥산서원(제향), 문원공 회재 이언적 신도비(기념)
#   2. EXPLAIN 통과, 15행. STEP09-B 적재 후에는 17건이 될 것
#   3. EXPLAIN 통과, 2행: 좌상 2(불국사 금동비로자나불좌상·금동아미타여래좌상),
#      입상 2(백률사·분황사 금동약사여래입상)
#
# ⚠ STEP09-B 적재 후 다시 확인할 것
#   - 1번: HONORS 관계 속성 이름이 role·evidence 그대로인지
#   - 2번: Dispute의 kind·alternative·reason이 노드에 있는지(지금 v1.1은 노드에 있음).
#          이설 공유 노드로 바뀌면서 관계 쪽으로 옮겨졌다면 x. 를 r. 로 바꾼다

EXAMPLES = [
    ("이언적을 기리는 곳은 어디이고, 어떤 방식으로 기리는가?",
     """MATCH (h:MP:Heritage)-[r:HONORS]->(p:MP:Person {name:'이언적'})
RETURN h.name AS 유산, h.designation AS 종목, r.role AS 역할, r.evidence AS 근거
ORDER BY 유산 LIMIT 50"""),

    ("무덤 주인에 대해 다른 견해가 있는 유산은 무엇이고, 어떤 견해인가?",
     """MATCH (h:MP:Heritage)-[:HAS_DISPUTE]->(x:MP:Dispute {topic:'무덤 주인'})
RETURN h.name AS 유산, x.kind AS 이설종류, x.alternative AS 다른견해, x.reason AS 이유
ORDER BY 유산 LIMIT 50"""),

    ("금동으로 만든 불상은 자세별로 몇 점인가?",
     """MATCH (h:MP:Heritage)
WHERE h.material = '금동' AND h.pose IS NOT NULL
RETURN h.pose AS 자세, count(DISTINCT h) AS 유산수, collect(h.name) AS 유산
ORDER BY 유산수 DESC LIMIT 50"""),
]
