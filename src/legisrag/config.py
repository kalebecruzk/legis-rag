"""Caminhos e configuração lidos do ambiente."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    """Diretório de dados (sobrescrevível por ``LEGISRAG_DATA_DIR``)."""
    return Path(os.environ.get("LEGISRAG_DATA_DIR", PROJECT_ROOT / "data"))


def raw_dir() -> Path:
    return data_dir() / "raw"


def processed_dir() -> Path:
    return data_dir() / "processed"


def manifest_path() -> Path:
    return raw_dir() / "manifest.json"


def index_dir() -> Path:
    return Path(os.environ.get("LEGISRAG_INDEX_DIR", data_dir() / "index"))


def model_cache_dir() -> Path:
    return Path(os.environ.get("LEGISRAG_MODEL_CACHE", data_dir() / "models"))


def env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    return float(raw) if raw else default


def env_str(name: str, default: str) -> str:
    return os.environ.get(name) or default


def load_dotenv(path: Path | None = None) -> None:
    """Carrega KEY=VALOR de um .env sem sobrescrever variáveis já definidas no ambiente."""
    path = path or PROJECT_ROOT / ".env"
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        value = value.split(" #", 1)[0].strip().strip("'\"")
        if key.strip() and value:
            os.environ.setdefault(key.strip(), value)
