from __future__ import annotations

import argparse
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

DEFAULT_BASE_MODEL = "HuggingFaceTB/SmolLM2-360M-Instruct"

DEFAULT_SYSTEM_PROMPT = (
    "You are MATRIX NANO, a helpful general-purpose assistant. "
    "Be clear, accurate and friendly. For programming requests, write complete code examples, "
    "explain where files or scripts belong when relevant, and state important assumptions. "
    "Do not pretend code has been tested when it has not."
)


class MatrixNanoChat:
    def __init__(
        self,
        adapter_path: str | Path = "checkpoints/matrix-nano-0.2",
        base_model: str = DEFAULT_BASE_MODEL,
        device: str | None = None,
    ):
        self.adapter_path = Path(adapter_path)
        if not self.adapter_path.exists():
            raise FileNotFoundError(
                f"Adapter not found at {self.adapter_path}. Run the MATRIX NANO 0.2 fine-tuning notebook first."
            )

        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        dtype = torch.float16 if self.device.type == "cuda" else torch.float32
        print(f"Loading MATRIX NANO base model: {base_model}")
        self.tokenizer = AutoTokenizer.from_pretrained(str(self.adapter_path), use_fast=True)
        if self.tokenizer.pad_token_id is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token

        base = AutoModelForCausalLM.from_pretrained(
            base_model,
            torch_dtype=dtype,
            low_cpu_mem_usage=True,
        )
        self.model = PeftModel.from_pretrained(base, str(self.adapter_path))
        self.model.to(self.device)
        self.model.eval()
        self.model.config.use_cache = True
        self.base_model = base_model

    @torch.inference_mode()
    def reply(
        self,
        history: list[tuple[str, str]],
        max_new_tokens: int = 220,
        temperature: float = 0.7,
        top_p: float = 0.9,
    ) -> str:
        messages = [{"role": "system", "content": DEFAULT_SYSTEM_PROMPT}]
        for role, content in history[-12:]:
            if role in ("user", "assistant") and isinstance(content, str) and content.strip():
                messages.append({"role": role, "content": content.strip()})

        input_ids = self.tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            return_tensors="pt",
        ).to(self.device)
        # Keep enough room for the answer, even if the conversation is long.
        max_context = min(2048, getattr(self.model.config, "max_position_embeddings", 2048))
        if input_ids.shape[-1] > max_context:
            input_ids = input_ids[:, -max_context:]

        generation_kwargs = {
            "input_ids": input_ids,
            "max_new_tokens": int(max_new_tokens),
            "do_sample": True,
            "temperature": max(0.1, float(temperature)),
            "top_p": min(1.0, max(0.1, float(top_p))),
            "repetition_penalty": 1.08,
            "pad_token_id": self.tokenizer.pad_token_id,
            "eos_token_id": self.tokenizer.eos_token_id,
            "use_cache": True,
        }
        output = self.model.generate(**generation_kwargs)
        answer_tokens = output[0, input_ids.shape[-1]:]
        answer = self.tokenizer.decode(answer_tokens, skip_special_tokens=True)
        return answer.strip()


def main():
    parser = argparse.ArgumentParser(description="Chat with MATRIX NANO 0.2.")
    parser.add_argument("--adapter", type=Path, default=Path("checkpoints/matrix-nano-0.2"))
    parser.add_argument("--base-model", default=DEFAULT_BASE_MODEL)
    parser.add_argument("--max-new-tokens", type=int, default=220)
    args = parser.parse_args()

    bot = MatrixNanoChat(args.adapter, base_model=args.base_model)
    print("MATRIX NANO 0.2 — General Chat + Coding")
    print("Type /exit to quit. The model is small; check generated code before using it.")
    history: list[tuple[str, str]] = []

    while True:
        try:
            user_text = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break
        if user_text.lower() in {"/exit", "/quit"}:
            print("Goodbye.")
            break
        if not user_text:
            continue

        history.append(("user", user_text))
        answer = bot.reply(history, max_new_tokens=args.max_new_tokens)
        print(f"\nMATRIX NANO: {answer or '[No response generated]'}")
        history.append(("assistant", answer))
        history = history[-12:]


if __name__ == "__main__":
    main()
