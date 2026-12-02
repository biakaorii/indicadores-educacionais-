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
