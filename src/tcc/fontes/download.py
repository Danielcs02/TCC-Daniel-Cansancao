"""Download de arquivos das fontes oficiais para a camada bruta."""

from __future__ import annotations

import ftplib
import gzip
import hashlib
import time
import urllib.parse
import urllib.request
from pathlib import Path

AGENTE = "tcc-conectividade/0.1 (pesquisa academica)"


def sha256(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def baixar(url: str, destino: Path, refazer: bool = False, tentativas: int = 3,
           espera: float = 5.0, timeout: float = 300.0) -> Path:
    """Baixa ``url`` para ``destino`` e devolve o caminho do arquivo.

    O conteúdo é gravado exatamente como recebido. Se o arquivo já existe e
    ``refazer`` é False, o download é pulado, para que a camada bruta registre o
    que foi efetivamente usado e não mude a cada execução.
    """
    destino = Path(destino)
    if destino.exists() and not refazer:
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    if url.startswith("ftp://"):
        # o FTP do DATASUS recusa conexões de forma intermitente: mais tentativas, mais espaçadas
        tentativas, espera = max(tentativas, 6), max(espera, 20.0)
    ultimo_erro: Exception | None = None
    for tentativa in range(1, tentativas + 1):
        try:
            temporario = destino.with_suffix(destino.suffix + ".parcial")
            if url.startswith("ftp://"):
                _baixar_ftp(url, temporario, timeout=min(timeout, 60.0))
            else:
                with urllib.request.urlopen(pedido, timeout=timeout) as resposta:
                    conteudo = resposta.read()
                    # compressão de transporte (o IBGE envia gzip mesmo sem pedir)
                    if resposta.headers.get("Content-Encoding", "").lower() == "gzip":
                        conteudo = gzip.decompress(conteudo)
                temporario.write_bytes(conteudo)
            temporario.replace(destino)
            return destino
        except (OSError, ftplib.Error, EOFError) as erro:  # inclui URLError, HTTPError e timeout
            ultimo_erro = erro
            if tentativa < tentativas:
                time.sleep(espera * tentativa)
    raise RuntimeError(f"Falha ao baixar {url}: {ultimo_erro}") from ultimo_erro


def _baixar_ftp(url: str, destino: Path, timeout: float = 60.0) -> None:
    """Baixa por FTP gravando em blocos; ``timeout`` vale para cada operação de rede,
    de modo que uma conexão parada falha em vez de esperar indefinidamente."""
    partes = urllib.parse.urlsplit(url)
    pasta, nome = partes.path.rsplit("/", 1)
    with ftplib.FTP(partes.hostname, timeout=timeout) as ftp:
        ftp.login()
        ftp.cwd(pasta)
        with open(destino, "wb") as f:
            ftp.retrbinary(f"RETR {nome}", f.write, blocksize=1 << 16)


def baixar_ftp_lote(itens: list[tuple[str, Path]], timeout: float = 10.0,
                    tentativas: int = 20, espera: float = 1.0, aviso=None) -> dict[str, str]:
    """Baixa vários arquivos do mesmo servidor FTP numa única sessão.

    Abrir uma conexão por arquivo faz o FTP do DATASUS recusar conexões; com uma
    sessão só, ela é refeita apenas quando cai. Arquivos já gravados são pulados.
    O servidor às vezes informa, no modo passivo, uma porta de dados que não
    responde: por isso o tempo limite é curto e as tentativas, muitas e próximas
    (cada nova tentativa recebe outra porta). Devolve {url: erro} dos que falharam.
    """
    aviso = aviso or (lambda msg: print(msg, flush=True))
    ftp = None
    falhas = {}
    try:
        for url, destino in itens:
            destino = Path(destino)
            if destino.exists():
                continue
            destino.parent.mkdir(parents=True, exist_ok=True)
            partes = urllib.parse.urlsplit(url)
            pasta, nome = partes.path.rsplit("/", 1)
            temporario = destino.with_suffix(destino.suffix + ".parcial")
            for tentativa in range(1, tentativas + 1):
                try:
                    if ftp is None:
                        ftp = ftplib.FTP(partes.hostname, timeout=timeout)
                        ftp.login()
                    ftp.cwd(pasta)
                    with open(temporario, "wb") as f:
                        ftp.retrbinary(f"RETR {nome}", f.write, blocksize=1 << 16)
                    temporario.replace(destino)
                    aviso(f"  ok {nome} ({destino.stat().st_size / 1e6:.1f} MB)")
                    break
                except (OSError, ftplib.Error, EOFError) as erro:
                    if ftp is not None:
                        try:
                            ftp.close()
                        except OSError:
                            pass
                    ftp = None
                    if tentativa == tentativas:
                        falhas[url] = str(erro)
                        aviso(f"  falhou {nome}: {erro}")
                    else:
                        time.sleep(espera * tentativa)
    finally:
        if ftp is not None:
            try:
                ftp.quit()
            except (OSError, ftplib.Error, EOFError):
                pass
    return falhas
