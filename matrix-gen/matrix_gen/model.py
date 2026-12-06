from __future__ import annotations

import math

import torch
from torch import nn
import torch.nn.functional as F

from .data import VOCAB_SIZE, PAD


def timestep_embedding(timesteps: torch.Tensor, dim: int, max_period: int = 10_000):
    half = dim // 2
    frequencies = torch.exp(
        -math.log(max_period) * torch.arange(half, device=timesteps.device, dtype=torch.float32) / max(half, 1)
    )
    args = timesteps.float().unsqueeze(1) * frequencies.unsqueeze(0)
    embedding = torch.cat([torch.cos(args), torch.sin(args)], dim=-1)
    if dim % 2:
        embedding = F.pad(embedding, (0, 1))
    return embedding


class PromptEncoder(nn.Module):
    """Trainable word embeddings and a GRU; it does not load a pretrained language model."""

    def __init__(self, vocab_size: int = VOCAB_SIZE, embedding_dim: int = 64, hidden_dim: int = 128):
        super().__init__()
        self.embedding = nn.Embedding(vocab_size, embedding_dim, padding_idx=PAD)
        self.gru = nn.GRU(embedding_dim, hidden_dim, batch_first=True)
        self.norm = nn.LayerNorm(hidden_dim)

    def forward(self, tokens: torch.Tensor):
        embedded = self.embedding(tokens)
        encoded, _ = self.gru(embedded)
        mask = (tokens != PAD).float().unsqueeze(-1)
        pooled = (encoded * mask).sum(dim=1) / mask.sum(dim=1).clamp_min(1.0)
        return self.norm(pooled)


class ResBlock(nn.Module):
    def __init__(self, in_channels: int, out_channels: int, condition_dim: int):
        super().__init__()
        self.norm1 = nn.GroupNorm(8, in_channels)
        self.conv1 = nn.Conv2d(in_channels, out_channels, 3, padding=1)
        self.norm2 = nn.GroupNorm(8, out_channels)
        self.condition = nn.Linear(condition_dim, out_channels * 2)
        self.conv2 = nn.Conv2d(out_channels, out_channels, 3, padding=1)
        self.skip = nn.Identity() if in_channels == out_channels else nn.Conv2d(in_channels, out_channels, 1)

    def forward(self, x: torch.Tensor, condition: torch.Tensor):
        h = self.conv1(F.silu(self.norm1(x)))
        scale, shift = self.condition(F.silu(condition)).chunk(2, dim=1)
        h = self.norm2(h) * (1 + scale[:, :, None, None]) + shift[:, :, None, None]
        h = self.conv2(F.silu(h))
        return (h + self.skip(x)) / math.sqrt(2.0)


class TinyTextUNet(nn.Module):
    """Pixel-space conditional diffusion U-Net for 64×64 simple illustrations."""

    def __init__(self, vocab_size: int = VOCAB_SIZE, base_channels: int = 48, condition_dim: int = 128):
        super().__init__()
        self.text_encoder = PromptEncoder(vocab_size=vocab_size, hidden_dim=condition_dim)
        self.time_mlp = nn.Sequential(
            nn.Linear(condition_dim, condition_dim * 2), nn.SiLU(),
            nn.Linear(condition_dim * 2, condition_dim),
        )
        self.prompt_mlp = nn.Sequential(
            nn.Linear(condition_dim, condition_dim), nn.SiLU(),
            nn.Linear(condition_dim, condition_dim),
        )
        c1, c2, c3 = base_channels, base_channels * 2, base_channels * 3
        self.input = nn.Conv2d(3, c1, 3, padding=1)
        self.down1_block = ResBlock(c1, c1, condition_dim)
        self.down1 = nn.Conv2d(c1, c2, 4, stride=2, padding=1)
        self.down2_block = ResBlock(c2, c2, condition_dim)
        self.down2 = nn.Conv2d(c2, c3, 4, stride=2, padding=1)
        self.middle1 = ResBlock(c3, c3, condition_dim)
        self.middle2 = ResBlock(c3, c3, condition_dim)
        self.up2 = ResBlock(c3 + c2, c2, condition_dim)
        self.up1 = ResBlock(c2 + c1, c1, condition_dim)
        self.output_norm = nn.GroupNorm(8, c1)
        self.output = nn.Conv2d(c1, 3, 3, padding=1)

    def forward(self, noisy_images: torch.Tensor, timesteps: torch.Tensor, tokens: torch.Tensor):
        time = self.time_mlp(timestep_embedding(timesteps, 128))
        prompt = self.prompt_mlp(self.text_encoder(tokens))
        condition = time + prompt
        x0 = self.input(noisy_images)
        x1 = self.down1_block(x0, condition)
        x2 = self.down1(x1)
        x2 = self.down2_block(x2, condition)
        x3 = self.down2(x2)
        x3 = self.middle1(x3, condition)
        x3 = self.middle2(x3, condition)
        x = F.interpolate(x3, size=x2.shape[-2:], mode="nearest")
        x = self.up2(torch.cat([x, x2], dim=1), condition)
        x = F.interpolate(x, size=x1.shape[-2:], mode="nearest")
        x = self.up1(torch.cat([x, x1], dim=1), condition)
        return self.output(F.silu(self.output_norm(x)))


def count_parameters(model: nn.Module) -> int:
    return sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)
