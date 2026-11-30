"""Carga das dimensões e da tabela de fatos no PostgreSQL (esquema ``analitico``).

O esquema é criado por ``sql/001_schema.sql`` na primeira subida do contêiner.
A carga é idempotente: apaga e reinsere tudo numa única transação, de modo que
o banco nunca fica com uma carga parcial.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd

CONSULTAS_CONFERENCIA = {
    "municipios": "SELECT count(*) AS municipios, count(geometria) AS com_geometria "
                  "FROM analitico.dim_municipio",
    "fatos_por_indicador": "SELECT codigo_indicador, count(*) AS linhas, min(valor) AS minimo, "
                           "max(valor) AS maximo FROM analitico.fato_indicador_municipal "
                           "GROUP BY codigo_indicador ORDER BY codigo_indicador",
    "exemplo_vw_indicadores_largo": "SELECT codigo_municipio, nome, uf, porte, c1, c2, s1, s2, "
                                    "h1, h2, e1, e2 FROM analitico.vw_indicadores_largo "
                                    "WHERE codigo_municipio IN ('3304557', '3300233', '3305703') "
                                    "ORDER BY codigo_municipio",
}


def url_banco() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL não definida (copie .env.example para .env).")
    return url


def geometrias(malha_geojson: Path) -> dict[str, str]:
    """GeoJSON de cada município (texto), a partir da malha do IBGE."""
    dados = json.loads(Path(malha_geojson).read_text(encoding="utf-8"))
    return {f["properties"]["codarea"]: json.dumps(f["geometry"]) for f in dados["features"]}


def linhas_dim_municipio(dim: pd.DataFrame, geo: dict[str, str] | None = None) -> list[dict]:
    geo = geo or {}
    return [{"codigo_municipio": r.codigo_municipio, "nome": r.nome, "uf": r.uf,
             "regiao": r.regiao, "populacao": int(r.populacao), "porte": r.porte,
             "geometria": geo.get(r.codigo_municipio)} for r in dim.itertuples()]


def carregar(engine, dim_municipio: pd.DataFrame, dim_indicador: pd.DataFrame,
             fato: pd.DataFrame, geo: dict[str, str] | None = None) -> dict[str, int]:
    from sqlalchemy import text

    municipios = linhas_dim_municipio(dim_municipio, geo)
    indicadores = dim_indicador[["codigo", "nome", "dimensao", "fonte", "referencia", "unidade",
                                 "sentido", "no_iis"]].to_dict("records")
    fatos = fato[["codigo_municipio", "codigo_indicador", "ano_referencia", "valor"]].to_dict("records")
    with engine.begin() as con:
        con.execute(text("TRUNCATE analitico.fato_indicador_municipal, analitico.dim_municipio, "
                         "analitico.dim_indicador"))
        con.execute(text(
            "INSERT INTO analitico.dim_municipio (codigo_municipio, nome, uf, regiao, populacao, "
            "porte, geometria) VALUES (:codigo_municipio, :nome, :uf, :regiao, :populacao, :porte, "
            "ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(:geometria), 4674)))"), municipios)
        con.execute(text(
            "INSERT INTO analitico.dim_indicador VALUES (:codigo, :nome, :dimensao, :fonte, "
            ":referencia, :unidade, :sentido, :no_iis)"), indicadores)
        con.execute(text(
            "INSERT INTO analitico.fato_indicador_municipal (codigo_municipio, codigo_indicador, "
            "ano_referencia, valor) VALUES (:codigo_municipio, :codigo_indicador, "
            ":ano_referencia, :valor)"), fatos)
    return {"dim_municipio": len(municipios), "dim_indicador": len(indicadores),
            "fato_indicador_municipal": len(fatos)}


def conferir(engine, destino: Path) -> dict[str, pd.DataFrame]:
    """Roda as consultas de conferência e grava consultas e resultados em ``destino``."""
    from sqlalchemy import text

    destino.mkdir(parents=True, exist_ok=True)
    resultados = {}
    with engine.connect() as con:
        for nome, sql in CONSULTAS_CONFERENCIA.items():
            resultados[nome] = pd.read_sql(text(sql), con)
            resultados[nome].to_csv(destino / f"{nome}.csv", index=False)
    (destino / "consultas.sql").write_text(
        "\n\n".join(f"-- {nome}\n{sql};" for nome, sql in CONSULTAS_CONFERENCIA.items()) + "\n",
        encoding="utf-8")
    return resultados
