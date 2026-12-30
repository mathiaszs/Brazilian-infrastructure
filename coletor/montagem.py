"""Transforma as somas do Comex Stat no arquivo que o painel lê (painel/dados.js).

Formato de window.DADOS (listas achatadas, para o arquivo ficar pequeno):
  dados[periodo][sentido].fluxos  [produto, uf, local, modal, valor em mil US$, kg, ...]
  dados[periodo][sentido].totais  [produto, modal, valor em US$, kg, ...]   exatos
  dados[periodo][sentido].antes   igual a totais, para o período de comparação
  dados[periodo][sentido].paises  [produto ou -1, modal ou -1, país, valor em mil US$, ...]
  mensal[sentido]                 [[produto, modal, [valor em mil US$ de cada mês]], ...]
  roubos[periodo]                 {faixa, total: [casos, variação], uf: {SP: [casos, variação, meses sem dado]}}
Produto, uf, local, modal e país são posições nas listas do próprio arquivo.
"""
import json
from collections import Counter, defaultdict
from pathlib import Path

from .comex import ANOS_NO_SELETOR, MODAIS, SENTIDOS
from .produtos import GRUPOS, ORDEM, SEM_PESO
from .ufs import SIGLAS

MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()
TOP_PAISES = 8
PISO_FLUXO = 100_000     # US$ no período; fluxos menores são somados em "não identificado"
_MODAL = {m: i for i, (m, _) in enumerate(MODAIS)}
_GRUPO = {g: i for i, g in enumerate(ORDEM)}


def rotulo_mes(n):
    """Um mês é guardado como o inteiro ano*12 + (mês-1)."""
    return f"{MESES[n % 12]}/{n // 12}"


def periodos(ano, mes):
    """Períodos do seletor, cada um com os blocos que o formam e o intervalo de comparação."""
    def cheio(a):
        return {"id": str(a), "nome": str(a), "ini": a * 12, "fim": a * 12 + 11, "antes": f"a {a - 1}"}
    if mes == 12:
        lista = [{**cheio(a), "blocos": [(a, 1, 12)]} for a in range(ano, ano - ANOS_NO_SELETOR, -1)]
    else:
        fim = ano * 12 + mes - 1
        lista = [{"id": "12m", "nome": "Últimos 12 meses", "ini": fim - 11, "fim": fim, "antes": "aos 12 meses anteriores",
                  "blocos": [(ano, 1, mes), (ano - 1, mes + 1, 12)]},
                 {**cheio(ano - 1), "blocos": [(ano - 1, 1, mes), (ano - 1, mes + 1, 12)]}]
        lista += [{**cheio(a), "blocos": [(a, 1, 12)]} for a in range(ano - 2, ano - 1 - ANOS_NO_SELETOR, -1)]
    return lista


def arredonda(n, digitos=4):
    """Mantém 4 algarismos significativos: o arquivo encolhe e o painel mostra no máximo 3."""
    if n < 10 ** digitos:
        return n
    k = 10 ** (len(str(n)) - digitos)
    return (n + k // 2) // k * k


def _acumula(pares):
    s = defaultdict(lambda: [0, 0])
    for c, (v, kg) in pares:
        s[c][0] += v
        s[c][1] += kg
    return s


def _fluxos(somas, n_uf, n_local):
    """Junta os blocos do período; o que fica abaixo do piso perde só o lugar, não o valor."""
    nd = (n_uf["ND"], n_local["nd"])
    juntos = _acumula(((_GRUPO[g], n_uf[u], n_local[l], _MODAL[m]), x) for soma in somas for (g, u, l, m), x in soma.items())
    linhas = _acumula(((c if x[0] >= PISO_FLUXO else (c[0], *nd, c[3])), x) for c, x in juntos.items())
    return [n for c, (v, kg) in sorted(linhas.items()) if v >= 500 for n in (*c, arredonda(round(v / 1000)), arredonda(kg))]


def _paises(somas, lista, posicao):
    """Maiores países de cada recorte, incluindo os recortes "todos os produtos" e "todos os modais" (-1)."""
    por = defaultdict(lambda: defaultdict(int))
    for soma in somas:
        for (g, m, pais), (v, _) in soma.items():
            for ig in (_GRUPO[g], -1):
                for im in (_MODAL[m], -1):
                    por[ig, im][pais] += v
    saida = []
    for (ig, im), paises in sorted(por.items()):
        for pais, v in sorted(paises.items(), key=lambda x: (-x[1], x[0]))[:TOP_PAISES]:
            if v >= 1000:
                if pais not in posicao:
                    posicao[pais] = len(lista)
                    lista.append(pais)
                saida += [ig, im, posicao[pais], round(v / 1000)]
    return saida


def _roubos(serie, pers):
    """Roubos de carga nos 12 meses de cada período. Um estado que não informou nenhum mês fica com casos = None.

    Se a base do ministério ainda não chegou ao fim do período, valem os 12 meses mais recentes que
    a maioria dos estados já informou. A variação só compara meses que o estado informou nos dois anos.
    """
    informaram = Counter(m for (m, _), n in serie.items() if n is not None)
    ultimo = max(m for m, n in informaram.items() if n > len(SIGLAS) / 2)
    saida = {}
    for p in pers:
        fim = min(p["fim"], ultimo)
        ufs, casos, agora, antes = {}, 0, 0, 0
        for uf in SIGLAS:
            meses = [(serie.get((m, uf)), serie.get((m - 12, uf))) for m in range(fim - 11, fim + 1)]
            tem = [n for n, _ in meses if n is not None]
            pares = [x for x in meses if None not in x]
            a, b = sum(x for x, _ in pares), sum(x for _, x in pares)
            ufs[uf] = [sum(tem) if tem else None, _variacao(a, b), 12 - len(tem)]
            casos, agora, antes = casos + sum(tem), agora + a, antes + b
        saida[p["id"]] = {"faixa": f"{rotulo_mes(fim - 11)} a {rotulo_mes(fim)}", "total": [casos, _variacao(agora, antes)], "uf": ufs}
    return saida


def _variacao(agora, antes):
    return round(agora / antes - 1, 4) if antes else None


def monta(somas, locais, serie_roubos, meta):
    pers = periodos(*somas["ultimo"])
    ultimo, inicio = pers[0]["fim"], somas["anos"][0] * 12
    n_uf = {x: i for i, x in enumerate(SIGLAS + ["ND"])}
    n_local = {x: i for i, x in enumerate([loc["id"] for loc in locais] + ["nd"])}
    lista_paises, posicao, dados = [], {}, {}

    def totais(s, ini, fim):
        t = _acumula(((_GRUPO[g], _MODAL[m]), x) for (mes, g, m), x in somas["mensal"][s].items() if ini <= mes <= fim)
        return [n for c, x in sorted(t.items()) for n in (*c, *x)]

    for p in pers:
        dados[p["id"]] = {s: {
            "fluxos": _fluxos([somas["fluxos"][s, b] for b in p["blocos"]], n_uf, n_local),
            "totais": totais(s, p["ini"], p["fim"]),
            "antes": totais(s, p["ini"] - 12, p["fim"] - 12),
            "paises": _paises([somas["paises"][s, b] for b in p["blocos"]], lista_paises, posicao),
        } for s in SENTIDOS}

    mensal = {}
    for s in SENTIDOS:
        series = defaultdict(lambda: [0] * (ultimo - inicio + 1))
        for (mes, g, m), (v, _) in somas["mensal"][s].items():
            series[_GRUPO[g], _MODAL[m]][mes - inicio] += v
        mensal[s] = [[*c, [round(v / 1000) for v in serie]] for c, serie in sorted(series.items())]

    return {
        "meta": {**meta, "ultimo": rotulo_mes(ultimo)},
        "periodos": [{"id": p["id"], "nome": p["nome"], "antes": p["antes"],
                      "faixa": f"{rotulo_mes(p['ini'])} a {rotulo_mes(p['fim'])}"} for p in pers],
        "modais": [{"id": m, "nome": n} for m, n in MODAIS],
        "produtos": [{"id": g, "nome": n, "de": de, **({"semPeso": True} if g in SEM_PESO else {})} for g, n, de, _ in GRUPOS],
        "ufs": SIGLAS + ["ND"],
        "locais": [[loc[c] for c in ("id", "nome", "curto", "tipo", "uf", "lat", "lon")] for loc in locais]
                  + [["nd", "Local não identificado", "Não identificado", "nd", "", 0, 0]],
        "paises": lista_paises,
        "mensal": {"inicio": [inicio // 12, 1], **mensal},
        "dados": dados,
        "roubos": _roubos(serie_roubos, pers),
    }


def grava(dados, destino):
    txt = ("// Gerado por coletar.py. Não edite à mão.\nwindow.DADOS = "
           + json.dumps(dados, ensure_ascii=False, separators=(",", ":")) + ";\n")
    Path(destino).write_text(txt, "utf-8")
    return len(txt.encode("utf-8"))
