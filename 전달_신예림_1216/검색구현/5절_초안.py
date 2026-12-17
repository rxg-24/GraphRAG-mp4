# -*- coding: utf-8 -*-
# 스타터 노트북 5-2, 5-3 칸에 붙여 넣을 초안 (12/16 신예림)
# ※ 실행 기록: 130710d 6/10 → 262669a 9/10(Q03만 일부: '왕릉'으로 이름을 걸러 2건 빠짐) → a4ae457 Q03은 맞았으나 Q01·Q04·Q05 흔들림 → 준서님 제안 4줄 추가(사본 1회 실행 10/10) → PARTICIPATED_IN 25줄 적재 후 DISTINCT 줄 추가, 불상 조건을 한 묶음으로 명시. 최종 판으로 여러 번 돌려 확인 필요.
# ※ 관계·속성 이름은 준서님이 알려 준 스키마 기준입니다. print(graph_schema()) 결과와 다르면 그쪽에 맞춥니다.


# ───────── 5-2 칸: EXPAND_CYPHER ─────────
# 벡터 검색이 찾은 유산에서 세 갈래로 넓힌다. 결과 열 이름(id, heritage, links)은 스타터 그대로.
#   ① 한 다리: 이 유산에서 나가는 모든 관계 (인물·사건은 role까지)  예) HONORS(제향) → 최치원
#   ② 두 다리: 이 유산의 인물이 이어진 다른 유산                    예) 인물 김유신 — 천관사지 BUILT_BY(창건)
#   ③ 사건에 참여한 인물                                           예) 사건 병자호란 — 참여 최진립(순절)
EXPAND_CYPHER = """
MATCH (h:MP:Heritage) WHERE h.id IN $ids
OPTIONAL MATCH (h)-[r]->(n:MP)
WITH h, collect(DISTINCT type(r) + coalesce('(' + r.role + ')', '') + ' → '
                + coalesce(n.name, n.topic + ':' + n.kind, n.key, '')) AS one
OPTIONAL MATCH (h)-[:BURIES|HONORS|BUILT_BY|WRITTEN_BY|RELIC_OF|LIVED_IN|MENTIONS_PERSON]->(p:MP:Person)
               <-[r2]-(h2:MP:Heritage)
WHERE h2 <> h
WITH h, one, collect(DISTINCT '인물 ' + p.name + ' — ' + h2.name + ' ' + type(r2)
                     + coalesce('(' + r2.role + ')', '')) AS two
OPTIONAL MATCH (h)-->(e:MP:Event)<-[r3:PARTICIPATED_IN]-(p3:MP:Person)
WITH h, one, two, collect(DISTINCT '사건 ' + e.name + ' — 참여 ' + p3.name
                          + coalesce('(' + r3.result + ')', '')) AS three
RETURN h.id AS id, h.name AS heritage,
       ['종목: ' + coalesce(h.designation, '')] + one[..15] + two[..10] + three[..5] AS links
"""


# ───────── 5-3 칸: SCHEMA_NOTES ─────────
# 스키마(라벨·관계 이름)는 노트북이 그래프에서 읽어 준다. 여기에는 '값의 뜻'과 '고르는 규칙'만 적는다.
SCHEMA_NOTES = """
- 유산 이름(Heritage.name)은 원본 명칭 그대로라 '경주 첨성대'처럼 앞에 '경주 '가 붙은 것이 많다. 이름으로 찾을 때는 CONTAINS를 쓴다.
- 그래프의 유산은 모두 경주 유산이다. 이름에 '경주'가 없는 유산도 있으므로 '경주 유산'이라는 말로 이름을 거르지 않는다.
- 분류(Category)는 1~4단 계층이고 유산은 가장 아래 단에 IN_CATEGORY로 이어져 있다. '유형'·'상위 분류'로 묶을 때는 (h)-[:IN_CATEGORY]->(:Category)-[:SUB_OF*0..]->(c:Category {level: 2})처럼 2단까지 올라가 센다.
- 불상은 분류 경로(Category.path)가 '유물/불교조각'으로 시작하는 것이다(보살상·4단이 빈 것 포함, 비석 받침인 '귀부이수'는 제외). 여기에 has_buddha_statue = true인 유산(석굴암 석굴)을 더한다. 불상 조건은 항상 ((c.path STARTS WITH '유물/불교조각' AND c.name <> '귀부이수') OR has_buddha_statue = true)를 한 묶음으로 쓴다.
- 불교 유산은 Heritage.buddhist = true로 표시돼 있다(분류 칸만으로 고르지 않는다). 석굴 안에 본존불이 있는 석굴암 석굴은 Heritage.has_buddha_statue = true라서 '불상이 있는 곳'을 찾을 때 함께 센다.
- 종목(Heritage.designation) 값: 국보, 보물, 사적, 시도유형문화유산, 문화유산자료, 시도기념물, 국가민속문화유산, 천연기념물 등. 종목은 노드가 아니라 속성이다.
- 인물(Person.name)은 대표 이름 하나로 통일했다. 태종무열왕·김춘추 → 무열왕, 흥무대왕·유신 → 김유신, 회재·문원공 → 이언적, 문무대왕 → 문무왕, 원광법사 → 원광. 질문에 다른 이름이 나오면 대표 이름으로 바꿔 찾는다.
- 유산 → 인물 관계 7종: BURIES(무덤 주인), HONORS(기리거나 제사 지냄: role 기념·추모·제향·탄생지 등), BUILT_BY(지음: role 창건·창건 발원·완공·건립 등), WRITTEN_BY(그 인물이 쓴 글·문서), RELIC_OF(유품), LIVED_IN(살던 곳), MENTIONS_PERSON(설명문에 나오기만 함, role 언급).
- 인물이나 사건에서 출발해 '다른 유산'을 덧붙일 때는 OPTIONAL MATCH로 붙인다. 연결된 유산이 없는 인물도 답에 남겨야 하기 때문이다. '다른 유산'이면 출발할 때 쓴 유산(그 사건과 이어진 유산)은 뺀다. '그 사건과 이어진 유산'은 (h)-[:RELATED_TO_EVENT]->(그 사건)으로 이어진 유산 전부다. PARTICIPATED_IN의 heritage_id는 참여 근거가 나온 유산 하나일 뿐이라 이것으로 빼지 않는다.
- '○○과 관련된 유산'은 7종을 모두 센다. '지은', '묻힌', '기리는'처럼 관계를 콕 집어 물으면 그 관계만 쓴다.
- 관계의 evidence는 설명문 원문 문장이다. 근거를 물으면 evidence를 함께 돌려준다.
- 사건(Event.name) 8개: 임진왜란, 정유재란, 병자호란, 일제강점기, 삼국통일, 이차돈 순교, 몽골 침입, 한국전쟁. 정유재란은 임진왜란의 일부다((정유재란)-[:SUB_EVENT_OF]->(임진왜란)). PART_OF는 기관(Org)끼리만 쓴다.
- 유산 → 사건 관계는 역할로 구분한다: 피해(불타거나 무너짐), 중건(피해 뒤 다시 지음, year는 중건 연도), 전투(싸움이 벌어진 곳), 공훈, 기록(시점·배경으로만 나옴). 피해와 중건이 둘 다 있으면 관계가 두 개다. 중건이 추정이면 estimated:true다.
- 인물 → 사건은 PARTICIPATED_IN이고 role(공훈·전투·의병 등)과 result(순절·전사 등)가 있다. PARTICIPATED_IN은 같은 인물–사건이라도 근거 유산(heritage_id)마다 따로 있으니, 인물·유산을 셀 때나 나열할 때는 항상 DISTINCT를 쓴다.
- 시대(Dynasty.name): 신라, 통일신라, 고려, 조선, 근대, 원삼국. 한 유산이 두 시대에 걸치면 FROM_PERIOD가 두 개이므로, 시대별로 셀 때는 FROM_PERIOD {primary:true}만 쓴다(한 번만 셈). estimated:true는 원본에 '추정'이라고 적힌 것이다. 2단 분류가 없는 유산도 있으므로 시대별 건수는 FROM_PERIOD만으로 세고, 유형별 건수는 따로 센다.
- 세기(Century.n)는 정수다(8세기 → 8). 시대만 있고 세기를 모르는 유산은 IN_CENTURY가 없다. '○○와 같은 세기·시대의 다른 유산'을 찾을 때는 기준 유산과 답이 될 유산 양쪽 모두에 IN_CENTURY(또는 FROM_PERIOD) 조건을 건다.
- 소유(OWNED_BY)와 관리(MANAGED_BY)는 따로다. 기관 이름에서 '대한불교조계종'은 뗐다(→ 불국사). 석굴암·불국사박물관은 (Org)-[:PART_OF]->(불국사)로 이어져 있으니 '불국사가 소유·관리'는 PART_OF*0..까지 따라간다.
- 개인 소유는 Org 노드가 없다. 유산 속성 h.owner_org_type = '개인'(h.owner_ownership_type = '민간')으로만 있다(75건). 개인 소유를 물으면 OWNED_BY가 아니라 이 속성으로 센다.
- 사찰(Temple)은 기관(Org)과 다른 노드다. '○○사지'는 '○○사'로 통일했다. 지금 있는 절은 BELONGS_TO, 원래 있던 절은 ORIGINALLY_AT. Temple.temple_status는 현존·절터·미상이다.
- 출토지는 (Heritage)-[:FOUND_AT]->(Site)이고, Site는 Temple과 다른 노드다.
- 거리는 point.distance(a.location, b.location)이고 단위는 m다. 좌표가 없는 유산(63건)은 location이 없으니 IS NOT NULL로 거른다.
- 무덤 주인에 다른 견해가 있는 유산은 HAS_DISPUTE → Dispute이고, Dispute.kind는 의문·대안 견해·연대 불일치·사서 기록 차이 중 하나다. 네 가지 모두 '주인에 이설·의문이 있는 무덤'이므로, 이설이 있는 무덤 전체를 셀 때는 kind로 거르지 않는다. HAS_DISPUTE가 붙은 유산은 모두 왕실 무덤이고, 이름에 '왕릉'이 없는 것(○릉, 삼릉처럼)도 있으므로 이름으로 거르지 않는다. 유산마다 다른 근거(evidence)·대안 견해(alternative)·이유(reason)는 HAS_DISPUTE 관계 속성에 있다.
- 인물 종류 p.personType(왕·승려·장군·무신·문신·학자·왕족·귀족)은 별칭표 21명에게만 있다. 종류로 거르면 나머지 인물은 빠지니, 답에 '대표 인물 21명 기준'이라고 밝힌다.
- 재질 h.material(석조·금동·목조 등)과 자세 h.pose(좌상·입상·반가상)는 탑·불상 91건에만 있다. 그 밖의 유물 재질은 이름에 있으니 h.name CONTAINS '금동'도 함께 본다.
"""


# ───────── 5-3 칸: EXAMPLES ─────────
# 공통 질문(C01~C05)·우리 역량 질문(Q01~Q05)과 겹치지 않게 고른 3개. 각각 가르치려는 것:
#   1) 인물 관계 + role 읽기   2) 시대(FROM_PERIOD)와 분류(Category)를 함께 쓰기   3) 인물별 집계
EXAMPLES = [
    ("최치원을 제향하거나 기리는 유산은 어디인가?",
     "MATCH (h:MP:Heritage)-[r:HONORS]->(p:MP:Person {name: '최치원'}) "
     "RETURN h.name AS 유산, r.role AS 역할, r.evidence AS 근거 LIMIT 50"),
    ("고려 시대에 만들어진 탑은 무엇인가?",
     "MATCH (h:MP:Heritage)-[f:FROM_PERIOD]->(:MP:Dynasty {name: '고려'}) "
     "MATCH (h)-[:IN_CATEGORY]->(:MP:Category {name: '탑'}) "
     "RETURN h.name AS 유산, f.raw AS 원본_시대, f.primary AS 주_시대 LIMIT 50"),
    ("연결된 유산이 가장 많은 인물 5명은 누구인가?",
     "MATCH (h:MP:Heritage)-[r]->(p:MP:Person) "
     "RETURN p.name AS 인물, count(DISTINCT h) AS 유산_수, collect(DISTINCT type(r)) AS 관계 "
     "ORDER BY 유산_수 DESC LIMIT 5"),
]


# ───────── 붙여 넣기 전 확인용 (노트북 아무 칸에서 한 번 돌림, 제출에는 안 넣음) ─────────
# 기대값: 1) 서악서원 / 제향   2) 경주 불국사 사리탑 (+ 포석곡 제6사지 오층석탑은 시대 매핑에 따라)
#         3) 문무왕 17, 이언적 17, 선덕여왕 13, 김대성 10, 무열왕·원효 9
def check_examples():
    for question, cypher in EXAMPLES:
        print("■", question)
        print(q(cypher), "\n")
    print(graph_expand([h["id"] for h in heritage if h["ccbaMnm1"] in ("경주 천관사지", "육의당")]))
