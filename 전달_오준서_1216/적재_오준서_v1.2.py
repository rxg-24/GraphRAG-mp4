"""1차 정형 적재 v1.2 (오준서) — heritage_raw.json + 시트 매핑(시대 정리·기관명 정리·유산별 예외·사찰 정리·불교 범위)
시트 기준: 12/16 14:42판 ('외부 지식'·'연도 종류' 열 추가, 사찰 정리 아래 2차 표 추가)
실행: 수업 폴더(.env 있는 곳) 아래에서
  python 적재_오준서_v1.2.py                  → enriched (외부 지식 포함, 기본)
  python 적재_오준서_v1.2.py --mode raw       → raw (세 탭에서 '외부 지식' TRUE인 행의 외부 값을 빼고 원본만)
매번 1차 라벨(:MP Heritage·Category·Dynasty·Century·Org·Temple)만 지우고 다시 넣음 → 몇 번 돌려도 결과 같음.
수업 그래프(MP 라벨 없음)는 건드리지 않음. 2차 노드(Person·Event·Dispute)는 남지만 유산과의 관계가 끊기므로 2차를 다시 실행
"""
import argparse, csv, json, os, re
from datetime import date
from pathlib import Path
from dotenv import load_dotenv, find_dotenv
from neo4j import GraphDatabase

BASE = Path(__file__).parent
_ap = argparse.ArgumentParser(); _ap.add_argument("--mode", choices=["enriched", "raw"], default="enriched")
MODE = _ap.parse_args().mode
load_dotenv(find_dotenv(usecwd=True))
driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", os.environ["NEO4J_PASSWORD"]))

def q(cypher, **p):
    with driver.session() as s:
        return [r.data() for r in s.run(cypher, **p)]

def load(cypher, rows, batch=200):
    for i in range(0, len(rows), batch):
        q(cypher, rows=rows[i:i + batch])

def yes(v):
    """시트 체크박스: xlsx 변환은 '1'/'0', 구글 시트 CSV 내보내기는 'TRUE'/'FALSE'"""
    return str(v).strip().upper() in ("1", "1.0", "TRUE")

def sheet(name):
    rows = list(csv.reader(open(BASE / "매핑" / name, encoding="utf-8-sig")))
    return [dict(zip(rows[0], r)) for r in rows[1:] if r and r[0]]

RAW_JSON = next(p for p in (BASE / "_data" / "heritage_raw.json", BASE.parent / "_data" / "heritage_raw.json") if p.exists())
H = json.load(open(RAW_JSON, encoding="utf-8"))

# ── 매핑표 ─────────────────────────────────────────
NO_PERIOD = {"(빈 값)", "해당 없음(지질시대)"}
period = {("" if r["원본 값"] == "(빈 값)" else r["원본 값"]): r for r in sheet("시대_정리.csv")}
exception = {r["유산 id"]: r for r in sheet("유산별_예외.csv")}
orgmap = {r["원본 값"]: r for r in sheet("기관명_정리.csv") if r.get("처리")}  # 아래쪽 '처리 기준' 설명 줄 제외
if MODE == "raw":  # 외부 자료로 정한 기관 값(합침·소유 구분·기관 종류·소속)을 빼고 원본 이름 그대로
    for k, r in orgmap.items():
        if yes(r.get("외부 지식")):
            orgmap[k] = {**r, "정리 이름(제안)": k, "소유 구분": "미상", "기관 종류": "미상",
                         "상위 기관 (소속)": "", "처리": "그대로"}

# 사찰 정리 탭(정재우): 위 114줄 표만. 왼쪽 7열이 유산 목록, 오른쪽은 요약표라서 id 모양인 줄만 사용.
# 아래 '■ 사찰 2차 정리' 표는 열 구성이 달라(id·명칭·판정·사찰·관계) 여기서 읽지 않음
_t = list(csv.reader(open(BASE / "매핑" / "사찰_정리.csv", encoding="utf-8-sig")))
_t = _t[:next((i for i, r in enumerate(_t) if r and r[0].startswith("■")), len(_t))]
temple = {r[0]: {"temple": r[2], "rel": r[3]} for r in _t[1:] if r and r[0][:2].isdigit() and r[3] != "잇지 않음"}
# 사찰 상태: 오른쪽 요약표의 I열(사찰 이름)과 Q열(현존/절터/미상)을 짝지어 읽음 (정재우 12/16 15:30 확정: 13·41·4)
temple_status = {r[8]: r[16] for r in _t[1:] if len(r) > 16 and r[16] in ("현존", "절터", "미상")}

def centuries(text):
    """유산별 예외 탭의 세기 글: '9~10세기'→[9,10]"""
    out = []
    for a, b in re.findall(r"(\d+)(?:\s*~\s*(\d+))?", text or ""):
        out += list(range(int(a), int(b or a) + 1))
    return out

def num(v):
    return int(float(v)) if v else None

def period_centuries(p):
    """시대 정리 탭의 세기 시작~끝. 두 시점 문서(메모 '문서 두 개')는 사이 세기를 채우지 않음"""
    a, b = num(p["세기 시작"]), num(p["세기 끝"])
    if a is None:
        return []
    if "문서 두 개" in p["메모"]:
        return sorted({a, b})
    return list(range(a, b + 1))

def orgs(raw):
    """원본 소유자/관리자 값 → [(정리 이름, 공동여부)]. 개인(익명)·미상은 노드 안 만듦"""
    r = orgmap.get(raw.strip()) if raw else None
    if not r:
        return []
    joint = "공동" in r["처리"]
    names = r["정리 이름(제안)"].split(" + ") if r["처리"] == "둘로 나눔" else [r["정리 이름(제안)"]]
    if r["처리"] == "둘로 나눔":
        joint = True
    return [(n, joint) for n in names if n not in ("개인(익명)", "개인", "(미상)")]

# 불교 범위: 김태희 탭 확정 C01=140 (분류 칸 136 + 원문 판정 포함 6 − 분류만 불교인 비석 받침 2)
BUD_CATS = {"불교공예", "불교조각", "불교회화"}
BUD_EXTRA = {"경주 불국사 연화교 및 칠보교", "경주 불국사 청운교 및 백운교", "경주 구 서경사",
             "경주기림사소장유물", "경주 백운암 목조보살좌상 및 복장유물", "경주 남산 탑곡 제1사지 마애조상군"}
BUD_EXCLUDE = {"경주 서악동 귀부", "성덕왕릉귀부"}

def buddhist(h, path):
    if h["ccbaMnm1"] in BUD_EXCLUDE:
        return False
    return bool(BUD_CATS & set(path)) or path[1:3] == ["종교신앙", "불교"] or h["ccbaMnm1"] in BUD_EXTRA

# 정재우 Q05 팀 결정: 석굴암 석굴은 분류가 '불전'이지만 본존불이 있어 불상으로 셈
HAS_STATUE = {"경주 석굴암 석굴"}

# ── 행 만들기 ───────────────────────────────────────
rows, cats = [], {}
stat = {"좌표0→빈값": 0, "분류 빈칸 있음": 0, "공동 소유": 0, "개인(익명) 소유자": 0, "시대 없음": 0}
for h in H:
    path = [h[k].strip() for k in ("gcodeName", "bcodeName", "mcodeName", "scodeName") if h[k].strip()]
    if len(path) < 4:
        stat["분류 빈칸 있음"] += 1
    for lv in range(len(path)):                       # 분류 계층: 경로 전체를 키로 (같은 이름 다른 부모 구분)
        cats["/".join(path[:lv + 1])] = {"path": "/".join(path[:lv + 1]), "name": path[lv], "level": lv + 1,
                                         "parent": "/".join(path[:lv]) or None}
    lon, lat = float(h["longitude"]), float(h["latitude"])
    if lon == 0 or lat == 0:
        stat["좌표0→빈값"] += 1
        lon = lat = None
    d = h["ccbaAsdt"]
    raw_p = h["ccceName"].strip()
    p = period[raw_p]
    ex = exception.get(h["id"])
    dyn = ex["최종 시대"] if ex else p["시대"]
    span = ex["추가 연결 시대 (걸침)"] if ex else p["걸침 시대"]
    src = ex or p
    cent = centuries(ex["세기"]) if ex else period_centuries(p)
    # 왕·재위년 열은 2차 Person과 섞이지 않게 1차에서 뺌. 유산별 예외도 연도 시작/끝/종류를 열 이름으로 읽음
    extra = {"estimated": False if ex else yes(p["추정"]),
             "yearFrom": num(src["연도 시작"]), "yearTo": num(src["연도 끝"]),
             "year_type": src["연도 종류"] or None, "external": yes(src["외부 지식"]),
             "precision": None if ex else (p["정밀도"] or None), "basis": src["근거"] or None}
    if MODE == "raw" and extra["external"]:  # 외부 지식으로 채운 세기·연도는 빼고 시대만 남김
        cent = []
        extra.update(yearFrom=None, yearTo=None, year_type=None)
    periods = [] if dyn in NO_PERIOD else [{"name": dyn, "span": bool(span), "primary": True, **extra}]
    if span:
        periods.append({"name": span, "span": True, "primary": False, **extra})
    if not periods:
        stat["시대 없음"] += 1
    owners = orgs(h["ccbaPoss"])
    if any(j for _, j in owners):
        stat["공동 소유"] += 1
    anon = orgmap.get(h["ccbaPoss"].strip(), {}).get("정리 이름(제안)") == "개인(익명)"
    if anon:
        stat["개인(익명) 소유자"] += 1
    rows.append({
        "id": h["id"], "name": h["ccbaMnm1"], "nameHanja": h["ccbaMnm2"], "designation": h["ccmaName"],
        "designatedAt": date(int(d[:4]), int(d[4:6]), int(d[6:8])), "lon": lon, "lat": lat,
        "address": h["ccbaLcad"], "quantity": h["ccbaQuan"], "rawPeriod": raw_p, "content": h["content"] or None,
        "anon": anon,
        "periodSource": "유산별 예외" if ex else "시대 정리",
        "buddhist": buddhist(h, path), "hasStatue": h["ccbaMnm1"] in HAS_STATUE,
        "cat": "/".join(path) if path else None,
        "temple": temple.get(h["id"]),
        "periods": periods, "centuries": cent,
        "owners": [{"name": n, "joint": j} for n, j in owners],
        "admins": [{"name": n, "joint": j} for n, j in orgs(h["ccbaAdmin"])],
    })

org_rows = [{"name": r["정리 이름(제안)"], "ownership_type": r["소유 구분"], "org_type": r["기관 종류"],
             "parent": r["상위 기관 (소속)"] or None}
            for r in orgmap.values() if r["처리"] not in ("노드로 합치지 않음", "노드 만들지 않음", "둘로 나눔")]
org_rows.append({"name": "울산시", "ownership_type": "지자체", "org_type": "행정기관", "parent": None})  # '경주시/울산시' 둘로 나눔
# 상위 기관인데 탭에 자기 행이 없는 기관(경상북도교육청) → 노드를 만들어 PART_OF가 빠지지 않게.
# 소유 구분·기관 종류는 같은 외부 지식 행(화랑교육원 R86)과 같은 값으로 채움 (12/16)
PARENT_ONLY = {"경상북도교육청": ("지자체", "교육기관")}
org_rows += [{"name": n, "ownership_type": PARENT_ONLY[n][0], "org_type": PARENT_ONLY[n][1], "parent": None}
             for n in sorted({o["parent"] for o in org_rows if o["parent"]} - {o["name"] for o in org_rows})]

# ── 적재 ───────────────────────────────────────────
if __name__ == "__main__":
    for label, prop in [("Heritage", "id"), ("Category", "path"), ("Dynasty", "name"),
                        ("Century", "n"), ("Org", "name"), ("Temple", "name")]:
        q(f"CREATE CONSTRAINT mp_{label}_{prop} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE")
    # 1차 라벨만 지움 — 2차(Person·Event·Dispute) 노드는 남고, 끊긴 2차 관계는 적재_2차_틀.py를 다시 돌려 붙임
    q("""MATCH (n:MP) WHERE n:Heritage OR n:Category OR n:Dynasty OR n:Century OR n:Org OR n:Temple
         CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 500 ROWS""")

    load("""UNWIND $rows AS r MERGE (c:Category {path: r.path}) SET c:MP, c.name = r.name, c.level = r.level""",
         list(cats.values()))
    load("""UNWIND $rows AS r MATCH (c:Category {path: r.path}), (p:Category {path: r.parent})
            MERGE (c)-[:SUB_OF]->(p)""", [c for c in cats.values() if c["parent"]])
    load("""UNWIND $rows AS r MERGE (o:Org {name: r.name}) SET o:MP, o.ownership_type = r.ownership_type, o.org_type = r.org_type""",
         org_rows)
    load("""UNWIND $rows AS r MATCH (o:Org {name: r.name}), (p:Org {name: r.parent}) MERGE (o)-[:PART_OF]->(p)""",
         [o for o in org_rows if o["parent"]])

    load("""
    UNWIND $rows AS r
    MERGE (h:Heritage {id: r.id})
    SET h:MP, h.name = r.name, h.nameHanja = r.nameHanja, h.designation = r.designation,
        h.designatedAt = r.designatedAt, h.address = r.address, h.quantity = r.quantity,
        h.rawPeriod = r.rawPeriod, h.buddhist = r.buddhist,
        h.has_buddha_statue = CASE WHEN r.hasStatue THEN true ELSE null END, h.content = r.content,
        h.owner_ownership_type = CASE WHEN r.anon THEN '민간' ELSE null END,
        h.owner_org_type = CASE WHEN r.anon THEN '개인' ELSE null END,
        h.location = CASE WHEN r.lon IS NULL THEN null
                          ELSE point({longitude: r.lon, latitude: r.lat}) END
    WITH h, r
    CALL (h, r) { MATCH (c:Category {path: r.cat}) MERGE (h)-[:IN_CATEGORY]->(c) }
    CALL (h, r) { UNWIND r.periods AS p
      MERGE (d:Dynasty {name: p.name}) SET d:MP
      MERGE (h)-[f:FROM_PERIOD]->(d)
      SET f.span = p.span, f.primary = p.primary, f.estimated = p.estimated, f.yearFrom = p.yearFrom,
          f.yearTo = p.yearTo, f.year_type = p.year_type, f.external = p.external,
          f.precision = p.precision, f.basis = p.basis,
          f.raw = r.rawPeriod, f.source = r.periodSource }
    CALL (h, r) { UNWIND r.centuries AS n
      MERGE (c:Century {n: n}) SET c:MP, c.name = toString(n) + '세기'
      MERGE (h)-[:IN_CENTURY]->(c) }
    CALL (h, r) { UNWIND r.owners AS o
      MATCH (g:Org {name: o.name}) MERGE (h)-[x:OWNED_BY]->(g) SET x.joint = o.joint }
    CALL (h, r) { UNWIND r.admins AS o
      MATCH (g:Org {name: o.name}) MERGE (h)-[x:MANAGED_BY]->(g) SET x.joint = o.joint }
    """, rows)
    load("""UNWIND $rows AS r MERGE (t:Temple {name: r.name}) SET t:MP, t.temple_status = r.status""",
         [{"name": n, "status": temple_status.get(n)} for n in sorted({v["temple"] for v in temple.values()})])
    load("""UNWIND $rows AS r MATCH (h:Heritage {id: r.id}), (t:Temple {name: r.temple})
            FOREACH (_ IN CASE WHEN r.rel = '지금 있는 곳' THEN [1] ELSE [] END | MERGE (h)-[:BELONGS_TO]->(t))
            FOREACH (_ IN CASE WHEN r.rel = '원래 있던 곳' THEN [1] ELSE [] END | MERGE (h)-[:ORIGINALLY_AT]->(t))""",
         [{"id": k, **v} for k, v in temple.items()])
    print(f"모드: {MODE} | 전처리 통계:", stat)
    driver.close()
