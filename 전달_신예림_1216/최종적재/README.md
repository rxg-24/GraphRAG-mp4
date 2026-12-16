# 최종 적재본 (유산–인물 관계, 12/16)

| 파일 | 내용 |
|---|---|
| `최종_인물유산.csv` | **적재용.** 386행, 인물 221명, 유산 169건. 칸: heritage_id / heritage_name / person_name / mention / relation / role / evidence / source |
| `최종_변경로그.csv` | role을 ③ 표 이름에 맞춰 바꾼 9행 + 확인이 필요한 2행 |
| `병합_인물유산.csv` | 중간 결과: rule_v2 + 윤지님 LLM 단독(`01_LLM단독`) 병합 원출력 |
| `병합_검토.csv` | 병합 때 생긴 충돌·중복·rule이 뺀 쌍 목록 (53행) |
| `병합_넣을쌍.csv` | 검토 후 넣기로 정한 쌍: 계림–탈해왕 |

## 만든 방법
1. `merge_rule_llm.py`: rule_v2 136행 + LLM 단독 560행 병합
   - 21명 relation 충돌 16건은 모두 rule이 ③ 기준에 맞아 rule을 남김(예: 태종무열왕릉비 HONORS 기념 / LLM은 BURIES)
   - rule이 연호로 뺀 쌍 9건 중 계림–탈해왕만 넣음. 황룡사지–선덕여왕은 LLM도 '재위 시기 언급'이라 기준(창건 발원)과 달라 넣지 않음
2. `make_final.py`: 21명은 1의 결과, 21명 밖은 윤지님 통합 결과(`전달_최윤지_1216/02_통합/heritage_person_relations.csv`)를 씀
   - role을 ③ 표에 맞춤: MENTIONS_PERSON → 언급, 서원·서당·사당·부조묘 추모 → 제향, 정려비·묘비 추모 → 기념

```
python merge_rule_llm.py "...\heritage_raw.json" rule_v2_인물유산.csv "...\01_LLM단독\heritage_person_relations.csv"
python make_final.py    "...\heritage_raw.json" 병합_인물유산.csv "...\02_통합\heritage_person_relations.csv"
```

## 확인한 것
- 근거 문장 386/386 원문과 일치 (공백만 빼고 글자 그대로, 스타터 4-2 방식)
- 21명 부분을 정답셋으로 채점: 쌍 F1 0.993 / 관계·관계+role 0.989. 틀린 3행은 황룡사지–선덕여왕(빠짐), 천관사지–김유신(relation 다름, 2행으로 잡힘)
- 한 쌍에 관계 2개: 상춘헌 고택–이덕록(거주·건립), 육의당–최계종(창건·거주). 윤지님이 근거가 따로 있어 남긴 것

## 남은 확인
- `BURIES / 무덤 부속` 2행(종덕재정당–조계룡, 금곡사지원광법사부도탑–원광): ③ 표에 없는 조합. 윤지님 판단 필요
- 21명 밖 role 이름(조성·건립·중건·글씨·편찬 등)은 ③ 표보다 세분돼 있음. 그대로 둠
- 사건·이설·인물–사건 파일은 윤지님 `02_통합` 것을 그대로 씀 (이 폴더에는 없음)
