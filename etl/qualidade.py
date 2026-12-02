import logging

import pandas as pd

log = logging.getLogger("etl.qualidade")

DEPENDENCIAS = {"total", "publica", "federal", "estadual", "municipal", "privada"}
LOCALIZACOES = {"total", "urbana", "rural"}
CHAVE = ["codigo_ibge", "ano", "etapa", "dependencia", "localizacao"]


def validar(
    df: pd.DataFrame, fonte: str, indicadores: list[str], municipios_validos: set[int]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    motivo = pd.Series(pd.NA, index=df.index, dtype="string")

    def marcar(condicao: pd.Series, texto: str) -> None:
        motivo.loc[condicao & motivo.isna()] = texto

    marcar(~df["codigo_ibge"].isin(municipios_validos), "município não existe em dim_municipio")

    marcar(~df["dependencia"].isin(DEPENDENCIAS), "dependência desconhecida")
    marcar(~df["localizacao"].isin(LOCALIZACOES), "localização desconhecida")

    marcar(df["_invalido"], "valor não numérico")

    for coluna in indicadores:
        fora = df[coluna].notna() & ((df[coluna] < 0) | (df[coluna] > 100))
        marcar(fora, f"{coluna} fora do intervalo 0-100")

    if fonte == "rendimento":
        soma = df["aprovacao"] + df["reprovacao"] + df["abandono"]
        marcar(soma.notna() & ((soma - 100).abs() > 1), "soma das taxas diferente de 100")

    rejeitadas = df[motivo.notna()].assign(motivo=motivo[motivo.notna()])
    boas = df[motivo.isna()]

    duplicadas = boas.duplicated(CHAVE, keep="last")
    if duplicadas.any():
        log.warning("%s: %s linhas duplicadas na chave (mantida a última)", fonte, int(duplicadas.sum()))
        boas = boas[~duplicadas]

    cobertura = boas["codigo_ibge"].nunique()
    if cobertura < 5000:
        log.warning("%s: só %s municípios com dados (esperado ~5.570)", fonte, cobertura)

    log.info("%s: %s linhas aprovadas | %s rejeitadas", fonte, len(boas), len(rejeitadas))
    return boas.drop(columns="_invalido"), rejeitadas.drop(columns="_invalido")
