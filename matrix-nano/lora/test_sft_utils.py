from sft_utils import clean_messages, encode_assistant_only


class FakeTokenizer:
    """Tiny deterministic chat-template stub for unit-testing mask ranges."""

    def apply_chat_template(self, messages, tokenize=True, add_generation_prompt=False):
        ids = [1]
        for message in messages:
            role_id = {"system": 10, "user": 20, "assistant": 30}[message["role"]]
            ids.extend([role_id])
            ids.extend([100 + ord(char) for char in message["content"]])
            ids.append(2)
        if add_generation_prompt:
            ids.extend([30])
        return ids


def test_clean_messages_requires_user_and_assistant():
    messages = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi"},
        {"role": "tool", "content": "ignored"},
    ]
    result = clean_messages(messages)
    assert [item["role"] for item in result] == ["user", "assistant"]


def test_encoder_masks_user_and_trains_assistant():
    tokenizer = FakeTokenizer()
    messages = [
        {"role": "user", "content": "Question"},
        {"role": "assistant", "content": "Answer"},
    ]
    encoded = encode_assistant_only(messages, tokenizer, max_length=100)
    assert encoded is not None
    labels = encoded["labels"]
    assert any(value == -100 for value in labels)
    assert any(value != -100 for value in labels)
    # The user text must not be included in the supervised target.
    user_token = 100 + ord("Q")
    assert user_token not in [value for value in labels if value != -100]


def test_encoder_respects_truncation():
    tokenizer = FakeTokenizer()
    messages = [
        {"role": "user", "content": "short"},
        {"role": "assistant", "content": "a long response"},
    ]
    encoded = encode_assistant_only(messages, tokenizer, max_length=12)
    assert encoded is not None
    assert len(encoded["input_ids"]) <= 12
    assert len(encoded["labels"]) <= 12
