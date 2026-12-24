"""Cliente da API oficial do Comex Stat (MDIC), com cópia local de cada resposta.

Documentação: https://api-comexstat.mdic.gov.br/docs
"""
import gzip
import http.client
import json
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

ENDERECO = "https://api-comexstat.mdic.gov.br"
TENTATIVAS = 6


class SemResposta(Exception):
    pass


class ComexStat:
    """As respostas ficam em pasta/<data da atualização>/, então nada é baixado duas vezes."""

    def __init__(self, pasta, baixar=True, avisa=print):
        self.baixar, self.avisa = baixar, avisa
        pasta = Path(pasta)
        if baixar:
            d = self._pede("/general/dates/updated")
            self.pasta = pasta / d["updated"]
            self.pasta.mkdir(parents=True, exist_ok=True)
            (self.pasta / "atualizacao.json").write_text(json.dumps(d), "utf-8")
        else:
            prontas = sorted(p.parent for p in pasta.glob("*/atualizacao.json"))
            if not prontas:
                raise SemResposta(f"Não há dados em {pasta}/. Rode sem --sem-baixar.")
            self.pasta = prontas[-1]
            d = json.loads((self.pasta / "atualizacao.json").read_text("utf-8"))
        self.atualizado = d["updated"]
        self.ultimo = int(d["year"]), int(d["monthNumber"])

    def consulta(self, sentido, ano, m1, m2, detalhes=(), por_mes=False):
        """Linhas somadas por detalhes, de m1 a m2 de um único ano.

        Um ano por vez é de propósito: a API filtra mês e ano separadamente. Pedir de
        2025-12 a 2026-11 volta vazio, e de 2025-03 a 2026-08 volta só março a agosto
        dos dois anos, sem nenhum aviso.
        """
        nome = f"{sentido}-{ano}-{m1:02}-{m2:02}-{'+'.join(detalhes) or 'total'}{'-mensal' if por_mes else ''}.json.gz"
        arq = self.pasta / nome
        if arq.exists():
            with gzip.open(arq, "rt", encoding="utf-8") as f:
                return json.load(f)
        if not self.baixar:
            raise SemResposta(f"Falta {arq}. Rode sem --sem-baixar.")
        linhas = self._pede("/general?language=pt", {
            "flow": {"exp": "export", "imp": "import"}[sentido], "monthDetail": por_mes,
            "period": {"from": f"{ano}-{m1:02}", "to": f"{ano}-{m2:02}"},
            "filters": [], "details": list(detalhes), "metrics": ["metricFOB", "metricKG"],
        })["list"]
        parcial = arq.with_suffix(".parcial")
        with gzip.open(parcial, "wt", encoding="utf-8") as f:
            json.dump(linhas, f, ensure_ascii=False)
        parcial.replace(arq)
        return linhas

    def _pede(self, caminho, corpo=None):
        pedido = urllib.request.Request(ENDERECO + caminho, headers={
            "User-Agent": "painel-de-fluxos/1.0", "Accept": "application/json",
            "Accept-Encoding": "gzip", "Content-Type": "application/json"},
            data=json.dumps(corpo).encode() if corpo else None)
        for n in range(1, TENTATIVAS + 1):
            espera = 2 ** n
            try:
                with urllib.request.urlopen(pedido, timeout=180) as r:
                    bruto = r.read()
                    if r.headers.get("Content-Encoding") == "gzip":
                        bruto = gzip.decompress(bruto)
                resposta = json.loads(bruto)
                if resposta.get("success"):
                    return resposta["data"]
                erro = resposta.get("message") or "resposta sem sucesso"
            except urllib.error.HTTPError as e:
                if e.code not in (408, 429) and e.code < 500:
                    raise SemResposta(f"O Comex Stat recusou o pedido (HTTP {e.code}).") from e
                erro = f"HTTP {e.code}"
                if (e.headers.get("Retry-After") or "").isdigit():
                    espera = max(espera, int(e.headers["Retry-After"]))
            except (OSError, EOFError, http.client.HTTPException, zlib.error, ValueError) as e:
                erro = str(e) or type(e).__name__     # sem conexão, resposta cortada ou ilegível
            if n < TENTATIVAS:
                self.avisa(f"  {erro}; nova tentativa em {espera} s")
                time.sleep(espera)
        raise SemResposta(f"O Comex Stat não respondeu: {erro}")
