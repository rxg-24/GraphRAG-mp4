"""이설(HAS_DISPUTE) 평가 — STEP07-D 공식 기준 (LLM 호출 없음)
  python -m v2.eval_dispute <출력폴더> [...] [--gold 01_이설/gold_dispute_31.csv] [--out outputs/x.json]

1) 이설 유무: 왕실무덤 31건 전부가 분모. Positive=이설 O(17: 통합 수준, 교차 2건 포함 / 설명문 수준 15), Negative=제외+이설 X(14 / 16). 숫자는 gold 파일에서 계산.
   예측 Positive = 그 유산의 HAS_DISPUTE가 accepted. review는 미적재(Negative 예측)로 세고 개수만 따로.
   Precision·Recall·F1·Accuracy와 혼동행렬(TP·FP·FN·TN), 묶음별(이설 O / 제외 / 이설 X) 적재 수.
2) 이설 유형: TP 가운데 kind(role)가 gold kind와 '글자 그대로' 같은 비율(kind 정확도),
   그리고 Positive 중 '발견 + 유형 일치' 비율. 의문 ≠ 사서 기록 차이(서로 다른 유형으로 채점).
- 31건 범위 밖 예측은 점수에 넣지 않고 out_of_scope로 따로.
- 실행되지 않은 유산(출력 폴더에 없는 31건 대상)은 not_run으로 표시하고, 31건이 다 돌지 않았으면
  official=False(부분 결과)로 표시한다 — 부분 결과를 공식 지표로 보고하지 않는다.
- 민감도: 효공왕릉처럼 gold 비고가 '경계'인 유산을 뺀 결과를 sensitivity로 따로(공식 아님).
"""
import argparse
import csv
import json
from collections import Counter

from . import V2_DIR


def _read(d, name):
    p = V2_DIR / d / f"{name}.csv"
    return list(csv.DictReader(open(p, encoding="utf-8-sig"))) if p.exists() else []


def _metrics(gold, pred):
    pos = {i for i, g in gold.items() if g["label"] == "이설 O"}
    neg = set(gold) - pos
    tp, fp = len(pred & pos), len(pred & neg)
    fn, tn = len(pos - pred), len(neg - pred)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    acc = (tp + tn) / len(gold) if gold else 0.0
    return {"n": len(gold), "positive": len(pos), "negative": len(neg),
            "confusion": {"TP": tp, "FP": fp, "FN": fn, "TN": tn},
            "precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4), "accuracy": round(acc, 4)}


def evaluate(dirs, gold_path="01_이설/gold_dispute_31.csv", boundary_ids=("13-37-0001830000000",),
             level="description", overlay_path="04_평가/dispute_cross_overlay.csv", cross_path=""):
    """level=description: 설명문별 추출 성능 — 대상 유산 자기 설명문에 이설이 없는 교차 이설 대상은 Negative로 본다.
       level=integrated : 그래프 통합 후 판정 — 교차 이설 대상도 Positive. 예측 = 자기 HAS_DISPUTE ∪ 교차 후보(무덤) 대상."""
    gold = {g["id"]: dict(g) for g in csv.DictReader(open(V2_DIR / gold_path, encoding="utf-8-sig"))}
    ov = list(csv.DictReader(open(V2_DIR / overlay_path, encoding="utf-8-sig"))) if overlay_path and (V2_DIR / overlay_path).exists() else []
    for o in ov:
        g = gold.get(o["target_heritage_id"])
        if not g:
            continue
        if level == "integrated":
            g["label"], g["kind"] = o["label_integrated"], (o["kind_integrated"] or "(미정)")
        elif o["own_text_dispute"] == "False":
            g["label"], g["kind"] = "이설 X(자기 설명문 기준)", ""
    acc, rev, ran = [], [], set()
    for d in dirs:
        acc += _read(d, "accepted")
        rev += _read(d, "review")
        raw, per = V2_DIR / d / "raw.jsonl", V2_DIR / d / "per_heritage.json"
        if raw.exists():
            ran.update(json.loads(l)["heritage_id"] for l in open(raw, encoding="utf-8") if l.strip())
        elif per.exists():                          # 재검증 폴더(raw 없음)
            ran.update(x["heritage_id"] for x in json.loads(per.read_text(encoding="utf-8")))
    disp = [r for r in acc if r["relation"] == "HAS_DISPUTE"]
    pred_kind = {}
    for r in disp:
        pred_kind.setdefault(r["heritage_id"], r["role"])
    pred = set(pred_kind)
    cross_used = []
    if level == "integrated" and cross_path and (V2_DIR / cross_path).exists():
        for c in csv.DictReader(open(V2_DIR / cross_path, encoding="utf-8-sig")):
            if c["status"].startswith("후보") and c["target_heritage_id"] not in pred:
                pred_kind[c["target_heritage_id"]] = (c.get("source_kind") or "").strip() or "(교차·미정)"
                cross_used.append(f"{c['source_name']}→{c['target_name']}")
        pred = set(pred_kind)
    review_disp = Counter(r["heritage_id"] for r in rev if r["relation"] == "HAS_DISPUTE")
    in_scope = {i: g for i, g in gold.items() if i in ran}
    res = {"level": level, "cross_predictions_used": cross_used,
           "official": len(in_scope) == len(gold), "ran": len(in_scope), "of": len(gold),
           "not_run": sorted(g["name"] for i, g in gold.items() if i not in ran),
           "presence": _metrics(in_scope, pred & set(in_scope)),
           "by_group": {lab: {"n": sum(1 for g in in_scope.values() if g["label"] == lab),
                              "accepted": sum(1 for i, g in in_scope.items() if g["label"] == lab and i in pred),
                              "review_only": sum(1 for i, g in in_scope.items() if g["label"] == lab and i not in pred and review_disp[i])}
                        for lab in ("이설 O", "제외", "이설 X")},
           "out_of_scope": sorted({r["heritage_name"] for r in disp if r["heritage_id"] not in gold})}
    tps = [i for i in pred & set(in_scope) if in_scope[i]["label"] == "이설 O" and in_scope[i]["kind"] != "(미정)"]
    res["kind_undecided_excluded"] = sorted(g["name"] for g in in_scope.values() if g["kind"] == "(미정)")
    kind_ok = [i for i in tps if pred_kind[i] == in_scope[i]["kind"]]
    pos_n = sum(1 for g in in_scope.values() if g["label"] == "이설 O" and g["kind"] != "(미정)")
    res["kind"] = {"tp": len(tps), "kind_correct": len(kind_ok),
                   "kind_accuracy_among_tp": round(len(kind_ok) / len(tps), 4) if tps else None,
                   "found_and_kind_correct_over_positive": f"{len(kind_ok)}/{pos_n}",
                   "rate": round(len(kind_ok) / pos_n, 4) if pos_n else None,
                   "pairs(gold→pred)": dict(Counter(f"{in_scope[i]['kind']}→{pred_kind[i]}" for i in tps))}
    res["errors"] = {"FP": sorted(in_scope[i]["name"] for i in pred & set(in_scope) if in_scope[i]["label"] != "이설 O"),
                     "FN": sorted(g["name"] for i, g in in_scope.items() if g["label"] == "이설 O" and i not in pred),
                     "kind_mismatch": sorted(f"{in_scope[i]['name']}({in_scope[i]['kind']}→{pred_kind[i]})" for i in tps if i not in kind_ok)}
    sens = {i: g for i, g in in_scope.items() if i not in boundary_ids}
    res["sensitivity_without_boundary(공식 아님)"] = _metrics(sens, pred & set(sens))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--gold", default="01_이설/gold_dispute_31.csv")
    ap.add_argument("--out", default="")
    ap.add_argument("--level", choices=["description", "integrated"], default="description")
    ap.add_argument("--overlay", default="04_평가/dispute_cross_overlay.csv")
    ap.add_argument("--cross", default="", help="v2.cross_dispute 결과 CSV (integrated에서만)")
    a = ap.parse_args(argv)
    res = evaluate(a.dirs, a.gold, level=a.level, overlay_path=a.overlay, cross_path=a.cross)
    txt = json.dumps(res, ensure_ascii=False, indent=1)
    if a.out:
        (V2_DIR / a.out).write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
