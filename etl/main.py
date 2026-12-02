"""Ponto de entrada do ETL.

Como rodar (na raiz do projeto, com o banco ligado):
    python -m etl.main
"""

from etl import db, ibge
from etl.logs import configurar_logs

log = configurar_logs()


def main() -> None:
    log.info("=== início do ETL ===")
    with db.conectar() as conn:
        execucao_id = db.iniciar_execucao(conn)
        log.info("execução nº %s", execucao_id)
        lidas = carregadas = 0
        try:
            # 1. Municípios e estados (IBGE)
            dados = ibge.extrair_municipios()
            ufs, municipios = ibge.transformar_municipios(dados)
            carregadas += ibge.carregar_municipios(conn, ufs, municipios)
            lidas += len(dados)

            db.finalizar_execucao(conn, execucao_id, "sucesso", lidas, carregadas)
            log.info("=== fim do ETL: sucesso ===")
        except Exception as erro:
            conn.rollback()
            db.finalizar_execucao(conn, execucao_id, "falha", lidas, carregadas, mensagem=str(erro))
            log.exception("=== fim do ETL: falha ===")
            raise


if __name__ == "__main__":
    main()
