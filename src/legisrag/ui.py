"""Interface web em português do Brasil (Gradio), servida junto com a API."""

from __future__ import annotations

import re
from collections.abc import Callable

import gradio as gr

from legisrag.service import AVISO, AnswerService, Resposta, Status
from legisrag.versions import HistoricoArtigo, Op

MAX_PERGUNTA = 500
EXEMPLOS = [
    "O que a LGPD considera dado pessoal sensível?",
    "O controlador precisa comunicar vazamento de dados ao titular?",
    "Por quanto tempo o provedor de aplicações deve guardar os registros de acesso?",
    "Posso desistir de uma compra feita pela internet?",
    "Qual é a receita de bolo de chocolate?",
]
LEIS = {
    "LGPD (Lei 13.709/2018)": "lgpd",
    "Marco Civil (Lei 12.965/2014)": "mci",
    "CDC (Lei 8.078/1990)": "cdc",
}
_MD_ESPECIAIS = re.compile(r"([\\`*_{}\[\]<>()#+!|~])")


def md(texto: str) -> str:
    """Escapa texto da lei ou do usuário para não virar Markdown/HTML."""
    return _MD_ESPECIAIS.sub(r"\\\1", texto).replace("\n", "  \n")


def format_resposta(r: Resposta) -> str:
    partes: list[str] = []
    if r.status is Status.SEM_BASE_LEGAL:
        partes.append(f"### Sem base legal\n\n{md(r.mensagem)}")
    else:
        partes.append(f"### {md(r.mensagem)}")
        if r.resposta:
            partes.append(md(r.resposta))
        partes.append("#### Dispositivos citados")
        for c in r.citacoes:
            selo = " · **alterado**" if c.alterado else ""
            usado = " · citado na resposta" if c.citado_na_resposta else ""
            partes.append(
                f"**[{c.numero}] [{md(c.citacao)}]({c.url})**{selo}{usado}\n\n> {md(c.texto)}"
            )
            for h in c.historico:
                notas = "; ".join(md(a.texto) for a in h.anotacoes)
                if notas:
                    partes.append(f"<sub>Alteração em {md(h.citacao)}: {notas}</sub>")
    partes.append(f"---\n**{AVISO}**")
    return "\n\n".join(partes)


def _diff(trechos: list[tuple[Op, str]]) -> str:
    out = []
    for op, texto in trechos:
        if op is Op.REMOVIDO:
            out.append(f"~~{md(texto)}~~")
        elif op is Op.INCLUIDO:
            out.append(f"**{md(texto)}**")
        else:
            out.append(md(texto))
    return " ".join(out)


def format_historico(h: HistoricoArtigo) -> str:
    rotulo = h.artigo if h.artigo.lower().startswith("art") else f"art. {h.artigo}"
    titulo = f"### [{md(h.lei)}, {md(rotulo)}]({h.url})"
    if not h.alterado:
        return f"{titulo}\n\nNenhuma alteração registrada no texto oficial.\n\n---\n**{AVISO}**"
    partes = [titulo, md(h.fonte), "Legenda: ~~texto removido~~ · **texto incluído**"]
    for d in h.dispositivos:
        notas = "; ".join(md(a.texto) for a in d.anotacoes)
        partes.append(f"#### [{md(d.citacao)}]({d.url}) — {d.situacao.value}\n\n{notas}")
        partes.append(f"**Redação atual:**\n\n> {md(d.texto_atual)}")
        for i, red in enumerate(d.redacoes_anteriores, 1):
            partes.append(f"**Redação anterior {i}:**\n\n> {md(red.texto)}")
            if red.diff_para_atual:
                diff = _diff([(t.op, t.texto) for t in red.diff_para_atual])
                partes.append(f"**Diferença para a redação atual:**\n\n> {diff}")
    partes.append(f"---\n**{AVISO}**")
    return "\n\n".join(partes)


def build_ui(get_service: Callable[[], AnswerService]) -> gr.Blocks:
    def perguntar(pergunta: str) -> str:
        pergunta = (pergunta or "").strip()
        if len(pergunta) < 3:
            return f"Digite uma pergunta com pelo menos 3 caracteres.\n\n---\n**{AVISO}**"
        return format_resposta(get_service().ask(pergunta[:MAX_PERGUNTA]))

    def versoes(lei: str, artigo: str) -> str:
        artigo = (artigo or "").strip().upper().removesuffix("º").removesuffix("°")
        try:
            return format_historico(get_service().historico(LEIS[lei], artigo))
        except KeyError:
            return f"Artigo não encontrado: {md(artigo or '(vazio)')}.\n\n---\n**{AVISO}**"

    with gr.Blocks(title="LegisRAG") as ui:
        gr.Markdown(
            "# LegisRAG\nPerguntas sobre a **LGPD**, o **Marco Civil da Internet** e o "
            "**Código de Defesa do Consumidor**, com citação do artigo exato e link para o texto "
            f"oficial do Planalto. Sem base legal, o sistema recusa.\n\n**{AVISO}**"
        )
        with gr.Tab("Perguntar"):
            pergunta = gr.Textbox(
                label="Sua pergunta",
                placeholder="Ex.: o que é dado pessoal sensível?",
                max_length=MAX_PERGUNTA,
                lines=1,
            )
            enviar = gr.Button("Perguntar", variant="primary")
            saida = gr.Markdown(label="Resposta")
            gr.Examples(
                EXEMPLOS,
                inputs=pergunta,
                outputs=saida,
                fn=perguntar,
                run_on_click=True,
                cache_examples=False,
                label="Exemplos",
            )
            enviar.click(perguntar, pergunta, saida)
            pergunta.submit(perguntar, pergunta, saida)
        with gr.Tab("Comparar versões"):
            gr.Markdown("Veja se um artigo foi alterado e compare com a redação anterior.")
            with gr.Row():
                lei = gr.Dropdown(list(LEIS), value=next(iter(LEIS)), label="Lei")
                artigo = gr.Textbox(label="Artigo", placeholder="Ex.: 5, 55-J")
            comparar = gr.Button("Comparar", variant="primary")
            hist = gr.Markdown()
            gr.Examples(
                [["LGPD (Lei 13.709/2018)", "5"], ["CDC (Lei 8.078/1990)", "6"]],
                inputs=[lei, artigo],
                outputs=hist,
                fn=versoes,
                run_on_click=True,
                cache_examples=False,
                label="Exemplos",
            )
            comparar.click(versoes, [lei, artigo], hist)
            artigo.submit(versoes, [lei, artigo], hist)
        gr.Markdown(
            "Fontes: textos oficiais do [Planalto](https://www.planalto.gov.br). "
            "API em [/docs](/docs). Código no "
            "[GitHub](https://github.com/kalebecruzk/legis-rag)."
        )
    return ui  # type: ignore[no-any-return]
