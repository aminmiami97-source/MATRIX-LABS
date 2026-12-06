from __future__ import annotations

import math

import torch
import torch.nn.functional as F

from .data import encode_prompt


class GaussianDiffusion:
    def __init__(self, timesteps: int = 300, device: torch.device | str = "cpu"):
        self.timesteps = int(timesteps)
        self.device = torch.device(device)
        offset = 0.008
        steps = torch.linspace(0, self.timesteps, self.timesteps + 1, device=self.device) / self.timesteps
        cumulative = torch.cos(((steps + offset) / (1 + offset)) * math.pi * 0.5).pow(2)
        cumulative = cumulative / cumulative[0]
        betas = 1 - cumulative[1:] / cumulative[:-1]
        self.betas = betas.clamp(1e-5, 0.02)
        self.alphas = 1.0 - self.betas
        self.alpha_bars = torch.cumprod(self.alphas, dim=0)

    def add_noise(self, clean: torch.Tensor, timesteps: torch.Tensor, noise: torch.Tensor | None = None):
        if noise is None:
            noise = torch.randn_like(clean)
        alpha_bar = self.alpha_bars[timesteps].view(-1, 1, 1, 1)
        noisy = alpha_bar.sqrt() * clean + (1 - alpha_bar).sqrt() * noise
        return noisy, noise

    def loss(self, model, clean: torch.Tensor, tokens: torch.Tensor, prompt_dropout: float = 0.10):
        batch_size = clean.shape[0]
        timesteps = torch.randint(0, self.timesteps, (batch_size,), device=clean.device)
        noisy, noise = self.add_noise(clean, timesteps)
        if prompt_dropout > 0:
            drop = torch.rand(batch_size, device=clean.device) < prompt_dropout
            if drop.any():
                blank = encode_prompt("").to(tokens.device).unsqueeze(0).expand(batch_size, -1)
                tokens = torch.where(drop[:, None], blank, tokens)
        predicted_noise = model(noisy, timesteps, tokens)
        return F.mse_loss(predicted_noise.float(), noise.float())

    @torch.no_grad()
    def sample(self, model, prompt: str, image_size: int = 64, steps: int = 80, guidance: float = 3.0, seed: int | None = None):
        model.eval()
        generator = None
        if seed is not None:
            generator = torch.Generator(device=self.device).manual_seed(int(seed))
        image = torch.randn((1, 3, image_size, image_size), device=self.device, generator=generator)
        conditional = encode_prompt(prompt).to(self.device).unsqueeze(0)
        unconditional = encode_prompt("").to(self.device).unsqueeze(0)
        steps = max(2, min(int(steps), self.timesteps))
        schedule = torch.linspace(self.timesteps - 1, 0, steps, device=self.device).long().unique_consecutive()
        for index, timestep in enumerate(schedule):
            t = torch.full((1,), int(timestep.item()), device=self.device, dtype=torch.long)
            eps_unconditional = model(image, t, unconditional)
            eps_conditional = model(image, t, conditional)
            predicted_noise = eps_unconditional + guidance * (eps_conditional - eps_unconditional)
            alpha = self.alpha_bars[timestep]
            previous_t = schedule[index + 1] if index + 1 < len(schedule) else None
            alpha_previous = self.alpha_bars[previous_t] if previous_t is not None else torch.tensor(1.0, device=self.device)
            predicted_clean = (image - (1 - alpha).sqrt() * predicted_noise) / alpha.sqrt()
            predicted_clean = predicted_clean.clamp(-1, 1)
            image = alpha_previous.sqrt() * predicted_clean + (1 - alpha_previous).sqrt() * predicted_noise
        return image.clamp(-1, 1)
