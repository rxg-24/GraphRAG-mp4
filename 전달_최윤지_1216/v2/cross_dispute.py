"""교차 유산 이설 후처리 (LLM 호출 없음 · P3 출력 계약 변경 없음)
설명문별 추출(HAS_DISPUTE)은 '이 유산(출처)'의 이설만 낸다. 그 근거의 alternative(원문 그대로 검증된 대안 무덤·장소)나
근거 문장이 **데이터에 있는 다른 유산 이름**을 가리키면, 그 유산(대상)의 무덤 주인에도 다른 견해가 있다는 뜻이므로
대상 유산에 교차 이설 후보를 만든다. 출처와 대상은 항상 따로 적는다.

  python -m v2.cross_dispute <출력폴더> [...] --out outputs/<이름>.csv

판정 규칙(일반 규칙 — 유산 이름 하드코딩 없음)
- 대상 후보 = alternative 안에 나오는 다른 유산 이름(전체 이름 또는 '경주 '를 뗀 이름, 3자 이상), 없으면 근거 문장 안의
  다른 유산 이름 가운데 '…을/를 [출처 왕] 무덤·능으로 보는 견해' 꼴에서 '…' 자리에 오는 것.
- 대상이 출처 자신이면 제외. 대상이 무덤류(왕실무덤·무덤 분류 또는 이름에 릉·묘·총·고분)가 아니면 '장소'로만 기록하고 이설 후보로 세지 않는다.
- kind는 정하지 않는다(대상 쪽에서의 유형은 사람이 정함). status='후보(사람 확인 필요)'.
"""
import argparse
import csv
import re

from . import V2_DIR
from .pipeline import load_heritage

TOMB = re.compile(r"릉|묘|총|고분|무덤")


def _short(n):
    return re.sub(r"^경주\s*", "", n or "")


def candidates(rows, heritage):
    by_id = {h["id"]: h for h in heritage}
    names = sorted(((h["id"], h["ccbaMnm1"], _short(h["ccbaMnm1"])) for h in heritage), key=lambda x: -len(x[2]))
    out = []
    for r in rows:
        if r["relation"] != "HAS_DISPUTE":
            continue
        src = r["heritage_id"]
        alt, ev = r.get("alternative", "") or "", r.get("evidence", "") or ""
        hits, where = [], ""
        for hid, full, short in names:
            if hid == src or len(short) < 3:
                continue
            if full in alt or short in alt:
                hits.append(hid)
                where = "alternative"
        if not hits:
            for hid, full, short in names:
                if hid != src and len(short) >= 3 and re.search(re.escape(short) + r"(을|를)\s?[^.]{0,20}(무덤|능|릉)으로\s?(보|추정)", ev):
                    hits.append(hid)
                    where = "evidence"
        for hid in dict.fromkeys(hits):
            t = by_id[hid]
            is_tomb = t.get("mcodeName") in ("왕실무덤", "무덤") or bool(TOMB.search(t["ccbaMnm1"]))
            out.append({"target_heritage_id": hid, "target_name": t["ccbaMnm1"], "source_heritage_id": src,
                        "source_name": r["heritage_name"], "matched_in": where, "source_kind": r.get("role", ""),
                        "alternative": alt, "evidence": ev, "target_is_tomb": is_tomb,
                        "status": "후보(사람 확인 필요)" if is_tomb else "장소 언급(이설 후보 아님)"})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    rows = []
    for d in a.dirs:
        p = V2_DIR / d / "accepted.csv"
        if p.exists():
            rows += list(csv.DictReader(open(p, encoding="utf-8-sig")))
    out = candidates(rows, load_heritage())
    cols = ["target_heritage_id", "target_name", "source_heritage_id", "source_name", "matched_in", "source_kind",
            "alternative", "evidence", "target_is_tomb", "status"]
    with open(V2_DIR / a.out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(out)
    for r in out:
        print(r["source_name"], "→", r["target_name"], "|", r["matched_in"], "|", r["status"])
    print("candidates", len(out))


if __name__ == "__main__":
    main()
