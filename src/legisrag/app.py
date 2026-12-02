"""Ponto de entrada ASGI: ``uvicorn legisrag.app:app`` (interface em /, API em /docs)."""

import gradio as gr

from legisrag import config
from legisrag.api import create_app
from legisrag.service import AnswerService, build_service
from legisrag.ui import build_ui

config.load_dotenv()
api = create_app(build_service)


def _service() -> AnswerService:
    svc: AnswerService = api.state.service
    return svc


app = gr.mount_gradio_app(api, build_ui(_service), path="/", footer_links=[])
