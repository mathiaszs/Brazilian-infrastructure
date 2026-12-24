"""Imita a API do Comex Stat com números inventados, para testar sem internet.

Copia o comportamento real que mais importa: mês e ano são filtrados separadamente,
então um período que cruza a virada do ano volta vazio ou pela metade.
"""
import random

ROTAS = {
    "exp": [  # posição NCM, US$/kg, US$ por mês, estado, unidade da Receita, via
        ("7108", 105000, 300e6, "Minas Gerais", "0817600 - AEROPORTO INTERNACIONAL DE SAO PAULO/GUARULHOS", "AEREA"),
        ("7108", 105000, 90e6, "Bahia", "0817600 - AEROPORTO INTERNACIONAL DE SAO PAULO/GUARULHOS", "AEREA"),
        ("1201", 0.42, 2500e6, "Mato Grosso", "0817800 - PORTO DE SANTOS", "MARITIMA"),
        ("1201", 0.42, 900e6, "Mato Grosso", "0217802 - IRF - BARCARENA", "MARITIMA"),
        ("2601", 0.09, 1200e6, "Pará", "0317903 - IRF SAO LUIS", "MARITIMA"),
        ("8703", 11, 200e6, "São Paulo", "1017500 - ALF - URUGUAIANA", "RODOVIARIA"),
        ("8802", 1500, 250e6, "São Paulo", "0812000 - SAO JOSE DOS CAMPOS", "MEIOS PROPRIOS"),
        ("0901", 5, 3000, "Acre", "0817800 - PORTO DE SANTOS", "MARITIMA"),            # abaixo do piso
        ("2710", 0.6, 30e6, "Não Declarada", "0817800 - PORTO DE SANTOS", "MARITIMA"),
    ],
    "imp": [
        ("3002", 1500, 400e6, "São Paulo", "0817600 - AEROPORTO INTERNACIONAL DE SAO PAULO/GUARULHOS", "AEREA"),
        ("8542", 700, 500e6, "Amazonas", "0227700 - AEROPORTO EDUARDO GOMES", "AEREA"),
        ("2716", None, 120e6, "Paraná", "0917500 - ALF - FOZ DO IGUACU", "CONDUTO/REDE DE TRANSMISSAO"),
        ("3104", 0.35, 600e6, "Mato Grosso", "0917800 - PORTO DE PARANAGUA", "MARITIMA"),
        ("8471", 90, 25e6, "Ceará", "8888888 - UNIDADE NOVA", "MARITIMA"),              # sem lugar no mapa
        ("8471", 90, 5e6, "Ceará", "9999999 - NAO INFORMADO", "MARITIMA"),
    ],
}
PAISES = ["China", "Estados Unidos", "Argentina", "Suíça", "Países Baixos (Holanda)", "Japão", "Chile", "Índia", "Alemanha", "Itália"]
CAMPOS = {"heading": "headingCode", "state": "state", "urf": "urf", "via": "via", "country": "country"}


class ApiFalsa:
    def __init__(self, ultimo, anos=8, semente=7):
        self.ultimo, self.pedidos, self.estraga = ultimo, [], None
        rnd = random.Random(semente)
        self.linhas = {"exp": [], "imp": []}
        for s, rotas in ROTAS.items():
            for ano in range(ultimo[0] - anos + 1, ultimo[0] + 1):
                for mes in range(1, (ultimo[1] if ano == ultimo[0] else 12) + 1):
                    for ncm, preco, valor, uf, urf, via in rotas:
                        for pais in rnd.sample(PAISES, 3):
                            v = int(valor / 3 * rnd.uniform(.7, 1.3))
                            self.linhas[s].append({"year": ano, "month": mes, "headingCode": ncm, "state": uf, "urf": urf, "via": via,
                                                   "country": pais, "v": v, "kg": int(v / preco) if preco else 0})

    def consulta(self, sentido, ano, m1, m2, detalhes=(), por_mes=False):
        self.pedidos.append((sentido, ano, m1, m2, detalhes, por_mes))
        return self.periodo_cru(sentido, (ano, m1), (ano, m2), detalhes, por_mes)

    def periodo_cru(self, sentido, de, ate, detalhes=(), por_mes=False):
        """O que a API devolveria para um período qualquer, com o mesmo defeito da verdadeira."""
        soma = {}
        for r in self.linhas[sentido]:
            if de[0] <= r["year"] <= ate[0] and de[1] <= r["month"] <= ate[1]:
                c = (r["year"],) + ((r["month"],) if por_mes else ()) + tuple(r[CAMPOS[d]] for d in detalhes)
                t = soma.setdefault(c, [0, 0])
                t[0] += r["v"]
                t[1] += r["kg"]
        linhas = []
        for c, (v, kg) in soma.items():
            nomes = ["year"] + (["monthNumber"] if por_mes else []) + [CAMPOS[d] for d in detalhes]
            linha = dict(zip(nomes, c)) | {"metricFOB": str(v), "metricKG": str(kg)}
            linha["year"] = str(linha["year"])
            if por_mes:
                linha["monthNumber"] = f"{linha['monthNumber']:02}"
            linhas.append(linha)
        return linhas[:-1] if self.estraga and self.estraga in detalhes and len(linhas) > 1 else linhas
