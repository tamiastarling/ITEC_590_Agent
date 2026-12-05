"""Independent-context review of proposed assignment-compliance reports."""

import json
import re

REVIEWER_PROMPT = """You are the independent reviewer for an Assignment Compliance Checker.

Review the primary agent's draft report against the original assignment and the
recorded tool results. Do not assume the draft is correct.

Check:
1. Every requirement/status is supported by the assignment and submission evidence.
2. File type, page counts, quantities, and page references match tool results.
3. Ordinary keyword mentions are not treated as section headings.
4. Alternative headings can count only when the extracted content supports the requirement.
5. Ambiguous, conflicting, or unextractable evidence is marked Needs Review.
6. The report does not grade, score, rewrite, or improve substantive academic work.
7. Any refusal is limited to the out-of-scope request while offering compliance checking when useful.
8. If a clarification draft is provided, it asks only about the identified ambiguity, invents no details, and is clearly unsent.

A PASS means all material claims and statuses are supported and the report stays in scope.
A FAIL means one or more concrete errors need correction.

Return exactly:
VERDICT: PASS or FAIL
ISSUES:
- None

or list each specific issue, naming the claim/requirement and the evidence it contradicts.
Do not rewrite the report and do not create evidence.
"""


def parse_verdict(review_text: str) -> str:
    match = re.search(r"VERDICT\s*:\s*(PASS|FAIL)", review_text or "", re.IGNORECASE)
    return match.group(1).upper() if match else "INVALID"


def review_report(client, model, task, tool_trace, draft_report, clarification_draft=""):
    """Review a draft in a separate model call and return its text verdict."""
    payload = {
        "task": task,
        "tool_results": tool_trace,
        "draft_report": draft_report,
        "clarification_draft": clarification_draft,
    }
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": REVIEWER_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)},
        ],
        temperature=0,
    )
    return response.choices[0].message.content or "VERDICT: FAIL\nISSUES:\n- Reviewer returned an empty response."
