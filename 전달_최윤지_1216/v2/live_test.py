"""승인된 소규모 실제 LLM 테스트 (STEP07). 유산마다 1회 호출, 실패 시 최대 1회만 다시 시도.

  python -m v2.live_test --ids <id,...> --tag <이름> --confirm-llm

- 체인은 스타터 4-1/🔒 셀과 같다: ChatPromptTemplate(system=EXTRACT_SYSTEM) | ChatOpenAI(gpt-6-luna, reasoning_effort=none, temperature=0)
  .with_structured_output(Extracted). 토큰을 재려고 include_raw=True만 더했다(요청 내용은 같고 반환 모양만 다르다).
- 4-2 판정을 그대로 다시 계산한다(squash 공백 제거, ok = evidence.strip() and squash(ev) in squash(content)).
- .env는 읽기만 하고 키 값은 어디에도 출력·저장하지 않는다.
"""
import argparse
import inspect
import json
import re
import sys
import time

from . import ROOT, V2_DIR
from .pipeline import MODEL, load_heritage, select, write_outputs
from .prompts import EXTRACT_SYSTEM
from .schema import Extracted
from .validate import Validator, VALIDATOR_VERSION
from .schema import SCHEMA
import hashlib

PROMPT_SHA = hashlib.sha1(EXTRACT_SYSTEM.encode("utf-8")).hexdigest()[:12]
SCHEMA_SHA = hashlib.sha1(json.dumps(Extracted.model_json_schema(), ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]
CACHE_DIR = V2_DIR / "outputs" / "llm_cache"


def cache_key(h):
    """같은 (프롬프트, 출력 스키마, 모델 설정, 유산 설명문)이면 같은 키 → 최종 버전 결과를 전체 실행에서 다시 쓸 수 있다"""
    raw = json.dumps([PROMPT_SHA, SCHEMA_SHA, MODEL, h["id"], h["ccbaMnm1"], h["content"]], ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

squash = lambda s: re.sub(r"\s+", "", s or "")          # 스타터 🔒 4-2와 같은 줄


def build_chain():
    from dotenv import load_dotenv
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_openai import ChatOpenAI
    load_dotenv(ROOT / ".env")
    llm = ChatOpenAI(**MODEL)
    sig = inspect.signature(llm.with_structured_output)
    default_method = sig.parameters["method"].default if "method" in sig.parameters else "?"
    chain = ChatPromptTemplate.from_messages(
        [("system", EXTRACT_SYSTEM), ("human", "[유산] {name}\n[설명문]\n{content}")]
    ) | llm.with_structured_output(Extracted, include_raw=True)
    return chain, default_method


def call_one(chain, h, max_retry=1):
    attempts, err = 0, None
    while attempts <= max_retry:
        attempts += 1
        t0 = time.perf_counter()
        try:
            out = chain.invoke({"name": h["ccbaMnm1"], "content": h["content"]})
            dt = time.perf_counter() - t0
            raw = out["raw"]
            perr = out.get("parsing_error")
            parsed = out.get("parsed")
            rec = {"heritage_id": h["id"], "heritage_name": h["ccbaMnm1"], "attempts": attempts, "seconds": round(dt, 2),
                   "usage": getattr(raw, "usage_metadata", None),
                   "model_name": (getattr(raw, "response_metadata", {}) or {}).get("model_name"),
                   "finish_reason": (getattr(raw, "response_metadata", {}) or {}).get("finish_reason"),
                   "raw_content": raw.content if isinstance(raw.content, str) else json.dumps(raw.content, ensure_ascii=False),
                   "raw_tool_calls": getattr(raw, "tool_calls", None),
                   "parsing_error": repr(perr) if perr else None,
                   "parsed": parsed.model_dump() if parsed is not None else None, "error": None}
            if parsed is None and attempts <= max_retry:
                err = rec
                continue
            return rec, parsed
        except Exception as e:                      # 호출 실패: 1회만 다시
            err = {"heritage_id": h["id"], "heritage_name": h["ccbaMnm1"], "attempts": attempts,
                   "seconds": round(time.perf_counter() - t0, 2), "error": f"{type(e).__name__}: {str(e)[:500]}",
                   "parsed": None, "usage": None}
    return err, None


def starter_42(h, parsed):
    kept, dropped = [], []
    for t in (parsed.triples if parsed else []):
        ok = bool(t.evidence.strip()) and squash(t.evidence) in squash(h["content"])
        (kept if ok else dropped).append({"id": h["id"], "name": h["ccbaMnm1"], **t.model_dump()})
    return kept, dropped


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--confirm-llm", action="store_true")
    ap.add_argument("--max-retry", type=int, default=1, help="파싱 실패 시 재시도 횟수(STEP07-C: 0 — 호출 상한 고정)")
    ap.add_argument("--reuse-cache", action="store_true", help="같은 키의 저장 결과가 있으면 호출하지 않고 쓴다(기본: 쓰지 않음)")
    a = ap.parse_args(argv)
    if not a.confirm_llm:
        print("--confirm-llm 없음: 호출하지 않음")
        return 2
    ids = [x for x in a.ids.split(",") if x]
    targets = select(load_heritage(), ids)
    out_dir = V2_DIR / "outputs" / f"live_{a.tag}"
    out_dir.mkdir(parents=True, exist_ok=True)
    chain, method = build_chain()
    V = Validator()
    agg = {"accepted": [], "review": [], "failed": []}
    per, s42 = [], {"kept": 0, "dropped": 0}
    with open(out_dir / "raw.jsonl", "w", encoding="utf-8") as raw_f:
        for h in targets:
            key = cache_key(h)
            cpath = CACHE_DIR / PROMPT_SHA / f"{h['id']}_{key}.json"
            if a.reuse_cache and cpath.exists():
                rec = json.loads(cpath.read_text(encoding="utf-8"))
                parsed = Extracted(**rec["parsed"]) if rec.get("parsed") else None
                rec["from_cache"] = True
            else:
                rec, parsed = call_one(chain, h, max_retry=a.max_retry)
                rec["from_cache"] = False
                if parsed is not None:
                    cpath.parent.mkdir(parents=True, exist_ok=True)
                    cpath.write_text(json.dumps(rec, ensure_ascii=False, default=str), encoding="utf-8")
            rec.update({"cache_key": key, "prompt_sha": PROMPT_SHA, "schema_sha": SCHEMA_SHA, "validator": VALIDATOR_VERSION})
            det = ((rec.get("usage") or {}).get("input_token_details") or {})
            rec["cache_read_tokens"], rec["cache_creation_tokens"] = det.get("cache_read"), det.get("cache_creation")
            kept, dropped = starter_42(h, parsed)
            s42["kept"] += len(kept); s42["dropped"] += len(dropped)
            v = V.run(h, parsed.triples if parsed else [], source="llm", run_id=a.tag)
            for k in agg:
                agg[k] += v[k]
            # 우리 accepted ⊆ 4-2 통과분인지
            kk = {(t["relation"], t["object"], t["evidence"]) for t in kept}
            # V3.3: 근거를 넓힌 행은 LLM이 낸 원래 근거(evidence_llm)로, 규칙으로 만든 행(source≠llm)은 제외하고 본다
            subset = all((r["relation"], r["object"], r.get("evidence_llm") or r["evidence"]) in kk
                         for r in v["accepted"] if r.get("source") == "llm")
            rec.update({"starter_42_kept": len(kept), "starter_42_dropped": len(dropped),
                        "v2_accepted": len(v["accepted"]), "v2_review": len(v["review"]), "v2_failed": len(v["failed"]),
                        "accepted_subset_of_42": subset})
            raw_f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            raw_f.flush()
            per.append({k: rec.get(k) for k in ["heritage_id", "heritage_name", "attempts", "seconds", "usage", "error",
                                                 "cache_read_tokens", "cache_creation_tokens", "from_cache", "cache_key",
                                                 "parsing_error", "finish_reason", "model_name", "starter_42_kept",
                                                 "starter_42_dropped", "v2_accepted", "v2_review", "v2_failed",
                                                 "accepted_subset_of_42"]})
            print(json.dumps(per[-1], ensure_ascii=False, default=str))
    tok_in = sum((p["usage"] or {}).get("input_tokens", 0) for p in per)
    tok_out = sum((p["usage"] or {}).get("output_tokens", 0) for p in per)
    meta = {"tag": a.tag, "targets": len(targets), **MODEL, "prompt_sha": PROMPT_SHA, "schema_sha": SCHEMA_SHA,
            "validator": VALIDATOR_VERSION, "schema_version": SCHEMA.get("version"),
            "cache_read_tokens": sum(p.get("cache_read_tokens") or 0 for p in per),
            "calls_made": sum(0 if p.get("from_cache") else (p["attempts"] or 0) for p in per), "structured_output_default_method": method,
            "include_raw": True, "input_tokens": tok_in, "output_tokens": tok_out,
            "seconds_total": round(sum(p["seconds"] or 0 for p in per), 2),
            "calls": sum(p["attempts"] or 0 for p in per), "starter_42": s42}
    summary = write_outputs(agg, out_dir, meta)
    (out_dir / "per_heritage.json").write_text(json.dumps(per, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
