"""Municípios e estados a partir da API de Localidades do IBGE.

Extrair -> Transformar -> Carregar, cada passo numa função separada.
"""

import logging

import requests

log = logging.getLogger("etl.ibge")

URL_MUNICIPIOS = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios"


# ---------- EXTRAIR ----------

def extrair_municipios() -> list[dict]:
    """Baixa a lista oficial de municípios do IBGE (JSON)."""
    log.info("baixando lista de municípios do IBGE")
    resposta = requests.get(URL_MUNICIPIOS, timeout=60)
    resposta.raise_for_status()  # se der erro HTTP (ex.: 500), para aqui
    dados = resposta.json()
    log.info("municípios recebidos: %s", len(dados))
    return dados


# ---------- TRANSFORMAR ----------

def _uf_do_municipio(municipio: dict) -> dict:
    """Acha a UF dentro do JSON.

    O caminho normal é municipio > microrregiao > mesorregiao > UF.
    Municípios criados recentemente podem vir sem microrregião; nesse caso
    a UF é buscada pela região imediata.
    """
    micro = municipio.get("microrregiao") or {}
    meso = micro.get("mesorregiao") or {}
    if meso.get("UF"):
        return meso["UF"]
    return municipio["regiao-imediata"]["regiao-intermediaria"]["UF"]


def transformar_municipios(dados: list[dict]) -> tuple[list[dict], list[dict]]:
    """Separa o JSON em duas listas: estados (dim_uf) e municípios (dim_municipio)."""
    ufs: dict[int, dict] = {}
    municipios: list[dict] = []

    for m in dados:
        uf = _uf_do_municipio(m)
        ufs[uf["id"]] = {
            "id": uf["id"],
            "sigla": uf["sigla"],
            "nome": uf["nome"],
            "regiao": uf["regiao"]["nome"],
        }
        micro = m.get("microrregiao") or {}
        meso = micro.get("mesorregiao") or {}
        municipios.append(
            {
                "codigo_ibge": int(m["id"]),
                "nome": m["nome"].strip(),
                "uf_id": uf["id"],
                "microrregiao": micro.get("nome"),
                "mesorregiao": meso.get("nome"),
            }
        )

    log.info("estados: %s | municípios: %s", len(ufs), len(municipios))
    return list(ufs.values()), municipios


# ---------- CARREGAR ----------

SQL_UF = """
    INSERT INTO dim_uf (id, sigla, nome, regiao)
    VALUES (%(id)s, %(sigla)s, %(nome)s, %(regiao)s)
    ON CONFLICT (id) DO UPDATE
       SET sigla = EXCLUDED.sigla, nome = EXCLUDED.nome, regiao = EXCLUDED.regiao
"""

SQL_MUNICIPIO = """
    INSERT INTO dim_municipio (codigo_ibge, nome, uf_id, microrregiao, mesorregiao)
    VALUES (%(codigo_ibge)s, %(nome)s, %(uf_id)s, %(microrregiao)s, %(mesorregiao)s)
    ON CONFLICT (codigo_ibge) DO UPDATE
       SET nome = EXCLUDED.nome,
           uf_id = EXCLUDED.uf_id,
           microrregiao = EXCLUDED.microrregiao,
           mesorregiao = EXCLUDED.mesorregiao
"""


def carregar_municipios(conn, ufs: list[dict], municipios: list[dict]) -> int:
    """Grava estados e municípios com UPSERT (insere ou atualiza).

    ON CONFLICT ... DO UPDATE: se o código já existe, atualiza em vez de
    duplicar. Por isso dá para rodar o ETL quantas vezes quiser.
    Tudo dentro de uma transação: ou grava tudo, ou nada.
    """
    with conn.transaction():
        with conn.cursor() as cur:
            cur.executemany(SQL_UF, ufs)
            cur.executemany(SQL_MUNICIPIO, municipios)
    log.info("dim_uf e dim_municipio atualizadas")
    return len(ufs) + len(municipios)


# =====================================================================
# POPULAÇÃO (API SIDRA do IBGE)
# =====================================================================
#
# Duas tabelas do SIDRA:
#   - 6579 (variável 9324): estimativas anuais de população
#     -> não existem para 2022 e 2023
#   - 4709 (variável 93): população do Censo Demográfico 2022
# Para 2023 não há número oficial; a visão mv_indicadores usa o valor
# mais recente anterior (o do Censo 2022).

URL_SIDRA = "https://apisidra.ibge.gov.br/values/t/{tabela}/n6/all/v/{variavel}/p/{ano}"

SERIES_POPULACAO = [
    # (fonte, tabela, variável, anos)
    ("estimativa", 6579, 9324, [2019, 2020, 2021, 2024, 2025]),
    ("censo", 4709, 93, [2022]),
]


def extrair_populacao(tabela: int, variavel: int, ano: int) -> list[dict]:
    """Baixa a população de todos os municípios num ano (uma requisição por ano)."""
    url = URL_SIDRA.format(tabela=tabela, variavel=variavel, ano=ano)
    log.info("baixando população %s (tabela %s)", ano, tabela)
    resposta = requests.get(url, timeout=120)
    resposta.raise_for_status()
    return resposta.json()


def transformar_populacao(dados: list[dict], fonte: str) -> list[dict]:
    """O SIDRA devolve uma lista em que o 1º item é o cabeçalho (nome de cada campo).

    Uso o cabeçalho para descobrir qual campo tem o código do município e
    qual tem o ano, em vez de supor que é sempre D1C ou D3C.
    """
    cabecalho, linhas = dados[0], dados[1:]
    campo_municipio = next(k for k, v in cabecalho.items() if v == "Município (Código)")
    campo_ano = next(k for k, v in cabecalho.items() if v == "Ano (Código)")

    resultado = []
    for linha in linhas:
        valor = str(linha["V"]).strip()
        resultado.append(
            {
                "codigo_ibge": int(linha[campo_municipio]),
                "ano": int(linha[campo_ano]),
                # O SIDRA usa "...", "-" ou "X" para valor ausente/sigiloso -> NULL
                "populacao": int(valor) if valor.isdigit() else None,
                "fonte": fonte,
            }
        )
    return resultado


SQL_POPULACAO = """
    INSERT INTO fato_populacao (municipio_id, ano, populacao, fonte)
    VALUES (%(municipio_id)s, %(ano)s, %(populacao)s, %(fonte)s)
    ON CONFLICT (municipio_id, ano) DO UPDATE
       SET populacao = EXCLUDED.populacao, fonte = EXCLUDED.fonte
"""


def carregar_populacao(conn, linhas: list[dict], ids_municipio: dict[int, int]) -> int:
    """Grava a população trocando o código IBGE pelo id do município."""
    validas = []
    for linha in linhas:
        municipio_id = ids_municipio.get(linha["codigo_ibge"])
        if municipio_id is None:
            log.warning("população: município %s não está em dim_municipio", linha["codigo_ibge"])
            continue
        validas.append({**linha, "municipio_id": municipio_id})

    with conn.transaction():
        with conn.cursor() as cur:
            cur.executemany(SQL_POPULACAO, validas)
    return len(validas)


def processar_populacao(conn, ids_municipio: dict[int, int]) -> tuple[int, int]:
    """Baixa e grava todos os anos. Um ano que falhar não impede os outros."""
    lidas = carregadas = 0
    for fonte, tabela, variavel, anos in SERIES_POPULACAO:
        for ano in anos:
            try:
                dados = extrair_populacao(tabela, variavel, ano)
                linhas = transformar_populacao(dados, fonte)
                gravadas = carregar_populacao(conn, linhas, ids_municipio)
                log.info("população %s (%s): %s municípios gravados", ano, fonte, gravadas)
                lidas += len(linhas)
                carregadas += gravadas
            except Exception:
                conn.rollback()
                log.exception("população %s: erro, seguindo para o próximo ano", ano)
    return lidas, carregadas
