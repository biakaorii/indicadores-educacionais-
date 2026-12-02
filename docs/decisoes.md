# Decisões técnicas

Cada decisão com o contexto, o que escolhi e o que deixei de lado.

## 1. PostgreSQL como banco

- **Contexto:** dados tabulares, consultas com filtros e agregações (mediana por ano, por UF), carga repetida sem duplicar.
- **Decisão:** PostgreSQL 16.
- **Por quê:** tem `INSERT ... ON CONFLICT` (upsert), `percentile_cont` para mediana, visão materializada e `COPY` para carga em lote.
- **Alternativa:** SQLite é mais simples, mas não tem visão materializada nem a mesma concorrência entre ETL e API.

## 2. Modelo em estrela

- **Contexto:** o uso principal é filtrar e agrupar indicadores por ano, UF, etapa, rede e localização.
- **Decisão:** tabelas de fatos (`fato_rendimento`, `fato_distorcao`, `fato_populacao`) ligadas a dimensões (`dim_municipio`, `dim_uf`, `dim_etapa`, `dim_dependencia`, `dim_localizacao`).
- **Por quê:** consultas de agregação ficam simples, e uma fonte nova entra como mais uma tabela de fatos sem mudar o resto.
- **Alternativa:** uma tabela única larga, igual à planilha. Ficaria difícil de filtrar e repetiria nomes em milhões de linhas.

## 3. Chave primária composta nos fatos

- **Decisão:** PK = município + ano + etapa + rede + localização.
- **Por quê:** o banco recusa a mesma linha duas vezes. Junto com o upsert, é o que garante que rodar o ETL de novo não duplica dados.

## 4. NULL para "sem dado", nunca zero

- **Contexto:** o INEP publica `--` quando não há alunos naquela rede ou etapa.
- **Decisão:** guardar como NULL.
- **Por quê:** zero significaria "0% de abandono", que é outra informação, e puxaria as medianas para baixo.

## 5. NUMERIC(5,2) para as taxas

- **Por quê:** guarda exatamente o valor publicado (ex.: 96.8), sem erro de arredondamento de ponto flutuante. O `CHECK` de 0 a 100 recusa valores impossíveis.

## 6. ETL em Python com pandas, carga com COPY + upsert

- **Decisão:** pandas para ler e transformar; `COPY` para uma tabela temporária e `INSERT ... ON CONFLICT DO UPDATE` para a tabela final, dentro de uma transação.
- **Por quê:** cerca de 210 mil linhas por arquivo são gravadas em segundos; se algo falhar no meio, nada fica pela metade.

## 7. Controle de arquivos por hash (SHA-256)

- **Decisão:** cada planilha carregada fica registrada em `ingestao_arquivo` com seu hash.
- **Por quê:** um arquivo idêntico é pulado. Se o INEP publicar uma versão corrigida, o hash muda e ela é carregada. É isso que permite agendar o ETL sem reprocessar tudo.

## 8. Mediana como agregação

- **Contexto:** a média simples dá o mesmo peso a um município com 10 alunos e a um com 100 mil.
- **Decisão:** KPIs, evolução e comparação entre UFs usam a mediana entre municípios.
- **Limitação:** o ideal seria ponderar pelo número de matrículas, que não vem nas planilhas de taxas.

## 9. Leitura do cabeçalho pela coluna CO_MUNICIPIO

- **Contexto:** as planilhas têm linhas de título antes do cabeçalho, e o rendimento de 2019 não tem a linha de códigos das colunas.
- **Decisão:** procurar a linha com `CO_MUNICIPIO`; se ela não existir e a planilha tiver as 61 colunas esperadas, usar a ordem padrão das colunas.
- **Garantia:** a regra "aprovação + reprovação + abandono = 100" rejeitaria as linhas se a ordem estivesse errada. Em 2019, nenhuma foi rejeitada.

## 10. API com FastAPI

- **Por quê:** valida os parâmetros pelos tipos e gera a documentação OpenAPI em `/docs` automaticamente.
- **Organização:** rotas (HTTP e validação) separadas das consultas SQL; formato de erro único para toda a API.
- **Segurança:** o nome do indicador só pode vir de uma lista fixa; os demais valores vão como parâmetros do SQL, nunca colados no texto.

## 11. Dashboard em HTML, CSS e JavaScript, com d3

- **Contexto:** prazo curto e necessidade de rodar em qualquer navegador.
- **Decisão:** sem etapa de build; gráficos com d3, salvo dentro do projeto (funciona sem internet).
- **Alternativa:** React, com mais estrutura para crescer, mas exigiria build e mais tempo.
- **Separação:** o dashboard só fala com a API por HTTP, nunca com o banco.

## 12. Docker Compose

- **Por quê:** um comando sobe banco, API e dashboard com as mesmas versões em qualquer máquina. O ETL fica num perfil separado para rodar sob demanda ou agendado.

## 13. Download manual das planilhas do INEP

- **Contexto:** o servidor `download.inep.gov.br` apresentou erro de certificado SSL no `wget`.
- **Decisão:** baixar pelo navegador e colocar em `data/raw/inep/`. Preferi não desligar a verificação de certificado no código.
- **Próximo passo:** download automático quando o certificado do servidor estiver correto.
