import pandas as pd
import pytest

from etl import ibge, inep, qualidade

ID = ["NU_ANO_CENSO", "NO_REGIAO", "SG_UF", "CO_MUNICIPIO", "NO_MUNICIPIO", "NO_CATEGORIA", "NO_DEPENDENCIA"]


def linha_rendimento(codigo="2611606", local="Total", rede="Pública", valores=("90", "6", "4")):
    linha = dict(zip(ID, ["2024", "Nordeste", "PE", codigo, "Recife", local, rede]))
    for etapa in inep.ETAPAS:
        for prefixo, valor in zip(("1", "2", "3"), valores):
            linha[f"{prefixo}_CAT_{etapa}"] = valor
    return linha


def test_para_numero_trata_ausentes_virgula_e_texto_invalido():
    valores, invalido = inep.para_numero(pd.Series(["--", "12,5", "abc", "7"]))
    assert pd.isna(valores[0]) and not invalido[0]
    assert valores[1] == 12.5
    assert pd.isna(valores[2]) and invalido[2]
    assert valores[3] == 7


def test_transformar_converte_para_formato_longo():
    df = pd.DataFrame([linha_rendimento()])
    longo = inep.transformar(df, "rendimento", 2024)
    assert len(longo) == len(inep.ETAPAS)
    assert set(longo["etapa"]) == set(inep.ETAPAS)
    assert longo.iloc[0]["dependencia"] == "publica"
    assert longo.iloc[0]["aprovacao"] == 90


def test_transformar_descarta_linhas_sem_nenhuma_taxa():
    df = pd.DataFrame([linha_rendimento(valores=("--", "--", "--"))])
    assert inep.transformar(df, "rendimento", 2024).empty


def test_validar_aplica_as_regras_de_qualidade():
    df = pd.DataFrame([
        linha_rendimento("2611606"),
        linha_rendimento("2611606", local="Urbana", valores=("90", "6", "9")),
        linha_rendimento("2611606", local="Rural", valores=("150", "0", "0")),
        linha_rendimento("9999999", local="Total"),
    ])
    longo = inep.transformar(df, "rendimento", 2024)
    boas, ruins = qualidade.validar(longo, "rendimento", ["aprovacao", "reprovacao", "abandono"], {2611606})
    motivos = set(ruins["motivo"])
    assert "município não existe em dim_municipio" in motivos
    assert "soma das taxas diferente de 100" in motivos
    assert "aprovacao fora do intervalo 0-100" in motivos
    assert len(boas) == len(inep.ETAPAS)


def test_validar_remove_duplicatas_da_chave():
    df = pd.DataFrame([linha_rendimento(), linha_rendimento()])
    longo = inep.transformar(df, "rendimento", 2024)
    boas, _ = qualidade.validar(longo, "rendimento", ["aprovacao", "reprovacao", "abandono"], {2611606})
    assert not boas.duplicated(qualidade.CHAVE).any()


@pytest.mark.parametrize("com_linha_de_codigos", [True, False])
def test_ler_planilha_nos_dois_layouts(tmp_path, com_linha_de_codigos):
    colunas = inep.COLUNAS_PADRAO["rendimento"]
    dados = [["2024", "Nordeste", "PE", "2611606", "Recife", "Total", "Total"] + ["50"] * (len(colunas) - 7)]
    titulo = [["Ministério da Educação"] + [None] * (len(colunas) - 1)]
    linhas = titulo + ([colunas] if com_linha_de_codigos else []) + dados + [["Fonte: INEP"] + [None] * (len(colunas) - 1)]
    caminho = tmp_path / "tx_rend_municipios_2024.xlsx"
    pd.DataFrame(linhas).to_excel(caminho, header=False, index=False)
    df = inep.ler_planilha(caminho, "rendimento")
    assert len(df) == 1
    assert df.iloc[0]["CO_MUNICIPIO"] == "2611606"


def test_ler_planilha_com_layout_desconhecido_falha_com_mensagem_clara(tmp_path):
    caminho = tmp_path / "tx_rend_municipios_2024.xlsx"
    pd.DataFrame([["a", "b", "c"]]).to_excel(caminho, header=False, index=False)
    with pytest.raises(inep.LayoutInesperado):
        inep.ler_planilha(caminho, "rendimento")


def test_transformar_municipios_sem_microrregiao():
    uf = {"id": 51, "sigla": "MT", "nome": "Mato Grosso", "regiao": {"nome": "Centro-Oeste"}}
    dados = [{"id": 5101837, "nome": "Boa Esperança do Norte", "microrregiao": None,
              "regiao-imediata": {"regiao-intermediaria": {"UF": uf}}}]
    ufs, municipios = ibge.transformar_municipios(dados)
    assert ufs[0]["sigla"] == "MT"
    assert municipios[0]["uf_id"] == 51
    assert municipios[0]["microrregiao"] is None


def test_transformar_populacao_le_cabecalho_e_trata_ausentes():
    dados = [
        {"V": "Valor", "D1C": "Município (Código)", "D2C": "Variável (Código)", "D3C": "Ano (Código)"},
        {"V": "1488920", "D1C": "2611606", "D2C": "93", "D3C": "2022"},
        {"V": "...", "D1C": "2611607", "D2C": "93", "D3C": "2022"},
    ]
    linhas = ibge.transformar_populacao(dados, "censo")
    assert linhas[0] == {"codigo_ibge": 2611606, "ano": 2022, "populacao": 1488920, "fonte": "censo"}
    assert linhas[1]["populacao"] is None
