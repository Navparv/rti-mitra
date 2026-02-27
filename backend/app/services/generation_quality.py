"""
Generation Quality Presets

User-friendly abstractions for AI generation settings.
Instead of exposing tokens/temperature/model directly, we provide intuitive quality modes.
"""

from dataclasses import dataclass
from typing import Literal

QualityMode = Literal["quick", "standard", "professional", "premium"]


@dataclass
class GenerationPreset:
    """Configuration for a generation quality preset."""
    name: str
    description: str
    model: str
    temperature: float
    max_tokens: int
    estimated_time: str  # User-friendly time estimate
    credit_multiplier: float  # Cost multiplier (1.0 = base cost)


# ═══════════════════════════════════════════
#  Quality Presets
# ═══════════════════════════════════════════

GENERATION_PRESETS: dict[QualityMode, GenerationPreset] = {
    "quick": GenerationPreset(
        name="Quick Draft",
        description="Fast generation with essential content. Good for initial drafts or simple documents.",
        model="gpt-4o-mini",
        temperature=0.8,
        max_tokens=2000,
        estimated_time="5-10 seconds",
        credit_multiplier=0.5,
    ),
    "standard": GenerationPreset(
        name="Standard",
        description="Balanced quality and speed. Suitable for most legal documents.",
        model="gpt-4o",
        temperature=0.7,
        max_tokens=4000,
        estimated_time="10-20 seconds",
        credit_multiplier=1.0,
    ),
    "professional": GenerationPreset(
        name="Professional",
        description="High-quality, comprehensive documents with detailed legal language and thorough coverage.",
        model="gpt-4o",
        temperature=0.5,
        max_tokens=6000,
        estimated_time="20-30 seconds",
        credit_multiplier=1.5,
    ),
    "premium": GenerationPreset(
        name="Premium",
        description="Best-in-class generation using the most advanced AI model. Maximum detail and legal precision.",
        model="o3-mini",  # Latest reasoning model
        temperature=1,  # o3 models require temperature=1
        max_tokens=8000,
        estimated_time="30-60 seconds",
        credit_multiplier=2.0,
    ),
}


def get_preset(mode: QualityMode) -> GenerationPreset:
    """Get generation preset by quality mode."""
    return GENERATION_PRESETS.get(mode, GENERATION_PRESETS["standard"])


def get_all_presets() -> list[dict]:
    """Get all presets as a list of dicts for API responses."""
    return [
        {
            "mode": mode,
            "name": preset.name,
            "description": preset.description,
            "estimated_time": preset.estimated_time,
            "credit_multiplier": preset.credit_multiplier,
        }
        for mode, preset in GENERATION_PRESETS.items()
    ]


# ═══════════════════════════════════════════
#  Helper to apply preset to API calls
# ═══════════════════════════════════════════

def get_generation_params(mode: QualityMode = "standard") -> dict:
    """
    Get the API parameters for a given quality mode.
    
    Returns dict with: model, temperature, max_tokens
    """
    preset = get_preset(mode)
    
    # Handle reasoning models that need different param names
    if preset.model.startswith("o3") or preset.model.startswith("o1"):
        return {
            "model": preset.model,
            "temperature": 1,  # Reasoning models require temp=1
            "max_completion_tokens": preset.max_tokens,
        }
    
    return {
        "model": preset.model,
        "temperature": preset.temperature,
        "max_tokens": preset.max_tokens,
    }
