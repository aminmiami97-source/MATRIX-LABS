import torch

from matrix_nano.model import MatrixNanoGPT, NanoConfig, count_parameters


def test_exact_parameter_budget():
    model = MatrixNanoGPT(NanoConfig())
    assert count_parameters(model) == 2_222_208


def test_forward_logits_shape():
    model = MatrixNanoGPT(NanoConfig())
    tokens = torch.randint(0, model.config.vocab_size, (2, 32))
    logits = model(tokens)
    assert logits.shape == (2, 32, model.config.vocab_size)
    assert torch.isfinite(logits).all()


def test_context_limit_is_enforced():
    model = MatrixNanoGPT(NanoConfig(block_size=16))
    tokens = torch.randint(0, model.config.vocab_size, (1, 17))
    try:
        model(tokens)
    except ValueError as exc:
        assert "exceeds context" in str(exc)
    else:
        raise AssertionError("Expected a context length ValueError")


def test_generate_returns_tokens():
    model = MatrixNanoGPT(NanoConfig())
    prompt = torch.tensor([[2, 5, 100, 6]], dtype=torch.long)
    output = model.generate(prompt, max_new_tokens=4, temperature=0.8, top_k=20)
    assert output.shape[0] == 1
    assert output.shape[1] >= prompt.shape[1]
    assert output.shape[1] <= prompt.shape[1] + 4
