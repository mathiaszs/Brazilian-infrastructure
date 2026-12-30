"""Testa a leitura da base do Ministério da Justiça e o que o painel mostra dela."""
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from coletor import montagem, roubos
from coletor.rede import SemResposta
from coletor.ufs import SIGLAS

COLUNAS = ["uf", "municipio", "evento", "data_referencia", "agente", "total_vitima", "total", "abrangencia"]


def calado(*_):
    pass


def mes(ano, m):
    return ano * 12 + m - 1


def planilha(linhas, colunas=COLUNAS):
    """Um .xlsx no mesmo formato do ministério: texto dentro da célula e célula vazia omitida."""
    xml = ["<worksheet><sheetData>"]
    for n, linha in enumerate([dict(zip(colunas, colunas)), *linhas], 1):
        xml.append(f'<row r="{n}">')
        for letra, c in zip("ABCDEFGH", colunas):
            v = linha.get(c)
            if isinstance(v, str):
                xml.append(f'<c r="{letra}{n}" t="inlineStr"><is><t>{v}</t></is></c>')
            elif v is not None:
                xml.append(f'<c r="{letra}{n}" s="1" t="n"><v>{v}</v></c>')
        xml.append("</row>")
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", "".join(xml) + "</sheetData></worksheet>")
    return b.getvalue()


def caso(uf, dia, total=None, evento="Roubo de carga", abrangencia="Estadual"):
    return {"uf": uf, "municipio": "NÃO INFORMADO", "evento": evento, "data_referencia": dia, "total": total, "abrangencia": abrangencia}


class Planilha(unittest.TestCase):
    def test_separa_zero_de_nao_informado(self):
        x = roubos.le_planilha(planilha([
            caso("SP", 45658, 250), caso("SP", 45658, abrangencia="Polícia Federal"),
            caso("AC", 45658, 0), caso("MS", 45658), caso("MS", 45658, abrangencia="Polícia Federal"),
            caso("SP", 45992, 270), caso("SP", 45658, 999, evento="Roubo de veículo")]))
        self.assertEqual(x, {(mes(2025, 1), "SP"): 250, (mes(2025, 1), "AC"): 0, (mes(2025, 1), "MS"): None, (mes(2025, 12), "SP"): 270})

    def test_soma_policia_estadual_e_federal(self):
        for ordem in (1, -1):
            linhas = [caso("RJ", 45658, 7), caso("RJ", 45658, 2, abrangencia="Polícia Federal")][::ordem]
            self.assertEqual(roubos.le_planilha(planilha(linhas)), {(mes(2025, 1), "RJ"): 9})

    def test_formato_novo_e_erro_e_nao_silencio(self):
        with self.assertRaisesRegex(SemResposta, "mudou de formato"):
            roubos.le_planilha(planilha([caso("SP", 45658, 1)], [c.upper() for c in COLUNAS]))
        with self.assertRaisesRegex(SemResposta, "mudou de formato"):
            roubos.le_planilha(planilha([caso("São Paulo", 45658, 1)]))
        with self.assertRaisesRegex(SemResposta, "mudou de formato"):
            roubos.le_planilha(planilha([caso("SP", None, 1)]))
        with self.assertRaisesRegex(SemResposta, "não traz"):
            roubos.le_planilha(planilha([caso("SP", 45658, 1, evento="Roubo de veículo")]))

    def test_data_da_pagina(self):
        pagina = '<span>Publicado em</span> <span class="value">27/12/2023 10h57</span> <span>Atualizado em</span>\n <span class="value">18/12/2026 11h18</span>'
        self.assertEqual(roubos._le_data(pagina.encode()), "18/12/2026")
        with self.assertRaises(SemResposta):
            roubos._le_data(b"<html>em manutencao</html>")


class Atualiza(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.csv = Path(self.pasta.name) / "roubos.csv"
        self.velho = {(mes(a, m), uf): 5 for a in (2024, 2025) for m in range(1, 13) for uf in SIGLAS}
        roubos.grava_csv("01/11/2025", self.velho, self.csv)
        self.pedidos = []

    def roda(self, data="18/12/2025", planilhas=None, ano=2025):
        def busca(url, le, avisa=print):
            self.pedidos.append(url)
            if url == roubos.PAGINA:
                return data
            achado = next((x for a, x in (planilhas or {}).items() if f"-{a}." in url), SemResposta("não existe", 404))
            if isinstance(achado, Exception):
                raise achado
            return achado
        hoje = mock.Mock(wraps=roubos.dt)
        hoje.date.today.return_value = roubos.dt.date(ano, 12, 30)
        with mock.patch.object(roubos, "busca", busca), mock.patch.object(roubos, "dt", hoje):
            roubos.atualiza(2025, calado, self.csv)
        return roubos.le_csv(self.csv)

    def test_nao_baixa_quando_nada_mudou(self):
        self.assertEqual(self.roda("01/11/2025"), ("01/11/2025", self.velho))
        self.assertEqual(self.pedidos, [roubos.PAGINA])

    def test_troca_so_os_anos_baixados(self):
        data, serie = self.roda(planilhas={2025: {(mes(2025, 3), "SP"): 77, (mes(2025, 4), "MS"): None}})
        self.assertEqual((data, serie[mes(2025, 3), "SP"], serie[mes(2025, 4), "MS"], serie[mes(2024, 3), "SP"]), ("18/12/2025", 77, None, 5))

    def test_planilha_do_ano_novo_pode_ainda_nao_existir(self):
        data, _ = self.roda(planilhas={2025: {(mes(2025, 3), "SP"): 77}}, ano=2026)
        self.assertEqual(data, "18/12/2025")

    def test_falha_nao_mexe_no_arquivo(self):
        antes = self.csv.read_bytes()
        with self.assertRaises(SemResposta):
            self.roda(planilhas={2025: SemResposta("fora do ar")})
        with self.assertRaises(SemResposta):
            self.roda(planilhas={}, ano=2026)    # 404 de um ano que já deveria existir
        self.assertEqual(self.csv.read_bytes(), antes)


class NoPainel(unittest.TestCase):
    def setUp(self):
        self.serie = {(mes(a, m), uf): {"SP": 100, "RJ": 50}.get(uf, 0) * (1 if a == 2026 else 2)
                      for a in range(2023, 2027) for m in range(1, 13) for uf in SIGLAS}
        self.pers = montagem.periodos(2026, 12)

    def test_casos_e_variacao(self):
        x = montagem._roubos(self.serie, self.pers)["2026"]
        self.assertEqual((x["faixa"], x["total"]), ("jan/2026 a dez/2026", [1800, -.5]))
        self.assertEqual((x["uf"]["SP"], x["uf"]["AC"]), ([1200, -.5, 0], [0, None, 0]))

    def test_mes_que_falta_sai_dos_dois_anos_na_variacao(self):
        self.serie[mes(2026, 8), "SP"] = None
        x = montagem._roubos(self.serie, self.pers)["2026"]
        self.assertEqual((x["uf"]["SP"], x["total"]), ([1100, -.5, 1], [1700, -.5]))

    def test_estado_que_nao_informou_nao_vira_zero(self):
        for m in range(1, 13):
            self.serie[mes(2026, m), "MS"] = None
        self.assertEqual(montagem._roubos(self.serie, self.pers)["2026"]["uf"]["MS"], [None, None, 12])

    def test_ministerio_atrasado_usa_os_12_meses_mais_recentes(self):
        for uf in SIGLAS:
            for m in (11, 12):
                self.serie[mes(2026, m), uf] = None
        self.serie[mes(2026, 11), "SP"] = 90        # um só estado adiantado não puxa o período
        x = montagem._roubos(self.serie, self.pers)
        self.assertEqual((x["2026"]["faixa"], x["2026"]["uf"]["SP"][0], x["2026"]["uf"]["SP"][2]), ("nov/2025 a out/2026", 1400, 0))
        self.assertEqual(x["2025"]["faixa"], "jan/2025 a dez/2025")

    def test_arquivo_do_projeto(self):
        data, serie = roubos.le_csv()
        meses = sorted({m for m, _ in serie})
        self.assertRegex(data, r"^\d\d/\d\d/\d{4}$")
        self.assertEqual(meses, list(range(mes(2015, 1), meses[-1] + 1)))
        self.assertEqual(len(serie), 27 * len(meses))


if __name__ == "__main__":
    unittest.main()
