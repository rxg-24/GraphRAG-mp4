"""그래프 검증 v1.2 (오준서) — 1차 v1.2 + 2차 적재 후 기대값과 비교. 모든 쿼리에 :MP 사용
실행: 수업 폴더(.env 있는 곳) 아래에서
  python 검증_cypher_v1.2.py              → 1차를 enriched(기본)로 적재했을 때
  python 검증_cypher_v1.2.py --mode raw   → 1차를 --mode raw로 적재했을 때
(2차 적재 전이면 2차 항목만 FAIL)
"""
import os, sys
from dotenv import load_dotenv, find_dotenv
from neo4j import GraphDatabase

load_dotenv(find_dotenv(usecwd=True))
d = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", os.environ["NEO4J_PASSWORD"]))
one = lambda c: d.execute_query(c).records[0][0]
RAW = "raw" in sys.argv
E = lambda enriched, raw: raw if RAW else enriched   # 모드마다 다른 기대값
rows = lambda c: [tuple(r.values()) for r in d.execute_query(c).records]

CHECKS = [  # (이름, Cypher, 기대값)
    # ── 수업 그래프 분리 ──
    ("수업 그래프 노드", "MATCH (n) WHERE NOT n:MP RETURN count(n)", 396),
    ("수업 그래프 관계", "MATCH (a)-[r]->(b) WHERE NOT a:MP AND NOT b:MP RETURN count(r)", 584),
    ("MP↔수업 관계", "MATCH (a:MP)-[r]-(b) WHERE NOT b:MP RETURN count(r)", 0),
    # ── 1차 규모 ──
    ("1차 노드", "MATCH (n:MP) WHERE n:Heritage OR n:Category OR n:Dynasty OR n:Century OR n:Org OR n:Temple RETURN count(n)", 654),
    ("1차 관계", """MATCH (:MP)-[r]->(:MP) WHERE type(r) IN ['IN_CATEGORY','SUB_OF','FROM_PERIOD','IN_CENTURY',
       'OWNED_BY','MANAGED_BY','PART_OF','BELONGS_TO','ORIGINALLY_AT'] RETURN count(r)""", E(1598, 1591)),
    ("세기 연결 (이산)", "MATCH (:MP:Heritage)-[r:IN_CENTURY]->(:MP:Century) RETURN count(r)", E(150, 144)),
    ("외부 지식 시대 관계 표시", "MATCH (:MP:Heritage)-[f:FROM_PERIOD {external:true}]->(:MP:Dynasty) RETURN count(f)", 6),
    ("소속 관계 PART_OF", "MATCH (:MP:Org)-[r:PART_OF]->(:MP:Org) RETURN count(r)", E(5, 4)),
    ("사찰 상태 현존", "MATCH (t:MP:Temple {temple_status:'현존'}) RETURN count(t)", 13),
    ("사찰 상태 절터", "MATCH (t:MP:Temple {temple_status:'절터'}) RETURN count(t)", 41),
    ("사찰 상태 미상", "MATCH (t:MP:Temple {temple_status:'미상'}) RETURN count(t)", 4),
    ("사찰 상태 누락", "MATCH (t:MP:Temple) WHERE t.temple_status IS NULL RETURN count(t)", 0),
    ("Org 소유 구분·기관 종류 누락", "MATCH (o:MP:Org) WHERE o.ownership_type IS NULL OR o.org_type IS NULL RETURN count(o)", 0),
    ("estimated=true (추정 파싱)", "MATCH (:MP:Heritage)-[f:FROM_PERIOD {estimated:true}]->(:MP:Dynasty) RETURN count(f)", 14),
    ("문무대왕릉 681 사망(무덤 주인)", """MATCH (:MP:Heritage {name:'경주 문무대왕릉'})-[f:FROM_PERIOD]->(:MP:Dynasty)
       WHERE f.yearFrom = 681 AND f.year_type = '사망(무덤 주인)' RETURN count(f)""", 1),
    ("사찰 2차 표 오탐 Temple", "MATCH (t:MP:Temple) WHERE t.name IN ['연결','모름'] RETURN count(t)", 0),
    ("Heritage.kind 잔존", "MATCH (h:MP:Heritage) WHERE h.kind IS NOT NULL RETURN count(h)", 0),
    ("설명문 저장", "MATCH (h:MP:Heritage) WHERE h.content IS NOT NULL RETURN count(h)", 356),
    ("익명 개인 소유 속성", "MATCH (h:MP:Heritage {owner_org_type:'개인'}) RETURN count(h)", 75),
    ("시대 관계 빈 속성", """MATCH (:MP:Heritage)-[f:FROM_PERIOD]->(:MP:Dynasty)
       WHERE f.span IS NULL OR f.primary IS NULL OR f.estimated IS NULL RETURN count(f)""", 0),
    ("대표 시대 primary", "MATCH (:MP:Heritage)-[f:FROM_PERIOD {primary:true}]->(:MP:Dynasty) RETURN count(f)", 244),
    # ── 공통 질문 ──
    ("C01 불교 유산", "MATCH (h:MP:Heritage {buddhist:true}) RETURN count(h)", 140),
    ("C02 불국사 국보", """MATCH (h:MP:Heritage {designation:'국보'})-[:OWNED_BY|MANAGED_BY]->(:MP:Org)-[:PART_OF*0..1]->(:MP:Org {name:'불국사'})
       RETURN count(DISTINCT h)""", 8),
    ("C03 첨성대 500m", """MATCH (c:MP:Heritage {name:'경주 첨성대'}), (h:MP:Heritage) WHERE h <> c AND h.location IS NOT NULL
       AND point.distance(h.location, c.location) <= 500 RETURN count(h)""", 12),
    ("C04 정답표 직접 적재 없음 (채점 전용)", "MATCH (:MP:Heritage)-[r {source:'불교 범위 탭 C04'}]->(:MP:Person) RETURN count(r)", 0),
    ("C05 대표 시대 유산 (primary, 팀 최종 합의)", "MATCH (h:MP:Heritage)-[:FROM_PERIOD {primary:true}]->(:MP:Dynasty) RETURN count(DISTINCT h)", 244),
    ("2차 관계 source 누락", """MATCH (:MP:Heritage)-[r]->(n:MP) WHERE (n:Person OR n:Event OR n:Dispute OR n:Site) AND r.source IS NULL
       RETURN count(r)""", 0),
    # ── 팀 질문 ──
    ("Q02 임진왜란 피해+중건 (2차)", """MATCH (h:MP:Heritage)-[:RELATED_TO_EVENT {role:'피해', source:'사건 역할 탭'}]->(e:MP:Event {name:'임진왜란'}),
       (h)-[:RELATED_TO_EVENT {role:'중건', source:'사건 역할 탭'}]->(e) RETURN count(DISTINCT h)""", 8),
    ("사건 관계 (2차, 판정표)", "MATCH (:MP:Heritage)-[r:RELATED_TO_EVENT {source:'사건 역할 탭'}]->(:MP:Event) RETURN count(r)", 46),
    ("공훈 (임진 9 + 정유 2 + 병자 6)", "MATCH (:MP:Heritage)-[r:RELATED_TO_EVENT {role:'공훈', source:'사건 역할 탭'}]->(:MP:Event) RETURN count(r)", 17),
    ("사건 노드 (2차)", "MATCH (e:MP:Event) RETURN count(e)", 8),
    ("병자호란 공훈 (Q01 출발점, 2차)", """MATCH (h:MP:Heritage)-[:RELATED_TO_EVENT {role:'공훈', source:'사건 역할 탭'}]->(:MP:Event {name:'병자호란'})
       RETURN count(DISTINCT h)""", 6),
    ("사건 추정 estimated=true (2차)", "MATCH (:MP:Heritage)-[r:RELATED_TO_EVENT {estimated:true, source:'사건 역할 탭'}]->(:MP:Event) RETURN count(r)", 1),
    ("사건 estimated 누락 (2차, 판정표)", "MATCH (:MP:Heritage)-[r:RELATED_TO_EVENT {source:'사건 역할 탭'}]->(:MP:Event) WHERE r.estimated IS NULL RETURN count(r)", 0),
    ("전쟁 참여 PARTICIPATED_IN (2차, ⑨ 참여 확정)", "MATCH (:MP:Person)-[r:PARTICIPATED_IN {source:'사건 역할 탭 ⑨'}]->(:MP:Event) RETURN count(r)", 17),
    ("전쟁 참여 전체 (⑨ 17 + STEP09-B 근거 유산 8)", "MATCH (:MP:Person)-[r:PARTICIPATED_IN]->(:MP:Event) RETURN count(r)", 25),
    ("전쟁 참여 인물–사건 쌍 (DISTINCT)", "MATCH (p:MP:Person)-[:PARTICIPATED_IN]->(e:MP:Event) RETURN count(DISTINCT [p.name, e.name])", 17),
    ("사건 result 채움 (공훈 17 + STEP09-B 피해 8·함락/탈환 2)", "MATCH (:MP:Heritage)-[r:RELATED_TO_EVENT {source:'사건 역할 탭'}]->(:MP:Event) WHERE r.result IS NOT NULL RETURN count(r)", 27),
    ("유산–사건 옥석현 manual (시트에 없던 5개 사건)", "MATCH (:MP:Heritage)-[r:RELATED_TO_EVENT {source:'manual(옥석현)'}]->(:MP:Event) RETURN count(r)", 51),
    ("유산이 안 이어진 사건 (5개 사건 채움 후)", "MATCH (e:MP:Event) WHERE NOT (:MP:Heritage)-[:RELATED_TO_EVENT]->(e) RETURN count(e)", 0),
    ("유산–유산 (신예림 16행)", "MATCH (:MP:Heritage)-[r:NEAR|INCLUDES|STYLE_RELATED_TO|KEPT_AT]->(:MP:Heritage) RETURN count(r)", 16),
    ("Q01 병자호란 참여 인물 (최진립·손종로)", """MATCH (p:MP:Person)-[:PARTICIPATED_IN]->(:MP:Event {name:'병자호란'})
       WHERE p.name IN ['최진립', '손종로'] RETURN count(DISTINCT p)""", 2),
    ("Q01 병자호란 참여 인물 전체", "MATCH (p:MP:Person)-[:PARTICIPATED_IN]->(:MP:Event {name:'병자호란'}) RETURN count(DISTINCT p)", 3),
    ("숭혜전 relocated_year (2차)", "MATCH (h:MP:Heritage {name:'숭혜전', relocated_year:1794}) RETURN count(h)", 1),
    ("Q03 이설 왕릉 (2차, 판정표, 최윤지 4차)", "MATCH (h:MP:Heritage)-[:HAS_DISPUTE {source:'이설 판정 탭'}]->(:MP:Dispute) RETURN count(DISTINCT h)", 17),
    ("Q04 8세기+같은 관리기관", """MATCH (base:MP:Heritage {name:'성덕대왕신종'})-[:IN_CENTURY]->(c:MP:Century {name:'8세기'}),
       (base)-[:MANAGED_BY]->(o:MP:Org) MATCH (h:MP:Heritage)-[:IN_CENTURY]->(c), (h)-[:MANAGED_BY]->(o)
       WHERE h <> base RETURN count(DISTINCT h)""", 3),
    ("Q05 탑+불상 사찰", """MATCH (t:MP:Temple)<-[:BELONGS_TO]-(:MP:Heritage)-[:IN_CATEGORY]->(:MP:Category {name:'탑'}),
       (t)<-[:BELONGS_TO]-(b:MP:Heritage) OPTIONAL MATCH (b)-[:IN_CATEGORY]->(c:MP:Category)
       WITH t, b, c WHERE (c.path STARTS WITH '유물/불교조각' AND c.name <> '귀부이수') OR b.has_buddha_statue = true
       RETURN count(DISTINCT t)""", 6),
    ("이름 속 정보 (2차)", "MATCH (h:MP:Heritage) WHERE h.stupa_form IS NOT NULL OR h.pose IS NOT NULL OR h.material IS NOT NULL RETURN count(h)", 91),
    # ── 출토지 (2차, 정재우 탭 8 — FOUND_AT 확정 12/16) ──
    ("출토지 관계 FOUND_AT", "MATCH (:MP:Heritage)-[r:FOUND_AT {source:'출토지 정리 탭'}]->(:MP:Site) RETURN count(r)", 32),
    ("출토지 있는 유산", "MATCH (h:MP:Heritage)-[:FOUND_AT]->(:MP:Site) RETURN count(DISTINCT h)", 31),
    ("출토지 노드 Site", "MATCH (s:MP:Site) RETURN count(s)", 15),
    ("출토 미확인 2줄 안 넣음", """MATCH (h:MP:Heritage)-[:FOUND_AT]->() WHERE h.name IN
       ['경주 황룡사 구층목탑 금동찰주본기', '경주 남산 장창곡 석조미륵여래삼존상'] RETURN count(h)""", 0),
]

fail = 0
for name, cy, want in CHECKS:
    got = one(cy)
    fail += got != want
    print(f"{'PASS' if got == want else 'FAIL'}  {name}: {got} (기대 {want})")

print("\n[참고 분포]")
print("C01 종목별", rows("MATCH (h:MP:Heritage {buddhist:true}) RETURN h.designation, count(*) AS n ORDER BY n DESC"))
print("C05 시대별", rows("MATCH (:MP:Heritage)-[f:FROM_PERIOD {primary:true}]->(d:MP:Dynasty) RETURN d.name, count(*) AS n ORDER BY n DESC"))
print("Q03 시대별", rows("""MATCH (h:MP:Heritage)-[:HAS_DISPUTE]->(:MP:Dispute), (h)-[:FROM_PERIOD {primary:true}]->(d:MP:Dynasty)
                        RETURN d.name, count(DISTINCT h) ORDER BY d.name"""))
print("Q05 사찰", [r[0] for r in rows("""MATCH (t:MP:Temple)<-[:BELONGS_TO]-(:MP:Heritage)-[:IN_CATEGORY]->(:MP:Category {name:'탑'}),
       (t)<-[:BELONGS_TO]-(b:MP:Heritage) OPTIONAL MATCH (b)-[:IN_CATEGORY]->(c:MP:Category)
       WITH t, b, c WHERE (c.path STARTS WITH '유물/불교조각' AND c.name <> '귀부이수') OR b.has_buddha_statue = true
       RETURN DISTINCT t.name ORDER BY t.name""")])
# C04 채점: 그래프의 김유신 관계(LLM 추출 CSV 적재분) vs 김태희 Gold Set 8건(좁게 = scope 핵심 5건)
import csv
from pathlib import Path
GOLD = next(p for p in (Path(__file__).parent / "전달받음" / "전달_김태희_1216" / "C04_김유신_GoldSet_8건.csv",
                        Path(__file__).parent.parent / "전달_김태희_1216" / "C04_김유신_GoldSet_8건.csv") if p.exists())
G = list(csv.DictReader(open(GOLD, encoding="utf-8-sig")))
got = set(rows("MATCH (h:MP:Heritage)-[r]->(:MP:Person {name:'김유신'}) RETURN h.id, type(r)"))
got_narrow = {(i, r) for i, r in got if r != "MENTIONS_PERSON"}  # 좁게: 언급은 정답·예측 양쪽에서 뺌 (김태희 12/16)
for label, got, gold in [("8건", got, {(g["heritage_id"], g["relation"]) for g in G}),
                         ("좁게 5건", got_narrow, {(g["heritage_id"], g["relation"]) for g in G if g["scope"] == "핵심"})]:
    hit = len(got & gold)
    print(f"C04 채점({label}): 맞춤 {hit}/{len(gold)}, 그래프 {len(got)}건",
          f"| P {hit / len(got):.2f} R {hit / len(gold):.2f}" if got else "| 인물_유산.csv 적재 전")
print(f"\n모드 {'raw' if RAW else 'enriched'} | FAIL {fail}건")
d.close()
