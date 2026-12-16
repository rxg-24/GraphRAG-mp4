"""Read-only STEP08 checks. Python 3.10+ standard library only."""
import ast
import csv
import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main():
    hs = json.loads((HERE.parent / "_data/heritage_raw.json").read_text(encoding="utf-8-sig"))
    data = {r["id"]: r for r in hs}
    checked = rows(HERE / "04_평가/processed.csv")
    assert {r["id"] for r in checked} == {k for k, h in data.items() if (h["content"] or "").strip()}
    assert len(checked) == 356
    for group, counts in [("01_LLM단독", (560, 15, 25, 13)), ("02_통합", (368, 18, 24, 17))]:
        seen = set()
        for kind, count in zip(("heritage_person", "heritage_event", "person_event", "heritage_dispute"), counts):
            records = rows(HERE / group / (kind + "_relations.csv"))
            assert len(records) == count, (kind, len(records))
            for r in records:
                i = r["heritage_id"]
                assert data[i]["ccbaMnm1"] == r["heritage_name"]
                src = data[r.get("source_heritage_id", i)]["content"]
                ev = "".join(r["evidence"].split())
                assert ev and ev in "".join(src.split()), (i, kind)
                if group == "01_LLM단독":
                    assert r["source"] == "llm"
                else:
                    key = (i, r["relation"], r.get("person_name"), r.get("event"))
                    assert key not in seen and r["evidence"] in src, key
                    seen.add(key)
        print(group, sum(counts), "OK")
    review = rows(HERE / "03_검토/merge_review_full.csv")
    assert len(review) == 33 and all(r["auto_load"] == "False" for r in review)
    assert len(rows(HERE / "03_검토/pending.csv")) == 74
    for p in (HERE / "v2").glob("*.py"):
        ast.parse(p.read_text(encoding="utf-8-sig"))
    frozen = json.loads((HERE / "동결/sha256.json").read_text(encoding="utf-8-sig"))
    for file in ("validate.py", "dispute_rules.py", "cross_dispute.py", "prompt.txt", "schema_v31.json"):
        path = next(HERE.rglob(file))
        assert hashlib.sha256(path.read_bytes()).hexdigest() == frozen[file], file
    for doc in HERE.glob("*.md"):
        for ref in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8-sig")):
            if not ref.startswith("https://"):
                assert (HERE / ref).exists(), ref
    print("coverage, reviews, source syntax, frozen files, links OK")


if __name__ == "__main__":
    main()
