"""Modelos do corpus estruturado."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class TipoDispositivo(StrEnum):
    CAPUT = "caput"
    PARAGRAFO = "paragrafo"
    INCISO = "inciso"
    ALINEA = "alinea"
    ITEM = "item"


class Situacao(StrEnum):
    VIGENTE = "vigente"
    REVOGADO = "revogado"
    VETADO = "vetado"
    HISTORICO = "historico"
    """Só aparece riscado na fonte (revogado, renumerado ou criado por MP não convertida)."""


class TipoAnotacao(StrEnum):
    REDACAO_DADA = "redacao_dada"
    INCLUIDO = "incluido"
    REVOGADO = "revogado"
    RENUMERADO = "renumerado"
    VIDE = "vide"
    VIGENCIA = "vigencia"
    OUTRO = "outro"


class Anotacao(BaseModel):
    """Nota editorial do Planalto, como "(Redação dada pela Lei nº 13.853, de 2019)"."""

    tipo: TipoAnotacao
    texto: str
    norma: str | None = None
    ano: int | None = None
    href: str | None = None
    norma_link: str | None = None
    """Norma para a qual o link da nota aponta (pode divergir do texto por erro da fonte)."""


class VersaoAnterior(BaseModel):
    """Redação anterior exibida riscada no texto oficial do Planalto."""

    texto: str
    anotacoes: list[Anotacao] = Field(default_factory=list)
    ancora: str | None = None


class Dispositivo(BaseModel):
    tipo: TipoDispositivo
    rotulo: str
    texto: str
    situacao: Situacao = Situacao.VIGENTE
    anotacoes: list[Anotacao] = Field(default_factory=list)
    versoes_anteriores: list[VersaoAnterior] = Field(default_factory=list)
    ancora: str | None = None
    filhos: list[Dispositivo] = Field(default_factory=list)

    @property
    def alterado(self) -> bool:
        tipos = {TipoAnotacao.REDACAO_DADA, TipoAnotacao.INCLUIDO, TipoAnotacao.REVOGADO}
        return bool(self.versoes_anteriores) or any(a.tipo in tipos for a in self.anotacoes)

    def iter_tree(self) -> list[Dispositivo]:
        nodes = [self]
        for filho in self.filhos:
            nodes.extend(filho.iter_tree())
        return nodes


class Artigo(BaseModel):
    numero: str
    rotulo: str
    caput: Dispositivo
    paragrafos: list[Dispositivo] = Field(default_factory=list)
    estrutura: list[str] = Field(default_factory=list)
    ancora: str | None = None

    def dispositivos(self) -> list[Dispositivo]:
        nodes = self.caput.iter_tree()
        for paragrafo in self.paragrafos:
            nodes.extend(paragrafo.iter_tree())
        return nodes

    @property
    def situacao(self) -> Situacao:
        return self.caput.situacao

    @property
    def alterado(self) -> bool:
        return any(d.alterado for d in self.dispositivos())


class NormaAlteradora(BaseModel):
    norma: str
    ano: int


class Lei(BaseModel):
    id: str
    sigla: str
    nome: str
    titulo_oficial: str
    url: str
    artigos: list[Artigo]
    normas_alteradoras: list[NormaAlteradora] = Field(default_factory=list)
    inconsistencias_fonte: list[str] = Field(default_factory=list)

    def artigo(self, numero: str) -> Artigo:
        for artigo in self.artigos:
            if artigo.numero == numero:
                return artigo
        raise KeyError(f"{self.sigla}: art. {numero} não encontrado")

    @property
    def versao(self) -> str:
        if not self.normas_alteradoras:
            return "Texto original, sem alterações registradas pelo Planalto"
        ultima = self.normas_alteradoras[-1]
        return f"Texto atualizado do Planalto, com alterações até: {ultima.norma}"


class HistoricoDispositivo(BaseModel):
    """Alterações de um dispositivo coberto pelo trecho, com as redações anteriores do Planalto."""

    citacao: str
    texto_atual: str
    anotacoes: list[Anotacao] = Field(default_factory=list)
    versoes_anteriores: list[VersaoAnterior] = Field(default_factory=list)


class Chunk(BaseModel):
    """Unidade de recuperação: um dispositivo e seus filhos, nunca um corte por tamanho cego."""

    id: str
    lei_id: str
    sigla: str
    artigo: str
    dispositivo: str
    citacao: str
    texto: str
    contexto: str
    url: str
    alterado: bool
    situacao: Situacao
    historico: list[HistoricoDispositivo] = Field(default_factory=list)
