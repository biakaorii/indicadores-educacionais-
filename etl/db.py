"""Conexão com o banco e registro das execuções do ETL."""

import os

import psycopg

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
