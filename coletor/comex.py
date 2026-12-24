"""Pede os dados ao Comex Stat e soma por produto, estado, local e transporte."""
import csv
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .produtos import grupo_de
from .ufs import POR_NOME

SENTIDOS = ("exp", "imp")
ANOS_NO_SELETOR = 3      # anos fechados disponíveis no painel, além dos últimos 12 meses
ANOS_NA_SERIE = 6        # anos no gráfico mês a mês
SIMULTANEOS = 3          # pedidos ao mesmo tempo, para não sobrecarregar o servidor
TOLERANCIA = 1e-5        # diferença aceita entre a soma das linhas e o total oficial

MODAIS = [("agua", "Mar e rio"), ("ar", "Avião"), ("terra", "Estrada, trilho e duto"), ("outros", "Outros")]
VIAS = {
    "MARITIMA": "agua", "FLUVIAL": "agua", "LACUSTRE": "agua",
    "AEREA": "ar", "POSTAL": "ar", "COURIER": "ar",
    "RODOVIARIA": "terra", "FERROVIARIA": "terra", "CONDUTO/REDE DE TRANSMISSAO": "terra", "DUTOS": "terra",
    "VICINAL FRONTEIRICO": "terra",
}   # o resto (meios próprios, entrada ficta, não declarada, em mãos, por reboque) vira "outros"
URF_NAO_INFORMADA = "9999999"


def carrega_locais(arquivo=Path(__file__).with_name("locais.csv")):
    """Lista de locais e o dicionário código da Receita -> id do local."""
    with open(arquivo, encoding="utf-8", newline="") as f:
        locais = list(csv.DictReader(f, delimiter=";"))
    codigos = {}
    for loc in locais:
        loc["lat"], loc["lon"] = float(loc["lat"]), float(loc["lon"])
        for c in loc.pop("urfs").split():
            codigos[c.zfill(7)] = loc["id"]
    return locais, codigos


def blocos(ano, mes):
    """Trechos de um único ano que, somados, formam todos os períodos do seletor.

    Com dados até novembro de 2026: jan-nov/2026, dez/2025, jan-nov/2025, 2024 e 2023.
    """
    if mes == 12:
        return [(a, 1, 12) for a in range(ano, ano - ANOS_NO_SELETOR, -1)]
    return [(ano, 1, mes), (ano - 1, mes + 1, 12), (ano - 1, 1, mes)] + [(a, 1, 12) for a in range(ano - 2, ano - 1 - ANOS_NO_SELETOR, -1)]


def _soma(linhas, chave):
    s = defaultdict(lambda: [0, 0])
    for r in linhas:
        c = s[chave(r)]
        c[0] += int(r["metricFOB"])
        c[1] += int(r["metricKG"])
    return dict(s)


def coleta(api, codigos, avisa=print):
    """Faz todos os pedidos, soma e confere. Devolve o que montagem.monta() precisa."""
    ano, mes = api.ultimo
    blocs = blocos(ano, mes)
    anos = range(ano - ANOS_NA_SERIE + 1, ano + 1)
    sem_local = defaultdict(int)

    def modal(r):
        return VIAS.get(r["via"], "outros")

    def local(r):
        codigo = r["urf"][:7]
        achado = codigos.get(codigo)
        if achado is None and codigo != URF_NAO_INFORMADA:
            sem_local[r["urf"]] += int(r["metricFOB"])
        return achado or "nd"

    # tipo -> (detalhes pedidos, por mês?, chave da soma)
    cortes = {
        "fluxos": (("heading", "state", "urf", "via"), False,
                   lambda r: (grupo_de(r["headingCode"]), POR_NOME.get(r["state"], "ND"), local(r), modal(r))),
        "paises": (("heading", "via", "country"), False, lambda r: (grupo_de(r["headingCode"]), modal(r), r["country"])),
        "mensal": (("heading", "via"), True, lambda r: (int(r["monthNumber"]), grupo_de(r["headingCode"]), modal(r))),
        "oficial": ((), True, lambda r: int(r["monthNumber"])),
    }
    tarefas = [(t, s, b) for t in ("fluxos", "paises") for s in SENTIDOS for b in blocs]
    tarefas += [(t, s, (a, 1, mes if a == ano else 12)) for t in ("mensal", "oficial") for s in SENTIDOS for a in anos]
    feito = 0

    def faz(tarefa):
        nonlocal feito
        tipo, s, (a, m1, m2) = tarefa
        detalhes, por_mes, chave = cortes[tipo]
        linhas = api.consulta(s, a, m1, m2, detalhes, por_mes)
        soma = _soma(linhas, chave)
        feito += 1
        avisa(f"  {feito:>2}/{len(tarefas)}  {tipo:<8} {'exportação' if s == 'exp' else 'importação'} {a} ({m1} a {m2}): {len(linhas):>7,} linhas")
        return tarefa, soma

    with ThreadPoolExecutor(SIMULTANEOS) as ex:
        res = dict(ex.map(faz, tarefas))

    # Cada corte precisa somar o mesmo que o total que o Comex Stat informa para aqueles meses.
    erros = []
    for (tipo, s, (a, m1, m2)), soma in res.items():
        if tipo == "oficial":
            continue
        oficial = res["oficial", s, (a, 1, mes if a == ano else 12)]
        for i, medida in enumerate(("US$", "kg")):
            certo, veio = sum(oficial[m][i] for m in range(m1, m2 + 1) if m in oficial), sum(x[i] for x in soma.values())
            if abs(certo - veio) > TOLERANCIA * max(certo, 1):
                erros.append(f"{tipo} {s} {a} ({m1} a {m2}): somei {veio:,} {medida}, o oficial é {certo:,}")
    if erros:
        raise ValueError("Os totais não batem com os do Comex Stat:\n  " + "\n  ".join(erros))

    return {
        "ultimo": (ano, mes), "anos": list(anos), "sem_local": dict(sem_local), "conferidos": len(tarefas) - 2 * len(anos),
        "fluxos": {(s, b): v for (t, s, b), v in res.items() if t == "fluxos"},
        "paises": {(s, b): v for (t, s, b), v in res.items() if t == "paises"},
        "mensal": {s: {(b[0] * 12 + m - 1, g, mo): v for (t, s2, b), soma in res.items() if t == "mensal" and s2 == s
                       for (m, g, mo), v in soma.items()} for s in SENTIDOS},
    }
