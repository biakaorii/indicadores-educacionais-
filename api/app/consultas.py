INDICADORES = {
    "aprovacao": {"nome": "Taxa de aprovação", "unidade": "%", "melhor": "maior"},
    "reprovacao": {"nome": "Taxa de reprovação", "unidade": "%", "melhor": "menor"},
    "abandono": {"nome": "Taxa de abandono", "unidade": "%", "melhor": "menor"},
    "distorcao": {"nome": "Distorção idade-série", "unidade": "%", "melhor": "menor"},
}

FILTRO = """
    etapa = %(etapa)s
    AND dependencia = %(dependencia)s
    AND localizacao = %(localizacao)s
    AND (%(uf)s::text IS NULL OR uf = %(uf)s)
"""

ANO_ALVO = "COALESCE(%(ano)s::int, (SELECT max(ano) FROM mv_indicadores))"


def _coluna(indicador: str) -> str:
    if indicador not in INDICADORES:
        raise ValueError(f"indicador inválido: {indicador}")
    return indicador


def ultima_ingestao(conn):
    return conn.execute(
        """
        SELECT id, iniciado_em, finalizado_em, status, linhas_lidas,
               linhas_carregadas, linhas_rejeitadas, mensagem
        FROM ingestao_execucao ORDER BY id DESC LIMIT 1
        """
    ).fetchone()


def ingestoes(conn, limite: int):
    return conn.execute(
        """
        SELECT id, iniciado_em, finalizado_em, status, linhas_lidas,
               linhas_carregadas, linhas_rejeitadas, mensagem
        FROM ingestao_execucao ORDER BY id DESC LIMIT %(limite)s
        """,
        {"limite": limite},
    ).fetchall()


def filtros(conn):
    return {
        "anos": [r["ano"] for r in conn.execute(
            "SELECT DISTINCT ano FROM mv_indicadores ORDER BY ano").fetchall()],
        "ufs": conn.execute("SELECT sigla, nome, regiao FROM dim_uf ORDER BY sigla").fetchall(),
        "etapas": conn.execute("SELECT codigo, nome FROM dim_etapa ORDER BY ordem").fetchall(),
        "dependencias": conn.execute(
            "SELECT codigo, nome FROM dim_dependencia ORDER BY ordem").fetchall(),
        "localizacoes": conn.execute(
            "SELECT codigo, nome FROM dim_localizacao ORDER BY ordem").fetchall(),
        "indicadores": [{"codigo": k, **v} for k, v in INDICADORES.items()],
    }


SEM_ACENTO = "translate(lower({}), 'áàâãäéèêëíìîïóòôõöúùûüç', 'aaaaaeeeeiiiiooooouuuuc')"


def listar_municipios(conn, busca: str | None, uf: str | None, limite: int, offset: int):
    return conn.execute(
        f"""
        SELECT m.codigo_ibge, m.nome, u.sigla AS uf, u.regiao,
               count(*) OVER () AS total
        FROM dim_municipio m
        JOIN dim_uf u ON u.id = m.uf_id
        WHERE (%(busca)s::text IS NULL
               OR {SEM_ACENTO.format("m.nome")} LIKE '%%' || {SEM_ACENTO.format("%(busca)s")} || '%%')
          AND (%(uf)s::text IS NULL OR u.sigla = %(uf)s)
        ORDER BY m.nome
        LIMIT %(limite)s OFFSET %(offset)s
        """,
        {"busca": busca, "uf": uf, "limite": limite, "offset": offset},
    ).fetchall()


def perfil_municipio(conn, codigo_ibge: int):
    return conn.execute(
        """
        SELECT m.codigo_ibge, m.nome, u.sigla AS uf, u.nome AS uf_nome, u.regiao,
               m.microrregiao, m.mesorregiao,
               p.populacao, p.ano AS ano_populacao, p.fonte AS fonte_populacao
        FROM dim_municipio m
        JOIN dim_uf u ON u.id = m.uf_id
        LEFT JOIN LATERAL (
            SELECT populacao, ano, fonte FROM fato_populacao
            WHERE municipio_id = m.id AND populacao IS NOT NULL
            ORDER BY ano DESC LIMIT 1
        ) p ON TRUE
        WHERE m.codigo_ibge = %(codigo)s
        """,
        {"codigo": codigo_ibge},
    ).fetchone()


def serie_municipio(conn, codigo_ibge: int, filtros: dict):
    return conn.execute(
        """
        SELECT ano, aprovacao::float8, reprovacao::float8, abandono::float8,
               distorcao::float8, populacao
        FROM mv_indicadores
        WHERE codigo_ibge = %(codigo)s
          AND etapa = %(etapa)s AND dependencia = %(dependencia)s AND localizacao = %(localizacao)s
        ORDER BY ano
        """,
        {**filtros, "codigo": codigo_ibge},
    ).fetchall()


def resumo(conn, ano: int | None, filtros: dict):
    return conn.execute(
        f"""
        WITH alvo AS (SELECT {ANO_ALVO} AS ano),
             anterior AS (SELECT max(ano) AS ano FROM mv_indicadores
                          WHERE ano < (SELECT ano FROM alvo))
        SELECT ano,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY aprovacao)  AS aprovacao,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY reprovacao) AS reprovacao,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY abandono)   AS abandono,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY distorcao)  AS distorcao,
               count(DISTINCT municipio_id) AS municipios
        FROM mv_indicadores
        WHERE ano IN ((SELECT ano FROM alvo), (SELECT ano FROM anterior))
          AND {FILTRO}
        GROUP BY ano
        ORDER BY ano DESC
        """,
        {**filtros, "ano": ano},
    ).fetchall()


def serie(conn, indicador: str, filtros: dict):
    col = _coluna(indicador)
    return conn.execute(
        f"""
        SELECT ano,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY {col}) AS valor,
               count({col}) AS municipios
        FROM mv_indicadores
        WHERE {FILTRO}
        GROUP BY ano
        ORDER BY ano
        """,
        filtros,
    ).fetchall()


def serie_um_municipio(conn, indicador: str, codigo_ibge: int, filtros: dict):
    col = _coluna(indicador)
    return conn.execute(
        f"""
        SELECT ano, {col}::float8 AS valor
        FROM mv_indicadores
        WHERE codigo_ibge = %(codigo)s
          AND etapa = %(etapa)s AND dependencia = %(dependencia)s AND localizacao = %(localizacao)s
        ORDER BY ano
        """,
        {**filtros, "codigo": codigo_ibge},
    ).fetchall()


def ranking(conn, indicador: str, ano: int | None, filtros: dict,
            ordem: str, limite: int, populacao_minima: int):
    col = _coluna(indicador)
    direcao = "DESC" if ordem == "maiores" else "ASC"
    return conn.execute(
        f"""
        SELECT codigo_ibge, municipio, uf, {col}::float8 AS valor, populacao, ano
        FROM mv_indicadores
        WHERE ano = {ANO_ALVO}
          AND {FILTRO}
          AND {col} IS NOT NULL
          AND COALESCE(populacao, 0) >= %(populacao_minima)s
        ORDER BY {col} {direcao}, municipio
        LIMIT %(limite)s
        """,
        {**filtros, "ano": ano, "limite": limite, "populacao_minima": populacao_minima},
    ).fetchall()


def por_uf(conn, indicador: str, ano: int | None, filtros: dict):
    col = _coluna(indicador)
    return conn.execute(
        f"""
        SELECT uf, regiao,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY {col}) AS valor,
               count({col}) AS municipios,
               max(ano) AS ano
        FROM mv_indicadores
        WHERE ano = {ANO_ALVO}
          AND {FILTRO}
          AND {col} IS NOT NULL
        GROUP BY uf, regiao
        ORDER BY valor DESC
        """,
        {**filtros, "ano": ano},
    ).fetchall()


def dispersao(conn, indicador: str, ano: int | None, filtros: dict):
    col = _coluna(indicador)
    return conn.execute(
        f"""
        SELECT codigo_ibge, municipio, uf, populacao, {col}::float8 AS valor, ano
        FROM mv_indicadores
        WHERE ano = {ANO_ALVO}
          AND {FILTRO}
          AND {col} IS NOT NULL
          AND populacao IS NOT NULL
        """,
        {**filtros, "ano": ano},
    ).fetchall()
