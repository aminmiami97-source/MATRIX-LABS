from __future__ import annotations

from typing import Any


def clean_messages(messages: Any, max_messages: int = 10, max_chars: int = 3500):
    """Keep a small, valid sequence of text-only chat messages."""
    if not isinstance(messages, list):
        return []
    cleaned = []
    for item in messages:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role", "")).strip().lower()
        content = item.get("content", "")
        if role not in ("system", "user", "assistant") or not isinstance(content, str):
            continue
        content = content.strip()
        if not content or len(content) > max_chars:
            continue
        cleaned.append({"role": role, "content": content})
    cleaned = cleaned[-max_messages:]
    if not any(item["role"] == "user" for item in cleaned):
        return []
    if not any(item["role"] == "assistant" for item in cleaned):
        return []
    return cleaned


def encode_assistant_only(messages: list[dict], tokenizer, max_length: int = 512):
    """
    Encode a conversation with loss only on assistant content and assistant end tokens.
    Requires a chat template where a generation prefix matches the beginning of an
    assistant message. If that cannot be verified, raise instead of silently training
    on the wrong token ranges.
    """
    input_ids = tokenizer.apply_chat_template(
        messages,
        tokenize=True,
        add_generation_prompt=False,
    )
    if hasattr(input_ids, "tolist"):
        input_ids = input_ids.tolist()
    labels = [-100] * len(input_ids)
    target_tokens = 0

    for index, message in enumerate(messages):
        if message.get("role") != "assistant":
            continue
        prefix_ids = tokenizer.apply_chat_template(
            messages[:index],
            tokenize=True,
            add_generation_prompt=True,
        )
        complete_ids = tokenizer.apply_chat_template(
            messages[: index + 1],
            tokenize=True,
            add_generation_prompt=False,
        )
        if hasattr(prefix_ids, "tolist"):
            prefix_ids = prefix_ids.tolist()
        if hasattr(complete_ids, "tolist"):
            complete_ids = complete_ids.tolist()
        prefix_length = len(prefix_ids)
        end_position = len(complete_ids)

        if input_ids[:end_position] != complete_ids:
            raise ValueError("Tokenizer chat template does not preserve conversation prefixes.")
        if prefix_length > end_position:
            raise ValueError("Chat-template assistant prefix is longer than its completed message.")

        labels[prefix_length:end_position] = input_ids[prefix_length:end_position]
        target_tokens += end_position - prefix_length

    if target_tokens == 0:
        return None
    input_ids = input_ids[:max_length]
    labels = labels[:max_length]
    if not any(label != -100 for label in labels):
        return None
    return {"input_ids": input_ids, "labels": labels}


def collate_batch(examples: list[dict], pad_token_id: int):
    """Right-pad tokenized chat examples and mask padding from loss."""
    if not examples:
        raise ValueError("Cannot collate an empty batch.")
    max_length = max(len(item["input_ids"]) for item in examples)
    input_ids, labels, attention_mask = [], [], []
    for item in examples:
        ids = list(item["input_ids"])
        target = list(item["labels"])
        padding = max_length - len(ids)
        input_ids.append(ids + [pad_token_id] * padding)
        labels.append(target + [-100] * padding)
        attention_mask.append([1] * len(ids) + [0] * padding)
    import torch
    return {
        "input_ids": torch.tensor(input_ids, dtype=torch.long),
        "labels": torch.tensor(labels, dtype=torch.long),
        "attention_mask": torch.tensor(attention_mask, dtype=torch.long),
    }
