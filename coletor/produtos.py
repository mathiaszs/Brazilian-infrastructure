"""Grupos de produtos do painel, definidos por prefixo do código NCM.

Vale sempre o prefixo mais longo: 7108 (ouro) vence 71 (pedras e joias).
Para criar um grupo novo, acrescente uma linha em GRUPOS e rode coletar.py.

Armas e munições (93), explosivos (36), papel-moeda (4907) e material radioativo
(2612 e 2844) ficam em "Demais produtos" de propósito: o painel não destaca esse
tipo de carga.
"""

# id, nome no painel, forma com artigo ("71% do ouro"), prefixos NCM
GRUPOS = [
    ("ouro", "Ouro", "do ouro", "7108"),
    ("joias", "Pedras preciosas e joias", "das pedras preciosas e joias", "71"),
    ("metais_preciosos", "Prata, platina e outros metais nobres", "da prata, platina e outros metais nobres",
     "7106 7107 7109 7110 7111 7112 7115"),
    ("arte", "Obras de arte e antiguidades", "das obras de arte e antiguidades", "97"),
    ("aeronaves", "Aviões, helicópteros e peças", "dos aviões, helicópteros e peças", "88 840710 840910 841111 841112 841121 841122 841191"),
    ("medicamentos", "Medicamentos e vacinas", "dos medicamentos e vacinas", "30"),
    ("eletronicos", "Celulares, computadores e chips", "dos celulares, computadores e chips",
     "8471 8473 8517 8518 8519 8521 8522 8523 8524 8525 8526 8527 8528 8529 8532 8533 8534 8540 8541 8542"),
    ("instrumentos", "Equipamentos médicos, ópticos e relógios", "dos equipamentos médicos, ópticos e relógios", "90 91"),
    ("cosmeticos", "Perfumes e cosméticos", "dos perfumes e cosméticos", "33"),
    ("defensivos", "Defensivos agrícolas", "dos defensivos agrícolas", "3808"),
    ("cigarros", "Tabaco e cigarros", "do tabaco e dos cigarros", "24"),
    ("cafe", "Café", "do café", "0901 210111 210112"),
    ("maquinas", "Máquinas e equipamentos elétricos", "das máquinas e equipamentos elétricos", "84 85"),
    ("veiculos", "Veículos e autopeças", "dos veículos e autopeças", "87"),
    ("navios", "Navios, plataformas e trens", "dos navios, plataformas e trens", "86 89"),
    ("roupas", "Tecidos, roupas e calçados", "dos tecidos, roupas e calçados",
     "41 42 43 50 51 52 53 54 55 56 57 58 59 60 61 62 63 64 65"),
    ("algodao", "Algodão", "do algodão", "5201"),
    ("carnes", "Carnes", "das carnes", "02 1601 1602"),
    ("soja", "Soja, farelo e óleo", "da soja, do farelo e do óleo", "1201 1507 2304"),
    ("graos", "Milho, trigo e outros grãos", "do milho, trigo e outros grãos", "10"),
    ("acucar", "Açúcar e etanol", "do açúcar e do etanol", "1701 1703 2207"),
    ("alimentos", "Outros alimentos e bebidas", "dos outros alimentos e bebidas",
     "01 03 04 05 06 07 08 09 11 12 13 14 15 16 17 18 19 20 21 22 23"),
    ("niobio", "Nióbio e ferroligas", "do nióbio e das ferroligas", "7202 261590"),
    ("minerio_ferro", "Minério de ferro", "do minério de ferro", "2601"),
    ("outros_minerios", "Cobre, lítio e outros minérios", "do cobre, do lítio e de outros minérios", "26 253090"),
    ("metais", "Aço, alumínio e outros metais", "do aço, do alumínio e de outros metais",
     "72 73 74 75 76 78 79 80 81 82 83"),
    ("petroleo", "Petróleo bruto", "do petróleo bruto", "2709"),
    ("combustiveis", "Combustíveis, gás e energia", "dos combustíveis, do gás e da energia", "27"),
    ("celulose", "Celulose e papel", "da celulose e do papel", "47 48"),
    ("madeira", "Madeira e móveis", "da madeira e dos móveis", "44 45 46 9401 9403"),
    ("fertilizantes", "Fertilizantes", "dos fertilizantes", "31"),
    ("quimicos", "Químicos, plásticos e borracha", "dos químicos, plásticos e borracha",
     "28 29 32 34 35 37 38 39 40"),
    ("demais", "Demais produtos", "dos demais produtos", ""),
]
# Material radioativo sai de "outros minérios" e de "químicos".
EXCECOES = {"2612": "demais", "2844": "demais"}

ORDEM = [g[0] for g in GRUPOS]
_PREFIXOS = {p: gid for gid, _, _, ps in GRUPOS for p in ps.split()} | EXCECOES
_TAMANHOS = sorted({len(p) for p in _PREFIXOS}, reverse=True)
_memoria = {}


def grupo_de(ncm):
    """Grupo de um código NCM de 8 dígitos (aceita sem o zero à esquerda)."""
    if ncm not in _memoria:
        cod = ncm.zfill(8)
        _memoria[ncm] = next((_PREFIXOS[cod[:t]] for t in _TAMANHOS if cod[:t] in _PREFIXOS), "demais")
    return _memoria[ncm]
