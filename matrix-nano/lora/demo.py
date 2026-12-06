from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import gradio as gr

from chat import DEFAULT_BASE_MODEL, MatrixNanoChat


def message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text" and isinstance(block.get("text"), str):
                    parts.append(block["text"])
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts)
    return ""


def main():
    parser = argparse.ArgumentParser(description="Launch MATRIX NANO 0.2 chat.")
    parser.add_argument("--adapter", type=Path, default=Path("checkpoints/matrix-nano-0.2"))
    parser.add_argument("--base-model", default=DEFAULT_BASE_MODEL)
    parser.add_argument("--share", action="store_true", help="Create a temporary public Gradio link.")
    args = parser.parse_args()

    bot = MatrixNanoChat(args.adapter, base_model=args.base_model)

    def send_message(message: str, history: list[dict] | None):
        history = list(history or [])
        if not isinstance(message, str) or not message.strip():
            return history, ""

        turns: list[tuple[str, str]] = []
        for item in history:
            if not isinstance(item, dict):
                continue
            role = item.get("role")
            content = message_text(item.get("content", ""))
            if role in ("user", "assistant") and content.strip():
                turns.append((role, content))

        turns.append(("user", message.strip()))
        answer = bot.reply(turns)
        history.extend([
            {"role": "user", "content": message.strip()},
            {"role": "assistant", "content": answer or "I couldn't generate a response. Try a shorter prompt."},
        ])
        return history, ""

    with gr.Blocks(title="MATRIX NANO 0.2") as ui:
        gr.Markdown("# MATRIX NANO")
        gr.Markdown(
            "General-purpose compact assistant with added programming examples. "
            "Generated code should be reviewed and tested before use."
        )
        gr.Markdown(f"**Base model:** SmolLM2 360M Instruct · **Adapter:** {args.adapter}")
        conversation = gr.Chatbot(height=520, label="MATRIX NANO conversation")
        with gr.Row(equal_height=True):
            message = gr.Textbox(
                placeholder="Message MATRIX NANO…",
                lines=2,
                scale=8,
                show_label=False,
            )
            send = gr.Button("Send", variant="primary", scale=1, min_width=90)
        clear = gr.Button("Clear conversation", variant="secondary")

        send.click(
            fn=send_message,
            inputs=[message, conversation],
            outputs=[conversation, message],
        )
        message.submit(
            fn=send_message,
            inputs=[message, conversation],
            outputs=[conversation, message],
        )
        clear.click(
            fn=lambda: ([], ""),
            inputs=None,
            outputs=[conversation, message],
            queue=False,
        )

    ui.launch(
        share=args.share,
        theme=gr.themes.Soft(primary_hue="violet", neutral_hue="slate"),
    )


if __name__ == "__main__":
    main()
