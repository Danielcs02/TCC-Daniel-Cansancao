"""Análises do artigo (seção de resultados): tabelas salvas em ``resultados/tabelas``.

Todas as funções partem da *base analítica*: uma linha por município com
identificação (nome, UF, região, porte), os oito indicadores, os subíndices, o
IIS e a classificação em quadrantes. Os recortes são Brasil, região e faixa de
porte populacional.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu, spearmanr

from tcc import catalogo, indice, municipio

SUBINDICES = list(catalogo.DIMENSOES_IIS)
INDICADORES = [i.codigo for i in catalogo.INDICADORES]
VARIAVEIS = [*INDICADORES, *SUBINDICES, "iis"]
CONECTIVIDADE = ("C1", "C2")

ORDEM_REGIOES = ["Norte", "Nordeste", "Sudeste", "Sul", "Centro-Oeste"]
ORDEM_PORTE = [rotulo for _, _, rotulo in municipio.FAIXAS_PORTE]

QUADRANTE_ALVO = indice.QUADRANTES[(True, False)]  # alta conectividade, baixa infraestrutura

# Municípios turísticos citados na hipótese de população flutuante.
TURISTICOS = {"3300233": "Armação dos Búzios (RJ)", "4323804": "Xangri-lá (RS)"}


def base_analitica(dim_municipio: pd.DataFrame, largo: pd.DataFrame,
                   iis: pd.DataFrame, quadrantes: pd.DataFrame,
                   auxiliar: pd.DataFrame | None = None) -> pd.DataFrame:
    """Junta identificação, indicadores, subíndices, IIS e quadrantes por município.

    ``auxiliar`` (opcional) traz variáveis fora do IIS, como ``pct_uso_ocasional``.
    """
    base = dim_municipio.set_index("codigo_municipio")[
        ["nome", "uf", "regiao", "porte", "populacao"]]
    base = base.join(largo.reindex(columns=INDICADORES)).join(iis).join(quadrantes)
    if auxiliar is not None:
        base = base.join(auxiliar.set_index("codigo_municipio"))
    base.index.name = "codigo_municipio"
    return base


def _recortes(base: pd.DataFrame) -> Iterable[tuple[str, str, pd.DataFrame]]:
    yield "Brasil", "Brasil", base
    for regiao in ORDEM_REGIOES:
        yield "regiao", regiao, base[base["regiao"] == regiao]
    for porte in ORDEM_PORTE:
        yield "porte", porte, base[base["porte"] == porte]


def descritivas(base: pd.DataFrame) -> pd.DataFrame:
    """Média, mediana, desvio-padrão, mínimo e máximo por variável e recorte.

    Usa todos os municípios com valor em cada variável (o IIS e os subíndices
    só existem para quem tem os seis indicadores).
    """
    linhas = []
    for tipo, recorte, df in _recortes(base):
        for v in VARIAVEIS:
            s = df[v].dropna()
            linhas.append({
                "recorte_tipo": tipo, "recorte": recorte, "variavel": v, "n": len(s),
                "media": s.mean(), "mediana": s.median(), "desvio_padrao": s.std(),
                "minimo": s.min(), "maximo": s.max(),
            })
    return pd.DataFrame(linhas)


PARES_CORRELACAO = [
    ("iis", "C1"), ("iis", "C2"),
    *[(s, c) for s in SUBINDICES for c in CONECTIVIDADE],
    ("C1", "C2"),
]


def correlacoes(base: pd.DataFrame) -> pd.DataFrame:
    """Spearman (rho, p-valor, n) para cada par e recorte, com casos completos do par."""
    linhas = []
    for tipo, recorte, df in _recortes(base):
        for x, y in PARES_CORRELACAO:
            par = df[[x, y]].dropna()
            if len(par) >= 3:
                r = spearmanr(par[x], par[y])
                rho, p = float(r.statistic), float(r.pvalue)
            else:
                rho = p = np.nan
            linhas.append({"recorte_tipo": tipo, "recorte": recorte, "x": x, "y": y,
                           "rho": rho, "p_valor": p, "n": len(par)})
    return pd.DataFrame(linhas)


def sensibilidade(completos: pd.DataFrame) -> pd.DataFrame:
    """Cenários da análise de sensibilidade, com os pesos do PCA na linha do cenário."""
    tabela = indice.analise_sensibilidade(completos).reset_index()
    sub = indice.subindices(indice.normalizar(completos))
    pesos = indice.pesos_pca(sub)
    for dim, peso in pesos.items():
        tabela[f"peso_pca_{dim}"] = np.where(tabela["cenario"] == "pesos_pca", peso, np.nan)
    return tabela


def resumo_quadrantes(base: pd.DataFrame) -> pd.DataFrame:
    """Contagem e percentual por quadrante, com a classificação nacional (medianas do país)."""
    linhas = []
    for tipo, recorte, df in _recortes(base):
        for c in CONECTIVIDADE:
            col = df[f"quadrante_{c}"].dropna()
            for q in indice.QUADRANTES.values():
                n = int((col == q).sum())
                linhas.append({"recorte_tipo": tipo, "recorte": recorte, "conectividade": c,
                               "quadrante": q, "municipios": n,
                               "percentual": 100 * n / len(col) if len(col) else np.nan})
    return pd.DataFrame(linhas)


def _percentil(s: pd.Series) -> pd.Series:
    """Posição percentual (0 a 100) entre os municípios com valor."""
    return s.rank(pct=True) * 100


def destaques(base: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Os n primeiros e últimos no IIS e, para C1 e C2, os n municípios do quadrante
    "alta conectividade, baixa infraestrutura social" mais distantes das medianas.

    A distância é medida em percentis (0 a 100), para pôr conectividade e IIS na
    mesma escala: distância euclidiana do ponto (50, 50).
    """
    colunas = ["nome", "uf", "regiao", "porte", "populacao", "C1", "C2", "iis"]
    com_iis = base.dropna(subset=["iis"])
    partes = [
        com_iis.nlargest(n, "iis")[colunas].assign(grupo="10 maiores IIS"),
        com_iis.nsmallest(n, "iis")[colunas].assign(grupo="10 menores IIS"),
    ]
    pct_iis = _percentil(com_iis["iis"])
    for c in CONECTIVIDADE:
        pct_c = _percentil(com_iis[c].dropna())
        alvo = com_iis[com_iis[f"quadrante_{c}"] == QUADRANTE_ALVO].index
        dist = np.hypot(pct_c.reindex(alvo) - 50, pct_iis.reindex(alvo) - 50)
        top = dist.nlargest(n).index
        partes.append(com_iis.loc[top, colunas].assign(
            grupo=f"alta conectividade ({c}), baixa infraestrutura: maior distância",
            distancia_percentis=dist.loc[top],
            percentil_conectividade=pct_c.reindex(top), percentil_iis=pct_iis.reindex(top)))
    return pd.concat(partes).reset_index()


def turisticos(base: pd.DataFrame, codigos: dict[str, str] | None = None) -> pd.DataFrame:
    """C1, C2 e IIS dos municípios turísticos, com o percentil nacional de cada um."""
    codigos = codigos or TURISTICOS
    variaveis = [v for v in ("C1", "C2", "iis", "pct_uso_ocasional") if v in base]
    pct = {v: _percentil(base[v].dropna()) for v in variaveis}
    linhas = []
    for cod, rotulo in codigos.items():
        linha = {"codigo_municipio": cod, "municipio": rotulo,
                 "populacao": base.at[cod, "populacao"]}
        for v in variaveis:
            linha[v] = base.at[cod, v]
            linha[f"percentil_{v}"] = pct[v].get(cod, np.nan)
        linha["dif_percentil_C1_C2"] = linha["percentil_C1"] - linha["percentil_C2"]
        linhas.append(linha)
    return pd.DataFrame(linhas)


def excluidos_iis(largo: pd.DataFrame, dim_municipio: pd.DataFrame) -> pd.DataFrame:
    """Municípios fora do IIS e os indicadores que faltaram a cada um."""
    codigos = [i.codigo for i in catalogo.indicadores_do_iis()]
    todos = largo.reindex(dim_municipio["codigo_municipio"].astype(str)).reindex(columns=codigos)
    falta = todos.isna()
    excl = falta.any(axis=1)
    out = dim_municipio.set_index("codigo_municipio").loc[excl[excl].index,
                                                         ["nome", "uf", "regiao", "populacao"]]
    out["indicadores_ausentes"] = pd.Series(
        [", ".join(c for c in codigos if linha[c]) for _, linha in falta[excl].iterrows()],
        index=out.index, dtype="string")
    return out.reset_index()


def teste_uso_ocasional(base: pd.DataFrame) -> pd.DataFrame:
    """Testa a hipótese de que o IBC (C1) fica alto em relação ao acesso efetivo (C2)
    nos municípios com muita população flutuante, medida pela proporção de domicílios
    de uso ocasional (Censo 2022, tabela 4711).

    1. Spearman entre ``pct_uso_ocasional`` e a diferença de percentis C1 - C2
       (positiva quando o município fica mais bem colocado no IBC que no acesso
       domiciliar). Como contexto, também contra cada percentil isolado.
    2. Para C1 e para C2: a proporção de uso ocasional no quadrante "alta
       conectividade, baixa infraestrutura social" comparada com os outros três
       quadrantes juntos, por Mann-Whitney unilateral (hipótese: maior no quadrante)
       e correlação bisserial de postos como tamanho de efeito (-1 a 1).
    """
    d = base.dropna(subset=["pct_uso_ocasional", "C1", "C2"])
    p1, p2 = _percentil(d["C1"]), _percentil(d["C2"])
    linhas = []
    for rotulo, y in [("diferenca_percentis_C1_C2", p1 - p2), ("percentil_C1", p1),
                      ("percentil_C2", p2)]:
        r = spearmanr(d["pct_uso_ocasional"], y)
        linhas.append({"teste": "spearman", "comparacao": f"pct_uso_ocasional x {rotulo}",
                       "n": len(d), "estatistica": float(r.statistic),
                       "p_valor": float(r.pvalue)})
    for c in CONECTIVIDADE:
        q = base.dropna(subset=["pct_uso_ocasional", f"quadrante_{c}"])
        no_alvo = q[f"quadrante_{c}"] == QUADRANTE_ALVO
        a, b = q.loc[no_alvo, "pct_uso_ocasional"], q.loc[~no_alvo, "pct_uso_ocasional"]
        if len(a) == 0 or len(b) == 0:
            continue
        mw = mannwhitneyu(a, b, alternative="greater")
        linhas.append({
            "teste": "mann_whitney_unilateral",
            "comparacao": f"pct_uso_ocasional: quadrante alvo ({c}) x demais",
            "n": len(q), "estatistica": float(mw.statistic), "p_valor": float(mw.pvalue),
            "n_grupo": len(a), "n_demais": len(b),
            "mediana_grupo": float(a.median()), "mediana_demais": float(b.median()),
            "media_grupo": float(a.mean()), "media_demais": float(b.mean()),
            "efeito_bisserial": float(2 * mw.statistic / (len(a) * len(b)) - 1),
        })
    return pd.DataFrame(linhas)
