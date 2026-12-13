import json
import os
from pathlib import Path

from .models import Profile

PROFILES_DIR = Path(__file__).resolve().parents[2] / "profiles"


def load_profile(name_or_path: str | Path) -> Profile:
    p = Path(name_or_path)
    if not p.suffix:
        p = PROFILES_DIR / f"{name_or_path}.json"
    return Profile.model_validate(json.loads(p.read_text(encoding="utf-8")))


def llm_settings() -> dict[str, str]:
    mode = os.environ.get("LLM_MODE", "disabled")
    if mode not in {"disabled", "ollama", "groq"}:
        raise ValueError(f"LLM_MODE inválido: {mode}")
    return {k: os.environ.get(k, "") for k in ("BASE_URL", "API_KEY", "MODEL")} | {"LLM_MODE": mode}
