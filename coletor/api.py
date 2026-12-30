"""Cliente da API oficial do Comex Stat (MDIC), com cópia local de cada resposta.

Documentação: https://api-comexstat.mdic.gov.br/docs
"""
import gzip
import json
from pathlib import Path

from .rede import SemResposta, busca

ENDERECO = "https://api-comexstat.mdic.gov.br"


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
        return busca(ENDERECO + caminho, _le_resposta, json.dumps(corpo).encode() if corpo else None,
                     {"Accept": "application/json", "Content-Type": "application/json"}, self.avisa)


def _le_resposta(bruto):
    resposta = json.loads(bruto)
    if not resposta.get("success"):
        raise ValueError(resposta.get("message") or "resposta sem sucesso")
    return resposta["data"]
