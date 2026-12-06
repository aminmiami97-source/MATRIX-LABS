from __future__ import annotations

import math

import torch
from torch import nn

from .data import PAD, VOCAB_SIZE


class TinyPromptEncoder(nn.Module):
    """A small trainable embedding + GRU. No pretrained text model is loaded."""

    def __init__(self, vocab_size: int = VOCAB_SIZE, embedding_dim: int = 16, hidden_dim: int = 16):
        super().__init__()
        self.embedding = nn.Embedding(vocab_size, embedding_dim, padding_idx=PAD)
        self.gru = nn.GRU(embedding_dim, hidden_dim, batch_first=True)

    def forward(self, tokens: torch.Tensor) -> torch.Tensor:
        sequence = self.embedding(tokens)
        encoded, _ = self.gru(sequence)
        last_index = (tokens != PAD).sum(dim=1).clamp_min(1) - 1
        batch_index = torch.arange(tokens.shape[0], device=tokens.device)
        return encoded[batch_index, last_index]


class TinyCoordinateGenerator(nn.Module):
    """
    A tiny text-conditioned neural field.

    It predicts RGB directly from (prompt, x, y). An image is produced in one
    forward pass; there is no diffusion loop, latent decoder, or pretrained model.
    """

    def __init__(
        self,
        vocab_size: int = VOCAB_SIZE,
        embedding_dim: int = 16,
        text_dim: int = 16,
        hidden_dim: int = 48,
        fourier_bands: int = 4,
    ):
        super().__init__()
        self.text_encoder = TinyPromptEncoder(vocab_size, embedding_dim, text_dim)
        self.fourier_bands = fourier_bands
        coordinate_features = 2 + 4 * fourier_bands
        self.pixel_network = nn.Sequential(
            nn.Linear(text_dim + coordinate_features, hidden_dim),
            nn.GELU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.GELU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.GELU(),
            nn.Linear(hidden_dim, 3),
            nn.Tanh(),
        )

    def encode_coordinates(self, coordinates: torch.Tensor) -> torch.Tensor:
        bands = (2.0 ** torch.arange(
            self.fourier_bands, device=coordinates.device, dtype=coordinates.dtype
        )) * math.pi
        angles = coordinates.unsqueeze(-1) * bands
        fourier = torch.cat((torch.sin(angles), torch.cos(angles)), dim=-1)
        return torch.cat((coordinates, fourier.flatten(start_dim=-2)), dim=-1)

    def forward(self, tokens: torch.Tensor, coordinates: torch.Tensor) -> torch.Tensor:
        """
        tokens: [batch, prompt_length]
        coordinates: [pixels, 2] or [batch, pixels, 2], normalized to [-1, 1]
        returns RGB in [-1, 1]: [batch, pixels, 3]
        """
        text = self.text_encoder(tokens)
        if coordinates.ndim == 2:
            coordinates = coordinates.unsqueeze(0).expand(tokens.shape[0], -1, -1)
        coordinate_features = self.encode_coordinates(coordinates)
        text_features = text.unsqueeze(1).expand(-1, coordinates.shape[1], -1)
        combined = torch.cat((coordinate_features, text_features), dim=-1)
        return self.pixel_network(combined)


def count_parameters(model: nn.Module) -> int:
    return sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)
