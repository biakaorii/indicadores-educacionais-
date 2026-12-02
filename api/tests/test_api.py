import pytest
from fastapi.testclient import TestClient

from app.main import app

BASE = "/api/v1"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        if c.get(f"{BASE}/saude").status_code != 200:
            pytest.skip("banco indisponível: rode 'docker compose up -d' e o ETL")
        yield c


def test_saude(client):
    r = client.get(f"{BASE}/saude")
    assert r.status_code == 200
    assert r.json()["banco"] == "ok"


def test_filtros_tem_anos_e_ufs(client):
    dados = client.get(f"{BASE}/filtros").json()
    assert len(dados["anos"]) >= 1
    assert len(dados["ufs"]) == 27


def test_resumo_traz_os_quatro_indicadores(client):
    r = client.get(f"{BASE}/indicadores/resumo", params={"etapa": "MED"})
    assert r.status_code == 200
    assert {k["indicador"] for k in r.json()["kpis"]} == {"aprovacao", "reprovacao", "abandono", "distorcao"}


def test_ranking_vem_ordenado(client):
    itens = client.get(f"{BASE}/indicadores/ranking", params={"indicador": "abandono", "limite": 10}).json()["itens"]
    valores = [i["valor"] for i in itens]
    assert valores == sorted(valores, reverse=True)


def test_busca_sem_acento(client):
    itens = client.get(f"{BASE}/municipios", params={"busca": "sao paulo", "uf": "SP"}).json()["itens"]
    assert any(i["nome"] == "São Paulo" for i in itens)


def test_municipio_existente(client):
    r = client.get(f"{BASE}/municipios/2611606")
    assert r.status_code == 200
    assert r.json()["nome"] == "Recife"


def test_municipio_inexistente_da_404_no_formato_padrao(client):
    r = client.get(f"{BASE}/municipios/5399999")
    assert r.status_code == 404
    assert r.json()["erro"]["codigo"] == "nao_encontrado"


def test_indicador_invalido_da_422(client):
    r = client.get(f"{BASE}/indicadores/ranking", params={"indicador": "xyz"})
    assert r.status_code == 422
    erro = r.json()["erro"]
    assert erro["codigo"] == "parametro_invalido"
    assert erro["detalhes"][0]["campo"] == "indicador"


def test_limite_acima_do_maximo_da_422(client):
    r = client.get(f"{BASE}/indicadores/ranking", params={"limite": 1000})
    assert r.status_code == 422


def test_uf_em_minusculo_da_422(client):
    r = client.get(f"{BASE}/indicadores/resumo", params={"uf": "pe"})
    assert r.status_code == 422
