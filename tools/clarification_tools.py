"""Draft-only instructor clarification helper. It never sends email."""


def draft_clarification(client, model, task, tool_trace, report):
    """Create an unsent email draft for requirements marked Needs Review."""
    import json

    system = """You draft concise, polite clarification emails to an instructor.

Only draft a question about an assignment requirement that the compliance report
explicitly marks Needs Review. Use the assignment text and recorded tool results.
Do not invent course details, instructor names, deadlines, or requirements.
Do not ask the instructor to assess academic quality. Do not send the email.
Return:
To: [Instructor]
Subject: Clarification about [brief requirement]

[Short email asking one focused question and explaining the ambiguity.]

Status: DRAFT ONLY - NOT SENT
"""
    payload = {
        "task": task,
        "tool_results": tool_trace,
        "compliance_report": report,
    }
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)},
        ],
        temperature=0,
    )
    return response.choices[0].message.content or "Clarification draft could not be generated."
