"""Painel do TCC: conectividade e infraestrutura social nos municípios (2022).

Execute na raiz do repositório, depois de gerar os resultados (ver README)::

    uv run streamlit run painel/app.py
"""

from __future__ import annotations

import json

import pandas as pd
import plotly.express as px
import streamlit as st

from tcc import analise, catalogo, config, extracao
from tcc.figuras import CORES_QUADRANTE

st.set_page_config(page_title="Conectividade e infraestrutura social", layout="wide")

VARIAVEIS = {
    "IIS (Índice de Infraestrutura Social)": "iis",
    "C1: IBC da Anatel": "C1",
    "C2: moradores com Internet no domicílio (%)": "C2",
    "Quadrante (conectividade C2)": "quadrante_C2",
    "Quadrante (conectividade C1)": "quadrante_C1",
}
NOMES_COLUNAS = {
    "nome": "Município", "uf": "UF", "regiao": "Região", "porte": "Porte",
    "populacao": "População", "iis": "IIS", "saneamento": "Saneamento", "saude": "Saúde",
    "educacao": "Educação", **{i.codigo: i.codigo for i in catalogo.INDICADORES},
}


@st.cache_data
def carregar_base() -> pd.DataFrame:
    caminho = config.dir_resultados() / "tabelas" / "base_analitica.csv"
    return pd.read_csv(caminho, dtype={"codigo_municipio": str}).set_index("codigo_municipio")


def _horario(geom):
    from shapely.geometry import MultiPolygon, Polygon
    from shapely.geometry.polygon import orient

    if isinstance(geom, Polygon):
        return orient(geom, sign=-1.0)
    if isinstance(geom, MultiPolygon):
        return MultiPolygon([orient(p, sign=-1.0) for p in geom.geoms])
    return geom


@st.cache_data
def carregar_malha() -> dict:
    import geopandas as gpd

    mun = gpd.read_file(extracao.caminho_malha("municipio"))
    mun["geometry"] = mun.geometry.simplify(0.01, preserve_topology=True)
    # O Plotly (d3-geo) espera anéis externos no sentido horário, o contrário do GeoJSON;
    # sem isso, cada município é pintado "pelo avesso" e o mapa vira um retângulo.
    mun["geometry"] = mun.geometry.map(_horario)
    return json.loads(mun.rename(columns={"codarea": "codigo_municipio"}).to_json())


base = carregar_base()

st.title("Conectividade e infraestrutura social nos municípios brasileiros (2022)")
st.caption("TCC de Daniel Cansanção da Silva (UVA). Dados: IBGE (Censo 2022), DATASUS (CNES), "
           "Inep e Anatel. O IIS vai de 0 (menor) a 1 (maior infraestrutura social).")

# Seleção inicial pela URL (ex.: ?variavel=quadrante_C2&regiao=Nordeste), útil para links e capturas.
qp = st.query_params
inicial = next((i for i, v in enumerate(VARIAVEIS.values()) if v == qp.get("variavel")), 0)
regiao_inicial = [r for r in qp.get_all("regiao") if r in analise.ORDEM_REGIOES]

with st.sidebar:
    st.header("Filtros")
    escolha = st.selectbox("Variável no mapa", list(VARIAVEIS), index=inicial)
    regioes = st.multiselect("Região", analise.ORDEM_REGIOES, default=regiao_inicial,
                             placeholder="Todas")
    ufs_disp = sorted(base.loc[base["regiao"].isin(regioes or analise.ORDEM_REGIOES), "uf"].unique())
    ufs = st.multiselect("UF", ufs_disp, placeholder="Todas")
    portes = st.multiselect("Porte populacional", analise.ORDEM_PORTE, placeholder="Todos")

filtro = base
if regioes:
    filtro = filtro[filtro["regiao"].isin(regioes)]
if ufs:
    filtro = filtro[filtro["uf"].isin(ufs)]
if portes:
    filtro = filtro[filtro["porte"].isin(portes)]

col = VARIAVEIS[escolha]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Municípios no filtro", f"{len(filtro):,}".replace(",", "."))
c2.metric("Com IIS", f"{filtro['iis'].notna().sum():,}".replace(",", "."))
c3.metric("IIS mediano", f"{filtro['iis'].median():.3f}".replace(".", ","))
c4.metric("C2 mediano (%)", f"{filtro['C2'].median():.1f}".replace(".", ","))

dados = filtro.reset_index()
comum = dict(geojson=carregar_malha(), locations="codigo_municipio",
             featureidkey="properties.codigo_municipio", hover_name="nome",
             hover_data={"uf": True, "iis": ":.3f", "C1": ":.1f", "C2": ":.1f",
                         "codigo_municipio": False})
if col.startswith("quadrante"):
    fig = px.choropleth(dados, color=col, color_discrete_map=CORES_QUADRANTE,
                        category_orders={col: list(CORES_QUADRANTE)}, **comum)
else:
    escala = [[0, "#cde2fb"], [0.5, "#3987e5"], [1, "#0d366b"]]
    fig = px.choropleth(dados, color=col, color_continuous_scale=escala,
                        labels={col: {"iis": "IIS", "C1": "C1", "C2": "C2 (%)"}[col]}, **comum)
fig.update_geos(fitbounds="locations", visible=False)
fig.update_traces(marker_line_width=0)
fig.update_layout(height=620, margin=dict(l=0, r=0, t=10, b=0),
                  legend=dict(title="", orientation="h", y=-0.02))
st.plotly_chart(fig, use_container_width=True)

st.subheader("Indicadores por município")
colunas = ["nome", "uf", "regiao", "porte", "populacao", "iis", "saneamento", "saude", "educacao",
           *[i.codigo for i in catalogo.INDICADORES]]
tabela = filtro[colunas].sort_values("iis", ascending=False).rename(columns=NOMES_COLUNAS)
st.dataframe(tabela, use_container_width=True, height=380,
             column_config={"IIS": st.column_config.NumberColumn(format="%.3f")})
st.caption("C1: IBC (0 a 100). C2: % de moradores com Internet. S1, S2: % de moradores com água "
           "e esgoto por rede. H1: UBS por 10 mil hab. H2: médicos por mil hab. E1: distorção "
           "idade-série no EF (%; menor é melhor). E2: docências do EF com formação adequada (%).")
