/* Shared helpers for the three pages. No numbers live here: every figure comes from the data that
   analyze.py writes into each page (window.D). */
const fmt = {
  pct: v => v.toFixed(1) + "%",
  pts: v => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(1),
  num: n => n.toLocaleString("en-US"),
  abs: v => Math.abs(v).toFixed(1),
  cap: s => /^[a-z][A-Z]/.test(s) ? s : s[0].toUpperCase() + s.slice(1),
};
/* Line chart of the live-animal, lab-based and AI shares by fiscal year, with 95% interval bands. */
function shareChart(svg, D) {
  const Y = D.years, rows = Y.map(y => D.by_year[y]);
  const series = [["an", "live_animals", "Plan to use live animals"], ["lab", "lab_based", "Plan to use lab-grown models"], ["ai", "ai", "Plan to use AI"]];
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
      const end = c === "ai", j = end ? P.length - 1 : 0;   // the AI label sits at the right end, clear of the lab-grown label
      s += `<text class="lbl" x="${x(j)}" y="${y(P[j].pct) - 10}" text-anchor="${end ? "end" : "start"}" fill="var(--${c})">${name}</text>`;
    }
    svg.innerHTML = s;
  };
  draw(); new ResizeObserver(draw).observe(svg);
  svg.setAttribute("aria-label", series.map(([, k, name]) => `${name}: ${Y.map(yr => `${yr} ${fmt.pct(D.by_year[yr][k].pct)}`).join(", ")}`).join(". ") + ".");
}
function yearTable(table, D) {
  table.innerHTML = `<thead><tr><th scope="col">Fiscal year</th><th scope="col">Grants labeled</th><th scope="col">Plan to use live animals</th><th scope="col">95% interval</th><th scope="col">Plan to use lab-grown models</th><th scope="col">95% interval</th><th scope="col">Plan to use AI</th><th scope="col">95% interval</th></tr></thead><tbody>`
    + D.years.map(y => { const r = D.by_year[y], a = r.live_animals, b = r.lab_based, c = r.ai;
      return `<tr><th scope="row">${y}</th><td>${fmt.num(r.labeled)}</td><td>${fmt.pct(a.pct)} (${fmt.num(a.k)})</td><td>${fmt.pct(a.ci[0])} to ${fmt.pct(a.ci[1])}</td><td>${fmt.pct(b.pct)} (${fmt.num(b.k)})</td><td>${fmt.pct(b.ci[0])} to ${fmt.pct(b.ci[1])}</td><td>${fmt.pct(c.pct)} (${fmt.num(c.k)})</td><td>${fmt.pct(c.ci[0])} to ${fmt.pct(c.ci[1])}</td></tr>`; }).join("") + "</tbody>";
}
/* Fill every element with data-v="path.to.value" (and optional data-f="pct|pts|num"). */
function fillData(D, root = document) {
  root.querySelectorAll("[data-v]").forEach(el => {
    const v = el.dataset.v.split(".").reduce((o, k) => o[k], D);
    el.textContent = el.dataset.f ? fmt[el.dataset.f](v) : v;
  });
}
/* Light and dark themes. The page head sets data-theme before drawing (from the saved choice, else the computer's
   setting); this wires up the switch in the top bar and follows the computer's setting until the reader picks one. */
(function () {
  const root = document.documentElement, mq = matchMedia("(prefers-color-scheme: dark)");
  const saved = () => { try { return localStorage.getItem("theme"); } catch (e) { return null; } };
  const SUN = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/></svg>';
  const MOON = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>';
  const show = () => document.querySelectorAll(".theme").forEach(b => { const dark = root.dataset.theme === "dark";
    const say = dark ? "Switch to light theme" : "Switch to dark theme";
    b.innerHTML = dark ? SUN : MOON; b.setAttribute("aria-label", say); b.title = say; b.removeAttribute("aria-pressed"); });
  mq.addEventListener("change", () => { if (!saved()) { root.dataset.theme = mq.matches ? "dark" : "light"; show(); } });
  document.addEventListener("click", e => {
    const b = e.target.closest(".theme"); if (!b) return;
    root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem("theme", root.dataset.theme); } catch (err) {}
    show(); dispatchEvent(new Event("themechange"));
  });
  show();
})();
