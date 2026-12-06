from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Iterable

from datasets import load_dataset

from sft_utils import clean_messages

GENERAL_DATASET = "HuggingFaceTB/smol-smoltalk"
CODE_DATASET = "ethanker/agentic_coding_dataset"

SYSTEM_PROMPT = (
    "You are MATRIX NANO, a helpful general-purpose assistant. "
    "Be clear, accurate and friendly. For programming requests, provide complete "
    "examples, explain where code belongs when relevant, and mention important assumptions."
)

# A compact, original Luau seed set supplements the broader programming data.
# These examples are intentionally basic and focus on ordinary Roblox Studio scripting.
LUAU_EXAMPLES = [
    ("Create leaderstats with a Coins value for each player.", """Place this Script in ServerScriptService:
```lua
local Players = game:GetService("Players")

Players.PlayerAdded:Connect(function(player)
    local leaderstats = Instance.new("Folder")
    leaderstats.Name = "leaderstats"
    leaderstats.Parent = player

    local coins = Instance.new("IntValue")
    coins.Name = "Coins"
    coins.Value = 0
    coins.Parent = leaderstats
end)
```"""),
    ("Make a coin Part award one coin when touched, then disappear.", """Put this Script inside the coin Part:
```lua
local Players = game:GetService("Players")
local coin = script.Parent
local collected = false

coin.Touched:Connect(function(hit)
    if collected then return end
    local character = hit:FindFirstAncestorOfClass("Model")
    local player = character and Players:GetPlayerFromCharacter(character)
    if not player then return end

    local stats = player:FindFirstChild("leaderstats")
    local coins = stats and stats:FindFirstChild("Coins")
    if not coins or not coins:IsA("IntValue") then return end

    collected = true
    coins.Value += 1
    coin:Destroy()
end)
```"""),
    ("Write a LocalScript that lets a player sprint while holding LeftShift.", """Put this LocalScript in StarterPlayerScripts:
```lua
local Players = game:GetService("Players")
local UserInputService = game:GetService("UserInputService")

local player = Players.LocalPlayer
local normalSpeed = 16
local sprintSpeed = 24
local humanoid

local function bindCharacter(character)
    humanoid = character:WaitForChild("Humanoid")
    humanoid.WalkSpeed = normalSpeed
end

if player.Character then bindCharacter(player.Character) end
player.CharacterAdded:Connect(bindCharacter)

UserInputService.InputBegan:Connect(function(input, processed)
    if processed then return end
    if input.KeyCode == Enum.KeyCode.LeftShift and humanoid then
        humanoid.WalkSpeed = sprintSpeed
    end
end)

UserInputService.InputEnded:Connect(function(input)
    if input.KeyCode == Enum.KeyCode.LeftShift and humanoid then
        humanoid.WalkSpeed = normalSpeed
    end
end)
```"""),
    ("Create a health pickup that restores 25 health, never above MaxHealth.", """Put this Script inside the pickup Part:
```lua
local Players = game:GetService("Players")
local pickup = script.Parent
local used = false

pickup.Touched:Connect(function(hit)
    if used then return end
    local character = hit:FindFirstAncestorOfClass("Model")
    local player = character and Players:GetPlayerFromCharacter(character)
    local humanoid = character and character:FindFirstChildOfClass("Humanoid")
    if not player or not humanoid or humanoid.Health <= 0 then return end
    if humanoid.Health >= humanoid.MaxHealth then return end

    used = true
    humanoid.Health = math.min(humanoid.Health + 25, humanoid.MaxHealth)
    pickup:Destroy()
end)
```"""),
    ("Make a TextButton toggle a sibling Frame named SettingsFrame.", """Put this LocalScript inside the TextButton. Keep SettingsFrame under the same ScreenGui:
```lua
local button = script.Parent
local screenGui = button:FindFirstAncestorOfClass("ScreenGui")
local settingsFrame = screenGui and screenGui:WaitForChild("SettingsFrame")

if not settingsFrame then
    warn("SettingsFrame was not found")
    return
end

button.Activated:Connect(function()
    settingsFrame.Visible = not settingsFrame.Visible
end)
```
Activated supports mouse, touch and controller selection."""),
    ("Make a door slide upward when a player activates a ProximityPrompt.", """Add a ProximityPrompt to Workspace.Door. Put this Script in ServerScriptService:
```lua
local TweenService = game:GetService("TweenService")
local door = workspace:WaitForChild("Door")
local prompt = door:WaitForChild("ProximityPrompt")
local closed = door.CFrame
local opened = closed * CFrame.new(0, door.Size.Y, 0)
local isOpen = false
local busy = false
local info = TweenInfo.new(0.6, Enum.EasingStyle.Quad, Enum.EasingDirection.Out)

prompt.Triggered:Connect(function()
    if busy then return end
    busy = true
    isOpen = not isOpen
    local tween = TweenService:Create(door, info, {CFrame = isOpen and opened or closed})
    tween:Play()
    tween.Completed:Wait()
    busy = false
end)
```"""),
    ("Teleport a player from one pad to Workspace.TeleportDestination with a cooldown.", """Put this Script inside the source pad Part and create Workspace.TeleportDestination:
```lua
local Players = game:GetService("Players")
local pad = script.Parent
local destination = workspace:WaitForChild("TeleportDestination")
local cooldown = {}

pad.Touched:Connect(function(hit)
    local character = hit:FindFirstAncestorOfClass("Model")
    local player = character and Players:GetPlayerFromCharacter(character)
    if not player or cooldown[player] then return end
    local root = character:FindFirstChild("HumanoidRootPart")
    if not root then return end

    cooldown[player] = true
    root.CFrame = destination.CFrame * CFrame.new(0, 3, 0)
    task.delay(1, function()
        cooldown[player] = nil
    end)
end)
```"""),
    ("Create a repeating 60-second round timer in ServerScriptService.", """Put this Script in ServerScriptService:
```lua
local ROUND_LENGTH = 60

while true do
    for timeLeft = ROUND_LENGTH, 0, -1 do
        print("Time left:", timeLeft)
        task.wait(1)
    end
    print("Round finished. Starting the next round.")
end
```
For a multiplayer UI, replicate the server timer through a RemoteEvent or a server-owned Value."""),
    ("Make a Part rotate smoothly at 45 degrees per second.", """Put this Script inside the Part:
```lua
local RunService = game:GetService("RunService")
local part = script.Parent
local speed = math.rad(45)

RunService.Heartbeat:Connect(function(deltaTime)
    if part.Parent then
        part.CFrame = part.CFrame * CFrame.Angles(0, speed * deltaTime, 0)
    end
end)
```"""),
    ("Update a TextLabel with the local player's current Humanoid health.", """Put this LocalScript inside the TextLabel:
```lua
local Players = game:GetService("Players")
local player = Players.LocalPlayer
local label = script.Parent

local function bindCharacter(character)
    local humanoid = character:WaitForChild("Humanoid")
    local function update()
        label.Text = string.format(
            "Health: %d / %d",
            math.floor(humanoid.Health),
            math.floor(humanoid.MaxHealth)
        )
    end
    humanoid.HealthChanged:Connect(update)
    humanoid:GetPropertyChangedSignal("MaxHealth"):Connect(update)
    update()
end

if player.Character then bindCharacter(player.Character) end
player.CharacterAdded:Connect(bindCharacter)
```"""),
    ("Create a simple day and night cycle that changes Lighting.ClockTime.", """Put this Script in ServerScriptService:
```lua
local Lighting = game:GetService("Lighting")
local RunService = game:GetService("RunService")
local cycleMinutes = 10
local hoursPerSecond = 24 / (cycleMinutes * 60)

RunService.Heartbeat:Connect(function(deltaTime)
    Lighting.ClockTime = (Lighting.ClockTime + hoursPerSecond * deltaTime) % 24
end)
```"""),
    ("Create a ProximityPrompt that toggles a PointLight in the same Part.", """Put a ProximityPrompt and a PointLight under a Part, then put this Script inside the Part:
```lua
local part = script.Parent
local prompt = part:WaitForChild("ProximityPrompt")
local light = part:WaitForChild("PointLight")

prompt.Triggered:Connect(function()
    light.Enabled = not light.Enabled
end)
```"""),
]


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def normalize_general(row: dict) -> dict | None:
    messages = clean_messages(row.get("messages"), max_messages=10, max_chars=4500)
    if not messages:
        return None
    if not any(item["role"] == "system" for item in messages):
        messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})
    # Require the final message to be an assistant answer.
    while messages and messages[-1]["role"] != "assistant":
        messages.pop()
    if len(messages) < 3 or messages[-1]["role"] != "assistant":
        return None
    return {"messages": messages, "source": "general"}


def normalize_code(row: dict) -> dict | None:
    instruction = _text(row.get("instruction"))
    output = _text(row.get("output"))
    extra = _text(row.get("input"))
    if not instruction or not output:
        return None
    if len(instruction) > 4000 or len(output) > 7000 or len(extra) > 2000:
        return None
    source = str(row.get("source", "")).lower()
    if "shell" in source or "command line" in source:
        return None
    full_instruction = instruction
    if extra:
        full_instruction += "

Additional context:
" + extra
    return {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": full_instruction},
            {"role": "assistant", "content": output},
        ],
        "source": "coding",
    }


def write_jsonl(path: Path, rows: list[dict]):
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "
")


def parse_args():
    parser = argparse.ArgumentParser(description="Prepare a balanced MATRIX NANO general-chat + coding SFT set.")
    parser.add_argument("--general-limit", type=int, default=8000)
    parser.add_argument("--code-limit", type=int, default=3000)
    parser.add_argument("--output", type=Path, default=Path("data-lora"))
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def stream_subset(dataset_id: str, limit: int, normalizer, label: str) -> list[dict]:
    dataset = load_dataset(dataset_id, split="train", streaming=True)
    selected = []
    examined = 0
    for row in dataset:
        examined += 1
        normalized = normalizer(row)
        if normalized is not None:
            selected.append(normalized)
        if len(selected) >= limit:
            break
        if examined % 1000 == 0:
            print(f"{label}: examined {examined:,}; selected {len(selected):,}/{limit:,}")
    print(f"{label}: selected {len(selected):,} examples")
    return selected


def main():
    args = parse_args()
    if args.general_limit < 100 or args.code_limit < 100:
        raise ValueError("Use at least 100 general and 100 coding examples for a useful mix.")
    random.seed(args.seed)
    print("Streaming general conversations...")
    general = stream_subset(GENERAL_DATASET, args.general_limit, normalize_general, "general")
    print("Streaming programming instructions...")
    coding = stream_subset(CODE_DATASET, args.code_limit, normalize_code, "coding")
    luau = [
        {
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": answer},
            ],
            "source": "roblox-luau",
        }
        for prompt, answer in LUAU_EXAMPLES
    ]

    if len(general) < 100 or len(coding) < 100:
        raise RuntimeError(
            "Not enough examples were read. Check the Hugging Face dataset IDs, access and dataset schema."
        )

    all_rows = general + coding + luau
    random.shuffle(all_rows)
    validation_count = max(1, int(len(all_rows) * 0.05))
    validation = all_rows[:validation_count]
    training = all_rows[validation_count:]

    args.output.mkdir(parents=True, exist_ok=True)
    write_jsonl(args.output / "train.jsonl", training)
    write_jsonl(args.output / "valid.jsonl", validation)
    info = {
        "general_dataset": GENERAL_DATASET,
        "coding_dataset": CODE_DATASET,
        "general_examples": len(general),
        "coding_examples": len(coding),
        "roblox_luau_examples": len(luau),
        "train_examples": len(training),
        "validation_examples": len(validation),
        "seed": args.seed,
    }
    (args.output / "data_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(json.dumps(info, indent=2))
    print(f"Prepared data at: {args.output.resolve()}")


if __name__ == "__main__":
    main()
