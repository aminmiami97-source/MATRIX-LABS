from __future__ import annotations

import argparse
from pathlib import Path

import torch
from tokenizers import Tokenizer

from matrix_nano.model import MatrixNanoGPT, NanoConfig


class MatrixNanoChat:
    def __init__(self, checkpoint_path: Path, tokenizer_path: Path, device: str | None = None):
        if not checkpoint_path.exists():
            raise FileNotFoundError(f"Checkpoint not found: {checkpoint_path}. Train MATRIX NANO first.")
        if not tokenizer_path.exists():
            raise FileNotFoundError(f"Tokenizer not found: {tokenizer_path}. Keep tokenizer.json beside the checkpoint.")
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        checkpoint = torch.load(checkpoint_path, map_location=self.device, weights_only=False)
        config = NanoConfig(**checkpoint["model_config"])
        self.model = MatrixNanoGPT(config).to(self.device)
        self.model.load_state_dict(checkpoint["model"])
        self.model.eval()
        self.tokenizer = Tokenizer.from_file(str(tokenizer_path))
        self.ids = {token: self.tokenizer.token_to_id(token) for token in (
            "<|pad|>", "<|unk|>", "<|bos|>", "<|eos|>",
            "<|system|>", "<|user|>", "<|assistant|>",
        )}
        self.stop_ids = {self.ids["<|eos|>"], self.ids["<|user|>"], self.ids["<|system|>"]}

    def build_prompt(self, history: list[tuple[str, str]]) -> torch.Tensor:
        ids = [self.ids["<|bos|>"]]
        for role, content in history:
            if role not in ("user", "assistant"):
                continue
            ids.append(self.ids[f"<|{role}|>"])
            ids.extend(self.tokenizer.encode(content, add_special_tokens=False).ids)
            ids.append(self.ids["<|eos|>"])
        ids.append(self.ids["<|assistant|>"])
        ids = ids[-self.model.config.block_size:]
        return torch.tensor([ids], dtype=torch.long, device=self.device)

    @torch.no_grad()
    def reply(self, history: list[tuple[str, str]], max_new_tokens: int = 120) -> str:
        prompt = self.build_prompt(history)
        generated = self.model.generate(
            prompt,
            max_new_tokens=max_new_tokens,
            temperature=0.8,
            top_k=40,
            stop_token_ids=self.stop_ids,
        )
        response_ids = generated[0, prompt.shape[1]:].tolist()
        for stop_id in self.stop_ids:
            if stop_id in response_ids:
                response_ids = response_ids[:response_ids.index(stop_id)]
        return self.tokenizer.decode(response_ids, skip_special_tokens=True).strip()


def main():
    parser = argparse.ArgumentParser(description="Chat with a trained MATRIX NANO checkpoint.")
    parser.add_argument("--checkpoint", type=Path, default=Path("checkpoints/matrix-nano-0.1/checkpoint.pt"))
    parser.add_argument("--tokenizer", type=Path, default=Path("checkpoints/matrix-nano-0.1/tokenizer.json"))
    parser.add_argument("--max-new-tokens", type=int, default=120)
    args = parser.parse_args()
    app = MatrixNanoChat(args.checkpoint, args.tokenizer)
    print("MATRIX NANO 0.1 — type /exit to quit")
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
        answer = app.reply(history, max_new_tokens=args.max_new_tokens)
        if not answer:
            answer = "I couldn't form a response. Try asking in a simpler way."
        print(f"\nMATRIX NANO: {answer}")
        history.append(("assistant", answer))
        history = history[-12:]


if __name__ == "__main__":
    main()
