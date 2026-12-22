/* Shared helpers for the three pages. No numbers live here: every figure comes from the data that
   analyze.py writes into each page (window.D). */
const fmt = {
  pct: v => v.toFixed(1) + "%",
  pts: v => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(1),
  num: n => n.toLocaleString("en-US"),
  abs: v => Math.abs(v).toFixed(1),
  cap: s => /^[a-z][A-Z]/.test(s) ? s : s[0].toUpperCase() + s.slice(1),
};
/* Line chart of the live-animal and lab-based shares by fiscal year, with 95% interval bands. */
function shareChart(svg, D) {
  const Y = D.years, rows = Y.map(y => D.by_year[y]);
  const series = [["an", "live_animals", "Plan to use live animals"], ["lab", "lab_based", "Plan to use lab-grown models"]];
  const draw = () => {
    const W = svg.clientWidth, H = svg.clientHeight, L = 40, R = 16, T = 12, B = 28;
    if (!W) return;
    const x = i => L + i / (Y.length - 1) * (W - L - R), y = v => T + (1 - v / 50) * (H - T - B);
    let s = "";
    for (let v = 0; v <= 50; v += 10) s += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="ax" x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v}%</text>`;
    Y.forEach((yr, i) => { if (W > 520 || i % 2 === 0) s += `<text class="ax" x="${x(i)}" y="${H - 8}" text-anchor="middle">${yr}</text>`; });
    for (const [c, k, name] of series) {
      const P = rows.map(r => r[k]);
      s += `<path class="b-${c}" d="M${P.map((p, i) => x(i) + "," + y(p.ci[1])).join("L")}L${P.map((p, i) => x(i) + "," + y(p.ci[0])).reverse().join("L")}Z"/>`;
      s += `<polyline class="l-${c}" points="${P.map((p, i) => x(i) + "," + y(p.pct)).join(" ")}"/>`;
      s += `<text class="lbl" x="${x(0)}" y="${y(P[0].pct) - 10}" fill="var(--${c})">${name}</text>`;
    }
    svg.innerHTML = s;
  };
  draw(); new ResizeObserver(draw).observe(svg);
  svg.setAttribute("aria-label", series.map(([, k, name]) => `${name}: ${Y.map(yr => `${yr} ${fmt.pct(D.by_year[yr][k].pct)}`).join(", ")}`).join(". ") + ".");
}
function yearTable(table, D) {
  table.innerHTML = `<thead><tr><th scope="col">Fiscal year</th><th scope="col">Grants labeled</th><th scope="col">Plan to use live animals</th><th scope="col">95% interval</th><th scope="col">Plan to use lab-grown models</th><th scope="col">95% interval</th></tr></thead><tbody>`
    + D.years.map(y => { const r = D.by_year[y], a = r.live_animals, b = r.lab_based;
      return `<tr><th scope="row">${y}</th><td>${fmt.num(r.labeled)}</td><td>${fmt.pct(a.pct)} (${fmt.num(a.k)})</td><td>${fmt.pct(a.ci[0])}–${fmt.pct(a.ci[1])}</td><td>${fmt.pct(b.pct)} (${fmt.num(b.k)})</td><td>${fmt.pct(b.ci[0])}–${fmt.pct(b.ci[1])}</td></tr>`; }).join("") + "</tbody>";
}
/* Fill every element with data-v="path.to.value" (and optional data-f="pct|pts|num"). */
function fillData(D, root = document) {
  root.querySelectorAll("[data-v]").forEach(el => {
    const v = el.dataset.v.split(".").reduce((o, k) => o[k], D);
    el.textContent = el.dataset.f ? fmt[el.dataset.f](v) : v;
  });
}
