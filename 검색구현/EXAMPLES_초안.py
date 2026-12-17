# ※ 참고용 초안 — 제출 최종본은 신예림 님 판(검색구현/README.md 참고). 노트북에 붙여 넣지 않음.
# 스타터 노트북 5-3 칸의 EXAMPLES 초안 (김태희) — v2, 12/17 오준서 v1.2 적재 기준으로 맞춤
#
# 쓰는 법: 아래 EXAMPLES 목록을 5-3 칸의 EXAMPLES 자리에 붙여 넣는다(SCHEMA_NOTES와 같은 칸).
#
# 규칙(노트북 5-3): 공통 질문(C01~C05)·우리 역량 질문(Q01~Q05)과 다른 질문으로 3개까지.
#   팀 최종 역량 질문(결과/1조_cq.json): Q01 병자호란 인물, Q02 임진왜란 피해·중건, Q03 무덤 주인 이설 왕릉,
#   Q04 성덕대왕신종 8세기·같은 관리 기관, Q05 탑·불상이 함께 있는 절.
#
# v1(12/16)에서 바뀐 것
#   - 2번 '무덤 주인 이설' 예문을 뺐다. 팀 Q03과 같은 주제라 규칙 위반(정답을 미리 알려 주는 셈)이다.
#     → 출토지(FOUND_AT) 예문으로 바꿨다. 공통·역량 질문 어디에도 없는 길이다.
#
# 예문마다 '숨은 질문에서 틀리기 쉬운 쿼리 모양'을 하나씩 가르친다.
#   1. 인물: '관련된'이 아니라 '기리는'처럼 구체적인 관계만 고르고 role·근거를 함께 돌려준다
#      (팀 실행본의 최치원 예문과 같은 모양이라 둘 중 하나만 쓰면 된다)
#   2. 출토지: 유산 → Site로 가고, 고분군처럼 묶인 이름은 Site.group으로 찾는다
#   3. 이름 속 정보: 유산 속성(material, pose)으로 거르고 묶어 센다
#
# 확인
#   - 1·3번: 로컬 그래프에서 EXPLAIN 통과. 3번은 실제 2행(좌상 2, 입상 2).
#   - 1번 기대 결과(인물_유산.csv 기준): 경주 옥산서원(제향), 문원공 회재 이언적 신도비(기념).
#   - 2번 기대 결과(적재 코드의 출토지 읽기 결과 기준, group '미추왕릉 지구' 11행):
#     황남대총 6건(남분 금목걸이·은제 팔뚝가리개, 북분 금팔찌 및 금반지·금제 고배·금은제 그릇 일괄·은제 관식),
#     계림로 보검, 토우장식 장경호, 도기 서수형 명기, 황남동 금제 드리개·상감 유리구슬.
#   - 로컬 그래프는 아직 v1.1이라 Site가 없어 2번은 실행해 보지 못했다. v1.2 적재 그래프에서 확인할 것.

EXAMPLES = [
    ("이언적을 기리는 곳은 어디이고, 어떤 방식으로 기리는가?",
     """MATCH (h:MP:Heritage)-[r:HONORS]->(p:MP:Person {name:'이언적'})
RETURN h.name AS 유산, h.designation AS 종목, r.role AS 역할, r.evidence AS 근거
ORDER BY 유산 LIMIT 50"""),

    ("미추왕릉 지구 고분에서 나온 유물은 무엇이고, 어떤 모습으로 나왔나?",
     """MATCH (h:MP:Heritage)-[f:FOUND_AT]->(s:MP:Site)
WHERE s.group CONTAINS '미추왕릉' OR s.name CONTAINS '미추왕릉'
RETURN s.name AS 출토지, h.name AS 유산, h.designation AS 종목, f.detail AS 나온_모습
ORDER BY 출토지, 유산 LIMIT 50"""),

    ("금동으로 만든 불상은 자세별로 몇 점인가?",
     """MATCH (h:MP:Heritage)
WHERE h.material = '금동' AND h.pose IS NOT NULL
RETURN h.pose AS 자세, count(DISTINCT h) AS 유산수, collect(h.name) AS 유산
ORDER BY 유산수 DESC LIMIT 50"""),
]
