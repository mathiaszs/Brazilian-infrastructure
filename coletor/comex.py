"""Lê os arquivos anuais do Comex Stat e soma por produto, estado, saída e modal."""
import csv
from collections import defaultdict
from pathlib import Path

from .produtos import grupo_de

UFS = "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()
_UFS = set(UFS)

# Código CO_VIA -> modal do painel.
MODAIS = [("agua", "Mar e rio"), ("ar", "Avião"), ("terra", "Estrada, trilho e duto"), ("outros", "Outros")]
VIA = {
    "01": "agua", "02": "agua", "03": "agua",                                  # marítima, fluvial, lacustre
    "04": "ar", "05": "ar", "11": "ar",                                        # aérea, postal, courier
    "06": "terra", "07": "terra", "08": "terra", "14": "terra", "15": "terra",  # ferrovia, rodovia, dutos, vicinal
}   # o resto (meios próprios, entrada ficta, não declarada) vira "outros"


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


def le_ano(arquivo, codigos):
    """Soma um arquivo EXP_AAAA.csv ou IMP_AAAA.csv.

    Devolve um dicionário com:
      fluxos  (ano, mes, grupo, uf, local, modal) -> [valor, kg, valor de itens com peso]
      paises  (ano, mes, grupo, modal, pais)      -> [valor, kg]
      sem_local  código da Receita -> valor, para códigos que faltam em locais.csv
      linhas, valor, kg  totais para conferir com o arquivo oficial de conferência
    """
    fluxos = defaultdict(lambda: [0, 0, 0])
    paises = defaultdict(lambda: [0, 0])
    sem_local = defaultdict(int)
    linhas = tot_v = tot_kg = 0
    with open(arquivo, encoding="latin-1", newline="") as f:
        leitor = csv.reader(f, delimiter=";")
        cab = {nome.strip(): i for i, nome in enumerate(next(leitor))}
        i_ano, i_mes, i_ncm, i_pais, i_uf, i_via, i_urf, i_kg, i_v = (
            cab[c] for c in ("CO_ANO", "CO_MES", "CO_NCM", "CO_PAIS", "SG_UF_NCM", "CO_VIA", "CO_URF",
                             "KG_LIQUIDO", "VL_FOB"))
        for r in leitor:
            if not r:
                continue
            v, kg = int(r[i_v]), int(r[i_kg])
            linhas += 1
            tot_v += v
            tot_kg += kg
            ano, mes = int(r[i_ano]), int(r[i_mes])
            g, modal = grupo_de(r[i_ncm]), VIA.get(r[i_via].zfill(2), "outros")
            uf = r[i_uf] if r[i_uf] in _UFS else "ND"
            urf = r[i_urf].zfill(7)
            local = codigos.get(urf)
            if local is None:
                local = "nd"
                sem_local[urf] += v
            a = fluxos[ano, mes, g, uf, local, modal]
            a[0] += v
            a[1] += kg
            if kg:
                a[2] += v
            b = paises[ano, mes, g, modal, r[i_pais].zfill(3)]
            b[0] += v
            b[1] += kg
    return {"fluxos": dict(fluxos), "paises": dict(paises), "sem_local": dict(sem_local),
            "linhas": linhas, "valor": tot_v, "kg": tot_kg}


def le_conferencia(arquivo):
    """Totais oficiais por arquivo: {"EXP_2025.csv": (linhas, kg, valor)}."""
    with open(arquivo, encoding="latin-1", newline="") as f:
        return {r["ARQUIVO"].strip().upper(): (int(r["NUMERO_LINHAS"]), int(r["KG_LIQUIDO"]), int(r["VL_FOB"]))
                for r in csv.DictReader(f, delimiter=";")}


def le_paises(arquivo):
    with open(arquivo, encoding="latin-1", newline="") as f:
        return {r["CO_PAIS"].zfill(3): r["NO_PAIS"].strip() for r in csv.DictReader(f, delimiter=";")}
