"""Rode com: python3 -m unittest"""
import json
import tempfile
import unittest
from pathlib import Path

from coletor import comex, montagem, roubos
from coletor.produtos import EXCECOES, GRUPOS, ORDEM, grupo_de
from coletor.ufs import SIGLAS
from testes.api_falsa import ApiFalsa

RAIZ = Path(__file__).resolve().parent.parent
calado = lambda *_: None


def partes(lista, n):
    return [tuple(lista[i:i + n]) for i in range(0, len(lista), n)]


class Produtos(unittest.TestCase):
    def test_prefixo_mais_longo_vence(self):
        casos = {"7108": "ouro", "7102": "joias", "7106": "metais_preciosos", "7202": "niobio", "7207": "metais",
                 "3808": "defensivos", "3822": "quimicos", "8411": "aeronaves", "8429": "maquinas", "8517": "eletronicos",
                 "5201": "algodao", "5205": "roupas", "2207": "acucar", "2203": "alimentos", "0901": "cafe", "0202": "carnes",
                 "9403": "madeira", "9405": "demais", "2716": "energia", "2711": "combustiveis", "9999": "demais"}
        for posicao, grupo in casos.items():
            self.assertEqual(grupo_de(posicao), grupo, posicao)

    def test_cargas_sensiveis_nao_ganham_destaque(self):
        for posicao in ("9302", "3603", "4907", "2844", "2612"):
            self.assertEqual(grupo_de(posicao), "demais", posicao)

    def test_prefixos_validos_e_sem_repeticao(self):
        todos = [p for *_, ps in GRUPOS for p in ps.split()] + list(EXCECOES)
        self.assertEqual(len(todos), len(set(todos)))
        self.assertTrue(all(len(p) in (2, 4) for p in todos))


class Locais(unittest.TestCase):
    def test_tabela_consistente(self):
        locais, codigos = comex.carrega_locais()
        self.assertEqual(len({x["id"] for x in locais}), len(locais))
        for x in locais:
            self.assertIn(x["uf"], SIGLAS)
            self.assertIn(x["tipo"], ("porto", "aeroporto", "fronteira", "interior"))
            # O painel escolhe "pelo", "pela" ou "pelas" pela primeira palavra (naFrase, em app.js).
            self.assertIn(x["nome"].split()[0], ("Porto", "Portos", "Aeroporto", "Terminal", "Fronteira", "Alfândega", "Alfândegas"))
            self.assertTrue(-34 < x["lat"] < 5.3 and -74 < x["lon"] < -34, x["id"])
        self.assertTrue(all(len(c) == 7 for c in codigos))

    def test_codigo_da_receita_nao_repete(self):
        linhas = (RAIZ / "coletor" / "locais.csv").read_text("utf-8").splitlines()[1:]
        usados = [c for x in linhas for c in x.split(";")[7].split()]
        self.assertEqual(len(usados), len(set(usados)))


class Periodos(unittest.TestCase):
    def test_blocos_cobrem_os_periodos_sem_cruzar_o_ano(self):
        for mes in range(1, 13):
            blocos = set(comex.blocos(2026, mes))
            for p in montagem.periodos(2026, mes):
                self.assertLessEqual(set(p["blocos"]), blocos)
                meses = sorted(a * 12 + m - 1 for a, m1, m2 in p["blocos"] for m in range(m1, m2 + 1))
                self.assertEqual(meses, list(range(p["ini"], p["fim"] + 1)), (mes, p["id"]))

    def test_opcoes_do_seletor(self):
        self.assertEqual([p["id"] for p in montagem.periodos(2026, 11)], ["12m", "2025", "2024", "2023"])
        self.assertEqual([p["id"] for p in montagem.periodos(2026, 12)], ["2026", "2025", "2024"])

    def test_arredonda(self):
        self.assertEqual([montagem.arredonda(n) for n in (0, 9999, 12344, 12345, 99999, 1234567)],
                         [0, 9999, 12340, 12350, 100000, 1235000])


class PontaAPonta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = ApiFalsa((2026, 5))
        cls.locais, cls.codigos = comex.carrega_locais()
        cls.somas = comex.coleta(cls.api, cls.codigos, calado)
        with tempfile.TemporaryDirectory() as t:
            montagem.grava(montagem.monta(cls.somas, cls.locais, roubos.le_csv()[1], {}), Path(t) / "dados.js")
            cls.d = json.loads((Path(t) / "dados.js").read_text("utf-8").split("window.DADOS = ")[1].rstrip(";\n"))

    def certo(self, s, ini, fim, filtro=lambda r: True, campo="v"):
        return sum(r[campo] for r in self.api.linhas[s] if ini <= (r["year"], r["month"]) <= fim and filtro(r))

    def test_api_falsa_tem_o_defeito_da_verdadeira(self):
        self.assertEqual(self.api.periodo_cru("exp", (2025, 6), (2026, 5)), [])

    def test_nenhum_pedido_cruza_o_ano(self):
        self.assertTrue(self.api.pedidos)
        self.assertTrue(all(1 <= m1 <= m2 <= 12 for _, _, m1, m2, *_ in self.api.pedidos))

    def test_doze_meses_e_comparacao(self):
        for s in comex.SENTIDOS:
            x = self.d["dados"]["12m"][s]
            for chave, ini, fim in (("totais", (2025, 6), (2026, 5)), ("antes", (2024, 6), (2025, 5))):
                self.assertEqual(sum(t[2] for t in partes(x[chave], 4)), self.certo(s, ini, fim))
                self.assertEqual(sum(t[3] for t in partes(x[chave], 4)), self.certo(s, ini, fim, campo="kg"))

    def test_ano_fechado(self):
        t = partes(self.d["dados"]["2025"]["exp"]["totais"], 4)
        self.assertEqual(sum(x[2] for x in t), self.certo("exp", (2025, 1), (2025, 12)))
        ouro = sum(x[2] for x in t if x[0] == ORDEM.index("ouro"))
        self.assertEqual(ouro, self.certo("exp", (2025, 1), (2025, 12), lambda r: r["headingCode"] == "7108"))

    def test_fluxos_somam_o_total(self):
        for per in self.d["dados"].values():
            for s in comex.SENTIDOS:
                f, t = partes(per[s]["fluxos"], 6), partes(per[s]["totais"], 4)
                self.assertAlmostEqual(sum(x[4] * 1000 for x in f) / sum(x[2] for x in t), 1, delta=.001)

    def test_fluxo_pequeno_perde_o_lugar_mas_nao_o_valor(self):
        cafe = [x for x in partes(self.d["dados"]["12m"]["exp"]["fluxos"], 6) if x[0] == ORDEM.index("cafe")]
        nd = (self.d["ufs"].index("ND"), len(self.d["locais"]) - 1)
        self.assertEqual([x[1:3] for x in cafe], [nd])

    def test_unidade_desconhecida_e_avisada(self):
        self.assertEqual(list(self.somas["sem_local"]), ["8888888 - UNIDADE NOVA"])

    def test_paises_de_todos_os_produtos(self):
        ps = [x for x in partes(self.d["dados"]["2024"]["exp"]["paises"], 4) if x[:2] == (-1, -1)]
        self.assertEqual(len(ps), montagem.TOP_PAISES)
        nome = self.d["paises"][ps[0][2]]
        self.assertAlmostEqual(ps[0][3] * 1000, self.certo("exp", (2024, 1), (2024, 12), lambda r: r["country"] == nome), delta=1000)

    def test_serie_mensal(self):
        self.assertEqual(self.d["mensal"]["inicio"], [2021, 1])
        soma = [sum(v) for v in zip(*(x[2] for x in self.d["mensal"]["imp"]))]
        self.assertEqual(len(soma), 5 * 12 + 5)
        self.assertAlmostEqual(soma[-1] * 1000, self.certo("imp", (2026, 5), (2026, 5)), delta=5000)

    def test_indices_validos(self):
        d = self.d
        for per in d["dados"].values():
            for s in comex.SENTIDOS:
                for g, u, loc, m, *_ in partes(per[s]["fluxos"], 6):
                    self.assertTrue(g < len(d["produtos"]) and u < len(d["ufs"]) and loc < len(d["locais"]) and m < 4)
        self.assertEqual(d["roubos"].keys(), d["dados"].keys())
        self.assertTrue(all(list(r["uf"]) == SIGLAS for r in d["roubos"].values()))

    def test_resposta_cortada_interrompe_a_coleta(self):
        for detalhe in ("urf", "country"):
            api = ApiFalsa((2026, 5))
            api.estraga = detalhe
            with self.assertRaisesRegex(ValueError, "não batem"):
                comex.coleta(api, self.codigos, calado)


if __name__ == "__main__":
    unittest.main()
