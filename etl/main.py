"""Ponto de entrada do ETL.

Como rodar (na raiz do projeto, com o banco ligado):
    python -m etl.main                      # tudo
    python -m etl.main --fontes populacao   # só uma fonte
    python -m etl.main --forcar             # recarrega mesmo arquivos já carregados
"""

import argparse

from etl import carga, db, ibge, inep, qualidade
from etl.logs import configurar_logs

log = configurar_logs()

FONTES = ["municipios", "populacao", "rendimento", "distorcao"]


def processar_inep(conn, execucao_id: int, fonte: str, forcar: bool) -> tuple[int, int, int, int]:
    """Processa todas as planilhas de uma fonte do INEP.

    Devolve (linhas lidas, carregadas, rejeitadas, arquivos com erro).
    Cada arquivo é independente: se um falhar, os outros continuam.
    """
    lidas = carregadas = rejeitadas = erros = 0
    arquivos = inep.encontrar_arquivos(fonte)
    if not arquivos:
        log.warning("%s: nenhuma planilha encontrada em data/raw/inep/%s/", fonte, fonte)
        return 0, 0, 0, 0

    ids = carga.buscar_ids(conn)
    municipios_validos = set(ids["municipio"])
    indicadores = list(inep.COLUNAS[fonte])

    for ano, caminho in arquivos:
        hash_arquivo = db.calcular_hash(caminho)
        if not forcar and db.arquivo_ja_carregado(conn, fonte, hash_arquivo):
            log.info("%s %s: arquivo igual ao já carregado, pulando (%s)", fonte, ano, caminho.name)
            continue
        try:
            planilha = inep.ler_planilha(caminho, fonte)
            longo = inep.transformar(planilha, fonte, ano)
            boas, ruins = qualidade.validar(longo, fonte, indicadores, municipios_validos)
            gravadas = carga.carregar_fato(conn, fonte, boas, ids)
            db.registrar_rejeicoes(conn, execucao_id, fonte, ano, ruins)
            db.registrar_arquivo(
                conn, execucao_id, fonte, ano, str(caminho), hash_arquivo, len(longo), gravadas, len(ruins)
            )
            lidas += len(longo)
            carregadas += gravadas
            rejeitadas += len(ruins)
        except Exception:
            conn.rollback()
            erros += 1
            log.exception("%s %s: erro ao processar %s", fonte, ano, caminho.name)

    return lidas, carregadas, rejeitadas, erros


def main() -> None:
    parser = argparse.ArgumentParser(description="ETL dos indicadores educacionais")
    parser.add_argument("--fontes", default=",".join(FONTES), help=f"Separadas por vírgula: {FONTES}")
    parser.add_argument("--forcar", action="store_true", help="Recarrega arquivos já carregados")
    args = parser.parse_args()
    fontes = [f.strip() for f in args.fontes.split(",")]

    log.info("=== início do ETL | fontes: %s ===", fontes)
    with db.conectar() as conn:
        execucao_id = db.iniciar_execucao(conn)
        log.info("execução nº %s", execucao_id)
        lidas = carregadas = rejeitadas = erros = 0
        try:
            if "municipios" in fontes:
                dados = ibge.extrair_municipios()
                ufs, municipios = ibge.transformar_municipios(dados)
                carregadas += ibge.carregar_municipios(conn, ufs, municipios)
                lidas += len(dados)

            if "populacao" in fontes:
                ids_municipio = carga.buscar_ids(conn)["municipio"]
                resultado = ibge.processar_populacao(conn, ids_municipio)
                lidas += resultado[0]
                carregadas += resultado[1]

            for fonte in ("rendimento", "distorcao"):
                if fonte in fontes:
                    resultado = processar_inep(conn, execucao_id, fonte, args.forcar)
                    lidas += resultado[0]
                    carregadas += resultado[1]
                    rejeitadas += resultado[2]
                    erros += resultado[3]

            carga.atualizar_visao(conn)

            status = "parcial" if erros else "sucesso"
            db.finalizar_execucao(conn, execucao_id, status, lidas, carregadas, rejeitadas)
            log.info(
                "=== fim do ETL: %s | lidas=%s carregadas=%s rejeitadas=%s ===",
                status, lidas, carregadas, rejeitadas,
            )
        except Exception as erro:
            conn.rollback()
            db.finalizar_execucao(conn, execucao_id, "falha", lidas, carregadas, rejeitadas, str(erro))
            log.exception("=== fim do ETL: falha ===")
            raise


if __name__ == "__main__":
    main()
