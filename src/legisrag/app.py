"""Ponto de entrada ASGI: ``uvicorn legisrag.app:app``."""

from legisrag import config
from legisrag.api import create_app
from legisrag.service import build_service

config.load_dotenv()
app = create_app(build_service)
