"""Geração de ``resultados/execucao.md`` (registro de execução pedido na entrega final)."""

from __future__ import annotations

import platform
import subprocess
from importlib import metadata
from pathlib import Path

import pandas as pd

from tcc import config

ORDEM_ETAPAS = ["download", "padronizacao", "validacao", "carga", "indice", "analises",
                "figuras", "testes"]
NOMES_ETAPAS = {
    "download": "Download (camada bruta)", "padronizacao": "Padronização (camada padronizada)",
    "validacao": "Validação (Pandera) e modelo dimensional", "carga": "Carga no PostgreSQL",
    "indice": "Índice, sensibilidade e quadrantes", "analises": "Análises (tabelas)",
    "figuras": "Figuras", "testes": "Testes automatizados (pytest)",
}
BIBLIOTECAS = ["dagster", "pandas", "numpy", "scipy", "pandera", "sqlalchemy", "psycopg",
               "pyreaddbc", "dbfread", "openpyxl", "geopandas", "matplotlib", "streamlit", "plotly"]


def _comando(args: list[str]) -> str:
    try:
        saida = subprocess.run(args, capture_output=True, timeout=20).stdout
        return saida.decode("utf-8", "ignore").replace("\x00", "").replace("\r", "").strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def maquina() -> dict[str, str]:
    cpu = next((l.split(":", 1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines()
                if l.startswith("model name")), platform.processor())
    mem_kb = next(int(l.split()[1]) for l in Path("/proc/meminfo").read_text().splitlines()
                  if l.startswith("MemTotal"))
    so = next((l.split("=", 1)[1].strip('"') for l in Path("/etc/os-release").read_text().splitlines()
               if l.startswith("PRETTY_NAME")), platform.platform())
    wsl = _comando(["wsl.exe", "--version"]).splitlines()
    return {
        "CPU": cpu,
        "Núcleos lógicos disponíveis": str(len(__import__("os").sched_getaffinity(0))),
        "RAM disponível para o Linux": f"{mem_kb / 1024**2:.1f} GiB".replace(".", ","),
        "Sistema operacional": so,
        "Kernel": platform.release(),
        "WSL": wsl[0].split(":", 1)[1].strip() if wsl and ":" in wsl[0] else "não identificado",
        "Python": platform.python_version(),
    }


def versoes() -> dict[str, str]:
    out = {}
    for b in BIBLIOTECAS:
        try:
            out[b] = metadata.version(b)
        except metadata.PackageNotFoundError:
            out[b] = "não instalada"
    return out


def _virgula(texto: str) -> str:
    return texto.replace(".", ",")


def _fmt_tempo(seg: float) -> str:
    return _virgula(f"{seg:.1f} s" if seg < 120 else f"{seg / 60:.1f} min ({seg:.0f} s)")


def _fmt_bytes(n: float) -> str:
    return _virgula(f"{n / 1024**2:.1f} MiB")


def _tabela(linhas: list[list[str]], cabecalho: list[str]) -> str:
    out = ["| " + " | ".join(cabecalho) + " |", "|" + "---|" * len(cabecalho)]
    out += ["| " + " | ".join(str(c) for c in l) + " |" for l in linhas]
    return "\n".join(out)


def volume() -> tuple[pd.DataFrame, pd.DataFrame]:
    inv_csv = config.dir_resultados() / "execucao" / "arquivos_brutos.csv"
    if inv_csv.exists():
        inv = pd.read_csv(inv_csv)
        inv["fonte"] = inv["arquivo"].map(lambda a: Path(a).parent.name)
        brutos = inv.groupby("fonte").agg(arquivos=("arquivo", "size"), bytes=("bytes", "sum"))
    else:
        brutos = pd.DataFrame(columns=["arquivos", "bytes"])
    linhas = []
    for csv in sorted(config.dir_padronizado().glob("*.csv")):
        df = pd.read_csv(csv, dtype=str)
        linhas.append({"arquivo": csv.name, "linhas": len(df),
                       "indicadores": ", ".join(sorted(df["codigo_indicador"].unique()))
                       if "codigo_indicador" in df else ""})
    return brutos, pd.DataFrame(linhas)


def _observacoes() -> list[str]:
    """Observações escritas à mão sobre a execução (``resultados/execucao/observacoes.md``)."""
    arquivo = config.dir_resultados() / "execucao" / "observacoes.md"
    if not arquivo.exists():
        return []
    return ["## Observações sobre a execução", "", arquivo.read_text(encoding="utf-8").strip(), ""]


def execucao(tempos: list[dict], versao_pg: str | None) -> str:
    por_etapa = {t["etapa"]: t for t in tempos}
    escopo = next((t.get("escopo") for t in tempos), "BR")
    linhas_tempo, total = [], 0.0
    for e in ORDEM_ETAPAS:
        if e in por_etapa:
            seg = por_etapa[e]["segundos"]
            total += seg
            rotulo = _fmt_tempo(seg)
            if e == "download" and (config.dir_resultados() / "execucao" / "observacoes.md").exists():
                rotulo += " (última rodada; ver observações)"
            linhas_tempo.append([NOMES_ETAPAS[e], rotulo])
        else:
            linhas_tempo.append([NOMES_ETAPAS[e], "não executada"])
    linhas_tempo.append(["**Total**", f"**{_fmt_tempo(total)}**"])

    pipe = por_etapa.get("pipeline", {})
    testes = por_etapa.get("testes", {})
    brutos, padronizados = volume()
    linhas_fato = pipe.get("linhas_fato", "não disponível")

    partes = [
        "# Registro de execução",
        "",
        f"Escopo: **{'Brasil (5.570 municípios)' if escopo == 'BR' else escopo}**. "
        "Gerado por `python -m tcc.executar` (ver README). Os tempos das etapas do pipeline vêm do "
        "log de eventos do Dagster (início e fim de cada ativo); download e testes são medidos "
        "pelo executor.",
        "",
        "## Máquina e versões",
        "",
        _tabela([[k, v] for k, v in maquina().items()], ["Item", "Valor"]),
        "",
        _tabela([[k, v] for k, v in versoes().items()]
                + [["PostgreSQL", versao_pg or "não executado (banco indisponível)"]],
                ["Software", "Versão"]),
        "",
        "## Tempo por etapa",
        "",
        _tabela(linhas_tempo, ["Etapa", "Tempo"]),
        "",
        "O download depende da rede e do servidor de cada fonte; numa segunda execução os arquivos "
        "já gravados em `data/bruto` são reaproveitados e essa etapa cai para segundos.",
        "",
        f"Execução do Dagster: `{pipe.get('run_id', 'n/d')}`, "
        f"{'concluída com sucesso' if pipe.get('sucesso') else 'sem registro de sucesso'}, "
        f"{pipe.get('ativos', 'n/d')} ativos materializados. Tempo de cada ativo em "
        "`resultados/execucao/tempos_por_ativo.json`.",
        "",
        "## Volume de dados",
        "",
        _tabela([[f, int(r.arquivos), _fmt_bytes(r.bytes)] for f, r in brutos.iterrows()]
                + [["**Total**", int(brutos["arquivos"].sum()) if len(brutos) else 0,
                    f"**{_fmt_bytes(brutos['bytes'].sum() if len(brutos) else 0)}**"]],
                ["Fonte (data/bruto)", "Arquivos", "Tamanho"]),
        "",
        _tabela([[r.arquivo, r.linhas, r.indicadores] for r in padronizados.itertuples()],
                ["Camada padronizada", "Linhas", "Indicadores"]),
        "",
        f"Tabela de fatos validada (`fato_indicador_municipal`): **{linhas_fato} linhas**.",
        "",
        *_observacoes(),
        "## Testes",
        "",
        f"- `pytest`: {testes.get('resumo', 'não executado')} "
        f"(saída completa em `resultados/execucao/pytest.txt`).",
        "- CI (GitHub Actions, `.github/workflows/testes.yml`): roda em pull requests e em pushes "
        "na `main`, com as versões fixadas no `uv.lock`.",
        "",
    ]
    return "\n".join(partes)
