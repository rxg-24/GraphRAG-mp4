# GraphRAG 미니 프로젝트 — 경주 문화유산

경주 국가유산 358건으로 Neo4j 지식 그래프를 만들고, 그 위에서 GraphRAG로 질문에 답하는 미니 프로젝트예요.

## 구성
- **데이터:** `_data/heritage_raw.json` (국가유산 358건 원문), 청크·임베딩
- **온톨로지:** `온톨로지_v2.md`
  - 노드: Heritage, Category, Dynasty, Century, Org, Temple, Person, Event
  - 관계: IN_CATEGORY, FROM_PERIOD, OWNED_BY/MANAGED_BY, BELONGS_TO, BURIES, HONORS 등
- **노트북:** `미니프로젝트_스타터.ipynb` (적재 → 검증 → GraphRAG 질의)
- **역량 질문:** `역량질문_답과_설계.md`

## 실행
1. Neo4j를 실행해요(Docker, `bolt://localhost:7687`).
2. 상위 폴더의 `.env`에 `NEO4J_PASSWORD`를 넣어요.
3. 스타터 노트북을 위에서부터 차례로 실행해요.

팀 노드는 모두 `:MP` 라벨을 붙여서 수업용 그래프와 구분해요.

## 주요 결과
- C01 불교 관련 유산: **140건**
- C04 김유신 관련 유산: 8건. 그래프에 넣지 않고, LLM 추출 결과를 채점하는 정답표로만 써요.
- 근거 검증: 원문 대조 시 호환용 한자(U+F900–FAFF) 때문에 NFKC 정규화가 필요해요.
