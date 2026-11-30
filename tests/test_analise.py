"""Testes das tabelas de resultados com uma base sintética de 200 municípios."""

import numpy as np
import pandas as pd
import pytest

from tcc import analise, indice, municipio


@pytest.fixture
def dim(largo) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    regioes = np.array(analise.ORDEM_REGIOES)[np.arange(len(largo)) % 5]
    return pd.DataFrame({
        "codigo_municipio": largo.index,
        "nome": [f"Município {i}" for i in range(len(largo))],
        "uf": "RJ",
        "regiao": regioes,
        "populacao": rng.integers(3_000, 2_000_000, len(largo)),
    }).assign(porte=lambda d: municipio.faixa_porte(d["populacao"]))


@pytest.fixture
def base(dim, largo) -> pd.DataFrame:
    iis = indice.calcular_iis(largo)
    quad = pd.DataFrame({f"quadrante_{c}": indice.classificar_quadrantes(largo[c], iis["iis"])
                         for c in ("C1", "C2")})
    return analise.base_analitica(dim, largo, iis, quad)


def test_base_analitica(base, largo):
    assert len(base) == len(largo)
    assert {"nome", "regiao", "porte", "C1", "E2", "saude", "iis", "quadrante_C2"} <= set(base)


def test_descritivas(base):
    d = analise.descritivas(base)
    br = d[(d.recorte == "Brasil") & (d.variavel == "iis")].iloc[0]
    assert br.n == len(base)
    assert br.media == pytest.approx(base["iis"].mean())
    assert br.minimo <= br.mediana <= br.maximo
    # 1 recorte Brasil + 5 regiões + 4 portes, cada um com todas as variáveis
    assert len(d) == 10 * len(analise.VARIAVEIS)


def test_correlacoes(base):
    c = analise.correlacoes(base)
    linha = c[(c.recorte == "Brasil") & (c.x == "iis") & (c.y == "C2")].iloc[0]
    assert linha.n == len(base)
    assert linha.rho == pytest.approx(base[["iis", "C2"]].corr("spearman").iloc[0, 1])
    assert set(map(tuple, c[["x", "y"]].drop_duplicates().to_numpy())) == set(analise.PARES_CORRELACAO)


def test_correlacao_com_poucos_casos_fica_vazia(base):
    pequeno = base.head(2).assign(regiao="Norte")
    c = analise.correlacoes(pequeno)
    assert c[c.recorte == "Norte"]["rho"].isna().all()


def test_sensibilidade_traz_pesos_pca(largo):
    s = analise.sensibilidade(largo)
    pca = s[s.cenario == "pesos_pca"].iloc[0]
    pesos = [pca[f"peso_pca_{d}"] for d in analise.SUBINDICES]
    assert sum(pesos) == pytest.approx(1)
    assert s[s.cenario != "pesos_pca"]["peso_pca_saude"].isna().all()


def test_quadrantes_somam_100(base):
    q = analise.resumo_quadrantes(base)
    soma = q.groupby(["recorte", "conectividade"])["percentual"].sum()
    assert np.allclose(soma, 100)
    br = q[(q.recorte == "Brasil") & (q.conectividade == "C1")]
    assert br["municipios"].sum() == len(base)


def test_destaques(base):
    d = analise.destaques(base)
    maiores = d[d.grupo == "10 maiores IIS"]
    assert len(maiores) == 10 and maiores["iis"].min() >= d[d.grupo == "10 menores IIS"]["iis"].max()
    alvo = d[d.grupo.str.startswith("alta conectividade (C2)")]
    assert (base.loc[alvo["codigo_municipio"], "quadrante_C2"] == analise.QUADRANTE_ALVO).all()
    assert alvo["distancia_percentis"].is_monotonic_decreasing


def test_turisticos(base):
    cods = dict(zip(base.index[:2], ["A", "B"]))
    t = analise.turisticos(base, cods)
    assert t["municipio"].tolist() == ["A", "B"]
    assert t["percentil_C1"].between(0, 100).all()
    assert t["dif_percentil_C1_C2"].iloc[0] == pytest.approx(
        t["percentil_C1"].iloc[0] - t["percentil_C2"].iloc[0])


def test_excluidos_iis(largo, dim):
    falta = largo.copy()
    falta.iloc[0, falta.columns.get_loc("H1")] = np.nan
    falta.iloc[1, falta.columns.get_loc("E1")] = np.nan
    falta.iloc[1, falta.columns.get_loc("S2")] = np.nan
    e = analise.excluidos_iis(falta, dim)
    assert e["indicadores_ausentes"].tolist() == ["H1", "S2, E1"]
    # município da dimensão sem nenhuma linha na tabela de fatos também é excluído
    e2 = analise.excluidos_iis(largo.drop(largo.index[5]), dim)
    assert e2["codigo_municipio"].tolist() == [largo.index[5]]


def test_sem_excluidos_devolve_tabela_vazia(largo, dim):
    e = analise.excluidos_iis(largo, dim)
    assert e.empty and "indicadores_ausentes" in e.columns
    assert e["indicadores_ausentes"].str.split(", ").explode().value_counts().empty


def _com_uso_ocasional(base, deslocamento_alvo=0.0):
    rng = np.random.default_rng(3)
    uso = pd.Series(rng.uniform(1, 20, len(base)), index=base.index)
    alvo = base["quadrante_C1"] == analise.QUADRANTE_ALVO
    uso[alvo] += deslocamento_alvo
    return base.assign(pct_uso_ocasional=uso)


def test_teste_uso_ocasional_detecta_diferenca(base):
    t = analise.teste_uso_ocasional(_com_uso_ocasional(base, deslocamento_alvo=30))
    mw = t[t.comparacao.str.contains(r"\(C1\)")].iloc[0]
    assert mw.p_valor < 0.001 and mw.efeito_bisserial > 0.5
    assert mw.mediana_grupo > mw.mediana_demais
    assert set(t.teste) == {"spearman", "mann_whitney_unilateral"}


def test_teste_uso_ocasional_sem_efeito(base):
    t = analise.teste_uso_ocasional(_com_uso_ocasional(base))
    mw = t[t.comparacao.str.contains(r"\(C1\)")].iloc[0]
    assert mw.p_valor > 0.05 and abs(mw.efeito_bisserial) < 0.3


def test_turisticos_inclui_uso_ocasional(base):
    b = _com_uso_ocasional(base)
    t = analise.turisticos(b, dict(zip(b.index[:1], ["A"])))
    assert "percentil_pct_uso_ocasional" in t.columns
