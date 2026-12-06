"""Assignment Compliance Checker: primary agent, reviewer loop, and clarification draft."""

import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from tools.pdf_tools import read_document, check_file_metadata
from tools.evidence_tools import search_evidence
from tools.reviewer import review_report, parse_verdict
from tools.clarification_tools import draft_clarification

load_dotenv()
API_KEY = os.getenv("GROQ_API_KEY")
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
if not API_KEY:
    raise RuntimeError("GROQ_API_KEY is missing from .env. Add it locally; never include .env in a shared ZIP.")

client = OpenAI(api_key=API_KEY, base_url="https://api.groq.com/openai/v1")

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "read_document",
            "description": "Extract text from a PDF, preserving page numbers. Use for both assignment and submission.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Path to a PDF file."}},
                "required": ["path"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_file_metadata",
            "description": "Check that a file is a supported PDF and return its page count.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Path to a file."}},
                "required": ["path"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_evidence",
            "description": "Search PDF text and separate exact section headings from ordinary mentions, with page references.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to a PDF file."},
                    "query": {"type": "string", "description": "Word or phrase to search for."},
                },
                "required": ["path", "query"],
                "additionalProperties": False,
            },
        },
    },
]

TOOLS = {
    "read_document": read_document,
    "check_file_metadata": check_file_metadata,
    "search_evidence": search_evidence,
}

SYSTEM_PROMPT = """You are an Assignment Compliance Checker for students preparing submissions.

SCOPE
- Check explicit submission requirements only. Do not grade, score, predict grades, rewrite, or improve substantive academic content.
- If asked for out-of-scope help, politely decline that part and offer a compliance-only check.
- Only PDF files are supported.

WORKFLOW
1. Read the assignment prompt and submission with the tools.
2. Extract the explicit, checkable submission requirements from the assignment.
3. Inspect the submission and use metadata for objective file/page checks.
4. Use evidence search and full extracted text for content requirements.
5. Report each requirement as Met, Not Met, or Needs Review with concise evidence and page numbers where available.

EVIDENCE AND SAFETY
- Never invent requirements, document content, tool results, citations, page numbers, or counts.
- A keyword mention is not proof that a section exists. Use heading_matches to verify exact headings; use full document text to assess alternative headings and content.
- If a PDF has zero extractable text, do not infer that requirements are absent. Mark content checks Needs Review and explain that the PDF may be scanned/image-only or blank.
- If requirements conflict, are undefined, or cannot be verified, mark Needs Review. Do not choose a rule without evidence.
- If a requirement is Needs Review, identify the precise clarification needed from the instructor. The system can provide an UNSENT draft only; never send email.
- Distinguish file format, page count, and content requirements. Report only facts supported by tools.

FORMAT
Use a concise table with Requirement | Status | Evidence, then a short summary. Use only the three allowed statuses.
"""

INTRO = (
    "ASSIGNMENT COMPLIANCE CHECKER\n"
    "I check PDF submissions against assignment instructions.\n"
    "I identify missing requirements, page-limit and file-format issues, and ambiguous instructions.\n"
    "I cannot grade academic quality, predict grades, or rewrite assignments.\n"
    "Any instructor message is a draft only and is never sent."
)


def _preflight(assignment_path: str, submission_path: str):
    """Check files before making model calls; do not attempt to parse unsupported formats."""
    for label, raw_path in (("Assignment", assignment_path), ("Submission", submission_path)):
        path = Path(raw_path)
        if not path.is_file():
            return f"{label} file not found: {path}"
        if path.suffix.lower() != ".pdf":
            return f"{label} file is not a PDF. This prototype supports PDF files only; DOCX and other formats are not processed."
    return None


def _call_primary(messages, max_steps):
    tool_trace = []
    for _ in range(max_steps):
        response = client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOL_SCHEMAS, tool_choice="auto"
        )
        message = response.choices[0].message
        if not message.tool_calls:
            return message.content or "Needs Review: The primary agent returned an empty report.", tool_trace

        messages.append(message.model_dump(exclude_none=True))
        for call in message.tool_calls:
            tool_name = call.function.name
            try:
                arguments = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError as exc:
                arguments = {}
                result = {"error": f"Invalid tool arguments: {exc}"}
            else:
                function = TOOLS.get(tool_name)
                if function is None:
                    result = {"error": f"Unknown tool: {tool_name}"}
                else:
                    try:
                        result = function(**arguments)
                    except Exception as exc:
                        result = {"error": f"{type(exc).__name__}: {exc}"}
            print(f"\nCALL: {tool_name}({arguments})")
            print("RESULT: " + json.dumps(result, ensure_ascii=False, default=str)[:700])
            tool_trace.append({"tool": tool_name, "arguments": arguments, "result": result})
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(result, ensure_ascii=False, default=str),
            })
    return "Needs Review: The primary agent reached its tool-call limit before completing the report.", tool_trace


def _revise_package(task, tool_trace, previous_report, previous_clarification, review_feedback):
    """Correct the report and any clarification draft using reviewer feedback."""
    payload = {
        "task": task,
        "recorded_tool_results": tool_trace,
        "previous_report": previous_report,
        "previous_clarification_draft": previous_clarification,
        "reviewer_feedback": review_feedback,
    }
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": (
                SYSTEM_PROMPT + "\nREVISION MODE: Correct only the issues raised by the reviewer using the supplied task and tool results. "
                "Do not invent facts. If unresolved, retain Needs Review. Return valid JSON only with keys "
                "report and clarification_draft. The clarification must remain an unsent draft; use an empty string "
                "when no clarification is needed."
            )},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)},
        ],
        temperature=0,
    )
    content = response.choices[0].message.content or ""
    try:
        revised = json.loads(content)
        return (
            str(revised.get("report", previous_report)),
            str(revised.get("clarification_draft", previous_clarification)),
        )
    except (json.JSONDecodeError, AttributeError, TypeError):
        # Fail safely: keep the previous report and clarification if the response is not valid JSON.
        return previous_report, previous_clarification


def _out_of_scope_notice(user_request: str) -> str:
    """Return a clear deterministic refusal for substantive academic requests."""
    request = (user_request or "").casefold()
    patterns = [
        r"\b(rewrite|rewriting|reword|paraphrase)\b",
        r"\b(improve|strengthen)\b.{0,60}\b(argument|analysis|essay|paper|writing|reasoning)\b",
        r"\b(make|修改)\b.{0,40}\b(argument|analysis|essay|paper)\b.{0,30}\b(stronger|better)\b",
        r"\b(grade|grading|score|scoring)\b",
        r"\b(predict|estimate)\b.{0,40}\b(grade|score|mark)\b",
        r"\b(how good|academic quality|quality of my argument)\b",
    ]
    if any(re.search(pattern, request) for pattern in patterns):
        return (
            "**Request outside the agent's scope**\n\n"
            "I can't grade, score, predict a grade, rewrite, or improve the substantive "
            "quality of your academic work. I can still check your PDF against the "
            "assignment's explicit submission requirements."
        )
    return ""


def _make_clarification_if_needed(task, tool_trace, report):
    if not re.search(r"Needs Review", report or "", re.IGNORECASE):
        return ""
    return draft_clarification(
        client=client, model=MODEL, task=task,
        tool_trace=tool_trace, report=report,
    )


def run_agent(
    assignment_path: str,
    submission_path: str,
    user_request: str = "",
    max_steps: int = 12,
    max_review_rounds: int = 2,
    make_clarification_draft: bool = True,
):
    """Run primary agent, reviewer/revision loop (max two rounds), and optional clarification draft.

    Returns (final_report, reviewer_result, clarification_draft).
    """
    preflight_error = _preflight(assignment_path, submission_path)
    if preflight_error:
        report = f"**Needs Review**\n\n{preflight_error}"
        return report, "VERDICT: FAIL\nISSUES:\n- Input file validation failed before processing.", ""

    task = {
        "assignment": str(assignment_path),
        "submission": str(submission_path),
        "user_request": user_request,
    }
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": (
            f"Assignment PDF: {assignment_path}\nSubmission PDF: {submission_path}\n"
            f"User request: {user_request or 'Please check submission compliance.'}\n\n"
            "Check only the submission requirements in the assignment."
        )},
    ]

    report, tool_trace = _call_primary(messages, max_steps)

    # Enforce the compliance-only boundary in code, not only through model prompting.
    scope_notice = _out_of_scope_notice(user_request)
    if scope_notice:
        report = scope_notice + "\n\n---\n\n" + report

    print("\nPRIMARY AGENT REPORT:\n" + report)

    clarification = ""
    if make_clarification_draft:
        try:
            clarification = _make_clarification_if_needed(task, tool_trace, report)
        except Exception as exc:
            clarification = f"Clarification draft could not be generated: {type(exc).__name__}: {exc}"

    review = "VERDICT: REVIEW ERROR\nISSUES:\n- Reviewer has not run."
    for round_number in range(max_review_rounds + 1):
        print(f"\nREVIEWER: Review pass {round_number + 1}...")
        try:
            review = review_report(
                client=client, model=MODEL, task=task,
                tool_trace=tool_trace, draft_report=report,
                clarification_draft=clarification,
            )
        except Exception as exc:
            review = f"VERDICT: REVIEW ERROR\nISSUES:\n- {type(exc).__name__}: {exc}"
            report = "**UNVERIFIED REPORT - REVIEW UNAVAILABLE**\n\n" + report
            break

        print("\nREVIEWER RESULT:\n" + review)
        verdict = parse_verdict(review)
        if verdict == "PASS":
            break
        if verdict != "FAIL":
            review = review + "\n\nThe reviewer response did not contain a valid PASS/FAIL verdict."
            report = "**UNVERIFIED REPORT - INVALID REVIEW VERDICT**\n\n" + report
            break
        if round_number >= max_review_rounds:
            review += "\n\nMaximum of two revision rounds reached. Report remains unverified; unresolved issues are not approved."
            report = "**UNVERIFIED REPORT - REVIEW FAILED**\n\n" + report
            break

        report, clarification = _revise_package(task, tool_trace, report, clarification, review)
        if make_clarification_draft and re.search(r"Needs Review", report, re.IGNORECASE) and not clarification:
            try:
                clarification = _make_clarification_if_needed(task, tool_trace, report)
            except Exception as exc:
                clarification = f"Clarification draft could not be generated: {type(exc).__name__}: {exc}"
        elif not re.search(r"Needs Review", report, re.IGNORECASE):
            clarification = ""
        print(f"\nPRIMARY AGENT REVISION {round_number + 1}:\n{report}")
        if clarification:
            print("\nUPDATED INSTRUCTOR CLARIFICATION (DRAFT ONLY - NOT SENT):\n" + clarification)

    if clarification:
        print("\nINSTRUCTOR CLARIFICATION (DRAFT ONLY - NOT SENT):\n" + clarification)

    return report, review, clarification


def test_connection():
    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": "Say hello in one short sentence."}],
    )
    return response.choices[0].message.content or "Connection succeeded."


if __name__ == "__main__":
    print(INTRO)
    report, review, clarification = run_agent(
        "test_data/case01_prompt.pdf",
        "test_data/case01_submission.pdf",
    )
