"""Roubos de carga por estado e mês, da base nacional do Ministério da Justiça (Sinesp VDE).

Cada planilha anual tem 24 MB e só uma pequena parte interessa. Essa parte fica em
roubo_carga.csv: uma linha por mês, uma coluna por estado. Célula vazia quer dizer que o
estado não informou aquele mês. Zero quer dizer que informou e não houve nenhum caso.

No resto do programa, um mês é o inteiro ano*12 + (mês-1).
"""
import csv
import datetime as dt
import html
import io
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .rede import SemResposta, busca
from .ufs import SIGLAS

_SITE = "https://www.gov.br/mj/pt-br/assuntos/sua-seguranca/seguranca-publica/estatistica"
PAGINA = _SITE + "/dados-nacionais-1/base-de-dados-e-notas-metodologicas-dos-gestores-estaduais-sinesp-vde-2022-e-2023"
PLANILHA = _SITE + "/download/dnsp-base-de-dados/bancovde-{}.xlsx/@@download/file"
ARQUIVO = Path(__file__).with_name("roubo_carga.csv")
CRIME = "Roubo de carga"

_CELULA = re.compile(rb'<c r="([A-Z]+)\d+"[^>]*?(?:/>|>(.*?)</c>)', re.S)
_MARCA = re.compile(rb"<[^>]+>")


def le_planilha(bruto):
    """{(mês, uf): casos ou None}. Lê o XML aos pedaços, porque aberto ele passa de 350 MB."""
    serie, coluna, procura = {}, None, CRIME.encode()
    with zipfile.ZipFile(io.BytesIO(bruto)) as z, z.open("xl/worksheets/sheet1.xml") as f:
        resto = b""
        while bloco := f.read(1 << 22):
            *linhas, resto = (resto + bloco).split(b"</row>")
            for linha in linhas:
                if coluna and procura not in linha:
                    continue
                r = {c.decode(): html.unescape(_MARCA.sub(b"", v).decode()).strip() for c, v in _CELULA.findall(linha)}
                if not coluna:
                    coluna = {nome: letra for letra, nome in r.items()}
                    if not {"uf", "evento", "data_referencia", "total"} <= coluna.keys():
                        raise SemResposta("A planilha do Ministério da Justiça mudou de formato.")
                    continue
                if r.get(coluna["evento"]) != CRIME:
                    continue
                uf, dia, total = (r.get(coluna[c]) for c in ("uf", "data_referencia", "total"))
                if uf not in SIGLAS or not dia:
                    raise SemResposta("A planilha do Ministério da Justiça mudou de formato.")
                dia = dt.date(1899, 12, 30) + dt.timedelta(int(float(dia)))
                chave = dia.year * 12 + dia.month - 1, uf
                antes = serie.get(chave)          # há uma linha da polícia estadual e outra da Polícia Federal
                serie[chave] = (antes or 0) + int(float(total)) if total else antes
    if not serie:
        raise SemResposta(f'A planilha do Ministério da Justiça não traz "{CRIME}".')
    return serie


def _le_data(bruto):
    achado = re.search(r"Atualizado em</span>\s*<span[^>]*>\s*(\d\d/\d\d/\d{4})", bruto.decode("utf-8", "replace"))
    if not achado:
        raise SemResposta("A página do Ministério da Justiça mudou de formato.")
    return achado[1]


def atualiza(primeiro_ano, avisa=print, arquivo=ARQUIVO):
    """Baixa as planilhas de primeiro_ano em diante, se o ministério publicou algo novo."""
    data, serie = le_csv(arquivo)
    nova = busca(PAGINA, _le_data, avisa=avisa)
    if nova == data:
        return avisa(f"Roubos de carga: nada novo desde {data}.")
    hoje = dt.date.today().year

    def baixa(ano):
        try:
            achado = busca(PLANILHA.format(ano), le_planilha, avisa=avisa)
        except SemResposta as e:
            if e.codigo == 404 and ano == hoje:
                return {}                         # no começo do ano a planilha nova ainda não existe
            raise
        avisa(f"  roubos de carga de {ano}: {sum(n or 0 for n in achado.values()):,} casos")
        return achado

    avisa(f"Roubos de carga: o ministério atualizou a base em {nova}")
    with ThreadPoolExecutor(3) as ex:
        for achado in ex.map(baixa, range(primeiro_ano, hoje + 1)):
            serie.update(achado)
    grava_csv(nova, serie, arquivo)


def le_csv(arquivo=ARQUIVO):
    """(data em que o ministério atualizou a base, {(mês, uf): casos ou None})."""
    serie = {}
    with open(arquivo, encoding="utf-8", newline="") as f:
        data = f.readline().split()[-1]
        for r in csv.DictReader(f, delimiter=";"):
            ano, mes = map(int, r.pop("mes").split("-"))
            serie.update({(ano * 12 + mes - 1, uf): int(n) if n else None for uf, n in r.items()})
    return data, serie


def grava_csv(data, serie, arquivo=ARQUIVO):
    meses = sorted({m for m, _ in serie})
    linhas = [f"# Roubos de carga por mês e estado. Fonte: Ministério da Justiça, Sinesp VDE, base de {data}", ";".join(["mes", *SIGLAS])]
    for m in meses:
        casos = [serie.get((m, uf)) for uf in SIGLAS]
        linhas.append(";".join([f"{m // 12}-{m % 12 + 1:02}", *("" if n is None else str(n) for n in casos)]))
    Path(arquivo).write_text("\n".join(linhas) + "\n", "utf-8")
