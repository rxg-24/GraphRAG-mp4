"""실행 결과 비교 (LLM 호출 없음). 기준: 04_평가/ref13_analyst.csv (분석자 판정, 사람 Gold 아님 · 프롬프트에 쓰지 않음)"""
import csv, json, sys
from collections import Counter
from . import V2_DIR

def load(d, name):
    p = V2_DIR / d / name
    if not p.exists():
        return []
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def tgt(r):
    if r["relation"] == "PARTICIPATED_IN":
        return f"{r['person_name']}|{r['event']}"
    if r["relation"] in ("DAMAGED_IN", "REBUILT_AFTER", "RELATED_TO_EVENT"):
        return r["event"]
    if r["relation"] == "HAS_DISPUTE":
        return "무덤 주인"
    return r["person_name"]

def keyset(rows):
    return {(r["heritage_name"], r["relation"], tgt(r)) for r in rows}

def main(runs, ref_file="ref13_analyst.csv", out_name="step07b_compare.json"):
    with open(V2_DIR / "04_평가" / ref_file, encoding="utf-8-sig") as f:
        ref = list(csv.DictReader(f))
    must = {(r["heritage_name"], r["relation"], r["target"]) for r in ref if r["kind"] == "must"}
    mustnot = {(r["heritage_name"], r["relation"], r["target"]) for r in ref if r["kind"] == "must_not"}
    allowed = {(r["heritage_name"], r["relation"], r["target"]) for r in ref if r["kind"] == "allowed"}
    res = {}
    scope = {r["heritage_name"] for r in ref}               # 기준표에 있는 유산만 센다(폴더에 다른 유산이 섞여 있어도)
    for label, d in runs:
        acc, rev, fail = [[r for r in load(d, n) if r["heritage_name"] in scope]
                          for n in ("accepted.csv", "review.csv", "evidence_fail_and_rejected.csv")]
        A = keyset(acc)
        summ = json.loads((V2_DIR / d / "summary.json").read_text(encoding="utf-8"))
        res[label] = {"dir": d, "accepted": len(acc), "review": len(rev), "failed": len(fail),
                      "needs_review": sum(r["relation"] == "NEEDS_REVIEW" for r in rev),
                      "must_hit": sorted(must & A), "must_miss": sorted(must - A), "wrong(must_not)": sorted(mustnot & A), "allowed_hit": sorted(allowed & A),
                      "unlisted(기준표 밖 — 원문 대조 필요)": sorted(A - must - mustnot - allowed),
                      "keys": A, "summary": summ,
                      "fail_checks": dict(Counter(r["check"].split("(")[0] for r in fail)),
                      "review_checks": dict(Counter(r["check"].split("(")[0] for r in rev))}
    labels = [l for l, _ in runs]
    base, new = res[labels[0]], res[labels[-1]]
    lost = sorted((base["keys"] - new["keys"]) - mustnot)
    gained = sorted(new["keys"] - base["keys"])
    out = {l: {k: v for k, v in r.items() if k != "keys"} for l, r in res.items()}
    out["lost_from_first_to_last(정상 관계 손실 후보)"] = lost
    out["gained_first_to_last"] = gained
    out["ref_counts"] = {"must": len(must), "must_not": len(mustnot)}
    print(json.dumps(out, ensure_ascii=False, indent=1, default=list))
    return out

if __name__ == "__main__":
    args = sys.argv[1:]
    ref, out = "ref13_analyst.csv", "step07b_compare.json"
    if args and args[0].startswith("--ref="):
        ref = args.pop(0).split("=", 1)[1]
        out = "compare_" + ref.replace(".csv", ".json")
    runs = [tuple(a.split("=", 1)) for a in args]
    o = main(runs, ref, out)
    (V2_DIR / "outputs" / out).write_text(json.dumps(o, ensure_ascii=False, indent=1, default=list), encoding="utf-8")
