// MarketRiskLab website. All numbers come from data/site.json, written by marketrisk.report in CI.
// Forecasts and P&L are stored in basis points of portfolio value.
'use strict';

const COLORS = {hs: '#f47230', fhs: '#257de0', ewma: '#8e8e93', mc: '#00b894'};
const PORT_NAMES = {equity: 'Equity (100% SPY)', balanced: 'Balanced multi-asset', conservative: 'Conservative'};
const RANGES = {all: ['Full sample', null, null], gfc: ['2008 crisis', '2008-06-01', '2009-06-30'], covid: ['COVID 2020', '2020-01-15', '2020-06-30'],
  rates: ['2022 rates', '2022-01-01', '2022-12-31'], recent: ['Last 12 months', 'last', null]};
const state = {port: 'balanced', level: '99', focus: 'fhs', range: 'all'};
let D = null;

const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const pct = (x, d = 2) => x === null || x === undefined ? '–' : (Math.abs(100 * x) < 0.5 * 10 ** -d ? 0 : 100 * x).toFixed(d) + '%';
const bpPct = (b, d = 2) => (b / 100).toFixed(d) + '%';
const fmtP = p => p === null || p === undefined ? '–' : p < 0.001 ? '<0.001' : p.toFixed(3);
const usd = x => '$' + Math.round(x).toLocaleString('en-US');
const narrow = () => window.innerWidth < 640;

function divColor(t) {               // red below 0, gray at 0, blue above
  const a = Math.min(1, Math.abs(t)), g = [239, 239, 239], hi = t >= 0 ? [27, 100, 190] : [208, 57, 58];
  const c = g.map((v, i) => Math.round(v + (hi[i] - v) * a));
  return `background:rgb(${c.join(',')});color:${a > .55 ? '#fff' : '#1d1d1f'}`;
}
const chip = (ok, text) => `<span class="badge ${ok === null ? '' : ok ? 'good' : 'bad'}">${text}</span>`;

const charts = new Map();
function draw(id, option, height) {
  const el = document.getElementById(id);
  if (!el || !window.echarts) return null;
  if (height) el.style.height = height + 'px';
  let c = charts.get(id);
  if (!c) { c = echarts.init(el); charts.set(id, c); }
  c.setOption({textStyle: {fontFamily: '-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,sans-serif'}, animationDuration: 250, ...option}, true);
  return c;
}
window.addEventListener('resize', () => charts.forEach(c => c.resize()));
const AXIS = {axisLine: {lineStyle: {color: '#d2d2d7'}}, axisLabel: {color: '#6e6e73'}, splitLine: {lineStyle: {color: '#f0f0f3'}}};
const TIP = {backgroundColor: '#fff', borderColor: '#e6e6eb', textStyle: {color: '#1d1d1f', fontSize: 12}, extraCssText: 'box-shadow:0 4px 18px #0000001a;border-radius:10px;'};
const segs = (id, items, on) => `<div class="segs" id="${id}">${items.map(([v, l]) => `<button class="seg ${v === on ? 'on' : ''}" data-v="${v}">${esc(l)}</button>`).join('')}</div>`;
function bindSegs(id, fn) {
  $('#' + id).addEventListener('click', e => { const b = e.target.closest('[data-v]'); if (!b) return;
    $('#' + id).querySelectorAll('.seg').forEach(s => s.classList.toggle('on', s === b)); fn(b.dataset.v); });
}

// ---------------------------------------------------------------- derived data
const series = () => D.series[state.port];
const varKey = m => `${m}_var${state.level === '99' ? '99' : '975'}`;
const alpha = () => state.level === '99' ? .01 : .025;
function exceptions(m) {
  const s = series(), v = s[varKey(m)];
  return s.pnl.map((p, i) => -p > v[i]);
}
function rolling(hits, w = 250) {
  const out = []; let n = 0;
  hits.forEach((h, i) => { n += h; if (i >= w) n -= hits[i - w]; if (i >= w - 1) out.push(n); });
  return out;
}
const row = (m, period = 'Full sample') => D.backtests.find(r => r.portfolio === state.port && r.model === m && r.period === period);

// ---------------------------------------------------------------- page
function render() {
  const m = D.meta;
  $('#app').innerHTML = `
  <section class="hero"><span class="pill">${m.forecast_days.toLocaleString()} trading days · 11 ETFs · ${esc(m.first_forecast.slice(0, 7))} to ${esc(m.last)}</span>
    <h1>Which VaR model would have survived 2008, 2020 and 2022?</h1>
    <p>Four one-day VaR and Expected Shortfall models, re-estimated every day on data available at the time, then scored with the tests
    regulators and model validators use. Daily multi-asset ETF data, refreshed monthly.</p></section>

  <div class="card controls mr">
    <div><label>Portfolio</label>${segs('port', Object.entries(PORT_NAMES), state.port)}</div>
    <div><label>VaR level</label>${segs('lvl', [['99', '99% (Basel)'], ['975', '97.5% (ES level)']], state.level)}</div>
  </div>

  <div class="card" id="scorecard"><h2>Backtest scorecard</h2><p class="sub" id="score-sub"></p><div id="score"></div></div>

  <div class="card"><div class="row-head"><div><h2>Daily loss vs VaR</h2><p class="sub">Bars: realized daily loss. Lines: VaR forecast made the day before. Dots: exceptions of the highlighted model. Click legend items to hide a model; drag the slider to zoom.</p></div></div>
    <div class="ctrl-row">${segs('focus', D.order.map(k => [k, D.models[k]]), state.focus)}${segs('range', Object.entries(RANGES).map(([k, v]) => [k, v[0]]), state.range)}</div>
    <div id="varchart" class="chart"></div></div>

  <div class="card"><h2>Basel traffic light</h2><p class="sub">Exceptions of 99% VaR in the last 250 trading days. Green 0 to 4, yellow 5 to 9, red 10 or more.</p><div id="tl" class="chart"></div></div>

  <div class="card"><h2>By period</h2><p class="sub">Exceptions against the number expected. Red: more than expected; blue: fewer.</p><div id="periods"></div></div>

  <div class="card" id="today"><h2>Risk today</h2><p class="sub" id="today-sub"></p><div class="kpis four" id="todaykpi"></div><div id="contrib"></div></div>

  <div class="card" id="stress"><h2>Historical stress replay</h2><p class="sub">Today's weights run through real crisis windows.</p><div id="stresst"></div></div>

  <div class="card"><h2>GARCH(1,1)-t estimates</h2><p class="sub">Latest refit, one row per ETF. Persistence (alpha + beta) near 1 means shocks to volatility fade slowly; low degrees of freedom mean fat tails.</p><div id="garch"></div></div>

  <div class="card" id="method"><h2>Method</h2>${methodHtml()}</div>`;

  bindSegs('port', v => { state.port = v; update(); });
  bindSegs('lvl', v => { state.level = v; update(); });
  bindSegs('focus', v => { state.focus = v; drawVar(); });
  bindSegs('range', v => { state.range = v; drawVar(); });
  update();
  drawGarch();
}

function update() {
  drawScore(); drawVar(); drawTL(); drawPeriods(); drawToday(); drawStress();
}

function verdict(r, lvl) {
  const pk = lvl === '99' ? r.kupiec_p_99 : r.kupiec_p_975;
  const pi = r.christoffersen_ind_p_99;
  const issues = [];
  const n = lvl === '99' ? r.exceptions_99 : r.exceptions_975, e = lvl === '99' ? r.expected_99 : r.expected_975;
  if (pk < .05) issues.push(n > e ? 'too many exceptions' : 'too few exceptions');
  if (pi < .05) issues.push('exceptions cluster');
  if (r.z2_zone !== 'green') issues.push('ES too small');
  return issues.length ? chip(false, 'Fails: ' + issues.join(', ')) : chip(true, 'Passes');
}

function drawScore() {
  const lvl = state.level, rows = D.order.map(m => ({m, ...row(m)}));
  const e = lvl === '99' ? rows[0].expected_99 : rows[0].expected_975;
  $('#score-sub').textContent = `${PORT_NAMES[state.port]}, ${rows[0].days.toLocaleString()} forecast days. About ${Math.round(e)} exceptions expected at ${lvl === '99' ? '99' : '97.5'}%. Tests at 5% significance.`;
  $('#score').innerHTML = `<div class="scroll-x"><table class="table score"><thead><tr><th>Model</th><th>Exceptions</th><th>Rate</th><th>Kupiec p<br><span class="tiny">right count?</span></th>
    <th>Christoffersen p<br><span class="tiny">independent? (99%)</span></th><th>ES Z2<br><span class="tiny">tail size, 97.5%</span></th><th>Years in red<br><span class="tiny">rolling 250d</span></th><th>Avg 99% VaR</th><th class="left">Verdict</th></tr></thead>
    <tbody>${rows.map(r => { const n = lvl === '99' ? r.exceptions_99 : r.exceptions_975, pk = lvl === '99' ? r.kupiec_p_99 : r.kupiec_p_975;
      return `<tr><td><i class="swatch" style="background:${COLORS[r.m]}"></i><b>${esc(D.models[r.m])}</b></td>
        <td><span class="cellchip" style="${divColor(-(n / e - 1) / 1.2)}">${n}</span></td><td>${pct(n / r.days)}</td>
        <td class="${pk < .05 ? 'neg' : ''}">${fmtP(pk)}</td><td class="${r.christoffersen_ind_p_99 < .05 ? 'neg' : ''}">${fmtP(r.christoffersen_ind_p_99)}</td>
        <td>${chip(r.z2_zone === 'green', r.z2_es975.toFixed(2) + ' ' + r.z2_zone)}</td><td>${r.tl_red === null ? '–' : pct(r.tl_red, 0)}</td>
        <td>${pct(r.avg_var99)}</td><td class="left">${verdict(r, lvl)}</td></tr>`; }).join('')}</tbody></table></div>`;
}

function drawVar() {
  const s = series(), dates = D.dates, hits = exceptions(state.focus);
  const [, a, b] = RANGES[state.range];
  let start = 0, end = 100;
  if (a) {
    const from = a === 'last' ? dates.length - 252 : dates.findIndex(d => d >= a);
    const to = b ? dates.findIndex(d => d > b) : dates.length;
    start = 100 * Math.max(0, from) / dates.length; end = 100 * (to < 0 ? dates.length : to) / dates.length;
  }
  const key = varKey('');
  draw('varchart', {
    grid: {left: 8, right: 16, top: 36, bottom: 52, containLabel: true},
    legend: {top: 0, left: 0, textStyle: {color: '#6e6e73'}, selected: {[D.models.mc]: false}},
    tooltip: {...TIP, trigger: 'axis', formatter: ps => {
      const i = ps[0].dataIndex;
      return `<b>${dates[i]}</b><br>Loss: ${bpPct(-s.pnl[i])}<br>` + D.order.map(m => `<span style="color:${COLORS[m]}">●</span> ${esc(D.models[m])}: ${bpPct(s[m + key][i])}${-s.pnl[i] > s[m + key][i] ? ' <b style="color:#b23c41">exception</b>' : ''}`).join('<br>');
    }},
    dataZoom: [{type: 'inside', start, end}, {type: 'slider', start, end, height: 18, bottom: 6, borderColor: '#e6e6eb', fillerColor: '#257de014', handleStyle: {color: '#257de0'}}],
    xAxis: {type: 'category', data: dates, ...AXIS},
    yAxis: {type: 'value', ...AXIS, axisLabel: {color: '#6e6e73', formatter: v => (v / 100) + '%'}},
    series: [
      {name: 'Daily loss', type: 'bar', data: s.pnl.map(v => -v), itemStyle: {color: '#d2d2d7'}, barCategoryGap: '0%', large: true},
      ...D.order.map(m => ({name: D.models[m], type: 'line', data: s[m + key], symbol: 'none', sampling: 'lttb',
        lineStyle: {width: m === state.focus ? 1.8 : 1, color: COLORS[m], opacity: m === state.focus ? 1 : .75}, itemStyle: {color: COLORS[m]}})),
      {name: 'Exceptions', type: 'scatter', symbolSize: 6, itemStyle: {color: '#b23c41'}, z: 5,
        data: s.pnl.map((v, i) => hits[i] ? -v : null)},
    ],
  }, narrow() ? 340 : 420);
}

function drawTL() {
  const dates = D.dates.slice(249), s = series();
  const lines = D.order.map(m => {
    const v = s[m + '_var99'], hits = s.pnl.map((p, i) => -p > v[i]);
    return {m, data: rolling(hits)};
  });
  const top = Math.max(12, ...lines.flatMap(l => l.data)) + 2;
  draw('tl', {
    grid: {left: 8, right: 16, top: 36, bottom: 8, containLabel: true},
    legend: {top: 0, left: 0, textStyle: {color: '#6e6e73'}},
    tooltip: {...TIP, trigger: 'axis', valueFormatter: v => v + ' exceptions'},
    xAxis: {type: 'category', data: dates, ...AXIS},
    yAxis: {type: 'value', max: top, ...AXIS},
    series: lines.map((l, i) => ({name: D.models[l.m], type: 'line', step: 'end', data: l.data, symbol: 'none', sampling: 'lttb',
      lineStyle: {width: 1.4, color: COLORS[l.m]}, itemStyle: {color: COLORS[l.m]},
      markArea: i ? undefined : {silent: true, data: [
        [{yAxis: 0, itemStyle: {color: '#e8f5ee'}}, {yAxis: 4.5}], [{yAxis: 4.5, itemStyle: {color: '#fbf2e2'}}, {yAxis: 9.5}],
        [{yAxis: 9.5, itemStyle: {color: '#fbeaea'}}, {yAxis: top}]]}})),
  }, 300);
}

function drawPeriods() {
  const periods = D.periods.filter(p => p !== 'Full sample'), lvl = state.level;
  $('#periods').innerHTML = `<div class="scroll-x"><table class="table"><thead><tr><th>Model</th>${periods.map(p => `<th>${esc(p)}</th>`).join('')}</tr></thead>
    <tbody>${D.order.map(m => `<tr><td><i class="swatch" style="background:${COLORS[m]}"></i>${esc(D.models[m])}</td>${periods.map(p => {
      const r = row(m, p); if (!r) return '<td>–</td>';
      const n = lvl === '99' ? r.exceptions_99 : r.exceptions_975, e = lvl === '99' ? r.expected_99 : r.expected_975;
      return `<td><span class="cellchip" style="${divColor(-(n / e - 1) / 1.5)}">${n}</span> <span class="tiny">/ ${e.toFixed(0)}</span></td>`; }).join('')}</tr>`).join('')}</tbody></table></div>`;
}

function drawToday() {
  const L = D.latest[state.port], last = D.dates[D.dates.length - 1];
  $('#today-sub').textContent = `One-day forecasts for the next trading day after ${last}, per $1 million of ${PORT_NAMES[state.port]}.`;
  $('#todaykpi').innerHTML = D.order.map(m => `<div class="kpi"><span><i class="swatch" style="background:${COLORS[m]}"></i>${esc(D.models[m])}</span>
    <strong>${pct(L[m].var99)}</strong><small>99% VaR ${usd(L[m].var99 * 1e6)} · 97.5% ES ${usd(L[m].es975 * 1e6)}</small></div>`).join('');
  if (state.port !== 'balanced') { $('#contrib').innerHTML = '<p class="note">Component ES is published for the balanced portfolio.</p>'; return; }
  const c = D.component_es975_balanced, w = D.meta.portfolios.balanced.weights, total = Object.values(c).reduce((a, b) => a + b, 0);
  const rows = Object.keys(c).sort((a, b) => c[b] - c[a]);
  const max = Math.max(...rows.map(t => Math.max(w[t] || 0, c[t] / total)));
  $('#contrib').innerHTML = `<h3 class="mt">Where the tail risk comes from</h3><p class="sub">Euler allocation of 97.5% ES (Filtered HS): each ETF's average loss on the portfolio's worst days, times its weight. The shares add up to 100%.</p>
    <div class="scroll-x"><table class="table alloc-t"><thead><tr><th>ETF</th><th class="left">Holds</th><th>Weight</th><th>Share of ES</th><th class="left bullet-h">Weight vs ES share <span class="leg"><i class="lg-band"></i>weight <i class="lg-w"></i>ES share</span></th></tr></thead>
    <tbody>${rows.map(t => `<tr><td><b>${t}</b></td><td class="left">${esc(D.meta.tickers[t][0])}</td><td>${pct(w[t] || 0, 0)}</td><td><b>${pct(c[t] / total, 1)}</b></td>
      <td class="left"><div class="bullet"><span class="band" style="left:0;width:${100 * (w[t] || 0) / max}%"></span>
      <span class="wbar" style="width:${Math.max(0, 100 * c[t] / total / max)}%;background:#257de0"></span></div></td></tr>`).join('')}</tbody></table></div>`;
}

function drawStress() {
  const ports = Object.keys(PORT_NAMES), rows = D.stress[state.port];
  $('#stresst').innerHTML = `<div class="scroll-x"><table class="table"><thead><tr><th>Scenario</th><th>Window</th>${ports.map(p => `<th>${esc(PORT_NAMES[p])}</th>`).join('')}<th>Worst day</th><th>Worst 10 days</th></tr></thead>
    <tbody>${rows.map((r, i) => `<tr><td>${esc(r.scenario)}</td><td class="tiny">${r.start} to ${r.end}</td>${ports.map(p => {
      const v = D.stress[p][i].total; return `<td${p === state.port ? ' class="selcol"' : ''}><span class="cellchip" style="${divColor(v / .4)}">${pct(v, 1)}</span></td>`; }).join('')}
      <td>${pct(r.worst_day, 1)} <span class="tiny">${r.worst_day_date}</span></td><td>${r.worst_10d === null ? '–' : pct(r.worst_10d, 1)}</td></tr>`).join('')}</tbody></table></div>
    <p class="note">Worst day and worst 10 days refer to ${esc(PORT_NAMES[state.port])}.</p>`;
}

function drawGarch() {
  const g = D.garch;
  $('#garch').innerHTML = `<div class="scroll-x"><table class="table"><thead><tr><th>ETF</th><th class="left">Holds</th><th>alpha</th><th>beta</th><th>Persistence</th><th>Degrees of freedom</th><th>Long-run vol (annual)</th></tr></thead>
    <tbody>${Object.entries(g).map(([t, x]) => `<tr><td><b>${t}</b></td><td class="left">${esc(D.meta.tickers[t][0])}</td><td>${x.alpha.toFixed(3)}</td><td>${x.beta.toFixed(3)}</td>
      <td>${x.persistence.toFixed(3)}</td><td>${x.nu.toFixed(1)}</td><td>${pct(x.long_run_vol_annual, 1)}</td></tr>`).join('')}</tbody></table></div>`;
}

function methodHtml() {
  const s = D.meta.settings;
  return `<details class="method" open><summary>Models</summary><ol>
    <li><b>Historical simulation.</b> The last ${s.window} days of asset returns, re-weighted with today's portfolio. VaR is the k-th worst loss with k = ceil(n(1 − a)); ES is the mean of the k worst.</li>
    <li><b>Filtered historical simulation.</b> GARCH(1,1) with Student-t innovations per ETF, estimated by maximum likelihood (own implementation, cross-checked against the arch package). The last ${s.window} days of standardized residuals are rescaled by tomorrow's volatility; residuals from the same day stay together, so cross-asset dependence is kept.</li>
    <li><b>EWMA normal.</b> RiskMetrics covariance with lambda = ${s.ewma_lambda}, normal distribution.</li>
    <li><b>Monte Carlo t-copula.</b> GARCH-t marginals joined by a Student-t copula; correlation from Kendall's tau, copula degrees of freedom by profile likelihood; ${s.mc_draws.toLocaleString()} draws a day.</li></ol>
    <p>GARCH and copula parameters are re-estimated every ${s.refit_every} trading days on up to ${s.garch_window} days of data; volatility updates daily. Every forecast uses only data available the day before.</p></details>
    <details class="method"><summary>Backtests</summary><ul>
    <li><b>Kupiec:</b> likelihood ratio test that the exception rate equals 1 − a (chi-squared, 1 df).</li>
    <li><b>Christoffersen:</b> tests whether an exception is more likely right after another one (independence, 1 df).</li>
    <li><b>Basel traffic light:</b> exceptions of 99% VaR in each rolling 250-day window; green 0 to 4, yellow 5 to 9, red 10 or more.</li>
    <li><b>Acerbi-Szekely Z2:</b> average size of losses beyond VaR relative to the ES forecast; 0 if ES is right, above 0.70 (yellow) or 1.8 (red) if ES is too small.</li></ul></details>
    <details class="method"><summary>Data and limitations</summary>
    <p>Eleven ETFs with daily history from ${esc(D.meta.first_return)}: ${Object.entries(D.meta.tickers).map(([t, v]) => `${t} (${esc(v[0])})`).join(', ')}.
    Prices are downloaded in GitHub Actions and never published; this page shows portfolio-level P&L, forecasts and test statistics only.
    Constant-weight portfolios rebalanced daily. One-day horizon only. Z2 uses the published approximate critical values rather than model-specific simulated ones.
    Independent research project, Duke University, Fuqua School of Business. Not investment advice.</p></details>`;
}

fetch('./data/site.json', {cache: 'no-cache'}).then(r => { if (!r.ok) throw Error('Could not load data'); return r.json(); })
  .then(d => {
    D = d; render();
    $('#foot').innerHTML = `Daily data to ${esc(D.meta.last)}, refreshed monthly by GitHub Actions. Built by Yunhao (Cayden) Wan.
      <a href="https://github.com/Caydenwan/MarketRiskLab" target="_blank" rel="noopener">Source code</a>
      <a href="https://riskpath-workbench.vercel.app/" target="_blank" rel="noopener">RiskPath</a>`;
  })
  .catch(err => { $('#app').innerHTML = `<div class="card"><h2>Could not load results</h2><p>${esc(err.message)}</p></div>`; });
