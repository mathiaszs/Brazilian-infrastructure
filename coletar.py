#!/usr/bin/env python3
"""Busca os dados oficiais no Comex Stat e no Ministério da Justiça e atualiza o painel.

Uso:
  python3 coletar.py               busca o que há de novo e refaz painel/dados.js
  python3 coletar.py --sem-baixar  refaz o painel só com o que já foi baixado

Leva uns 5 minutos na primeira vez. Não precisa instalar nada além do Python 3.10 ou mais novo.
"""
import argparse
import datetime as dt
import sys
from pathlib import Path

from coletor import comex, montagem, roubos
from coletor.api import ComexStat
from coletor.rede import SemResposta

RAIZ = Path(__file__).resolve().parent


def principal():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sem-baixar", action="store_true")
    a = ap.parse_args()
    try:
        api = ComexStat(RAIZ / "dados_brutos", baixar=not a.sem_baixar)
        print(f"Comex Stat atualizado em {api.atualizado}, com dados até {api.ultimo[1]:02}/{api.ultimo[0]}")
        locais, codigos = comex.carrega_locais()
        somas = comex.coleta(api, codigos, lambda t: print(t, flush=True))
    except (SemResposta, ValueError) as e:
        sys.exit(f"{e}\npainel/dados.js não foi alterado.")

    faltam = sorted(((v, c) for c, v in somas["sem_local"].items() if v >= 20_000_000), reverse=True)
    if faltam:
        print("Aviso: unidades da Receita sem lugar no mapa (acrescente o código em coletor/locais.csv):")
        for v, c in faltam:
            print(f"  {c}: US$ {v / 1e6:,.0f} mi")

    if not a.sem_baixar:
        try:
            roubos.atualiza(api.ultimo[0] - comex.ANOS_NO_SELETOR - 1)
        except SemResposta as e:
            print(f"Aviso: os roubos de carga ficaram como estavam. {e}")
    base_roubos, serie_roubos = roubos.le_csv()

    meta = {"roubos": base_roubos, "gerado": dt.date.today().strftime("%d/%m/%Y"),
            "atualizado": dt.date.fromisoformat(api.atualizado).strftime("%d/%m/%Y")}
    saida = RAIZ / "painel" / "dados.js"
    tam = montagem.grava(montagem.monta(somas, locais, serie_roubos, meta), saida)
    print(f"\n{saida}: {tam / 1024:.0f} KB. As {somas['conferidos']} consultas batem com os totais oficiais.")


if __name__ == "__main__":
    principal()
