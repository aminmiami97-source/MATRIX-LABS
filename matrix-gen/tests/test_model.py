import torch

from matrix_gen.data import IMAGE_SIZE, VOCAB, SyntheticShapesDataset, encode_prompt
from matrix_gen.model import TinyCoordinateGenerator, count_parameters


def test_dataset_and_prompt_tensor():
    image, tokens = SyntheticShapesDataset(length=8)[0]
    assert image.shape == (3, IMAGE_SIZE, IMAGE_SIZE)
    assert image.min() >= -1 and image.max() <= 1
    assert tokens.shape == (16,)
    assert tokens[0].item() == 1


def test_tiny_model_parameter_budget_and_output_shape():
    model = TinyCoordinateGenerator(vocab_size=len(VOCAB))
    parameters = count_parameters(model)
    assert parameters < 100_000
    assert parameters < 20_000
    images = torch.randn(2, 3, IMAGE_SIZE, IMAGE_SIZE)
    coordinates = torch.rand(73, 2) * 2 - 1
    tokens = torch.stack([encode_prompt("a blue circle"), encode_prompt("a red star")])
    output = model(tokens, coordinates)
    assert output.shape == (2, 73, 3)
    assert output.min() >= -1 and output.max() <= 1


def test_single_forward_pass_full_image():
    model = TinyCoordinateGenerator(vocab_size=len(VOCAB))
    axis = torch.linspace(-1, 1, IMAGE_SIZE)
    yy, xx = torch.meshgrid(axis, axis, indexing="ij")
    coordinates = torch.stack((xx, yy), dim=-1).reshape(-1, 2)
    tokens = encode_prompt("a medium green tree at the center").unsqueeze(0)
    output = model(tokens, coordinates)
    assert output.shape == (1, IMAGE_SIZE * IMAGE_SIZE, 3)
    assert torch.isfinite(output).all()


def test_one_training_update():
    model = TinyCoordinateGenerator(vocab_size=len(VOCAB))
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)
    tokens = torch.stack([encode_prompt("a blue circle"), encode_prompt("a red star")])
    coordinates = torch.rand(64, 2) * 2 - 1
    target = torch.rand(2, 64, 3) * 2 - 1
    loss = (model(tokens, coordinates) - target).square().mean()
    loss.backward()
    optimizer.step()
    assert torch.isfinite(loss)
