-- municipios
SELECT count(*) AS municipios, count(geometria) AS com_geometria FROM analitico.dim_municipio;

-- fatos_por_indicador
SELECT codigo_indicador, count(*) AS linhas, min(valor) AS minimo, max(valor) AS maximo FROM analitico.fato_indicador_municipal GROUP BY codigo_indicador ORDER BY codigo_indicador;

-- exemplo_vw_indicadores_largo
SELECT codigo_municipio, nome, uf, porte, c1, c2, s1, s2, h1, h2, e1, e2 FROM analitico.vw_indicadores_largo WHERE codigo_municipio IN ('3304557', '3300233', '3305703') ORDER BY codigo_municipio;
