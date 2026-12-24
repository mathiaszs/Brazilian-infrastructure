#!/usr/bin/env python3
"""Baixa os dados oficiais do Comex Stat e atualiza o painel.

Uso:
  python3 coletar.py               baixa o que falta e refaz painel/dados.js
  python3 coletar.py --anos 6      quantos anos trazer (padrão: 6, contando o atual)
  python3 coletar.py --sem-baixar  usa só o que já está em dados_brutos/

Não precisa instalar nada além do Python 3.10 ou mais novo.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import sys
from pathlib import Path

from coletor import comex, fontes, montagem

RAIZ = Path(__file__).resolve().parent


def principal(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--anos", type=int, default=6)
    ap.add_argument("--sem-baixar", action="store_true")
    ap.add_argument("--pasta", type=Path, default=RAIZ / "dados_brutos")
    ap.add_argument("--saida", type=Path, default=RAIZ / "painel" / "dados.js")
    ap.add_argument("--ficticio", action="store_true", help="marca os dados como simulados (usado nos testes)")
    a = ap.parse_args(argv)

    def pega(caminho, renovar=False):
        if a.sem_baixar:
            arq = a.pasta / Path(caminho).name
            if not arq.exists():
                raise fontes.Indisponivel(f"{arq} não está na pasta (rode sem --sem-baixar)")
            return arq
        return fontes.baixa(caminho, a.pasta, renovar)

    hoje = dt.date.today()
    arquivos, anos = [], []
    for ano in range(hoje.year - a.anos + 1, hoje.year + 1):
        try:
            par = [(s, pega(f"comexstat-bd/ncm/{s.upper()}_{ano}.csv", renovar=ano >= hoje.year - 1)) for s in montagem.SENTIDOS]
        except fontes.Indisponivel as e:
            if ano == hoje.year:             # em janeiro o arquivo do ano ainda não existe
                print(f"Sem dados de {ano} ainda.")
                continue
            sys.exit(str(e))
        arquivos += par
        anos.append(ano)

    paises = comex.le_paises(pega("tabelas/PAIS.csv"))
    oficiais = {}
    for s in montagem.SENTIDOS:
        try:
            oficiais |= comex.le_conferencia(pega(f"comexstat-bd/ncm/{s.upper()}_TOTAIS_CONFERENCIA.csv", renovar=True))
        except fontes.Indisponivel as e:
            print(f"Aviso: sem o arquivo de conferência. {e}")

    locais, codigos = comex.carrega_locais()
    somas, erros, conferidos, sem_local = {s: [] for s in montagem.SENTIDOS}, [], 0, {}
    with cf.ProcessPoolExecutor() as ex:
        for (s, arq), soma in zip(arquivos, ex.map(comex.le_ano, [x[1] for x in arquivos], [codigos] * len(arquivos))):
            obtido, oficial = (soma["linhas"], soma["kg"], soma["valor"]), oficiais.get(arq.name.upper())
            if oficial == obtido:
                conferidos += 1
            elif oficial:
                erros.append(f"{arq.name}: li {obtido}, o MDIC publica {oficial} (linhas, kg, US$)")
            print(f"{arq.name}: {soma['linhas']:>9,} linhas  US$ {soma['valor'] / 1e9:7.1f} bi  "
                  + ("confere com o total oficial" if oficial == obtido else "NÃO CONFERE" if oficial else "sem total oficial"))
            somas[s].append(soma)
            for c, v in soma["sem_local"].items():
                sem_local[c] = sem_local.get(c, 0) + v
    if erros:
        sys.exit("Os totais não batem com os oficiais; painel/dados.js não foi alterado.\n  " + "\n  ".join(erros))

    faltam = sorted(((v, c) for c, v in sem_local.items() if v >= 50_000_000), reverse=True)
    if faltam:
        print("Aviso: unidades da Receita sem lugar no mapa (acrescente em coletor/locais.csv):")
        for v, c in faltam:
            print(f"  {c}  US$ {v / 1e6:,.0f} mi")

    meta = {"ficticio": a.ficticio, "gerado": hoje.strftime("%d/%m/%Y"),
            "conferidos": conferidos, "arquivos": len(arquivos)}
    dados = montagem.monta(somas, paises, locais, montagem.le_roubos(), meta, anos)
    tam = montagem.grava(dados, a.saida)
    print(f"\n{a.saida}: {tam / 1024:.0f} KB, dados até {dados['meta']['ultimo']}, "
          f"{conferidos} de {len(arquivos)} arquivos conferidos com o total oficial")


if __name__ == "__main__":
    principal()
