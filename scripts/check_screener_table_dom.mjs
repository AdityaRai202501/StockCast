import fs from 'fs';
import vm from 'vm';

const projectRoot = process.argv[2] || process.cwd();
const payloadPath = process.argv[3];
if (!payloadPath) {
  console.error('usage: node scripts/check_screener_table_dom.mjs <projectRoot> <payload.json>');
  process.exit(2);
}
const payload = JSON.parse(fs.readFileSync(payloadPath, 'utf8'));
const metrics = payload.metrics || payload;
if (!Array.isArray(metrics) || metrics.length === 0) {
  throw new Error('no metrics');
}

const html = fs.readFileSync(`${projectRoot}/frontend/index.html`, 'utf8');
const ids = Array.from(html.matchAll(/id="([^"]+)"/g), (m) => m[1]);
class Element {
  constructor(tag, id = '') {
    this.tagName = tag.toUpperCase();
    this.id = id;
    this.children = [];
    this._text = '';
    this.className = '';
    this.hidden = false;
    this.title = '';
    this.value = '';
    this.disabled = false;
    this.attrs = {};
    this.listeners = {};
    this.dataset = {};
    this.classList = {
      toggle: (c, on) => {
        const set = new Set(this.className.split(/\s+/).filter(Boolean));
        if (on) set.add(c); else set.delete(c);
        this.className = Array.from(set).join(' ');
      },
      add: (c) => this.classList.toggle(c, true),
      remove: (c) => this.classList.toggle(c, false),
      contains: (c) => this.className.split(/\s+/).includes(c),
    };
    this.parentNode = null;
  }
  set textContent(v) { this._text = String(v); this.children = []; }
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(''); }
  appendChild(child) { child.parentNode = this; this.children.push(child); return child; }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k.startsWith('data-')) this.dataset[k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = String(v); }
  getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : (k === 'data-sort-key' ? this.dataset.sortKey || null : null); }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  dispatchEvent(evt) { (this.listeners[evt.type] || []).forEach((fn) => fn(evt)); return true; }
  dispatch(type) { this.dispatchEvent({ type, key: '', preventDefault() {} }); }
  querySelector(sel) {
    if (sel === '.sort-indicator') return this.children.find(c => (c.className || '').includes('sort-indicator')) || null;
    return null;
  }
}
const byId = {};
ids.forEach((id) => (byId[id] = new Element('div', id)));
const intervalButtons = ['1M', '6M', '1Y', '5Y'].map((iv) => { const e = new Element('button'); e.setAttribute('data-interval', iv); return e; });
const sortButtons = [];
for (const m of html.matchAll(/data-sort-key="([^"]+)"/g)) {
  const btn = new Element('button');
  btn.setAttribute('data-sort-key', m[1]);
  const indicator = new Element('span'); indicator.className = 'sort-indicator'; indicator.textContent = 'x';
  btn.appendChild(indicator);
  const th = new Element('th');
  th.setAttribute('aria-sort', 'none');
  th.appendChild(btn);
  sortButtons.push(btn);
}

const document = {
  getElementById: (id) => byId[id] || null,
  createElement: (tag) => new Element(tag),
  createTextNode: (text) => { const e = new Element('#text'); e.textContent = text; return e; },
  querySelectorAll: (sel) => {
    if (sel === '.interval-btn') return intervalButtons;
    if (sel === '.screener-sort-btn') return sortButtons;
    return [];
  }
};

let screenerCalls = 0;
const context = {
  document, console, URLSearchParams, AbortController, TextEncoder, TextDecoder,
  setTimeout, clearTimeout,
  Event: class Event { constructor(type, opts = {}) { this.type = type; this.bubbles = !!opts.bubbles; } },
  window: null,
};
context.window = context;
context.window.matchMedia = () => ({ matches: false });
context.window.StockCastCharts = {
  createPriceChart: () => ({}),
  createForecastChart: () => ({}),
  updatePriceChart: () => {},
  updateForecastChart: () => {},
};
context.fetch = async (path) => {
  let body;
  if (path === '/screener') { screenerCalls++; body = payload; }
  else if (path === '/symbols') { body = { symbols: [] }; }
  else if (path.startsWith('/prices/')) { body = { prices: [], currency: 'INR' }; }
  else throw new Error('unexpected ' + path);
  return { ok: true, status: 200, json: async () => body };
};

vm.createContext(context);
vm.runInContext(fs.readFileSync(`${projectRoot}/frontend/js/api.js`, 'utf8'), context);
vm.runInContext(fs.readFileSync(`${projectRoot}/frontend/js/app.js`, 'utf8'), context);

function isFiniteNumber(v) { return typeof v === 'number' && Number.isFinite(v); }
function fmtNum(v, digits) {
  if (!isFiniteNumber(v)) return null;
  return v.toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits });
}
function expectedCell(row, key) {
  if (key === 'ticker') return row.ticker || '';
  let v = null;
  let digits = 2;
  let suffix = '%';
  if (key === 'return_1m' || key === 'return_1y' || key === 'return_5y') v = row[key]?.value;
  else if (key === 'volatility_ann') v = row.volatility_ann?.value;
  else if (key === 'max_drawdown_1y') v = row.max_drawdown_1y?.value;
  else if (key === 'beta_nifty50') { v = row.beta_nifty50?.value; digits = 3; suffix = ''; }
  else if (key === 'var_95_20d_pct') v = row.var_cvar_95_20d_gbm?.var_pct;
  else if (key === 'cvar_95_20d_pct') v = row.var_cvar_95_20d_gbm?.cvar_pct;
  else throw new Error('unknown key ' + key);
  if (!isFiniteNumber(v)) return 'Not available';
  return fmtNum(v, digits) + suffix;
}

const keys = ['ticker', 'return_1m', 'return_1y', 'return_5y', 'volatility_ann', 'max_drawdown_1y', 'beta_nifty50', 'var_95_20d_pct', 'cvar_95_20d_pct'];
setTimeout(() => {
  if (screenerCalls !== 1) throw new Error('expected 1 screener call, got ' + screenerCalls);
  const tbody = byId['screener-table-body'];
  const rows = tbody.children;
  if (rows.length !== metrics.length) throw new Error(`row count ${rows.length} != ${metrics.length}`);
  const sorted = metrics.slice().sort((a, b) => String(a.ticker).localeCompare(String(b.ticker)));
  const mismatches = [];
  for (let i = 0; i < rows.length; i++) {
    const tr = rows[i];
    const tds = tr.children;
    const metric = sorted[i];
    if (tds.length !== keys.length) throw new Error(`col count ${tds.length}`);
    for (let j = 0; j < keys.length; j++) {
      const got = tds[j].textContent;
      const want = expectedCell(metric, keys[j]);
      if (got !== want) {
        mismatches.push({ ticker: metric.ticker, col: keys[j], got, want });
      }
    }
  }
  if (mismatches.length) {
    console.error(JSON.stringify(mismatches.slice(0, 20), null, 2));
    throw new Error(`${mismatches.length} cell mismatches`);
  }
  console.log(`ok ${rows.length} rows x ${keys.length} cols checked`);
}, 100);
