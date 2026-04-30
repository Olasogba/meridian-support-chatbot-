"""Gradio chat UI for the Meridian Electronics customer support bot."""
from __future__ import annotations

import gradio as gr
from agents import Runner
from agents.items import ItemHelpers

from agent_setup import build_agent
from tools import Session

AGENT = build_agent()
MAX_TURNS = 12

WELCOME = (
    "Hi, I'm **Meri**, the Meridian Electronics support assistant. "
    "I can help you browse our catalog, check stock, look up your orders, "
    "or place a new one. If you're a returning customer, share your email and "
    "PIN whenever you're ready."
)


def _coerce_text(content) -> str:
    """Gradio messages may wrap content in dicts/lists; flatten to plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(_coerce_text(c) for c in content)
    if isinstance(content, dict):
        return content.get("text") or content.get("content") or ""
    return str(content) if content is not None else ""


def _to_input_list(history: list[dict]) -> list[dict]:
    """Convert Gradio chat history into Agents-SDK input list (string content)."""
    items = []
    for msg in history:
        role = msg.get("role")
        text = _coerce_text(msg.get("content"))
        if role in ("user", "assistant") and text:
            items.append({"role": role, "content": text})
    return items


async def chat(
    message: str,
    history: list[dict],
    session: Session | None,
):
    if session is None:
        session = Session()
    history = (history or []) + [{"role": "user", "content": message}]
    try:
        result = await Runner.run(
            AGENT,
            input=_to_input_list(history),
            context=session,
            max_turns=MAX_TURNS,
        )
        reply = ItemHelpers.text_message_outputs(result.new_items) or (
            result.final_output or ""
        )
    except Exception as e:
        reply = f"Sorry — something went wrong on my side: {e}"

    history.append({"role": "assistant", "content": reply})
    return "", history, session


def status_label(session: Session | None) -> str:
    if session and session.authenticated:
        return f"Signed in as **{session.customer_email}**"
    return "Not signed in"


def reset(session: Session | None):
    return [], Session(), status_label(None)


def build_ui() -> gr.Blocks:
    with gr.Blocks(title="Meridian Support — Meri") as ui:
        gr.Markdown("## Meridian Electronics — Customer Support")
        status = gr.Markdown(status_label(None))
        chatbot = gr.Chatbot(
            height=520,
            value=[{"role": "assistant", "content": WELCOME}],
        )
        with gr.Row():
            msg = gr.Textbox(
                placeholder="Ask about products, your orders, or place a new order…",
                scale=8,
                show_label=False,
                autofocus=True,
            )
            send = gr.Button("Send", variant="primary", scale=1)
            clear = gr.Button("Reset", scale=1)

        session_state = gr.State(Session())

        async def _on_submit(message, history, session):
            empty, hist, sess = await chat(message, history, session)
            return empty, hist, sess, status_label(sess)

        msg.submit(
            _on_submit,
            inputs=[msg, chatbot, session_state],
            outputs=[msg, chatbot, session_state, status],
        )
        send.click(
            _on_submit,
            inputs=[msg, chatbot, session_state],
            outputs=[msg, chatbot, session_state, status],
        )
        clear.click(
            reset,
            inputs=[session_state],
            outputs=[chatbot, session_state, status],
        )
    return ui


if __name__ == "__main__":
    build_ui().launch(theme=gr.themes.Soft(primary_hue="sky"))
