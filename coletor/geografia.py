"""Gera painel/geo.js: estados, países vizinhos e projeção do mapa.

Só precisa rodar de novo se a malha mudar (praticamente nunca).

Entradas (TopoJSON):
  --estados  malha dos 27 estados. Duas origens são aceitas:
             IBGE   https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?formato=application/json&qualidade=intermediaria&intrarregiao=UF
             Natural Earth (domínio público), como em datamaps/src/js/data/bra.topo.json
  --mundo    países da Natural Earth: https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-10m.json

A projeção é a policônica com meridiano central 54°O, a mesma dos mapas do IBGE.
"""
import argparse
import json
import math
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LON0 = math.radians(-54)
LARGURA = 1000            # o Brasil ocupa 1000 unidades de largura
TOLERANCIA = 0.55         # simplificação, em unidades do mapa
ILHA_MINIMA = 2.0         # área mínima de uma ilha para aparecer

UF_POR_NOME = {
    "Acre": "AC", "Alagoas": "AL", "Amapá": "AP", "Amazonas": "AM", "Bahia": "BA", "Ceará": "CE",
    "Distrito Federal": "DF", "Espírito Santo": "ES", "Goiás": "GO", "Maranhão": "MA",
    "Mato Grosso": "MT", "Mato Grosso do Sul": "MS", "Minas Gerais": "MG", "Pará": "PA",
    "Paraíba": "PB", "Paraná": "PR", "Pernambuco": "PE", "Piauí": "PI", "Rio de Janeiro": "RJ",
    "Rio Grande do Norte": "RN", "Rio Grande do Sul": "RS", "Rondônia": "RO", "Roraima": "RR",
    "Santa Catarina": "SC", "São Paulo": "SP", "Sergipe": "SE", "Tocantins": "TO",
}
UF_POR_CODIGO = {
    "11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO", "21": "MA",
    "22": "PI", "23": "CE", "24": "RN", "25": "PB", "26": "PE", "27": "AL", "28": "SE", "29": "BA",
    "31": "MG", "32": "ES", "33": "RJ", "35": "SP", "41": "PR", "42": "SC", "43": "RS", "50": "MS",
    "51": "MT", "52": "GO", "53": "DF",
}


def policonica(lon, lat):
    """Projeção policônica americana numa esfera de raio 1 (y cresce para o norte)."""
    fi, dl = math.radians(lat), math.radians(lon) - LON0
    if abs(fi) < 1e-9:
        return dl, 0.0
    e = dl * math.sin(fi)
    cot = 1 / math.tan(fi)
    return cot * math.sin(e), fi + cot * (1 - math.cos(e))


def arcos_lonlat(topo):
    """Desfaz a compressão delta do TopoJSON e devolve os arcos em graus."""
    t = topo.get("transform")
    saida = []
    for arco in topo["arcs"]:
        if not t:
            saida.append([tuple(p[:2]) for p in arco])
            continue
        (sx, sy), (tx, ty) = t["scale"], t["translate"]
        x = y = 0
        pts = []
        for dx, dy in arco:
            x, y = x + dx, y + dy
            pts.append((x * sx + tx, y * sy + ty))
        saida.append(pts)
    return saida


def simplifica(pts, tol):
    """Douglas-Peucker iterativo. Age por arco, então divisas vizinhas continuam coladas."""
    if len(pts) < 3:
        return pts
    manter = [False] * len(pts)
    manter[0] = manter[-1] = True
    pilha = [(0, len(pts) - 1)]
    while pilha:
        a, b = pilha.pop()
        (ax, ay), (bx, by) = pts[a], pts[b]
        dx, dy = bx - ax, by - ay
        d2 = dx * dx + dy * dy
        pior, ind = tol, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            u = 0 if d2 == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / d2))
            d = math.hypot(px - ax - u * dx, py - ay - u * dy)
            if d > pior:
                pior, ind = d, i
        if ind > 0:
            manter[ind] = True
            pilha += [(a, ind), (ind, b)]
    return [p for p, m in zip(pts, manter) if m]


def aneis(geom, arcos):
    """Lista de anéis externos e internos de um Polygon ou MultiPolygon."""
    polis = [geom["arcs"]] if geom["type"] == "Polygon" else geom["arcs"]
    for poli in polis:
        for anel in poli:
            pts = []
            for i in anel:
                arco = arcos[i] if i >= 0 else arcos[~i][::-1]
                pts += arco if not pts else arco[1:]
            yield pts


def area(pts):
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1])) / 2


def centroide(pts):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        k = x1 * y2 - x2 * y1
        a, cx, cy = a + k, cx + (x1 + x2) * k, cy + (y1 + y2) * k
    return cx / (3 * a), cy / (3 * a)


def recorta(pts, x0, y0, x1, y1):
    """Recorte de Sutherland-Hodgman contra um retângulo."""
    def corta(ps, dentro, cruza):
        s = []
        for a, b in zip(ps, ps[1:] + ps[:1]):
            if dentro(a):
                s.append(a)
                if not dentro(b):
                    s.append(cruza(a, b))
            elif dentro(b):
                s.append(cruza(a, b))
        return s

    def em_x(v):
        return lambda a, b: (v, a[1] + (b[1] - a[1]) * (v - a[0]) / (b[0] - a[0]))

    def em_y(v):
        return lambda a, b: (a[0] + (b[0] - a[0]) * (v - a[1]) / (b[1] - a[1]), v)

    for dentro, cruza in ((lambda p: p[0] >= x0, em_x(x0)), (lambda p: p[0] <= x1, em_x(x1)),
                          (lambda p: p[1] >= y0, em_y(y0)), (lambda p: p[1] <= y1, em_y(y1))):
        if pts:
            pts = corta(pts, dentro, cruza)
    return pts


def caminho(pts):
    """Texto de um <path> com passos relativos, uma casa decimal."""
    q = [(round(x * 10), round(y * 10)) for x, y in pts]
    if q[0] == q[-1]:
        q = q[:-1]
    n = lambda v: f"{v / 10:g}"
    txt, (px, py) = f"M{n(q[0][0])} {n(q[0][1])}l", q[0]
    passos = []
    for x, y in q[1:]:
        if (x, y) != (px, py):
            passos.append(f"{n(x - px)} {n(y - py)}")
            px, py = x, y
    return txt + " ".join(passos) + "z"


def sigla(geom):
    p = geom.get("properties") or {}
    return UF_POR_CODIGO.get(str(p.get("codarea", ""))) or UF_POR_NOME.get(p.get("name", ""))


def gera(estados, mundo):
    te, tm = json.loads(Path(estados).read_text("utf-8")), json.loads(Path(mundo).read_text("utf-8"))
    geoms = next(iter(te["objects"].values()))["geometries"]
    crus = arcos_lonlat(te)

    # Escala: a largura do Brasil continental vale LARGURA unidades.
    cont = [max(aneis(g, crus), key=len) for g in geoms]
    proj = [policonica(*p) for anel in cont for p in anel]
    x0, x1 = min(p[0] for p in proj), max(p[0] for p in proj)
    y1 = max(p[1] for p in proj)
    esc = LARGURA / (x1 - x0)

    def tela(p):
        x, y = policonica(*p)
        return (x - x0) * esc, (y1 - y) * esc

    arcos = [simplifica([tela(p) for p in a], TOLERANCIA) for a in crus]
    ufs = {}
    for g in geoms:
        todos = [a for a in aneis(g, arcos) if len(a) > 3]
        maior = max(todos, key=lambda a: abs(area(a)))
        cx, cy = centroide(maior)
        # Ilhas oceânicas (Trindade, Noronha) ficam longe demais e só atrapalham o enquadramento.
        bons = [a for a in todos if a is maior or (abs(area(a)) >= ILHA_MINIMA and
                                                 min(math.hypot(x - cx, y - cy) for x, y in a) < 260)]
        ufs[sigla(g)] = {"d": "".join(caminho(a) for a in bons), "x": round(cx, 1), "y": round(cy, 1)}
    assert len(ufs) == 27 and None not in ufs, sorted(map(str, ufs))
    altura = max(tela(p)[1] for anel in cont for p in anel)

    # Vizinhos: só o que cabe numa moldura folgada em volta do Brasil.
    moldura = (-420, -330, LARGURA + 460, altura + 260)
    am = arcos_lonlat(tm)
    vizinhos = []
    for g in tm["objects"]["countries"]["geometries"]:
        if g["type"] not in ("Polygon", "MultiPolygon") or (g.get("properties") or {}).get("name") == "Brazil":
            continue
        for anel in aneis(g, am):
            lons, lats = [p[0] for p in anel], [p[1] for p in anel]
            if max(lons) < -100 or min(lons) > -15 or max(lats) < -60 or min(lats) > 25 or max(lons) - min(lons) > 100:
                continue
            pts = recorta(simplifica([tela(p) for p in anel], TOLERANCIA), *moldura)
            if len(pts) > 3 and abs(area(pts)) >= ILHA_MINIMA * 3:
                vizinhos.append(caminho(pts))
    return {
        "largura": LARGURA, "altura": round(altura, 1), "ufs": dict(sorted(ufs.items())),
        "vizinhos": "".join(vizinhos),
        # O painel usa estes três números para projetar portos e aeroportos (ver projeta() em app.js).
        "proj": [round(x0, 6), round(y1, 6), round(esc, 4)],
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--estados", required=True)
    ap.add_argument("--mundo", required=True)
    ap.add_argument("--saida", default=RAIZ / "painel" / "geo.js")
    a = ap.parse_args()
    geo = gera(a.estados, a.mundo)
    txt = "// Gerado por coletor/geografia.py. Não edite à mão.\nwindow.GEO = " + json.dumps(geo, ensure_ascii=False, separators=(",", ":")) + ";\n"
    Path(a.saida).write_text(txt, "utf-8")
    print(f"{a.saida}: {len(txt) / 1024:.0f} KB, {geo['largura']} x {geo['altura']}")
