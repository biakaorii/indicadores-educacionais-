import logging
import re
import unicodedata
from pathlib import Path

import pandas as pd

log = logging.getLogger("etl.inep")

PASTA_INEP = Path("data/raw/inep")

ETAPAS = ["FUN", "FUN_AI", "FUN_AF", "MED"]

COLUNAS = {
    "rendimento": {
        "aprovacao": "1_CAT_{e}",
        "reprovacao": "2_CAT_{e}",
        "abandono": "3_CAT_{e}",
    },
    "distorcao": {
        "distorcao": "{e}_CAT_0",
    },
}

AUSENTES = {"", "--", "-", "...", "x", "X"}

_IDENTIFICACAO = ["NU_ANO_CENSO", "NO_REGIAO", "SG_UF", "CO_MUNICIPIO",
                  "NO_MUNICIPIO", "NO_CATEGORIA", "NO_DEPENDENCIA"]
_ETAPAS_COMPLETAS = (["FUN", "FUN_AI", "FUN_AF"] + [f"FUN_{i:02d}" for i in range(1, 10)]
                     + ["MED"] + [f"MED_{i:02d}" for i in range(1, 5)])
COLUNAS_PADRAO = {
    "rendimento": _IDENTIFICACAO + [f"{n}_CAT_{e}" for n in (1, 2, 3) for e in _ETAPAS_COMPLETAS + ["MED_NS"]],
    "distorcao": _IDENTIFICACAO + [f"{e}_CAT_0" for e in _ETAPAS_COMPLETAS],
}


class LayoutInesperado(Exception):
    pass


def encontrar_arquivos(fonte: str) -> list[tuple[int, Path]]:
    arquivos = []
    for caminho in sorted((PASTA_INEP / fonte).rglob("*.xlsx")):
        achou_ano = re.search(r"(20\d{2})", caminho.name)
        if achou_ano:
            arquivos.append((int(achou_ano.group(1)), caminho))
        else:
            log.warning("ignorando arquivo sem ano no nome: %s", caminho)
    return arquivos


def ler_planilha(caminho: Path, fonte: str) -> pd.DataFrame:
    bruto = pd.read_excel(caminho, header=None, dtype=str)

    linha_cabecalho = None
    for i in range(min(30, len(bruto))):
        if "CO_MUNICIPIO" in bruto.iloc[i].astype(str).str.strip().tolist():
            linha_cabecalho = i
            break

    if linha_cabecalho is not None:
        df = bruto.iloc[linha_cabecalho + 1 :].copy()
        df.columns = bruto.iloc[linha_cabecalho].astype(str).str.strip()
    elif bruto.shape[1] == len(COLUNAS_PADRAO[fonte]):
        log.warning(
            "%s: sem linha de códigos; usando a ordem padrão das %s colunas (layout antigo)",
            caminho.name, bruto.shape[1],
        )
        df = bruto.copy()
        df.columns = COLUNAS_PADRAO[fonte]
    else:
        raise LayoutInesperado(
            f"{caminho.name}: não achei a coluna CO_MUNICIPIO e a planilha tem "
            f"{bruto.shape[1]} colunas (esperado {len(COLUNAS_PADRAO[fonte])})"
        )

    df = df[df["CO_MUNICIPIO"].astype(str).str.strip().str.fullmatch(r"\d{7}")]
    if df.empty:
        raise LayoutInesperado(f"{caminho.name}: nenhuma linha com código de município")
    return df.reset_index(drop=True)


def _sem_acento(texto: str) -> str:
    normal = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in normal if not unicodedata.combining(c)).strip().lower()


def para_numero(coluna: pd.Series) -> tuple[pd.Series, pd.Series]:
    texto = coluna.astype("string").str.strip()
    ausente = texto.isna() | texto.isin(AUSENTES)
    numeros = pd.to_numeric(texto.where(~ausente).str.replace(",", ".", regex=False), errors="coerce")
    invalido = numeros.isna() & ~ausente
    return numeros, invalido


def transformar(df: pd.DataFrame, fonte: str, ano: int) -> pd.DataFrame:
    indicadores = COLUNAS[fonte]
    partes = []

    for etapa in ETAPAS:
        parte = pd.DataFrame(
            {
                "codigo_ibge": df["CO_MUNICIPIO"].astype(int),
                "ano": ano,
                "etapa": etapa,
                "dependencia": df["NO_DEPENDENCIA"].map(_sem_acento),
                "localizacao": df["NO_CATEGORIA"].map(_sem_acento),
            }
        )
        parte["_invalido"] = False
        for indicador, modelo in indicadores.items():
            nome_coluna = modelo.format(e=etapa)
            if nome_coluna not in df.columns:
                raise LayoutInesperado(f"{fonte} {ano}: coluna {nome_coluna} não encontrada")
            parte[indicador], invalido = para_numero(df[nome_coluna])
            parte["_invalido"] |= invalido
        partes.append(parte)

    longo = pd.concat(partes, ignore_index=True)

    sem_dado = longo[list(indicadores)].isna().all(axis=1) & ~longo["_invalido"]
    longo = longo[~sem_dado].reset_index(drop=True)

    log.info("%s %s: %s linhas na planilha -> %s linhas no formato longo", fonte, ano, len(df), len(longo))
    return longo
