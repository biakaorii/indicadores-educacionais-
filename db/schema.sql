CREATE TABLE IF NOT EXISTS dim_uf (
    id      SMALLINT PRIMARY KEY CHECK (id BETWEEN 11 AND 53),
    sigla   CHAR(2)  NOT NULL UNIQUE,
    nome    TEXT     NOT NULL,
    regiao  TEXT     NOT NULL
        CHECK (regiao IN ('Norte', 'Nordeste', 'Sudeste', 'Sul', 'Centro-Oeste'))
);

CREATE TABLE IF NOT EXISTS dim_municipio (
    id            SERIAL   PRIMARY KEY,
    codigo_ibge   INTEGER  NOT NULL UNIQUE CHECK (codigo_ibge BETWEEN 1100000 AND 5399999),
    nome          TEXT     NOT NULL,
    uf_id         SMALLINT NOT NULL REFERENCES dim_uf (id),
    microrregiao  TEXT,
    mesorregiao   TEXT
);
CREATE INDEX IF NOT EXISTS ix_municipio_uf ON dim_municipio (uf_id);

CREATE TABLE IF NOT EXISTS dim_etapa (
    id      SMALLSERIAL PRIMARY KEY,
    codigo  TEXT     NOT NULL UNIQUE,
    nome    TEXT     NOT NULL,
    ordem   SMALLINT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_dependencia (
    id      SMALLSERIAL PRIMARY KEY,
    codigo  TEXT     NOT NULL UNIQUE,
    nome    TEXT     NOT NULL,
    ordem   SMALLINT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_localizacao (
    id      SMALLSERIAL PRIMARY KEY,
    codigo  TEXT     NOT NULL UNIQUE,
    nome    TEXT     NOT NULL,
    ordem   SMALLINT NOT NULL
);

INSERT INTO dim_etapa (codigo, nome, ordem) VALUES
    ('FUN',    'Ensino Fundamental',           1),
    ('FUN_AI', 'Anos Iniciais do Fundamental', 2),
    ('FUN_AF', 'Anos Finais do Fundamental',   3),
    ('MED',    'Ensino Médio',                 4)
ON CONFLICT (codigo) DO NOTHING;

INSERT INTO dim_dependencia (codigo, nome, ordem) VALUES
    ('total', 'Total', 1), ('publica', 'Pública', 2), ('federal', 'Federal', 3),
    ('estadual', 'Estadual', 4), ('municipal', 'Municipal', 5), ('privada', 'Privada', 6)
ON CONFLICT (codigo) DO NOTHING;

INSERT INTO dim_localizacao (codigo, nome, ordem) VALUES
    ('total', 'Total', 1), ('urbana', 'Urbana', 2), ('rural', 'Rural', 3)
ON CONFLICT (codigo) DO NOTHING;


CREATE TABLE IF NOT EXISTS ingestao_execucao (
    id                 BIGSERIAL   PRIMARY KEY,
    iniciado_em        TIMESTAMPTZ NOT NULL DEFAULT now(),
    finalizado_em      TIMESTAMPTZ,
    status             TEXT        NOT NULL DEFAULT 'em_andamento'
        CHECK (status IN ('em_andamento', 'sucesso', 'parcial', 'falha')),
    linhas_lidas       INTEGER     NOT NULL DEFAULT 0,
    linhas_carregadas  INTEGER     NOT NULL DEFAULT 0,
    linhas_rejeitadas  INTEGER     NOT NULL DEFAULT 0,
    mensagem           TEXT
);

CREATE TABLE IF NOT EXISTS ingestao_arquivo (
    id              BIGSERIAL   PRIMARY KEY,
    execucao_id     BIGINT      NOT NULL REFERENCES ingestao_execucao (id) ON DELETE CASCADE,
    fonte           TEXT        NOT NULL,
    ano             SMALLINT,
    origem          TEXT        NOT NULL,
    sha256          CHAR(64)    NOT NULL,
    linhas_lidas    INTEGER     NOT NULL DEFAULT 0,
    linhas_carregadas INTEGER   NOT NULL DEFAULT 0,
    linhas_rejeitadas INTEGER   NOT NULL DEFAULT 0,
    processado_em   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_arquivo_hash ON ingestao_arquivo (fonte, sha256);

CREATE TABLE IF NOT EXISTS ingestao_rejeicao (
    id           BIGSERIAL PRIMARY KEY,
    execucao_id  BIGINT    NOT NULL REFERENCES ingestao_execucao (id) ON DELETE CASCADE,
    fonte        TEXT      NOT NULL,
    ano          SMALLINT,
    chave        TEXT,
    motivo       TEXT      NOT NULL,
    dados        JSONB
);


CREATE TABLE IF NOT EXISTS fato_rendimento (
    municipio_id    INTEGER      NOT NULL REFERENCES dim_municipio (id),
    ano             SMALLINT     NOT NULL,
    etapa_id        SMALLINT     NOT NULL REFERENCES dim_etapa (id),
    dependencia_id  SMALLINT     NOT NULL REFERENCES dim_dependencia (id),
    localizacao_id  SMALLINT     NOT NULL REFERENCES dim_localizacao (id),
    aprovacao       NUMERIC(5,2) CHECK (aprovacao  BETWEEN 0 AND 100),
    reprovacao      NUMERIC(5,2) CHECK (reprovacao BETWEEN 0 AND 100),
    abandono        NUMERIC(5,2) CHECK (abandono   BETWEEN 0 AND 100),
    PRIMARY KEY (municipio_id, ano, etapa_id, dependencia_id, localizacao_id)
);
CREATE INDEX IF NOT EXISTS ix_rendimento_filtros
    ON fato_rendimento (ano, etapa_id, dependencia_id, localizacao_id);

CREATE TABLE IF NOT EXISTS fato_distorcao (
    municipio_id    INTEGER      NOT NULL REFERENCES dim_municipio (id),
    ano             SMALLINT     NOT NULL,
    etapa_id        SMALLINT     NOT NULL REFERENCES dim_etapa (id),
    dependencia_id  SMALLINT     NOT NULL REFERENCES dim_dependencia (id),
    localizacao_id  SMALLINT     NOT NULL REFERENCES dim_localizacao (id),
    distorcao       NUMERIC(5,2) CHECK (distorcao BETWEEN 0 AND 100),
    PRIMARY KEY (municipio_id, ano, etapa_id, dependencia_id, localizacao_id)
);
CREATE INDEX IF NOT EXISTS ix_distorcao_filtros
    ON fato_distorcao (ano, etapa_id, dependencia_id, localizacao_id);

CREATE TABLE IF NOT EXISTS fato_populacao (
    municipio_id  INTEGER  NOT NULL REFERENCES dim_municipio (id),
    ano           SMALLINT NOT NULL,
    populacao     INTEGER  CHECK (populacao >= 0),
    fonte         TEXT     NOT NULL CHECK (fonte IN ('estimativa', 'censo')),
    PRIMARY KEY (municipio_id, ano)
);


CREATE MATERIALIZED VIEW IF NOT EXISTS mv_indicadores AS
SELECT
    m.id         AS municipio_id,
    m.codigo_ibge,
    m.nome       AS municipio,
    u.sigla      AS uf,
    u.regiao,
    x.ano,
    e.codigo     AS etapa,
    d.codigo     AS dependencia,
    l.codigo     AS localizacao,
    x.aprovacao, x.reprovacao, x.abandono, x.distorcao,
    p.populacao
FROM (
    SELECT municipio_id, ano, etapa_id, dependencia_id, localizacao_id,
           r.aprovacao, r.reprovacao, r.abandono, t.distorcao
    FROM fato_rendimento r
    FULL JOIN fato_distorcao t USING (municipio_id, ano, etapa_id, dependencia_id, localizacao_id)
) x
JOIN dim_municipio   m ON m.id = x.municipio_id
JOIN dim_uf          u ON u.id = m.uf_id
JOIN dim_etapa       e ON e.id = x.etapa_id
JOIN dim_dependencia d ON d.id = x.dependencia_id
JOIN dim_localizacao l ON l.id = x.localizacao_id
LEFT JOIN LATERAL (
    SELECT populacao FROM fato_populacao fp
    WHERE fp.municipio_id = x.municipio_id AND fp.ano <= x.ano
    ORDER BY fp.ano DESC
    LIMIT 1
) p ON TRUE;

CREATE UNIQUE INDEX IF NOT EXISTS ux_mv_indicadores
    ON mv_indicadores (municipio_id, ano, etapa, dependencia, localizacao);
CREATE INDEX IF NOT EXISTS ix_mv_filtros
    ON mv_indicadores (ano, etapa, dependencia, localizacao, uf);
