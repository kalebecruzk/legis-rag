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
