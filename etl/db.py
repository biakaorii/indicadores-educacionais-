"""Conexão com o banco e registro das execuções do ETL."""

import hashlib
import json
import os

import psycopg
from psycopg.types.json import Jsonb

# O endereço do banco vem de uma variável de ambiente. Se ela não existir,
# usa o banco do docker compose rodando no próprio computador.
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://indicadores:indicadores@localhost:5432/indicadores",
)


def conectar() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL)


def iniciar_execucao(conn: psycopg.Connection) -> int:
    """Cria uma linha em ingestao_execucao e devolve o id dela."""
    with conn.cursor() as cur:
        cur.execute("INSERT INTO ingestao_execucao DEFAULT VALUES RETURNING id")
        execucao_id = cur.fetchone()[0]
    conn.commit()
    return execucao_id


def finalizar_execucao(
    conn: psycopg.Connection,
    execucao_id: int,
    status: str,
    lidas: int = 0,
    carregadas: int = 0,
    rejeitadas: int = 0,
    mensagem: str | None = None,
) -> None:
    """Atualiza a execução com o resultado final (sucesso, parcial ou falha)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE ingestao_execucao
               SET finalizado_em = now(),
                   status = %s,
                   linhas_lidas = %s,
                   linhas_carregadas = %s,
                   linhas_rejeitadas = %s,
                   mensagem = %s
             WHERE id = %s
            """,
            (status, lidas, carregadas, rejeitadas, mensagem, execucao_id),
        )
    conn.commit()


# ---------- Controle de arquivos e rejeições ----------

def calcular_hash(caminho) -> str:
    """Impressão digital (SHA-256) do arquivo: muda se qualquer byte mudar."""
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def arquivo_ja_carregado(conn: psycopg.Connection, fonte: str, sha256: str) -> bool:
    """True se esse mesmo arquivo (mesmo hash) já foi carregado antes."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM ingestao_arquivo WHERE fonte = %s AND sha256 = %s LIMIT 1",
            (fonte, sha256),
        )
        return cur.fetchone() is not None


def registrar_arquivo(
    conn: psycopg.Connection,
    execucao_id: int,
    fonte: str,
    ano: int,
    origem: str,
    sha256: str,
    lidas: int,
    carregadas: int,
    rejeitadas: int,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO ingestao_arquivo
                (execucao_id, fonte, ano, origem, sha256, linhas_lidas, linhas_carregadas, linhas_rejeitadas)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (execucao_id, fonte, ano, origem, sha256, lidas, carregadas, rejeitadas),
        )
    conn.commit()


def registrar_rejeicoes(conn: psycopg.Connection, execucao_id: int, fonte: str, ano: int, rejeitadas) -> None:
    """Grava cada linha recusada, com o motivo e os dados originais (em JSON)."""
    if rejeitadas.empty:
        return
    # to_json cuida de converter vazios em null e números do pandas em números comuns
    linhas = json.loads(rejeitadas.to_json(orient="records", force_ascii=False))
    registros = [
        (execucao_id, fonte, ano, str(linha["codigo_ibge"]), linha.pop("motivo"), Jsonb(linha))
        for linha in linhas
    ]
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO ingestao_rejeicao (execucao_id, fonte, ano, chave, motivo, dados)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            registros,
        )
    conn.commit()
