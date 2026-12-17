# ※ 참고용 초안 — 제출 최종본은 신예림 님 판(검색구현/README.md 참고). 노트북에 붙여 넣지 않음.
# 스타터 노트북 5-2 칸의 EXPAND_CYPHER 초안 (김태희) — v2, 12/17 오준서 v1.2 적재 기준으로 맞춤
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
# v1(12/16)에서 바뀐 것 — 전달_오준서_1216/적재_2차_틀.py가 넣는 구조에 맞춤
#   - 사건: DAMAGED_IN / REBUILT_AFTER 대신 RELATED_TO_EVENT {role, year, fact} 하나로 읽는다.
#   - 이설: alternative는 HAS_DISPUTE 관계에서 읽는다(노드에는 topic·kind만).
#   - 참여: PARTICIPATED_IN {role, result} — (Person)->(Event) 방향 확인함.
#   - 추가: 출토지(FOUND_AT → Site, detail), 옮긴 해(relocated_year).
#
# 팀 실행본(결과/4조_common.json의 expand_cypher)과 비교
#   팀 실행본: 한 다리 이웃을 '관계(role) → 이름'으로 15줄 + 같은 인물 유산 10줄 + 사건 참여 인물 5줄.
#   이 초안이 더 주는 것: 시대의 연도·추정, 사건 연도·내용(fact), 이설의 다른 견해, 이름 속 정보, 같은 절의 다른 유산.
#
# 확인: 로컬 그래프(v1.1)에서 EXPLAIN과 358건 전체 실행 통과. v1.2 전용 부분(Site, fact, 관계의 alternative)은
#   v1.1에 없어 빈 값으로만 지나갔다. v1.2 적재 그래프에서 다시 볼 것.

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
  + [(h)-[r:RELATED_TO_EVENT]->(e:MP:Event) |
       '사건: ' + e.name + ' — ' + coalesce(r.role, '관련')
       + coalesce(' ' + toString(r.year) + '년', '') + CASE WHEN r.estimated THEN '(추정)' ELSE '' END
       + coalesce(': ' + r.fact, '') + coalesce(' / 결과 ' + r.result, '')]
  + [(h)-[r:HAS_DISPUTE]->(x:MP:Dispute) |
       '이설: ' + coalesce(x.topic, '') + ' — ' + coalesce(x.kind, '')
       + coalesce(' / 다른 견해: ' + coalesce(r.alternative, x.alternative), '')]
  + [(h)-[f:FOUND_AT]->(s:MP:Site) |
       '출토지: ' + s.name + coalesce(' (' + s.group + ')', '') + coalesce(' — ' + f.detail, '')]
  + CASE WHEN h.relocated_year IS NULL THEN [] ELSE ['옮긴 해: ' + toString(h.relocated_year) + '년'] END
  + [(h)-[:BURIES|BUILT_BY|HONORS|LIVED_IN|WRITTEN_BY|RELIC_OF|MENTIONS_PERSON]->(n:MP:Person)-[pe:PARTICIPATED_IN]->(e:MP:Event) |
       '인물의 사건: ' + n.name + ' — ' + e.name + coalesce(' ' + pe.role, '') + coalesce(' ' + pe.result, '')]
  + [(h)-[:BELONGS_TO]->(t:MP:Temple)<-[:BELONGS_TO]-(o:MP:Heritage) WHERE o <> h |
       '같은 절(' + t.name + '): ' + o.name][..8]
  + [(h)-[r1:BURIES|BUILT_BY|HONORS|LIVED_IN|WRITTEN_BY|RELIC_OF]->(n:MP:Person)<-[r2:BURIES|BUILT_BY|HONORS|LIVED_IN|WRITTEN_BY|RELIC_OF]-(o:MP:Heritage) WHERE o <> h |
       '같은 인물(' + n.name + '): ' + o.name + ' (' + coalesce(r2.role, type(r2)) + ')'][..8]
  AS links
RETURN h.id AS id, h.name AS heritage, links[..40] AS links
"""
