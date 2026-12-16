// Q01. 병자호란과 관련된 인물은 누구이고, 그 인물과 관련된 다른 유산은?
// 기대 답: 최진립 → 육의당, 충의당 / 손종로 → 추가 없음
// ※ 라벨·관계 이름은 1차 적재(오준서) 스키마가 확정되면 맞춰 고칠 것.
//   관계 방향을 아직 모르므로 방향 없이 (-[]-) 씀.

// [안 A] 사건 노드가 있을 때: 유산 → 병자호란 → 인물 → 다른 유산
MATCH (e:MP:Event {name: '병자호란'})-[:RELATED_TO_EVENT]-(h1:MP:Heritage)
WITH e, collect(DISTINCT h1) AS war_heritages
UNWIND war_heritages AS h1
// 병자호란 유산 → 인물: MENTIONS_PERSON(단순 언급)은 뺀다
//   (최진립 신도비의 "'태종무열왕릉비'를 포함한 신라 석조미술의 영향" 때문에 무열왕이 끼는 것 방지)
MATCH (h1)-[:BURIES|HONORS|LIVED_IN|BUILT_BY|WRITTEN_BY|RELIC_OF]-(p:MP:Person)
WITH war_heritages, collect(DISTINCT p) AS persons
UNWIND persons AS p
OPTIONAL MATCH (p)-[:BURIES|HONORS|LIVED_IN|BUILT_BY|WRITTEN_BY|RELIC_OF|MENTIONS_PERSON]-(h2:MP:Heritage)
WHERE NOT h2 IN war_heritages               // 병자호란 유산 자신은 뺀다
RETURN p.name AS person, collect(DISTINCT h2.name) AS other_heritages
ORDER BY person;

// [안 B] 인물–사건 관계(PARTICIPATED_IN)가 있을 때
// MATCH (p:MP:Person)-[:PARTICIPATED_IN]-(:MP:Event {name: '병자호란'})
// OPTIONAL MATCH (p)-[r]-(h:MP:Heritage)
// WHERE NOT (h)-[:RELATED_TO_EVENT]-(:MP:Event {name: '병자호란'})
// RETURN p.name AS person, collect(DISTINCT h.name) AS other_heritages;
