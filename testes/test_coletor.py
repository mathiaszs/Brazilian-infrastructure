"""Rode com: python3 -m unittest"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from coletor import comex, montagem
from coletor.produtos import EXCECOES, GRUPOS, ORDEM, grupo_de
from testes import ficticio

RAIZ = Path(__file__).resolve().parent.parent


def blocos(lista, n):
    return [tuple(lista[i:i + n]) for i in range(0, len(lista), n)]


class Produtos(unittest.TestCase):
    def test_prefixo_mais_longo_vence(self):
        casos = {"71081210": "ouro", "71023900": "joias", "71069100": "metais_preciosos", "72029300": "niobio",
                 "72071200": "metais", "38089326": "defensivos", "38220090": "quimicos", "84111200": "aeronaves",
                 "84295199": "maquinas", "85171300": "eletronicos", "52010020": "algodao", "52051100": "roupas",
                 "22071010": "acucar", "22030000": "alimentos", "94036000": "madeira", "94051110": "demais"}
        for ncm, grupo in casos.items():
            self.assertEqual(grupo_de(ncm), grupo, ncm)

    def test_aceita_codigo_sem_zero_a_esquerda(self):
        self.assertEqual(grupo_de("9011110"), "cafe")
        self.assertEqual(grupo_de("2023000"), "carnes")

    def test_cargas_sensiveis_nao_ganham_destaque(self):
        for ncm in ("93020000", "36030030", "49070010", "28444000", "26121000"):
            self.assertEqual(grupo_de(ncm), "demais", ncm)

    def test_nenhum_prefixo_repetido(self):
        todos = [p for *_, ps in GRUPOS for p in ps.split()] + list(EXCECOES)
        self.assertEqual(len(todos), len(set(todos)))


class Locais(unittest.TestCase):
    def test_tabela_consistente(self):
        locais, codigos = comex.carrega_locais()
        self.assertEqual(len({x["id"] for x in locais}), len(locais))
        for x in locais:
            self.assertIn(x["uf"], comex.UFS)
            self.assertIn(x["tipo"], ("porto", "aeroporto", "fronteira", "interior"))
            self.assertTrue(-34 < x["lat"] < 5.3 and -74 < x["lon"] < -34, x["id"])
        self.assertTrue(all(len(c) == 7 for c in codigos))

    def test_codigo_da_receita_nao_repete(self):
        linhas = (RAIZ / "coletor" / "locais.csv").read_text("utf-8").splitlines()[1:]
        usados = [c for x in linhas for c in x.split(";")[7].split()]
        self.assertEqual(len(usados), len(set(usados)))


class Montagem(unittest.TestCase):
    def test_arredonda(self):
        self.assertEqual([montagem.arredonda(n) for n in (0, 9999, 12344, 12345, 99999, 1234567)],
                         [0, 9999, 12340, 12350, 100000, 1235000])

    def test_periodos(self):
        nov26 = 2026 * 12 + 10
        ps = montagem.periodos(nov26, range(2021, 2027))
        self.assertEqual([p["id"] for p in ps], ["12m", "2025", "2024", "2023", "2022"])
        self.assertEqual(montagem.rotulo_mes(ps[0]["ini"]), "dez/2025")
        self.assertEqual(ps[0]["antes"], (nov26 - 23, nov26 - 12))

    def test_ano_completo_entra_na_lista(self):
        ps = montagem.periodos(2026 * 12 + 11, range(2024, 2027))
        self.assertEqual([p["id"] for p in ps], ["12m", "2026", "2025"])


class PontaAPonta(unittest.TestCase):
    """Gera arquivos no formato do MDIC, roda coletar.py e confere os números de dados.js."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pasta = Path(cls.tmp.name)
        ano = __import__("datetime").date.today().year
        cls.anos = range(ano - 2, ano + 1)
        ficticio.gera(cls.pasta, cls.anos, 5, linhas_por_rota=1)
        cls.saida = cls.pasta / "dados.js"
        cls.roda = lambda self=None: subprocess.run(
            [sys.executable, "coletar.py", "--sem-baixar", "--anos", "3", "--ficticio", "--pasta", str(cls.pasta), "--saida", str(cls.saida)],
            cwd=RAIZ, capture_output=True, text=True)
        cls.exec = cls.roda()
        assert cls.exec.returncode == 0, cls.exec.stderr + cls.exec.stdout
        cls.dados = json.loads(cls.saida.read_text("utf-8").split("window.DADOS = ")[1].rstrip(";\n"))
        _, codigos = comex.carrega_locais()
        cls.brutos = {s: [comex.le_ano(cls.pasta / f"{s.upper()}_{a}.csv", codigos) for a in cls.anos] for s in ("exp", "imp")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_totais_do_ano_batem_com_o_arquivo(self):
        ano = str(self.anos[1])
        for s in ("exp", "imp"):
            t = blocos(self.dados["dados"][ano][s]["totais"], 5)
            self.assertEqual(sum(x[2] for x in t), self.brutos[s][1]["valor"])
            self.assertEqual(sum(x[3] for x in t), self.brutos[s][1]["kg"])

    def test_soma_dos_fluxos_fica_a_menos_de_meio_por_cento_do_total(self):
        for per in self.dados["dados"].values():
            for s in ("exp", "imp"):
                f, t = blocos(per[s]["fluxos"], 6), blocos(per[s]["totais"], 5)
                self.assertAlmostEqual(sum(x[4] * 1000 for x in f) / sum(x[2] for x in t), 1, delta=.005)

    def test_doze_meses_cruzam_a_virada_do_ano(self):
        fluxos = [f for a in self.brutos["exp"] for f in a["fluxos"].items()]
        ini, fim = (self.anos[1], 6), (self.anos[2], 5)
        certo = sum(v for (a, m, *_), (v, *_) in fluxos if ini <= (a, m) <= fim)
        self.assertEqual(sum(x[2] for x in blocos(self.dados["dados"]["12m"]["exp"]["totais"], 5)), certo)

    def test_serie_mensal_soma_o_mesmo_que_o_ano(self):
        i0 = (self.anos[1] - self.dados["mensal"]["inicio"][0]) * 12
        soma = sum(sum(v[i0:i0 + 12]) for *_, v in self.dados["mensal"]["imp"]) * 1000
        self.assertAlmostEqual(soma / self.brutos["imp"][1]["valor"], 1, delta=.001)

    def test_paises_de_todos_os_produtos(self):
        ps = [x for x in blocos(self.dados["dados"]["12m"]["exp"]["paises"], 4) if x[0] == -1 and x[1] == -1]
        self.assertEqual(len(ps), montagem.TOP_PAISES)
        self.assertEqual([x[3] for x in ps], sorted((x[3] for x in ps), reverse=True))

    def test_indices_validos(self):
        d = self.dados
        for per in d["dados"].values():
            for s in ("exp", "imp"):
                for g, u, loc, m, *_ in blocos(per[s]["fluxos"], 6):
                    self.assertTrue(g < len(ORDEM) and u < len(d["ufs"]) and loc < len(d["locais"]) and m < 4)
        self.assertTrue(d["meta"]["ficticio"])
        self.assertEqual(len(d["roubos"]), 27)

    def test_total_errado_interrompe_sem_tocar_no_painel(self):
        antes, conf = self.saida.read_bytes(), self.pasta / "EXP_TOTAIS_CONFERENCIA.csv"
        original = conf.read_text("latin-1")
        try:
            conf.write_text(original.replace(f"EXP_{self.anos[0]}.csv;{self.anos[0]};", f"EXP_{self.anos[0]}.csv;{self.anos[0]};9"), "latin-1")
            r = self.roda()
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("não batem", r.stderr)
            self.assertEqual(self.saida.read_bytes(), antes)
        finally:
            conf.write_text(original, "latin-1")


if __name__ == "__main__":
    unittest.main()
