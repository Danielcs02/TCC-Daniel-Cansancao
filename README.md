# Conectividade e infraestrutura social nos municípios brasileiros

Repositório do Trabalho de Conclusão de Curso de **Daniel Cansanção da Silva**, Engenharia de Computação, Universidade Veiga de Almeida (UVA). Orientador: Prof. Vitor Amadeu Souza.

**Título:** Integração de dados abertos para análise comparativa entre conectividade e infraestrutura social nos municípios brasileiros.

**Área de pesquisa:** Banco de Dados e Sistemas de Informação.

## Pergunta de pesquisa

Em que medida o nível de conectividade dos municípios brasileiros acompanha a disponibilidade de infraestrutura social básica (saneamento, saúde e educação), no ano de referência de 2022?

## O que o projeto faz

1. **Integra** bases públicas do IBGE, da Anatel, do Ministério da Saúde e do Inep em um modelo dimensional com o município como grão e o código IBGE como chave.
2. **Valida** os dados com regras automatizadas de qualidade: esquema, chave, unicidade, domínio, período e completude.
3. **Constrói** o Índice de Infraestrutura Social (IIS), com normalização, pesos e análise de sensibilidade documentados.
4. **Compara** o IIS com duas medidas de conectividade, por correlação de Spearman e por uma classificação dos municípios em quadrantes.
5. **Apresenta** os resultados em um painel com mapas.

## Indicadores

| Código | Indicador | Fonte | Papel |
|---|---|---|---|
| C1 | Índice Brasileiro de Conectividade (IBC) | Anatel, edição 2022 | conectividade (oferta) |
| C2 | Moradores em domicílios com Internet (%) | IBGE, Censo 2022 | conectividade (acesso) |
| S1 | Abastecimento por rede geral de água (%) | IBGE, Censo 2022 | IIS, saneamento |
| S2 | Esgotamento por rede ou fossa ligada à rede (%) | IBGE, Censo 2022 | IIS, saneamento |
| H1 | Unidades básicas de saúde por 10 mil hab. | CNES, dez. 2022 | IIS, saúde |
| H2 | Médicos por mil hab. | CNES, dez. 2022 | IIS, saúde |
| E1 | Distorção idade-série no ensino fundamental (%) | Inep, 2022 | IIS, educação (sentido negativo) |
| E2 | Docentes com formação adequada (%) | Inep, 2022 | IIS, educação |

Detalhes e links: [`docs/fontes.md`](docs/fontes.md). Justificativas: [`docs/decisoes.md`](docs/decisoes.md).

## Arquitetura

- **Orquestração:** Dagster, com cada etapa modelada como um ativo de dados.
- **Armazenamento:** PostgreSQL 16 com PostGIS, em Docker.
- **Transformação e qualidade:** pandas e Pandera.
- **Painel:** Streamlit e Plotly.

O modelo de dados e o fluxo entre as camadas bruta, padronizada e analítica estão em [`docs/modelo-de-dados.md`](docs/modelo-de-dados.md).

## Estrutura

```
src/tcc/
  catalogo.py     catálogo dos indicadores (fonte única de definições)
  municipio.py    padronização do código IBGE (6 para 7 dígitos) e faixas de porte
  qualidade.py    regras de qualidade da tabela de fatos (Pandera)
  indice.py       normalização, IIS, análise de sensibilidade e quadrantes
  analise.py      tabelas de resultados (descritivas, correlações, quadrantes, destaques)
  figuras.py      figuras do artigo (mapas, dispersões, boxplot, sensibilidade, arquitetura)
  carga.py        carga do modelo dimensional no PostgreSQL e consultas de conferência
  config.py       pastas e UF a extrair (variáveis de ambiente)
  extracao.py     ativos da camada bruta (baixam as fontes e geram a camada padronizada)
  resultados.py   ativos de resultados (tabelas, figuras) e de carga no banco
  executar.py     execução completa com registro de tempos (python -m tcc.executar)
  relatorio.py    geração de resultados/execucao.md
  fontes/         um módulo por fonte oficial (SIDRA/IBGE, Inep, CNES, Anatel)
  definitions.py  ativos e dependências do Dagster
painel/app.py     painel Streamlit
sql/              esquema do banco (modelo dimensional)
docs/             fontes, decisões metodológicas e modelo de dados
tests/            testes automatizados, incluindo o pipeline de ponta a ponta
data/             dados locais (não versionados), ver data/README.md
resultados/       tabelas, figuras, consultas ao banco e registro de execução
```

## Como reproduzir

### 1. Requisitos

- Linux, macOS ou Windows com WSL 2 (o trabalho foi executado em Ubuntu 24.04 no WSL 2).
- [uv](https://docs.astral.sh/uv/) (gerencia o Python e as dependências; as versões exatas estão no `uv.lock`).
- Docker com Compose (no Windows, Docker Desktop com a integração WSL ligada), só para o banco.
- Cerca de 1 GB livre em disco e acesso à Internet na primeira execução.

### 2. Instalação

```bash
git clone https://github.com/Danielcs02/TCC-Daniel-Cansancao.git
cd TCC-Daniel-Cansancao
uv sync --locked --all-extras      # cria .venv com as versões fixadas
cp .env.example .env               # ajuste a senha do banco se quiser
```

### 3. Arquivos de dados

O pipeline baixa sozinho todos os arquivos para `data/bruto/` (IBGE pela API do SIDRA, CNES pelo FTP do DATASUS, Inep e Anatel pelos links diretos). Se algum servidor recusar o acesso automatizado (aconteceu com o do Inep), baixe pelo navegador e grave com o nome indicado:

| Arquivo | Link direto | Gravar em |
|---|---|---|
| E1 (Inep, distorção idade-série) | https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais/2022/TDI_2022_MUNICIPIOS.zip | `data/bruto/inep/TDI_2022_MUNICIPIOS.zip` |
| E2 (Inep, formação docente) | https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais/2022/AFD_2022_MUNICIPIOS.zip | `data/bruto/inep/AFD_2022_MUNICIPIOS.zip` |
| C1 (Anatel, IBC) | https://www.anatel.gov.br/dadosabertos/paineis_de_dados/meu_municipio/ibc.zip | `data/bruto/anatel/ibc.zip` |

O SHA-256 de cada arquivo usado no trabalho está em [`docs/fontes.md`](docs/fontes.md). A Anatel substitui o `ibc.zip` a cada edição no mesmo endereço; o trabalho usa a versão de 23/04/2026.

### 4. Banco de dados

```bash
docker compose up -d               # PostgreSQL 16 + PostGIS; cria o esquema analitico na 1ª subida
```

Sem o banco, o pipeline roda normalmente e só a etapa de carga fica de fora (o registro de execução informa).

### 5. Execução completa

```bash
TCC_UF=BR uv run python -m tcc.executar          # download, pipeline, testes e relatório
```

Etapas: `download` (camada bruta), `pipeline` (todos os ativos do Dagster: padronização, validação, carga, índice, análises e figuras), `testes` e `relatorio`. Dá para rodar só algumas, por exemplo `uv run python -m tcc.executar pipeline relatorio`. `TCC_UF=RJ` (padrão) roda só a prova de conceito com os 92 municípios do Rio de Janeiro.

Para acompanhar os ativos pela interface do Dagster (http://localhost:3000):

```bash
TCC_UF=BR uv run dagster dev
```

### 6. Testes

```bash
uv run pytest
```

Os testes não acessam a rede: usam trechos reais das fontes guardados em `tests/dados/` e dados sintéticos. O CI (`.github/workflows/testes.yml`) roda os mesmos testes em pull requests e pushes na `main`.

### 7. Painel

```bash
uv run streamlit run painel/app.py               # http://localhost:8501
```

O painel lê `resultados/tabelas/base_analitica.csv` e a malha em `data/bruto/ibge/`; rode a execução completa antes. A seleção inicial pode vir pela URL, por exemplo `http://localhost:8501/?variavel=quadrante_C2&regiao=Nordeste`.

## Resultados

Execução nacional de 30/11/2026: os 8 indicadores cobrem os 5.570 municípios e nenhum ficou fora do Índice de Infraestrutura Social. Resumo (detalhes, resultados negativos e limitações em [`resultados/achados.md`](resultados/achados.md)):

- A conectividade acompanha a infraestrutura social de forma moderada: correlação de Spearman de 0,58 entre o IIS e o IBC (C1) e de 0,54 entre o IIS e o acesso domiciliar à Internet (C2).
- Saneamento e educação acompanham a conectividade (ρ entre 0,47 e 0,56); saúde quase não acompanha (ρ de 0,13 e 0,16).
- Dentro das regiões a associação é mais fraca (Nordeste: 0,33 e 0,38), e é mais forte nos municípios de 20 mil a 100 mil habitantes (≈ 0,73).
- Com C2, 69% dos municípios estão em quadrantes alinhados; no Norte e no Nordeste predominam municípios com baixa conectividade e baixa infraestrutura, e no Centro-Oeste e no Sul o desalinhamento mais comum é alta conectividade com baixa infraestrutura.
- O ordenamento do IIS é robusto: Spearman entre 0,91 e 0,99 com os cenários alternativos de agregação, pesos e exclusão de indicadores.
- A hipótese de que o IBC fica inflado em municípios turísticos (população flutuante) não se sustenta no conjunto dos municípios; o efeito aparece só num grupo pequeno de balneários.

Tudo o que foi gerado está em [`resultados/`](resultados/): tabelas em `tabelas/`, figuras em `figuras/`, consultas ao banco em `banco/` e o registro de execução (máquina, versões, tempos, volume de dados e testes) em [`execucao.md`](resultados/execucao.md).

## Roteiro

- [x] Pré-projeto aprovado com ajustes
- [x] Entrega parcial (AVA2): introdução, referencial teórico e metodologia
- [x] Catálogo de indicadores, esquema do banco e decisões metodológicas
- [x] Módulo do índice (normalização, agregação, sensibilidade, quadrantes) com testes
- [x] Regras de qualidade e padronização da chave municipal com testes
- [x] Prova de conceito: extração das quatro fontes para os 92 municípios do RJ
- [x] Carga no PostgreSQL
- [x] Execução nacional (5.570 municípios)
- [x] Painel em Streamlit
- [ ] Análise dos resultados e versão final do artigo

## Licença

A definir.
