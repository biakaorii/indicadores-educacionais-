# Modelo de dados

Usei um **modelo em estrela**: no meio ficam as tabelas de fatos (os números) e em volta as dimensões (os rótulos usados nos filtros). O município é o centro, porque é por ele que juntamos os dados do INEP e do IBGE.

```mermaid
erDiagram
    dim_uf ||--o{ dim_municipio : "tem"
    dim_municipio ||--o{ fato_rendimento : ""
    dim_municipio ||--o{ fato_distorcao : ""
    dim_municipio ||--o{ fato_populacao : ""
    dim_etapa ||--o{ fato_rendimento : ""
    dim_etapa ||--o{ fato_distorcao : ""
    dim_dependencia ||--o{ fato_rendimento : ""
    dim_dependencia ||--o{ fato_distorcao : ""
    dim_localizacao ||--o{ fato_rendimento : ""
    dim_localizacao ||--o{ fato_distorcao : ""
    ingestao_execucao ||--o{ ingestao_arquivo : "processa"
    ingestao_execucao ||--o{ ingestao_rejeicao : "recusa"

    dim_uf {
        smallint id PK "código IBGE da UF"
        char sigla UK
        text nome
        text regiao
    }
    dim_municipio {
        int id PK
        int codigo_ibge UK "7 dígitos"
        text nome
        smallint uf_id FK
    }
    dim_etapa {
        smallint id PK
        text codigo UK "FUN, FUN_AI, FUN_AF, MED"
        text nome
    }
    dim_dependencia {
        smallint id PK
        text codigo UK "total, publica, municipal..."
        text nome
    }
    dim_localizacao {
        smallint id PK
        text codigo UK "total, urbana, rural"
        text nome
    }
    fato_rendimento {
        int municipio_id PK, FK
        smallint ano PK
        smallint etapa_id PK, FK
        smallint dependencia_id PK, FK
        smallint localizacao_id PK, FK
        numeric aprovacao "0 a 100"
        numeric reprovacao "0 a 100"
        numeric abandono "0 a 100"
    }
    fato_distorcao {
        int municipio_id PK, FK
        smallint ano PK
        smallint etapa_id PK, FK
        smallint dependencia_id PK, FK
        smallint localizacao_id PK, FK
        numeric distorcao "0 a 100"
    }
    fato_populacao {
        int municipio_id PK, FK
        smallint ano PK
        int populacao
        text fonte "estimativa ou censo"
    }
    ingestao_execucao {
        bigint id PK
        timestamptz iniciado_em
        text status
        int linhas_carregadas
        int linhas_rejeitadas
    }
    ingestao_arquivo {
        bigint id PK
        bigint execucao_id FK
        text fonte
        char sha256 "impressão digital do arquivo"
    }
    ingestao_rejeicao {
        bigint id PK
        bigint execucao_id FK
        text motivo
        jsonb dados
    }
```

## Por que fiz assim

- **Modelo em estrela:** o uso principal é filtrar e agrupar (por ano, UF, etapa, rede). Com as dimensões separadas, os filtros do dashboard viram consultas simples.
- **Chave primária composta nos fatos:** município + ano + etapa + rede + localização. O banco não deixa a mesma linha entrar duas vezes, o que garante que rodar o ETL de novo não duplica dados.
- **CHECK de 0 a 100 nas taxas:** se vier um valor impossível, o banco recusa.
- **NULL em vez de zero:** "sem dado" é diferente de "0%". Zero puxaria as médias para baixo.
- **NUMERIC(5,2) em vez de FLOAT:** guarda o valor exato que o INEP publicou (ex.: 96.8), sem erros de arredondamento.
- **Código IBGE + id interno:** o código IBGE liga as fontes; o id interno é usado nas chaves estrangeiras.
- **Tabelas de ingestão:** registram cada execução, cada arquivo (com hash) e cada linha recusada com o motivo. Assim dá para saber de onde veio cada dado.
- **Visão materializada `mv_indicadores`:** junta fatos e dimensões numa tabela pronta para a API, com índices. O ETL atualiza ela no final de cada carga.

## Como o modelo pode crescer

Uma nova fonte (por exemplo, PIB dos municípios) entra como uma nova tabela `fato_pib` ligada a `dim_municipio`, sem mudar nada do que já existe.
