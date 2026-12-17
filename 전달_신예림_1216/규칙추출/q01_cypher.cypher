// Q01. 병자호란과 관련된 인물은 누구이고, 그 인물과 관련된 다른 유산은?
// 기대 답: 최진립 → 육의당, 충의당 / 손종로 → 없음 / 억부 → 없음 (Q01_정답.csv)
// 빈 목록도 답이다(병자호란 인물이지만 다른 유산이 없음). WHERE h IS NOT NULL을 넣으면 손종로·억부가 빠지므로 넣지 않는다.
//
// 스키마 (오준서 1차 적재, 12/16 확인 — 방향 있음)
//   유산 → 인물: (h:MP:Heritage)-[:BURIES|LIVED_IN|BUILT_BY|HONORS|WRITTEN_BY|RELIC_OF|MENTIONS_PERSON]->(p:MP:Person)
//   인물 → 사건: (p:MP:Person)-[:PARTICIPATED_IN]->(e:MP:Event {name:'병자호란'})
//   유산 → 사건: (h:MP:Heritage)-[:RELATED_TO_EVENT {role:'공훈'}]->(e:MP:Event)
//   인물 노드 키는 person_id('mp:' + 대표 이름)이지만, 쿼리에서는 p.name으로 찾는다.
//
// '다른 유산'에서는 병자호란 유산(RELATED_TO_EVENT로 이어진 유산)을 뺀다.
// 다른 유산 쪽에는 MENTIONS_PERSON도 넣는다: 육의당은 최진립과 언급으로만 이어져 있음
//   (원문 "정무공 최진립과 함께 의병을 일으켜").

// [안 B] 인물–사건 관계(PARTICIPATED_IN)로 찾기 — 기본
MATCH (p:MP:Person)-[:PARTICIPATED_IN]->(e:MP:Event {name: '병자호란'})
OPTIONAL MATCH (h:MP:Heritage)-[:BURIES|LIVED_IN|BUILT_BY|HONORS|WRITTEN_BY|RELIC_OF|MENTIONS_PERSON]->(p)
  WHERE NOT (h)-[:RELATED_TO_EVENT]->(e)          // 병자호란 유산 자신은 뺀다
RETURN p.name AS person, collect(DISTINCT h.name) AS other_heritages
ORDER BY person;

// [안 A] 유산 → 사건 경로로 찾기 (PARTICIPATED_IN이 없을 때)
// 병자호란 유산 → 인물 단계에서는 MENTIONS_PERSON(단순 언급)을 뺀다.
//   최진립 신도비의 "'태종무열왕릉비'를 포함한 신라 석조미술의 영향" 때문에 무열왕이 끼는 것을 막으려고.
// MATCH (h1:MP:Heritage)-[:RELATED_TO_EVENT]->(e:MP:Event {name: '병자호란'})
// MATCH (h1)-[:BURIES|LIVED_IN|BUILT_BY|HONORS|WRITTEN_BY|RELIC_OF]->(p:MP:Person)
// WITH e, collect(DISTINCT p) AS persons
// UNWIND persons AS p
// OPTIONAL MATCH (h2:MP:Heritage)-[:BURIES|LIVED_IN|BUILT_BY|HONORS|WRITTEN_BY|RELIC_OF|MENTIONS_PERSON]->(p)
//   WHERE NOT (h2)-[:RELATED_TO_EVENT]->(e)
// RETURN p.name AS person, collect(DISTINCT h2.name) AS other_heritages
// ORDER BY person;
