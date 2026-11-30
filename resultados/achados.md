# Principais achados da execução nacional

Execução de 30/11/2026, com os 5.570 municípios e o ano de referência de 2022. Os números saem das tabelas em `tabelas/`; o registro de execução está em `execucao.md`. Este texto resume o que o artigo precisa discutir, inclusive os resultados negativos e as limitações.

## 1. Cobertura e qualidade

- **Cobertura completa.** Os 8 indicadores têm valor para os 5.570 municípios (`tabelas/completude.csv`), e **nenhum município ficou fora do IIS** (`tabelas/municipios_excluidos.csv` está vazio). A tabela de fatos tem 44.560 linhas (5.570 × 8) e passou por todas as regras do Pandera.
- **Conferências repetidas em escala nacional** (`tabelas/conferencias.csv`): os percentuais do IBGE calculados coincidem com os publicados nos 5.570 municípios; o MD5 das planilhas do Inep confere; Armação dos Búzios tem o maior IBC de 2022 (83,28), como divulgado pela Anatel.
- **Banco.** A carga no PostgreSQL gravou 5.570 municípios (todos com geometria) e 5.570 linhas por indicador; consultas e resultados em `banco/`.
- **Correção feita durante a execução.** O sinal "-" do SIDRA é zero absoluto, não dado ausente. Com a leitura errada, 8 municípios sairiam do IIS por S1 e 25 por S2, justamente os de pior saneamento. A correção está documentada em `docs/fontes.md` e tem teste próprio.

## 2. Conectividade acompanha a infraestrutura social? (`tabelas/correlacoes.csv`)

| Recorte | IIS × C1 (IBC) | IIS × C2 (Internet no domicílio) | n |
|---|---|---|---|
| Brasil | 0,58 | 0,54 | 5.570 |
| Norte | 0,47 | 0,57 | 450 |
| Nordeste | 0,33 | 0,38 | 1.794 |
| Sudeste | 0,51 | 0,56 | 1.668 |
| Sul | 0,48 | 0,40 | 1.191 |
| Centro-Oeste | 0,52 | 0,32 | 467 |
| até 20 mil hab. | 0,48 | 0,41 | 3.861 |
| 20 mil a 100 mil | 0,74 | 0,72 | 1.390 |
| 100 mil a 500 mil | 0,64 | 0,57 | 278 |
| acima de 500 mil | 0,68 | 0,69 | 41 |

Correlação de Spearman; todos os valores com p < 0,001.

- A conectividade acompanha a infraestrutura social de forma **moderada e positiva** no país (ρ ≈ 0,55 a 0,58), com as duas medidas de conectividade.
- **Por dimensão**, saneamento (ρ = 0,56 com C1; 0,47 com C2) e educação (0,48; 0,53) acompanham a conectividade; **saúde quase não acompanha** (0,13; 0,16). A oferta de UBS e de médicos por habitante não segue o mesmo gradiente.
- **Dentro das regiões a associação é mais fraca** que no país, sobretudo no Nordeste (0,33 e 0,38): parte da correlação nacional vem das diferenças entre regiões.
- **Por porte**, a associação é mais forte nos municípios de 20 mil a 100 mil habitantes (≈ 0,73) e mais fraca nos pequenos (até 20 mil), que são 69% dos municípios.
- C1 e C2 se correlacionam em 0,63: medem coisas parecidas, mas não iguais (oferta de infraestrutura de telecomunicações e acesso efetivo dos domicílios).

## 3. Quadrantes (`tabelas/quadrantes.csv`, `figuras/02_mapa_quadrantes_c2.png`)

Com C2, 68,8% dos municípios estão nos quadrantes "alinhados" (alta/alta e baixa/baixa), e 31,2% nos "desalinhados". O padrão regional é nítido:

- **Norte e Nordeste**: predominam municípios com baixa conectividade e baixa infraestrutura (72,0% e 65,3%).
- **Sudeste**: predominam alta/alta (61,5%); o desalinhamento mais comum é baixa conectividade com alta infraestrutura (27,9%), concentrado em Minas Gerais (78% desses casos, embora o estado tenha 51% dos municípios da região).
- **Centro-Oeste e Sul**: a maior parte do desalinhamento é **alta conectividade com baixa infraestrutura** (40,3% e 25,4%): municípios bem conectados que ficam abaixo da mediana em saneamento, saúde ou educação.
- Municípios acima de 100 mil habitantes quase nunca têm baixa conectividade (0% nos quadrantes de baixa conectividade com alta infraestrutura).

## 4. Robustez do IIS (`tabelas/sensibilidade.csv`, `figuras/05_sensibilidade.png`)

O ordenamento é estável em todos os cenários: Spearman com a referência entre 0,908 (sem S2) e 0,994 (pesos pelo PCA). Os pesos do primeiro componente principal são próximos dos iguais (saneamento 0,38; saúde 0,24; educação 0,38), o que sustenta a escolha de pesos iguais. Os indicadores que mais mexem no ordenamento quando retirados são S2 (esgoto) e H2 (médicos).

## 5. Teste dos municípios turísticos (`tabelas/teste_uso_ocasional.csv`, `tabelas/turisticos.csv`)

Hipótese: o IBC (C1) fica alto, em relação ao acesso domiciliar (C2), em municípios com muita população flutuante, porque a infraestrutura de telecomunicações é dimensionada para a alta temporada. Medida auxiliar: percentual de domicílios de uso ocasional (Censo 2022, SIDRA 4711; fora do IIS).

**Resultado no conjunto dos municípios: a hipótese não se sustenta.**

- Spearman entre o uso ocasional e a diferença de percentis C1 − C2: ρ = 0,015 (p = 0,25, n = 5.570). Não há relação.
- No quadrante "alta conectividade, baixa infraestrutura social" a proporção de uso ocasional **não é maior** que nos demais. Pelo C1: mediana de 7,6% contra 8,6% (Mann-Whitney unilateral, p ≈ 1,0; efeito bisserial −0,08). Pelo C2: 8,1% contra 8,5% (p = 0,91; efeito −0,03).
- Armação dos Búzios e Xangri-lá têm muito uso ocasional (32,5% e 70,7%, percentis 98 e 100), mas estão no topo **também em C2** (percentis 95 e 99). A diferença de percentis C1 − C2 é pequena (4,6 e 1,2 pontos): o IBC deles não está "inflado" em relação ao acesso domiciliar.

**Ressalva, nos casos extremos.** Entre os 10 municípios mais distantes das medianas no quadrante "alta conectividade (C1), baixa infraestrutura", vários são balneários (Cidreira e Terra de Areia, RS; Balneário Barra do Sul, SC; Saquarema, RJ; Japaratinga, AL), e a mediana de uso ocasional desse grupo é 25,1% (percentil 96). Pelo C2 isso não acontece (mediana de 7,3%). O efeito da população flutuante pode existir num grupo pequeno de municípios litorâneos, mas não explica o quadrante como um todo. Como esse grupo foi escolhido justamente pelos valores extremos, a observação é descritiva e não um teste.

## 6. Outras observações que o artigo deve registrar

- **O IBC de 2022 tem duas "faixas".** Nas dispersões (`figuras/03_dispersao_iis_conectividade.png`), C1 forma dois grupos em todas as regiões, em torno de 25 e de 60 pontos. É compatível com o componente de presença de fibra óptica (0 ou 1, peso de cerca de 0,20 na metodologia original), que separa os municípios em dois patamares. Isso torna o C1 menos contínuo do que parece.
- **Os maiores IIS são de municípios pequenos de São Paulo e Minas Gerais** (Águas de São Pedro, Doresópolis, Santa Cruz da Esperança); os menores, de municípios do Norte (Pauini, AM; Portel, Anajás e Curralinho, PA). Indicadores por habitante favorecem municípios pequenos com uma UBS e poucos médicos.

## 7. Limitações

1. **Indicadores por habitante em municípios pequenos.** H1 e H2 têm valores extremos em municípios com poucos habitantes. O caso mais forte é Faxinal do Soturno (RS, 6,7 mil hab.), com H2 = 51,5 médicos por mil habitantes, porque 330 dos seus 345 médicos estão vinculados a um único estabelecimento (CNES 2244101). A winsorização nos percentis 1 e 99 limita o efeito no IIS, mas o valor bruto não representa a disponibilidade local.
2. **H2 conta vínculos cadastrados, não atendimento.** O médico conta em cada município onde tem vínculo; o TabNet usa outra regra e dá números menores (ver `docs/fontes.md`). Cadastros de empresas com muitos médicos (como no caso acima) entram no município do estabelecimento.
3. **Zeros reais.** 4 municípios não têm UBS cadastrada (H1 = 0), 2 não têm médico (H2 = 0), 8 não têm nenhum morador abastecido por rede geral como forma principal (S1 = 0) e 25 não têm esgoto por rede (S2 = 0). Entram no índice com zero, como deve ser, e puxam o mínimo da normalização.
4. **IBC na metodologia original.** O C1 de 2022 segue a metodologia anterior à revisão de 2024 (normalização pelo mínimo e máximo do ano, sem componente rural) e não é comparável em nível com as edições seguintes; o arquivo informa só o ano, sem mês de referência.
5. **E2 é percentual de docências**, não de docentes: o professor conta uma vez por turma e disciplina.
6. **Associação, não causalidade.** As correlações e os quadrantes descrevem o quanto conectividade e infraestrutura social andam juntas em 2022; não dizem que uma causa a outra. O desenho transversal, com um único ano, não permite isso.
7. **Quadrantes pela mediana.** A classificação depende do corte na mediana; municípios próximos da mediana mudam de quadrante com pequenas diferenças. Por isso os destaques usam a distância às medianas.
