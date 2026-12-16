# -*- coding: utf-8 -*-
"""
정답셋과 추출 결과 비교 (P / R / F1)
실행: python evaluate.py 정답셋_rule21명.csv rule_인물유산.csv [rule_v2_인물유산.csv ...]
     결과 파일을 여러 개 주면 나란히 비교한다. 틀린 행은 평가_틀린행_<파일이름>.csv로 저장.

세 단계로 맞았는지 본다
  ① 쌍     : (유산, 인물)이 맞나 — 인물을 제대로 찾았나
  ② 관계   : (유산, 인물, relation)이 맞나
  ③ 관계+role: (유산, 인물, relation, role)까지 맞나
P(정밀도) = 맞은 것 / 결과 수,  R(재현율) = 맞은 것 / 정답 수,  F1 = 둘의 조화평균
"""
import csv
import sys

sys.stdout.reconfigure(errors="replace")


def read(path):
    return list(csv.DictReader(open(path, encoding="utf-8-sig")))


def keys(rows, level):
    if level == "쌍":
        return {(r["heritage_id"], r["person_name"]) for r in rows}
    if level == "관계":
        return {(r["heritage_id"], r["person_name"], r["relation"]) for r in rows}
    return {(r["heritage_id"], r["person_name"], r["relation"], r["role"]) for r in rows}


def prf(gold, pred):
    tp = len(gold & pred)
    p = tp / len(pred) if pred else 0
    r = tp / len(gold) if gold else 0
    f = 2 * p * r / (p + r) if p + r else 0
    return tp, p, r, f


def main(gold_path, pred_paths):
    gold_rows = read(gold_path)
    names = {r["heritage_id"]: r["heritage_name"] for r in gold_rows}
    print(f"정답셋: {len(gold_rows)}행\n")
    print(f"{'파일':<24}{'단계':<10}{'맞음':>5}{'결과':>5}{'정답':>5}{'P':>7}{'R':>7}{'F1':>7}")
    for path in pred_paths:
        pred_rows = read(path)
        names.update({r["heritage_id"]: r["heritage_name"] for r in pred_rows})
        for level in ("쌍", "관계", "관계+role"):
            g, p = keys(gold_rows, level), keys(pred_rows, level)
            tp, P, R, F = prf(g, p)
            print(f"{path[:23]:<24}{level:<10}{tp:>5}{len(p):>5}{len(g):>5}{P:>7.3f}{R:>7.3f}{F:>7.3f}")
        # 관계+role 기준으로 틀린 행 저장
        g, p = keys(gold_rows, "관계+role"), keys(pred_rows, "관계+role")
        out = [["정답에만(놓침)", names.get(k[0], ""), *k] for k in sorted(g - p)] + \
              [["결과에만(오탐)", names.get(k[0], ""), *k] for k in sorted(p - g)]
        out_path = "평가_틀린행_" + path.replace(".csv", "") + ".csv"
        with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["구분", "heritage_name", "heritage_id", "person_name", "relation", "role"])
            w.writerows(out)
        print(f"{'':<24}→ 틀린 행 {len(out)}개: {out_path}\n")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("사용법: python evaluate.py 정답셋.csv 결과1.csv [결과2.csv ...]")
        sys.exit(1)
    main(sys.argv[1], sys.argv[2:])
