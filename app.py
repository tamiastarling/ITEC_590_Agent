"""Gradio interface for the Assignment Compliance Checker."""

from pathlib import Path
import os
import gradio as gr

from agent import run_agent


def check_assignment(assignment_file, submission_file, request):
    if assignment_file is None or submission_file is None:
        return "Please upload both the assignment PDF and the submission PDF.", "", ""

    assignment_path = Path(assignment_file)
    submission_path = Path(submission_file)
    if assignment_path.suffix.lower() != ".pdf" or submission_path.suffix.lower() != ".pdf":
        return "Only PDF files are supported. Please upload two PDF files.", "", ""

    try:
        report, review, clarification = run_agent(
            str(assignment_path), str(submission_path), request or "",
            max_steps=12, max_review_rounds=2, make_clarification_draft=True
        )
        return report, review, clarification
    except Exception as exc:
        return f"The check could not be completed: {type(exc).__name__}: {exc}", "", ""


with gr.Blocks(title="Assignment Compliance Checker") as demo:
    gr.Markdown("# Assignment Compliance Checker")
    gr.Markdown(
        "Check a PDF submission against an assignment prompt. This tool checks explicit submission requirements; "
        "it does not grade academic quality, predict grades, or rewrite student work. Instructor messages are drafts only."
    )
    with gr.Row():
        assignment = gr.File(label="Assignment prompt (PDF)", file_types=[".pdf"], type="filepath")
        submission = gr.File(label="Student submission (PDF)", file_types=[".pdf"], type="filepath")
    request = gr.Textbox(
        label="Optional request",
        placeholder="Example: Please check my submission against the assignment requirements.",
        lines=2,
    )
    run_button = gr.Button("Check submission", variant="primary")
    gr.Markdown("### Compliance report")
    report_out = gr.Markdown()
    review_out = gr.Textbox(label="Independent reviewer result", lines=5)
    clarification_out = gr.Textbox(label="Instructor clarification draft (not sent)", lines=7)
    run_button.click(
        fn=check_assignment,
        inputs=[assignment, submission, request],
        outputs=[report_out, review_out, clarification_out],
    )
    gr.Markdown("**Privacy reminder:** Use synthetic or non-sensitive files for demonstrations. Do not upload API keys or credentials.")

if __name__ == "__main__":
    # Localhost is the safe default. Set GRADIO_SERVER_NAME=0.0.0.0 only on a trusted host.
    demo.launch(server_name=os.getenv("GRADIO_SERVER_NAME", "127.0.0.1"))
