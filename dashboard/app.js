(async () => {
  "use strict";
  const D = await (await fetch("data.json")).json();
  const $ = (s, r = document) => r.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const W = D.meta.weeks, P = D.meta.partners, WI = Object.fromEntries(W.map((w, i) => [w, i]));
  const PN = Object.fromEntries(P.map((p) => [p.id, p.name]));
  const PCOL = { S1: "var(--p1)", S2: "var(--p2)", S3: "var(--p3)", S4: "var(--p4)", S5: "var(--p5)" };
  const SEV = { high: "var(--high)", medium: "var(--med)", low: "var(--low)" };
  const DONE = new Set(["Resolved", "Closed", "Rejected"]);
  const num = (n, d = 0) => (n == null || isNaN(n) ? "–" : Number(n).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }));
  const pct = (n, d = 1) => (n == null || isNaN(n) ? "–" : (n * 100).toFixed(d) + "%");
  const eur = (n) => { if (n == null || isNaN(n)) return "–"; const a = Math.abs(n); return "€" + (a >= 1e6 ? (n / 1e6).toFixed(2) + "M" : a >= 1e4 ? (n / 1e3).toFixed(0) + "k" : a >= 1e3 ? (n / 1e3).toFixed(1) + "k" : n.toFixed(0)); };
  const eur2 = (n) => (n == null || isNaN(n) ? "–" : "€" + Number(n).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  const wk = (w) => w.slice(5);
  const sum = (a, f) => a.reduce((s, r) => s + (typeof f === "function" ? f(r) : r[f]) || 0, 0);
  const wavg = (rows, f, wf) => { const t = sum(rows, wf); return t ? sum(rows, (r) => r[f] * r[wf]) / t : null; };
  const group = (rows, key) => { const m = new Map(); rows.forEach((r) => { const k = typeof key === "function" ? key(r) : r[key]; (m.get(k) || m.set(k, []).get(k)).push(r); }); return m; };

  const S = { parts: new Set(P.map((p) => p.id)), from: 0, to: W.length - 1 };
  const kpiRows = () => D.kpi.filter((r) => S.parts.has(r.partner_id) && WI[r.week_date] >= S.from && WI[r.week_date] <= S.to);
  const cubeRows = () => D.cube.filter((r) => S.parts.has(r.partner) && WI[r.week] >= S.from && WI[r.week] <= S.to);

  // ------------------------------------------------------------------ charts
  function niceCeil(v) { if (v <= 0) return 1; const e = Math.pow(10, Math.floor(Math.log10(v))); const f = v / e; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * e; }
  function lineChart({ series, labels, fmt = (v) => num(v), h = 250, min = 0, max = null, w = 720, marks = [] }) {
    const pl = 52, pr = 108, pt = 12, pb = 26, iw = w - pl - pr, ih = h - pt - pb;
    const vals = series.flatMap((s) => s.values).filter((v) => v != null);
    if (!vals.length) return '<p class="muted">No data for this selection.</p>';
    const ymax = max ?? niceCeil(Math.max(...vals) * 1.05), ymin = min;
    const x = (i) => pl + (labels.length > 1 ? (i * iw) / (labels.length - 1) : iw / 2);
    const y = (v) => pt + ih - ((v - ymin) / (ymax - ymin)) * ih;
    let g = "";
    for (let t = 0; t <= 4; t++) { const v = ymin + ((ymax - ymin) * t) / 4; g += `<line x1="${pl}" x2="${w - pr}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${pl - 8}" y="${y(v) + 4}" text-anchor="end">${fmt(v)}</text>`; }
    labels.forEach((l, i) => { g += `<text x="${x(i)}" y="${h - 8}" text-anchor="middle">${esc(l)}</text>`; });
    marks.forEach((m) => { const i = labels.indexOf(m.at); if (i >= 0) g += `<line x1="${x(i)}" x2="${x(i)}" y1="${pt}" y2="${pt + ih}" stroke="${m.color || "var(--acc)"}" stroke-dasharray="4 3"/><text x="${x(i) + 4}" y="${pt + 10}" class="lbl" style="fill:${m.color || "var(--acc)"}">${esc(m.label)}</text>`; });
    const ends = [];
    series.forEach((s) => {
      let d = "";
      s.values.forEach((v, i) => { if (v != null) d += (d ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1); });
      g += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2.2" stroke-linejoin="round"/>`;
      s.values.forEach((v, i) => { if (v != null) g += `<circle cx="${x(i)}" cy="${y(v)}" r="3" fill="${s.color}"><title>${esc(s.name)} · ${esc(labels[i])}: ${fmt(v)}</title></circle>`; });
      const li = s.values.map((v) => v != null).lastIndexOf(true);
      if (li >= 0) ends.push({ y: y(s.values[li]), name: s.name, color: s.color });
    });
    ends.sort((a, b) => a.y - b.y);
    for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 13) ends[i].y = ends[i - 1].y + 13;
    ends.forEach((e) => { g += `<text x="${w - pr + 8}" y="${e.y + 4}" class="lbl" style="fill:${e.color}">${esc(e.name)}</text>`; });
    return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img">${g}</svg>`;
  }
  const legend = (items) => `<div class="legend">${items.map(([c, l]) => `<span><i style="background:${c}"></i>${esc(l)}</span>`).join("")}</div>`;
  function bars(items, fmt = num, max = null) {
    const m = max ?? Math.max(...items.map((i) => (i.parts ? sum(i.parts, "value") : i.value)), 1e-9);
    return items.map((i) => {
      const parts = i.parts || [{ value: i.value, color: i.color || "var(--acc)" }];
      const tot = sum(parts, "value");
      return `<div class="hb"><div class="l" title="${esc(i.label)}">${esc(i.label)}</div><div class="t">${parts.map((p) => `<span style="width:${(p.value / m) * 100}%;background:${p.color}" title="${esc(p.label || "")}: ${fmt(p.value)}"></span>`).join("")}</div><div class="v">${i.text ?? fmt(tot)}</div></div>`;
    }).join("");
  }
  const heat = (v, max, rgb = "192,38,45") => (v == null ? "" : `background:rgba(${rgb},${Math.min(0.75, (v / (max || 1)) * 0.75).toFixed(2)})`);
  const dot = (p) => `<i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${PCOL[p]};margin-right:6px"></i>`;

  // ------------------------------------------------------------------ filters
  const GLOBAL = new Set(["overview", "partners", "trends", "resolution"]);
  function drawFilters() {
    const el = $("#filters");
    const page = current();
    el.hidden = !GLOBAL.has(page);
    if (el.hidden) return;
    el.innerHTML = `<div class="chips" role="group" aria-label="Partners">${P.map((p) => `<button class="chip" aria-pressed="${S.parts.has(p.id)}" data-p="${p.id}" title="${esc(p.name)}">${dotChip(p.id)}${esc(p.id)} · ${esc(p.name.split(" ")[0])}</button>`).join("")}</div>
      <label class="sel">From <select id="f-from">${W.map((w, i) => `<option value="${i}" ${i === S.from ? "selected" : ""}>${w}</option>`).join("")}</select></label>
      <label class="sel">To <select id="f-to">${W.map((w, i) => `<option value="${i}" ${i === S.to ? "selected" : ""}>${w}</option>`).join("")}</select></label>`;
    el.querySelectorAll(".chip").forEach((b) => (b.onclick = () => { const id = b.dataset.p; if (S.parts.has(id) && S.parts.size === 1) return; S.parts.has(id) ? S.parts.delete(id) : S.parts.add(id); render(); }));
    $("#f-from").onchange = (e) => { S.from = +e.target.value; if (S.to < S.from) S.to = S.from; render(); };
    $("#f-to").onchange = (e) => { S.to = +e.target.value; if (S.from > S.to) S.from = S.to; render(); };
  }
  const dotChip = (p) => `<i style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${PCOL[p]};margin-right:6px"></i>`;

  // ------------------------------------------------------------------ pages
  const PAGES = [["overview", "Executive overview"], ["partners", "Partner data quality"], ["explorer", "Discrepancy explorer"], ["matching", "Matching performance"], ["trends", "Trends and change"], ["resolution", "Resolution tracking"], ["method", "Method and definitions"]];
  const current = () => { const h = location.hash.replace("#/", ""); return PAGES.some(([k]) => k === h) ? h : "overview"; };
  const CATL = { value_mismatch: "Value mismatch", missing_value: "Missing value", quantity_mismatch: "Quantity mismatch", missing_record: "Missing record", duplicate: "Duplicate", price_change: "Price change", invalid_value: "Invalid value", unit_currency_issue: "Unit or currency issue" };

  function overview() {
    const rows = kpiRows(), cube = cubeRows();
    const records = sum(rows, "records"), matched = sum(rows, "matched_rows");
    const last = rows.filter((r) => WI[r.week_date] === S.to);
    const exp = sum(last, "price_exposure_eur"), unc = sum(last, "unconfirmed_exposure_eur");
    const open = sum(cube.filter((r) => !DONE.has(r.status)), "n");
    const byWeek = [...group(rows, "week_date")].sort();
    const labels = byWeek.map(([w]) => wk(w));
    const ser = (f, wf, name, color) => ({ name, color, values: byWeek.map(([, rs]) => wavg(rs, f, wf)) });
    const trend = lineChart({ series: [{ name: "Match rate", color: "var(--p1)", values: byWeek.map(([, rs]) => sum(rs, "matched_rows") / sum(rs, "records")) }, ser("discrepancy_rate", "matched_rows", "Discrepancy rate", "var(--p3)"), ser("straight_through_rate", "records", "Straight-through", "var(--p2)")], labels, fmt: (v) => pct(v, 0), max: 1 });
    const cats = [...group(cube, "category")].map(([c, rs]) => ({ label: CATL[c] || c, parts: ["high", "medium", "low"].map((s) => ({ label: s, color: SEV[s], value: sum(rs.filter((r) => r.severity === s), "n") })), tot: sum(rs, "n") })).sort((a, b) => b.tot - a.tot);
    const catExp = [...group(cube, "category")].map(([c, rs]) => [c, sum(rs, "exposure")]).sort((a, b) => b[1] - a[1]);
    const byPartner = P.filter((p) => S.parts.has(p.id)).map((p) => ({ label: p.id + " · " + p.name, value: sum(last.filter((r) => r.partner_id === p.id), "price_exposure_eur"), color: PCOL[p.id] })).sort((a, b) => b.value - a.value);
    const q = (w) => wavg(rows.filter((r) => WI[r.week_date] === w), "quality_score", "records");
    const topCat = cats[0], topP = byPartner[0];
    const take = [
      `${num(records)} records from ${S.parts.size} partner${S.parts.size > 1 ? "s" : ""} were processed. ${pct(matched / records)} matched a master product; ${pct(wavg(rows, "straight_through_rate", "records"))} passed straight through with no discrepancy.`,
      topCat ? `${esc(topCat.label)} is the most common discrepancy type (${num(topCat.tot)}). The largest confirmed money at risk sits in ${esc(CATL[catExp[0][0]] || catExp[0][0])}.` : "",
      topP && topP.value ? `${esc(topP.label)} carries the largest confirmed price exposure in the latest selected week: ${eur(topP.value)} (${pct(topP.value / exp, 0)} of ${eur(exp)}).` : "",
      q(S.from) != null && S.to > S.from ? `Average partner quality score moved from ${num(q(S.from), 1)} to ${num(q(S.to), 1)} over the selected weeks.` : "",
    ].filter(Boolean);
    return `<h1>Executive overview</h1><p class="lead">Where supplier data and the internal master disagree, how often, and what it costs. Use the partner and week filters above.</p>
      <div class="kpis">
        <div class="kpi"><b>${num(records)}</b><span>records processed</span></div>
        <div class="kpi"><b>${pct(matched / records)}</b><span>match rate</span></div>
        <div class="kpi"><b>${pct(wavg(rows, "discrepancy_rate", "matched_rows"))}</b><span>discrepancy rate (matched records)</span></div>
        <div class="kpi"><b>${eur(exp)}</b><span>confirmed price exposure, week of ${esc(W[S.to])}</span></div>
        <div class="kpi"><b>${num(open)}</b><span>open discrepancies <span class="sim">simulated status</span></span></div>
        <div class="kpi"><b>${num(sum(rows, "hours_saved_estimate"), 0)} h</b><span>estimated manual review hours saved</span></div>
      </div>
      <div class="take"><b>What stands out</b><ul>${take.map((t) => `<li>${t}</li>`).join("")}</ul></div>
      <div class="grid g2">
        <div class="card"><h2>Match, discrepancy and straight-through rates by week</h2><p class="muted">Straight-through must be read with precision: see Matching performance.</p>${trend}</div>
        <div class="card"><h2>Discrepancies by type and severity</h2><p class="muted">All weeks in the selection, every severity.</p>${bars(cats, num)}${legend([[SEV.high, "High"], [SEV.medium, "Medium"], [SEV.low, "Low"]])}</div>
      </div>
      <div class="grid g2" style="margin-top:14px">
        <div class="card"><h2>Confirmed price exposure by partner</h2><p class="muted">|supplier price in EUR − master price| × quantity, week of ${esc(W[S.to])}. Matches still awaiting review (${eur(unc)}) are excluded.</p>${bars(byPartner, eur)}</div>
        <div class="card"><h2>Confirmed exposure by discrepancy type</h2><p class="muted">Summed over the selected weeks, so persistent problems count each week. Price and quantity types only.</p>${bars(catExp.filter((c) => c[1] > 0).map(([c, v]) => ({ label: CATL[c] || c, value: v })), eur)}</div>
      </div>`;
  }

  const RULEDESC = { V01: "Supplier item id is empty", V02: "Item id does not match partner format", V03: "Quantity is negative", V04: "Unit price not above zero", V05: "Weight has no accepted unit", V06: "Currency has no exchange rate", V07: "Date cannot be parsed", V08: "EAN check digit is wrong", M01: "Product name is missing", M02: "Unit price is missing", M03: "Weight is missing" };
  const TRDESC = { "T01": "Decimal comma to point", "T02": "Weight converted to kg", "T03": "Price converted to EUR", "T04": "EAN cleaned to digits", "T05": "Brand normalized", "T06": "Name normalized", "T07": "Date parsed to ISO", "T08": "Duplicate row flagged" };
  function partners() {
    const rank = D.rank.filter((r) => S.parts.has(r.partner_id));
    const sel = S.sel && S.parts.has(S.sel) ? S.sel : rank[0].partner_id;
    const r0 = D.rank.find((r) => r.partner_id === sel), w = D.meta.quality_weights;
    const comps = [["Completeness", r0.completeness_rate, w.completeness], ["Validity", r0.validity_rate, w.validity], ["Uniqueness (1 − duplicate rate)", 1 - r0.duplicate_rate, w.uniqueness], ["Consistency", r0.consistency_rate, w.consistency]];
    const total = sum(comps, (c) => 100 * c[1] * c[2]);
    const fields = ["name", "price", "weight", "ean", "mpn"];
    const nulls = {}; D.quality.profile.forEach((p) => { (nulls[p.partner_id] = nulls[p.partner_id] || {})[p.standard_field] = p.null_rate; });
    const val = [...group(D.quality.validation.filter((v) => S.parts.has(v.partner_id)), "rule_id")].map(([id, rs]) => ({ id, type: rs[0].rule_type, failed: sum(rs, "failed"), checked: sum(rs, "checked") })).sort((a, b) => b.failed - a.failed);
    const tr = {}; D.quality.transformations.forEach((t) => { (tr[t.partner_id] = tr[t.partner_id] || {})[t.rule_id.slice(0, 3)] = t.rows_affected / t.rows_total; });
    const trKeys = Object.keys(TRDESC);
    return `<h1>Partner data quality</h1><p class="lead">A transparent scorecard: every score shows its components, weights and formula.</p>
      <div class="card"><h2>Scorecard and ranking</h2><p class="muted">Average over all eight weekly submissions. Click a row to see how its score is built.</p>
      <div class="scroll"><table><thead><tr><th>Rank</th><th>Partner</th><th class="n">Quality score</th><th class="n">Completeness</th><th class="n">Validity</th><th class="n">Duplicate rate</th><th class="n">Consistency</th><th class="n">Match rate</th><th class="n">Discrepancy rate</th><th class="n">Change first→last wk</th></tr></thead><tbody>
      ${rank.map((r) => `<tr class="click" data-p="${r.partner_id}" ${r.partner_id === sel ? 'style="background:var(--acc-soft)"' : ""}><td>${r.quality_rank}</td><td>${dot(r.partner_id)}${esc(r.partner_name)} (${esc(r.country)})</td><td class="n"><b>${num(r.avg_quality_score, 1)}</b></td><td class="n">${pct(r.completeness_rate)}</td><td class="n">${pct(r.validity_rate)}</td><td class="n">${pct(r.duplicate_rate)}</td><td class="n">${pct(r.consistency_rate)}</td><td class="n">${pct(r.match_rate)}</td><td class="n">${pct(r.discrepancy_rate)}</td><td class="n" style="color:${r.score_change < 0 ? "var(--high)" : "var(--ok)"}">${r.score_change > 0 ? "+" : ""}${num(r.score_change, 1)}</td></tr>`).join("")}</tbody></table></div></div>
      <div class="grid g2" style="margin-top:14px">
        <div class="card"><h2>How ${esc(PN[sel])}'s score is built</h2><p class="muted">score = 100 × (0.35 × completeness + 0.30 × validity + 0.15 × uniqueness + 0.20 × consistency)</p>
          ${bars(comps.map((c) => ({ label: c[0], parts: [{ value: 100 * c[1] * c[2], color: "var(--acc)", label: "points" }], text: `${pct(c[1])} × ${c[2]} = ${num(100 * c[1] * c[2], 1)}` })), (v) => num(v, 1), 40)}
          <p><b>Total: ${num(total, 1)} / 100</b> <span class="muted">(weights are documented and editable in config/rules.json)</span></p></div>
        <div class="card"><h2>Missing values by field</h2><p class="muted">Share of empty cells in the raw files. Dash means the partner never sends the field.</p>
          <div class="scroll"><table class="heat"><thead><tr><th>Partner</th>${fields.map((f) => `<th class="n">${f}</th>`).join("")}</tr></thead><tbody>
          ${P.filter((p) => S.parts.has(p.id)).map((p) => `<tr><td>${dot(p.id)}${p.id}</td>${fields.map((f) => { const v = (nulls[p.id] || {})[f]; return `<td style="${heat(v, 0.4)}">${v == null ? "–" : pct(v)}</td>`; }).join("")}</tr>`).join("")}</tbody></table></div></div>
      </div>
      <div class="grid g2" style="margin-top:14px">
        <div class="card"><h2>Which validation rules fail most often?</h2><p class="muted">Rules V are value-validity checks; M are required-value checks.</p>
          ${bars(val.map((v) => ({ label: `${v.id} · ${RULEDESC[v.id]}`, value: v.failed, color: v.type === "validity" ? "var(--p3)" : "var(--p4)", text: `${num(v.failed)} (${pct(v.failed / v.checked, 1)})` })), num)}</div>
        <div class="card"><h2>Which format and unit fixes are needed most?</h2><p class="muted">Share of each partner's records that needed the transformation.</p>
          <div class="scroll"><table class="heat"><thead><tr><th>Partner</th>${trKeys.map((k) => `<th class="n" title="${TRDESC[k]}">${k}</th>`).join("")}</tr></thead><tbody>
          ${P.filter((p) => S.parts.has(p.id)).map((p) => `<tr><td>${dot(p.id)}${p.id}</td>${trKeys.map((k) => { const v = (tr[p.id] || {})[k]; return `<td style="${heat(v, 1, "29,78,216")}">${pct(v, 0)}</td>`; }).join("")}</tr>`).join("")}</tbody></table></div>
          <p class="muted">${trKeys.map((k) => `${k} ${TRDESC[k]}`).join(" · ")}</p></div>
      </div>`;
  }

  // ---- explorer
  const E = D.explorer, L = E.lookups;
  const ROWS = E.rows.map((r) => { const o = {}; E.cols.forEach((c, i) => (o[c] = r[i])); return { id: o.id, partner: L.partner_id[o.partner], week: L.week_date[o.week], category: L.category[o.category], field: L.field[o.field], severity: L.severity[o.severity], status: L.status[o.status], owner: L.owner[o.owner], match: L.match_status[o.match] || "", product: o.product, pcat: o.pcat >= 0 ? L.product_category[o.pcat] : "", item: o.item, a: o.a, b: o.b, pct: o.pct, exposure: o.exposure, days: o.days }; });
  const X = { partner: "", category: "", severity: "", status: "", owner: "", pcat: "", week: "", q: "", sort: "sev", dir: 1, limit: 150 };
  const SEVN = { high: 0, medium: 1, low: 2 };
  function explain(r) {
    const prod = E.products[r.product] ? `${E.products[r.product][0]} (${r.product})` : "this item", p = PN[r.partner], a = r.a, b = r.b;
    const d = (x, y) => Math.abs(x - y), pc = r.pct != null ? pct(Math.abs(r.pct), 1) : "";
    if (r.category === "value_mismatch" && r.field === "price") return `${p} submitted ${eur2(b)} (converted to EUR) for ${prod}, while the internal master has ${eur2(a)}: a difference of ${eur2(d(a, b))} or ${pc}.`;
    if (r.category === "value_mismatch" && r.field === "weight") return `${p} submitted ${num(b, 2)} kg for ${prod} while the internal record contains ${num(a, 2)} kg, a difference of ${num(d(a, b), 2)} kg or ${pc}.`;
    if (r.category === "value_mismatch") return `${p} changed its identifier for ${prod} from ${a} to ${b}.`;
    if (r.category === "quantity_mismatch") return `${p} reports ${num(b)} units for ${prod}; the internal record has ${num(a)}: a gap of ${num(d(a, b))} units (${pc}).`;
    if (r.category === "price_change") return `${p}'s price for ${prod} moved from ${eur2(a)} to ${eur2(b)} since its previous submission (${pc}).`;
    if (r.category === "missing_value") return `${r.field} is empty in ${p}'s submission for item ${r.item}${a != null ? `; the master has ${typeof a === "number" ? num(a, 2) : a}` : ""}.`;
    if (r.category === "invalid_value") return r.field === "quantity" ? `Quantity is negative (${b}) in ${p}'s submission for item ${r.item}.` : r.field === "price" ? `Unit price is ${b || 0}, but it must be greater than zero (item ${r.item}).` : `The ${r.field} value fails its validity check (item ${r.item}).`;
    if (r.category === "duplicate") return r.field === "row" ? `An identical row for item ${r.item} appears more than once in ${p}'s file.` : `${p} lists ${prod} under two supplier ids this week: ${a} and ${b}.`;
    if (r.category === "missing_record") return r.field === "absent_from_submission" ? `${p} supplied ${a || prod} in earlier weeks but it is absent from this submission.` : `${p}'s item ${r.item} has no match in the internal master.`;
    if (r.category === "unit_currency_issue") return `The ${r.field} value from ${p} looks like a unit or currency mix-up (${a} vs ${b}).`;
    return "";
  }
  function explorerRows() {
    const q = X.q.toLowerCase();
    let rows = ROWS.filter((r) => (!X.partner || r.partner === X.partner) && (!X.category || r.category === X.category) && (!X.severity || r.severity === X.severity) && (!X.status || r.status === X.status) &&
      (!X.owner || r.owner === X.owner) && (!X.pcat || r.pcat === X.pcat) && (!X.week || r.week === X.week) &&
      (!q || (r.item + " " + r.product + " " + ((E.products[r.product] || [""])[0])).toLowerCase().includes(q)));
    const k = { sev: (r) => SEVN[r.severity], exp: (r) => -(r.exposure || 0), pct: (r) => -Math.abs(r.pct || 0), week: (r) => -WI[r.week] }[X.sort];
    return rows.sort((a, b) => (k(a) - k(b)) * X.dir || (b.exposure || 0) - (a.exposure || 0));
  }
  function explorer() {
    const opt = (arr, cur, lab = (x) => x) => `<option value="">All</option>${arr.map((v) => `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(lab(v))}</option>`).join("")}`;
    return `<h1>Discrepancy explorer</h1><p class="lead">Filter by partner, type, severity, status, department, product category and week, then open a record to see both values side by side. Showing the top ${num(E.per_category_cap)} records per type by severity and money; the full table of ${num(E.total_rows_in_data)} is in <code>data/reporting/discrepancy.csv</code>.</p>
      <div class="card"><div class="row" id="xf">
        <label class="sel">Partner <select data-k="partner">${opt(L.partner_id, X.partner, (p) => p + " · " + PN[p])}</select></label>
        <label class="sel">Type <select data-k="category">${opt(L.category, X.category, (c) => CATL[c] || c)}</select></label>
        <label class="sel">Severity <select data-k="severity">${opt(L.severity, X.severity)}</select></label>
        <label class="sel">Status <select data-k="status">${opt(L.status, X.status)}</select></label>
        <label class="sel">Department <select data-k="owner">${opt(L.owner, X.owner)}</select></label>
        <label class="sel">Product category <select data-k="pcat">${opt(L.product_category, X.pcat)}</select></label>
        <label class="sel">Week <select data-k="week">${opt(L.week_date, X.week)}</select></label>
        <input type="search" id="xq" placeholder="Search item id or product" value="${esc(X.q)}" aria-label="Search">
      </div></div>
      <div class="card"><div class="row between"><h2 id="xcount"></h2><div class="row"><label class="sel">Sort by <select id="xs"><option value="sev">Severity</option><option value="exp">Money at risk</option><option value="pct">Size of difference</option><option value="week">Latest week</option></select></label><button class="btn" id="xdl">Download CSV</button></div></div>
      <p class="muted">Suggested = the product match still needs a person to confirm it, so the difference may be a wrong match.</p>
      <div class="scroll" style="max-height:640px"><table id="xt"></table></div><div class="row" style="margin-top:10px"><button class="btn" id="xmore">Show more</button></div></div>`;
  }
  function explorerTable() {
    const rows = explorerRows(), shown = rows.slice(0, X.limit);
    $("#xcount").textContent = `${num(rows.length)} matching records`;
    $("#xt").innerHTML = `<thead><tr><th>Severity</th><th>Type</th><th>Field</th><th>Partner</th><th>Week</th><th>Product</th><th class="n">Master / before</th><th class="n">Partner / after</th><th class="n">Diff %</th><th class="n">Exposure</th><th>Status</th><th>Match</th></tr></thead><tbody>${shown.map((r) =>
      `<tr class="click" data-id="${r.id}"><td><span class="pill ${r.severity}">${r.severity}</span></td><td>${esc(CATL[r.category])}</td><td>${esc(r.field)}</td><td>${dot(r.partner)}${r.partner}</td><td>${esc(r.week.slice(5))}</td><td>${esc((E.products[r.product] || ["", ""])[0] || r.item)}</td><td class="n">${fmtv(r.a)}</td><td class="n">${fmtv(r.b)}</td><td class="n">${r.pct != null ? pct(r.pct, 1) : "–"}</td><td class="n">${r.exposure ? eur(r.exposure) : "–"}</td><td>${esc(r.status)}</td><td>${r.match === "suggested" ? '<span class="pill medium">suggested</span>' : r.match ? "confirmed" : "–"}</td></tr>`).join("")}</tbody>`;
    $("#xmore").hidden = shown.length >= rows.length;
    $("#xt").querySelectorAll("tr.click").forEach((tr) => (tr.onclick = () => drawer(ROWS.find((r) => r.id === +tr.dataset.id))));
  }
  const fmtv = (v) => (v == null || v === "" ? "–" : typeof v === "number" ? num(v, Math.abs(v) < 100 && v % 1 ? 2 : 0) : esc(String(v).slice(0, 28)));
  function drawer(r) {
    const d = $("#drawer"), pr = E.products[r.product];
    d.hidden = false;
    d.innerHTML = `<button class="btn x" id="dx">Close</button><span class="pill ${r.severity}">${r.severity}</span> <span class="pill">${esc(CATL[r.category])}</span><h2 style="margin-top:10px">${esc(pr ? pr[0] : "Item " + r.item)}</h2>
      <p class="muted">${esc(r.product || "no master product")} · ${esc(pr ? pr[1] : "")} · ${esc(PN[r.partner])} · week of ${esc(r.week)}</p>
      <p>${esc(explain(r))}</p>
      <div class="sbs"><div><small>Internal master / previous</small><b>${fmtv(r.a)}</b></div><div><small>Partner submission</small><b>${fmtv(r.b)}</b></div></div>
      <table><tbody><tr><td>Field</td><td>${esc(r.field)}</td></tr><tr><td>Difference</td><td>${r.pct != null ? pct(r.pct, 1) : "–"}</td></tr><tr><td>Estimated exposure</td><td>${r.exposure ? eur2(r.exposure) : "not applicable"}</td></tr><tr><td>Supplier item id</td><td>${esc(r.item || "–")}</td></tr>
      <tr><td>Product match</td><td>${r.match === "suggested" ? "Suggested: needs review before it is trusted" : r.match || "–"}</td></tr><tr><td>Department</td><td>${esc(r.owner)}</td></tr><tr><td>Status <span class="sim">simulated</span></td><td>${esc(r.status)}${r.days != null ? ` (${num(r.days, 1)} days to close)` : ""}</td></tr></tbody></table>
      <p class="muted">Both source values are always kept; nothing in the original data is overwritten.</p>`;
    $("#dx").onclick = () => (d.hidden = true);
  }
  function explorerBind() {
    explorerTable();
    $("#xf").querySelectorAll("select").forEach((s) => (s.onchange = () => { X[s.dataset.k] = s.value; X.limit = 150; explorerTable(); }));
    $("#xq").oninput = (e) => { X.q = e.target.value; X.limit = 150; explorerTable(); };
    $("#xs").value = X.sort; $("#xs").onchange = (e) => { X.sort = e.target.value; explorerTable(); };
    $("#xmore").onclick = () => { X.limit += 300; explorerTable(); };
    $("#xdl").onclick = () => {
      const rows = explorerRows(), cell = (v) => { const s = String(v ?? ""); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
      const head = ["id", "severity", "category", "field", "partner", "week", "product_id", "supplier_item", "value_master_or_before", "value_partner_or_after", "pct_diff", "exposure_eur", "status", "department", "match_status"];
      const csv = [head, ...rows.map((r) => [r.id, r.severity, r.category, r.field, r.partner, r.week, r.product, r.item, r.a, r.b, r.pct, r.exposure, r.status, r.owner, r.match])].map((r) => r.map(cell).join(",")).join("\n");
      const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = "discrepancies_filtered.csv"; a.click(); URL.revokeObjectURL(a.href);
    };
  }

  function matching() {
    const m = D.matching, M = Object.fromEntries(m.methods.map((x) => [x.method, x])), all = M["all methods"];
    const names = { exact_ean: "Exact: EAN", exact_mpn: "Exact: part number", exact_identifier: "Exact: conflicting ids", rule_brand_name: "Rule: brand + name words", fuzzy_name_brand: "Fuzzy: name similarity" };
    const meths = Object.keys(names).map((k) => ({ key: k, ...M[k] }));
    const th = m.thresholds, cfgT = D.meta.matching.fuzzy_threshold;
    const labels = th.map((t) => String(t.threshold));
    const chart = lineChart({ series: [{ name: "Precision", color: "var(--p1)", values: th.map((t) => t.overall_precision) }, { name: "Recall", color: "var(--p3)", values: th.map((t) => t.overall_recall) }, { name: "F1", color: "var(--p2)", values: th.map((t) => t.f1) }], labels, min: 0.96, max: 1, fmt: (v) => pct(v, 1), marks: [{ at: String(cfgT), label: "used: " + cfgT }] });
    const ec = group(m.entity_counts, (r) => r.match_type + "|" + r.status);
    const ent = (mt, st) => sum(ec.get(mt + "|" + st) || [], "items");
    const unm = sum(m.unmatched, "items"), items = sum(m.entity_counts, "items") + unm;
    const det = D.detection;
    return `<h1>Matching performance</h1><p class="lead">Every match is scored against the generator's ground truth. Precision = correct matches ÷ matches made. Recall = correct matches ÷ records that truly belong to a master product. Records, not items.</p>
      <div class="kpis"><div class="kpi"><b>${pct(all.precision, 2)}</b><span>match precision (all methods)</span></div><div class="kpi"><b>${pct(all.recall, 2)}</b><span>match recall</span></div>
        <div class="kpi"><b>${pct(M["all confirmed"].precision, 2)}</b><span>precision of confirmed matches</span></div><div class="kpi"><b>${pct(M["all suggested"].precision, 1)}</b><span>precision of suggested matches (need review)</span></div>
        <div class="kpi"><b>${num(unm)}</b><span>of ${num(items)} supplier items left unmatched</span></div></div>
      <div class="card"><h2>Accuracy by matching method</h2><div class="scroll"><table><thead><tr><th>Method</th><th class="n">Records matched</th><th class="n">Correct</th><th class="n">Precision</th><th class="n">Share of all true matches</th><th>Status given</th></tr></thead><tbody>
      ${meths.map((x) => `<tr><td>${names[x.key]}</td><td class="n">${num(x.matched)}</td><td class="n">${num(x.correct)}</td><td class="n">${pct(x.precision, 2)}</td><td class="n">${pct(x.share_of_true_matches, 1)}</td><td>${x.key === "fuzzy_name_brand" ? "suggested" : "confirmed (or suggested if brand/name disagree)"}</td></tr>`).join("")}
      <tr><td><b>All methods</b></td><td class="n"><b>${num(all.matched)}</b></td><td class="n"><b>${num(all.correct)}</b></td><td class="n"><b>${pct(all.precision, 2)}</b></td><td class="n"><b>${pct(all.recall, 2)}</b></td><td></td></tr></tbody></table></div>
      <p class="muted">Uncertain matches are labelled <b>suggested</b>, never silently confirmed: all fuzzy matches, plus identifier matches where brand or name disagree (${num(ent("exact_ean", "suggested") + ent("exact_mpn", "suggested") + ent("exact_identifier", "suggested"))} items). Money figures count confirmed matches only.</p></div>
      <div class="grid g2" style="margin-top:14px"><div class="card"><h2>Which fuzzy threshold balances false matches and misses?</h2><p class="muted">End-to-end precision, recall and F1 as the fuzzy similarity threshold moves. F1 peaks at ${m.best_threshold}; the pipeline uses ${cfgT}. Lower thresholds buy recall at the cost of precision.</p>${chart}${legend([["var(--p1)", "Precision"], ["var(--p3)", "Recall"], ["var(--p2)", "F1"]])}</div>
        <div class="card"><h2>Error detection against the injected problems</h2><p class="muted">What the pipeline flagged versus every problem the generator planted.</p><div class="scroll"><table><thead><tr><th>Problem</th><th class="n">Injected</th><th class="n">Precision</th><th class="n">Recall</th></tr></thead><tbody>${det.map((d) => `<tr title="${esc(d.note || "")}"><td>${esc(d.problem_type)}</td><td class="n">${num(d.injected)}</td><td class="n" style="${heat(1 - (d.precision ?? 1), 0.3, "217,119,6")}">${pct(d.precision, 1)}</td><td class="n" style="${heat(1 - (d.recall ?? 1), 0.3, "217,119,6")}">${pct(d.recall, 1)}</td></tr>`).join("")}</tbody></table></div></div></div>
      <div class="card"><h2>Limits worth knowing</h2><p class="muted">The data is synthetic and most partners send barcodes or part numbers, so exact matching does most of the work. On real data expect lower recall and plan for a labelled sample to re-tune the threshold. Price-change recall is lowest because an item absent the week before has nothing to compare with.</p></div>`;
  }

  function trends() {
    const rows = kpiRows(), ws = W.slice(S.from, S.to + 1), labels = ws.map(wk);
    const wow = D.wow.filter((r) => S.parts.has(r.partner_id) && WI[r.week_date] >= S.from && WI[r.week_date] <= S.to);
    const line = (f, fmt, min = 0, max = null) => lineChart({ series: P.filter((p) => S.parts.has(p.id)).map((p) => ({ name: p.id, color: PCOL[p.id], values: ws.map((w) => (wow.find((r) => r.partner_id === p.id && r.week_date === w) || {})[f] ?? null) })), labels, fmt, min, max });
    const tot = P.filter((p) => S.parts.has(p.id)).map((p) => { const r = wow.filter((x) => x.partner_id === p.id); return { p, price: sum(r, "price_changes"), ids: sum(r, "identifier_changes"), miss: sum(r, "missing_products"), recs: sum(r, "records") }; });
    const qs = (w) => wavg(rows.filter((r) => r.week_date === w), "quality_score", "records");
    const dir = qs(ws[ws.length - 1]) - qs(ws[0]);
    const latest = wow.filter((r) => r.week_date === ws[ws.length - 1]);
    return `<h1>Trends and change detection</h1><p class="lead">Week over week: discrepancy volume, price changes, identifier changes and quality.</p>
      <div class="take"><b>Is quality improving or worsening?</b><ul><li>${ws.length < 2 ? "Select at least two weeks to see a trend." : `Average quality score ${dir < -0.05 ? "<b>worsened</b>" : dir > 0.05 ? "<b>improved</b>" : "stayed flat"}: ${num(qs(ws[0]), 1)} → ${num(qs(ws[ws.length - 1]), 1)}. Price changes accumulate while the internal master stays fixed, so more records drift out of tolerance every week.`}</li></ul></div>
      <div class="grid g2"><div class="card"><h2>Discrepancies per 1,000 records</h2>${line("discrepancies_per_1000", (v) => num(v, 0))}</div>
        <div class="card"><h2>Quality score</h2>${line("quality_score", (v) => num(v, 1), 90, 100)}</div>
        <div class="card"><h2>Price changes since previous submission</h2><p class="muted">Items whose price moved more than ${pct(D.meta.tolerances.price_pct, 0)}.</p>${line("price_changes", (v) => num(v, 0))}</div>
        <div class="card"><h2>Products missing from the weekly file</h2><p class="muted">Supplied earlier, absent this week.</p>${line("missing_products", (v) => num(v, 0))}</div></div>
      ${legend(P.filter((p) => S.parts.has(p.id)).map((p) => [PCOL[p.id], p.id + " · " + p.name]))}
      <div class="card" style="margin-top:14px"><h2>Who changes prices and identifiers most?</h2><div class="scroll"><table><thead><tr><th>Partner</th><th class="n">Price changes</th><th class="n">Per 1,000 records</th><th class="n">Identifier changes</th><th class="n">Missing-product events</th><th class="n">Discrepancies, latest wk vs previous</th></tr></thead><tbody>
      ${tot.sort((a, b) => b.price / b.recs - a.price / a.recs).map((t) => { const l = latest.find((r) => r.partner_id === t.p.id) || {}; return `<tr><td>${dot(t.p.id)}${esc(t.p.name)}</td><td class="n">${num(t.price)}</td><td class="n">${num((1000 * t.price) / t.recs, 1)}</td><td class="n">${num(t.ids)}</td><td class="n">${num(t.miss)}</td><td class="n">${l.wow_pct != null ? (l.wow_pct > 0 ? "+" : "") + pct(l.wow_pct, 1) : "–"}</td></tr>`; }).join("")}</tbody></table></div></div>`;
  }

  function resolution() {
    const cube = cubeRows(), R = D.resolution;
    const by = (k) => [...group(cube, k)].map(([key, rs]) => [key, sum(rs, "n")]);
    const statuses = ["New", "Under Review", "Assigned", "Waiting for Partner", "Resolution Proposed", "Reopened", "Resolved", "Closed", "Rejected"];
    const sc = Object.fromEntries(by("status"));
    const total = sum(cube, "n"), done = sum(cube.filter((r) => DONE.has(r.status)), "n");
    const wmean = (rows) => { const n = sum(rows, "n"); return n ? sum(rows, (r) => r.mean * r.n) / n : null; };
    const sevOpen = ["high", "medium", "low"].map((s) => ({ label: s[0].toUpperCase() + s.slice(1), parts: [{ label: "open", color: SEV[s], value: sum(cube.filter((r) => r.severity === s && !DONE.has(r.status)), "n") }, { label: "closed", color: "var(--line)", value: sum(cube.filter((r) => r.severity === s && DONE.has(r.status)), "n") }] }));
    const ageB = ["this week", "1-2 weeks", "3-4 weeks", "5+ weeks"];
    const age = ageB.map((b) => ({ label: b, parts: ["high", "medium", "low"].map((s) => ({ label: s, color: SEV[s], value: sum(R.ageing.filter((a) => a.ageing === b && a.severity === s), "open_items") })) }));
    const owners = [...group(D.workload, "owner")].map(([o, rs]) => ({ label: o, parts: ["high", "medium", "low"].map((s) => ({ label: s, color: SEV[s], value: sum(rs.filter((r) => r.severity === s), "open_items") })) }));
    return `<h1>Resolution tracking <span class="sim">simulated workflow</span></h1><p class="lead">Open versus resolved, ageing, resolution time and workload. The detection is real; the lifecycle statuses, owners and resolution times are simulated to show how tracking would look.</p>
      <div class="kpis"><div class="kpi"><b>${num(total - done)}</b><span>open discrepancies</span></div><div class="kpi"><b>${pct(done / total, 0)}</b><span>resolved, closed or rejected</span></div>
        <div class="kpi"><b>${num(wmean(R.category), 1)} d</b><span>average days to resolve</span></div><div class="kpi"><b>${num(sum(R.response, (r) => r.mean * r.n) / sum(R.response, "n"), 0)} h</b><span>average partner response time</span></div></div>
      <div class="grid g2"><div class="card"><h2>Status of every discrepancy</h2>${bars(statuses.map((s) => ({ label: s, value: sc[s] || 0, color: DONE.has(s) ? "var(--ok)" : "var(--acc)" })), num)}</div>
        <div class="card"><h2>Open versus closed by severity</h2>${bars(sevOpen, num)}${legend([["var(--high)", "Open: high"], ["var(--med)", "Open: medium"], ["var(--low)", "Open: low"], ["var(--line)", "Closed"]])}</div>
        <div class="card"><h2>Ageing of open items</h2><p class="muted">All partners and weeks.</p>${bars(age, num)}${legend([[SEV.high, "High"], [SEV.medium, "Medium"], [SEV.low, "Low"]])}</div>
        <div class="card"><h2>Open workload by department</h2>${bars(owners, num)}${legend([[SEV.high, "High"], [SEV.medium, "Medium"], [SEV.low, "Low"]])}</div>
        <div class="card"><h2>Median days to resolve, by type</h2>${bars(R.category.sort((a, b) => b.median - a.median).map((r) => ({ label: CATL[r.category] || r.category, value: r.median })), (v) => num(v, 1))}</div>
        <div class="card"><h2>Partner response time (median hours)</h2><p class="muted">Time to answer a clarification request. Slow responders stretch resolution time.</p>${bars(R.response.sort((a, b) => b.median - a.median).map((r) => ({ label: r.partner_id + " · " + PN[r.partner_id], value: r.median, color: PCOL[r.partner_id] })), (v) => num(v, 0))}</div></div>`;
  }

  function method() {
    const m = D.meta, f = D.formulas;
    return `<h1>Method and definitions</h1><p class="lead">How raw supplier files become trusted reporting tables, and exactly how each number is defined.</p>
      <div class="card"><h2>Pipeline</h2><div class="flow"><span>Raw files (CSV, XLSX, JSON, XML)</span><i>→</i><span>Staging + load log</span><i>→</i><span>Profiling</span><i>→</i><span>Field mapping</span><i>→</i><span>Normalization (originals kept)</span><i>→</i><span>Validation</span><i>→</i><span>Entity matching</span><i>→</i><span>Reconciliation</span><i>→</i><span>Classification + severity</span><i>→</i><span>KPI marts</span><i>→</i><span>Dashboard</span></div>
        <p class="muted">${num(m.records)} records from 5 partners across ${m.weeks.length} weekly submissions, reconciled against ${num(m.master_products)} master products. ${num(m.discrepancies)} discrepancies detected. Everything is rerunnable with <code>python -m dre run</code>.</p></div>
      <div class="card"><h2>KPI definitions</h2><div class="scroll"><table><thead><tr><th>KPI</th><th>Definition</th></tr></thead><tbody>${Object.entries(f).map(([k, v]) => `<tr><td><b>${esc(k.replace(/_/g, " "))}</b></td><td style="white-space:normal">${esc(v)}</td></tr>`).join("")}</tbody></table></div></div>
      <div class="grid g2"><div class="card"><h2>Tolerances</h2><table><tbody>${Object.entries(m.tolerances).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="n">${v}</td></tr>`).join("")}</tbody></table><p class="muted">Price differences above 2% and weight differences above 5% (and 0.05 kg) count as mismatches. Quantity needs a gap above 10% and 5 units.</p></div>
        <div class="card"><h2>Severity</h2><p class="muted" style="font-size:14px">Price: high at €2,000 exposure or a 20% gap, medium at €300 or 8%. Quantity gaps use 10× higher money bars because inventory is not cash at risk. Invalid price and unit/currency issues are high. Missing price, duplicate product and missing records are medium. Everything else is low.</p></div>
        <div class="card"><h2>Assumptions</h2><p class="muted" style="font-size:14px">${esc(m.assumptions.note)} Manual review: ${m.assumptions.manual_minutes_per_record} min per record. Investigation of a flagged record: ${m.assumptions.review_minutes_per_discrepancy} min.</p></div>
        <div class="card"><h2>Honest limits</h2><p class="muted" style="font-size:14px">${esc(m.synthetic_note)} Accuracy figures are measured on synthetic data with strong identifiers, so real data will score lower. Exposure counts confirmed matches only and is a current-week estimate, not a loss.</p></div></div>`;
  }

  // ------------------------------------------------------------------ shell
  function render() {
    const page = current();
    $("#nav").innerHTML = PAGES.map(([k, l]) => `<a href="#/${k}" ${k === page ? 'aria-current="page"' : ""}>${l}</a>`).join("");
    $("#notice").innerHTML = `<div>${esc(D.meta.synthetic_note)}</div>`;
    drawFilters();
    $("#drawer").hidden = true;
    const html = { overview, partners, explorer, matching, trends, resolution, method }[page]();
    $("#page").innerHTML = html;
    if (page === "partners") $("#page").querySelectorAll("tr[data-p]").forEach((tr) => (tr.onclick = () => { S.sel = tr.dataset.p; render(); }));
    if (page === "explorer") explorerBind();
    window.scrollTo({ top: 0 });
  }
  window.addEventListener("hashchange", render);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#drawer").hidden = true; });
  render();
})().catch((e) => { document.getElementById("page").innerHTML = `<p class="muted">Could not load data.json: ${e.message}. Serve this folder over http (for example <code>python -m http.server</code>).</p>`; });
