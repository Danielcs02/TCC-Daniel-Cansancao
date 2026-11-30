"""Testes das partes da carga e do registro de execução que não dependem de banco nem de rede."""

import json

import pandas as pd

from tcc import carga, executar, relatorio


def test_geometrias_da_malha(tmp_path):
    malha = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"codarea": "3304557"},
         "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}}]}
    arquivo = tmp_path / "malha.json"
    arquivo.write_text(json.dumps(malha))
    geo = carga.geometrias(arquivo)
    assert list(geo) == ["3304557"] and json.loads(geo["3304557"])["type"] == "Polygon"


def test_linhas_dim_municipio_sem_geometria_vira_nulo():
    dim = pd.DataFrame({"codigo_municipio": ["3304557"], "nome": ["Rio de Janeiro"], "uf": ["RJ"],
                        "regiao": ["Sudeste"], "populacao": [6211223], "porte": ["acima de 500 mil"]})
    (linha,) = carga.linhas_dim_municipio(dim)
    assert linha["geometria"] is None and linha["populacao"] == 6211223


def test_consultas_de_conferencia_cobrem_o_pedido():
    assert {"municipios", "fatos_por_indicador", "exemplo_vw_indicadores_largo"} <= set(
        carga.CONSULTAS_CONFERENCIA)
    assert "vw_indicadores_largo" in carga.CONSULTAS_CONFERENCIA["exemplo_vw_indicadores_largo"]


def test_etapa_de_cada_ativo():
    assert executar._etapa_do_ativo("padronizado_cnes") == "padronizacao"
    assert executar._etapa_do_ativo("fato_indicador_municipal") == "validacao"
    assert executar._etapa_do_ativo("iis") == "indice"
    assert executar._etapa_do_ativo("carga_postgres") == "carga"
    assert executar._etapa_do_ativo("tabelas_resultados") == "analises"
    assert executar._etapa_do_ativo("figuras_resultados") == "figuras"


def test_registro_de_execucao(tmp_path, monkeypatch):
    monkeypatch.setenv("TCC_RESULTADOS_DIR", str(tmp_path / "res"))
    monkeypatch.setenv("TCC_DATA_DIR", str(tmp_path / "dados"))
    tempos = [
        {"etapa": "download", "segundos": 300.0, "escopo": "BR"},
        {"etapa": "padronizacao", "segundos": 90.0, "escopo": "BR"},
        {"etapa": "pipeline", "segundos": 200.0, "escopo": "BR", "run_id": "abc",
         "sucesso": True, "linhas_fato": 44000, "ativos": 20},
        {"etapa": "testes", "segundos": 5.0, "escopo": "BR", "resumo": "90 passed in 5s"},
    ]
    md = relatorio.execucao(tempos, None)
    assert "Brasil (5.570 municípios)" in md
    assert "| Download (camada bruta) | 5,0 min (300 s) |" in md
    assert "| Carga no PostgreSQL | não executada |" in md
    assert "**44000 linhas**" in md and "90 passed" in md
    assert "não executado (banco indisponível)" in md
