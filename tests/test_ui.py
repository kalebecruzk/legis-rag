from legisrag.models import Anotacao, HistoricoDispositivo, Situacao, TipoAnotacao
from legisrag.service import AVISO, Citacao, Modo, Resposta, Status
from legisrag.ui import LEIS, build_ui, format_historico, format_resposta, md
from legisrag.versions import (
    DispositivoHistorico,
    HistoricoArtigo,
    Op,
    Redacao,
    TrechoDiff,
)


def _cit(**kw: object) -> Citacao:
    base: dict[str, object] = {
        "numero": 1,
        "citacao": "LGPD, art. 5º, II",
        "lei": "LGPD",
        "artigo": "5",
        "dispositivo": "II",
        "texto": "II - dado pessoal sensível: dado pessoal sobre origem racial *ou* étnica",
        "url": "https://www.planalto.gov.br/l.htm#art5",
        "alterado": True,
        "relevancia": 0.9,
    }
    base.update(kw)
    return Citacao.model_validate(base)


def test_md_escapes_markdown_and_html() -> None:
    assert md("<script>*x*</script>") == "\\<script\\>\\*x\\*\\</script\\>"


def test_format_resposta_ok_with_citations_and_history() -> None:
    hist = HistoricoDispositivo(
        citacao="LGPD, art. 5º, II",
        texto_atual="II - ...",
        anotacoes=[
            Anotacao(tipo=TipoAnotacao.REDACAO_DADA, texto="Redação dada pela Lei nº 13.853")
        ],
    )
    r = Resposta(
        pergunta="p",
        status=Status.OK,
        modo=Modo.GERACAO,
        mensagem="Resposta gerada.",
        resposta="Dado sensível inclui origem racial [1].",
        citacoes=[_cit(citado_na_resposta=True, historico=[hist])],
    )
    out = format_resposta(r)
    assert "[LGPD, art. 5º, II](https://www.planalto.gov.br/l.htm#art5)" in out
    assert "**alterado**" in out and "citado na resposta" in out
    assert "\\*ou\\*" in out and "Redação dada pela Lei nº 13.853" in out
    assert out.endswith(f"**{AVISO}**")


def test_format_resposta_refusal_has_warning() -> None:
    r = Resposta(
        pergunta="p",
        status=Status.SEM_BASE_LEGAL,
        modo=Modo.SOMENTE_RECUPERACAO,
        mensagem="Não encontrei base legal.",
    )
    out = format_resposta(r)
    assert "Sem base legal" in out and "Dispositivos citados" not in out and AVISO in out


def test_format_historico() -> None:
    d = DispositivoHistorico(
        citacao="LGPD, art. 5º, VIII",
        situacao=Situacao("vigente"),
        texto_atual="VIII - novo",
        url="https://www.planalto.gov.br/l.htm#art5",
        redacoes_anteriores=[
            Redacao(
                texto="VIII - velho",
                diff_para_atual=[
                    TrechoDiff(op=Op.IGUAL, texto="VIII -"),
                    TrechoDiff(op=Op.REMOVIDO, texto="velho"),
                    TrechoDiff(op=Op.INCLUIDO, texto="novo"),
                ],
            )
        ],
    )
    h = HistoricoArtigo(lei="LGPD", artigo="5", url="https://x", alterado=True, dispositivos=[d])
    out = format_historico(h)
    assert "~~velho~~" in out and "**novo**" in out and "Redação anterior 1" in out
    assert AVISO in out and "LGPD, art. 5" in out
    rotulado = format_historico(h.model_copy(update={"artigo": "Art. 5º"}))
    assert "LGPD, Art. 5º]" in rotulado and "art. Art." not in rotulado
    vazio = format_historico(h.model_copy(update={"alterado": False, "dispositivos": []}))
    assert "Nenhuma alteração" in vazio


class FakeService:
    def __init__(self) -> None:
        self.perguntas: list[str] = []

    def ask(self, pergunta: str) -> Resposta:
        self.perguntas.append(pergunta)
        return Resposta(
            pergunta=pergunta,
            status=Status.SEM_BASE_LEGAL,
            modo=Modo.SOMENTE_RECUPERACAO,
            mensagem="Não encontrei base legal.",
        )

    def historico(self, lei: str, artigo: str) -> HistoricoArtigo:
        if artigo != "5":
            raise KeyError(artigo)
        return HistoricoArtigo(
            lei=lei, artigo=artigo, url="https://x", alterado=False, dispositivos=[]
        )


def test_build_ui_handlers() -> None:
    svc = FakeService()
    ui = build_ui(lambda: svc)  # type: ignore[arg-type,return-value]
    fns = {d.fn.__name__: d.fn for d in ui.fns.values() if d.fn is not None}
    perguntar, versoes = fns["perguntar"], fns["versoes"]
    assert "pelo menos 3" in perguntar("  ")
    assert "Sem base legal" in perguntar("x" * 600)
    assert svc.perguntas == ["x" * 500]
    lgpd = next(iter(LEIS))
    assert "Nenhuma alteração" in versoes(lgpd, " 5º ")
    assert "não encontrado" in versoes(lgpd, "999")
