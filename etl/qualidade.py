"""Regras de qualidade aplicadas antes de gravar no banco.

Cada linha que quebra uma regra é separada com o motivo e vai para a tabela
ingestao_rejeicao. As linhas boas seguem para a carga.
"""

import logging

import pandas as pd

log = logging.getLogger("etl.qualidade")

DEPENDENCIAS = {"total", "publica", "federal", "estadual", "municipal", "privada"}
LOCALIZACOES = {"total", "urbana", "rural"}
CHAVE = ["codigo_ibge", "ano", "etapa", "dependencia", "localizacao"]


def validar(
    df: pd.DataFrame, fonte: str, indicadores: list[str], municipios_validos: set[int]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devolve (linhas_boas, linhas_rejeitadas). As rejeitadas ganham a coluna 'motivo'."""
    motivo = pd.Series(pd.NA, index=df.index, dtype="string")

    def marcar(condicao: pd.Series, texto: str) -> None:
        # Guarda só o primeiro motivo de cada linha
        motivo.loc[condicao & motivo.isna()] = texto

    # Regra 1: o município precisa existir na dimensão (veio do IBGE)
    marcar(~df["codigo_ibge"].isin(municipios_validos), "município não existe em dim_municipio")

    # Regra 2: rede e localização precisam ser valores conhecidos
    marcar(~df["dependencia"].isin(DEPENDENCIAS), "dependência desconhecida")
    marcar(~df["localizacao"].isin(LOCALIZACOES), "localização desconhecida")

    # Regra 3: célula com texto que não é número
    marcar(df["_invalido"], "valor não numérico")

    # Regra 4: taxas entre 0 e 100
    for coluna in indicadores:
        fora = df[coluna].notna() & ((df[coluna] < 0) | (df[coluna] > 100))
        marcar(fora, f"{coluna} fora do intervalo 0-100")

    # Regra 5 (só rendimento): aprovação + reprovação + abandono deve dar 100
    if fonte == "rendimento":
        soma = df["aprovacao"] + df["reprovacao"] + df["abandono"]
        marcar(soma.notna() & ((soma - 100).abs() > 1), "soma das taxas diferente de 100")

    rejeitadas = df[motivo.notna()].assign(motivo=motivo[motivo.notna()])
    boas = df[motivo.isna()]

    # Regra 6: duplicatas na chave -> fica a última ocorrência
    duplicadas = boas.duplicated(CHAVE, keep="last")
    if duplicadas.any():
        log.warning("%s: %s linhas duplicadas na chave (mantida a última)", fonte, int(duplicadas.sum()))
        boas = boas[~duplicadas]

    # Aviso de cobertura: esperamos quase todos os municípios do Brasil
    cobertura = boas["codigo_ibge"].nunique()
    if cobertura < 5000:
        log.warning("%s: só %s municípios com dados (esperado ~5.570)", fonte, cobertura)

    log.info("%s: %s linhas aprovadas | %s rejeitadas", fonte, len(boas), len(rejeitadas))
    return boas.drop(columns="_invalido"), rejeitadas.drop(columns="_invalido")
