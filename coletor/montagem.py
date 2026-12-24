"""Transforma as somas do Comex Stat no arquivo que o painel lê (painel/dados.js)."""
import csv
import json
from collections import defaultdict
from pathlib import Path

from .comex import MODAIS, UFS
from .produtos import GRUPOS, ORDEM

MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()
TOP_PAISES = 8
PISO_FLUXO = 100_000     # US$ no período; abaixo disso o fluxo vai para a soma "demais" do local/estado
SENTIDOS = ("exp", "imp")
_MODAL = {m: i for i, (m, _) in enumerate(MODAIS)}
_GRUPO = {g: i for i, g in enumerate(ORDEM)}


def rotulo_mes(n):
    return f"{MESES[n % 12]}/{n // 12}"


def periodos(ultimo, anos):
    """Períodos do seletor. Um mês é o inteiro ano*12 + (mes-1); intervalos são inclusivos."""
    lista = [{"id": "12m", "nome": "Últimos 12 meses", "ini": ultimo - 11, "fim": ultimo,
              "antes": (ultimo - 23, ultimo - 12), "nome_antes": "os 12 meses anteriores"}]
    for a in sorted(anos, reverse=True):
        if a * 12 + 11 <= ultimo:
            lista.append({"id": str(a), "nome": str(a), "ini": a * 12, "fim": a * 12 + 11,
                          "antes": ((a - 1) * 12, a * 12 - 1), "nome_antes": str(a - 1)})
    # O ano mais antigo baixado serve só de comparação para o seguinte.
    primeiro = min(anos) * 12
    return [p for p in lista if p["antes"][0] >= primeiro]


def arredonda(n, digitos=4):
    """Mantém 4 algarismos significativos: o arquivo cai pela metade e o painel mostra no máximo 3."""
    if n < 10 ** digitos:
        return n
    k = 10 ** (len(str(n)) - digitos)
    return (n + k // 2) // k * k


def monta(somas, nomes_paises, locais, roubos, meta, anos):
    """somas: {"exp": [le_ano(...), ...], "imp": [...]}"""
    ultimo = max(a * 12 + m - 1 for s in SENTIDOS for ano in somas[s] for (a, m, *_) in ano["fluxos"])
    pers = periodos(ultimo, anos)
    ids_locais = [loc["id"] for loc in locais] + ["nd"]
    n_local = {x: i for i, x in enumerate(ids_locais)}
    n_uf = {x: i for i, x in enumerate(UFS + ["ND"])}
    inicio = min(p["antes"][0] for p in pers)

    tot = {s: defaultdict(lambda: [0, 0, 0]) for s in SENTIDOS}          # (periodo, grupo, modal)
    cubo = {s: defaultdict(lambda: [0, 0]) for s in SENTIDOS}            # (periodo, grupo, uf, local, modal)
    pais = {s: defaultdict(lambda: [0, 0]) for s in SENTIDOS}            # (periodo, grupo|-1, modal|-1, pais)
    mensal = {s: defaultdict(lambda: [0] * (ultimo - inicio + 1)) for s in SENTIDOS}  # (grupo, modal)

    def quais(mes):
        dentro = [(i, 0) for i, p in enumerate(pers) if p["ini"] <= mes <= p["fim"]]
        return dentro + [(i, 1) for i, p in enumerate(pers) if p["antes"][0] <= mes <= p["antes"][1]]

    cache = {m: quais(m) for m in range(min(anos) * 12, ultimo + 1)}
    for s in SENTIDOS:
        for ano in somas[s]:
            for (a, m, g, uf, loc, modal), (v, kg, vk) in ano["fluxos"].items():
                mes, ig, im = a * 12 + m - 1, _GRUPO[g], _MODAL[modal]
                if mes >= inicio:
                    mensal[s][ig, im][mes - inicio] += v
                for ip, antes in cache[mes]:
                    t = tot[s][ip, antes, ig, im]
                    t[0] += v
                    t[1] += kg
                    t[2] += vk
                    if not antes:
                        c = cubo[s][ip, ig, n_uf[uf], n_local[loc], im]
                        c[0] += v
                        c[1] += kg
            for (a, m, g, modal, co), (v, kg) in ano["paises"].items():
                for ip, antes in cache[a * 12 + m - 1]:
                    if antes:
                        continue
                    for ig in (_GRUPO[g], -1):
                        for im in (_MODAL[modal], -1):
                            c = pais[s][ip, ig, im, co]
                            c[0] += v
                            c[1] += kg

    # Países: só os maiores de cada recorte. Os nomes entram numa lista à parte.
    usados, lista_paises = {}, []
    for s in SENTIDOS:
        por = defaultdict(list)
        for (ip, ig, im, co), (v, kg) in pais[s].items():
            por[ip, ig, im].append((v, co))
        pais[s] = defaultdict(list)
        for (ip, ig, im), linhas in sorted(por.items()):
            for v, co in sorted(linhas, reverse=True)[:TOP_PAISES]:
                if v < 1000:
                    continue
                if co not in usados:
                    usados[co] = len(lista_paises)
                    lista_paises.append(nomes_paises.get(co, f"País {co}"))
                pais[s][ip] += [ig, im, usados[co], round(v / 1000)]

    fora = {}
    for ip, p in enumerate(pers):
        fora[p["id"]] = {}
        for s in SENTIDOS:
            linhas, miudos = [], defaultdict(lambda: [0, 0])
            for (jp, *resto), (v, kg) in cubo[s].items():
                if jp != ip or not (v or kg):
                    continue
                if v < PISO_FLUXO:
                    miudos[resto[0], resto[3]][0] += v
                    miudos[resto[0], resto[3]][1] += kg
                else:
                    linhas.append((*resto, v, kg))
            linhas.sort()
            nd_uf, nd_loc = n_uf["ND"], n_local["nd"]
            linhas += [(g, nd_uf, nd_loc, m, v, kg) for (g, m), (v, kg) in sorted(miudos.items()) if v >= 500]
            fora[p["id"]][s] = {
                "fluxos": [x for l in linhas for x in (*l[:4], arredonda(round(l[4] / 1000)), arredonda(l[5]))],
                "totais": [x for (jp, antes, g, m), (v, kg, vk) in sorted(tot[s].items()) if jp == ip and not antes
                           for x in (g, m, v, kg, vk)],
                "antes": [x for (jp, antes, g, m), (v, kg, vk) in sorted(tot[s].items()) if jp == ip and antes
                          for x in (g, m, v, kg)],
                "paises": pais[s].get(ip, []),
            }

    return {
        "meta": {**meta, "ultimo": rotulo_mes(ultimo)},
        "periodos": [{"id": p["id"], "nome": p["nome"], "nomeAntes": p["nome_antes"],
                      "faixa": f"{rotulo_mes(p['ini'])} a {rotulo_mes(p['fim'])}"} for p in pers],
        "modais": [{"id": m, "nome": n} for m, n in MODAIS],
        "produtos": [{"id": g, "nome": n, "de": de} for g, n, de, _ in GRUPOS],
        "ufs": UFS + ["ND"],
        "locais": [[loc["id"], loc["nome"], loc["curto"], loc["tipo"], loc["uf"], loc["lat"], loc["lon"]] for loc in locais]
                  + [["nd", "Local não identificado", "Não identificado", "nd", "", 0, 0]],
        "paises": lista_paises,
        "mensal": {"inicio": [inicio // 12, inicio % 12 + 1],
                   **{s: [[g, m, [round(v / 1000) for v in serie]] for (g, m), serie in sorted(mensal[s].items()) if any(serie)]
                      for s in SENTIDOS}},
        "dados": fora,
        "roubos": roubos,
    }


def le_roubos(arquivo=Path(__file__).with_name("roubo_carga.csv")):
    """Último número disponível de cada estado: {"SP": [6529, 2021], ...}."""
    ultimo = {}
    with open(arquivo, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["uf"] not in ultimo or int(r["ano"]) > ultimo[r["uf"]][1]:
                ultimo[r["uf"]] = [int(r["ocorrencias"]), int(r["ano"])]
    return dict(sorted(ultimo.items()))


def grava(dados, destino):
    txt = ("// Gerado por coletar.py. Não edite à mão.\nwindow.DADOS = "
           + json.dumps(dados, ensure_ascii=False, separators=(",", ":")) + ";\n")
    Path(destino).write_text(txt, "utf-8")
    return len(txt.encode("utf-8"))
