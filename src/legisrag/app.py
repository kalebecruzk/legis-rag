"""Ponto de entrada ASGI: ``uvicorn legisrag.app:app``."""

from legisrag.api import create_app
from legisrag.service import build_service

app = create_app(build_service)
