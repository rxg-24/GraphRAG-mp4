# 스타터 노트북 5-3 칸의 SCHEMA_NOTES 초안 (김태희, 12/16)
#
# 쓰는 법: 아래 SCHEMA_NOTES 문자열을 5-3 칸의 SCHEMA_NOTES 자리에 그대로 붙여 넣는다.
#   스키마(라벨·관계·속성 이름)는 5-4 칸이 그래프에서 직접 읽어 준다. 그래서 여기에는
#   스키마만 보고는 알 수 없는 것(값의 뜻, 고를 수 있는 값, 세는 규칙)만 적었다.
#
# 근거:
#   - 1차(정형 칸): 로컬 Neo4j v1.1 그래프에서 실제 값과 속성 이름을 읽음
#   - 2차(설명문): 전달_최윤지_1216/STEP09B CSV 4종의 관계 이름과 값
#
# ⚠ STEP09-B 적재 후 확인할 것 (오준서 님 적재 코드에 따라 달라질 수 있음)
#   1. 사건·인물 관계 속성 이름이 CSV 열 이름(role, year, result, certainty, evidence, source)과 같은지
#   2. year / rebuilt 값이 숫자인지 문자열인지. 문자열이면 아래 "year는 숫자" 줄을 고친다
#   3. PARTICIPATED_IN이 (Person)->(Event) 방향인지
#   4. Dispute 노드 속성(topic, kind, alternative, reason)이 노드에 있는지 관계에 있는지
#   5. Event 노드 이름 목록이 아래와 같은지

SCHEMA_NOTES = """
[공통]
- 유산 이름은 대부분 '경주 '로 시작한다(예: '경주 불국사 대웅전'). 이름으로 찾을 때는 h.name CONTAINS '불국사' 처럼 핵심 단어로 찾는다.
- 유산 수를 셀 때는 count(DISTINCT h)를 쓴다. 한 유산에 같은 관계가 여러 개 붙을 수 있다.
- 설명문에서 뽑은 관계(인물·사건·이설)에는 evidence(설명문 원문 문장)와 source가 붙어 있다. 근거를 물으면 evidence를 함께 돌려준다.

[유산 Heritage]
- designation(종목) 값: '국보', '보물', '사적', '천연기념물', '국가민속문화유산', '국가등록문화유산', '시도유형문화유산', '시도기념물', '시도민속문화유산', '시도자연유산', '시도등록문화유산', '문화유산자료'.
- buddhist = true: 불교 관련 유산(사찰 건축·불상·불화·불교 공예). 불교 유산 수는 이 값으로 센다.
- 이름에서 뽑은 정보(값이 있는 유산에만 있음):
  - stupa_form: 탑 형식. '삼층석탑', '오층석탑', '십삼층석탑', '모전석탑', '다보탑', '사리탑'.
  - material: 재질. '석조', '금동', '목조', '소조', '건칠'.
  - technique: 만든 기법. '마애'(바위에 새김), '선각'(선으로 새김).
  - deity: 부처·보살 이름을 줄인 값. '아미타', '약사', '비로자나', '석가', '미륵', '관음'. 찾을 때는 h.deity = '약사' 처럼 줄인 값으로 쓴다.
  - pose: 불상 자세. '좌상', '입상', '반가상'.
- has_buddha_statue = true: 건물·석굴 안에 불상이 함께 있는 유산(석굴암).
- rawPeriod: 원본 시대 글 그대로. 시대·세기 질문에는 쓰지 말고 FROM_PERIOD·IN_CENTURY를 쓴다.
- designatedAt: 지정일(날짜). location: 좌표(point), 없을 수 있다.

[분류 Category]
- IN_CATEGORY는 가장 아래 단 분류에 붙는다. path는 '유물/불교조각/석조/불상'처럼 '/'로 이어진 전체 경로다.
- 넓은 분류로 찾을 때는 c.path STARTS WITH '유물/불교조각' 또는 c.path CONTAINS '불교' 를 쓴다.
- 맨 위 분류(level 1): '유적건조물', '유물', '기록유산', '자연유산', '등록문화유산'.

[시대 Dynasty · 세기 Century]
- Dynasty.name 값: '신라', '통일신라', '고려', '조선', '원삼국', '근대'. '신라'와 '통일신라'는 다른 값이다.
- FROM_PERIOD 속성:
  - primary = true: 유산마다 주 시대 하나. 시대별로 유산을 셀 때는 primary = true 인 것만 센다(한 유산을 한 번만 센다).
  - span = true: 두 시대에 걸친 유산.
  - estimated = true: 원문이 '추정', '경', '전후', '또는'으로 적은 불확실한 시대·연도.
  - yearFrom, yearTo: 연도(숫자). 연도가 확인된 유산에만 있다.
- Century.n은 세기 숫자(8 = 8세기), name은 '8세기'. 'N세기에 만든 유산'은 (h)-[:IN_CENTURY]->(:Century {n: N}).

[기관 Org]
- OWNED_BY = 소유자, MANAGED_BY = 관리자. 둘은 다를 수 있다. '관리하는'은 MANAGED_BY, '소유한'은 OWNED_BY.
- Org.ownership_type 값: '국가', '지자체', '공공기관', '민간', '미상'.
- 자주 나오는 관리자: '경주시', '국립경주박물관', '불국사', '기림사'.
- PART_OF: 하위 기관 → 상위 기관(예: 석굴암 → 불국사).

[사찰 Temple]
- BELONGS_TO: 유산이 지금 속한 절(절터 포함).
- ORIGINALLY_AT: 유산이 원래 있던 절. '옮겨 온', '원래 있던' 질문에 쓴다.

[인물 Person]
- Person.name은 대표 이름이다. 다른 이름은 aliases(목록), ho(호), posthumous(시호), honorific(추봉·존칭)에 나뉘어 있고 비어 있을 수 있다. 인물은 p.name으로 찾는다.
- 유산 → 인물 관계와 role 값:
  - BURIES: 무덤 주인(role '무덤주인').
  - BUILT_BY: 세운 사람. role '창건', '조성', '건립', '창건 발원', '창건 건의', '완공', '중건'.
  - HONORS: 기리는 곳. role '제향'(서원·사당에서 모심), '추모', '기념', '탄생지'.
  - LIVED_IN: 살던 곳(role '거주').
  - WRITTEN_BY: 글씨·저술. role '글씨', '저술', '편찬'.
  - RELIC_OF: 그 사람의 유품.
  - MENTIONS_PERSON: 설명문에 이름만 나옴(role '언급'). 가장 약한 연결.
- 'OO와 관련된 유산'은 MENTIONS_PERSON까지 모두 포함한다. 'OO의 무덤', 'OO이 세운', 'OO을 모신' 처럼 구체적인 질문은 해당 관계만 쓴다.

[사건 Event]
- Event.name 값: '임진왜란', '정유재란', '병자호란' 등. 정유재란은 임진왜란의 일부다((:Event {name:'정유재란'})-[:SUB_EVENT_OF]->(:Event {name:'임진왜란'})). '임진왜란 때'를 물으면 정유재란도 함께 본다.
- 유산 → 사건:
  - DAMAGED_IN: 그 사건에서 피해를 입음. result에 원문 표현이 그대로 있다: '불탐', '소실', '불타 없어진', '불타버림'은 모두 '불에 탔다'는 뜻이다. 불탄 곳을 물으면 이 관계 전체를 쓰고, result 값 하나로 거르지 않는다.
  - REBUILT_AFTER: 그 사건 뒤에 다시 지음. year = 중건 연도. 한 유산에 중건이 여러 번이면 관계도 여러 개다(예: 1659년, 1765년).
  - RELATED_TO_EVENT: 그 밖의 관련(role '전투'). result '함락', '탈환' 처럼 결과가 따로따로 있다.
  - certainty: '확정' 또는 '추정'.
- 인물 → 사건: (Person)-[:PARTICIPATED_IN]->(Event). role '의병장', '의병', '전투'. result '전사', '순절', '순국' 또는 빈 값.

[이설 Dispute]
- (Heritage)-[:HAS_DISPUTE]->(Dispute): 무덤 주인 등에 대해 다른 견해가 있는 유산.
- topic '무덤 주인'. kind 값: '의문', '대안 견해', '연대 불일치', '사서 기록 차이'. alternative(있을 때만)에 다른 견해의 주인 이름이 있다. reason에 이설의 이유가 있다.
- 같은 주제를 다룬 이설은 여러 유산이 Dispute 노드 하나를 함께 쓸 수 있다.
"""
