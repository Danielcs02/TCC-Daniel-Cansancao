# Decisões metodológicas

Registro das escolhas que afetam o desenho do trabalho e o motivo de cada uma. O professor orientador indicou que essas escolhas devem ser justificadas no texto; aqui ficam registradas também para quem ler o código.

## 1. Município como unidade de análise

As pesquisas de referência sobre uso da Internet (TIC Domicílios e PNAD Contínua TIC) só descem até UF, o que daria 27 observações. As bases de infraestrutura social são municipais. Optou-se pelo município, usando Anatel e Censo 2022 como fontes de conectividade, porque a resolução municipal sustenta a análise de correlação, a estratificação por porte e o mapa.

## 2. Conectividade fora do índice

A Anatel já publica um índice municipal de conectividade (IBC). Em vez de construir outro, o trabalho usa duas medidas complementares e as mantém separadas do índice de infraestrutura social, para poder compará-las a ele:

- **C1 (IBC):** oferta de infraestrutura de telecomunicações;
- **C2 (Censo):** acesso efetivo das famílias à Internet no domicílio.

## 3. Ano de referência único: 2022

Todas as fontes representam 2022, para que diferenças de ano de referência não produzam conclusões equivocadas. O Censo Demográfico 2022 é a âncora.

## 4. Saneamento pelo Censo, e não pelo SNIS

O SNIS depende de informação declarada por prestadores e municípios, tem não resposta em parte deles (sobretudo em esgoto) e foi sucedido pelo SINISA em 2024, com mudança metodológica. O Censo cobre todos os municípios na mesma data de referência da população usada como denominador.

## 5. Saúde por atenção primária

Unidades básicas de saúde e médicos por habitante, do CNES. Leitos foram descartados porque se concentram em municípios-polo.

## 6. Educação pelos Indicadores Educacionais do Inep

O Ideb não tem edição de 2022 (é bienal, anos ímpares).

## 7. Construção do Índice de Infraestrutura Social (IIS)

| Etapa | Escolha | Justificativa |
|---|---|---|
| Valores ausentes | não imputar; município fica fora do índice e é reportado | imputação criaria valores sem lastro nas fontes |
| Valores extremos | winsorização nos percentis 1 e 99, só em H1 e H2 | taxas por habitante explodem em municípios muito pequenos |
| Normalização | mín-máx; E1 invertido | preserva a distribuição; mesmo princípio do IDHM |
| Subíndice | média aritmética dos indicadores da dimensão | dois indicadores por dimensão |
| Agregação | média aritmética, pesos iguais | sem base teórica para priorizar uma dimensão (OECD, 2008) |

**Análise de sensibilidade** (`tcc.indice.analise_sensibilidade`): o ordenamento da referência é comparado com três cenários, pela correlação de Spearman e pelo deslocamento médio de posições:

1. agregação geométrica (reduz a compensação entre dimensões);
2. pesos pelo primeiro componente principal;
3. exclusão de um indicador por vez.

## 8. Escopo reduzido

Por orientação do professor, o agrupamento por k-means saiu do escopo. A pergunta de pesquisa é respondida pela classificação em quadrantes (medianas de conectividade e de IIS).

## 9. Tecnologias

| Função | Escolha | Por quê |
|---|---|---|
| Orquestração | Dagster | dependências explícitas entre ativos e rastreio da origem de cada valor |
| Banco | PostgreSQL 16 com PostGIS, em Docker | reprodutível localmente, sem serviço pago |
| Qualidade | Pandera | regras declarativas, todos os erros reportados de uma vez |
| Painel | Streamlit e Plotly | código versionado no mesmo repositório |

## 10. Escolhas da análise de resultados

| Ponto | Escolha | Motivo |
|---|---|---|
| Quadrantes por região e porte | a classificação usa as medianas **nacionais**; os recortes só contam quantos municípios de cada grupo caem em cada quadrante | recalcular medianas por recorte mudaria o significado de "alta" e "baixa" entre as tabelas |
| Correlações por recorte | Spearman com os casos completos de cada par (por isso o n varia entre pares) | não há imputação (seção 7); cada par usa todo dado disponível |
| "Maior distância das medianas" (municípios em destaque) | distância euclidiana, em percentis (0 a 100), do ponto (50, 50) no plano conectividade × IIS | põe conectividade e IIS na mesma escala sem depender das unidades de cada um |
| H2 por município | o médico conta uma vez em cada município onde tem vínculo | o indicador mede a disponibilidade no município; o TabNet põe cada médico num único município e por isso dá valores menores (ver `docs/fontes.md`) |
| Mapas | malha municipal do IBGE de 2022 (API de malhas, qualidade intermediária), a mesma data de referência dos dados | evita municípios criados depois de 2022 e geometrias de outra versão |
| Cores das figuras | IIS em escala de uma só matiz; quadrantes em esquema bivariado 2×2 (matiz = conectividade, intensidade = infraestrutura); dispersões em painéis por região | combinações validadas para leitura por pessoas com daltonismo e em impressão |
