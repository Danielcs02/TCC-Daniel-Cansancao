"""Figuras do artigo, salvas em ``resultados/figuras`` (PNG, 300 dpi, meia página A4).

Escolhas de cor (paleta validada para daltonismo, OKLab/Machado 2009):

* mapa do IIS: uma única matiz (azul), do claro (menor) ao escuro (maior);
* mapa de quadrantes: esquema bivariado 2x2. A matiz indica a conectividade
  (azul alta, laranja baixa) e a intensidade indica a infraestrutura social
  (escuro alta, claro baixa). Os quatro tons passam a separação mínima em todos
  os pares;
* dispersões por região: um painel por região, com a região destacada e o
  restante do país em cinza, em vez de cinco cores sobrepostas.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.ticker import FuncFormatter, ScalarFormatter  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Patch  # noqa: E402

from tcc import analise, indice  # noqa: E402

DPI = 300
LARGURA = 6.3  # polegadas: 16 cm, largura útil de uma página A4

TINTA = "#0b0b0b"
TINTA_2 = "#52514e"
MUDO = "#898781"
GRADE = "#e1e0d9"
EIXO = "#c3c2b7"
DESTAQUE = "#2a78d6"
FUNDO_PONTOS = "#c3c2b7"
SEM_DADO = "#e1e0d9"

AZUIS = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
CMAP_IIS = LinearSegmentedColormap.from_list("iis", AZUIS)

CORES_QUADRANTE = {
    indice.QUADRANTES[(True, True)]: "#184f95",
    indice.QUADRANTES[(True, False)]: "#9ec5f4",
    indice.QUADRANTES[(False, True)]: "#b8461b",
    indice.QUADRANTES[(False, False)]: "#f5b899",
}

ROTULOS_CENARIO = {
    "agregacao_geometrica": "Agregação geométrica",
    "pesos_pca": "Pesos pelo PCA",
    **{f"sem_{i}": f"Sem {i}" for i in ("S1", "S2", "H1", "H2", "E1", "E2")},
}

FONTE_BASE = ("Fonte: elaborado pelo autor com dados de IBGE (Censo 2022), "
              "DATASUS (CNES), Inep e Anatel.")


def _estilo() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 8, "axes.titlesize": 9,
        "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
        "axes.edgecolor": EIXO, "axes.labelcolor": TINTA_2, "xtick.color": MUDO,
        "ytick.color": MUDO, "text.color": TINTA, "axes.spines.top": False,
        "axes.spines.right": False, "axes.grid": False, "legend.frameon": False,
        "savefig.facecolor": "white", "figure.facecolor": "white",
    })


def num(v: float, casas: int = 2) -> str:
    """Número com vírgula decimal, para os textos das figuras."""
    return f"{v:.{casas}f}".replace(".", ",")


_VIRGULA = FuncFormatter(lambda v, _: f"{v:g}".replace(".", ","))


def _finalizar(fig, titulo: str, fonte: str, destino: Path) -> Path:
    """Vírgula decimal nos eixos; título acima e fonte abaixo de tudo o que foi desenhado."""
    for ax in fig.axes:
        for eixo in (ax.xaxis, ax.yaxis):
            if isinstance(eixo.get_major_formatter(), ScalarFormatter):
                eixo.set_major_formatter(_VIRGULA)
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    caixas = [ax.get_tightbbox(r) for ax in fig.axes] + [t.get_window_extent(r) for t in fig.texts]
    x0 = min(c.x0 for c in caixas) / fig.bbox.width
    y0 = min(c.y0 for c in caixas) / fig.bbox.height
    y1 = max(c.y1 for c in caixas) / fig.bbox.height
    fig.text(x0, y1 + 0.02, titulo, ha="left", va="bottom", fontsize=10, fontweight="bold",
             color=TINTA)
    fig.text(x0, y0 - 0.02, fonte, ha="left", va="top", fontsize=6.5, color=TINTA_2)
    destino.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destino, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    return destino


def _mapa_base(ax, municipios, ufs) -> None:
    municipios.plot(ax=ax, color=SEM_DADO, linewidth=0)
    ax.set_axis_off()
    ax.set_aspect("equal")


def _contorno_ufs(ax, ufs) -> None:
    ufs.boundary.plot(ax=ax, color="white", linewidth=0.4)


def mapa_iis(base: pd.DataFrame, municipios, ufs, destino: Path) -> Path:
    """Mapa coroplético do IIS por município."""
    _estilo()
    geo = municipios.merge(base[["iis"]], left_on="codigo_municipio", right_index=True, how="left")
    fig, ax = plt.subplots(figsize=(LARGURA, 6.0))
    _mapa_base(ax, geo, ufs)
    com = geo.dropna(subset=["iis"])
    com.plot(ax=ax, column="iis", cmap=CMAP_IIS, vmin=0, vmax=1, linewidth=0)
    _contorno_ufs(ax, ufs)
    sm = plt.cm.ScalarMappable(cmap=CMAP_IIS, norm=plt.Normalize(0, 1))
    barra = fig.colorbar(sm, ax=ax, orientation="horizontal", fraction=0.035, pad=0.01, shrink=0.5)
    barra.set_label("IIS (0 = menor, 1 = maior infraestrutura social)", color=TINTA_2)
    barra.outline.set_visible(False)
    n_sem = int(geo["iis"].isna().sum())
    if n_sem:
        ax.legend(handles=[Patch(color=SEM_DADO, label=f"Fora do índice por falta de dado ({n_sem})")],
                  loc="lower left", fontsize=7)
    return _finalizar(fig, "Índice de Infraestrutura Social (IIS) por município, 2022",
                      FONTE_BASE, destino)


def mapa_quadrantes(base: pd.DataFrame, municipios, ufs, destino: Path,
                    conectividade: str = "C2") -> Path:
    """Mapa da classificação em quadrantes (medianas nacionais)."""
    _estilo()
    col = f"quadrante_{conectividade}"
    geo = municipios.merge(base[[col]], left_on="codigo_municipio", right_index=True, how="left")
    fig, ax = plt.subplots(figsize=(LARGURA, 6.0))
    _mapa_base(ax, geo, ufs)
    for q, cor in CORES_QUADRANTE.items():
        parte = geo[geo[col] == q]
        if len(parte):
            parte.plot(ax=ax, color=cor, linewidth=0)
    _contorno_ufs(ax, ufs)
    contagem = base[col].value_counts()
    nome_c = "acesso à Internet no domicílio (C2)" if conectividade == "C2" else "IBC (C1)"
    alca = [Patch(color=cor, label=f"{q[0].upper() + q[1:]} ({int(contagem.get(q, 0))})")
            for q, cor in CORES_QUADRANTE.items()]
    n_sem = int(base[col].isna().sum())
    if n_sem:
        alca.append(Patch(color=SEM_DADO, label=f"Sem classificação ({n_sem})"))
    # legenda abaixo do mapa, para não cobrir o Sul do país
    ax.legend(handles=alca, loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=2,
              fontsize=6.5, title=f"Conectividade: {nome_c}", title_fontsize=7,
              columnspacing=1.2, handlelength=1.6)
    return _finalizar(fig, "Conectividade e infraestrutura social: quadrantes pelas medianas",
                      FONTE_BASE, destino)


def dispersao_por_regiao(base: pd.DataFrame, destino: Path) -> Path:
    """IIS contra C2 (linha de cima) e contra C1 (linha de baixo), um painel por região."""
    _estilo()
    regioes = analise.ORDEM_REGIOES
    fig, eixos = plt.subplots(2, len(regioes), figsize=(LARGURA, 3.9), sharex="row", sharey=True)
    rotulos = {"C2": "C2: moradores com\nInternet (%)", "C1": "C1: IBC (0 a 100)"}
    for linha, c in enumerate(("C2", "C1")):
        dados = base.dropna(subset=["iis", c])
        for coluna, regiao in enumerate(regioes):
            ax = eixos[linha, coluna]
            outras = dados[dados["regiao"] != regiao]
            esta = dados[dados["regiao"] == regiao]
            ax.scatter(outras[c], outras["iis"], s=1.2, color=FUNDO_PONTOS, alpha=0.5,
                       linewidths=0, rasterized=True)
            ax.scatter(esta[c], esta["iis"], s=1.6, color=DESTAQUE, alpha=0.7, linewidths=0,
                       rasterized=True)
            rho = esta[[c, "iis"]].corr("spearman").iloc[0, 1] if len(esta) >= 3 else np.nan
            ax.text(0.03, 0.97, f"ρ = {num(rho)}" if pd.notna(rho) else "sem dados",
                    transform=ax.transAxes, va="top", fontsize=6.5, color=TINTA_2)
            if linha == 0:
                ax.set_title(regiao, fontsize=8, color=TINTA)
            if coluna == 0:
                ax.set_ylabel("IIS")
            ax.set_xlabel(rotulos[c] if coluna == 2 else "")
            ax.tick_params(length=2)
    fig.subplots_adjust(hspace=0.45, wspace=0.12)
    return _finalizar(
        fig, "IIS contra conectividade, por região (pontos da região em azul)",
        FONTE_BASE + " ρ: correlação de Spearman na região.", destino)


def boxplot_regioes(base: pd.DataFrame, destino: Path) -> Path:
    """Distribuição do IIS por região."""
    _estilo()
    regioes = analise.ORDEM_REGIOES
    dados = [base.loc[base["regiao"] == r, "iis"].dropna() for r in regioes]
    fig, ax = plt.subplots(figsize=(LARGURA, 3.4))
    caixa = ax.boxplot(dados, tick_labels=[f"{r}\n(n = {len(d)})" for r, d in zip(regioes, dados)],
                       widths=0.5, patch_artist=True, showfliers=True,
                       flierprops={"marker": "o", "markersize": 1.5, "markerfacecolor": MUDO,
                                   "markeredgewidth": 0, "alpha": 0.6},
                       medianprops={"color": TINTA, "linewidth": 1.2},
                       whiskerprops={"color": MUDO}, capprops={"color": MUDO},
                       boxprops={"edgecolor": DESTAQUE, "linewidth": 1})
    for patch in caixa["boxes"]:
        patch.set_facecolor("#cde2fb")
    ax.set_ylabel("IIS")
    ax.set_ylim(0, 1)
    ax.yaxis.grid(True, color=GRADE, linewidth=0.5)
    ax.set_axisbelow(True)
    return _finalizar(fig, "Distribuição do IIS por região", FONTE_BASE, destino)


def grafico_sensibilidade(sensibilidade: pd.DataFrame, destino: Path) -> Path:
    """Spearman entre a referência e cada cenário (gráfico de pontos)."""
    _estilo()
    s = sensibilidade.set_index("cenario")["spearman"].rename(index=ROTULOS_CENARIO)
    s = s.iloc[::-1]
    fig, ax = plt.subplots(figsize=(LARGURA, 3.2))
    y = np.arange(len(s))
    ax.hlines(y, s.min() - 0.02, s, color=GRADE, linewidth=1)
    ax.plot(s, y, "o", color=DESTAQUE, markersize=5)
    for yi, v in zip(y, s):
        ax.text(v + 0.003, yi, num(v, 3), va="center", fontsize=7, color=TINTA_2)
    ax.set_yticks(y, s.index)
    ax.set_xlim(s.min() - 0.02, 1.0)
    ax.set_xlabel("Correlação de Spearman com o ordenamento de referência")
    ax.xaxis.grid(True, color=GRADE, linewidth=0.5)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    return _finalizar(fig, "Análise de sensibilidade do IIS", FONTE_BASE, destino)


# --------------------------------------------------------------- arquitetura

CAMADAS = [
    ("Fontes", ["IBGE\n(SIDRA, Censo)", "DATASUS\n(CNES)", "Inep", "Anatel\n(IBC)"]),
    ("Extração", ["Camada bruta\n(originais)", "Camada\npadronizada\n(CSV)"]),
    ("Validação e\nmodelagem", ["Regras de\nqualidade\n(Pandera)", "Modelo\ndimensional",
                                "PostgreSQL\n+ PostGIS"]),
    ("Análise", ["IIS e\nsubíndices", "Sensibilidade", "Quadrantes\ne correlações"]),
    ("Saídas", ["Tabelas\n(CSV)", "Figuras\n(PNG)", "Painel\n(Streamlit)"]),
]


def diagrama_arquitetura(destino: Path) -> Path:
    """Diagrama das camadas do pipeline, orquestradas como ativos do Dagster."""
    _estilo()
    fig, ax = plt.subplots(figsize=(LARGURA, 3.4))
    ax.set_xlim(0, len(CAMADAS))
    ax.set_ylim(0, 1.05)
    ax.set_axis_off()
    for i, (titulo, itens) in enumerate(CAMADAS):
        x = i + 0.5
        ax.text(x, 1.03, titulo, ha="center", va="top", fontsize=7.5, fontweight="bold",
                color=TINTA)
        alturas = np.linspace(0.78, 0.12, len(itens)) if len(itens) > 2 else [0.62, 0.28]
        for y, item in zip(alturas, itens):
            ax.text(x, y, item, ha="center", va="center", fontsize=6.5, color=TINTA, zorder=3,
                    bbox={"boxstyle": "round,pad=0.45", "facecolor": "#cde2fb",
                          "edgecolor": DESTAQUE, "linewidth": 0.8})
    for i in range(1, len(CAMADAS)):
        ax.add_patch(FancyArrowPatch((i - 0.12, 0.45), (i + 0.12, 0.45), arrowstyle="-|>",
                                     mutation_scale=10, color=MUDO, linewidth=1.2, zorder=4))
    return _finalizar(fig, "Arquitetura do pipeline de integração",
                      "Fonte: elaborado pelo autor. Cada etapa é um ativo do Dagster, "
                      "com dependências explícitas e metadados de execução.", destino)
