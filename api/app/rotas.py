from fastapi import APIRouter, Depends, HTTPException, Path, Query

from app import consultas as q
from app import schemas as s
from app.db import get_conn, pool

router = APIRouter(
    prefix="/api/v1",
    responses={
        404: {"model": s.ErroResposta, "description": "Recurso não encontrado"},
        422: {"model": s.ErroResposta, "description": "Parâmetros inválidos"},
        500: {"model": s.ErroResposta, "description": "Erro interno"},
    },
)


def recorte(
    etapa: s.Etapa = Query("FUN", description="FUN (fundamental), FUN_AI, FUN_AF ou MED (médio)"),
    dependencia: s.Dependencia = Query("total", description="Rede de ensino"),
    localizacao: s.Localizacao = Query("total", description="Localização da escola"),
    uf: str | None = Query(None, pattern="^[A-Z]{2}$", description="Sigla da UF, ex.: PE"),
) -> dict:
    return {"etapa": etapa, "dependencia": dependencia, "localizacao": localizacao, "uf": uf}


def _num(valor):
    return None if valor is None else round(float(valor), 2)


@router.get("/saude", response_model=s.Saude, tags=["Geral"],
            summary="Verifica se a API e o banco estão funcionando")
def saude():
    try:
        with pool.connection(timeout=5) as conn:
            conn.execute("SELECT 1")
            ultima = q.ultima_ingestao(conn)
    except Exception as erro:
        raise HTTPException(503, "Banco de dados indisponível") from erro
    return {"status": "ok", "banco": "ok", "ultima_ingestao": ultima}


@router.get("/filtros", response_model=s.Filtros, tags=["Geral"],
            summary="Valores válidos para os filtros (anos, UFs, etapas, redes...)")
def filtros(conn=Depends(get_conn)):
    return q.filtros(conn)


@router.get("/ingestoes", response_model=list[s.Execucao], tags=["Geral"],
            summary="Últimas execuções do ETL")
def ingestoes(limite: int = Query(10, ge=1, le=100), conn=Depends(get_conn)):
    return q.ingestoes(conn, limite)


@router.get("/municipios", response_model=s.PaginaMunicipios, tags=["Municípios"],
            summary="Lista municípios, com busca por nome (sem acento) e filtro por UF")
def municipios(
    busca: str | None = Query(None, min_length=2, max_length=60, examples=["sao jose"]),
    uf: str | None = Query(None, pattern="^[A-Z]{2}$"),
    pagina: int = Query(1, ge=1),
    por_pagina: int = Query(20, ge=1, le=100),
    conn=Depends(get_conn),
):
    linhas = q.listar_municipios(conn, busca, uf, por_pagina, (pagina - 1) * por_pagina)
    total = linhas[0]["total"] if linhas else 0
    return {"total": total, "pagina": pagina, "por_pagina": por_pagina, "itens": linhas}


@router.get("/municipios/{codigo_ibge}", response_model=s.Municipio, tags=["Municípios"],
            summary="Ficha do município: perfil, população e série histórica dos indicadores")
def municipio(
    codigo_ibge: int = Path(ge=1100000, le=5399999, examples=[2611606]),
    filtros: dict = Depends(recorte),
    conn=Depends(get_conn),
):
    perfil = q.perfil_municipio(conn, codigo_ibge)
    if perfil is None:
        raise HTTPException(404, f"Município {codigo_ibge} não encontrado")
    serie = q.serie_municipio(conn, codigo_ibge, filtros)
    return {**perfil, "serie": serie}


@router.get("/indicadores/resumo", response_model=s.Resumo, tags=["Indicadores"],
            summary="KPIs: mediana de cada indicador e variação em relação ao ano anterior")
def resumo(
    ano: int | None = Query(None, ge=2000, le=2100, description="Vazio = ano mais recente"),
    filtros: dict = Depends(recorte),
    conn=Depends(get_conn),
):
    linhas = q.resumo(conn, ano, filtros)
    if not linhas:
        raise HTTPException(404, "Não há dados para esse recorte")
    atual = linhas[0]
    anterior = linhas[1] if len(linhas) > 1 else {}
    kpis = []
    for codigo, info in q.INDICADORES.items():
        valor, antes = _num(atual.get(codigo)), _num(anterior.get(codigo))
        variacao = round(valor - antes, 2) if valor is not None and antes is not None else None
        kpis.append({"indicador": codigo, "nome": info["nome"], "valor": valor,
                     "valor_anterior": antes, "variacao": variacao, "melhor": info["melhor"]})
    return {"ano": atual["ano"], "ano_anterior": anterior.get("ano"),
            "municipios": atual["municipios"], "kpis": kpis}


@router.get("/indicadores/serie", response_model=s.Serie, tags=["Indicadores"],
            summary="Evolução anual do indicador: Brasil, UF e município")
def serie(
    indicador: s.Indicador = Query("abandono"),
    codigo_ibge: int | None = Query(None, ge=1100000, le=5399999, description="Inclui a série do município"),
    filtros: dict = Depends(recorte),
    conn=Depends(get_conn),
):
    def pontos(linhas):
        return [{"ano": r["ano"], "valor": _num(r["valor"]), "municipios": r.get("municipios")}
                for r in linhas]

    resposta = {"indicador": indicador,
                "brasil": pontos(q.serie(conn, indicador, {**filtros, "uf": None}))}
    if filtros["uf"]:
        resposta["uf"] = pontos(q.serie(conn, indicador, filtros))
    if codigo_ibge:
        resposta["municipio"] = pontos(q.serie_um_municipio(conn, indicador, codigo_ibge, filtros))
    return resposta


@router.get("/indicadores/ranking", response_model=s.Ranking, tags=["Indicadores"],
            summary="Municípios com os maiores ou menores valores do indicador")
def ranking(
    indicador: s.Indicador = Query("abandono"),
    ano: int | None = Query(None, ge=2000, le=2100),
    ordem: s.Ordem = Query("maiores"),
    limite: int = Query(10, ge=1, le=100),
    populacao_minima: int = Query(0, ge=0, description="Ignora municípios menores (taxas instáveis)"),
    filtros: dict = Depends(recorte),
    conn=Depends(get_conn),
):
    linhas = q.ranking(conn, indicador, ano, filtros, ordem, limite, populacao_minima)
    itens = [{**r, "posicao": i + 1} for i, r in enumerate(linhas)]
    return {"indicador": indicador, "ano": linhas[0]["ano"] if linhas else ano,
            "ordem": ordem, "itens": itens}


@router.get("/indicadores/por-uf", response_model=s.PorUF, tags=["Indicadores"],
            summary="Mediana do indicador em cada UF")
def por_uf(
    indicador: s.Indicador = Query("abandono"),
    ano: int | None = Query(None, ge=2000, le=2100),
    filtros: dict = Depends(recorte),
    conn=Depends(get_conn),
):
    linhas = q.por_uf(conn, indicador, ano, {**filtros, "uf": None})
    itens = [{**r, "valor": _num(r["valor"])} for r in linhas]
    return {"indicador": indicador, "ano": linhas[0]["ano"] if linhas else ano, "itens": itens}


@router.get("/indicadores/dispersao", response_model=s.Dispersao, tags=["Indicadores"],
            summary="Indicador x população de cada município (para gráfico de dispersão)")
def dispersao(
    indicador: s.Indicador = Query("abandono"),
    ano: int | None = Query(None, ge=2000, le=2100),
    filtros: dict = Depends(recorte),
    conn=Depends(get_conn),
):
    linhas = q.dispersao(conn, indicador, ano, filtros)
    return {"indicador": indicador, "ano": linhas[0]["ano"] if linhas else ano, "pontos": linhas}
