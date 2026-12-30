/* ============================================================================
   Otimizar fotos: recorta, aplica o tratamento do site e gera AVIF, WebP e JPEG
   nas larguras 640, 1080 e 1600.

   Como usar no Windows (precisa do Node.js 20 ou mais novo, https://nodejs.org):
     1. Coloque as fotos do cliente em  ferramentas\originais\  com os nomes da
        tabela do LEIA-ME (hero.jpg, relogio-06.jpg, mod-bike.jpg, ...).
     2. Abra o Prompt de Comando dentro da pasta "ferramentas" e rode:
          npm install sharp
          node otimizar-fotos.mjs
     3. As fotos prontas aparecem em  site\midia\ .

   O recorte segue o começo do nome do arquivo:
     hero*      5:4 para o computador e 4:5 para o celular ("hero-retrato")
     relogio-*  3:2 em duotone (grafite + concreto)
     espaco-*   3:2
     mod-*      4:5
     equipe-*   4:5
   Se a foto for do modo CT, comece com "ct-" (ct-hero.jpg, ct-relogio-06.jpg).

   Cortou a pessoa? Diga onde está o assunto em originais\foco.json, em fração
   da largura e da altura (0 é esquerda/topo, 1 é direita/base):
     { "hero.jpg": [0.66, 0.5], "equipe-denise.jpg": [0.4, 0.3] }
   ========================================================================== */
import sharp from "sharp";
import { readdir, readFile, mkdir } from "node:fs/promises";
import { existsSync } from "node:fs";
import { join, dirname, parse } from "node:path";
import { fileURLToPath } from "node:url";

const AQUI = dirname(fileURLToPath(import.meta.url));
const ENTRADA = process.argv[2] || join(AQUI, "originais");
const SAIDA = process.argv[3] || join(AQUI, "..", "site", "midia");
const SO = process.argv[4]; // opcional: só os arquivos que começam com este texto

const LARGURAS = [640, 1080, 1600];
const DUOTONE = { sombra: [0x23, 0x26, 0x2b], luz: [0xe6, 0xe5, 0xe1] };

const regra = (nome) => {
  const n = nome.replace(/^ct-/, "");
  if (n.startsWith("hero")) return [{ sufixo: "", razao: 5 / 4 }, { sufixo: "-retrato", razao: 4 / 5 }];
  if (n.startsWith("relogio")) return [{ sufixo: "", razao: 3 / 2, duotone: true }];
  if (n.startsWith("mod") || n.startsWith("equipe")) return [{ sufixo: "", razao: 4 / 5 }];
  return [{ sufixo: "", razao: 3 / 2 }];
};

/* Ruído com distribuição normal, sempre igual para a mesma foto. */
function sorteio(semente) {
  let s = semente >>> 0;
  const r = () => ((s = Math.imul(s ^ (s >>> 15), 1 | s) + 0x6d2b79f5), ((s ^ (s >>> 14)) >>> 0) / 4294967296);
  return () => (r() + r() + r() + r() - 2) * 1.75;
}

/* Tratamento único: saturação 85%, contraste +8%, sombra levemente fria, grão fino.
   No duotone, a luminância vira uma rampa de grafite até concreto. */
function tratar(px, canais, { duotone }) {
  const n = px.length / canais;
  const grao = sorteio(n);
  let min = 0, max = 255;
  if (duotone) {
    const h = new Uint32Array(256);
    for (let i = 0; i < px.length; i += canais) h[Math.round(0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2])]++;
    let c = 0; for (min = 0; min < 255 && (c += h[min]) < n * 0.01; min++);
    c = 0; for (max = 255; max > 0 && (c += h[max]) < n * 0.01; max--);
  }
  for (let i = 0; i < px.length; i += canais) {
    let r = px[i], g = px[i + 1], b = px[i + 2];
    const l = 0.2126 * r + 0.7152 * g + 0.0722 * b;
    if (duotone) {
      let t = Math.min(1, Math.max(0, (l - min) / Math.max(1, max - min)));
      t = t * t * (3 - 2 * t) * 0.55 + t * 0.45 + grao() * 0.022;
      for (let k = 0; k < 3; k++) px[i + k] = Math.min(255, Math.max(0, DUOTONE.sombra[k] + (DUOTONE.luz[k] - DUOTONE.sombra[k]) * t));
      continue;
    }
    const s = (1 - l / 255) ** 2, ruido = grao() * 4;
    const f = (c) => ((l + (c - l) * 0.85 - 128) * 1.08 + 128) * 0.965 + 8;
    px[i] = Math.min(255, Math.max(0, f(r) - 5 * s + ruido));
    px[i + 1] = Math.min(255, Math.max(0, f(g) + ruido));
    px[i + 2] = Math.min(255, Math.max(0, f(b) + 7 * s + ruido));
  }
  return px;
}

async function gerar(arquivo, foco) {
  const nome = parse(arquivo).name;
  const base = sharp(join(ENTRADA, arquivo)).rotate().removeAlpha().toColourspace("srgb");
  const { data, info } = await base.toBuffer({ resolveWithObject: true });
  for (const { sufixo, razao, duotone } of regra(nome)) {
    let w = info.width, h = Math.round(w / razao);
    if (h > info.height) { h = info.height; w = Math.round(h * razao); }
    const lado = (total, corte, f) => Math.round(Math.min(total - corte, Math.max(0, total * f - corte / 2)));
    const left = lado(info.width, w, foco[0]), top = lado(info.height, h, foco[1]);
    if (w < 1080) console.log(`  aviso: ${arquivo} tem só ${w} px de largura útil; o ideal é 1600 ou mais`);
    for (const L of LARGURAS) {
      const { data: px, info: m } = await sharp(data).extract({ left, top, width: w, height: h })
        .resize(L, Math.round(L / razao), { kernel: "lanczos3" }).raw().toBuffer({ resolveWithObject: true });
      const pronta = () => sharp(tratar(Buffer.from(px), m.channels, { duotone }), { raw: { width: m.width, height: m.height, channels: m.channels } });
      const destino = join(SAIDA, `${nome}${sufixo}-${L}`);
      await Promise.all([
        pronta().avif({ quality: L > 1080 ? 52 : 58, effort: 4 }).toFile(destino + ".avif"),
        pronta().webp({ quality: L > 1080 ? 70 : 76, effort: 4 }).toFile(destino + ".webp"),
        pronta().jpeg({ quality: L > 1080 ? 72 : 78, mozjpeg: true }).toFile(destino + ".jpg"),
      ]);
    }
  }
  /* Capa que aparece quando o link é enviado no WhatsApp (1200 x 630). */
  if (/^(ct-)?hero$/.test(nome)) {
    const { data: px, info: m } = await sharp(data).resize(1200, 630, { fit: "cover" }).raw().toBuffer({ resolveWithObject: true });
    await sharp(tratar(px, m.channels, {}), { raw: { width: 1200, height: 630, channels: m.channels } })
      .jpeg({ quality: 78, mozjpeg: true }).toFile(join(SAIDA, nome.replace("hero", "capa-whatsapp") + ".jpg"));
  }
  console.log("pronta:", nome);
}

await mkdir(SAIDA, { recursive: true });
if (!existsSync(ENTRADA)) { console.log("Crie a pasta", ENTRADA, "e coloque as fotos nela."); process.exit(1); }
const focos = existsSync(join(ENTRADA, "foco.json")) ? JSON.parse(await readFile(join(ENTRADA, "foco.json"), "utf8")) : {};
const fotos = (await readdir(ENTRADA)).filter((f) => /\.(jpe?g|png|webp|avif|tiff?)$/i.test(f) && (!SO || f.startsWith(SO)));
console.log(fotos.length, "foto(s) para otimizar");
for (const f of fotos) await gerar(f, focos[f] || [0.5, 0.5]);
console.log("Terminou. Confira a pasta", SAIDA);
