"""Ativos da camada bruta: baixam as fontes oficiais e geram a camada padronizada.

Cada ativo grava os arquivos originais em ``data/bruto/<fonte>/`` e o CSV
padronizado em ``data/padronizado/`` (formato em ``data/README.md``). O escopo
geográfico vem de ``TCC_UF`` (padrão RJ; ``BR`` para o país inteiro).
"""

# Sem "from __future__ import annotations": o Dagster precisa ler a anotação de
# ``context`` como classe, não como texto.
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
from dagster import AssetExecutionContext, MaterializeResult, MetadataValue, asset

from tcc import catalogo, config
from tcc.fontes import anatel, cnes, ibge, inep, sidra
from tcc.fontes.download import baixar, baixar_ftp_lote, sha256

GRUPO = "extracao"


def _sufixo(codigo_uf: int | None) -> str:
    return f"uf{codigo_uf}" if codigo_uf else "br"


def _localidades_e_uf() -> tuple[pd.DataFrame, int | None]:
    bruto = config.dir_bruto("ibge")
    loc = ibge.ler_localidades(baixar(ibge.URL_LOCALIDADES, bruto / "localidades_municipios.json"))
    sigla = config.escopo_uf()
    codigo_uf = ibge.codigo_da_uf(loc, sigla) if sigla else None
    return loc, codigo_uf


def _caminho_sidra(tabela: int, codigo_uf: int | None) -> Path:
    return config.dir_bruto("ibge") / f"sidra_{tabela}_{_sufixo(codigo_uf)}.json"


def _caminho_cnes(grupo: str, uf: str) -> Path:
    return config.dir_bruto("cnes") / cnes.nome_arquivo(grupo, uf)


def arquivos_brutos() -> list[tuple[str, Path, str | None]]:
    """Todos os arquivos da camada bruta no escopo atual: (url, destino, página).

    A página só é informada para os arquivos que podem precisar de download
    manual (Inep e Anatel).
    """
    loc, codigo_uf = _localidades_e_uf()
    lista = [(ibge.url_populacao(codigo_uf), _caminho_sidra(ibge.TABELA_POPULACAO, codigo_uf), None)]
    lista += [(ibge.url_indicador(i, codigo_uf), _caminho_sidra(i.tabela, codigo_uf), None)
              for i in ibge.INDICADORES_CENSO]
    lista.append((ibge.url_uso_ocasional(codigo_uf),
                  _caminho_sidra(ibge.TABELA_DOMICILIOS, codigo_uf), None))
    ufs = [config.escopo_uf()] if codigo_uf else sorted(loc["uf"].unique())
    lista += [(cnes.url_arquivo(g, uf), _caminho_cnes(g, uf), None) for uf in ufs for g in ("ST", "PF")]
    lista += [(inep.url_arquivo(i), config.dir_bruto("inep") / f"{i.arquivo}.zip", inep.PAGINA)
              for i in inep.INDICADORES_INEP]
    lista.append((anatel.URL, config.dir_bruto("anatel") / anatel.ARQUIVO_ZIP, anatel.PAGINA))
    lista += [(ibge.url_malha(nivel), caminho_malha(nivel), None) for nivel in ("municipio", "UF")]
    return lista


def caminho_malha(nivel: str) -> Path:
    return config.dir_bruto("ibge") / f"malha_{nivel.lower()}_{catalogo.ANO_REFERENCIA}.json"


def baixar_tudo(paralelos: int = 4) -> pd.DataFrame:
    """Baixa os arquivos que faltam na camada bruta e devolve o inventário
    (arquivo, tamanho em bytes, url e erro, vazio quando o arquivo foi obtido)."""
    lista = arquivos_brutos()

    def um(item):
        url, destino, pagina = item
        try:
            caminho = _obter(url, destino, pagina) if pagina else baixar(url, destino)
        except (RuntimeError, FileNotFoundError) as erro:
            # registra e segue: uma nova execução só baixa o que faltou
            print(f"  falhou {Path(destino).name}: {erro}", flush=True)
            return {"arquivo": str(destino), "bytes": 0, "url": url, "erro": str(erro)}
        print(f"  ok {caminho.name} ({caminho.stat().st_size / 1e6:.1f} MB)", flush=True)
        return {"arquivo": str(caminho), "bytes": caminho.stat().st_size, "url": url, "erro": ""}

    # O FTP do DATASUS recusa conexões quando se abre uma por arquivo: os arquivos
    # ftp:// vão em sequência, numa única sessão (baixar_ftp_lote).
    ftp = [i for i in lista if i[0].startswith("ftp://")]
    outros = [i for i in lista if not i[0].startswith("ftp://")]
    with ThreadPoolExecutor(paralelos) as executor:
        linhas = list(executor.map(um, outros))
    # três sessões em paralelo, cada uma com um terço dos arquivos
    pares = [(url, destino) for url, destino, _ in ftp]
    falhas = {}
    with ThreadPoolExecutor(3) as executor:
        for parcial in executor.map(baixar_ftp_lote, [pares[i::3] for i in range(3)]):
            falhas.update(parcial)
    for url, destino, _ in ftp:
        destino = Path(destino)
        linhas.append({"arquivo": str(destino), "url": url, "erro": falhas.get(url, ""),
                       "bytes": destino.stat().st_size if destino.exists() else 0})
    return pd.DataFrame(linhas)


def _obter(url: str, destino, pagina: str):
    """Usa o arquivo já gravado ou baixa pelo link direto; se o download falhar,
    explica como obter o arquivo à mão."""
    try:
        return baixar(url, destino)
    except RuntimeError as erro:
        raise FileNotFoundError(
            f"Não foi possível baixar {url} ({erro}). Baixe o arquivo pelo navegador "
            f"(página: {pagina}) e grave-o em {destino}.") from erro


def _gravar(df: pd.DataFrame, nome: str) -> str:
    destino = config.dir_padronizado() / nome
    destino.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(destino, index=False)
    return str(destino)


@asset(group_name=GRUPO,
       description="Lista de municípios e população do Censo 2022 (IBGE) -> dim_municipio.csv")
def padronizado_dim_municipio(context: AssetExecutionContext) -> MaterializeResult:
    loc, codigo_uf = _localidades_e_uf()
    url = ibge.url_populacao(codigo_uf)
    arquivo = baixar(url, _caminho_sidra(ibge.TABELA_POPULACAO, codigo_uf))
    dim = ibge.montar_dim_municipio(sidra.ler_resultado(arquivo), loc)
    context.log.info(f"{len(dim)} municípios, população total {dim['populacao'].sum():,}")
    return MaterializeResult(metadata={
        "municipios": len(dim),
        "populacao_total": int(dim["populacao"].sum()),
        "arquivo": _gravar(dim, "dim_municipio.csv"),
        "fonte": MetadataValue.url(url),
    })


@asset(group_name=GRUPO, deps=[padronizado_dim_municipio],
       description="Censo 2022: S1 e S2 (universo) e C2 (amostra), via SIDRA -> fato_censo.csv")
def padronizado_censo(context: AssetExecutionContext) -> MaterializeResult:
    _, codigo_uf = _localidades_e_uf()
    partes, urls = [], {}
    for ind in ibge.INDICADORES_CENSO:
        url = ibge.url_indicador(ind, codigo_uf)
        arquivo = baixar(url, _caminho_sidra(ind.tabela, codigo_uf))
        partes.append(ibge.calcular_indicador(ind, sidra.ler_resultado(arquivo)))
        urls[ind.codigo] = url
    fato = pd.concat(partes, ignore_index=True)
    contagem = fato.groupby("codigo_indicador").size().to_dict()
    context.log.info(f"Municípios por indicador: {contagem}")
    return MaterializeResult(metadata={
        "municipios_por_indicador": MetadataValue.json(contagem),
        "arquivo": _gravar(fato, "fato_censo.csv"),
        "fontes": MetadataValue.json(urls),
    })


@asset(group_name=GRUPO, deps=[padronizado_dim_municipio],
       description="Inep, Indicadores Educacionais 2022: E1 e E2 -> fato_inep.csv")
def padronizado_inep(context: AssetExecutionContext) -> MaterializeResult:
    uf = config.escopo_uf()
    partes, hashes = [], {}
    for ind in inep.INDICADORES_INEP:
        destino = config.dir_bruto("inep") / f"{ind.arquivo}.zip"
        arquivo = _obter(inep.url_arquivo(ind), destino, inep.PAGINA)
        hashes[arquivo.name] = sha256(arquivo)
        partes.append(inep.calcular_indicador(ind, inep.ler_zip(arquivo), uf))
    fato = pd.concat(partes, ignore_index=True)
    contagem = fato.groupby("codigo_indicador").size().to_dict()
    context.log.info(f"Municípios por indicador: {contagem}")
    return MaterializeResult(metadata={
        "municipios_por_indicador": MetadataValue.json(contagem),
        "arquivo": _gravar(fato, "fato_inep.csv"),
        "sha256": MetadataValue.json(hashes),
    })


@asset(group_name=GRUPO, deps=[padronizado_dim_municipio],
       description="CNES, competência dez. 2022: H1 (UBS) e H2 (médicos) -> fato_cnes.csv")
def padronizado_cnes(context: AssetExecutionContext) -> MaterializeResult:
    dim = pd.read_csv(config.dir_padronizado() / "dim_municipio.csv",
                      dtype={"codigo_municipio": str})
    ubs, medicos, urls = [], [], []
    for uf in sorted(dim["uf"].unique()):
        arquivos = {}
        for grupo in ("ST", "PF"):
            url = cnes.url_arquivo(grupo, uf)
            arquivos[grupo] = baixar(url, _caminho_cnes(grupo, uf))
            urls.append(url)
        ubs.append(cnes.contar_ubs(cnes.ler_dbc(arquivos["ST"], cnes.COLUNAS_ST)))
        medicos.append(cnes.contar_medicos(cnes.ler_dbc(arquivos["PF"], cnes.COLUNAS_PF)))
        context.log.info(f"{uf}: {int(ubs[-1].sum())} UBS, {int(medicos[-1].sum())} médicos")
    fato = cnes.calcular_indicadores(pd.concat(ubs), pd.concat(medicos), dim)
    return MaterializeResult(metadata={
        "ubs": int(sum(s.sum() for s in ubs)),
        "medicos_municipio": int(sum(s.sum() for s in medicos)),
        "arquivo": _gravar(fato, "fato_cnes.csv"),
        "fontes": MetadataValue.json(urls),
    })


@asset(group_name=GRUPO, deps=[padronizado_dim_municipio],
       description="Anatel, IBC de 2022: C1 -> fato_anatel.csv")
def padronizado_anatel(context: AssetExecutionContext) -> MaterializeResult:
    destino = config.dir_bruto("anatel") / anatel.ARQUIVO_ZIP
    caminho = _obter(anatel.URL, destino, anatel.PAGINA)
    fato = anatel.calcular_c1(anatel.ler_zip(caminho), config.escopo_uf())
    context.log.info(f"IBC 2022: {len(fato)} municípios")
    return MaterializeResult(metadata={
        "municipios": len(fato),
        "arquivo": _gravar(fato, "fato_anatel.csv"),
        "sha256": sha256(caminho),
        "fonte": MetadataValue.url(anatel.URL),
    })


@asset(group_name=GRUPO, deps=[padronizado_dim_municipio],
       description="Variável auxiliar (fora do IIS): % de domicílios de uso ocasional, "
                   "Censo 2022, SIDRA 4711 -> auxiliar_uso_ocasional.csv")
def padronizado_uso_ocasional(context: AssetExecutionContext) -> MaterializeResult:
    _, codigo_uf = _localidades_e_uf()
    url = ibge.url_uso_ocasional(codigo_uf)
    arquivo = baixar(url, _caminho_sidra(ibge.TABELA_DOMICILIOS, codigo_uf))
    aux = ibge.calcular_uso_ocasional(sidra.ler_resultado(arquivo))
    context.log.info(f"Uso ocasional: {len(aux)} municípios, mediana "
                     f"{aux['pct_uso_ocasional'].median():.2f}%")
    return MaterializeResult(metadata={
        "municipios": len(aux),
        "arquivo": _gravar(aux, "auxiliar_uso_ocasional.csv"),
        "fonte": MetadataValue.url(url),
    })
