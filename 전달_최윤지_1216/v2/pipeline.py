"""독립 실행 추출 파이프라인 (노트북 밖 개발·평가용). 노트북 제출본은 스타터 4-1/4-2/4-3로 돈다.

  python -m v2.pipeline estimate --ids ID1,ID2 ...     # 호출 없이 대상·토큰 추정
  python -m v2.pipeline run --ids ... --confirm-llm    # 실제 LLM 호출 (승인 후에만)
  python -m v2.pipeline validate --raw outputs/<run>/raw.jsonl   # 저장된 원본 출력만 다시 검증(호출 없음)

LLM 설정은 스타터 🔒 셀과 같다: gpt-6-luna, reasoning_effort="none", temperature=0, structured output(Extracted), max_concurrency=8.
"""
import argparse
import csv
import datetime as dt
import json
import sys

from . import ROOT, V2_DIR
from .prompts import EXTRACT_SYSTEM
from .schema import Extracted, COMMON_COLUMNS
from .validate import Validator

DATA = ROOT / "_data"
OUT_ROOT = V2_DIR / "outputs"
MODEL = {"model": "gpt-6-luna", "reasoning_effort": "none", "temperature": 0}


def load_heritage():
    return json.loads((DATA / "heritage_raw.json").read_text(encoding="utf-8"))


def select(heritage, ids=None, limit=None):
    """스타터 4-2와 같은 순서: content가 있는 유산을 원본 순서대로"""
    targets = [h for h in heritage if h.get("content")]
    if ids:
        want = set(ids)
        targets = [h for h in targets if h["id"] in want]
    return targets[:limit] if limit else targets


def make_extractor():
    """스타터 4-1/🔒 LLM 셀과 같은 체인. langchain이 없는 환경에서는 ImportError"""
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_openai import ChatOpenAI
    llm = ChatOpenAI(**MODEL)
    return ChatPromptTemplate.from_messages(
        [("system", EXTRACT_SYSTEM), ("human", "[유산] {name}\n[설명문]\n{content}")]
    ) | llm.with_structured_output(Extracted)


def save_raw(targets, results, path, run_id):
    """정규화 전 LLM 출력을 그대로 저장 (근거 검사에서 버려질 것까지 전부)"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for h, res in zip(targets, results):
            dump = res.model_dump() if hasattr(res, "model_dump") else res
            f.write(json.dumps({"run_id": run_id, "heritage_id": h["id"], "heritage_name": h["ccbaMnm1"],
                                "output": dump}, ensure_ascii=False) + "\n")
    return path


def read_raw(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def validate_all(targets, results, run_id, source="llm", validator=None):
    v = validator or Validator()
    agg = {"accepted": [], "review": [], "failed": []}
    for h, res in zip(targets, results):
        triples = res.triples if hasattr(res, "triples") else (res or {}).get("triples", [])
        out = v.run(h, triples, source=source, run_id=run_id)
        for k in agg:
            agg[k] += out[k]
    return agg


def write_outputs(agg, out_dir, meta):
    out_dir.mkdir(parents=True, exist_ok=True)
    seen_cols = []
    for r in agg["accepted"] + agg["review"] + agg["failed"]:     # V3.2: 모든 행의 열(roles·dup_kind·years 등)을 빠짐없이
        seen_cols += [c for c in r if c not in seen_cols]
    cols = COMMON_COLUMNS + [c for c in seen_cols if c not in COMMON_COLUMNS]
    for name, rows in [("accepted", agg["accepted"]), ("review", agg["review"]), ("evidence_fail_and_rejected", agg["failed"])]:
        with open(out_dir / f"{name}.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow({k: (json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v) for k, v in r.items()})
    # 공통 출력(신예림 Baseline과 비교용): 사람 관계만, 공통 8컬럼
    with open(out_dir / "person_common.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COMMON_COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows([r for r in agg["accepted"] if r["person_name"]])
    summary = {**meta, **{k: len(v) for k, v in agg.items()},
               "evidence_fail": sum(1 for r in agg["failed"] if r["check"].startswith("evidence_not_in_content"))}
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def estimate(targets):
    """호출 수·토큰 추정. 한국어는 토크나이저에 따라 글자당 약 0.7~1.3토큰으로 폭을 둔다(실측 아님)"""
    sys_chars = len(EXTRACT_SYSTEM) + len(json.dumps(Extracted.model_json_schema(), ensure_ascii=False))
    content_chars = sum(len(h["ccbaMnm1"]) + len(h["content"]) + 20 for h in targets)
    n = len(targets)
    lo_in, hi_in = int((sys_chars * n + content_chars) * 0.7), int((sys_chars * n + content_chars) * 1.3)
    lo_out, hi_out = n * 150, n * 900          # 트리플 0~6개 × 항목당 약 150토큰
    return {"calls": n, "system_chars": sys_chars, "content_chars": content_chars,
            "input_tokens_range": [lo_in, hi_in], "output_tokens_range": [lo_out, hi_out]}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["estimate", "run", "validate"])
    ap.add_argument("--ids", default="")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--confirm-llm", action="store_true", help="실제 LLM 호출. 승인 없이 쓰지 않는다")
    ap.add_argument("--raw")
    a = ap.parse_args(argv)
    ids = [x for x in a.ids.split(",") if x]
    targets = select(load_heritage(), ids or None, a.limit)

    if a.cmd == "estimate":
        print(json.dumps({"targets": [h["ccbaMnm1"] for h in targets], **estimate(targets)}, ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "validate":
        raw = read_raw(a.raw)
        hmap = {h["id"]: h for h in load_heritage()}
        ts = [hmap[r["heritage_id"]] for r in raw]
        run_id = raw[0]["run_id"] if raw else "empty"
        agg = validate_all(ts, [r["output"] for r in raw], run_id)
        print(write_outputs(agg, OUT_ROOT / f"{run_id}_revalidated", {"run_id": run_id, "targets": len(ts)}))
        return 0
    if not a.confirm_llm:
        print("실제 LLM 호출은 --confirm-llm이 있어야 합니다(팀장 승인 후). 지금은 아무것도 호출하지 않았습니다.")
        return 2
    run_id = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    extractor = make_extractor()
    results = extractor.batch([{"name": h["ccbaMnm1"], "content": h["content"]} for h in targets],
                              config={"max_concurrency": 8})
    out_dir = OUT_ROOT / run_id
    save_raw(targets, results, out_dir / "raw.jsonl", run_id)
    agg = validate_all(targets, results, run_id)
    print(write_outputs(agg, out_dir, {"run_id": run_id, "targets": len(targets), **MODEL}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
