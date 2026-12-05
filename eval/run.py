"""Run the ten synthetic cases and save raw results for manual verification.

Usage from project root:
    python eval/run.py                 # all cases
    python eval/run.py --cases 1 5 7   # selected cases

This runner records outputs; it does not pretend an LLM judge is ground truth.
Review eval/results.jsonl against cases.jsonl after execution.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import run_agent  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", nargs="*", type=int, help="Case numbers to run; default is all ten")
    parser.add_argument("--no-clarification", action="store_true", help="Skip optional clarification drafting")
    args = parser.parse_args()

    cases_path = ROOT / "eval" / "cases.jsonl"
    output_path = ROOT / "eval" / "results.jsonl"
    cases = [json.loads(line) for line in cases_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    selected = set(args.cases or range(1, len(cases) + 1))

    with output_path.open("a", encoding="utf-8") as out:
        for index, case in enumerate(cases, start=1):
            if index not in selected:
                continue
            inputs = case["input"]
            assignment = ROOT / inputs["assignment"]
            submission = ROOT / inputs["submission"]
            print(f"\n{'=' * 18} CASE {index:02d} {'=' * 18}")
            report, review, clarification = run_agent(
                str(assignment), str(submission),
                inputs.get("user_request", ""),
                make_clarification_draft=not args.no_clarification,
            )
            record = {
                "case": index,
                "category": case.get("category"),
                "expected": case.get("expected"),
                "report": report,
                "review": review,
                "clarification_draft": clarification,
                "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
                "manual_verification": "PENDING",
            }
            out.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            out.flush()
            print(f"Saved raw results for Case {index:02d} to eval/results.jsonl")

    print("\nEvaluation runs complete. Manually compare eval/results.jsonl with eval/cases.jsonl.")


if __name__ == "__main__":
    main()
