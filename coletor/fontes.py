"""Endereços oficiais e download dos arquivos do Comex Stat (MDIC/Secex)."""
import http.client
import time
import urllib.error
import urllib.request
from pathlib import Path

# O MDIC mantém os mesmos arquivos nos dois endereços; se um cair, tenta o outro.
SERVIDORES = [
    "https://balanca.economia.gov.br/balanca/bd",
    "https://balanca.mdic.gov.br/balanca/bd",
]
PAGINA_OFICIAL = "https://www.gov.br/mdic/pt-br/assuntos/comercio-exterior/estatisticas/base-de-dados-bruta"
VALIDADE_DIAS = 20        # depois disso, os arquivos do ano corrente e do anterior são baixados de novo


class Indisponivel(Exception):
    """O arquivo não existe (404) ou nenhum servidor respondeu."""


def _abre(url, desde=0):
    pedido = urllib.request.Request(url, headers={"User-Agent": "painel-de-fluxos/1.0"})
    if desde:
        pedido.add_header("Range", f"bytes={desde}-")
    return urllib.request.urlopen(pedido, timeout=60)


def _baixa_de(url, destino, avisa):
    """Baixa em partes e retoma de onde parou se a conexão cair."""
    parcial = destino.with_suffix(destino.suffix + ".parcial")
    parcial.unlink(missing_ok=True)
    total, falhas = None, 0
    while True:
        tem = parcial.stat().st_size if parcial.exists() else 0
        try:
            with _abre(url, tem) as r:
                if tem and r.status != 206:      # servidor ignorou o pedido de retomada
                    parcial.unlink()
                    tem = 0
                tamanho = r.headers.get("Content-Length")
                total = tem + int(tamanho) if tamanho else None
                with open(parcial, "ab") as f:
                    while bloco := r.read(1 << 20):
                        f.write(bloco)
            if total is None or parcial.stat().st_size >= total:
                parcial.replace(destino)
                return
            raise ConnectionError("conexão encerrada antes do fim")
        except urllib.error.HTTPError as e:
            if e.code in (404, 403, 416):
                parcial.unlink(missing_ok=True)
                raise Indisponivel(f"{url}: HTTP {e.code}") from e
            erro = e
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
            erro = e
        falhas += 1
        if falhas > 5:
            raise Indisponivel(f"{url}: {erro}")
        avisa(f"  conexão caiu ({erro}); tentando de novo")
        time.sleep(2 ** falhas)


def baixa(caminho, pasta, renovar=False, avisa=print):
    """Devolve o arquivo local, baixando se preciso. caminho é relativo a SERVIDORES."""
    destino = Path(pasta) / Path(caminho).name
    if destino.exists():
        idade = (time.time() - destino.stat().st_mtime) / 86400
        if not renovar or idade < VALIDADE_DIAS:
            return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    erros = []
    for servidor in SERVIDORES:
        try:
            avisa(f"Baixando {destino.name}")
            _baixa_de(f"{servidor}/{caminho}", destino, avisa)
            return destino
        except Indisponivel as e:
            erros.append(str(e))
    if destino.exists():
        avisa(f"  sem versão nova de {destino.name}; usando a que já estava na pasta")
        return destino
    raise Indisponivel(
        f"Não consegui baixar {destino.name}.\n  " + "\n  ".join(erros)
        + f"\nVocê também pode baixar à mão em {PAGINA_OFICIAL} e salvar em {pasta}/"
    )
