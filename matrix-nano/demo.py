from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import gradio as gr

from chat import MatrixNanoChat


def _message_text(content: Any) -> str:
    """Support Gradio 5 string history and Gradio 6 structured content blocks."""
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
        return "\\n".join(parts)
    return ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, default=Path("checkpoints/matrix-nano-0.1/checkpoint.pt"))
    parser.add_argument("--tokenizer", type=Path, default=Path("checkpoints/matrix-nano-0.1/tokenizer.json"))
    parser.add_argument("--share", action="store_true", help="Create a temporary public Gradio link.")
    args = parser.parse_args()
    bot = MatrixNanoChat(args.checkpoint, args.tokenizer)

    def respond(message: str, history: list[dict]):
        turns: list[tuple[str, str]] = []
        for item in history or []:
            if not isinstance(item, dict):
                continue
            role = item.get("role")
            content = _message_text(item.get("content", ""))
            if role in ("user", "assistant") and content.strip():
                turns.append((role, content))
        turns.append(("user", message))
        answer = bot.reply(turns)
        return answer or "I couldn't form a response. Try a shorter prompt."

    with gr.Blocks(title="MATRIX NANO") as ui:
        gr.Markdown("# MATRIX NANO\\nSmall language model · trained from random initialization")
        gr.Markdown(
            f"Parameters: **{sum(p.numel() for p in bot.model.parameters()):,}** · "
            f"Context: **{bot.model.config.block_size} tokens** · "
            "Experimental model with limited knowledge and reasoning."
        )
        gr.ChatInterface(
            fn=respond,
            chatbot=gr.Chatbot(height=480),
            textbox=gr.Textbox(placeholder="Message MATRIX NANO…", lines=2),
        )
    ui.launch(
        share=args.share,
        theme=gr.themes.Soft(primary_hue="violet", neutral_hue="slate"),
    )


if __name__ == "__main__":
    main()
