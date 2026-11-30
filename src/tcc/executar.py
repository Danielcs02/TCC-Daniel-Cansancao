"""Execução completa do pipeline com registro de tempos.

Uso (na raiz do repositório)::

    TCC_UF=BR uv run python -m tcc.executar                     # todas as etapas
    TCC_UF=BR uv run python -m tcc.executar pipeline relatorio  # só algumas

Etapas, na ordem: ``download`` (camada bruta), ``pipeline`` (uma execução do
Dagster com todos os ativos; o tempo de cada ativo vem do log de eventos do
próprio Dagster e é agrupado em padronização, validação, carga, índice,
análises e figuras), ``testes`` (pytest) e ``relatorio`` (gera
``resultados/execucao.md``). A carga no PostgreSQL só entra se o banco
responder; caso contrário, fica registrada como não executada.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from tcc import config


def dir_execucao() -> Path:
    return config.dir_resultados() / "execucao"


def _carregar_env(caminho: Path = Path(".env")) -> None:
    """Lê variáveis simples ``CHAVE=valor`` do .env, sem sobrescrever o ambiente."""
    if not caminho.exists():
        return
    for linha in caminho.read_text().splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#") and "=" in linha:
            chave, valor = linha.split("=", 1)
            os.environ.setdefault(chave.strip(), valor.strip())


def _ler_tempos() -> list[dict]:
    arquivo = dir_execucao() / "tempos.json"
    return json.loads(arquivo.read_text()) if arquivo.exists() else []


def _registrar(etapa: str, segundos: float, detalhes: dict) -> None:
    dir_execucao().mkdir(parents=True, exist_ok=True)
    registros = [r for r in _ler_tempos() if r["etapa"] != etapa]  # guarda só a última execução
    registros.append({"etapa": etapa, "segundos": round(segundos, 1),
                      "escopo": config.escopo_uf() or "BR",
                      "registrado_em": datetime.now().isoformat(timespec="seconds"), **detalhes})
    (dir_execucao() / "tempos.json").write_text(json.dumps(registros, ensure_ascii=False, indent=1))


# ------------------------------------------------------------------ etapas

def etapa_download() -> dict:
    from tcc import extracao

    inventario = extracao.baixar_tudo()
    dir_execucao().mkdir(parents=True, exist_ok=True)
    inventario.to_csv(dir_execucao() / "arquivos_brutos.csv", index=False)
    falhas = inventario[inventario["erro"] != ""]
    for linha in falhas.itertuples():
        print(f"  falhou: {linha.url}: {linha.erro}", flush=True)
    return {"arquivos": len(inventario), "bytes": int(inventario["bytes"].sum()),
            "falhas": len(falhas)}


def banco_disponivel() -> str | None:
    """Versão do PostgreSQL se o banco responder; None caso contrário."""
    _carregar_env()
    try:
        from sqlalchemy import create_engine, text

        from tcc import carga

        with create_engine(carga.url_banco(), connect_args={"connect_timeout": 5}).connect() as con:
            return con.execute(text("SELECT version()")).scalar()
    except Exception:  # noqa: BLE001 - qualquer falha significa "banco indisponível"
        return None


ETAPA_POR_ATIVO = {
    "dim_indicador": "validacao", "dim_municipio": "validacao",
    "fato_indicador_municipal": "validacao", "completude": "validacao",
    "indicadores_largo": "indice", "iis": "indice", "sensibilidade": "indice",
    "quadrantes": "indice", "carga_postgres": "carga", "figuras_resultados": "figuras",
}


def _etapa_do_ativo(chave: str) -> str:
    if chave.startswith("padronizado_"):
        return "padronizacao"
    return ETAPA_POR_ATIVO.get(chave, "analises")


def etapa_pipeline() -> dict:
    from dagster import AssetSelection, DagsterEventType, DagsterInstance, materialize

    from tcc import definitions

    versao_pg = banco_disponivel()
    selecao = AssetSelection.all()
    if versao_pg is None:
        selecao = selecao - AssetSelection.groups("banco")
        print("Banco indisponível: carga no PostgreSQL não executada.", flush=True)
    instancia = DagsterInstance.ephemeral()
    resultado = materialize(definitions.ATIVOS, selection=selecao, instance=instancia)

    inicio, fim = {}, {}
    for evento in instancia.all_logs(resultado.run_id):
        de = evento.dagster_event
        if de is None or de.step_key is None:
            continue
        if de.event_type == DagsterEventType.STEP_START:
            inicio[de.step_key] = evento.timestamp
        elif de.event_type == DagsterEventType.STEP_SUCCESS:
            fim[de.step_key] = evento.timestamp
    por_ativo = {k: round(fim[k] - inicio[k], 1) for k in fim if k in inicio}
    por_etapa: dict[str, float] = {}
    for ativo, seg in por_ativo.items():
        etapa = _etapa_do_ativo(ativo)
        por_etapa[etapa] = round(por_etapa.get(etapa, 0) + seg, 1)
    for etapa, seg in por_etapa.items():
        _registrar(etapa, seg, {"origem": "log de eventos do Dagster"})
    (dir_execucao() / "tempos_por_ativo.json").write_text(json.dumps(por_ativo, indent=1))

    fato = resultado.output_for_node("fato_indicador_municipal")
    return {"run_id": resultado.run_id, "sucesso": resultado.success,
            "postgres": versao_pg or "não executado (banco indisponível)",
            "linhas_fato": len(fato), "ativos": len(por_ativo)}


def etapa_testes() -> dict:
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                          capture_output=True, text=True)
    resumo = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr[-300:]
    dir_execucao().mkdir(parents=True, exist_ok=True)
    (dir_execucao() / "pytest.txt").write_text(proc.stdout + proc.stderr)
    return {"resumo": resumo, "codigo_saida": proc.returncode}


def etapa_relatorio() -> dict:
    from tcc import relatorio

    destino = config.dir_resultados() / "execucao.md"
    destino.write_text(relatorio.execucao(_ler_tempos(), banco_disponivel()), encoding="utf-8")
    return {"arquivo": str(destino)}


ETAPAS = {
    "download": etapa_download,
    "pipeline": etapa_pipeline,
    "testes": etapa_testes,
    "relatorio": etapa_relatorio,
}


def main(argv: list[str]) -> None:
    escolhidas = argv or list(ETAPAS)
    desconhecidas = set(escolhidas) - set(ETAPAS)
    if desconhecidas:
        raise SystemExit(f"Etapas desconhecidas: {sorted(desconhecidas)}; opções: {list(ETAPAS)}")
    for nome in escolhidas:
        print(f"[{datetime.now():%H:%M:%S}] etapa {nome}...", flush=True)
        inicio = time.perf_counter()
        detalhes = ETAPAS[nome]() or {}
        duracao = time.perf_counter() - inicio
        if nome != "relatorio":
            _registrar(nome, duracao, detalhes)
        print(f"[{datetime.now():%H:%M:%S}] etapa {nome}: {duracao:.1f} s {detalhes}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
