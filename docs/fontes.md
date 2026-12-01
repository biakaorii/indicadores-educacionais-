# Fontes de dados

Usei duas planilhas do INEP com dados de 2024, uma linha para cada município.

1. Taxas de rendimento

Mostram, em %, quantos alunos foram aprovados, reprovados ou abandonaram a escola.
Link: https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais/2024/tx_rend_municipios_2024.zip
Tamanho: 65.594 linhas, cobrindo os 5.570 municípios do Brasil.
Cada linha é um município, separado por localização (urbana, rural ou total) e por rede de ensino (municipal, estadual, privada etc.).
As colunas começam com `1_` (aprovação), `2_` (reprovação) e `3_` (abandono).

2. Distorção idade-série

Mostra, em %, quantos alunos estão com idade acima da esperada para a série.
Link: https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais/2024/TDI_2024_MUNICIPIOS.zip
Tamanho: 65.534 linhas, cobrindo os 5.570 municípios do Brasil.
Cada linha é um município, separado por localização (urbana, rural ou total) e por rede de ensino (municipal, estadual, privada etc.).

Decisões
- Vou usar só as etapas principais: fundamental (total, anos iniciais e anos finais) e ensino médio.
- Vou reorganizar a tabela para ter uma linha por município, ano, etapa, rede e localização. Fica mais fácil de filtrar.
- Para juntar com os dados do IBGE vou usar o código do município (7 dígitos), e não o nome, porque nomes podem ter grafias diferentes.
