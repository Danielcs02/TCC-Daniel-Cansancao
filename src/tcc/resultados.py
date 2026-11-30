"""Ativos de resultados (tabelas e figuras) e de carga no banco.

Grupo ``resultados``: grava ``resultados/tabelas/*.csv`` e ``resultados/figuras/*.png``.
Grupo ``banco``: carrega o modelo dimensional no PostgreSQL e grava as consultas de
conferência em ``resultados/banco/``.
"""

# Sem "from __future__ import annotations": o Dagster precisa ler as anotações.
import pandas as pd
from dagster import AssetExecutionContext, MaterializeResult, MetadataValue, asset

from tcc import analise, carga, catalogo, config, extracao, figuras, qualidade

GRUPO = "resultados"


def _dir_tabelas():
    d = config.dir_resultados() / "tabelas"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _gravar(df: pd.DataFrame, nome: str, index: bool = False) -> str:
    destino = _dir_tabelas() / nome
    df.to_csv(destino, index=index, float_format="%.6g")
    return str(destino)


@asset(group_name=GRUPO, deps=[extracao.padronizado_uso_ocasional],
       description="Base analítica: um município por linha, com tudo (e a variável auxiliar).")
def base_analitica(dim_municipio: pd.DataFrame, indicadores_largo: pd.DataFrame,
                   iis: pd.DataFrame, quadrantes: pd.DataFrame) -> pd.DataFrame:
    aux = pd.read_csv(config.dir_padronizado() / "auxiliar_uso_ocasional.csv",
                      dtype={"codigo_municipio": str})
    return analise.base_analitica(dim_municipio, indicadores_largo, iis, quadrantes, aux)


@asset(group_name=GRUPO,
       description="Completude por indicador e municípios fora do IIS, com o motivo.")
def municipios_excluidos(context: AssetExecutionContext, completude: pd.DataFrame,
                         indicadores_largo: pd.DataFrame,
                         dim_municipio: pd.DataFrame) -> pd.DataFrame:
    excl = analise.excluidos_iis(indicadores_largo, dim_municipio)
    _gravar(completude.rename_axis("codigo_indicador"), "completude.csv", index=True)
    _gravar(excl, "municipios_excluidos.csv")
    context.add_output_metadata({
        "excluidos": len(excl),
        "por_indicador": MetadataValue.json(
            excl["indicadores_ausentes"].str.split(", ").explode().value_counts().to_dict()),
    })
    return excl


def conferencias(base: pd.DataFrame) -> pd.DataFrame:
    """Repete, na escala do escopo atual, as conferências da prova de conceito."""
    linhas = [
        {"conferencia": "IBGE: percentual calculado igual ao publicado (S1, S2, C2)",
         "resultado": "ok", "detalhe": "verificado município a município na extração; "
                                       "divergência acima de 0,01 p.p. interrompe o pipeline",
         "municipios": int(base[["S1", "S2", "C2"]].notna().all(axis=1).sum())},
        {"conferencia": "Inep: MD5 das planilhas igual ao publicado no .zip",
         "resultado": "ok", "detalhe": "verificado na leitura; divergência interrompe o pipeline",
         "municipios": int(base[["E1", "E2"]].notna().all(axis=1).sum())},
    ]
    c1 = base["C1"].dropna()
    if "3300233" in c1.index:
        primeiro = c1.idxmax()
        linhas.append({
            "conferencia": "Anatel: Armação dos Búzios (3300233) com o maior IBC de 2022",
            "resultado": "ok" if primeiro == "3300233" else "divergente",
            "detalhe": f"maior IBC: {base.at[primeiro, 'nome']} ({primeiro}) = {c1.max():.2f}",
            "municipios": len(c1)})
    return pd.DataFrame(linhas)


@asset(group_name=GRUPO, description="Tabelas de resultados do artigo (CSV).")
def tabelas_resultados(context: AssetExecutionContext, base_analitica: pd.DataFrame,
                       indicadores_largo: pd.DataFrame) -> MaterializeResult:
    codigos = [i.codigo for i in catalogo.indicadores_do_iis()]
    completos, _ = qualidade.municipios_completos(indicadores_largo, codigos)
    tabelas = {
        "descritivas.csv": analise.descritivas(base_analitica),
        "correlacoes.csv": analise.correlacoes(base_analitica),
        "sensibilidade.csv": analise.sensibilidade(completos),
        "quadrantes.csv": analise.resumo_quadrantes(base_analitica),
        "municipios_destaque.csv": analise.destaques(base_analitica),
        "conferencias.csv": conferencias(base_analitica),
        "teste_uso_ocasional.csv": analise.teste_uso_ocasional(base_analitica),
    }
    if set(analise.TURISTICOS) <= set(base_analitica.index):
        tabelas["turisticos.csv"] = analise.turisticos(base_analitica)
    for nome, df in tabelas.items():
        _gravar(df, nome)
    _gravar(base_analitica, "base_analitica.csv", index=True)
    br = tabelas["correlacoes.csv"].query("recorte == 'Brasil'")
    context.log.info("Spearman (Brasil):\n" + br.to_string(index=False))
    return MaterializeResult(metadata={
        "arquivos": MetadataValue.json(sorted([*tabelas, "base_analitica.csv"])),
        "municipios_com_iis": int(base_analitica["iis"].notna().sum()),
    })


@asset(group_name=GRUPO, deps=[tabelas_resultados],
       description="Figuras do artigo (PNG, 300 dpi).")
def figuras_resultados(context: AssetExecutionContext,
                       base_analitica: pd.DataFrame) -> MaterializeResult:
    import geopandas as gpd

    d = config.dir_resultados() / "figuras"
    sens = pd.read_csv(config.dir_resultados() / "tabelas" / "sensibilidade.csv")
    feitas = [
        figuras.dispersao_por_regiao(base_analitica, d / "03_dispersao_iis_conectividade.png"),
        figuras.boxplot_regioes(base_analitica, d / "04_boxplot_iis_regiao.png"),
        figuras.grafico_sensibilidade(sens, d / "05_sensibilidade.png"),
        figuras.diagrama_arquitetura(d / "06_arquitetura_pipeline.png"),
    ]
    malha_mun, malha_uf = extracao.caminho_malha("municipio"), extracao.caminho_malha("UF")
    if malha_mun.exists() and malha_uf.exists():
        mun = gpd.read_file(malha_mun).rename(columns={"codarea": "codigo_municipio"})
        ufs = gpd.read_file(malha_uf)
        mun = mun[mun["codigo_municipio"].isin(base_analitica.index)]
        feitas += [
            figuras.mapa_iis(base_analitica, mun, ufs, d / "01_mapa_iis.png"),
            figuras.mapa_quadrantes(base_analitica, mun, ufs, d / "02_mapa_quadrantes_c2.png"),
        ]
    else:
        context.log.warning("Malhas do IBGE ausentes: rode a etapa de download para gerar os mapas.")
    return MaterializeResult(metadata={"figuras": MetadataValue.json([p.name for p in feitas])})


@asset(group_name="banco", description="Carga do modelo dimensional no PostgreSQL + conferência.")
def carga_postgres(context: AssetExecutionContext, dim_municipio: pd.DataFrame,
                   dim_indicador: pd.DataFrame,
                   fato_indicador_municipal: pd.DataFrame) -> MaterializeResult:
    from sqlalchemy import create_engine

    engine = create_engine(carga.url_banco())
    malha = extracao.caminho_malha("municipio")
    geo = carga.geometrias(malha) if malha.exists() else None
    contagens = carga.carregar(engine, dim_municipio, dim_indicador, fato_indicador_municipal, geo)
    conf = carga.conferir(engine, config.dir_resultados() / "banco")
    context.log.info("\n".join(f"{k}:\n{v.to_string(index=False)}" for k, v in conf.items()))
    return MaterializeResult(metadata={"linhas": MetadataValue.json(contagens)})
