#!/usr/bin/env python3
"""Prepara as fotos de um cliente: recorte, tratamento de cor único e todos os tamanhos.

    pip install pillow
    python fotos.py originais ../site/assets/img

Na pasta "originais", dê às fotos os nomes que o SITE usa: hero, m1, m2, m3, m4,
reformer, cadillac, chair, barrel, e1, e2, e3, p1 (p2, p3...). Aceita jpg, png, webp.
Para o preview do WhatsApp, coloque uma foto chamada "og"; sem ela, usa a hero.
Para processar só algumas: python fotos.py originais saida hero m1
"""
import sys
from pathlib import Path
from PIL import Image, ImageEnhance, ImageOps

# As pontas do tratamento: use as mesmas cores de SITE.cores (ink e surface).
SOMBRA, LUZ = "#17201B", "#F7F7F4"
COR = 0.50        # quanto da cor original fica (0 = preto e branco, 1 = original)
TINTA = 0.38      # quanto do tom pedra/grafite entra
LUZ_MEDIA = 118   # brilho médio de todas as fotos (0 a 255): é o que as une

# proporção (largura / altura) e ponto de interesse (x, y de 0 a 1) de cada foto
PROPORCAO = {"hero": 2/3, "e1": 5/4, "e2": 1, "e3": 4/5, "og": 1200/630}
FOCO = {}
BRILHO = {"hero": 78, "m1": 88, "m3": 84, "p1": 84}   # correção por foto; o herói é mais escuro para o título ler bem

# largura: qualidade AVIF. As maiores vão para telas densas, que toleram mais compressão.
LARGURAS = {480: 50, 768: 48, 1200: 39, 1800: 38}


def tratar(im, nome):
    im = ImageOps.autocontrast(im, cutoff=(0.5, 0.5), preserve_tone=True)
    cinza = im.convert("L")
    media = sum(i * n for i, n in enumerate(cinza.histogram())) / (im.width * im.height)
    alvo = BRILHO.get(nome, LUZ_MEDIA)
    # gama limitada: aproxima o brilho das fotos sem estourar nem lavar
    from math import log
    g = max(0.68, min(1.45, log(max(alvo, 1) / 255) / log(max(min(media, 250), 5) / 255)))
    im = im.point([round(255 * (i / 255) ** g) for i in range(256)] * 3)
    tons = ImageOps.colorize(im.convert("L"), SOMBRA, LUZ, mid="#7E857D")
    return Image.blend(ImageEnhance.Color(im).enhance(COR), tons, TINTA)


def recortar(im, nome):
    prop = PROPORCAO.get(nome, 3/4 if nome.startswith("p") else 4/5)
    return ImageOps.fit(im, (im.width, round(im.width / prop)) if im.width / im.height < prop
                        else (round(im.height * prop), im.height), Image.LANCZOS,
                        centering=FOCO.get(nome, (0.5, 0.5)))


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    origem, saida, so = Path(sys.argv[1]), Path(sys.argv[2]), set(sys.argv[3:])
    saida.mkdir(parents=True, exist_ok=True)
    fotos = {f.stem: f for f in sorted(origem.iterdir()) if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")}
    if "og" not in fotos and "hero" in fotos:
        fotos["og"] = fotos["hero"]
    for nome, arq in fotos.items():
        if so and nome not in so:
            continue
        im = tratar(recortar(ImageOps.exif_transpose(Image.open(arq)).convert("RGB"), nome), nome)
        if nome == "og":
            im = im.resize((1200, 630), Image.LANCZOS)
            im.save(saida / "og.jpg", quality=80, optimize=True, progressive=True)
            print(f"og.jpg {(saida / 'og.jpg').stat().st_size // 1024} KB")
            continue
        pesos = []
        for w, q in LARGURAS.items():
            v = im if im.width <= w else im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
            v.save(saida / f"{nome}-{w}.avif", quality=q, speed=4)
            v.save(saida / f"{nome}-{w}.webp", quality=68, method=6)
            pesos.append(f"{w}: {(saida / f'{nome}-{w}.avif').stat().st_size // 1024} KB")
        print(nome, f"original {im.width}px |", ", ".join(pesos))


if __name__ == "__main__":
    main()
