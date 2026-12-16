# 스타터 노트북 5-2 칸의 EXPAND_CYPHER 초안 (김태희, 12/16)
#
# 쓰는 법: 5-2 칸의 EXPAND_CYPHER 문자열만 아래 것으로 바꾼다. graph_expand 함수와 그 아래 시험 줄은 그대로 둔다.
#   결과 열 이름(id, heritage, links)은 기본값과 같다(노트북 규칙).
#
# 흐름: 벡터 검색이 찾은 유산 최대 4건(id 목록) → 유산마다 아래 정보를 '항목: 값' 문장 목록(links)으로 모은다
#   → 5-5 칸이 [그래프 이웃]으로 답 생성기에 넘긴다.
#
# 기본값('이웃 한 다리, 이름만')보다 나아진 점
#   1. 관계 이름 대신 뜻을 붙인다. 예: '관리: 경주시', '시대: 통일신라(주 시대) 751년'.
#   2. 관계 속성을 함께 보여 준다: 인물의 role, 사건의 year·result, 시대의 추정 여부, 이설 종류·다른 견해.
#   3. 이름 속 정보(탑 형식·재질·기법·부처·자세)를 유산 속성에서 꺼낸다.
#   4. 두 다리를 건너 같은 절·같은 인물(언급 제외)로 이어진 다른 유산을 보여 준다.
#      예: 벡터가 김유신묘만 찾아도 재매정(거주)·천관사지(창건)까지 보인다.
#   5. 섞여 들어가지 않도록 MP 라벨과 관계 종류를 모두 지정한다.
#
# 길이: 유산 하나당 links 최대 40줄. 같은 절·같은 인물은 각각 8줄까지만.
#
# ⚠ STEP09-B 적재 후 확인할 것
#   - 사건 관계의 year·result, 인물 관계의 role 속성 이름이 그대로인지
#   - PARTICIPATED_IN이 (Person)->(Event) 방향인지
#   - Dispute의 topic·kind·alternative가 노드에 있는지(관계로 옮겨졌다면 x. 를 r. 로)

EXPAND_CYPHER = """
MATCH (h:MP:Heritage) WHERE h.id IN $ids
WITH h,
  ['종목: ' + coalesce(h.designation, '미상')]
  + [k IN ['stupa_form', 'material', 'technique', 'deity', 'pose'] WHERE h[k] IS NOT NULL |
       CASE k WHEN 'stupa_form' THEN '탑 형식: ' WHEN 'material' THEN '재질: '
              WHEN 'technique' THEN '기법: ' WHEN 'deity' THEN '부처: ' ELSE '자세: ' END + h[k]]
  + [(h)-[:IN_CATEGORY]->(c:MP:Category) | '분류: ' + c.path]
  + [(h)-[p:FROM_PERIOD]->(d:MP:Dynasty) |
       '시대: ' + d.name
       + CASE WHEN p.primary THEN '(주 시대)' ELSE '' END
       + coalesce(' ' + toString(p.yearFrom) + '년', '')
       + CASE WHEN p.estimated THEN ' (추정)' ELSE '' END]
  + [(h)-[:IN_CENTURY]->(x:MP:Century) | '세기: ' + x.name]
  + [(h)-[:OWNED_BY]->(o:MP:Org) | '소유: ' + o.name]
  + [(h)-[:MANAGED_BY]->(o:MP:Org) | '관리: ' + o.name]
  + [(h)-[:BELONGS_TO]->(t:MP:Temple) | '속한 절: ' + t.name]
  + [(h)-[:ORIGINALLY_AT]->(t:MP:Temple) | '원래 있던 절: ' + t.name]
  + [(h)-[r:BURIES|BUILT_BY|HONORS|LIVED_IN|WRITTEN_BY|RELIC_OF|MENTIONS_PERSON]->(n:MP:Person) |
       '인물: ' + n.name + ' (' + coalesce(r.role,
         CASE type(r) WHEN 'BURIES' THEN '무덤주인' WHEN 'BUILT_BY' THEN '세움' WHEN 'HONORS' THEN '기림'
                      WHEN 'LIVED_IN' THEN '거주' WHEN 'WRITTEN_BY' THEN '글·저술' WHEN 'RELIC_OF' THEN '유품'
                      ELSE '언급' END) + ')']
  + [(h)-[r:DAMAGED_IN|REBUILT_AFTER|RELATED_TO_EVENT]->(e:MP:Event) |
       '사건: ' + e.name + ' — '
       + coalesce(r.role, CASE type(r) WHEN 'DAMAGED_IN' THEN '피해' WHEN 'REBUILT_AFTER' THEN '중건' ELSE '관련' END)
       + coalesce(' ' + toString(r.year) + '년', '') + coalesce(' ' + r.result, '')]
  + [(h)-[:HAS_DISPUTE]->(x:MP:Dispute) |
       '이설: ' + coalesce(x.topic, '') + ' — ' + coalesce(x.kind, '') + coalesce(' / 다른 견해: ' + x.alternative, '')]
  + [(h)-[:BURIES|BUILT_BY|HONORS|LIVED_IN|WRITTEN_BY|RELIC_OF|MENTIONS_PERSON]->(n:MP:Person)-[pe:PARTICIPATED_IN]->(e:MP:Event) |
       '인물의 사건: ' + n.name + ' — ' + e.name + coalesce(' ' + pe.role, '') + coalesce(' ' + pe.result, '')]
  + [(h)-[:BELONGS_TO]->(t:MP:Temple)<-[:BELONGS_TO]-(o:MP:Heritage) WHERE o <> h |
       '같은 절(' + t.name + '): ' + o.name][..8]
  + [(h)-[r1:BURIES|BUILT_BY|HONORS|LIVED_IN|WRITTEN_BY|RELIC_OF]->(n:MP:Person)<-[r2:BURIES|BUILT_BY|HONORS|LIVED_IN|WRITTEN_BY|RELIC_OF]-(o:MP:Heritage) WHERE o <> h |
       '같은 인물(' + n.name + '): ' + o.name + ' (' + coalesce(r2.role, type(r2)) + ')'][..8]
  AS links
RETURN h.id AS id, h.name AS heritage, links[..40] AS links
"""
