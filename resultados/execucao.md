# Registro de execução

Escopo: **Brasil (5.570 municípios)**. Gerado por `python -m tcc.executar` (ver README). Os tempos das etapas do pipeline vêm do log de eventos do Dagster (início e fim de cada ativo); download e testes são medidos pelo executor.

## Máquina e versões

| Item | Valor |
|---|---|
| CPU | 13th Gen Intel(R) Core(TM) i7-13620H |
| Núcleos lógicos disponíveis | 16 |
| RAM disponível para o Linux | 7,6 GiB |
| Sistema operacional | Ubuntu 24.04.4 LTS |
| Kernel | 6.6.87.2-microsoft-standard-WSL2 |
| WSL | 2.6.3.0 |
| Python | 3.13.2 |

| Software | Versão |
|---|---|
| dagster | 1.13.29 |
| pandas | 3.1.1 |
| numpy | 2.5.4 |
| scipy | 1.18.1 |
| pandera | 0.36.0 |
| sqlalchemy | 2.1.8 |
| psycopg | 3.3.8 |
| pyreaddbc | 2.0.4 |
| dbfread | 2.0.7 |
| openpyxl | 3.1.5 |
| geopandas | 1.2.0 |
| matplotlib | 3.11.2 |
| streamlit | 1.67.0 |
| plotly | 7.1.0 |
| PostgreSQL | PostgreSQL 16.4 (Debian 16.4-1.pgdg110+2) on x86_64-pc-linux-gnu, compiled by gcc (Debian 10.2.1-6) 10.2.1 20210110, 64-bit |

## Tempo por etapa

| Etapa | Tempo |
|---|---|
| Download (camada bruta) | 53,8 s (última rodada; ver observações) |
| Padronização (camada padronizada) | 5,8 min (351 s) |
| Validação (Pandera) e modelo dimensional | 0,3 s |
| Carga no PostgreSQL | 4,8 s |
| Índice, sensibilidade e quadrantes | 0,2 s |
| Análises (tabelas) | 0,8 s |
| Figuras | 10,1 s |
| Testes automatizados (pytest) | 9,7 s |
| **Total** | **7,2 min (430 s)** |

O download depende da rede e do servidor de cada fonte; numa segunda execução os arquivos já gravados em `data/bruto` são reaproveitados e essa etapa cai para segundos.

Execução do Dagster: `7439c7dc-7e31-4b99-96a7-41408bac9651`, concluída com sucesso, 19 ativos materializados. Tempo de cada ativo em `resultados/execucao/tempos_por_ativo.json`.

## Volume de dados

| Fonte (data/bruto) | Arquivos | Tamanho |
|---|---|---|
| anatel | 1 | 1,5 MiB |
| cnes | 54 | 274,6 MiB |
| ibge | 7 | 23,2 MiB |
| inep | 2 | 36,3 MiB |
| **Total** | 64 | **335,7 MiB** |

| Camada padronizada | Linhas | Indicadores |
|---|---|---|
| auxiliar_uso_ocasional.csv | 5570 |  |
| dim_municipio.csv | 5570 |  |
| fato_anatel.csv | 5570 | C1 |
| fato_censo.csv | 16710 | C2, S1, S2 |
| fato_cnes.csv | 11140 | H1, H2 |
| fato_inep.csv | 11140 | E1, E2 |

Tabela de fatos validada (`fato_indicador_municipal`): **44560 linhas**.

## Observações sobre a execução

**Download do CNES.** O FTP do DATASUS (ftp.datasus.gov.br) foi o gargalo. Em modo passivo, o servidor às vezes informa uma porta de dados que não responde, e a transferência fica parada até o tempo limite. Com tempos limite longos (300 s, depois 60 s), o download dos 54 arquivos ST e PF parecia travado. A solução foi uma sessão FTP por lote, tempo limite de 10 s e até 20 tentativas por arquivo (cada tentativa recebe outra porta), com três sessões em paralelo; assim, 35 arquivos foram baixados em cerca de 6 minutos (17h25 a 17h31 de 30/11/2026). O download completo foi feito em várias rodadas, porque a camada bruta reaproveita o que já foi gravado; o tempo da tabela acima é o da última rodada, que só baixou o arquivo que faltava. Numa máquina com o FTP respondendo bem, o download inteiro (352 MB) deve levar poucos minutos.

**Arquivos do Inep e da Anatel.** Foram baixados pelo navegador, porque o servidor do Inep recusou a conexão automatizada (erro de SSL) no ambiente de execução. Os links diretos e o SHA-256 estão em `docs/fontes.md`.

## Testes

- `pytest`: 94 passed in 7.36s (saída completa em `resultados/execucao/pytest.txt`).
- CI (GitHub Actions, `.github/workflows/testes.yml`): roda em pull requests e em pushes na `main`, com as versões fixadas no `uv.lock`.
