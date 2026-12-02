"""Gravação das tabelas de fatos do INEP no banco.

Estratégia (rápida e sem duplicar):
  1. COPY: copia todas as linhas de uma vez para uma tabela temporária
  2. INSERT ... SELECT ... ON CONFLICT DO UPDATE: passa da temporária para a
     tabela de fatos; se a linha já existe (mesma chave), atualiza os valores
Tudo numa transação: se algo falhar, nada é gravado.
"""

import logging

import pandas as pd

log = logging.getLogger("etl.carga")

TABELAS = {
    "rendimento": ("fato_rendimento", ["aprovacao", "reprovacao", "abandono"]),
    "distorcao": ("fato_distorcao", ["distorcao"]),
}
CHAVES = ["municipio_id", "ano", "etapa_id", "dependencia_id", "localizacao_id"]


def buscar_ids(conn) -> dict[str, dict]:
    """Lê as dimensões e monta dicionários código -> id. Ex.: {'MED': 4}"""
    ids = {}
    consultas = {
        "municipio": "SELECT codigo_ibge, id FROM dim_municipio",
        "etapa": "SELECT codigo, id FROM dim_etapa",
        "dependencia": "SELECT codigo, id FROM dim_dependencia",
        "localizacao": "SELECT codigo, id FROM dim_localizacao",
    }
    with conn.cursor() as cur:
        for nome, sql in consultas.items():
            cur.execute(sql)
            ids[nome] = dict(cur.fetchall())
    return ids


def carregar_fato(conn, fonte: str, df: pd.DataFrame, ids: dict) -> int:
    tabela, indicadores = TABELAS[fonte]

    # Troca os códigos pelos ids das dimensões (é o que a tabela de fatos guarda)
    linhas = pd.DataFrame(
        {
            "municipio_id": df["codigo_ibge"].map(ids["municipio"]),
            "ano": df["ano"],
            "etapa_id": df["etapa"].map(ids["etapa"]),
            "dependencia_id": df["dependencia"].map(ids["dependencia"]),
            "localizacao_id": df["localizacao"].map(ids["localizacao"]),
        }
    )
    for coluna in indicadores:
        linhas[coluna] = df[coluna].round(2)

    # Vazio (NaN) precisa virar None para chegar no banco como NULL
    linhas = linhas.astype(object).where(linhas.notna(), None)

    colunas = CHAVES + indicadores
    lista_colunas = ", ".join(colunas)
    atualizar = ", ".join(f"{c} = EXCLUDED.{c}" for c in indicadores)

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(f"CREATE TEMP TABLE tmp_carga (LIKE {tabela}) ON COMMIT DROP")
            with cur.copy(f"COPY tmp_carga ({lista_colunas}) FROM STDIN") as copia:
                for registro in linhas.itertuples(index=False):
                    copia.write_row(registro)
            cur.execute(
                f"""
                INSERT INTO {tabela} ({lista_colunas})
                SELECT {lista_colunas} FROM tmp_carga
                ON CONFLICT ({", ".join(CHAVES)}) DO UPDATE SET {atualizar}
                """
            )
            gravadas = cur.rowcount

    log.info("%s: %s linhas gravadas (inseridas ou atualizadas)", tabela, gravadas)
    return gravadas


def atualizar_visao(conn) -> None:
    """Recalcula a visão materializada que a API vai consultar."""
    with conn.cursor() as cur:
        cur.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY mv_indicadores")
    conn.commit()
    log.info("mv_indicadores atualizada")
