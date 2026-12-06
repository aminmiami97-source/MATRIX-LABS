import torch

from matrix_gen.data import SyntheticShapesDataset, VOCAB, encode_prompt
from matrix_gen.diffusion import GaussianDiffusion
from matrix_gen.model import TinyTextUNet, count_parameters


def test_dataset_and_prompt_tensor():
    image, tokens = SyntheticShapesDataset(length=8)[0]
    assert image.shape == (3, 64, 64)
    assert image.min() >= -1 and image.max() <= 1
    assert tokens.shape == (16,)
    assert tokens[0].item() == 1


def test_model_output_shape_and_parameter_budget():
    model = TinyTextUNet(vocab_size=len(VOCAB), base_channels=48)
    images = torch.randn(2, 3, 64, 64)
    timesteps = torch.tensor([1, 50])
    tokens = torch.stack([encode_prompt("a blue circle"), encode_prompt("a red star")])
    output = model(images, timesteps, tokens)
    assert output.shape == images.shape
    assert count_parameters(model) == 1_984_659


def test_diffusion_forward_loss():
    model = TinyTextUNet(vocab_size=len(VOCAB), base_channels=48)
    diffusion = GaussianDiffusion(timesteps=20)
    images = torch.randn(2, 3, 64, 64).clamp(-1, 1)
    tokens = torch.stack([encode_prompt("a blue circle"), encode_prompt("a red star")])
    loss = diffusion.loss(model, images, tokens, prompt_dropout=0)
    assert torch.isfinite(loss)
