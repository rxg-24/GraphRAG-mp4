"""2차 적재 v1.2 (오준서) — 시트 판정 탭(인물 별칭·이설 판정·사건 역할·불교 범위) 12/16 15:04판
1차(적재_오준서_v1.2.py)를 먼저 돌린 뒤 실행. 수업 폴더(.env 있는 곳) 아래에서
  python 적재_2차_틀.py          → 검증만 (근거 문장이 설명문에 있는지, 건수) — 그래프는 안 바뀜
  python 적재_2차_틀.py --load   → MP 2차 노드(Person·Event·Dispute)만 지우고 다시 넣음 + 유산 속성(이름 속 정보·relocated_year)
넣는 것: 이설 17(최윤지 탭, 근거는 M열 출처 유산 설명문에서 확인), 사건 46줄·사건 8개(옥석현 탭 팀 합의안, estimated 포함), 전쟁 참여 17쌍 25줄(옥석현 탭 ⑨ 17 + 최윤지 STEP09-B 다른 근거 유산 8, PARTICIPATED_IN),
        인물 21명(신예림 별칭표) + ⑨에만 나오는 인물,
        유산–인물(최윤지 추출 CSV 매핑/인물_유산.csv — 없으면 0건), 탑·불상 이름 속 정보 91(김태희)
C04 김유신 8건은 채점용 정답표(전달받음/전달_김태희_1216/C04_김유신_GoldSet_8건.csv)라 그래프에 넣지 않음.
2차 관계에는 모두 source가 붙음(판정표: '사건 역할 탭'·'이설 판정 탭', LLM: CSV의 source).
LLM 추출은 이 파일에서 하지 않음(최윤지 담당) — 추출 결과 CSV를 받아 근거 확인 후 적재만 함
"""
import csv, hashlib, json, os, re, sys, unicodedata
from collections import Counter
from pathlib import Path

BASE = Path(__file__).parent
RAW_JSON = next(p for p in (BASE / "_data" / "heritage_raw.json", BASE.parent / "_data" / "heritage_raw.json") if p.exists())
H = json.load(open(RAW_JSON, encoding="utf-8"))
HID = {h["id"]: h for h in H}
HNAME = {h["ccbaMnm1"]: h for h in H}

def tab(name):
    return list(csv.reader(open(BASE / "매핑" / name, encoding="utf-8-sig")))

def squash(s):
    """NFKC + 괄호 안 글자·공백 제거 — 판정 탭이 '영조(英祖)17년'의 한자 괄호를 빼고 옮긴 경우가 있어서"""
    s = re.sub(r"\([^)]*\)", "", unicodedata.normalize("NFKC", s or ""))
    return re.sub(r"\s+", "", s)

def in_content(h, evidence):
    """근거 문장이 설명문에 있는지. 통째로 먼저 보고, 탭에서 '…'로 줄인 곳은 조각마다 확인
    (원문 자체에 '(...景德王代...)'처럼 '...'이 든 경우가 있어 통째 확인이 먼저 — 신예림 규칙 CSV 12/16)"""
    c = squash(h["content"])
    parts = [p for p in re.split(r"…|\.\.\.", evidence) if p.strip()]
    return squash(evidence) in c or (bool(parts) and all(squash(p) in c for p in parts))

# ── 이설 (최윤지 탭): (h)-[:HAS_DISPUTE {evidence, evidence_source_id, alternative, reason}]->(:Dispute {key, topic, kind}) ──
# Dispute는 (근거 출처 유산 id, 근거 문장)마다 하나 → 17건이 16노드 공유(경애왕릉·일성왕릉, 최윤지 STEP09-B 12/16). 대안·이유는 유산마다 달라 관계에 둠
def disputes():
    out = []
    for r in tab("이설_판정.csv"):
        if len(r) > 10 and r[0][:1].isdigit() and r[6] == "이설 O":
            src = (r[12] if len(r) > 12 else "") or r[2]   # M열 근거 출처 유산 id (최윤지 12/16 4차: 일성왕릉←경애왕릉, 법흥왕릉←서악동 고분군)
            out.append({"id": r[2], "name": r[1], "dynasty": r[5], "key": src + "-" + hashlib.sha1(squash(r[9]).encode()).hexdigest()[:8], "topic": "무덤 주인",
                        "kind": r[7], "alternative": r[8] or None, "evidence": r[9], "reason": r[10],
                        "evidence_source_id": src, "ok": in_content(HID[src], r[9])})
    return out

# ── 사건 역할 (옥석현 탭 ① 판정표, ③ 팀 합의안 R59~R66) ──
# (h)-[:RELATED_TO_EVENT {role, year, fact, certainty, evidence}]->(e:Event). 역할·연도·사실이 다르면 관계를 따로 둠
EVENTS = ["임진왜란", "정유재란", "병자호란", "일제강점기", "삼국통일", "이차돈 순교", "몽골 침입", "한국전쟁"]  # ⑤ 확정 8개
SUB_EVENT = {"정유재란": "임진왜란"}     # 탭 R87: 정유재란 -[상위사건]-> 임진왜란
RELOCATED = {"숭혜전": 1794}           # 탭 R64: 이전은 관계가 아니라 유산 속성

def event_links():
    rows, out = tab("사건_역할.csv"), []
    end = next(i for i, r in enumerate(rows) if r and r[0].startswith("②"))
    for r in rows[2:end]:
        if r and r[0]:
            h = HNAME[r[2]]
            out.append({"no": int(float(r[0])), "id": h["id"], "name": r[2], "event": r[1], "role": r[3],
                        "year": int(r[4]) if r[4] else None, "fact": r[5], "certainty": r[6],
                        "result": r[8] or None, "evidence": r[9], "ok": in_content(h, r[9]),
                        "estimated": len(r) > 12 and r[12].strip().upper() in ("1", "1.0", "TRUE")})  # 'estimated (적재용)' 열
    # result 보완: 최윤지 STEP09-B(피해·함락/탈환). 유산·사건·역할·연도·근거로 맞추고, 그래도 여럿이면(경주읍성 함락→탈환) 원문 순서대로 짝지음
    seen = {}
    for r in csv.DictReader(open(BASE / "매핑" / "STEP09B_사건_결과.csv", encoding="utf-8-sig")):
        if r["result"]:
            k = (r["heritage_id"], r["event"], r["role"], r["year"])
            c = [e for e in out if (e["id"], e["event"], e["role"]) == k[:3] and (not k[3] or e["year"] == int(k[3]))
                 and squash(e["evidence"]) in squash(r["evidence"])]
            i = seen[k] = seen.get(k, -1) + 1
            c[i]["result"] = c[i]["result"] or r["result"]
    return out

# ── 전쟁 참여 (옥석현 탭 ⑨): '참여 확정'만 (p:Person)-[:PARTICIPATED_IN {role, result, merit, certainty, evidence, heritage_id}]->(e:Event)
# 보류·참여 아님·이름 없음('참여 확정 (노드 안 만듦)')은 넣지 않음. 근거는 '출처 유산' 설명문에서 확인
def participations():
    rows, out = tab("사건_역할.csv"), []
    i = next(k for k, r in enumerate(rows) if r and r[0].startswith("⑨")) + 2
    for r in rows[i:]:
        if not r or not r[0][:1].isdigit():
            break
        if r[3] == "참여 확정":
            h = HNAME[r[10]]
            out.append({"person": r[1], "event": r[2], "role": r[4], "result": r[5], "merit": r[6] == "있음",
                        "certainty": r[7], "evidence": r[8], "id": h["id"], "name": r[10], "ok": in_content(h, r[8]),
                        "source": "사건 역할 탭 ⑨"})
    # 같은 인물–사건의 다른 근거 유산(최윤지 STEP09-B 25행 중 ⑨에 없는 8행). 쌍은 17개 그대로, 관계 키에 heritage_id
    have, merit = {(a["person"], a["event"], a["id"]) for a in out}, {(a["person"], a["event"]): a["merit"] for a in out}
    for r in csv.DictReader(open(BASE / "매핑" / "STEP09B_인물_사건.csv", encoding="utf-8-sig")):
        if (r["person_name"], r["event"], r["heritage_id"]) not in have:
            h = HID[r["heritage_id"]]
            out.append({"person": r["person_name"], "event": r["event"], "role": r["role"], "result": r["result"] or None,
                        "merit": merit[(r["person_name"], r["event"])], "certainty": r["certainty"], "evidence": r["evidence"],
                        "id": h["id"], "name": r["heritage_name"], "ok": in_content(h, r["evidence"]), "source": "STEP09-B"})
    return out

# ── 인물 (신예림 탭 ① 별칭표): Person 노드만. 유산과 잇는 건 LLM 추출 ──
def strip_note(s):
    return re.sub(r"\s*\([^)]*\)", "", s).strip()

def persons():
    out, rows = [], tab("인물_별칭.csv")
    start = next(i for i, r in enumerate(rows) if r and r[0] == "대표 이름") + 1
    for r in rows[start:]:
        if r and r[0].startswith("②"):
            break
        if r and r[0]:
            out.append({"name": r[0], "ho": r[1] or None, "posthumous": r[2] or None,
                        "honorific": strip_note(r[3]) or None,
                        "aliases": [strip_note(a) for a in r[4].split(",") if strip_note(a)],
                        "personType": r[5] or None, "founder": strip_note(r[6]) or None})
    return out

def not_person_terms():
    """② 별칭으로 보면 안 되는 표기 + ②-2 인물로 뽑으면 안 되는 표기 — 추출 결과 거르는 데 씀"""
    rows, out, on = tab("인물_별칭.csv"), [], False
    for r in rows:
        if r and r[0].startswith(("②", "③")):
            on = r[0].startswith("②")
            continue
        if on and r and r[0] and r[0] != "표기":
            out.append(r[0])
    return out

# ③ 유산 이름 속 인물 → 관계 (탭 R52~R57). 관계 이름은 탭 R53 7종으로 확정(12/16). 이 규칙은 아직 적재에 쓰지 않음(최윤지 CSV와 겹침)
NAME_RULES = [("왕릉귀부", "무덤 부속"), ("왕릉", "무덤주인"), ("묘", "무덤주인"), ("신도비", "기념"), ("정려비", "기념"),
              ("비각", "기념"), ("비부", "기념"), ("비", "기념"), ("신종", "추모"), ("수고본", "저작·소유"),
              ("분재기", "저작·소유"), ("유품", "저작·소유"), ("탄강유허", "탄생지")]

# ── 이름 속 정보 (김태희 탭 6절): 탑 42 + 불상 49 = 91건, 이름 글자에서 뽑은 값 → Heritage 속성 ──
def name_info():
    rows, out = tab("불교_범위.csv"), []
    j = next(k for k, r in enumerate(rows) if r[:4] == ["번호", "유산명", "종류", "형식"])
    for r in rows[j + 1:]:
        if not r or not r[0]:
            break
        out.append({"id": HNAME[r[1]]["id"], "name": r[1], "kind": r[2], "stupa_form": r[3] or None,
                    "material": r[4] or None, "technique": r[5] or None, "deity": r[6] or None,
                    "pose": r[7].split(" — ")[0] or None})
    return out

# ── 출토지 (정재우 탭 8): '출토 확인'=확인만 (32줄·유산 31·출토지 15곳, 정재우 12/16 15:30 합의). 미확인 2줄은 넣지 않음
# (h)-[:FOUND_AT {detail, mention, evidence, basis, review, source}]->(:Site {name, group}). 관계 이름 FOUND_AT 확정(정재우 12/16 15:49). 출토지는 사찰 노드와 따로 둠 — 감은사지·불국사·무장사지도 Site
# 키는 유산 id + 출토지 짝 — 토우장식 장경호처럼 한 유산에 출토지 줄이 둘인 경우가 있음
def excavations():
    out = []
    for r in tab("출토지_정리.csv")[1:]:
        if len(r) > 12 and r[0] and r[9] == "확인":
            h = HID[r[0]]
            out.append({"id": r[0], "name": r[1], "site": r[3], "group": r[4] or None, "detail": r[5] or None,
                        "mention": r[6], "basis": r[7], "evidence": r[8], "review": r[12] == "1", "ok": in_content(h, r[8])})
    return out

# ── 유산–인물 (최윤지 LLM 추출 결과) — 공통 형식 8열 CSV: 매핑/인물_유산.csv ──
# heritage_id, heritage_name, person_name, mention(원문 표기), relation(BURIES 등), role, evidence, source
# C04 김유신 8건(김태희 Gold Set)은 채점 전용이라 그래프에 넣지 않음 → 검증_cypher_v1.2.py가 비교에 씀
# CSV 줄은 source(비면 'LLM 추출')를 관계 키로 넣음 — 같은 유산·인물·관계라도 출처가 다르면 따로 남음
# 인물_유산.csv = 신예림 최종 적재본(12/16 d63c142 386행: 8081966 기준 + 종덕재정당·원광부도 언급 2행 반영, 향단·분재기 유지 → 12/17 d90ee57 387행: 손종로정충비각–억부 HONORS 추가). source = rule / llm / rule+llm
PERSON_CSVS = [BASE / "매핑" / "인물_유산.csv"]

def person_links():
    out = []
    rows = [r for f in PERSON_CSVS if f.exists() for r in csv.DictReader(open(f, encoding="utf-8-sig"))]
    for r in rows:
        h = HID[r["heritage_id"]]
        out.append({"id": h["id"], "name": h["ccbaMnm1"], "person": r["person_name"], "rel": r["relation"],
                    "role": r["role"] or None, "scope": None, "mention": r["mention"] or None,
                    "evidence": r["evidence"], "source": r["source"] or "LLM 추출", "ok": in_content(h, r["evidence"])})
    return out

# ── 유산–유산 (신예림 9bc7567, 16행) — 8열 CSV: 매핑/유산_유산.csv ──
# heritage_id_a, heritage_name_a, heritage_id_b, heritage_name_b, relation(NEAR·INCLUDES·STYLE_RELATED_TO·KEPT_AT), role, evidence, source
# 방향 a→b, 근거는 a의 설명문에서 확인. 소속·출토지 후보는 BELONGS_TO·FOUND_AT으로 이미 있어 빠짐
HH_RELS = ["NEAR", "INCLUDES", "STYLE_RELATED_TO", "KEPT_AT"]

def heritage_links():
    out = []
    for r in csv.DictReader(open(BASE / "매핑" / "유산_유산.csv", encoding="utf-8-sig")):
        a = HID[r["heritage_id_a"]]
        out.append({"a": a["id"], "b": HID[r["heritage_id_b"]]["id"], "name": r["heritage_name_a"] + "→" + r["heritage_name_b"],
                    "rel": r["relation"], "role": r["role"], "evidence": r["evidence"], "source": r["source"],
                    "ok": r["relation"] in HH_RELS and in_content(a, r["evidence"])})
    return out

# ── 유산–사건 (옥석현 LLM 추출 결과) — 10열 CSV: 매핑/사건_LLM.csv ──
# heritage_id, heritage_name, event, role, fact, year, certainty, result, evidence, source
# 판정표 줄과 같은 RELATED_TO_EVENT에 source(비면 'LLM 추출')로 구분해 넣음. 12/17 옥석현 manual 51줄(수정본, 시기만 말하는 7줄 뺌)(시트에 없던 5개 사건). 사건 8개 밖 이름은 MATCH에서 걸러짐
EVENT_CSV = BASE / "매핑" / "사건_LLM.csv"

def event_llm_links():
    out = []
    if not EVENT_CSV.exists():
        return out
    for r in csv.DictReader(open(EVENT_CSV, encoding="utf-8-sig")):
        h = HID[r["heritage_id"]]
        out.append({"id": h["id"], "name": h["ccbaMnm1"], "event": r["event"], "role": r["role"], "fact": r["fact"],
                    "year": int(float(r["year"])) if r["year"] else None, "certainty": r["certainty"] or "확정",
                    "result": r["result"] or None, "evidence": r["evidence"], "source": r["source"] or "LLM 추출",
                    "estimated": r["certainty"] == "추정", "ok": in_content(h, r["evidence"])})
    return out

# ── 실행 ───────────────────────────────────────────
if __name__ == "__main__":
    D, E, P = disputes(), event_links(), persons()
    print(f"이설 {len(D)}건", Counter(d["dynasty"] for d in D), Counter(d["kind"] for d in D),
          "| 근거 없음:", [d["name"] for d in D if not d["ok"]])
    print(f"사건 관계 {len(E)}줄 / 유산 {len({e['id'] for e in E})}건", Counter(e["role"] for e in E),
          Counter(e["event"] for e in E), "| 근거 없음:", [(e["no"], e["name"]) for e in E if not e["ok"]])
    both = {(e["id"], e["event"]) for e in E if e["role"] == "피해"} & {(e["id"], e["event"]) for e in E if e["role"] == "중건"}
    print("팀 질문 2 (같은 임진왜란에 피해+중건):", len({i for i, ev in both if ev == "임진왜란"}),
          sorted(HID[i]["ccbaMnm1"] for i, ev in both if ev == "임진왜란"))
    print(f"인물 {len(P)}명 | 인물 아님 표기 {len(not_person_terms())}개")
    A = participations()
    print(f"전쟁 참여 {len(A)}쌍 / 인물 {len({a['person'] for a in A})}명 (별칭표에 없는 인물 {sorted({a['person'] for a in A} - {p['name'] for p in P})})",
          Counter(a["event"] for a in A), "| 근거 없음:", [(a["person"], a["name"]) for a in A if not a["ok"]])
    print("사건 추정(estimated) 줄:", [(e["no"], e["name"], e["event"]) for e in E if e["estimated"]])
    K, N = person_links(), name_info()
    print(f"유산–인물 {len(K)}건 (C04 정답표는 채점용이라 제외)", Counter(k["source"] for k in K), Counter(k["rel"] for k in K),
          "| 근거 없음:", [(k["name"], k["person"]) for k in K if not k["ok"]])
    print(f"이름 속 정보 {len(N)}건", Counter(n["kind"] for n in N), "| 재질", Counter(n["material"] for n in N))
    L = event_llm_links()
    print(f"유산–사건 LLM {len(L)}줄", Counter(l["source"] for l in L), Counter(l["role"] for l in L),
          "| 사건 목록 밖:", sorted({l["event"] for l in L} - set(EVENTS)), "| 근거 없음:", [(l["name"], l["event"]) for l in L if not l["ok"]])
    HH = heritage_links()
    print(f"유산–유산 {len(HH)}줄", Counter(h["rel"] for h in HH), "| 근거 없음·관계 밖:", [h["name"] for h in HH if not h["ok"]])
    X = excavations()
    print(f"출토지 {len(X)}줄 / 유산 {len({x['id'] for x in X})} / 출토지 {len({x['site'] for x in X})}곳",
          "| 검토 필요:", sum(x["review"] for x in X), "| 근거 없음:", [(x["name"], x["site"]) for x in X if not x["ok"]])

    if "--load" in sys.argv:
        from dotenv import load_dotenv, find_dotenv
        from neo4j import GraphDatabase
        load_dotenv(find_dotenv(usecwd=True))
        driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", os.environ["NEO4J_PASSWORD"]))
        q = lambda c, **p: driver.execute_query(c, **p)
        # Person은 수업 그래프 제약(person_key: Person.person_id)이 있어 따로 만들지 않고 person_id = 'mp:이름'으로 넣음
        for label, prop in [("Event", "name"), ("Dispute", "key"), ("Site", "name")]:
            q(f"CREATE CONSTRAINT mp_{label}_{prop} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE")
        q("MATCH (n:MP) WHERE n:Person OR n:Event OR n:Dispute OR n:Site DETACH DELETE n")
        q("""UNWIND $rows AS r MERGE (p:Person {person_id: 'mp:' + r.name}) SET p:MP, p += r""", rows=P)
        q("""UNWIND $rows AS r MERGE (e:Event {name: r}) SET e:MP""", rows=EVENTS)
        q("""UNWIND keys($m) AS k MATCH (a:MP:Event {name: k}), (b:MP:Event {name: $m[k]}) MERGE (a)-[:SUB_EVENT_OF]->(b)""",
          m=SUB_EVENT)
        q("""UNWIND $rows AS r MATCH (h:MP:Heritage {id: r.id})
             MERGE (d:Dispute {key: r.key}) SET d:MP, d.topic = r.topic, d.kind = r.kind
             MERGE (h)-[x:HAS_DISPUTE {source: '이설 판정 탭'}]->(d) SET x.evidence = r.evidence,
                   x.evidence_source_id = r.evidence_source_id, x.alternative = r.alternative, x.reason = r.reason""", rows=[d for d in D if d["ok"]])
        q("""UNWIND $rows AS r MATCH (h:MP:Heritage {id: r.id}), (e:MP:Event {name: r.event})
             MERGE (h)-[x:RELATED_TO_EVENT {role: r.role, fact: r.fact, source: '사건 역할 탭'}]->(e)
             SET x.year = r.year, x.certainty = r.certainty, x.result = r.result, x.evidence = r.evidence,
                 x.estimated = r.estimated""",
          rows=[e for e in E if e["ok"]])
        q("""UNWIND $rows AS r MATCH (h:MP:Heritage {id: r.id}), (e:MP:Event {name: r.event})
             MERGE (h)-[x:RELATED_TO_EVENT {role: r.role, fact: r.fact, source: r.source}]->(e)
             SET x.year = r.year, x.certainty = r.certainty, x.result = r.result, x.evidence = r.evidence,
                 x.estimated = r.estimated""",
          rows=[l for l in L if l["ok"]])
        q("""UNWIND $rows AS r MATCH (e:MP:Event {name: r.event})
             MERGE (p:Person {person_id: 'mp:' + r.person}) SET p:MP, p.name = r.person
             MERGE (p)-[x:PARTICIPATED_IN {source: r.source, heritage_id: r.id}]->(e)
             SET x.role = r.role, x.result = r.result, x.merit = r.merit, x.certainty = r.certainty,
                 x.evidence = r.evidence""", rows=[a for a in A if a["ok"]])
        q("""UNWIND keys($m) AS k MATCH (h:MP:Heritage {name: k}) SET h.relocated_year = $m[k]""", m=RELOCATED)
        for rel in sorted({k["rel"] for k in K}):
            q(f"""UNWIND $rows AS r MATCH (h:MP:Heritage {{id: r.id}})
                  MERGE (p:Person {{person_id: 'mp:' + r.person}}) SET p:MP, p.name = r.person
                  MERGE (h)-[x:{rel} {{source: r.source}}]->(p) SET x.role = r.role, x.scope = r.scope,
                        x.mention = r.mention, x.evidence = r.evidence""",
              rows=[k for k in K if k["rel"] == rel and k["ok"]])
        q("""UNWIND $rows AS r MATCH (h:MP:Heritage {id: r.id})
             SET h.stupa_form = r.stupa_form, h.material = r.material, h.technique = r.technique,
                 h.deity = r.deity, h.pose = r.pose""", rows=N)
        q("""UNWIND $rows AS r MATCH (h:MP:Heritage {id: r.id})
             MERGE (s:Site {name: r.site}) SET s:MP, s.group = r.group
             MERGE (h)-[x:FOUND_AT {source: '출토지 정리 탭'}]->(s)
             SET x.detail = r.detail, x.mention = r.mention, x.evidence = r.evidence, x.basis = r.basis, x.review = r.review""",
          rows=[x for x in X if x["ok"]])
        q(f"MATCH (:MP:Heritage)-[x:{'|'.join(HH_RELS)}]->(:MP:Heritage) DELETE x")
        for rel in HH_RELS:
            q(f"""UNWIND $rows AS r MATCH (a:MP:Heritage {{id: r.a}}), (b:MP:Heritage {{id: r.b}})
                  MERGE (a)-[x:{rel} {{source: r.source}}]->(b) SET x.role = r.role, x.evidence = r.evidence""",
              rows=[h for h in HH if h["rel"] == rel and h["ok"]])
        print("적재 완료")
        driver.close()
