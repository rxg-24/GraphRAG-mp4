"""STEP07-F 평가 (LLM 호출 없음). 기준: 04_평가/ref23_step07f.csv — 분석자 참고 기준표(사람 Gold 아님, 프롬프트에 쓰지 않음).

  python -m v2.eval_step07f P2=outputs/a,outputs/b P3=outputs/c P31=outputs/d --out outputs/step07f_eval.json

- 단위: (유산, 관계, 대상) 키. PARTICIPATED_IN 대상은 '인물|사건', 사건 관계는 사건, HAS_DISPUTE는 '무덤 주인'.
- Recall = 맞힌 필수 / 필수 전체. Precision = 정답(필수∪허용) / 승인 키 전체 — 기준표에 없는 키(미판정)는 오답으로 센다(엄격).
  미판정 키는 목록으로 따로 내어 사람이 원문과 대조한다.
- 원문 근거 일치율: 승인 행 중 (스타터 4-2 기준 근거 일치) 그리고 (인물 관계면 인물 표기가 근거 안에 있음)의 비율.
"""
import csv
import json
import sys
from collections import defaultdict

from . import V2_DIR
from .compare_runs import load, tgt
from .evidence import starter_ok, in_text
from .pipeline import load_heritage

REF = V2_DIR / "04_평가" / "ref23_step07f.csv"


def load_ref(path=REF):
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    kind = {}
    for r in rows:
        k = (r["heritage_name"], r["relation"], r["target"])
        if k in kind and kind[k] != r["kind"]:
            raise ValueError(f"기준표 충돌: {k} {kind[k]} vs {r['kind']}")
        kind[k] = r["kind"]
    return rows, kind


def run_rows(dirs, scope):
    acc, rev, fail = [], [], []
    for d in dirs:
        acc += [r for r in load(d, "accepted.csv") if r["heritage_name"] in scope]
        rev += [r for r in load(d, "review.csv") if r["heritage_name"] in scope]
        fail += [r for r in load(d, "evidence_fail_and_rejected.csv") if r["heritage_name"] in scope]
    return acc, rev, fail


def evaluate(runs, ref_path=REF):
    rows, kind = load_ref(ref_path)
    scope = {r["heritage_name"] for r in rows}
    must = {k for k, v in kind.items() if v == "must"}
    content = {h["ccbaMnm1"]: h["content"] for h in load_heritage()}
    out = {"ref": str(ref_path.name), "must_total": len(must), "runs": {}}
    hit_by = {}
    for label, dirs in runs:
        acc, rev, fail = run_rows(dirs, scope)
        keys = defaultdict(list)
        for r in acc:
            keys[(r["heritage_name"], r["relation"], tgt(r))].append(r)
        cls = {k: kind.get(k, "unlabeled") for k in keys}
        hits = must & set(keys)
        correct = [k for k, c in cls.items() if c in ("must", "allowed")]
        wrong = [k for k, c in cls.items() if c == "must_not"]
        unl = [k for k, c in cls.items() if c == "unlabeled"]
        n = len(keys)
        P = len(correct) / n if n else 0.0
        R = len(hits) / len(must)
        F = 2 * P * R / (P + R) if P + R else 0.0
        ev_ok = 0
        for r in acc:
            ok = starter_ok(r["evidence"], content[r["heritage_name"]])
            if r.get("mention"):
                ok = ok and in_text(r["mention"], r["evidence"])
            ev_ok += ok
        hit_by[label] = hits
        out["runs"][label] = {
            "dirs": dirs, "accepted_rows": len(acc), "accepted_keys": n, "review_rows": len(rev), "failed_rows": len(fail),
            "must_hit": len(hits), "must_total": len(must), "recall": round(R, 4),
            "correct_keys": len(correct), "wrong_keys(must_not)": len(wrong), "unlabeled_keys": len(unl),
            "precision(미판정=오답)": round(P, 4), "f1": round(F, 4),
            "evidence_match_rate": round(ev_ok / len(acc), 4) if acc else None, "evidence_match": f"{ev_ok}/{len(acc)}",
            "derived_rows": sum(1 for r in acc if r.get("source", "llm") != "llm"),
            "evidence_extended_rows": sum(1 for r in acc if r.get("evidence_llm")),
            "must_miss": sorted("|".join(k) for k in must - hits),
            "wrong": sorted("|".join(k) for k in wrong),
            "unlabeled": sorted("|".join(k) for k in unl),
        }
    labels = [l for l, _ in runs]
    last = labels[-1]
    out["regression_vs_last"] = {l: sorted("|".join(k) for k in hit_by[l] - hit_by[last]) for l in labels[:-1]}
    out["gained_by_last"] = {l: sorted("|".join(k) for k in hit_by[last] - hit_by[l]) for l in labels[:-1]}
    return out


def main(argv):
    out_path = None
    runs = []
    for a in argv:
        if a.startswith("--out="):
            out_path = a.split("=", 1)[1]
        else:
            lab, ds = a.split("=", 1)
            runs.append((lab, ds.split(",")))
    o = evaluate(runs)
    s = json.dumps(o, ensure_ascii=False, indent=1)
    if out_path:
        (V2_DIR / out_path).write_text(s, encoding="utf-8")
    print(s)


if __name__ == "__main__":
    main(sys.argv[1:])
