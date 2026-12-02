from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Indicador = Literal["aprovacao", "reprovacao", "abandono", "distorcao"]
Etapa = Literal["FUN", "FUN_AI", "FUN_AF", "MED"]
Dependencia = Literal["total", "publica", "federal", "estadual", "municipal", "privada"]
Localizacao = Literal["total", "urbana", "rural"]
Ordem = Literal["maiores", "menores"]


class Execucao(BaseModel):
    id: int
    iniciado_em: datetime
    finalizado_em: datetime | None
    status: str
    linhas_lidas: int
    linhas_carregadas: int
    linhas_rejeitadas: int
    mensagem: str | None


class Saude(BaseModel):
    status: str = Field(examples=["ok"])
    banco: str = Field(examples=["ok"])
    ultima_ingestao: Execucao | None


class Opcao(BaseModel):
    codigo: str
    nome: str


class UF(BaseModel):
    sigla: str
    nome: str
    regiao: str


class IndicadorInfo(BaseModel):
    codigo: str
    nome: str
    unidade: str
    melhor: Literal["maior", "menor"] = Field(description="Se o valor maior ou menor é o desejável")


class Filtros(BaseModel):
    anos: list[int]
    ufs: list[UF]
    etapas: list[Opcao]
    dependencias: list[Opcao]
    localizacoes: list[Opcao]
    indicadores: list[IndicadorInfo]


class MunicipioItem(BaseModel):
    codigo_ibge: int = Field(examples=[2611606])
    nome: str = Field(examples=["Recife"])
    uf: str = Field(examples=["PE"])
    regiao: str


class PaginaMunicipios(BaseModel):
    total: int
    pagina: int
    por_pagina: int
    itens: list[MunicipioItem]


class PontoMunicipio(BaseModel):
    ano: int
    aprovacao: float | None
    reprovacao: float | None
    abandono: float | None
    distorcao: float | None
    populacao: int | None


class Municipio(BaseModel):
    codigo_ibge: int
    nome: str
    uf: str
    uf_nome: str
    regiao: str
    microrregiao: str | None
    mesorregiao: str | None
    populacao: int | None = Field(description="População mais recente disponível")
    ano_populacao: int | None
    fonte_populacao: str | None = Field(description="estimativa ou censo")
    serie: list[PontoMunicipio]


class KPI(BaseModel):
    indicador: str
    nome: str
    valor: float | None = Field(description="Mediana entre os municípios")
    valor_anterior: float | None
    variacao: float | None = Field(description="Diferença em pontos percentuais para o ano anterior")
    melhor: Literal["maior", "menor"]


class Resumo(BaseModel):
    ano: int
    ano_anterior: int | None
    municipios: int
    kpis: list[KPI]


class PontoSerie(BaseModel):
    ano: int
    valor: float | None
    municipios: int | None = None


class Serie(BaseModel):
    indicador: str
    brasil: list[PontoSerie]
    uf: list[PontoSerie] | None = None
    municipio: list[PontoSerie] | None = None


class ItemRanking(BaseModel):
    posicao: int
    codigo_ibge: int
    municipio: str
    uf: str
    valor: float
    populacao: int | None


class Ranking(BaseModel):
    indicador: str
    ano: int | None
    ordem: str
    itens: list[ItemRanking]


class ItemUF(BaseModel):
    uf: str
    regiao: str
    valor: float | None
    municipios: int


class PorUF(BaseModel):
    indicador: str
    ano: int | None
    itens: list[ItemUF]


class PontoDispersao(BaseModel):
    codigo_ibge: int
    municipio: str
    uf: str
    populacao: int
    valor: float


class Dispersao(BaseModel):
    indicador: str
    ano: int | None
    pontos: list[PontoDispersao]


class DetalheErro(BaseModel):
    campo: str
    erro: str


class Erro(BaseModel):
    status: int = Field(examples=[404])
    codigo: str = Field(examples=["nao_encontrado"])
    mensagem: str = Field(examples=["Município 9999999 não encontrado"])
    detalhes: list[DetalheErro] | None = None


class ErroResposta(BaseModel):
    erro: Erro
