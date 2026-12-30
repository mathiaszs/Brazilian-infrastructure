/* Painel de fluxos: lê window.GEO (geo.js) e window.DADOS (dados.js) e desenha tudo.
   Sem dependências. O formato de dados.js está descrito em coletor/montagem.py. */
(() => {
"use strict";
const G = window.GEO, D = window.DADOS;
const $ = id => document.getElementById(id);

if (!D || !G) {
  $("achado").textContent = "Faltam os dados do painel";
  $("resumo").textContent = "O arquivo painel/dados.js não foi encontrado. Na pasta do projeto, rode: python3 coletar.py";
  return;
}

/* ---------- Nomes e formatos ---------- */

const UF_NOME = { AC: "Acre", AL: "Alagoas", AM: "Amazonas", AP: "Amapá", BA: "Bahia", CE: "Ceará", DF: "Distrito Federal", ES: "Espírito Santo", GO: "Goiás", MA: "Maranhão", MG: "Minas Gerais", MS: "Mato Grosso do Sul", MT: "Mato Grosso", PA: "Pará", PB: "Paraíba", PE: "Pernambuco", PI: "Piauí", PR: "Paraná", RJ: "Rio de Janeiro", RN: "Rio Grande do Norte", RO: "Rondônia", RR: "Roraima", RS: "Rio Grande do Sul", SC: "Santa Catarina", SE: "Sergipe", SP: "São Paulo", TO: "Tocantins", ND: "Estado não informado" };
const POR_MODAL = { agua: "por mar e rio", ar: "de avião", terra: "por terra", outros: "por outros meios" };
const LOCAIS = D.locais.map(([id, nome, curto, tipo, uf, lat, lon]) => ({ id, nome, curto, tipo, uf, lat, lon }));
const ND_LOCAL = LOCAIS.findIndex(l => l.id === "nd"), ND_UF = D.ufs.indexOf("ND");
const nomeUf = i => UF_NOME[D.ufs[i]];

const nbsp = "\u00a0";
const casas = n => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: n });
const F = [casas(0), casas(1)], centavos = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const curto = x => F[x < 10 ? 1 : 0].format(x);           // 9,4 mas 94
const dinheiro = v => "US$" + nbsp + (v >= 1e9 ? (v >= 1e11 ? F[0] : F[1]).format(v / 1e9) + nbsp + "bi" : v >= 1e6 ? curto(v / 1e6) + nbsp + "mi" : v >= 1e3 ? curto(v / 1e3) + nbsp + "mil" : F[0].format(v));
const peso = k => k >= 1e9 ? curto(k / 1e9) + nbsp + "mi" + nbsp + "t" : k >= 1e6 ? curto(k / 1e6) + nbsp + "mil" + nbsp + "t" : k >= 1e3 ? curto(k / 1e3) + nbsp + "t" : F[0].format(k) + nbsp + "kg";
const quilo = x => "US$" + nbsp + (x >= 1e4 ? curto(x / 1e3) + nbsp + "mil" : x < 10 ? centavos.format(x) : F[0].format(x));
const pct = x => x >= .0995 ? F[0].format(x * 100) + "%" : x >= .001 ? F[1].format(x * 100) + "%" : x > 0 ? "<" + nbsp + "0,1%" : "0%";
const variacao = (v, a) => a > 0 ? (v / a - 1) : null;
const sinal = x => x === null ? "novo" : (x > 0 ? "+" : x < 0 ? "−" : "") + F[Math.abs(x) < .1 ? 1 : 0].format(Math.abs(x) * 100) + "%";

/* Cria elemento HTML. Todo texto entra por textContent, nunca como marcação. */
function h(tag, props = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "style") e.style.cssText = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...filhos.filter(f => f !== null && f !== undefined));
  return e;
}
function s(tag, props = {}, texto) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(props)) if (v !== null && v !== undefined) e.setAttribute(k, v);
  if (texto !== undefined) e.textContent = texto;
  return e;
}

/* ---------- Estado e leitura dos dados ---------- */

const estado = { sentido: "exp", produto: -1, modal: -1, periodo: D.periodos[0].id, foco: null, roubo: false, ordem: "quilo", colunaTabela: "v" };
const abertos = { produtos: false, fluxos: 12, listas: {} };
const exporta = () => estado.sentido === "exp";
const periodo = () => D.periodos.find(p => p.id === estado.periodo);

const memoria = {};
function fluxos() {
  const chave = estado.periodo + estado.sentido;
  if (!memoria[chave]) {
    const a = D.dados[estado.periodo][estado.sentido].fluxos, r = [];
    for (let i = 0; i < a.length; i += 6) r.push({ p: a[i], u: a[i + 1], l: a[i + 2], m: a[i + 3], v: a[i + 4] * 1000, vk: temPeso(a[i]) ? a[i + 4] * 1000 : 0, k: temPeso(a[i]) ? a[i + 5] : 0 });
    memoria[chave] = r;
  }
  return memoria[chave];
}
/* Fluxos dentro dos filtros; com foco, só os que passam pelo estado ou local escolhido. */
function recorte(comFoco = true) {
  const { produto: p, modal: m, foco } = estado;
  return fluxos().filter(f => (p < 0 || f.p === p) && (m < 0 || f.m === m) && (!comFoco || !foco || f[foco.t] === foco.i));
}
/* Total exato (sem o corte dos fluxos pequenos). qual: "totais" ou "antes".
   vk é o valor só do que tem peso: energia elétrica entra em v, mas não no valor por quilo. */
const temPeso = p => !D.produtos[p].semPeso;
function total(p = estado.produto, m = estado.modal, qual = "totais") {
  const a = D.dados[estado.periodo][estado.sentido][qual], t = { v: 0, k: 0, vk: 0 };
  for (let i = 0; i < a.length; i += 4) if ((p < 0 || a[i] === p) && (m < 0 || a[i + 1] === m)) {
    t.v += a[i + 2];
    if (temPeso(a[i])) { t.vk += a[i + 2]; t.k += a[i + 3]; }
  }
  return t;
}
/* Roubos de carga no período: { faixa, total: [casos, variação], uf: { SP: [casos, variação, meses sem dado] } }.
   Casos é null quando o estado não informou nenhum mês, o que é diferente de zero. */
const roubos = () => D.roubos[estado.periodo];
/* O Ministério da Justiça às vezes publica um mês depois do MDIC; aí os 12 meses dos roubos são outros. */
const roubosEmDia = () => roubos().faixa === periodo().faixa;
const CORES_ROUBO = [["r3", 1000, "mil ou mais"], ["r2", 100, "100 a 999"], ["r1", 0, "menos de 100"], ["r0", null, "sem dados"]];
const corRoubo = casos => CORES_ROUBO.find(([, min]) => min === null || (casos !== null && casos >= min))[0];

function soma(linhas, chave) {
  const mapa = new Map();
  for (const f of linhas) {
    const c = chave(f);
    let g = mapa.get(c);
    if (!g) mapa.set(c, g = { c, u: f.u, l: f.l, p: f.p, m: f.m, v: 0, k: 0, vk: 0, modais: [0, 0, 0, 0] });
    g.v += f.v; g.k += f.k; g.vk += f.vk; g.modais[f.m] += f.v;
  }
  const r = [...mapa.values()].sort((a, b) => b.v - a.v);
  for (const g of r) g.modal = D.modais[g.modais.indexOf(Math.max(...g.modais))].id;
  return r;
}

/* Nome de um local dentro de uma frase: ["O Porto de Santos", "pelo Porto de Santos", "escoa"].
   Vale para os nomes de coletor/locais.csv, que sempre começam com uma destas palavras.
   O que está entre parênteses no nome só aparece na tabela e na dica do mapa. */
const ARTIGO = { Porto: "o", Portos: "os", Aeroporto: "o", Terminal: "o", Fronteira: "a", "Alfândega": "a", "Alfândegas": "as" };
function naFrase(l) {
  const art = ARTIGO[l.nome.split(" ")[0]], nome = l.nome.replace(/ \(.*\)/, "").replace(/^(Portos|Fronteira|Alfândegas?) /, x => x.toLowerCase());
  return [`${art[0].toUpperCase()}${art.slice(1)} ${nome}`, `pel${art} ${nome}`, (exporta() ? "escoa" : "recebe") + (art.endsWith("s") ? "m" : "")];
}
function objeto() {
  const { produto: p, modal: m } = estado;
  return (p < 0 ? (m < 0 ? "de tudo que o Brasil " : "do que o Brasil ") : D.produtos[p].de + " que o Brasil ") + (exporta() ? "exporta" : "importa") + (m < 0 ? "" : " " + POR_MODAL[D.modais[m].id]);
}

/* ---------- Título ---------- */

function desenhaTitulo() {
  const linhas = recorte(), geral = total(), foco = estado.foco, per = periodo();
  const somaDe = c => linhas.reduce((t, f) => t + f[c], 0), v = foco ? somaDe("v") : geral.v, k = foco ? somaDe("k") : geral.k, vk = foco ? somaDe("vk") : geral.vk;
  let titulo;
  if (!geral.v) titulo = "Nada registrado com esses filtros";
  else if (foco && foco.t === "u") {
    const saida = soma(linhas, f => f.l)[0];
    const oque = estado.produto < 0 ? "" : " de " + D.produtos[estado.produto].nome.toLowerCase();
    titulo = v ? `${nomeUf(foco.i)} ${exporta() ? "exporta" : "importa"} ${dinheiro(v)}${oque}` + (saida && saida.l !== ND_LOCAL ? `, ${pct(saida.v / v)} ${naFrase(LOCAIS[saida.l])[1]}` : "")
      : `${nomeUf(foco.i)} não aparece nesses filtros`;
  } else {
    const g = foco ? { l: foco.i, v } : soma(linhas, f => f.l)[0] || { l: ND_LOCAL, v: geral.v };
    if (g.l !== ND_LOCAL) {
      const [local, , verbo] = naFrase(LOCAIS[g.l]);
      titulo = `${local} ${verbo} ${pct(g.v / geral.v)} ${objeto()}`;
    } else titulo = `Não dá para saber por onde ${exporta() ? "sai" : "entra"} ${pct(g.v / geral.v)} ${objeto()}`;
  }
  $("achado").textContent = titulo;

  const r = $("resumo");
  r.replaceChildren();
  if (geral.v) {
    r.append(h("strong", {}, dinheiro(v)), ...(k ? [" e ", h("strong", {}, peso(k))] : []), `, de ${per.faixa}.`);
    if (!foco) {
      const x = variacao(geral.v, total(undefined, undefined, "antes").v);
      if (x !== null) r.append(` O valor ${Math.abs(x) < .005 ? "ficou estável" : (x > 0 ? "subiu " : "caiu ") + sinal(x).slice(1)} em relação ${per.antes}.`);
    }
    if (k) r.append(` Cada quilo vale, em média, ${quilo(vk / k)}.`);
  }
  $("limpa").hidden = !foco;
}

/* ---------- Listas ao lado do mapa ---------- */

function bloco(titulo, itens, base, id, extra) {
  const lim = abertos.listas[id] ? Infinity : 6, maior = itens[0]?.v || 1;
  const b = h("section", { class: "bloco" }, h("h2", {}, titulo));
  for (const it of itens.slice(0, lim)) {
    b.append(h(it.acao ? "button" : "div", { class: "item", type: it.acao ? "button" : null, onclick: it.acao, title: it.acao ? it.dica : null },
      h("span", { class: "nome" }, it.nome),
      h("span", { class: "val" }, dinheiro(it.v), " ", h("small", {}, pct(it.v / base))),
      h("span", { class: "trilho", "aria-hidden": "true" }, h("i", { class: it.cor || "b-neutro", style: `width:${Math.max(.4, it.v / maior * 100)}%` }))));
  }
  if (!itens.length) b.append(h("p", { class: "nota" }, "Nada acima de US$ 100 mil nesse recorte."));
  if (itens.length > 6) b.append(h("button", { type: "button", class: "mais", "aria-expanded": String(!!abertos.listas[id]), onclick: () => { abertos.listas[id] = !abertos.listas[id]; desenhaListas(); } }, abertos.listas[id] ? "Mostrar menos" : `Mostrar todos os ${itens.length}`));
  if (extra) b.append(h("p", { class: "nota" }, extra));
  return b;
}

function desenhaListas() {
  const linhas = recorte(), foco = estado.foco, base = foco ? linhas.reduce((t, f) => t + f.v, 0) : total().v;
  const alvo = $("listas"), partes = [];
  if (!base) return alvo.replaceChildren();
  partes.push(blocoModais());
  if (foco?.t !== "l") partes.push(bloco(exporta() ? "Por onde sai" : "Por onde entra",
    soma(linhas, f => f.l).filter(g => g.l !== ND_LOCAL).map(g => ({ nome: LOCAIS[g.l].curto, v: g.v, cor: "b-" + g.modal, dica: "Ver só " + LOCAIS[g.l].nome, acao: () => focaEm("l", g.l) })), base, "l"));
  if (foco?.t !== "u") partes.push(bloco(exporta() ? "De que estado vem" : "Para que estado vai",
    soma(linhas, f => f.u).filter(g => g.u !== ND_UF).map(g => ({ nome: nomeUf(g.u), v: g.v, dica: "Ver só " + nomeUf(g.u), acao: () => focaEm("u", g.u) })), base, "u"));
  if (foco && estado.produto < 0) partes.push(bloco(foco.t === "l" ? "O que passa por aqui" : exporta() ? "O que vende" : "O que compra",
    soma(linhas, f => f.p).map(g => ({ nome: D.produtos[g.p].nome, v: g.v, cor: "b-" + g.modal, dica: "Ver no mapa", acao: () => escolheProduto(g.p) })), base, "p"));
  if (!foco) {
    const a = D.dados[estado.periodo][estado.sentido].paises, itens = [];
    for (let i = 0; i < a.length; i += 4) if (a[i] === estado.produto && a[i + 1] === estado.modal) itens.push({ nome: D.paises[a[i + 2]], v: a[i + 3] * 1000 });
    partes.push(bloco(exporta() ? "Para que país vai" : "De que país vem", itens, base, "c"));
  }
  alvo.replaceChildren(...partes);
}

/* Valor e peso divididos por tipo de transporte. Serve também de legenda das cores. */
function blocoModais() {
  const linhas = recorteSemModal(), v = [0, 0, 0, 0], k = [0, 0, 0, 0];
  for (const f of linhas) { v[f.m] += f.v; k[f.m] += f.k; }
  const pilha = (nome, x) => {
    const t = x.reduce((a, b) => a + b, 0) || 1;
    const frases = D.modais.map((m, i) => x[i] ? `${m.nome} ${pct(x[i] / t)}` : "").filter(Boolean).join(", ");
    return [h("span", {}, nome), h("div", { class: "pilha", role: "img", "aria-label": `${nome}: ${frases}`, title: frases },
      ...D.modais.map((m, i) => {
        const p = x[i] / t, cabe = p > .13;
        if (p < .002) return null;          // fina demais para enxergar; continua no texto da dica
        return h("i", { class: `b-${m.id}${cabe ? "" : " fino"}${estado.modal >= 0 && estado.modal !== i ? " apagada" : ""}`, style: `flex:${p} 1 0` }, cabe ? pct(p) : "");
      }))];
  };
  const ar = v[1] / (v.reduce((a, b) => a + b, 0) || 1), arK = k[1] / (k.reduce((a, b) => a + b, 0) || 1);
  return h("section", { class: "bloco" }, h("h2", {}, "Como viaja"),
    h("div", { class: "pilhas" }, ...pilha("Valor", v), ...(k.some(Boolean) ? pilha("Peso", k) : [])),
    ar > .005 && ar > arK * 1.5 ? h("p", { class: "nota" }, `De avião vai ${pct(arK)} do peso e ${pct(ar)} do valor.`) : null);
}
function recorteSemModal() {
  const { foco, produto } = estado;
  if (foco) return fluxos().filter(f => (produto < 0 || f.p === produto) && f[foco.t] === foco.i);
  const a = D.dados[estado.periodo][estado.sentido].totais, r = [];
  for (let i = 0; i < a.length; i += 4) if (produto < 0 || a[i] === produto) r.push({ m: a[i + 1], v: a[i + 2], k: temPeso(a[i]) ? a[i + 3] : 0 });
  return r;
}

/* ---------- Mapa ---------- */

const svg = $("mapa"), dica = $("dica"), RAD = Math.PI / 180;
/* Policônica com meridiano central 54°O; a mesma conta está em coletor/geografia.py. */
function projeta(lon, lat) {
  const fi = lat * RAD, dl = (lon + 54) * RAD, [x0, y1, esc] = G.proj;
  let x = dl, y = 0;
  if (Math.abs(fi) > 1e-9) {
    const e = dl * Math.sin(fi), cot = 1 / Math.tan(fi);
    x = cot * Math.sin(e);
    y = fi + cot * (1 - Math.cos(e));
  }
  return [(x - x0) * esc, (y1 - y) * esc];
}
for (const l of LOCAIS) l.xy = projeta(l.lon, l.lat);
const UFS = D.ufs.map(u => G.ufs[u] || null);

const GRADE = [];
for (let lat = -40; lat <= 20; lat += 10) GRADE.push({ txt: lat ? `${Math.abs(lat)}°${lat < 0 ? "S" : "N"}` : "0°", lat, pts: Array.from({ length: 41 }, (_, i) => projeta(-90 + i * 2, lat)) });
for (let lon = -90; lon <= -10; lon += 10) GRADE.push({ txt: `${-lon}°O`, lon, pts: Array.from({ length: 41 }, (_, i) => projeta(lon, -50 + i * 2)) });
const VIZINHOS = [["Argentina", -64.5, -31.5], ["Paraguai", -59.3, -22.6], ["Bolívia", -64.6, -17], ["Peru", -74.5, -11.8], ["Colômbia", -72.6, 3], ["Venezuela", -65.5, 6.8], ["Uruguai", -56, -32.9], ["Chile", -71, -31], ["Guiana", -59, 6], ["Suriname", -56, 4.6]].map(([n, lon, lat]) => [n, ...projeta(lon, lat)]);
const OCEANO = projeta(-34.5, -24);

const zoom = { k: 1, x: 0, y: 0 };
let W = 0, H = 0, esc = 1, ox = 0, oy = 0, vista = null;
const tela = ([x, y]) => [(x * esc + ox) * zoom.k + zoom.x, (y * esc + oy) * zoom.k + zoom.y];

const camadaBase = s("g"), camadaRotas = s("g"), camadaNos = s("g"), camadaTexto = s("g");
{
  camadaBase.append(s("path", { class: "grade", d: GRADE.map(g => "M" + g.pts.map(p => p.map(n => n.toFixed(1)).join(" ")).join("L")).join("") }), s("path", { class: "vizinho", d: G.vizinhos }));
  for (const [u, g] of Object.entries(G.ufs)) camadaBase.append(s("path", { class: "uf", d: g.d, "data-u": D.ufs.indexOf(u) }));
  const riscado = s("pattern", { id: "riscado", width: 7, height: 7, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
  riscado.append(s("rect", { class: "r1", width: 7, height: 7 }), s("rect", { class: "risco-fundo", width: 2, height: 7 }));
  svg.append(riscado, camadaBase, camadaRotas, camadaTexto, camadaNos);
}

function mede() {
  W = svg.clientWidth; H = svg.clientHeight;
  const cel = W < 640, m = cel ? [8, 30, 12, 12] : [40, Math.max(70, W * .13), 34, 26];
  const lw = W - m[0] - m[1], lh = H - m[2] - m[3];
  esc = Math.min(lw / G.largura, lh / G.altura);
  ox = m[0] + (lw - G.largura * esc) / 2;
  oy = m[2] + (lh - G.altura * esc) / 2;
}
function prendeZoom() {
  const folga = .35;
  zoom.k = Math.min(9, Math.max(1, zoom.k));
  if (zoom.k === 1) { zoom.x = zoom.y = 0; return; }
  zoom.x = Math.min(W * folga, Math.max(W * (1 - folga) - W * zoom.k, zoom.x));
  zoom.y = Math.min(H * folga, Math.max(H * (1 - folga) - H * zoom.k, zoom.y));
}
function aproxima(fator, cx = W / 2, cy = H / 2) {
  const k0 = zoom.k;
  zoom.k = fator ? Math.min(9, Math.max(1, k0 * fator)) : 1;
  zoom.x = cx - (cx - zoom.x) * zoom.k / k0;
  zoom.y = cy - (cy - zoom.y) * zoom.k / k0;
  prendeZoom();
  desenhaMapa();
}

/* Fita curva que afina da origem para o destino: mostra o sentido sem precisar de seta. */
function fita([x0, y0], [x1, y1], larg) {
  const dx = x1 - x0, dy = y1 - y0, dist = Math.hypot(dx, dy) || 1, curva = .17;
  const cx = (x0 + x1) / 2 + dy * curva, cy = (y0 + y1) / 2 - dx * curva, n = 18, a = [], b = [], meio = [];
  for (let i = 0; i <= n; i++) {
    const t = i / n, q = 1 - t;
    const x = q * q * x0 + 2 * q * t * cx + t * t * x1, y = q * q * y0 + 2 * q * t * cy + t * t * y1;
    let tx = 2 * q * (cx - x0) + 2 * t * (x1 - cx), ty = 2 * q * (cy - y0) + 2 * t * (y1 - cy);
    const c = Math.hypot(tx, ty) || 1, w = Math.max(.45, larg * (1 - .72 * t) / 2);
    tx /= c; ty /= c;
    a.push(`${(x - ty * w).toFixed(1)} ${(y + tx * w).toFixed(1)}`);
    b.push(`${(x + ty * w).toFixed(1)} ${(y - tx * w).toFixed(1)}`);
    meio.push(`${x.toFixed(1)} ${y.toFixed(1)}`);
  }
  return { d: `M${a.join("L")}L${b.reverse().join("L")}Z`, meio: "M" + meio.join("L"), dist };
}

const MAX_ROTAS = 70;
function preparaMapa() {
  /* Pontos e estados somam o mesmo que as listas ao lado; as faixas precisam das duas pontas conhecidas. */
  const linhas = recorte(), comLocal = linhas.filter(f => f.l !== ND_LOCAL), comUf = linhas.filter(f => f.u !== ND_UF);
  const rotas = soma(comLocal.filter(f => f.u !== ND_UF), f => f.u * 1000 + f.l), nos = soma(comLocal, f => f.l), ufs = new Map(soma(comUf, f => f.u).map(g => [g.u, g]));
  vista = { rotas: rotas.slice(0, MAX_ROTAS), nos: nos.slice(0, 45), ufs, base: estado.foco ? linhas.reduce((t, f) => t + f.v, 0) : total().v, cobre: 0 };
  vista.cobre = vista.rotas.reduce((t, r) => t + r.v, 0) / (vista.base || 1);
}

const tela2d = document.createElement("canvas").getContext("2d");
const mediu = {};
function larguraTexto(t, fonte) {
  const c = fonte + t;
  if (!mediu[c]) { tela2d.font = fonte; mediu[c] = tela2d.measureText(t).width; }
  return mediu[c];
}

function desenhaMapa() {
  if (!W || !vista) return;
  const cel = W < 640, { rotas, nos, base } = vista;
  camadaBase.setAttribute("transform", `translate(${ox * zoom.k + zoom.x} ${oy * zoom.k + zoom.y}) scale(${esc * zoom.k})`);
  for (const p of camadaBase.querySelectorAll(".uf")) {
    const u = +p.dataset.u, cor = estado.roubo ? corRoubo(roubos().uf[D.ufs[u]][0]) : "";
    p.style.fill = cor === "r0" ? "url(#riscado)" : "";
    p.setAttribute("class", "uf" + (cor && " " + cor) + (estado.foco?.t === "u" && estado.foco.i === u ? " ativo" : ""));
  }

  const vmax = rotas[0]?.v || 1, nmax = nos[0]?.v || 1, zk = Math.sqrt(zoom.k);
  const largMax = (cel ? 13 : Math.min(26, W / 38)) * zk, raioMax = (cel ? 13 : 21) * Math.min(1.5, zk);
  vista.largura = v => Math.max(1.1, largMax * v / vmax);
  const raio = v => 3.5 + (raioMax - 3.5) * Math.sqrt(v / nmax);

  const fr = document.createDocumentFragment(), alvos = document.createDocumentFragment();
  rotas.forEach((r, i) => {
    const de = tela([UFS[r.u].x, UFS[r.u].y]), ate = tela(LOCAIS[r.l].xy), larg = vista.largura(r.v);
    const f = exporta() ? fita(de, ate, larg) : fita(ate, de, larg);
    r.el = s("path", { class: `rota f-${r.modal}`, d: f.d });
    fr.append(r.el);
    alvos.append(s("path", { class: "rota-alvo", d: f.meio, "stroke-width": Math.max(12, larg + 6), "data-r": i }));
  });
  /* As rotas grandes ficam embaixo e as pequenas por cima, para nenhuma sumir. */
  camadaRotas.replaceChildren(fr, alvos);

  const caixas = [], fn = document.createDocumentFragment();
  nos.forEach(n => { [n.x, n.y] = tela(LOCAIS[n.l].xy); n.r = raio(n.v); caixas.push([n.x - n.r - 1, n.y - n.r - 1, n.x + n.r + 1, n.y + n.r + 1]); });
  [...nos].sort((a, b) => b.r - a.r).forEach(n => {
    const l = LOCAIS[n.l], ativo = estado.foco?.t === "l" && estado.foco.i === n.l;
    const g = s("g", { class: "no-grupo" + (ativo ? " ativo" : ""), "data-l": n.l, tabindex: 0, role: "button", "aria-label": `${l.nome}: ${dinheiro(n.v)}, ${pct(n.v / base)}` });
    g.append(s("circle", { class: "no-alvo", cx: n.x, cy: n.y, r: Math.max(12, n.r + 3) }), s("circle", { class: `no f-${n.modal}`, cx: n.x, cy: n.y, r: n.r }));
    n.el = g;
    fn.append(g);
  });
  camadaNos.replaceChildren(fn);
  desenhaTextos(caixas, cel);
  $("zoom-tudo").hidden = zoom.k === 1;
}

/* Diz se o ponto da tela está sobre o mar, o Brasil ou um vizinho, para o contorno do texto combinar. */
function chao(x, y) {
  const p = svg.createSVGPoint();
  p.x = ((x - zoom.x) / zoom.k - ox) / esc; p.y = ((y - zoom.y) / zoom.k - oy) / esc;
  const [, viz, ...ufs] = camadaBase.children;
  return ufs.some(e => e.isPointInFill(p)) ? "terra" : viz.isPointInFill(p) ? "vizinho" : "mar";
}

/* Distância e giro de cada posição possível para um nome, da melhor para a pior: perto do ponto e virado para fora do mapa. */
const POSICOES = [5, 12, 20, 30, 42, 56, 72, 90].flatMap(d => [0, .3, -.3, .6, -.6, .9, -.9, 1.3, -1.3, 1.8, -1.8, 2.4, -2.4, Math.PI].map(a => [d, a]))
  .sort((p, q) => p[0] + 24 * Math.abs(p[1]) - q[0] - 24 * Math.abs(q[1]));

/* Coloca os nomes sem deixar um cair em cima do outro. Quem não couber aparece só ao passar o mouse. */
function desenhaTextos(caixas, cel) {
  const fr = document.createDocumentFragment(), livre = b => b[0] > 3 && b[2] < W - 3 && b[1] > 3 && b[3] < H - 3 && !caixas.some(c => b[0] < c[2] && b[2] > c[0] && b[1] < c[3] && b[3] > c[1]);
  if (!cel) for (const id of ["zoom", "legenda"]) { const e = $(id); caixas.push([e.offsetLeft - 6, e.offsetTop - 6, e.offsetLeft + e.offsetWidth + 6, e.offsetTop + e.offsetHeight + 6]); }
  const { nos, base } = vista, meio = tela([G.largura * .5, G.altura * .47]), tam = cel ? 13.5 : 14.5, alt = tam + 3;
  nos.slice(0, cel ? 8 : 12).forEach((n, i) => {
    const l = LOCAIS[n.l], parte = n.v / base;
    if (i && parte < .012) return;
    const nome = l.curto, num = pct(parte), larg = larguraTexto(nome + " ", `700 ${tam}px Overpass`) + larguraTexto(num, `500 ${tam}px Overpass`) + 3;
    const fora = Math.atan2(n.y - meio[1], n.x - meio[0]);
    for (const [d, desvio] of POSICOES) {
      if (i > (cel ? 4 : 5) && d > (cel ? 12 : 20)) continue;   // só os maiores podem ter o nome longe do ponto
      const a = fora + desvio;
      const px = n.x + Math.cos(a) * (n.r + d), py = n.y + Math.sin(a) * (n.r + d), c = Math.cos(a);
      const x0 = c > .25 ? px : c < -.25 ? px - larg : px - larg / 2, y0 = py - alt / 2;
      const b = [x0 - 2, y0 - 1, x0 + larg + 2, y0 + alt + 1];
      if (!livre(b)) continue;
      caixas.push(b);
      if (d > 10) fr.append(s("path", { class: "guia", d: `M${n.x + Math.cos(a) * n.r} ${n.y + Math.sin(a) * n.r}L${px - Math.cos(a) * 3} ${py - Math.sin(a) * 3}` }));
      const t = s("text", { class: "rotulo", x: x0, y: y0 + alt * .78, style: `font-size:${tam}px;--halo:var(--${chao(x0 + larg / 2, py)})` });
      t.append(nome + " ", s("tspan", {}, num));
      fr.append(t);
      return;
    }
  });
  for (const [u, g] of vista.ufs) {
    const [x, y] = tela([UFS[u].x, UFS[u].y]);
    if (g.v / base < .002 && !estado.foco) continue;
    fr.append(s("circle", { class: "origem", cx: x, cy: y, r: cel ? 1.8 : 2.4 }));
  }
  D.ufs.forEach((u, i) => {
    if (!UFS[i]) return;
    const [x, y0] = tela([UFS[i].x, UFS[i].y]);
    for (const y of [y0 - 7, y0 + 16]) {
      const b = [x - 10, y - 11, x + 10, y + 2];
      if (livre(b)) { caixas.push(b); fr.append(s("text", { class: "sigla", x, y }, u)); return; }
    }
  });
  const solto = (classe, txt, x, y, f) => {
    const w = larguraTexto(txt, `${f}px Overpass`) / 2 + 4, dir = classe.endsWith("dir"), b = dir ? [x - w * 2, y - f, x, y + 5] : [x - w, y - f, x + w, y + 5];
    if (livre(b)) { caixas.push(b); fr.append(s("text", { class: classe, x, y }, txt)); }
  };
  for (const [n, x, y] of VIZINHOS) { const p = tela([x, y]); solto("pais", n, p[0], p[1], 13); }
  { const p = tela(OCEANO); solto("oceano", "Oceano Atlântico", p[0], p[1], 15); }
  if (!cel) for (const g of GRADE) {
    const pts = g.pts.map(tela);
    for (let i = 1; i < pts.length; i++) {
      const [a, b] = [pts[i - 1], pts[i]];
      if (g.lat !== undefined && a[0] <= W && b[0] > W) { const y = a[1] + (b[1] - a[1]) * (W - a[0]) / (b[0] - a[0]); solto("coord dir", g.txt, W - 6, y - 5, 12); break; }
      if (g.lon !== undefined && (a[1] - 8) * (b[1] - 8) < 0) { const x = a[0] + (b[0] - a[0]) * (8 - a[1]) / (b[1] - a[1]); solto("coord", g.txt, x + 22, 18, 12); break; }
    }
  }
  camadaTexto.replaceChildren(fr);
}

function desenhaLegenda() {
  const usados = new Set(vista.rotas.map(r => r.modal));
  $("legenda-modais").replaceChildren(...D.modais.filter(m => usados.has(m.id)).map(m => h("li", {}, h("i", { class: "b-" + m.id }), m.nome)));
  const n = vista.rotas.length;
  $("legenda-largura").textContent = !n ? "Nenhum fluxo com lugar conhecido no mapa." : vista.cobre > .985 ? "Quanto mais larga a faixa, maior o valor." : `${n < MAX_ROTAS ? "O mapa mostra" : `Os ${n} maiores fluxos,`} ${pct(vista.cobre)} do valor. Faixa mais larga vale mais.`;
  const lr = $("legenda-roubo");
  lr.hidden = !estado.roubo;
  if (!estado.roubo) return;
  const usadas = new Set(Object.values(roubos().uf).map(([n]) => corRoubo(n)));
  lr.replaceChildren(...CORES_ROUBO.filter(([c]) => usadas.has(c)).map(([c, , t]) => h("li", {}, h("i", { class: c }), t)));
}

/* Dica do mapa */
function mostraDica(cx, cy, titulo, linhas, valor) {
  dica.replaceChildren(h("span", {}, titulo), h("b", {}, valor), ...linhas.map(l => h("span", { style: "display:block" }, ...[].concat(l))));
  dica.hidden = false;
  const c = $("carta").getBoundingClientRect(), x = cx - c.left, y = cy - c.top, dw = dica.offsetWidth, dh = dica.offsetHeight;
  dica.style.left = Math.max(6, Math.min(c.width - dw - 6, x + 16 + dw > c.width ? x - dw - 14 : x + 16)) + "px";
  dica.style.top = Math.max(6, y - dh - 12 < 6 ? y + 18 : y - dh - 12) + "px";
}
function apaga() {
  dica.hidden = true;
  for (const r of vista?.rotas || []) r.el?.classList.remove("apagada", "acesa");
  for (const n of vista?.nos || []) n.el?.classList.remove("apagado");
}
function acende(testa, no) {
  for (const r of vista.rotas) { const ok = testa(r); r.el.classList.toggle("apagada", !ok); r.el.classList.toggle("acesa", ok); }
  const ls = new Set(vista.rotas.filter(testa).map(r => r.l));
  for (const n of vista.nos) n.el.classList.toggle("apagado", no !== undefined ? n.l !== no : !ls.has(n.l));
}
const porKg = g => g.k ? `${peso(g.k)}, ${quilo(g.vk / g.k)} por quilo` : "sem peso";
const chaveModal = m => [h("i", { class: "chave b-" + m }), D.modais.find(x => x.id === m).nome];
function aponta(alvo, cx, cy) {
  const d = alvo?.closest?.("[data-r],[data-l],[data-u]")?.dataset;
  if (!d || !vista) return apaga();
  if (d.r !== undefined) {
    const r = vista.rotas[d.r], uf = nomeUf(r.u), l = LOCAIS[r.l].curto;
    acende(x => x === r, r.l);
    mostraDica(cx, cy, exporta() ? `${uf} → ${l}` : `${l} → ${uf}`, [porKg(r), chaveModal(r.modal)], dinheiro(r.v));
  } else if (d.l !== undefined) {
    const i = +d.l, n = vista.nos.find(x => x.l === i);
    acende(r => r.l === i, i);
    const tops = vista.rotas.filter(r => r.l === i).slice(0, 3).map(r => D.ufs[r.u]).join(", ");
    mostraDica(cx, cy, LOCAIS[i].nome, [`${pct(n.v / vista.base)} do valor ${estado.foco ? "neste recorte" : exporta() ? "exportado" : "importado"}`, porKg(n), tops ? `${exporta() ? "Vem principalmente de" : "Vai principalmente para"} ${tops}` : ""], dinheiro(n.v));
  } else {
    const i = +d.u, g = vista.ufs.get(i), [casos, x, faltam] = roubos().uf[D.ufs[i]];
    acende(r => r.u === i);
    const linhas = g ? [`${pct(g.v / vista.base)} do valor`, porKg(g)] : [];
    if (casos === null) linhas.push("O estado não informou os roubos de carga");
    else {
      linhas.push((casos ? `${F[0].format(casos)} ${casos === 1 ? "roubo" : "roubos"} de carga` : "Nenhum roubo de carga registrado")
        + (roubosEmDia() ? "" : ` de ${roubos().faixa}`)
        + (casos >= 50 && Math.abs(x) >= .005 ? `, ${pct(Math.abs(x))} a ${x < 0 ? "menos" : "mais"} que um ano antes` : ""));
      if (faltam) linhas.push(`Roubos: ${faltam === 1 ? "falta 1 mês" : `faltam ${faltam} meses`} nos dados`);
    }
    mostraDica(cx, cy, nomeUf(i), linhas, g ? dinheiro(g.v) : "Nada nesse recorte");
  }
}

/* Ponteiro: passar, clicar, arrastar com zoom e pinça */
{
  const dedos = new Map();
  let arrasto = null, andou = false;
  svg.addEventListener("pointerdown", e => {
    dedos.set(e.pointerId, [e.clientX, e.clientY]);
    andou = false;
    if (dedos.size === 2) {
      const [a, b] = [...dedos.values()];
      arrasto = { pinca: Math.hypot(a[0] - b[0], a[1] - b[1]) };
    } else if (zoom.k > 1) arrasto = { x: e.clientX, y: e.clientY };
  });
  addEventListener("pointermove", e => {
    if (!dedos.has(e.pointerId)) { if (e.pointerType === "mouse" && svg.contains(e.target)) aponta(e.target, e.clientX, e.clientY); return; }
    dedos.set(e.pointerId, [e.clientX, e.clientY]);
    if (!arrasto) return;
    if (arrasto.pinca && dedos.size === 2) {
      const [a, b] = [...dedos.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]), r = svg.getBoundingClientRect();
      aproxima(d / arrasto.pinca, (a[0] + b[0]) / 2 - r.left, (a[1] + b[1]) / 2 - r.top);
      arrasto.pinca = d; andou = true;
    } else if (arrasto.x !== undefined) {
      const dx = e.clientX - arrasto.x, dy = e.clientY - arrasto.y;
      if (!andou && Math.hypot(dx, dy) < 5) return;
      andou = true; apaga();
      zoom.x += dx; zoom.y += dy; arrasto.x = e.clientX; arrasto.y = e.clientY;
      prendeZoom(); desenhaMapa();
    }
  });
  const solta = e => { dedos.delete(e.pointerId); if (!dedos.size) arrasto = null; };
  addEventListener("pointerup", solta);
  addEventListener("pointercancel", solta);
  svg.addEventListener("pointerleave", e => { if (e.pointerType === "mouse") apaga(); });
  svg.addEventListener("wheel", e => {
    if (!e.ctrlKey) return;                 // rolagem comum continua rolando a página
    e.preventDefault();
    const r = svg.getBoundingClientRect();
    aproxima(Math.exp(-e.deltaY / 120), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });
  svg.addEventListener("click", e => {
    if (andou) return;
    const d = e.target.closest("[data-r],[data-l],[data-u]")?.dataset;
    if (!d) { apaga(); if (estado.foco) focaEm(null); return; }
    if (d.r !== undefined) return aponta(e.target, e.clientX, e.clientY);
    const t = d.l !== undefined ? "l" : "u", i = +d[t];
    focaEm(...(estado.foco?.t === t && estado.foco.i === i ? [null] : [t, i]));
    const novo = svg.querySelector(`[data-${t}="${i}"]`);
    if (novo) aponta(novo, e.clientX, e.clientY);
  });
  svg.addEventListener("keydown", e => {
    const l = e.target.dataset?.l;
    if (l === undefined || (e.key !== "Enter" && e.key !== " ")) return;
    e.preventDefault();
    focaEm(...(estado.foco?.t === "l" && estado.foco.i === +l ? [null] : ["l", +l]));
    svg.querySelector(`[data-l="${l}"]`)?.focus();
  });
  /* No pai, e não no svg: o Chrome dá foco (e contorno) ao svg que escuta esses eventos. */
  $("carta").addEventListener("focusin", e => {
    if (!e.target.matches?.(":focus-visible") || e.target.dataset.l === undefined) return;
    const c = e.target.getBoundingClientRect();
    aponta(e.target, c.right, c.top);
  });
  $("carta").addEventListener("focusout", apaga);
  addEventListener("keydown", e => { if (e.key === "Escape") { apaga(); if (estado.foco) focaEm(null); } });
  $("zoom").addEventListener("click", e => { const z = e.target.dataset?.zoom; if (z !== undefined) aproxima(+z); });
}

/* ---------- Produtos por valor do quilo ---------- */

const EIXO = [.1, 1, 10, 100, 1e3, 1e4, 1e5], EIXO_TXT = ["0,10", "1", "10", "100", "1 mil", "10 mil", "US$ 100 mil"];
const posicao = x => Math.max(0, Math.min(100, (Math.log10(x) - Math.log10(.025)) / (Math.log10(3e5) - Math.log10(.025)) * 100));

function dadosProdutos() {
  return D.produtos.map((p, i) => {
    const t = total(i), a = total(i, estado.modal, "antes"), m = [0, 1, 2, 3].map(j => estado.modal < 0 || estado.modal === j ? total(i, j).v : 0);
    return { i, nome: p.nome, v: t.v, k: t.k, q: t.k ? t.vk / t.k : 0, antes: a.v, x: variacao(t.v, a.v), modal: D.modais[m.indexOf(Math.max(...m))].id };
  }).filter(p => p.v > 0);
}
function desenhaProdutos() {
  const ps = dadosProdutos(), por = { quilo: (a, b) => b.q - a.q, valor: (a, b) => b.v - a.v, var: (a, b) => (b.x ?? -9) - (a.x ?? -9), queda: (a, b) => (a.x ?? 9) - (b.x ?? 9) }[estado.ordem];
  ps.sort(por);
  const voam = ps.filter(p => p.q >= 50), kVoam = voam.reduce((t, p) => t + p.k, 0) / (total(-1).k || 1), vVoam = voam.reduce((t, p) => t + p.v, 0) / (total(-1).v || 1);
  $("s-produtos").textContent = (voam.length ? `Os produtos que passam de US$ 50 por quilo somam ${pct(vVoam)} do valor e ${pct(kVoam)} do peso. ` : "") + "A cor do ponto é o transporte mais usado, em valor. Clique em um produto para ver no mapa.";
  const lim = abertos.produtos ? ps.length : 14;
  const cab = h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Produto"),
    h("th", { scope: "col", class: "escala" }, h("div", { class: "eixo", "aria-label": "Valor por quilo, em escala logarítmica" }, ...EIXO.map((x, i) => h("span", { style: `left:${posicao(x)}%` }, EIXO_TXT[i])))),
    h("th", { scope: "col", class: "num" }, "Valor total"), h("th", { scope: "col", class: "num" }, "Variação")));
  const corpo = h("tbody", {}, ...ps.slice(0, lim).map(p => {
    const x = posicao(p.q || .025), esq = x > 72;
    return h("tr", { class: estado.produto === p.i ? "ativo" : null },
      h("th", { scope: "row" }, h("button", { type: "button", "aria-pressed": String(estado.produto === p.i), onclick: () => { escolheProduto(estado.produto === p.i ? -1 : p.i); $("achado").closest(".heroi").scrollIntoView({ block: "start" }); } }, p.nome)),
      h("td", { class: "escala" }, h("div", { class: "regua" }, ...EIXO.map(e => h("u", { style: `left:${posicao(e)}%` })),
        p.q ? h("i", { class: "b-" + p.modal, style: `left:${x}%` }) : null,
        h("span", { style: esq ? `right:${100 - x}%` : `left:${x}%` }, p.q ? quilo(p.q) : "sem peso"))),
      h("td", { class: "num total" }, dinheiro(p.v)), h("td", { class: "num" }, sinal(p.x)));
  }));
  $("produtos").replaceChildren(h("caption", { class: "so-leitor" }, `Valor por quilo, valor total e variação, ${periodo().faixa}`), cab, corpo);
  const b = $("mais-produtos");
  b.hidden = ps.length <= 14;
  b.textContent = abertos.produtos ? "Mostrar menos" : `Mostrar todos os ${ps.length} grupos`;
}

/* ---------- Série mensal ---------- */

const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const svgM = $("meses"), dicaM = $("dica-meses");
let serie = [];
const rotuloMes = i => { const n = D.mensal.inicio[0] * 12 + D.mensal.inicio[1] - 1 + i; return `${MESES[n % 12]}/${Math.floor(n / 12)}`; };
function desenhaMeses() {
  serie = [];
  for (const [p, m, vs] of D.mensal[estado.sentido]) if ((estado.produto < 0 || p === estado.produto) && (estado.modal < 0 || m === estado.modal)) vs.forEach((v, i) => serie[i] = (serie[i] || 0) + v * 1000);
  const verbo = exporta() ? "exporta" : "importa", nome = estado.produto < 0 ? "" : " de " + D.produtos[estado.produto].nome.toLowerCase(), comum = estado.modal < 0 ? "" : " " + POR_MODAL[D.modais[estado.modal].id];
  $("sec-meses").hidden = !serie.length;
  if (!serie.length) return;
  const n = serie.length, pico = serie.indexOf(Math.max(...serie));
  $("t-meses").textContent = `O Brasil ${verbo} ${dinheiro(serie.slice(-12).reduce((a, b) => a + b, 0) / Math.min(12, n))}${nome}${comum} por mês`;
  $("s-meses").textContent = `Média dos últimos 12 meses. O recorde do período foi ${dinheiro(serie[pico])}, em ${rotuloMes(pico)}.` + (estado.foco ? " A série mensal é do país inteiro, sem separar por estado ou porto." : "");
  $("tab-meses").replaceChildren(h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Mês"), h("th", { scope: "col", class: "num" }, "Valor"), h("th", { scope: "col", class: "num" }, "Um ano antes"))),
    h("tbody", {}, ...serie.map((v, i) => h("tr", {}, h("th", { scope: "row" }, rotuloMes(i)), h("td", { class: "num" }, dinheiro(v)), h("td", { class: "num" }, i >= 12 ? sinal(variacao(v, serie[i - 12])) : ""))).reverse()));
  linhaMeses();
}
let mira = null;
function linhaMeses() {
  const w = svgM.clientWidth, alt = svgM.clientHeight, n = serie.length;
  if (!w || !n) return;
  const max = Math.max(...serie) || 1, bruto = max / 4, dez = 10 ** Math.floor(Math.log10(bruto)), passo = [1, 2, 2.5, 5, 10].map(x => x * dez).find(x => x >= bruto), teto = Math.ceil(max / passo) * passo;
  const e = 74, d = w < 560 ? 14 : 118, c = 14, b = 30, X = i => e + (w - e - d) * (n > 1 ? i / (n - 1) : 0), Y = v => c + (alt - c - b) * (1 - v / teto), fr = document.createDocumentFragment();
  for (let v = 0; v <= teto * 1.001; v += passo) fr.append(s("line", { class: v ? "gl" : "base", x1: e, x2: w - d, y1: Y(v), y2: Y(v) }), s("text", { x: e - 10, y: Y(v) + 5, "text-anchor": "end" }, v ? dinheiro(v).replace("US$" + nbsp, "") : "0"));
  const anoCada = (w - e - d) / (n / 12) < 44 ? 2 : 1;
  for (let i = 0; i < n; i++) { const m = D.mensal.inicio[1] - 1 + i; if (m % 12 === 0 && (m / 12) % anoCada === 0) fr.append(s("line", { class: "base", x1: X(i), x2: X(i), y1: Y(0), y2: Y(0) + 5 }), s("text", { x: X(i), y: alt - 6, "text-anchor": i > n - 3 ? "end" : "middle" }, D.mensal.inicio[0] + m / 12)); }
  const pts = serie.map((v, i) => `${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join("L");
  fr.append(s("path", { class: "area", d: `M${X(0)} ${Y(0)}L${pts}L${X(n - 1)} ${Y(0)}Z` }), s("path", { class: "serie", d: "M" + pts }), s("circle", { class: "ponto", cx: X(n - 1), cy: Y(serie[n - 1]), r: 5 }));
  if (d > 40) fr.append(s("text", { class: "fim", x: X(n - 1) + 12, y: Y(serie[n - 1]) + 1 }, dinheiro(serie[n - 1])), s("text", { x: X(n - 1) + 12, y: Y(serie[n - 1]) + 19 }, rotuloMes(n - 1)));
  const guia = s("line", { class: "mira", y1: c, y2: Y(0), visibility: "hidden" }), bola = s("circle", { class: "ponto", r: 5, visibility: "hidden" });
  fr.append(guia, bola);
  svgM.replaceChildren(fr);
  mira = { X, Y, guia, bola, w, e, d, n };
}
svgM.addEventListener("pointermove", ev => {
  if (!mira) return;
  const r = svgM.getBoundingClientRect(), { X, Y, guia, bola, w, e, d, n } = mira;
  const i = Math.max(0, Math.min(n - 1, Math.round((ev.clientX - r.left - e) / (w - e - d) * (n - 1)))), x = X(i), y = Y(serie[i]);
  for (const [k, v] of [["x1", x], ["x2", x], ["visibility", "visible"]]) guia.setAttribute(k, v);
  for (const [k, v] of [["cx", x], ["cy", y], ["visibility", "visible"]]) bola.setAttribute(k, v);
  const an = i >= 12 ? variacao(serie[i], serie[i - 12]) : null;
  dicaM.replaceChildren(h("span", {}, rotuloMes(i)), h("b", {}, dinheiro(serie[i])), h("span", {}, an === null ? "" : `${sinal(an)} em um ano`));
  dicaM.hidden = false;
  dicaM.style.left = Math.max(0, Math.min(w - dicaM.offsetWidth, x + (x > w * .6 ? -dicaM.offsetWidth - 14 : 14))) + "px";
  dicaM.style.top = Math.max(0, y - dicaM.offsetHeight - 14) + "px";
});
svgM.addEventListener("pointerleave", () => { dicaM.hidden = true; mira?.guia.setAttribute("visibility", "hidden"); mira?.bola.setAttribute("visibility", "hidden"); });

/* ---------- Roubo de carga ---------- */

function desenhaRisco() {
  const R = roubos(), tot = total().v || 1, [rTot, x] = R.total, porUf = {};
  for (const f of recorte(false)) if (f.l !== ND_LOCAL) porUf[LOCAIS[f.l].uf] = (porUf[LOCAIS[f.l].uf] || 0) + f.v;
  const todos = Object.entries(R.uf).map(([u, [n]]) => ({ u, r: (n || 0) / rTot, n: n || 0, v: (porUf[u] || 0) / tot })).sort((a, b) => b.n - a.n);
  const dois = todos.slice(0, 2), linhas = todos.slice(0, 8), resto = todos.slice(8);
  linhas.push({ u: null, r: resto.reduce((t, x) => t + x.r, 0), n: resto.reduce((t, x) => t + x.n, 0), v: resto.reduce((t, x) => t + x.v, 0), qtd: resto.length });
  const oque = estado.produto < 0 ? `do valor ${exporta() ? "exportado" : "importado"}` : `${D.produtos[estado.produto].de} que o Brasil ${exporta() ? "exporta" : "importa"}`;
  $("t-risco").textContent = `${UF_NOME[dois[0].u]} e ${UF_NOME[dois[1].u]} têm ${pct(dois[0].r + dois[1].r)} dos roubos de carga, e por eles ${exporta() ? "sai" : "entra"} ${pct(dois[0].v + dois[1].v)} ${oque}`;
  const muda = x === null ? "" : `, ${Math.abs(x) < .005 ? "estável" : `${x < 0 ? "queda" : "alta"} de ${pct(Math.abs(x))}`} em relação ${roubosEmDia() ? periodo().antes : "aos 12 meses anteriores"}`;
  const furos = Object.entries(R.uf).filter(([, r]) => r[2]).map(([u, [n, , m]]) => `${UF_NOME[u]} (${n === null ? "não informou" : m === 1 ? "falta 1 mês" : `faltam ${m} meses`})`);
  $("s-risco").textContent = `Parte de cada estado no total do país. Foram ${F[0].format(rTot)} roubos de carga de ${R.faixa}${muda}.`
    + (!furos.length ? "" : furos.length > 4 ? ` Dados incompletos em ${furos.length} estados.` : ` Dados incompletos: ${furos.join(", ").replace(/, ([^,]*)$/, " e $1")}.`);
  $("k-valor").textContent = `Valor que ${exporta() ? "sai" : "entra"} pelo estado`;
  const max = Math.max(...linhas.flatMap(l => [l.r, l.v])), larg = x => `width:calc((100% - 96px) * ${x / max})`;
  $("risco").replaceChildren(h("tbody", {}, ...linhas.map(l => h("tr", {}, h("th", { scope: "row" }, l.u ? UF_NOME[l.u] : `Outros ${l.qtd}`),
    h("td", {}, h("div", { class: "par" }, h("div", {}, h("i", { class: "k-valor", style: larg(l.v) }), h("span", {}, pct(l.v))), h("div", {}, h("i", { class: "k-roubo", style: larg(l.r) }), h("span", {}, `${pct(l.r)} (${F[0].format(l.n)})`))))))));
}

/* ---------- Tabela completa ---------- */

function linhasTabela() {
  const c = estado.colunaTabela, val = { v: g => g.v, k: g => g.k, q: g => g.k ? g.vk / g.k : 0 }[c];
  return soma(recorte(), f => (f.u * 1000 + f.l) * 10 + f.m).sort((a, b) => val(b) - val(a));
}
function desenhaTabela() {
  const ls = linhasTabela(), cab = [["v", "Valor"], ["k", "Peso"], ["q", "Por quilo"]];
  $("s-tabela").textContent = ls.length ? `${F[0].format(ls.length)} caminhos entre estado e ${exporta() ? "ponto de saída" : "ponto de entrada"}, ${periodo().faixa}. Seguem os filtros do topo.` : "Nenhum fluxo com esses filtros.";
  $("tabela").replaceChildren(h("thead", {}, h("tr", {}, h("th", { scope: "col" }, exporta() ? "Estado de origem" : "Estado de destino"),
    h("th", { scope: "col", class: "so-larga" }, exporta() ? "Por onde sai" : "Por onde entra"), h("th", { scope: "col", class: "so-larga" }, "Transporte"),
    ...cab.map(([c, t]) => h("th", { scope: "col", class: "num" }, h("button", { type: "button", "aria-pressed": String(estado.colunaTabela === c), onclick: () => { estado.colunaTabela = c; desenhaTabela(); } }, t))))),
    h("tbody", {}, ...ls.slice(0, abertos.fluxos).map(g => {
      const l = LOCAIS[g.l], m = D.modais[g.m], modal = () => [h("i", { class: "chave b-" + m.id }), m.nome];
      return h("tr", {}, h("td", {}, nomeUf(g.u), h("span", { class: "so-cel" }, ` por ${l.curto}`), h("small", { class: "so-cel" }, ...modal())),
        h("td", { class: "so-larga" }, l.nome), h("td", { class: "so-larga" }, ...modal()),
        h("td", { class: "num" }, dinheiro(g.v)), h("td", { class: "num" }, g.k ? peso(g.k) : "sem peso"), h("td", { class: "num" }, g.k ? quilo(g.vk / g.k) : "sem peso"));
    })));
  const b = $("mais-fluxos"), faltam = ls.length - abertos.fluxos;
  b.hidden = faltam <= 0;
  b.textContent = `Mostrar mais ${Math.min(50, faltam)}`;
  $("copiar").hidden = !ls.length;
}
async function copia() {
  const txt = [["Estado", "Local", "Transporte", "Valor (US$)", "Peso (kg)"], ...linhasTabela().map(g => [nomeUf(g.u), LOCAIS[g.l].nome, D.modais[g.m].nome, g.v, g.k])].map(l => l.join("\t")).join("\n");
  const b = $("copiar");
  try { await navigator.clipboard.writeText(txt); b.textContent = "Copiado, cole na planilha"; }
  catch { b.textContent = "O navegador bloqueou a cópia"; }
  setTimeout(() => b.textContent = "Copiar tabela", 2600);
}

/* ---------- Ligações ---------- */

function atualiza() {
  apaga();
  preparaMapa();
  desenhaTitulo(); desenhaLegenda(); desenhaMapa(); desenhaListas(); desenhaProdutos(); desenhaMeses(); desenhaRisco(); desenhaTabela();
  $("f-exp").checked = exporta(); $("f-imp").checked = !exporta();
  $("f-produto").value = estado.produto; $("f-modal").value = estado.modal; $("f-periodo").value = estado.periodo; $("f-roubo").checked = estado.roubo; $("f-ordem").value = estado.ordem;
  try { sessionStorage.setItem("fluxos", JSON.stringify({ ...estado, produto: D.produtos[estado.produto]?.id })); } catch { /* sem armazenamento, sem problema */ }
}
function focaEm(t, i) { estado.foco = t ? { t, i } : null; abertos.fluxos = 12; abertos.listas = {}; atualiza(); }
function escolheProduto(i) { estado.produto = i; abertos.fluxos = 12; atualiza(); }

{
  const op = (v, t) => h("option", { value: v }, t), ps = D.produtos.map((p, i) => [i, p.nome]);
  const demais = ps.pop();
  $("f-produto").append(op(-1, "Todos os produtos"), ...ps.sort((a, b) => a[1].localeCompare(b[1], "pt-BR")).map(([i, n]) => op(i, n)), op(...demais));
  $("f-modal").append(op(-1, "Todos os transportes"), ...D.modais.map((m, i) => op(i, m.nome)));
  $("f-periodo").append(...D.periodos.map(p => op(p.id, p.nome)));

  const muda = () => { estado.sentido = $("f-imp").checked ? "imp" : "exp"; estado.produto = +$("f-produto").value; estado.modal = +$("f-modal").value; estado.periodo = $("f-periodo").value; abertos.fluxos = 12; atualiza(); };
  $("filtros").addEventListener("change", muda);
  $("filtros").addEventListener("submit", e => e.preventDefault());
  $("f-ordem").addEventListener("change", e => { estado.ordem = e.target.value; desenhaProdutos(); });
  $("f-roubo").addEventListener("change", e => { estado.roubo = e.target.checked; desenhaLegenda(); desenhaMapa(); });
  $("limpa").addEventListener("click", () => focaEm(null));
  $("mais-produtos").addEventListener("click", () => { abertos.produtos = !abertos.produtos; desenhaProdutos(); });
  $("mais-fluxos").addEventListener("click", () => { abertos.fluxos += 50; desenhaTabela(); });
  $("copiar").addEventListener("click", copia);

  $("rodape").textContent = `Dados até ${D.meta.ultimo}, publicados pelo MDIC em ${D.meta.atualizado}. Roubos de carga conforme a base do Ministério da Justiça de ${D.meta.roubos}. Painel gerado em ${D.meta.gerado}. Contornos do mapa: ${G.fonte}.`;

  try {
    const g = JSON.parse(sessionStorage.getItem("fluxos") || "{}");
    if (D.dados[g.periodo]) Object.assign(estado, { sentido: g.sentido === "imp" ? "imp" : "exp", periodo: g.periodo, modal: D.modais[g.modal] ? g.modal : -1, produto: D.produtos.findIndex(p => p.id === g.produto), roubo: !!g.roubo, ordem: g.ordem || "quilo" });
  } catch { /* estado antigo ilegível: começa do zero */ }

  const obsMapa = new ResizeObserver(() => { mede(); prendeZoom(); desenhaMapa(); }), obsMeses = new ResizeObserver(linhaMeses);
  mede();
  atualiza();
  obsMapa.observe(svg);
  obsMeses.observe(svgM);
  document.fonts?.ready.then(() => { for (const k in mediu) delete mediu[k]; desenhaMapa(); });
}
})();
