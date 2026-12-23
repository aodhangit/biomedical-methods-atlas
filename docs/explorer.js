/* Grant explorer. Data: data/grants_newest.json (newest fiscal year plus lookup tables, loaded first) and
   data/grants_older.json (the other years), both written by analyze.py. Every filter is saved in the page address. */
(function () {
"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => "&#" + c.charCodeAt(0) + ";");
const num = n => n.toLocaleString("en-US");
const money = n => n >= 1e9 ? "$" + (n / 1e9).toFixed(2) + " billion" : n >= 1e6 ? "$" + (n / 1e6).toFixed(1) + " million"
  : n >= 1e3 ? "$" + Math.round(n / 1e3) + "K" : "$" + num(n);
const moneyShort = n => n == null ? "amount not listed" : n >= 1e6 ? "$" + (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? "$" + Math.round(n / 1e3) + "K" : "$" + n;
fillData(D);
const YEARS = D.years, Y0 = YEARS[0], YN = YEARS[YEARS.length - 1];
document.querySelectorAll(".span").forEach(e => e.textContent = `${Y0} to ${YN}`);

/* ---------- vocabulary ---------- */
const AN_KEYS = ["mouse", "rat", "zebrafish", "primate", "other"];
const LAB_KEYS = ["organoid", "chip", "ipsc", "tissue"];
const LAB_NAMES = ["Organoids", "Organ chips", "Cells from iPSCs", "Engineered tissue"];
const SIZE = [["lt100k", "Under $100,000", 0, 1e5], ["100k", "$100,000 to $249,999", 1e5, 2.5e5], ["250k", "$250,000 to $499,999", 2.5e5, 5e5],
  ["500k", "$500,000 to $999,999", 5e5, 1e6], ["1m", "$1 million or more", 1e6, Infinity], ["none", "Not listed"]];
const STOP = new Set(["of", "the", "and", "in", "for", "a", "an", "at", "on", "to", "with", "by", "from", "its", "de", "la", "y", "or"]);
/* words added to a grant's searchable text from its labels (not shown, only searched) */
const LAB_WORDS = ["organoid organoids", "organ chip chips organ-on-a-chip tissue microphysiological", "ipsc ipscs induced pluripotent stem cell cells",
  "engineered tissue bioprint bioprinted bioprinting"];
const AN_WORDS = ["mouse mice murine rodent", "rat rats rodent", "zebrafish fish", "monkey monkeys primate primates nonhuman macaque", ""];
/* common short names for organizations: matched against organization names */
const ALIAS = {hopkins: /johns hopkins/, jhu: /johns hopkins/, ucsf: /california,? san francisco/, ucla: /california,? los angeles/,
  ucsd: /california,? san diego/, uci: /california-? ?irvine/, ucdavis: /california,? (at )?davis/, ucb: /california,? berkeley/,
  ucsb: /california,? santa barbara/, upenn: /^university of pennsylvania$/, penn: /^university of pennsylvania$/,
  mit: /massachusetts institute of technology/, mgh: /massachusetts general hospital/, bwh: /brigham and women/,
  mskcc: /sloan-kettering/, msk: /sloan-kettering/, mdacc: /md anderson/, nyu: /new york university/, unc: /north carolina chapel hill/,
  washu: /^washington university$/, wustl: /^washington university$/, pitt: /university of pittsburgh/, upmc: /university of pittsburgh/,
  umich: /university of michigan/, osu: /ohio state university/, usc: /university of southern california/,
  caltech: /california institute of technology/, cmu: /carnegie mellon/, utsw: /southwestern/, uab: /alabama at birmingham/,
  uic: /illinois at chicago/, chop: /children's hosp of philadelphia/, dfci: /dana-farber/, bu: /^boston university/,
  vumc: /vanderbilt/, ohsu: /oregon health/, uw: /^university of washington$/, gatech: /georgia institute of technology/};
const norm = s => (s || "").toLowerCase().replace(/[’'`]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
const stem = w => w.length > 4 && w.endsWith("ies") ? w.slice(0, -3) + "y"
  : w.length > 3 && w.endsWith("s") && !/(ss|us|is)$/.test(w) ? w.slice(0, -1) : w;
const words = s => norm(s).split(" ").filter(w => w && !STOP.has(w)).map(stem);

/* ---------- data ---------- */
let T = null, N = 0, loadedAll = false, older = null;
const C = {};   // columns
const COLS = ["id", "core", "fy", "ic", "org", "st", "amt", "an", "at", "lab", "ai", "dis", "title"];
function append(rows) { for (const k of COLS) C[k] = (C[k] || []).concat(rows[k]); N = C.id.length; }
let SZ, TL, TN;   // size bucket, lowercase title (for sorting), normalized title (for phrase matches)
let titleIdx, otherIdx, orgIdx, orgKeys, titleKeys, otherKeys, rowsByOrg, orgNorm;
function toPostings(m) { const out = new Map(); for (const [k, v] of m) out.set(k, Int32Array.from(v)); return out; }
function addTo(m, w, i) { let a = m.get(w); if (!a) m.set(w, a = []); if (a[a.length - 1] !== i) a.push(i); }
function buildIndex() {
  const t0 = performance.now();
  SZ = new Uint8Array(N); TL = new Array(N); TN = new Array(N);
  const tm = new Map(), om = new Map();
  for (let i = 0; i < N; i++) {
    const a = C.amt[i];
    SZ[i] = a == null ? 5 : a < 1e5 ? 0 : a < 2.5e5 ? 1 : a < 5e5 ? 2 : a < 1e6 ? 3 : 4;
    TN[i] = norm(C.title[i]); TL[i] = TN[i];
    for (const w of TN[i].split(" ")) if (w && !STOP.has(w)) addTo(tm, stem(w), i);
    const o = om;
    addTo(o, C.core[i].toLowerCase(), i); addTo(o, T.ic[C.ic[i]].toLowerCase(), i);
    if (C.an[i] === 1) addTo(o, "animal", i);
    for (let b = 0; b < 4; b++) if (C.lab[i] & (1 << b)) for (const w of words(LAB_WORDS[b])) addTo(o, w, i);
    for (let b = 0; b < 5; b++) if (C.at[i] & (1 << b)) for (const w of words(AN_WORDS[b])) addTo(o, w, i);
    if (C.ai[i] === 1) { addTo(o, "ai", i); addTo(o, "machine", i); addTo(o, "learning", i); }
  }
  titleIdx = toPostings(tm); otherIdx = toPostings(om);
  titleKeys = [...titleIdx.keys()].sort(); otherKeys = [...otherIdx.keys()].sort();
  // organizations: words -> organization ids -> grants
  if (!orgIdx) {
    const m = new Map(); orgNorm = T.orgs.map(o => norm(o));
    T.orgs.forEach((o, j) => { for (const w of words(o)) addTo(m, w, j); });
    orgIdx = toPostings(m); orgKeys = [...orgIdx.keys()].sort();
  }
  const by = Array.from({length: T.orgs.length}, () => []);
  for (let i = 0; i < N; i++) by[C.org[i]].push(i);
  rowsByOrg = by.map(a => Int32Array.from(a));
  buildIndex.ms = Math.round(performance.now() - t0);
}
function lower(keys, w) { let lo = 0, hi = keys.length; while (lo < hi) { const m = (lo + hi) >> 1; if (keys[m] < w) lo = m + 1; else hi = m; } return lo; }
function prefixed(keys, w, exactOnly) {
  const out = [];
  for (let k = lower(keys, w); k < keys.length && keys[k].startsWith(w); k++) { if (exactOnly && keys[k] !== w) break; out.push(keys[k]); }
  return out;
}
function close(a, b, max) {   // edit distance with adjacent swaps, stopping early past max
  if (Math.abs(a.length - b.length) > max) return false;
  const n = a.length, m = b.length; let p2 = null, p = Array.from({length: m + 1}, (_, j) => j);
  for (let i = 1; i <= n; i++) {
    const c = [i]; let best = i;
    for (let j = 1; j <= m; j++) {
      let v = Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (p2 && i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) v = Math.min(v, p2[j - 2] + 1);
      c.push(v); if (v < best) best = v;
    }
    if (best > max) return false;
    p2 = p; p = c;
  }
  return p[m] <= max;
}
/* ---------- search ---------- */
let QC = {q: null};
function search(q) {
  if (QC.q === q) return QC;
  const t0 = performance.now();
  // a disease area typed in full ("substance use", "heart, lung and blood") matches that area, or the words in a title
  let rest = " " + norm(q) + " ";
  const areas = T.dis.map((d, j) => [norm(d), j]).filter(([d]) => d !== "other").sort((a, b) => b[0].length - a[0].length).filter(([d]) => {
    if (!rest.includes(" " + d + " ")) return false; rest = rest.replace(" " + d + " ", " "); return true; });
  const toks = words(rest), raw = norm(rest).split(" ").filter(w => w && !STOP.has(w));
  const cnt = new Uint8Array(N), score = new Float32Array(N), fixes = [];
  areas.forEach(([d, j], k) => { for (let i = 0; i < N; i++) if (C.dis[i] === j || TN[i].includes(d)) { cnt[i] = k + 1; score[i] += TN[i].includes(d) ? 3 : 1.5; } });
  const off = areas.length;
  toks.forEach((t, k0) => { const k = k0 + off;
    const hit = (rows, w) => { for (let x = 0; x < rows.length; x++) { const r = rows[x]; if (cnt[r] === k) { cnt[r] = k + 1; score[r] += w; } } };
    const al = ALIAS[raw[k0]] || ALIAS[t];
    const exact = t.length < 3 || !!al;   // short words and short names: whole words only
    let tw = prefixed(titleKeys, t, exact), ow = prefixed(orgKeys, t, exact), xw = prefixed(otherKeys, t, exact);
    const digits = /\d/.test(t) && t.length >= 4;
    const size = ws => ws.reduce((a, x) => a + (titleIdx.get(x) || []).length, 0) + ws.reduce((a, x) => a + (orgIdx.get(x) || []).length * 20, 0);
    let fuzzy = false;
    // a typo: no match at all, or only a handful (some titles carry the same typo)
    if (!al && !digits && t.length >= 4 && size(tw) + size(ow) + xw.length < 30) {
      const max = t.length >= 8 ? 2 : 1, f = keys => keys.filter(w => w !== t && Math.abs(w.length - t.length) <= max && close(t, w, max));
      const freq = w => (titleIdx.get(w) || []).length + (orgIdx.get(w) || []).length * 20 + (otherIdx.get(w) || []).length;
      let cands = [...new Set(f(titleKeys).concat(f(orgKeys), f(otherKeys)))].sort((a, b) => freq(b) - freq(a));
      const top = cands.length ? freq(cands[0]) : 0;
      cands = cands.filter(w => freq(w) >= Math.max(3, 0.05 * top));
      if (cands.length) {
        fuzzy = !tw.length && !ow.length && !xw.length;
        tw = tw.concat(cands.filter(w => titleIdx.has(w))); ow = ow.concat(cands.filter(w => orgIdx.has(w))); xw = xw.concat(cands.filter(w => otherIdx.has(w)));
        fixes.push([raw[k0] || t, cands.slice(0, 3)]);
      }
    }
    const w = fuzzy ? 0.5 : 1;
    if (al) T.orgs.forEach((o, j) => { if (al.test(orgNorm[j]) || al.test(o.toLowerCase())) hit(rowsByOrg[j], 4); });
    for (const x of tw) hit(titleIdx.get(x), (x === t ? 3 : 2.5) * w);
    for (const x of ow) for (const j of orgIdx.get(x)) hit(rowsByOrg[j], (x === t ? 2 : 1.5) * w);
    for (const x of xw) hit(otherIdx.get(x), (x === t ? 1.5 : 1) * w);
    if (digits) for (let i = 0; i < N; i++) if (cnt[i] === k && C.core[i].toLowerCase().includes(t)) { cnt[i] = k + 1; score[i] += 3; }
  });
  const rows = [], phrase = norm(q), nt = toks.length + off;
  for (let i = 0; i < N; i++) if (cnt[i] === nt) {
    rows.push(i);
    if (nt > 1 && (TN[i].includes(phrase) || orgNorm[C.org[i]].includes(phrase))) score[i] += 5;
  }
  QC = {q, rows: nt ? Int32Array.from(rows) : null, score, fixes, ms: performance.now() - t0, empty: !nt};
  return QC;
}

/* ---------- state and address ---------- */
const S = {};
function blank() { Object.assign(S, {q: "", y0: Y0, y1: YN, an: "", at: 0, lab: 0, ai: "", ic: "", dis: "", st: "", size: "", sort: "", shown: 25}); }
function readHash() {
  blank();
  const h = new URLSearchParams(location.hash.slice(1)), s = new URLSearchParams(location.search);
  S.q = h.get("q") ?? s.get("q") ?? "";
  const y = h.get("y") || h.get("fy") || "";
  const m = y.match(/^(\d{4})(?:-(\d{4}))?$/);
  if (m) { const a = +m[1], b = +(m[2] || m[1]); S.y0 = Math.max(Y0, Math.min(a, b)); S.y1 = Math.min(YN, Math.max(a, b)); }
  S.an = ["yes", "no"].includes(h.get("an")) ? h.get("an") : "";
  S.at = (h.get("animal") || "").split(",").reduce((m, k) => m | (AN_KEYS.includes(k) ? 1 << AN_KEYS.indexOf(k) : 0), 0);
  S.lab = h.get("lab") === "any" ? 15 : (h.get("lab") || "").split(",").reduce((m, k) => m | (LAB_KEYS.includes(k) ? 1 << LAB_KEYS.indexOf(k) : 0), 0);
  S.ai = ["yes", "no"].includes(h.get("ai")) ? h.get("ai") : "";
  S.ic = h.get("ic") || ""; S.dis = h.get("dis") || ""; S.st = h.get("st") || ""; S.size = h.get("size") || "";
  S.sort = ["best", "new", "amount", "title"].includes(h.get("sort")) ? h.get("sort") : "";
}
function writeHash() {
  const h = new URLSearchParams();
  if (S.q) h.set("q", S.q);
  if (S.y0 !== Y0 || S.y1 !== YN) h.set("y", S.y0 === S.y1 ? String(S.y0) : `${S.y0}-${S.y1}`);
  if (S.an) h.set("an", S.an);
  if (S.at) h.set("animal", AN_KEYS.filter((_, b) => S.at & (1 << b)).join(","));
  if (S.lab) h.set("lab", S.lab === 15 ? "any" : LAB_KEYS.filter((_, b) => S.lab & (1 << b)).join(","));
  for (const k of ["ai", "ic", "dis", "st", "size", "sort"]) if (S[k]) h.set(k, S[k]);
  const str = h.toString();
  history.replaceState(null, "", str ? "#" + str : location.pathname + location.search);
}

/* ---------- sidebar controls (built once; counts updated on every change) ---------- */
const opt = (type, name, value, text, extra = "") =>
  `<label class="opt"><input type="${type}" name="${name}" value="${value}"${extra}><span>${text}</span><span class="c"></span></label>`;
function buildControls() {
  $("yopts").innerHTML = opt("radio", "y", "all", "All years") + [...YEARS].reverse().map(y => opt("radio", "y", y, String(y))).join("");
  $("y0").innerHTML = $("y1").innerHTML = YEARS.map(y => `<option value="${y}">${y}</option>`).join("");
  $("anopts").innerHTML = opt("radio", "an", "", "All grants") + opt("radio", "an", "yes", '<span class="dot yes">Uses live animals</span>') + opt("radio", "an", "no", '<span class="dot no">No live animals found</span>');
  $("atopts").innerHTML = T.animals.map((a, b) => opt("checkbox", "at", b, a)).join("");
  $("labopts").innerHTML = LAB_NAMES.map((a, b) => opt("checkbox", "lab", b, a)).join("");
  $("aiopts").innerHTML = opt("radio", "ai", "", "All grants") + opt("radio", "ai", "yes", "Yes") + opt("radio", "ai", "no", "No");
  const tot = (col, n) => { const c = new Array(n).fill(0); for (let i = 0; i < N; i++) if (C[col][i] != null) c[C[col][i]]++; return c; };
  const icTot = tot("ic", T.ic.length);
  buildControls.icOrder = T.ic.map((_, j) => j).sort((a, b) => icTot[b] - icTot[a]);
  buildControls.stOrder = T.st.map((_, j) => j).sort((a, b) => (T.st[a] ? 0 : 1) - (T.st[b] ? 0 : 1) || T.st_names[a].localeCompare(T.st_names[b]));
}
function setControls() {
  const yAll = S.y0 === Y0 && S.y1 === YN;
  document.querySelectorAll('input[name=y]').forEach(e => e.checked = e.value === "all" ? yAll : S.y0 === S.y1 && +e.value === S.y0);
  $("y0").value = S.y0; $("y1").value = S.y1;
  document.querySelectorAll('input[name=an]').forEach(e => e.checked = e.value === S.an);
  document.querySelectorAll('input[name=ai]').forEach(e => e.checked = e.value === S.ai);
  document.querySelectorAll('input[name=at]').forEach(e => e.checked = !!(S.at & (1 << e.value)));
  document.querySelectorAll('input[name=lab]').forEach(e => e.checked = !!(S.lab & (1 << e.value)));
  if (document.activeElement !== $("q")) $("q").value = S.q;
  $("sort").value = S.sort || (S.q ? "best" : "new");
  $("sort").querySelector('[value=best]').disabled = !S.q;
}
function setCount(input, c, total) { const l = input.closest(".opt"); l.querySelector(".c").textContent = num(c); l.classList.toggle("dim", !c); }

/* ---------- filtering and counts ---------- */
const BIT = {y: 1, an: 2, at: 4, lab: 8, ai: 16, ic: 32, dis: 64, st: 128, size: 256};
function compute() {
  const Q = S.q.trim() ? search(S.q) : null;
  const cand = Q && !Q.empty ? Q.rows : null, n = cand ? cand.length : N;
  const icI = S.ic ? T.ic.indexOf(S.ic) : -1, disI = S.dis ? T.dis_keys.indexOf(S.dis) : -1;
  const stI = S.st ? T.st.indexOf(S.st === "none" ? "" : S.st) : -1, szI = S.size ? SIZE.findIndex(s => s[0] === S.size) : -1;
  const yrs = new Map(YEARS.map((y, j) => [y, j]));
  const R = {rows: [], money: 0, an: [0, 0, 0], y: new Uint32Array(YEARS.length), ya: new Uint32Array(YEARS.length * 3),
    fa: [0, 0, 0], at: new Uint32Array(5), lab: new Uint32Array(4), ai: [0, 0, 0], ic: new Uint32Array(T.ic.length),
    dis: new Uint32Array(T.dis.length), st: new Uint32Array(T.st.length), size: new Uint32Array(6), tot: {}};
  for (const k in BIT) R.tot[k] = 0;
  const yOn = S.y0 !== Y0 || S.y1 !== YN;
  const fy = C.fy, an = C.an, at = C.at, lab = C.lab, ai = C.ai, ic = C.ic, dis = C.dis, st = C.st;
  for (let x = 0; x < n; x++) {
    const i = cand ? cand[x] : x;
    let f = 0;
    if (yOn && (fy[i] < S.y0 || fy[i] > S.y1)) f |= 1;
    if (S.an && an[i] !== (S.an === "yes" ? 1 : 0)) f |= 2;
    if (S.at && !(at[i] & S.at)) f |= 4;
    if (S.lab && !(lab[i] & S.lab)) f |= 8;
    if (S.ai && ai[i] !== (S.ai === "yes" ? 1 : 0)) f |= 16;
    if (icI >= 0 && ic[i] !== icI) f |= 32;
    if (disI >= 0 && dis[i] !== disI) f |= 64;
    if (stI >= 0 && st[i] !== stI) f |= 128;
    if (szI >= 0 && SZ[i] !== szI) f |= 256;
    if ((f & ~3) === 0) { const j = yrs.get(fy[i]); R.ya[j * 3 + (an[i] == null ? 2 : an[i])]++; }
    if (f === 0) { R.rows.push(i); if (C.amt[i]) R.money += C.amt[i]; R.an[an[i] == null ? 2 : an[i]]++; }
    else if (f & (f - 1)) continue;
    if (!f || f === 1) { R.y[yrs.get(fy[i])]++; R.tot.y++; }
    if (!f || f === 2) { if (an[i] != null) R.fa[an[i]]++; R.tot.an++; }
    if (!f || f === 4) { for (let b = 0; b < 5; b++) if (at[i] & (1 << b)) R.at[b]++; R.tot.at++; }
    if (!f || f === 8) { for (let b = 0; b < 4; b++) if (lab[i] & (1 << b)) R.lab[b]++; R.tot.lab++; }
    if (!f || f === 16) { if (ai[i] != null) R.ai[ai[i]]++; R.tot.ai++; }
    if (!f || f === 32) { R.ic[ic[i]]++; R.tot.ic++; }
    if (!f || f === 64) { if (dis[i] != null) R.dis[dis[i]]++; R.tot.dis++; }
    if (!f || f === 128) { R.st[st[i]]++; R.tot.st++; }
    if (!f || f === 256) { R.size[SZ[i]]++; R.tot.size++; }
  }
  R.Q = Q;
  return R;
}
function sortRows(R) {
  const rows = R.rows, s = S.sort || (S.q ? "best" : "new");
  if (s === "best" && R.Q && !R.Q.empty) { const sc = R.Q.score; rows.sort((a, b) => sc[b] - sc[a] || a - b); }
  else if (s === "amount") rows.sort((a, b) => (C.amt[b] || 0) - (C.amt[a] || 0) || a - b);
  else if (s === "title") rows.sort((a, b) => TL[a] < TL[b] ? -1 : TL[a] > TL[b] ? 1 : a - b);
  // "new": rows are stored newest first
}

/* ---------- rendering ---------- */
const sep = '<span class="sep" aria-hidden="true">·</span>';
const anText = v => v === 1 ? "Uses live animals" : v === 0 ? "No live animals found" : "Not labeled";
const aiText = v => v === 1 ? "yes" : v === 0 ? "no" : v === 2 ? "unclear" : "not labeled";
const bits = (m, names) => names.filter((_, b) => m & (1 << b));
function row(i) {
  const a = C.an[i], dot = `<span class="dot ${a === 1 ? "yes" : a === 0 ? "no" : "na"}">${anText(a)}</span>`;
  const ats = bits(C.at[i] || 0, T.animals), labs = bits(C.lab[i] || 0, LAB_NAMES);
  const tags = ats.concat(labs).map(t => `<span class="tag">${esc(t)}</span>`).join("") + (C.ai[i] === 1 ? '<span class="tag">AI</span>' : "");
  const how = a == null ? "<p>This grant has no label: the labeling software gave no usable answer for it.</p>"
    : `<p>This label is based on the grant's public summary and can be wrong. <a href="brief.html#method">See how labels were made.</a></p>`
      + (a === 1 ? `<p>Animals named in the summary: ${ats.length ? esc(ats.join(", ")) : "no species named"}.</p>` : "")
      + (labs.length ? `<p>Lab-grown models named: ${esc(labs.join(", "))}.</p>` : "")
      + `<p>Uses AI in the research: ${aiText(C.ai[i])}.${C.dis[i] != null ? " Disease area: " + esc(T.dis[C.dis[i]]) + "." : ""}</p>`;
  const st = T.st[C.st[i]];
  return `<article class="g"><div class="gtop">${dot}${tags}<span>Fiscal year ${C.fy[i]}</span><span>${esc(C.core[i])}</span></div>`
    + `<h3>${esc(C.title[i])}</h3>`
    + `<p class="meta">${esc(T.orgs[C.org[i]] || "Organization not listed")}${st ? ", " + esc(st) : ""}${sep}<abbr title="${esc(T.ic_names[C.ic[i]])}">${esc(T.ic[C.ic[i]])}</abbr>${sep}${moneyShort(C.amt[i])}${sep}<a href="https://reporter.nih.gov/project-details/${C.id[i]}">NIH record</a></p>`
    + `<details><summary>How this was classified</summary>${how}</details></article>`;
}
let last = null;
function render() {
  if (!T) return;
  const t0 = performance.now();
  setControls();
  const R = compute(); sortRows(R); last = R;
  // counts beside each choice
  document.querySelectorAll('input[name=y]').forEach(e => setCount(e, e.value === "all" ? R.tot.y : R.y[YEARS.indexOf(+e.value)]));
  document.querySelectorAll('input[name=an]').forEach(e => setCount(e, e.value === "" ? R.tot.an : R.fa[e.value === "yes" ? 1 : 0]));
  document.querySelectorAll('input[name=at]').forEach(e => setCount(e, R.at[e.value]));
  document.querySelectorAll('input[name=lab]').forEach(e => setCount(e, R.lab[e.value]));
  document.querySelectorAll('input[name=ai]').forEach(e => setCount(e, e.value === "" ? R.tot.ai : R.ai[e.value === "yes" ? 1 : 0]));
  const sel = (id, all, order, name, count, total, value) => {
    $(id).innerHTML = `<option value="">${all} (${num(total)})</option>` + order.map(j => `<option value="${esc(value(j))}"${R[count][j] ? "" : ' class="dim"'}>${esc(name(j))} (${num(R[count][j])})</option>`).join("");
    $(id).value = S[id];
  };
  sel("ic", "All institutes", buildControls.icOrder, j => `${T.ic[j]}: ${T.ic_names[j]}`, "ic", R.tot.ic, j => T.ic[j]);
  sel("dis", "All disease areas", T.dis.map((_, j) => j), j => T.dis[j], "dis", R.tot.dis, j => T.dis_keys[j]);
  sel("st", "All states and places", buildControls.stOrder, j => T.st_names[j], "st", R.tot.st, j => T.st[j] || "none");
  sel("size", "All sizes", SIZE.map((_, j) => j), j => SIZE[j][1], "size", R.tot.size, j => SIZE[j][0]);
  // summary
  const n = R.rows.length, lab = R.an[0] + R.an[1];
  $("count").textContent = n ? `${num(n)} ${n === 1 ? "grant" : "grants"}` : "No grants match";
  let line = n ? `${money(R.money)} first-year funding` : "No grants match. Try a broader word or remove a filter.";
  if (n && !S.an && lab) line += lab >= 20 ? `${sep}${(100 * R.an[1] / lab).toFixed(1)}% plan to use live animals` : `${sep}${num(R.an[1])} of ${num(lab)} plan to use live animals`;
  if (n && R.an[2]) line += `${sep}${num(R.an[2])} not labeled`;
  $("sumline").innerHTML = line;
  // bars, one per year: every filter except year and live animals
  $("mix").innerHTML = YEARS.map((y, j) => {
    const a = R.ya[j * 3 + 1], b = R.ya[j * 3], t = a + b, on = y >= S.y0 && y <= S.y1, only = S.y0 === y && S.y1 === y;
    const val = !loadedAll && y !== YN ? "loading" : !t ? "none" : t >= 20 ? `${(100 * a / t).toFixed(0)}% of ${num(t)}` : `${num(a)} of ${num(t)}`;
    const lbl = !t ? `${y}: no grants` : t >= 20 ? `${y}: ${(100 * a / t).toFixed(1)}% of ${num(t)} grants plan to use live animals` : `${y}: ${a} of ${t} grants plan to use live animals`;
    return `<button type="button" class="yr${on ? "" : " off"}" data-y="${y}" aria-pressed="${only}" aria-label="${lbl}. Show only ${y}."><b>${y}</b>`
      + `<span class="bar" aria-hidden="true">${t ? `<i class="y" style="width:${100 * a / t}%"></i><i class="n" style="width:${100 * b / t}%"></i>` : ""}</span><span class="v">${val}</span></button>`;
  }).join("");
  $("mixnote").textContent = S.an ? "The bars ignore the live-animal filter. It applies only to the list." : "Choose a year to show only that year.";
  // chips
  const chips = [];
  if (S.q) chips.push(["q", `Search: ${S.q}`]);
  if (S.y0 !== Y0 || S.y1 !== YN) chips.push(["y", S.y0 === S.y1 ? `Fiscal year ${S.y0}` : `Fiscal years ${S.y0} to ${S.y1}`]);
  if (S.an) chips.push(["an", S.an === "yes" ? "Uses live animals" : "No live animals found"]);
  AN_KEYS.forEach((_, b) => { if (S.at & (1 << b)) chips.push(["at" + b, T.animals[b]]); });
  LAB_KEYS.forEach((_, b) => { if (S.lab & (1 << b)) chips.push(["lab" + b, LAB_NAMES[b]]); });
  if (S.ai) chips.push(["ai", S.ai === "yes" ? "Uses AI" : "No AI"]);
  if (S.ic) chips.push(["ic", S.ic]);
  if (S.dis) chips.push(["dis", T.dis[T.dis_keys.indexOf(S.dis)] || S.dis]);
  if (S.st) chips.push(["st", S.st === "none" ? "Outside the US or not listed" : T.st_names[T.st.indexOf(S.st)] || S.st]);
  if (S.size) chips.push(["size", (SIZE.find(s => s[0] === S.size) || [, S.size])[1]]);
  $("chips").innerHTML = chips.map(([k, t]) => `<button type="button" class="chip" data-k="${k}" aria-label="Remove filter: ${esc(t)}">${esc(t)} <span aria-hidden="true">×</span></button>`).join("")
    + (chips.length > 1 ? '<button type="button" class="linkbtn" data-k="all">Reset all</button>' : "");
  $("ftoggle").textContent = chips.length ? `Filters (${chips.length})` : "Filters";
  // typo note
  const fx = R.Q && R.Q.fixes.length ? R.Q.fixes : [];
  $("fuzzy").innerHTML = fx.length ? "Also showing close spellings: " + fx.map(([w, alts]) => `${alts.map(a => `“${esc(a)}”`).join(", ")} for “${esc(w)}”`).join("; ") + "." : "";
  $("loadnote").textContent = loadedAll ? "" : S.y1 < YN || S.y0 < YN ? `Showing ${YN} grants while the other years load…` : "";
  // list
  $("list").innerHTML = n ? R.rows.slice(0, S.shown).map(row).join("") : '<p class="empty">No grants match. Try a broader word or remove a filter.</p>';
  const left = n - S.shown; $("more").hidden = left <= 0; $("more").textContent = `Show ${Math.min(25, left)} more (${num(left)} left)`;
  render.ms = performance.now() - t0;
}

/* ---------- events ---------- */
const go = () => { S.shown = 25; writeHash(); render(); };
function onChange(e) {
  const el = e.target;
  if (el.name === "y") { if (el.value === "all") { S.y0 = Y0; S.y1 = YN; } else S.y0 = S.y1 = +el.value; }
  else if (el.id === "y0" || el.id === "y1") { const a = +$("y0").value, b = +$("y1").value; S.y0 = Math.min(a, b); S.y1 = Math.max(a, b); }
  else if (el.name === "an") S.an = el.value;
  else if (el.name === "ai") S.ai = el.value;
  else if (el.name === "at") S.at ^= 1 << el.value;
  else if (el.name === "lab") S.lab ^= 1 << el.value;
  else if (["ic", "dis", "st", "size"].includes(el.id)) S[el.id] = el.value;
  else return;
  go();
}
function boot() {
  buildControls();
  $("xf").addEventListener("change", onChange);
  let t; $("q").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { S.q = $("q").value.trim(); if (S.sort === "best" && !S.q) S.sort = ""; go(); }, 150); });
  $("sform").addEventListener("submit", e => { e.preventDefault(); clearTimeout(t); S.q = $("q").value.trim(); go(); });
  $("sort").addEventListener("change", () => { S.sort = $("sort").value; go(); });
  $("mix").addEventListener("click", e => { const b = e.target.closest(".yr"); if (!b) return; const y = +b.dataset.y;
    if (S.y0 === y && S.y1 === y) { S.y0 = Y0; S.y1 = YN; } else S.y0 = S.y1 = y; go(); });
  $("chips").addEventListener("click", e => { const b = e.target.closest("[data-k]"); if (!b) return; const k = b.dataset.k;
    if (k === "all") { blank(); }
    else if (k === "y") { S.y0 = Y0; S.y1 = YN; } else if (k.startsWith("at")) S.at &= ~(1 << +k.slice(2)); else if (k.startsWith("lab")) S.lab &= ~(1 << +k.slice(3));
    else S[k] = ""; go(); $("chips").querySelector("button") ? $("chips").querySelector("button").focus() : $("q").focus(); });
  const reset = () => { blank(); $("q").value = ""; go(); };
  $("reset1").addEventListener("click", reset);
  $("more").addEventListener("click", () => { S.shown += 25; render(); });
  $("ftoggle").addEventListener("click", () => { const o = !$("xf").classList.contains("open"); $("xf").classList.toggle("open", o); $("ftoggle").setAttribute("aria-expanded", String(o)); });
  $("copy").addEventListener("click", () => { const b = $("copy"), done = ok => { b.textContent = ok ? "Link copied" : "Copy failed"; setTimeout(() => b.textContent = "Copy link", 1600); };
    try { navigator.clipboard.writeText(location.href).then(() => done(true), () => done(false)); } catch (e) { done(false); } });
  $("dl").addEventListener("click", download);
  $("try").addEventListener("click", e => { const a = e.target.closest("a"); if (!a) return;
    e.preventDefault(); clearTimeout(t); S.q = new URLSearchParams(a.getAttribute("href").slice(1)).get("q"); $("q").value = S.q;
    if (S.sort === "best") S.sort = ""; go(); });
  addEventListener("hashchange", () => { readHash(); $("q").value = S.q; render(); });
}
function download() {
  if (!last) return;
  const q = v => { const s = String(v == null ? "" : v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
  const head = ["nih_application_id", "project_number", "fiscal_year", "title", "organization", "state", "institute", "first_year_funding_usd",
    "live_animals", "animals_named", "lab_grown_models", "uses_ai", "disease_area", "nih_record"];
  const lines = [head.join(",")].concat(last.rows.map(i => [C.id[i], C.core[i], C.fy[i], C.title[i], T.orgs[C.org[i]], T.st[C.st[i]], T.ic[C.ic[i]],
    C.amt[i], anText(C.an[i]), bits(C.at[i] || 0, T.animals).join("; "), bits(C.lab[i] || 0, LAB_NAMES).join("; "), aiText(C.ai[i]),
    C.dis[i] != null ? T.dis[C.dis[i]] : "", "https://reporter.nih.gov/project-details/" + C.id[i]].map(q).join(",")));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([lines.join("\n") + "\n"], {type: "text/csv"}));
  a.download = "biomedical-methods-atlas.csv"; document.body.appendChild(a); a.click(); a.remove();
  download.n = last.rows.length;
}
/* phones: filters start folded */
if (!matchMedia("(max-width: 860px)").matches) $("xf").classList.add("open");
readHash(); $("q").value = S.q;
const t0 = performance.now();
fetch("data/grants_newest.json").then(r => r.json()).then(d => {
  T = d; append(d.rows); delete d.rows; buildIndex(); boot(); render();
  window.EXPLORER = {timing: {newest: Math.round(performance.now() - t0)}};
  return fetch("data/grants_older.json").then(r => r.json());
}).then(d => {
  append(d.rows); QC = {q: null}; buildIndex(); loadedAll = true; render();
  EXPLORER.timing.all = Math.round(performance.now() - t0); EXPLORER.timing.index = buildIndex.ms;
}).catch(err => { console.error(err); $("count").textContent = "The grants couldn't be loaded. Please reload the page."; });
/* hooks for testing in the browser */
window.EXPLORER_API = {S, C, get N() { return N; }, get last() { return last; }, render, compute, search, readHash, get loadedAll() { return loadedAll; }, get renderMs() { return render.ms; }, get downloadN() { return download.n; }, download};
})();
