# Indicadores Educacionais: trajetória escolar nos municípios

Plataforma que coleta, trata e mostra indicadores de fluxo escolar (aprovação, reprovação, abandono e distorção idade-série) dos 5.570 municípios brasileiros, de 2019 a 2025, junto com a população de cada município.

![Dashboard](docs/img/dashboard.png)

**Pergunta central:** como evoluem a aprovação, a reprovação, o abandono e a distorção idade-série nos municípios, e o que distingue os que estão nos extremos?

## O que o projeto faz

- **ETL** que lê as planilhas do INEP e as APIs do IBGE, trata inconsistências, valida a qualidade e grava no banco sem duplicar dados.
- **Banco PostgreSQL** com modelo em estrela e controle de cada execução da ingestão.
- **API REST** (FastAPI) com filtros, ranking, séries históricas, indicadores agregados e documentação automática.
- **Dashboard** com KPIs, evolução, comparação entre UFs, ranking, relação com o porte do município, ficha de cada município e leituras automáticas dos dados.

## Arquitetura

```mermaid
flowchart LR
    A[Planilhas INEP<br/>2019 a 2025] --> E[ETL<br/>Python + pandas]
    B[API IBGE<br/>municípios e população] --> E
    E -->|upsert| D[(PostgreSQL<br/>modelo em estrela)]
    D --> P[API REST<br/>FastAPI]
    P -->|JSON| W[Dashboard<br/>HTML + d3]
```

Cada parte tem uma responsabilidade: o ETL é o único que escreve no banco, a API é o único caminho do dashboard até os dados, e o dashboard só conversa com a API por HTTP. Tudo roda em containers com Docker Compose.

```
├── api/            API REST (rotas, consultas SQL, modelos de resposta, testes)
├── db/schema.sql   criação das tabelas, índices e visão materializada
├── docker/         configuração do nginx
├── docs/           fontes, modelo de dados, decisões técnicas
├── etl/            extração, transformação, qualidade, carga, testes
├── scripts/        atualização agendada e exploração das planilhas
├── web/            dashboard
└── docker-compose.yml
```

## Como executar

Pré-requisitos: Docker e Docker Compose.

**1. Clonar e configurar**

```bash
git clone https://github.com/biakaorii/indicadores-educacionais-.git
cd indicadores-educacionais-
cp .env.example .env
```

**2. Baixar as planilhas do INEP**

O servidor do INEP apresentou erro de certificado SSL no download pelo terminal, então as planilhas são baixadas pelo navegador. Para cada ano de 2019 a 2025, baixe:

- `https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais/ANO/tx_rend_municipios_ANO.zip` → descompacte em `data/raw/inep/rendimento/`
- `https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais/ANO/TDI_ANO_MUNICIPIOS.zip` → descompacte em `data/raw/inep/distorcao/`

Os dados do IBGE são baixados automaticamente pela API oficial.

**3. Subir o banco, a API e o dashboard**

```bash
docker compose up -d --build
```

**4. Carregar os dados**

```bash
docker compose run --rm etl
```

Leva alguns minutos na primeira vez. As execuções seguintes pulam os arquivos que já foram carregados.

**5. Acessar**

| O quê | Endereço |
|---|---|
| Dashboard | http://localhost:8080 |
| Documentação da API | http://localhost:8000/docs |

### Sem Docker (desenvolvimento)

Com o banco no Docker (`docker compose up -d db`) e Python 3.12:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r etl/requirements.txt -r api/requirements.txt
python -m etl.main                                   # ETL
cd api && uvicorn app.main:app --reload              # API em localhost:8000
cd web && python3 -m http.server 5500                # dashboard em localhost:5500
```

## ETL

| Etapa | O que acontece |
|---|---|
| Extração | Lê as planilhas em `data/raw/inep/` (o ano vem do nome do arquivo) e consulta as APIs de Localidades e SIDRA do IBGE |
| Transformação | Localiza o cabeçalho pela coluna `CO_MUNICIPIO` (as planilhas têm linhas de título), troca `--` por NULL, converte vírgula decimal, padroniza rede e localização e transforma o formato largo (uma coluna por etapa) em longo (uma linha por etapa) |
| Qualidade | Município existe na dimensão; rede e localização conhecidas; valor numérico; taxa entre 0 e 100; aprovação + reprovação + abandono = 100; sem duplicatas na chave |
| Carga | `COPY` para tabela temporária e `INSERT ... ON CONFLICT DO UPDATE` numa transação |
| Registro | Log no terminal e em `logs/etl.log`; tabelas `ingestao_execucao`, `ingestao_arquivo` (com hash SHA-256) e `ingestao_rejeicao` (linha recusada + motivo) |

**Novas execuções não corrompem o banco:** a chave primária composta impede duplicatas, o upsert atualiza o que já existe e o hash pula arquivos idênticos. Se uma planilha falhar, as outras continuam e a execução fica registrada como `parcial`.

**Problemas reais encontrados e tratados:**
- A planilha de rendimento de 2019 não tem a linha com os códigos das colunas. O ETL detecta isso e usa a ordem padrão das 61 colunas. A regra da soma 100 confirma que a ordem está certa (0 linhas rejeitadas).
- Municípios criados recentemente vêm sem microrregião na API do IBGE; a UF é obtida pela região imediata.
- Não há estimativa de população para 2022 e 2023: 2022 usa o Censo; para 2023 a visão usa o valor mais recente anterior.

Resultado da carga: cerca de 2,9 milhões de linhas de indicadores, 7 anos, 0 linhas rejeitadas.

Opções da linha de comando:

```bash
python -m etl.main --fontes populacao      # só uma fonte (municipios, populacao, rendimento, distorcao)
python -m etl.main --forcar                # recarrega mesmo arquivos já carregados
```

### Atualização automática

O script `scripts/atualizar_dados.sh` sobe o banco e roda o ETL, registrando em `logs/agendamento.log`. Para rodar toda segunda-feira às 3h, adicione ao `crontab -e`:

```
0 3 * * 1 /caminho/do/projeto/scripts/atualizar_dados.sh
```

Como o ETL só carrega arquivos novos ou alterados (hash), basta colocar a planilha de um novo ano em `data/raw/inep/` para ela entrar na próxima execução.

## Modelagem

Modelo em estrela com o município como eixo. Diagrama completo e justificativas em [docs/modelo-dados.md](docs/modelo-dados.md).

- **Dimensões:** `dim_uf`, `dim_municipio`, `dim_etapa`, `dim_dependencia`, `dim_localizacao`
- **Fatos:** `fato_rendimento`, `fato_distorcao` (município × ano × etapa × rede × localização) e `fato_populacao` (município × ano)
- **Controle da ingestão:** `ingestao_execucao`, `ingestao_arquivo`, `ingestao_rejeicao`
- **Visão materializada `mv_indicadores`:** junta fatos e dimensões com índices; é o que a API consulta. Atualizada ao fim de cada carga.

## API

Prefixo `/api/v1`. Documentação interativa em http://localhost:8000/docs.

| Rota | Descrição |
|---|---|
| `GET /saude` | Situação da API, do banco e da última ingestão |
| `GET /filtros` | Valores válidos de ano, UF, etapa, rede, localização e indicador |
| `GET /municipios` | Busca por nome (sem acento) e UF, com paginação |
| `GET /municipios/{codigo_ibge}` | Perfil, população e série histórica do município |
| `GET /indicadores/resumo` | Mediana dos 4 indicadores e variação em relação ao ano anterior |
| `GET /indicadores/serie` | Evolução anual: Brasil, UF e município |
| `GET /indicadores/ranking` | Maiores ou menores valores, com filtro de população mínima |
| `GET /indicadores/por-uf` | Mediana do indicador em cada UF |
| `GET /indicadores/dispersao` | Indicador × população por município |
| `GET /ingestoes` | Histórico das execuções do ETL |

Filtros comuns: `etapa` (FUN, FUN_AI, FUN_AF, MED), `dependencia`, `localizacao`, `uf`, `ano`. Parâmetros inválidos retornam 422, e todo erro segue o mesmo formato:

```json
{"erro": {"status": 404, "codigo": "nao_encontrado", "mensagem": "Município 9999999 não encontrado", "detalhes": null}}
```

## Dashboard

- Filtros de ano, local, etapa, rede, localização e indicador, guardados no endereço da página (o link pode ser compartilhado)
- KPIs com variação em relação ao ano anterior, em verde ou vermelho conforme a mudança seja boa ou ruim
- Evolução ao longo dos anos com o período da pandemia destacado
- Comparação entre UFs (clique filtra pela UF), ranking com filtro de população e dispersão indicador × porte do município
- Ficha de cada município com busca sem acento
- Leituras geradas a partir do recorte e notas metodológicas
- Estados de carregamento, sem dados e erro em cada bloco; layout responsivo

## Testes

```bash
cd etl && pytest -v    # 10 testes: leitura dos dois layouts, formato longo, regras de qualidade, IBGE
cd api && pytest -v    # 10 testes: rotas, filtros, ordenação, erros 404 e 422 (precisa do banco com dados)
```

## Achados

- **2024 → 2025, ensino fundamental (mediana entre os 5.571 municípios):** aprovação de 96,8% para 98,5%, reprovação de 2,7% para 1,1%, abandono de 0,3% para 0,2% e distorção idade-série de 9,0% para 7,9%.
- **O abandono cresce com a etapa.** Em 2024, a mediana foi de 0,0% nos anos iniciais, 0,6% nos anos finais e 2,6% no ensino médio.
- **Grande diferença entre UFs no ensino médio (2024).** A mediana do abandono vai de 7,3% no Rio Grande do Norte a 0,0% em Goiás; a distorção idade-série chega a 37,5% no Amapá, contra 16,7% na mediana nacional.
- **Os extremos são municípios pequenos.** Os maiores abandonos no ensino médio aparecem em municípios com poucos alunos, onde um único estudante muda muito a taxa. Por isso o ranking tem filtro de população mínima.
- **Estimativa × Censo.** A estimativa de população de Recife para 2021 era de 1.661.017 habitantes; o Censo 2022 contou 1.488.920. Por isso a tabela de população guarda a fonte de cada número.

## Limitações e próximos passos

- A mediana trata todos os municípios igualmente; o ideal seria ponderar pelo número de matrículas (microdados do Censo Escolar).
- 2020 e 2021 tiveram regras excepcionais de aprovação por causa da pandemia; a comparação com outros anos pede cautela.
- As relações entre porte do município e os indicadores são associações entre municípios, não relações de causa.
- Próximos passos: download automático das planilhas do INEP, mapa coroplético por município, PIB municipal como contexto e ponderação por matrículas.

## Documentação

- [docs/fontes.md](docs/fontes.md): fontes, formato das planilhas e problemas encontrados
- [docs/modelo-dados.md](docs/modelo-dados.md): diagrama do banco e justificativas
- [docs/decisoes.md](docs/decisoes.md): decisões técnicas e alternativas

## Fontes dos dados

- [INEP – Indicadores Educacionais](https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/indicadores-educacionais): taxas de rendimento e de distorção idade-série por município, 2019 a 2025
- [IBGE – API de Localidades](https://servicodados.ibge.gov.br/api/docs/localidades): lista oficial de municípios
- [IBGE – SIDRA](https://sidra.ibge.gov.br): estimativas de população (tabela 6579) e Censo 2022 (tabela 4709)

Dados acessados em novembro e dezembro de 2026.

## Uso de inteligência artificial

Usei o Claude (Anthropic) como apoio para planejar as etapas, escrever partes do código e revisar a documentação. Rodei cada etapa no meu computador, investiguei os erros que apareceram (permissões do Docker, certificado do INEP, layout antigo da planilha de 2019) e revisei o código para conseguir explicar e modificar cada parte.
