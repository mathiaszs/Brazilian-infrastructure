"""Pedidos pela internet, com novas tentativas quando o servidor falha."""
import gzip
import http.client
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from urllib.parse import urlsplit

TENTATIVAS = 6


class SemResposta(Exception):
    """O servidor não respondeu, recusou o pedido ou mandou algo que o programa não entende."""

    def __init__(self, texto, codigo=None):
        super().__init__(texto)
        self.codigo = codigo


def busca(url, le, corpo=None, cabecalhos=None, avisa=print):
    """Baixa url e devolve le(bytes). Tenta de novo se a conexão cair ou a resposta vier estragada."""
    pedido = urllib.request.Request(url, data=corpo, headers={
        "User-Agent": "painel-de-fluxos/1.0", "Accept-Encoding": "gzip", **(cabecalhos or {})})
    servidor = urlsplit(url).hostname
    for n in range(1, TENTATIVAS + 1):
        espera = 2 ** n
        try:
            with urllib.request.urlopen(pedido, timeout=180) as r:
                bruto = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    bruto = gzip.decompress(bruto)
            return le(bruto)
        except urllib.error.HTTPError as e:
            if e.code not in (408, 429) and e.code < 500:
                raise SemResposta(f"{servidor} recusou o pedido (HTTP {e.code}).", e.code) from e
            erro = f"HTTP {e.code}"
            if (e.headers.get("Retry-After") or "").isdigit():
                espera = max(espera, int(e.headers["Retry-After"]))
        except (OSError, EOFError, http.client.HTTPException, zlib.error, zipfile.BadZipFile, ValueError) as e:
            erro = str(e) or type(e).__name__     # sem conexão, resposta cortada ou ilegível
        if n < TENTATIVAS:
            avisa(f"  {erro}; nova tentativa em {espera} s")
            time.sleep(espera)
    raise SemResposta(f"{servidor} não respondeu: {erro}")
