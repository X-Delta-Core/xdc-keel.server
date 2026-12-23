/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:144466b60f42745b - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* XDC core UI kit: formatting, icons, API client, toasts, dialogs/drawers,
   declarative forms (incl. wizards), confirmations and interactive data tables.
   Everything renders through escaped template strings; no inline styles (CSP). */

const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];

/* ---------------- icons ---------------- */
const ICONS = {
  grid: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  globe: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M3 12h18 M12 3c5 5 5 13 0 18 M12 3c-5 5-5 13 0 18',
  server: 'M4 3h16v7H4z M4 14h16v7H4z M7 6.5h.01 M7 17.5h.01 M12 6.5h5 M12 17.5h5',
  layers: 'm12 3 10 5-10 5L2 8z M2 12l10 5 10-5 M2 16l10 5 10-5',
  sidebar: 'M3 5h18v14H3z M9 5v14 M5.5 8.5h1 M5.5 11.5h1',
  database: 'M20 6c0 2-3.6 3-8 3S4 8 4 6s3.6-3 8-3 8 1 8 3 M4 6v12c0 2 3.6 3 8 3s8-1 8-3V6 M4 12c0 2 3.6 3 8 3s8-1 8-3',
  signal: 'M4 20v-4 M9 20v-8 M14 20V8 M19 20V4',
  phone: 'M8 2h8a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z M10.5 18.5h3',
  'arrow-up': 'M12 19V5 M6 11l6-6 6 6',
  'arrow-down': 'M12 5v14 M6 13l6 6 6-6',
  network: 'M9 3h6v6H9z M2 16h6v5H2z M16 16h6v5h-6z M12 9v4 M5 16v-3h14v3',
  box: 'm12 2 10 5v10l-10 5-10-5V7z M2 7l10 5 10-5 M12 12v10',
  git: 'M6 3v12 M18 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M18 9a9 9 0 0 1-9 9',
  terminal: 'M4 4h16v16H4z m3 5 3 3-3 3 M13 15h4',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z',
  wifi: 'M2 9a15 15 0 0 1 20 0 M5.5 12.5a10 10 0 0 1 13 0 M9 16a5 5 0 0 1 6 0 M12 19.5h.01', send: 'M21 3 10 14 M21 3l-7 18-4-7-7-4z', code: 'm8 6-6 6 6 6 M16 6l6 6-6 6',
  settings: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z',
  activity: 'M2 12h4l3-8 6 16 3-8h4',
  logout: 'M9 3H4v18h5 M16 17l5-5-5-5 M21 12H9',
  refresh: 'M21 12a9 9 0 0 1-15.5 6.2L3 16 M3 12a9 9 0 0 1 15.5-6.2L21 8 M21 3v5h-5 M3 21v-5h5',
  menu: 'M3 6h18 M3 12h18 M3 18h18',
  close: 'M6 6l12 12 M6 18 18 6', plus: 'M12 5v14 M5 12h14', minus: 'M5 12h14',
  cpu: 'M6 6h12v12H6z M9 9h6v6H9z M9 2v4 M15 2v4 M9 18v4 M15 18v4 M2 9h4 M2 15h4 M18 9h4 M18 15h4',
  memory: 'M3 7h18v10H3z M7 10v4 M11 10v4 M15 10v4 M6 17v3 M10 17v3 M14 17v3 M18 17v3',
  disk: 'M22 12H2 M5.5 5h13L22 12v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-6z M6 16h.01 M10 16h.01',
  transfer: 'M7 3v18 m-4-4 4 4 4-4 M17 21V3 m-4 4 4-4 4 4',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 7v5l3 2',
  chevron: 'm9 6 6 6-6 6', 'chevron-down': 'm6 9 6 6 6-6', 'chevrons-left': 'm11 17-5-5 5-5 M18 17l-5-5 5-5', 'arrow-left': 'M19 12H5 m7-7-7 7 7 7', 'arrow-right': 'M5 12h14 m-7-7 7 7-7 7',
  warning: 'M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z M12 9v4 M12 17h.01',
  check: 'm5 12 5 5L20 7', 'check-circle': 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 m-13 0 3 3 6-6', 'x-circle': 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M15 9l-6 6 M9 9l6 6',
  folder: 'M3 7V5a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z', file: 'M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z M14 3v6h6',
  lock: 'M5 11h14v10H5z M8 11V7a4 4 0 0 1 8 0v4', download: 'M12 3v12 m-5-5 5 5 5-5 M4 17v4h16v-4', upload: 'M12 21V9 m-5 5 5-5 5 5 M4 7V3h16v4',
  play: 'M7 4l13 8-13 8z', pause: 'M7 4h3v16H7z M14 4h3v16h-3z', stop: 'M6 6h12v12H6z',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14z m10 3-5-5',
  cloud: 'M17.5 19H8a6 6 0 1 1 5.7-7.9A4.5 4.5 0 1 1 17.5 19z', info: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 11v6 M12 7.5h.01',
  eye: 'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'eye-off': 'M3 3l18 18 M10.6 10.6a3 3 0 0 0 4.2 4.2 M9.9 5.1A10 10 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4.1 M6.6 6.6A17 17 0 0 0 2 12s3.6 7 10 7a9.7 9.7 0 0 0 5.4-1.6',
  bell: 'M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9 M13.7 21a2 2 0 0 1-3.4 0',
  moon: 'M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z', sun: 'M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10z M12 1v2 M12 21v2 M4.2 4.2l1.4 1.4 M18.4 18.4l1.4 1.4 M1 12h2 M21 12h2 M4.2 19.8l1.4-1.4 M18.4 5.6l1.4-1.4', monitor: 'M3 4h18v12H3z M8 20h8 M12 16v4',
  copy: 'M9 9h11v11H9z M5 15H4V4h11v1', external: 'M14 3h7v7 M10 14 21 3 M18 14v7H3V6h7',
  filter: 'M3 4h18l-7 8v6l-4 2v-8z', list: 'M8 6h13 M8 12h13 M8 18h13 M3 6h.01 M3 12h.01 M3 18h.01', cards: 'M3 3h8v8H3z M13 3h8v8h-8z M3 13h8v8H3z M13 13h8v8h-8z',
  key: 'M15 7a4 4 0 1 1-3.9 5H3v3h3v3h3v-3h2.1A4 4 0 0 1 15 7z M16 10h.01', user: 'M20 21a8 8 0 0 0-16 0 M12 13a5 5 0 1 0 0-10 5 5 0 0 0 0 10z',
  thermometer: 'M14 14.8V4a2 2 0 0 0-4 0v10.8a4 4 0 1 0 4 0z', battery: 'M2 7h16v10H2z M22 11v2 M5 10v4 M9 10v4', zap: 'M13 2 3 14h9l-1 8 10-12h-9z',
  keyboard: 'M2 6h20v12H2z M6 10h.01 M10 10h.01 M14 10h.01 M18 10h.01 M7 14h10', trash: 'M3 6h18 M8 6V4h8v2 M6 6l1 14h10l1-14', edit: 'M12 20h9 M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z',
  rocket: 'M4.5 16.5c-1.5 1.3-2 5-2 5s3.7-.5 5-2c.7-.8.7-2.1-.1-2.9a2.2 2.2 0 0 0-2.9-.1z M12 15l-3-3a22 22 0 0 1 2-4A12.9 12.9 0 0 1 22 2c0 2.7-.8 7.5-6 11a22.4 22.4 0 0 1-4 2z M9 12H4s.6-3 2-4c1.6-1.1 5 0 5 0 M12 15v5s3-.6 4-2c1.1-1.6 0-5 0-5',
  hash: 'M4 9h16 M4 15h16 M10 3 8 21 M16 3l-2 18', link: 'M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7 M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7',
  more: 'M12 13a1 1 0 1 0 0-2 1 1 0 0 0 0 2z M19 13a1 1 0 1 0 0-2 1 1 0 0 0 0 2z M5 13a1 1 0 1 0 0-2 1 1 0 0 0 0 2z', users: 'M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2 M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M23 21v-2a4 4 0 0 0-3-3.9 M16 3.1a4 4 0 0 1 0 7.8',
  mic: 'M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z M5 11a7 7 0 0 0 14 0 M12 18v3',
  plug: 'M9 2v6 M15 2v6 M6 8h12v4a6 6 0 0 1-12 0z M12 18v4', gauge: 'M12 14l4-4 M3.3 19a10 10 0 1 1 17.4 0',
  github: 'M9 19c-5 1.5-5-2.5-7-3 M15 22v-3.9a3.4 3.4 0 0 0-.9-2.6c3.1-.3 6.4-1.5 6.4-7A5.4 5.4 0 0 0 19 4.8 5 5 0 0 0 18.9 1S17.7.7 15 2.5a13.4 13.4 0 0 0-7 0C5.3.7 4.1 1 4.1 1A5 5 0 0 0 4 4.8a5.4 5.4 0 0 0-1.5 3.7c0 5.4 3.3 6.6 6.4 7a3.4 3.4 0 0 0-.9 2.6V22',
  commit: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M3 12h6 M15 12h6', branch: 'M6 3v12 M18 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M18 9a9 9 0 0 1-9 9',
  image: 'M3 3h18v18H3z M8.5 10a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3z M21 15l-5-5L5 21', palette: 'M12 22a10 10 0 1 1 10-10c0 3-2.5 3-4 3h-2a2 2 0 0 0-1 3.7A2 2 0 0 1 12 22z M7.5 11.5h.01 M10.5 7.5h.01 M15.5 7.5h.01',
  archive: 'M3 4h18v4H3z M5 8v12h14V8 M10 12h4', mail: 'M3 5h18v14H3z M3 7l9 6 9-6',
  compass: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z m3.5 5.5-2 5-5 2 2-5z', unlock: 'M7 11V8a5 5 0 0 1 9.5-2 M5 11h14v10H5z', help: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7 M12 17v.01',
  sparkles: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z M19 17l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z', 'shield-check': 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z m-3 9 2 2 4-4',
  power: 'M12 2v10 M18.4 6.6a9 9 0 1 1-12.8 0', route: 'M6 19a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M18 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M9 16h6a3 3 0 0 0 0-6h-1',
};
const icon = (name, cls = '') => `<svg viewBox="0 0 24 24" aria-hidden="true"${cls ? ` class="${cls}"` : ''}><path d="${ICONS[name] || ICONS.server}"/></svg>`;

/* ---------------- formatting ---------------- */
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const LOCALE = (() => { let l; try { l = localStorage.getItem('xdc-lang'); } catch { } return (l || navigator.language || '').toLowerCase() === 'pt-br' ? 'pt-BR' : 'pt-PT'; })();
/** 0.9 · menu «Mais» (⋯): ações secundárias e destrutivas saem do cabeçalho, como pedem as HIG. Cada item é um botão com
 *  data-action (o mesmo despachante global de sempre). Fecha com Esc, clique fora ou depois de escolher; devolve o foco ao botão. */
const MoreMenu = {
  button(items, label = 'Mais ações') {
    const live = items.filter(Boolean); if (!live.length) return '';
    const payload = esc(JSON.stringify(live));
    return `<button type="button" class="button icon-only" data-more-menu="${payload}" aria-haspopup="menu" aria-expanded="false" aria-label="${esc(label)}" title="${esc(label)}">${icon('more')}</button>`;
  },
  open(btn) {
    MoreMenu.close();
    let items; try { items = JSON.parse(btn.dataset.moreMenu); } catch { return; }
    const m = document.createElement('div'); m.className = 'popover more-menu'; m.setAttribute('role', 'menu');
    m.innerHTML = items.map(i => `<button type="button" role="menuitem" class="more-item ${i.danger ? 'danger' : ''}" data-action="${esc(i.action)}" ${Object.entries(i.data || {}).map(([k, v]) => `data-${esc(k)}="${esc(v)}"`).join(' ')} ${i.disabled ? `disabled title="${esc(i.disabled)}"` : ''}>${i.icon ? icon(i.icon) : ''}<span>${esc(i.label)}</span></button>`).join('');
    document.body.append(m);
    const r = btn.getBoundingClientRect(), w = m.offsetWidth;
    m.style.setProperty('top', (r.bottom + 6 + scrollY) + 'px'); m.style.setProperty('left', Math.max(8, Math.min(r.right - w, innerWidth - w - 8)) + 'px');
    btn.setAttribute('aria-expanded', 'true'); MoreMenu.current = { m, btn };
    m.querySelector('button:not(:disabled)')?.focus();
    m.addEventListener('click', e => { if (e.target.closest('.more-item')) setTimeout(() => MoreMenu.close(false), 0); });
    m.addEventListener('keydown', e => {
      const all = [...m.querySelectorAll('button:not(:disabled)')], i = all.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') { e.preventDefault(); all[(i + 1) % all.length]?.focus(); } else if (e.key === 'ArrowUp') { e.preventDefault(); all[(i - 1 + all.length) % all.length]?.focus(); }
    });
  },
  close(refocus = true) {
    const c = MoreMenu.current; if (!c) return; MoreMenu.current = null;
    c.m.remove(); c.btn.setAttribute('aria-expanded', 'false'); if (refocus) c.btn.focus();
  },
};
document.addEventListener('click', e => {
  const b = e.target.closest?.('[data-more-menu]');
  if (b) { e.preventDefault(); MoreMenu.current?.btn === b ? MoreMenu.close() : MoreMenu.open(b); return; }
  if (MoreMenu.current && !e.target.closest('.more-menu')) MoreMenu.close(false);
});
document.addEventListener('keydown', e => { if (e.key === 'Escape' && MoreMenu.current) { e.stopPropagation(); MoreMenu.close(); } }, true);
addEventListener('hashchange', () => MoreMenu.close(false));

/** «1 destino», «3 destinos»: sem «destino(s)» na interface. */
const plural = (n, one, many) => `${fmt.num(n)} ${Number(n) === 1 ? one : many}`;
const fmt = {
  bytes(n, d = 1) { if (n == null || !Number.isFinite(Number(n))) return '—'; n = Number(n); if (!n) return '0 B'; const i = Math.max(0, Math.min(5, Math.floor(Math.log(Math.abs(n)) / Math.log(1024)))); return `${(n / 1024 ** i).toLocaleString(LOCALE, { maximumFractionDigits: i ? d : 0 })} ${['B', 'KB', 'MB', 'GB', 'TB', 'PB'][i]}`; },
  rate(n) { return fmt.bytes(n) + '/s'; },
  pct(n, d = 1) { return n == null ? '—' : Number(n).toLocaleString(LOCALE, { maximumFractionDigits: d }) + '%'; },
  num(n, d = 0) { return n == null ? '—' : Number(n).toLocaleString(LOCALE, { maximumFractionDigits: d }); },
  date(t) { return t ? new Date(t * 1000).toLocaleString(LOCALE, { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—'; },
  time(t) { return t ? new Date(t * 1000).toLocaleTimeString(LOCALE) : '—'; },
  ago(t) {
    if (!t) return '—'; const s = Math.round(Date.now() / 1000 - t);
    if (s < 5) return 'agora'; if (s < 60) return `há ${s} s`; if (s < 3600) return `há ${Math.floor(s / 60)} min`;
    if (s < 86400) return `há ${Math.floor(s / 3600)} h`; if (s < 86400 * 30) return `há ${Math.floor(s / 86400)} d`; return fmt.date(t);
  },
  duration(s) {
    if (s == null || !Number.isFinite(s)) return '—'; s = Math.max(0, Math.round(s));
    if (s < 60) return `${s} s`; if (s < 3600) return `${Math.floor(s / 60)} min ${s % 60} s`;
    const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
    return d ? `${d} d ${h} h ${m} min` : `${h} h ${m} min`;
  },
  uptime(s) { return `${Math.floor(s / 86400)}d ${Math.floor(s % 86400 / 3600)}h ${Math.floor(s % 3600 / 60)}m`; },
};
const level = (p, warn = 75, crit = 90) => p >= crit ? 'crit' : p >= warn ? 'warn' : '';
const STATUS = { success: 'Concluído', failed: 'Falhou', interrupted: 'Interrompido', running: 'Em execução', queued: 'Na fila', pending: 'Por publicar', deployed: 'Publicado', active: 'Ativo', inactive: 'Inativo', exited: 'Parado', failed_unit: 'Falhou', activating: 'A iniciar', dead: 'Parado', created: 'Criado', paused: 'Em pausa', restarting: 'A reiniciar', sleeping: 'Em espera', idle: 'Inativo', stopped: 'Parado', zombie: 'Zombie', 'disk-sleep': 'I/O' };
const badge = (s, label) => `<span class="badge ${/^[a-z-]+$/.test(s || '') ? s : ''}">${esc(label || STATUS[s] || s || '—')}</span>`;
const debounce = (fn, ms = 200) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const highlight = (text, q) => { const safe = esc(text); if (!q) return safe; const i = String(text ?? '').toLowerCase().indexOf(q.toLowerCase()); if (i < 0) return safe; const s = String(text); return esc(s.slice(0, i)) + '<mark>' + esc(s.slice(i, i + q.length)) + '</mark>' + esc(s.slice(i + q.length)); };

/** Apply CSS custom properties from data attributes (CSP forbids inline style attributes). */
function hydrate(root = document) {
  const tabs = [...root.querySelectorAll('.tabs')]; if (tabs.length) requestAnimationFrame(() => tabs.forEach(TabFade.reveal));
  $$('[data-icon]', root).forEach(el => { el.innerHTML = icon(el.dataset.icon); el.removeAttribute('data-icon'); });
  $$('[data-left]', root).forEach(el => { el.style.setProperty('--left', Math.max(0, Math.min(100, Number(el.dataset.left) || 0)) + '%'); el.removeAttribute('data-left'); });
  $$('[data-top]', root).forEach(el => { el.style.setProperty('top', el.dataset.top + '%'); el.removeAttribute('data-top'); });
  $$('[data-w]', root).forEach(el => { el.style.setProperty('--w', Math.max(0, Math.min(100, Number(el.dataset.w) || 0)) + '%'); el.removeAttribute('data-w'); });
  $$('[data-p]', root).forEach(el => { el.style.setProperty('--p', Math.max(0, Math.min(100, Number(el.dataset.p) || 0))); el.removeAttribute('data-p'); });
  $$('[data-sw]', root).forEach(el => { if (/^#[0-9a-f]{6}$/i.test(el.dataset.sw)) el.style.setProperty('--sw', el.dataset.sw); el.removeAttribute('data-sw'); });
  Otp.enhance(root);
}

/* Código de verificação (2FA): seis cartões, um por dígito. Escrever passa ao seguinte, apagar volta ao anterior, colar um
   código preenche tudo e o sexto dígito envia o formulário sozinho. O campo original fica no formulário (é ele que vai no
   pedido e que a validação vê); quando aceita códigos de recuperação (mais de 6 caracteres) há uma ligação para os usar. */
// Rede de segurança: num painel de página única um envio nativo de formulário recarrega a página e põe os campos (palavras-passe
// incluídas) no endereço. O window ouve depois de todos os outros: se ninguém tratou o envio, cancela-o.
window.addEventListener('submit', e => { if (!e.defaultPrevented) e.preventDefault(); });

const Otp = {
  enhance(root = document) {
    if (!root.querySelectorAll) return;
    root.querySelectorAll('input[autocomplete="one-time-code"]:not([data-otp-ready]):not(.otp-cell)').forEach(Otp.mount);
  },
  mount(input) {
    input.dataset.otpReady = '1';
    const recovery = Number(input.maxLength) > 6, form = input.form;
    const box = document.createElement('div');
    box.className = 'otp'; box.setAttribute('role', 'group'); box.setAttribute('aria-label', 'Código de verificação de 6 dígitos');
    box.innerHTML = Array.from({ length: 6 }, (_, i) => `<input class="otp-cell" type="text" inputmode="numeric" pattern="[0-9]*" autocomplete="${i ? 'off' : 'one-time-code'}" aria-label="Dígito ${i + 1} de 6">`).join('');
    const cells = [...box.children];
    input.after(box);
    input.classList.add('otp-source'); input.tabIndex = -1;
    let switcher = null;
    if (recovery) {
      switcher = document.createElement('button'); switcher.type = 'button'; switcher.className = 'otp-switch';
      box.after(switcher);
    }
    let sent = false;
    const value = () => cells.map(c => c.value).join('');
    const sync = () => {
      const v = value();
      input.value = v; input.dispatchEvent(new Event('input', { bubbles: true }));
      cells.forEach(c => c.classList.toggle('filled', !!c.value));
      if (v.length === 6 && /^\d{6}$/.test(v) && !sent && form) { sent = true; box.classList.add('done'); setTimeout(() => form.requestSubmit ? form.requestSubmit() : form.submit(), 120); }
      if (v.length < 6) { sent = false; box.classList.remove('done'); }
    };
    const clear = () => { cells.forEach(c => { c.value = ''; }); sent = false; box.classList.remove('done'); cells.forEach(c => c.classList.remove('filled')); };
    const fill = (from, digits) => { [...digits].forEach((d, k) => { if (cells[from + k]) cells[from + k].value = d; }); sync(); (cells[Math.min(5, from + digits.length)] || cells[5]).focus(); };
    const mode = six => {
      box.hidden = !six; input.classList.toggle('otp-source', six); input.tabIndex = six ? -1 : 0;
      if (switcher) switcher.textContent = six ? 'Usar um código de recuperação' : 'Usar o código de 6 dígitos';
      clear(); input.value = '';
      (six ? cells[0] : input).focus();
    };
    if (switcher) { switcher.addEventListener('click', () => mode(box.hidden)); switcher.textContent = 'Usar um código de recuperação'; }
    cells.forEach((cell, i) => {
      cell.addEventListener('input', () => {
        const digits = cell.value.replace(/\D/g, '');
        // vários dígitos de uma vez (preenchimento automático do telemóvel, escrita rápida): espalha pelos cartões seguintes
        if (digits.length > 1) { fill(i, digits.slice(0, 6 - i)); return; }
        cell.value = digits; sync();
        if (digits && cells[i + 1]) cells[i + 1].focus();
      });
      cell.addEventListener('keydown', e => {
        if (e.key === 'Backspace' && !cell.value && cells[i - 1]) { e.preventDefault(); cells[i - 1].value = ''; cells[i - 1].focus(); sync(); }
        else if (e.key === 'ArrowLeft' && cells[i - 1]) { e.preventDefault(); cells[i - 1].focus(); }
        else if (e.key === 'ArrowRight' && cells[i + 1]) { e.preventDefault(); cells[i + 1].focus(); }
        else if (/^\d$/.test(e.key) && cell.value) { e.preventDefault(); cell.value = e.key; sync(); cells[i + 1]?.focus(); }
      });
      cell.addEventListener('focus', () => cell.select());
      cell.addEventListener('paste', e => {
        const text = (e.clipboardData || window.clipboardData)?.getData('text') || '';
        e.preventDefault();
        const digits = text.replace(/\D/g, '');
        if (recovery && /[^\d\s-]/.test(text.trim())) { mode(false); input.value = text.trim(); return; }     // código de recuperação colado
        if (digits) fill(i, digits.slice(0, 6 - i));
      });
    });
    // quem dá foco ao campo original (validação, erro de código) chega aos cartões; depois de um código errado recomeça
    input.addEventListener('focus', () => {
      if (box.hidden) return;
      if (value().length === 6) clear();
      (cells.find(c => !c.value) || cells[5]).focus();
    });
    form?.addEventListener('reset', () => setTimeout(() => { clear(); if (box.hidden && switcher) mode(true); }, 0));
  },
};

/* Separadores que não cabem: esbate a margem onde há mais e mantém o ativo à vista. */
const TabFade = {
  mark(el) { const more = el.scrollWidth - el.clientWidth; el.classList.toggle('fade-l', more > 2 && el.scrollLeft > 2); el.classList.toggle('fade-r', more > 2 && el.scrollLeft < more - 2); },
  reveal(el) { const on = el.querySelector('.active'); if (on) { const a = on.getBoundingClientRect(), b = el.getBoundingClientRect(); if (a.left < b.left + 24 || a.right > b.right - 24) el.scrollLeft += a.left - b.left - (b.width - a.width) / 2; } TabFade.mark(el); },
};
document.addEventListener('scroll', e => { if (e.target.classList?.contains('tabs')) TabFade.mark(e.target); }, { capture: true, passive: true });
addEventListener('resize', () => document.querySelectorAll('.tabs').forEach(TabFade.mark), { passive: true });

/* ---------------- brand mark + animated SVG charts ---------------- */
const XMARK = '<svg class="x-mark" viewBox="120 140 760 725" aria-hidden="true"><path d="M153 160H372L498 343L615 493L868 845H645L507 640L393 500Z"/><path d="M642 160H850L627 471L522 338Z"/><path d="M377 520L490 653L363 845H142Z"/></svg>';
const Chart = {
  /** Curva suave (interpolação cúbica monótona: nunca ultrapassa os valores, sem "ondas" falsas) por uns pontos [[x,y],…]. */
  smooth(pts) {
    const n = pts.length, f = v => v.toFixed(1);
    if (n < 2) return n ? `M${f(pts[0][0])},${f(pts[0][1])}` : '';
    const dx = [], m = [], t = new Array(n);
    for (let i = 0; i < n - 1; i++) { dx[i] = pts[i + 1][0] - pts[i][0]; m[i] = (pts[i + 1][1] - pts[i][1]) / (dx[i] || 1); }
    t[0] = m[0]; t[n - 1] = m[n - 2];
    for (let i = 1; i < n - 1; i++) t[i] = m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2;
    for (let i = 0; i < n - 1; i++) {
      if (m[i] === 0) { t[i] = t[i + 1] = 0; continue; }
      const a = t[i] / m[i], b = t[i + 1] / m[i], s = a * a + b * b;
      if (s > 9) { const k = 3 / Math.sqrt(s); t[i] = k * a * m[i]; t[i + 1] = k * b * m[i]; }
    }
    let d = `M${f(pts[0][0])},${f(pts[0][1])}`;
    for (let i = 0; i < n - 1; i++) d += ` C${f(pts[i][0] + dx[i] / 3)},${f(pts[i][1] + t[i] * dx[i] / 3)} ${f(pts[i + 1][0] - dx[i] / 3)},${f(pts[i + 1][1] - t[i + 1] * dx[i] / 3)} ${f(pts[i + 1][0])},${f(pts[i + 1][1])}`;
    return d;
  },
  /** Pontos de uma série num viewBox w×h. `slots` é o nº de posições no eixo X e `shift` desloca tudo para a esquerda (animação). */
  points(vals, m, w, h, slots = vals.length, shift = 0, lo = 0) {
    const s = Math.max(2, slots) - 1, span = (m - lo) || 1;
    return vals.map((v, i) => [(i - shift) / s * w, h - Math.min(1, Math.max(0, ((Number.isFinite(v) ? v : 0) - lo) / span)) * (h - 6) - 3]);
  },
  /** Linha e área (fechada em baixo) já suavizadas. */
  paths(pts, h) {
    const line = Chart.smooth(pts);
    return { line, area: pts.length > 1 ? `${line} L${pts.at(-1)[0].toFixed(1)},${h} L${pts[0][0].toFixed(1)},${h} Z` : '' };
  },
  defs(classes) {
    return `<defs>${[...new Set(classes)].map(c => `<linearGradient id="gr-${c}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="gs ${c}"/><stop offset="1" class="gs end ${c}"/></linearGradient>`).join('')}</defs>`;
  },
  /** Corpo comum do SVG; o estado (valores e escala) vai em data-spec para a animação poder interpolar entre atualizações. */
  svg(kind, series, { w, h, max, limit, cls, label, tip, grid = true, range = false }) {
    const clean = series.map(s => ({ ...s, vals: s.vals.map(v => Number.isFinite(v) ? v : 0) }));
    let m = max || Math.max(1, ...clean.flatMap(s => s.vals)) * 1.15, lo = 0;
    if (range) { // escala automática: mostra a variação real da janela, com um mínimo para o ruído não parecer drama
      const all = clean.flatMap(s => s.vals), mn = Math.min(...all), mx = Math.max(...all), span = Math.max(mx - mn, Math.max(1, mx * 0.08)), pad = span * 0.18;
      lo = Math.max(0, mn - pad); m = Math.max(mx + pad, lo + 1);
    }
    const spec = { w, h, m, lo, limit: limit ?? null, s: clean.map(s => ({ v: clean.length ? s.vals.map(v => +v.toFixed(3)) : [], c: s.cls, a: s.area ? 1 : 0, d: s.dash ? 1 : 0, t: s.thin ? 1 : 0 })) };
    const gl = grid ? [0.25, 0.5, 0.75].map(f => `<line class="gridline" x1="0" y1="${(h * f).toFixed(1)}" x2="${w}" y2="${(h * f).toFixed(1)}"/>`).join('') : '';
    const body = clean.map(s => {
      const p = Chart.paths(Chart.points(s.vals.length > 1 ? s.vals : [0, 0], m, w, h, undefined, 0, lo), h);
      return (s.area ? `<path class="ar ${s.cls}" d="${p.area}"/>` : '') + `<path class="ln ${s.cls}${s.dash ? ' dash' : ''}${s.thin ? ' thin' : ' glow'}" d="${p.line}"/>`;
    }).join('');
    const lim = limit != null ? `<line class="limit" x1="0" x2="${w}" y1="${(h - limit / m * (h - 6) - 3).toFixed(1)}" y2="${(h - limit / m * (h - 6) - 3).toFixed(1)}"/>` : '';
    return { m, html: `<svg class="${kind} ${cls}" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" ${label ? `role="img" aria-label="${esc(label)}"` : 'aria-hidden="true"'}${tip ? ` data-tip="${tip}"` : ''} data-spec="${esc(JSON.stringify(spec))}">${Chart.defs(clean.map(s => s.cls))}${gl}${body}${lim}</svg>` };
  },
  /** Gráfico de áreas/linhas suaves com eixos, grelha, brilho, tooltip e animação contínua. series: [{vals, cls, area, dash, name}] */
  lines(series, { w = 600, h = 190, max, limit, cls = 'h-190', label = 'Gráfico', unit = '', times = null, format = 'num', axis = false } = {}) {
    const tip = esc(JSON.stringify({ s: series.map(s => ({ n: s.name || '', c: s.cls, v: s.vals.map(v => Number.isFinite(v) ? +v.toFixed(2) : null) })), u: unit, f: format, t: times }));
    const { m, html } = Chart.svg('chart', series, { w, h, max, limit, cls, label, tip });
    const fy = v => format === 'pct' ? `${Math.round(v)}%` : format === 'rate' ? fmt.rate(v * 1048576) : fmt.num(v, v < 10 ? 1 : 0) + (unit ? ' ' + unit : '');
    // 0.9.1: gráficos de vários dias mostram a data no eixo (antes era sempre a hora: «00:00 · 00:00 · 00:00»)
    const days = times && times.length > 1 && times.at(-1) - times[0] > 2 * 86400;
    const tt = t => !t ? '' : days ? new Date(t * 1000).toLocaleDateString(LOCALE, { day: 'numeric', month: 'short' }) : new Date(t * 1000).toLocaleTimeString(LOCALE, { hour: '2-digit', minute: '2-digit' });
    const xl = axis && times && times.length > 1 ? `<div class="xaxis" aria-hidden="true">${[0, .25, .5, .75, 1].map(f => `<span>${esc(tt(times[Math.round(f * (times.length - 1))]))}</span>`).join('')}</div>` : '';
    const last = series[0]?.vals.at(-1), live = Number.isFinite(last) ? ((h - Math.min(1, Math.max(0, last / m)) * (h - 6) - 3) / h * 100).toFixed(1) : null;
    return `<div class="cwrap">${html}${live != null ? `<i class="live-pt ${series[0].cls}" data-top="${live}"></i>` : ''}<span class="yl y1">${esc(fy(m * 0.75))}</span><span class="yl y2">${esc(fy(m * 0.5))}</span><span class="yl y3">${esc(fy(m * 0.25))}</span></div>${xl}`;
  },
  spark(vals, cls = 'k1', max, h = 50) {
    return Chart.svg('sp', [{ vals: vals.length > 1 ? vals : [0, 0], cls, area: true, thin: true }], { w: 200, h, max, cls: '', grid: false, range: true }).html;
  },
  mini(vals, cls = 'k1', w = 80, h = 24) {
    return Chart.svg('mini', [{ vals: vals.length > 1 ? vals : [0, 0], cls, thin: true }], { w, h, cls: 'h-24', grid: false }).html;
  },
  /** Paired bars, e.g. disk read/write. pairs: [[a,b],…] */
  bars(pairs, { w = 400, h = 140, clsA = 'k1', clsB = 'k3', cls = 'h-140' } = {}) {
    const m = Math.max(1, ...pairs.flat()) * 1.1, step = w / Math.max(1, pairs.length), bw = Math.max(2, step / 2 - 2);
    return `<svg class="chart bars ${cls}" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="Leitura e escrita">${pairs.map(([a, b], i) => { const ha = Math.max(.5, a / m * (h - 4)), hb = Math.max(.5, b / m * (h - 4)), x = i * step + 1; return `<rect class="${clsA}" x="${x.toFixed(1)}" y="${(h - ha).toFixed(1)}" width="${bw.toFixed(1)}" height="${ha.toFixed(1)}" rx="2"/><rect class="${clsB}" x="${(x + bw + 1).toFixed(1)}" y="${(h - hb).toFixed(1)}" width="${bw.toFixed(1)}" height="${hb.toFixed(1)}" rx="2"/>`; }).join('')}</svg>`;
  },
  /** Donut with segments [{v, cls}] */
  donut(segs, size = 120, stroke = 14) {
    const r = (size - stroke) / 2, c = 2 * Math.PI * r, total = Math.max(1e-9, segs.reduce((a, s) => a + s.v, 0)); let off = 0;
    return `<svg class="donut d${size}" viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" aria-hidden="true"><circle cx="${size / 2}" cy="${size / 2}" r="${r}" class="donut-bg" stroke-width="${stroke}"/>${segs.map(s => { const len = s.v / total * c; const el = `<circle cx="${size / 2}" cy="${size / 2}" r="${r}" class="donut-seg ${s.cls}" stroke-width="${stroke}" stroke-dasharray="${len.toFixed(2)} ${(c - len).toFixed(2)}" stroke-dashoffset="${(-off).toFixed(2)}" transform="rotate(-90 ${size / 2} ${size / 2})"/>`; off += len; return el; }).join('')}</svg>`;
  },
};
/* Hover tooltip for every chart that carries data-tip (one delegated listener, no per-chart cost). */
(() => {
  let tipEl, guide;
  const fmtV = (v, f, u) => v == null ? '—' : f === 'pct' ? fmt.pct(v) : f === 'rate' ? fmt.rate(v * 1048576) : fmt.num(v, 2) + (u ? ' ' + u : '');
  document.addEventListener('pointermove', e => {
    const svg = e.target.closest?.('svg.chart[data-tip]');
    if (!svg) { tipEl?.remove(); guide?.remove(); tipEl = guide = null; return; }
    const box = svg.parentElement; let data; try { data = JSON.parse(svg.dataset.tip); } catch { return; }
    const n = data.s[0]?.v.length || 0; if (n < 2) return;
    const r = svg.getBoundingClientRect(), x = Math.min(Math.max(0, e.clientX - r.left), r.width), i = Math.round(x / r.width * (n - 1));
    if (!tipEl || tipEl.parentElement !== box) { tipEl?.remove(); guide?.remove(); tipEl = document.createElement('div'); tipEl.className = 'chart-tip'; guide = document.createElement('div'); guide.className = 'chart-guide'; box.append(guide, tipEl); }
    const t = data.t?.[i];
    tipEl.innerHTML = (t ? `<time>${esc(new Date(t * 1000).toLocaleString(LOCALE, { hour: '2-digit', minute: '2-digit', day: '2-digit', month: 'short' }))}</time>` : '') + data.s.map(s => `<div><span><i class="${esc(s.c)}"></i>${esc(s.n || 'Valor')}</span><strong>${esc(fmtV(s.v[i], data.f, data.u))}</strong></div>`).join('');
    const bx = box.getBoundingClientRect(), left = r.left - bx.left + i / (n - 1) * r.width;
    guide.style.setProperty('left', left + 'px'); guide.style.setProperty('top', (r.top - bx.top) + 'px'); guide.style.setProperty('height', r.height + 'px');
    tipEl.style.setProperty('left', Math.min(Math.max(8, left + 12), bx.width - tipEl.offsetWidth - 8) + 'px'); tipEl.style.setProperty('top', (r.top - bx.top + 6) + 'px');
  }, { passive: true });
})();

/* ---------------- DOM morphing: live updates keep elements, so CSS transitions and tweens animate ---------------- */
const SVGNS = 'http://www.w3.org/2000/svg';
const reduceMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const ease = t => 1 - Math.pow(1 - t, 3);
function tween(el, key, from, to, apply, ms = 650) {
  if (reduceMotion()) { apply(to, 1); return; }
  el._tw = el._tw || {}; cancelAnimationFrame(el._tw[key]);
  const start = performance.now();
  const step = now => { const k = Math.min(1, (now - start) / ms); apply(from + (to - from) * ease(k), k); if (k < 1) el._tw[key] = requestAnimationFrame(step); };
  el._tw[key] = requestAnimationFrame(step);
}
const NUM = /-?\d+(?:\.\d+)?/g;
function tweenAttr(el, name, value) {
  const a = (el.getAttribute(name) || '').match(NUM) || [], b = value.match(NUM) || [];
  if (!a.length || a.length !== b.length || reduceMotion()) { el.setAttribute(name, value); return; }
  const A = a.map(Number), B = b.map(Number), parts = value.split(NUM);
  tween(el, name, 0, 1, (k, done) => { if (done === 1) { el.setAttribute(name, value); return; } let i = 0; el.setAttribute(name, parts.map((p, j) => j < B.length ? p + (A[j] + (B[j] - A[j]) * k).toFixed(1) : p).join('')); i++; });
}
const parseLocale = s => { const t = String(s).trim().replace(/[\s\u00a0\u202f]/g, '').replace(',', '.'); return /^-?\d+(\.\d+)?$/.test(t) ? Number(t) : null; };
function tweenText(node, value) {
  const a = parseLocale(node.nodeValue), b = parseLocale(value);
  if (a == null || b == null) { node.nodeValue = value; return; }
  const d = (String(value).split(/[,.]/)[1] || '').replace(/\D/g, '').length;
  tween(node, 'text', a, b, (v, k) => { node.nodeValue = k === 1 ? value : v.toLocaleString(LOCALE, { minimumFractionDigits: d, maximumFractionDigits: d }); }, 600);
}
/** Gráficos ao vivo: nada é redesenhado do zero. Quando chega uma amostra nova a curva desliza para a esquerda e a ponta cresce
    (como um monitor em tempo real); se só mudam valores, interpola-os; se a janela muda, faz uma transição suave entre as duas curvas.
    Os elementos do SVG ficam sempre os mesmos, só o atributo `d` é animado — por isso não há cintilação. */
const CHART_MS = { slide: 600, morph: 420 };
const onScreen = el => { const r = el.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; };
const lerp = (a, b, k) => a + (b - a) * k;
const readSpec = el => { try { return JSON.parse(el.getAttribute('data-spec')); } catch { return null; } };
function resample(vals, n) { if (vals.length === n) return vals; if (vals.length < 2) return Array(n).fill(vals[0] || 0); return Array.from({ length: n }, (_, i) => { const x = i * (vals.length - 1) / (n - 1), a = Math.floor(x), b = Math.min(vals.length - 1, a + 1); return lerp(vals[a], vals[b], x - a); }); }
function chartPaint(svg, spec, mode, k, from) {
  const lines = svg.querySelectorAll('path.ln'), areas = svg.querySelectorAll('path.ar'), m = lerp(from.m, spec.m, k), lo = lerp(from.lo || 0, spec.lo || 0, k);
  let ai = 0;
  spec.s.forEach((s, i) => {
    let pts;
    if (mode === 'slide') pts = Chart.points(from.s[i].v.concat(s.v.at(-1)), m, spec.w, spec.h, s.v.length, k, lo);
    else pts = Chart.points(resample(from.s[i].v, s.v.length).map((a, j) => lerp(a, s.v[j], k)), m, spec.w, spec.h, undefined, 0, lo);
    const p = Chart.paths(pts, spec.h);
    lines[i]?.setAttribute('d', p.line);
    if (s.a) areas[ai++]?.setAttribute('d', p.area);
  });
  if (spec.limit != null) { const y = (spec.h - spec.limit / m * (spec.h - 6) - 3).toFixed(1), l = svg.querySelector('.limit'); l?.setAttribute('y1', y); l?.setAttribute('y2', y); }
}
function chartSwap(from, to) {
  const raw = to.getAttribute('data-spec');
  if (from.getAttribute('data-spec') === raw && from.getAttribute('data-tip') === to.getAttribute('data-tip')) return;
  const spec = readSpec(to), old = from._spec || readSpec(from);
  for (const { name, value } of [...to.attributes]) if (from.getAttribute(name) !== value) from.setAttribute(name, value);
  const finish = () => { cancelAnimationFrame(from._raf); from.replaceChildren(...to.childNodes); from._spec = spec; };
  const same = spec && old && spec.s.length === old.s.length && spec.w === old.w && spec.h === old.h && spec.s.every((s, i) => s.c === old.s[i].c && s.a === old.s[i].a);
  if (!same || reduceMotion() || document.hidden || !from.isConnected || document.documentElement.classList.contains('lite') || !onScreen(from)) { finish(); return; }
  if (from._raf) { cancelAnimationFrame(from._raf); chartPaint(from, from._spec, 'morph', 1, from._spec); }
  const n = spec.s[0].v.length, tol = Math.max(1e-3, spec.m * 0.004);
  const slide = n > 2 && old.s[0].v.length === n && spec.s.every((s, i) => old.s[i].v.slice(1).every((v, j) => Math.abs(v - s.v[j]) <= tol));
  const mode = slide ? 'slide' : 'morph', ms = CHART_MS[mode], start = performance.now(), target = to, ref = old;
  from._spec = spec;
  let painted = 0;
  const step = now => {
    const t = Math.min(1, (now - start) / ms), k = mode === 'slide' ? 1 - Math.pow(1 - t, 2) : ease(t);
    if (t < 1 && now - painted < 30) { from._raf = requestAnimationFrame(step); return; }
    painted = now;
    if (t < 1) { chartPaint(from, spec, mode, k, ref); from._raf = requestAnimationFrame(step); return; }
    from._raf = 0;
    const nl = target.querySelectorAll('path.ln'), na = target.querySelectorAll('path.ar'), fl = from.querySelectorAll('path.ln'), fa = from.querySelectorAll('path.ar');
    nl.forEach((p, i) => fl[i]?.setAttribute('d', p.getAttribute('d'))); na.forEach((p, i) => fa[i]?.setAttribute('d', p.getAttribute('d')));
    target.querySelectorAll('.limit').forEach((l, i) => { const f = from.querySelectorAll('.limit')[i]; f?.setAttribute('y1', l.getAttribute('y1')); f?.setAttribute('y2', l.getAttribute('y2')); });
  };
  from._raf = requestAnimationFrame(step);
}
function morph(from, to) {
  if (from.nodeType === 1 && from.namespaceURI === SVGNS && from.tagName === 'svg' && /\b(chart|sp|mini)\b/.test(from.getAttribute('class') || '') && !from.classList.contains('bars') && to.tagName?.toLowerCase() === 'svg') { chartSwap(from, to); return; }
  if (from.nodeType === 3) { if (from.nodeValue !== to.nodeValue) { from.parentElement?.closest('[data-tween]') ? tweenText(from, to.nodeValue) : (from.nodeValue = to.nodeValue); } return; }
  if (from.nodeType !== 1) return;
  if (from.hasAttribute('data-morph-skip')) return;
  const focused = from === document.activeElement;
  for (const { name } of [...from.attributes]) if (name !== 'style' && !to.hasAttribute(name)) from.removeAttribute(name);
  for (const { name, value } of [...to.attributes]) {
    if (name === 'style' || (focused && name === 'value')) continue;
    if (from.getAttribute(name) !== value) { if ((name === 'points' || name === 'd') && from.namespaceURI === SVGNS) tweenAttr(from, name, value); else from.setAttribute(name, value); }
  }
  for (let i = 0; i < to.style.length; i++) { const p = to.style[i], v = to.style.getPropertyValue(p); if (from.style.getPropertyValue(p) !== v) from.style.setProperty(p, v); }
  if ((from.tagName === 'INPUT' || from.tagName === 'TEXTAREA' || from.tagName === 'SELECT') && !focused) from.value = to.value;
  const a = [...from.childNodes], b = [...to.childNodes];
  if (a.length !== b.length) { from.replaceChildren(...b); return; }
  for (let i = 0; i < a.length; i++) {
    if (a[i].nodeType !== b[i].nodeType || a[i].nodeName !== b[i].nodeName || (a[i].nodeType === 1 && a[i].id !== b[i].id)) a[i].replaceWith(b[i]);
    else morph(a[i], b[i]);
  }
}
/** Render html into a detached .page, hydrate it, then morph it into host (or replace on first render). */
function patchInto(host, html, cls = 'page') {
  const tpl = document.createElement('div'); tpl.className = cls; tpl.innerHTML = html; hydrate(tpl);
  const cur = host.firstElementChild;
  if (cur && cur.className === tpl.className && host.children.length === 1) { morph(cur, tpl); return false; }
  host.replaceChildren(tpl); return true;
}
const ago2 = t => fmt.ago(t);
const setW = (el, v) => el && el.style.setProperty('--w', Math.max(0, Math.min(100, Number(v) || 0)) + '%');
const setText = (sel, value, root = document) => { const el = typeof sel === 'string' ? $(sel, root) : sel; if (el && el.textContent !== String(value)) el.textContent = value; };

/* ---------------- markup helpers ---------------- */
const H = {
  head(title, description = '', actions = '', crumbs = '') { return `<div class="page-head"><div>${crumbs ? `<div class="crumbs">${crumbs}</div>` : ''}<h1>${title}</h1>${description ? `<p>${description}</p>` : ''}</div><div class="head-actions">${actions}</div></div>`; },
  btn(text, action, ico = 'plus', variant = '', extra = '') { return `<button type="button" class="button ${variant}" data-action="${action}" ${extra}>${ico ? icon(ico) : ''}${text}</button>`; },
  panel(title, body, extra = '', subtitle = '', cls = '') { return `<section class="panel ${cls}">${title ? `<div class="panel-head"><div><h2>${title}</h2>${subtitle ? `<p>${subtitle}</p>` : ''}</div>${extra ? `<div class="row">${extra}</div>` : ''}</div>` : ''}${body}</section>`; },
  empty(title, description, ico = 'folder', action = '') { return `<div class="empty"><i>${icon(ico)}</i><h3>${title}</h3><p>${description}</p>${action}</div>`; },
  notice(text, tone = '', ico) { return `<div class="notice ${tone}">${icon(ico || (tone === 'warning' ? 'warning' : tone === 'danger' ? 'x-circle' : tone === 'success' ? 'check-circle' : 'info'))}<div>${text}</div></div>`; },
  bar(p, cls = '') { return `<div class="bar ${cls} ${level(p)}"><span data-w="${Number(p) || 0}"></span></div>`; },
  kv(rows, cls = '') { return `<dl class="kv ${cls}">${rows.filter(Boolean).map(([k, v]) => `<dt>${k}</dt><dd>${v ?? '—'}</dd>`).join('')}</dl>`; },
  tile(ico, tone = '', size = '') { return `<span class="tile ${tone} ${size}">${icon(ico)}</span>`; },
  tabs(items, active, attr = 'data-tab') { return `<div class="tabs" role="tablist">${items.map(([id, label, ico, count]) => `<button type="button" role="tab" ${attr}="${id}" class="${id === active ? 'active' : ''}" aria-selected="${id === active}">${ico ? icon(ico) : ''}${label}${count != null ? `<span class="count">${count}</span>` : ''}</button>`).join('')}</div>`; },
  skeleton() { return `<div class="skeleton-page" role="status" aria-label="A carregar"><div class="skeleton sk-title"></div><div class="skeleton sk-sub"></div><div class="metrics-grid">${'<div class="skeleton sk-card"></div>'.repeat(4)}</div><div class="skeleton sk-chart"></div></div>`; },
};

/* ---------------- API client ---------------- */
const Net = {
  csrf: '', cache: new Map(), etags: new Map(), inflight: new Map(), onUnauthorized: () => {}, instant: false, timer: 0,
  /* Pede de novo em segundo plano; só redesenha a página se os dados mudaram. */
  refresh(url, options, old) {
    api(url, { ...options, force: true }).then(data => { if (JSON.stringify(data) !== JSON.stringify(old)) { clearTimeout(Net.timer); Net.timer = setTimeout(() => App.patch(), 120); } }).catch(() => { });
  },
};
async function api(url, options = {}) {
  const method = options.method || 'GET', read = method === 'GET';
  const cacheable = read && !options.noCache && !url.startsWith('/auth/') && !['/live', '/overview', '/jobs', '/audit', '/system'].includes(url) && !url.startsWith('/processes/');
  const ttl = url.startsWith('/metrics') ? 20000 : url.startsWith('/sites') ? 5000 : 15000;
  const cached = Net.cache.get(url);
  if (cacheable && !options.force && cached && Date.now() - cached.time < ttl) return cached.data;
  if (cacheable && !options.force && cached && Net.instant && Date.now() - cached.time < 600000) { Net.refresh(url, options, cached.data); return cached.data; }
  if (read && Net.inflight.has(url)) return Net.inflight.get(url);
  const promise = (async () => {
    let response;
    try {
      // respostas com ETag (ex.: /jobs, pedida de 5 em 5 s): quando nada mudou o servidor responde 304 e reutiliza-se a cópia em memória
      const kept = read ? Net.etags.get(url) : null;
      response = await fetch('/api' + url, { method, body: options.body, signal: options.signal || AbortSignal.timeout(options.timeout || 25000), headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': Net.csrf, ...(kept ? { 'If-None-Match': kept.etag } : {}) } });
      if (kept && response.status === 304) return kept.data;
    } catch (error) {
      throw Error(error.name === 'TimeoutError' ? 'O servidor demorou a responder. Os últimos dados foram preservados.' : 'Não foi possível ligar ao servidor.');
    }
    let data = null;
    try { data = await response.json(); } catch { data = {}; }
    if (!response.ok) {
      if (data?.vigil_access_denied && document.querySelector('meta[name="vigil-tunnel-session"]')) App.vigilDenied();
      if (response.status === 401 && !url.startsWith('/auth/')) Net.onUnauthorized();
      if (response.status === 403 && data?.twofa_required) Net.onTwofaRequired?.();
      const detail = typeof data?.detail === 'string' ? data.detail : Array.isArray(data?.detail) ? data.detail.map(d => `${(d.loc || []).slice(-1)[0] || 'campo'}: ${d.msg}`).join(' · ') : response.status >= 500 ? `O servidor encontrou um erro (${response.status}). Vê os detalhes em Definições → Logs do sistema → xdc-panel.` : 'Verifica os campos da operação.';
      const err = Error(detail); err.status = response.status; err.data = data; throw err;
    }
    if (read && response.headers.get('ETag')) Net.etags.set(url, { etag: response.headers.get('ETag'), data });
    if (cacheable) Net.cache.set(url, { time: Date.now(), data });
    if (!read) Net.cache.clear();
    return data;
  })();
  if (read) Net.inflight.set(url, promise);
  try { return await promise; } finally { if (read) Net.inflight.delete(url); }
}
const post = (url, data = {}) => api(url, { method: 'POST', body: JSON.stringify(data) });
const patch = (url, data = {}) => api(url, { method: 'PATCH', body: JSON.stringify(data) });

async function copyText(text, label = 'Copiado para a área de transferência.') {
  text = String(text ?? '');
  const now = Date.now();
  if (copyText.last && copyText.last[0] === text && now - copyText.last[1] < 400) return;   // um clique pode passar por vários ouvintes
  copyText.last = [text, now];
  let ok = false;
  if (navigator.clipboard && window.isSecureContext) { try { await navigator.clipboard.writeText(text); ok = true; } catch { } }
  if (!ok) {
    // Sem HTTPS (acesso por http://IP:porta) a API da área de transferência não existe: usa uma seleção temporária.
    // Tem de ficar dentro do diálogo aberto, porque o resto da página fica inerte enquanto um diálogo modal está aberto.
    const host = document.querySelector('dialog[open]') || document.body, ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly', ''); ta.setAttribute('aria-hidden', 'true'); ta.className = 'sr-copy';
    host.append(ta); ta.focus(); ta.select(); ta.setSelectionRange(0, text.length);
    try { ok = document.execCommand('copy'); } catch { }
    ta.remove();
  }
  if (ok) UI.toast(label, { type: 'success', duration: 2500 });
  else UI.toast('O navegador bloqueou a cópia. Seleciona o texto e usa Ctrl+C.', { type: 'warning' });
}
function downloadFile(content, name, type = 'text/plain') {
  const url = URL.createObjectURL(new Blob([content], { type })), a = document.createElement('a');
  a.href = url; a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const toCSV = (rows, cols) => [cols.map(c => c[1]).join(','), ...rows.map(r => cols.map(([k]) => { const v = typeof k === 'function' ? k(r) : r[k]; const s = String(v ?? ''); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; }).join(','))].join('\r\n');

/* ---------------- UI kit ---------------- */
const UI = (() => {
  const stack = [];

  /* toasts */
  function toast(message, opts = {}) {
    const { type = 'info', title, duration = type === 'error' ? 8000 : 5000, actions = [] } = typeof opts === 'string' ? { type: opts } : opts;
    const host = $('#toasts'); if (!host) return;
    const el = document.createElement('div');
    el.className = 'toast ' + type; el.setAttribute('role', type === 'error' ? 'alert' : 'status');
    el.innerHTML = `<i>${icon({ success: 'check-circle', error: 'x-circle', warning: 'warning' }[type] || 'info')}</i><div class="t-body">${title ? `<span class="t-title">${esc(title)}</span>` : ''}<span class="t-msg">${esc(message)}</span>${actions.length ? `<div class="t-actions">${actions.map((a, i) => `<button class="button tiny" data-i="${i}">${esc(a.label)}</button>`).join('')}</div>` : ''}</div><button class="icon-button" aria-label="Fechar notificação">${icon('close')}</button>${duration ? '<span class="progress"></span>' : ''}`;
    if (duration) el.style.setProperty('--d', duration + 'ms');
    let timer;
    const remove = () => { clearTimeout(timer); el.classList.add('leaving'); setTimeout(() => el.remove(), 200); };
    const arm = () => { if (duration) timer = setTimeout(remove, duration); };
    el.addEventListener('mouseenter', () => clearTimeout(timer)); el.addEventListener('mouseleave', arm);
    $('.icon-button', el).onclick = remove;
    $$('.t-actions button', el).forEach(b => b.onclick = () => { actions[b.dataset.i].onClick?.(); remove(); });
    host.append(el); while (host.children.length > 5) host.firstElementChild.remove();
    arm(); return { close: remove };
  }

  /* dialogs (stackable, native top layer) */
  function dialog(opts = {}) {
    const { title = '', eyebrow = '', description = '', icon: ico, tone = '', size = '', drawer = false, palette = false, body = '', footer = '', dismissible = true, onClose, cls = '' } = opts;
    const d = document.createElement('dialog');
    d.className = `ui-dialog ${size} ${drawer ? 'drawer' : ''} ${palette ? 'palette' : ''} ${cls}`;
    d.setAttribute('aria-labelledby', 'dlg-title-' + stack.length);
    d.innerHTML = palette ? body : `<div class="modal-head">${ico ? H.tile(ico, tone) : ''}<div class="titles">${eyebrow ? `<span class="eyebrow">${esc(eyebrow)}</span>` : ''}<h2 id="dlg-title-${stack.length}">${esc(title)}</h2>${description ? `<p>${description}</p>` : ''}</div><button type="button" class="icon-button" data-close aria-label="Fechar">${icon('close')}</button></div><div class="modal-body">${body}</div>${footer ? `<div class="modal-foot">${footer}</div>` : ''}`;
    document.body.append(d);
    let resolved = false, resolver;
    const done = new Promise(r => resolver = r);
    const handle = {
      el: d, done,
      get body() { return $('.modal-body', d) || d; },
      get foot() { return $('.modal-foot', d); },
      setBody(html) { this.body.innerHTML = html; hydrate(this.body); return this; },
      setTitle(t) { const h = $('h2', d); if (h) h.textContent = t; },
      setFooter(html) { let f = this.foot; if (!f) { f = document.createElement('div'); f.className = 'modal-foot'; d.append(f); } f.innerHTML = html; hydrate(f); },
      close(result) {
        if (resolved) return; resolved = true;
        const i = stack.indexOf(handle); if (i >= 0) stack.splice(i, 1);
        d.classList.add('closing');
        const finish = () => { d.close(); d.remove(); onClose?.(result); resolver(result); };
        matchMedia('(prefers-reduced-motion: reduce)').matches ? finish() : setTimeout(finish, 160);
      },
    };
    d.addEventListener('cancel', e => { e.preventDefault(); if (dismissible) handle.close(); });
    d.addEventListener('click', e => {
      if (e.target.closest('[data-close]')) { handle.close(); return; }
      if (e.target === d && dismissible) { const r = d.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) handle.close(); }
    });
    hydrate(d); d.showModal(); stack.push(handle);
    const focus = $('[autofocus], input:not([type=hidden]):not([readonly]), select, textarea', d.querySelector('.modal-body') || d);
    if (focus && !drawer) setTimeout(() => focus.focus(), 30);
    opts.onOpen?.(handle);
    return handle;
  }
  const top = () => stack.at(-1);
  const closeAll = () => [...stack].reverse().forEach(h => h.close());

  /* confirmation with optional async action and type-to-confirm */
  function confirm(opts) {
    const { title, message = '', details = [], danger = false, confirmLabel = 'Confirmar', icon: ico, typeToConfirm, action } = opts;
    return new Promise(resolve => {
      let settled = false;
      const h = dialog({
        title, icon: ico || (danger ? 'warning' : 'info'), tone: danger ? 'red' : '', size: 'sm', eyebrow: opts.eyebrow || 'Confirmação',
        body: `<div class="confirm-box"><div>${message}</div>${details.length ? `<ul>${details.map(d => `<li>${d}</li>`).join('')}</ul>` : ''}${typeToConfirm ? `<label class="field">Escreve <code>${esc(typeToConfirm)}</code> para confirmar<input data-ttc autocomplete="off" spellcheck="false"></label>` : ''}<p class="form-error" hidden></p></div>`,
        footer: `<button type="button" class="button" data-close>Cancelar</button><button type="button" class="button ${danger ? 'danger solid' : 'primary'}" data-ok ${typeToConfirm ? 'disabled' : ''}>${esc(confirmLabel)}</button>`,
        onClose: () => { if (!settled) resolve(null); },
      });
      const ok = $('[data-ok]', h.el), ttc = $('[data-ttc]', h.el), err = $('.form-error', h.el);
      ttc?.addEventListener('input', () => ok.disabled = ttc.value.trim() !== typeToConfirm);
      // HIG: numa ação destrutiva o foco começa em «Cancelar», para um Enter por engano não confirmar
      if (!typeToConfirm) setTimeout(() => (danger ? $('[data-close]', h.foot) || ok : ok).focus(), 40);
      ok.onclick = async () => {
        if (!action) { settled = true; resolve(true); h.close(true); return; }
        ok.classList.add('is-busy'); ok.disabled = true; err.hidden = true;
        try { const r = await action(); settled = true; resolve(r ?? true); h.close(r); }
        catch (e) { err.textContent = e.message; err.hidden = false; ok.classList.remove('is-busy'); ok.disabled = false; }
      };
    });
  }

  /* ---------- declarative form builder ---------- */
  const normOptions = o => (o || []).map(x => typeof x === 'string' ? { value: x, label: x } : x);
  function fieldHTML(f, values) {
    const v = values[f.name] ?? f.value ?? '';
    const id = 'f-' + f.name + '-' + Math.random().toString(36).slice(2, 7);
    const attrs = [f.required ? 'required' : '', f.placeholder ? `placeholder="${esc(f.placeholder)}"` : '', f.min != null ? `min="${f.min}"` : '', f.max != null ? `max="${f.max}"` : '', f.minlength ? `minlength="${f.minlength}"` : '', f.maxlength ? `maxlength="${f.maxlength}"` : '', f.autocomplete ? `autocomplete="${f.autocomplete}"` : 'autocomplete="off"', f.readonly ? 'readonly' : '', f.mono ? 'spellcheck="false"' : '', f.autofocus ? 'autofocus' : ''].filter(Boolean).join(' ');
    const label = f.label ? `<span class="field-label"><span>${esc(f.label)}${f.required ? '<span class="req">*</span>' : ''}</span>${f.aside || ''}</span>` : '';
    const help = f.help ? `<span class="help" id="${id}-help">${f.help}</span>` : '';
    // o erro e a ajuda ficam ligados ao campo (aria-describedby), para o leitor de ecrã os ler com ele
    const wrap = (control, extraCls = '') => `<div class="field ${f.wide ? 'wide' : ''} ${extraCls}" data-field="${f.name}">${label}${control.replace(` id="${id}"`, ` id="${id}" aria-describedby="${f.help ? id + '-help ' : ''}${id}-err"`)}${help}<span class="field-error" id="${id}-err" role="alert" hidden></span></div>`;
    switch (f.type) {
      case 'section': return `<div class="form-section">${esc(f.label)}</div>`;
      case 'html': return `<div class="${f.wide !== false ? 'wide' : ''}" data-field="${f.name || ''}">${f.html}</div>`;
      case 'hidden': return `<input type="hidden" name="${f.name}" value="${esc(v)}">`;
      case 'select': return wrap(`<select id="${id}" name="${f.name}" ${attrs}>${normOptions(f.options).map(o => `<option value="${esc(o.value)}" ${String(o.value) === String(v) ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}</select>`);
      case 'textarea': return wrap(`<textarea id="${id}" name="${f.name}" rows="${f.rows || 6}" ${attrs}>${esc(v)}</textarea>`);
      case 'choice': return wrap(`<div class="choice-grid">${normOptions(f.options).map(o => `<label class="choice"><input type="radio" name="${f.name}" value="${esc(o.value)}" ${String(o.value) === String(v || normOptions(f.options)[0].value) ? 'checked' : ''}>${o.icon ? H.tile(o.icon, o.tone || '', 'sm') : ''}<span><strong>${esc(o.label)}</strong>${o.description ? `<small>${esc(o.description)}</small>` : ''}</span></label>`).join('')}</div>`);
      case 'checkbox': return `<label class="check field ${f.wide !== false ? 'wide' : ''}" data-field="${f.name}"><input type="checkbox" name="${f.name}" ${v === true || v === 'on' ? 'checked' : ''} ${f.required ? 'required' : ''}><span>${f.label}</span></label>`;
      case 'switch': return `<label class="check field ${f.wide !== false ? 'wide' : ''}" data-field="${f.name}"><span class="switch"><input type="checkbox" name="${f.name}" ${v === true ? 'checked' : ''}><span></span></span><span>${esc(f.label)}${f.help ? `<span class="help">${f.help}</span>` : ''}</span></label>`;
      case 'copy': return wrap(`<div class="copy-field"><input id="${id}" value="${esc(v)}" readonly><button type="button" class="button" data-copy="${esc(v)}">${icon('copy')}Copiar</button></div>`);
      case 'password': return wrap(`<div class="input-group"><input id="${id}" type="password" name="${f.name}" value="${esc(v)}" ${attrs}><button type="button" class="icon-button" data-reveal aria-label="Mostrar">${icon('eye')}</button></div>`);
      default: {
        const input = `<input id="${id}" type="${f.type || 'text'}" name="${f.name}" value="${esc(v)}" ${attrs}>`;
        return wrap(f.prefix || f.suffix ? `<div class="input-group">${f.prefix ? `<span class="addon">${esc(f.prefix)}</span>` : ''}${input}${f.suffix ? `<span class="addon after">${esc(f.suffix)}</span>` : ''}</div>` : input);
      }
    }
  }
  function collect(form, fields) {
    const data = {};
    for (const f of fields) {
      if (!f.name || ['section', 'html', 'copy'].includes(f.type)) continue;
      if (f.type === 'checkbox' || f.type === 'switch') { data[f.name] = !!form.elements[f.name]?.checked; continue; }
      if (f.type === 'choice') { data[f.name] = form.querySelector(`input[name="${f.name}"]:checked`)?.value ?? ''; continue; }
      const el = form.elements[f.name]; if (!el) continue;
      let val = el.value; if (f.type === 'number') val = val === '' ? null : Number(val); else if (typeof val === 'string' && f.trim !== false) val = val.trim();
      data[f.name] = f.transform ? f.transform(val) : val;
    }
    return data;
  }
  function visible(f, data) { return !f.showIf || f.showIf(data); }
  function validateField(form, f, data, show = true) {
    const box = form.querySelector(`[data-field="${f.name}"]`); if (!box || !visible(f, data)) return true;
    const el = form.elements[f.name]; let msg = '';
    if (el && el.willValidate && !el.checkValidity()) {
      msg = el.validity.valueMissing ? 'Campo obrigatório.' : el.validity.patternMismatch ? (f.patternMessage || 'Formato inválido.') : el.validity.typeMismatch ? (f.type === 'email' ? 'Email inválido.' : f.type === 'url' ? 'URL inválido.' : 'Valor inválido.') : el.validity.rangeUnderflow || el.validity.rangeOverflow ? `Entre ${f.min} e ${f.max}.` : el.validity.tooShort ? `Mínimo de ${f.minlength} caracteres.` : el.validationMessage;
    }
    const raw = el && 'value' in el ? String(el.value).trim() : '';
    if (!msg && f.pattern && raw && !new RegExp('^(?:' + f.pattern + ')$').test(raw)) msg = f.patternMessage || 'Formato inválido.';
    if (!msg && f.validate) msg = f.validate(data[f.name], data) || '';
    if (show) {
      box.classList.toggle('invalid', !!msg); const e = $('.field-error', box); if (e) { e.textContent = msg; e.hidden = !msg; }
      $$('input,select,textarea', box).forEach(x => msg ? x.setAttribute('aria-invalid', 'true') : x.removeAttribute('aria-invalid'));
    }
    return !msg;
  }

  /**
   * form({ title, description, icon, size, fields | steps:[{title, description, fields}], values, review, submitLabel, onSubmit(data, handle) })
   * Returns the dialog handle. onSubmit may throw to show an inline error; returning false keeps the dialog open.
   */
  function form(opts) {
    const steps = opts.steps || [{ fields: opts.fields || [] }];
    const all = steps.flatMap(s => s.fields);
    const values = { ...(opts.values || {}) };
    const hasReview = !!opts.review && steps.length > 1;
    const total = steps.length + (hasReview ? 1 : 0);
    let current = 0;
    const stepsBar = total > 1 ? `<div class="steps">${[...steps.map(s => s.title), ...(hasReview ? ['Revisão'] : [])].map((t, i) => `<div class="step" data-step-ind="${i}">${esc(t)}</div>`).join('')}</div>` : '';
    const body = `<form novalidate class="ui-form" method="post" action="about:blank">${stepsBar}${opts.intro || ''}<p class="form-error" role="alert" hidden></p>${steps.map((s, i) => `<div class="form-step" data-step="${i}" ${i ? 'hidden' : ''}>${s.description ? `<p class="muted mb">${s.description}</p>` : ''}<div class="form-grid">${s.fields.map(f => fieldHTML(f, values)).join('')}</div></div>`).join('')}${hasReview ? `<div class="form-step" data-step="${steps.length}" hidden><div class="review"></div></div>` : ''}</form>`;
    const footer = `<span class="left" data-step-label></span><button type="button" class="button" data-back>${total > 1 ? 'Anterior' : 'Cancelar'}</button><button type="button" class="button primary" data-next>${esc(opts.submitLabel || 'Guardar')}</button>`;
    const h = dialog({ ...opts, body, footer, size: opts.size || (steps.length > 1 ? 'lg' : '') });
    const f = $('form', h.el), back = $('[data-back]', h.el), next = $('[data-next]', h.el), err = $('.form-error', h.el);
    const refresh = () => {
      const data = collect(f, all);
      for (const field of all) { if (!field.name) continue; const box = f.querySelector(`[data-field="${field.name}"]`); if (box) { const show = visible(field, data); box.hidden = !show; $$('input,select,textarea', box).forEach(el => el.disabled = !show); } }
      opts.onChange?.(data, h);
      return data;
    };
    const go = i => {
      current = i;
      $$('[data-step]', f).forEach(s => s.hidden = Number(s.dataset.step) !== i);
      $$('[data-step-ind]', h.el).forEach(s => { const n = Number(s.dataset.stepInd); s.className = 'step ' + (n < i ? 'done' : n === i ? 'current' : ''); });
      const last = i === total - 1;
      back.textContent = i === 0 ? 'Cancelar' : 'Anterior';
      next.innerHTML = last ? esc(opts.submitLabel || 'Guardar') : `Continuar ${icon('arrow-right')}`;
      setText($('[data-step-label]', h.el), total > 1 ? `Passo ${i + 1} de ${total}` : (opts.footnote || ''));
      if (hasReview && i === steps.length) {
        const data = collect(f, all);
        $('.review', f).innerHTML = H.kv(all.filter(x => x.name && x.label && !['section', 'html', 'hidden', 'copy'].includes(x.type) && visible(x, data)).map(x => {
          let v = data[x.name]; const o = normOptions(x.options).find(o => String(o.value) === String(v));
          if (o) v = o.label; if (typeof v === 'boolean') v = v ? 'Sim' : 'Não'; if (x.type === 'password' && v) v = '••••••••';
          return [esc(x.label), v === '' || v == null ? '<span class="faint">—</span>' : esc(v)];
        }));
      }
      const first = $(`[data-step="${i}"] input:not([type=hidden]):not([readonly]):not([type=radio]), [data-step="${i}"] select, [data-step="${i}"] textarea`, f);
      first?.focus();
    };
    const validateStep = i => {
      const data = collect(f, all); let ok = true;
      for (const field of (steps[i]?.fields || [])) if (field.name && !validateField(f, field, data)) ok = false;
      if (!ok) f.querySelector('.field.invalid input, .field.invalid select, .field.invalid textarea')?.focus();
      return ok;
    };
    f.addEventListener('input', debounce(() => refresh(), 60));
    f.addEventListener('change', () => refresh());
    f.addEventListener('focusout', e => { const field = all.find(x => x.name === e.target.name); if (field && e.target.value) validateField(f, field, collect(f, all)); });
    f.addEventListener('input', e => { const box = e.target.closest('.field.invalid'); if (box) { const field = all.find(x => x.name === e.target.name); if (field) validateField(f, field, collect(f, all)); } });
    f.addEventListener('click', e => {
      const c = e.target.closest('[data-copy]'); if (c) copyText(c.dataset.copy);
      const r = e.target.closest('[data-reveal]'); if (r) { const input = r.previousElementSibling; input.type = input.type === 'password' ? 'text' : 'password'; r.innerHTML = icon(input.type === 'password' ? 'eye' : 'eye-off'); }
    });
    f.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.tagName === 'INPUT' && e.target.type !== 'checkbox') { e.preventDefault(); next.click(); } });
    // O código de 6 dígitos envia o formulário sozinho (requestSubmit). Sem isto o navegador fazia um GET para a própria página,
    // com a palavra-passe e o código no endereço, e nada acontecia no painel.
    f.addEventListener('submit', e => { e.preventDefault(); if (!next.disabled) next.click(); });
    back.onclick = () => current === 0 ? h.close() : go(current - 1);
    next.onclick = async () => {
      err.hidden = true; refresh();
      if (current < steps.length && !validateStep(current)) return;
      if (current < total - 1) { go(current + 1); return; }
      for (let i = 0; i < steps.length; i++) if (!validateStep(i)) { go(i); validateStep(i); return; }
      const data = refresh();
      for (const x of all) if (x.name && !visible(x, data)) delete data[x.name];
      next.classList.add('is-busy'); next.disabled = back.disabled = true;
      try { const r = await opts.onSubmit?.(data, h); if (r !== false) h.close(data); }
      catch (e) { err.innerHTML = icon('warning') + `<span>${esc(e.message)}</span>`; err.hidden = false; h.body.scrollTop = 0; }
      finally { next.classList.remove('is-busy'); next.disabled = back.disabled = false; }
    };
    refresh(); go(0);
    return h;
  }

  /* ---------- interactive data tables ---------- */
  const tables = new Map();
  /**
   * table({ id, columns:[{key,label,render,sort,align,cls}], rows, search, searchKeys, filters:{label,get,options}, pageSize, empty, onRow, rowKey, toolbar, sort:[key,dir] })
   * Returns markup; state persists by id so live refreshes keep search, sort and page.
   */
  function table(cfg) {
    const prev = tables.get(cfg.id);
    const state = prev ? { ...prev.state } : { q: '', sort: cfg.sort || null, page: 0, filter: 'all', size: savedSize(cfg.id) };
    tables.set(cfg.id, { cfg, state });
    const searchBox = cfg.search === false ? '' : `<div class="search">${icon('search')}<input type="search" placeholder="${esc(cfg.searchPlaceholder || 'Pesquisar…')}" data-dt-search="${cfg.id}" value="${esc(state.q)}" aria-label="Pesquisar na tabela"></div>`;
    const chips = cfg.filters ? `<div class="chips" data-dt-chips="${cfg.id}" data-morph-skip></div>` : '';
    const toolbar = searchBox || chips || cfg.toolbar ? `<div class="dt-toolbar">${searchBox}${chips}<span class="spacer"></span>${cfg.toolbar || ''}</div>` : '';
    return `<div class="dt" data-dt="${cfg.id}">${toolbar}<div class="table-wrap"><table><thead data-morph-skip><tr>${cfg.columns.map(c => `<th class="${c.sort !== false && c.key ? 'sortable' : ''} ${c.align || ''}" ${c.sort !== false && c.key ? `data-dt-sort="${c.key}" tabindex="0"` : ''} scope="col">${esc(c.label)}${c.sort !== false && c.key ? '<span class="sort-ind">↕</span>' : ''}</th>`).join('')}</tr></thead><tbody data-morph-skip></tbody></table></div><div class="dt-foot" hidden data-morph-skip></div></div>`;
  }
  // tamanho de página escolhido pelo utilizador (como na Hostinger), lembrado por tabela neste navegador
  const PAGE_SIZES = [10, 25, 50, 100, 0];
  function sizeKey(id) { return 'xdc-dt-size:' + String(id).replace(/[^w-]+.*$/, ''); }
  function savedSize(id) { try { const raw = localStorage.getItem(sizeKey(id)); if (raw === null || raw === '') return null; const v = Number(raw); return PAGE_SIZES.includes(v) ? v : null; } catch { return null; } }
  // «Todas» (0) = uma só página com todas as linhas; nunca Infinity, que dava NaN nas contas da página
  function pageSize(entry, total) { const s = entry.state.size; return s === 0 ? Math.max(1, total) : s || entry.cfg.pageSize || 25; }
  function processRows(entry) {
    const { cfg, state } = entry; let rows = cfg.rows || [];
    if (cfg.filters && state.filter !== 'all') rows = rows.filter(r => String(cfg.filters.get(r)) === state.filter);
    if (state.q) {
      const q = state.q.toLowerCase();
      const keys = cfg.searchKeys || cfg.columns.map(c => c.key).filter(Boolean);
      rows = rows.filter(r => (typeof keys === 'function' ? keys(r) : keys.map(k => r[k])).join(' ').toLowerCase().includes(q));
    }
    if (state.sort) {
      const [key, dir] = state.sort, col = cfg.columns.find(c => c.key === key);
      const get = typeof col?.sort === 'function' ? col.sort : r => r[key];
      rows = [...rows].sort((a, b) => { const x = get(a), y = get(b); const r = typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), LOCALE, { numeric: true, sensitivity: 'base' }); return dir === 'desc' ? -r : r; });
    }
    return rows;
  }
  function renderTable(id, root = document) {
    const entry = tables.get(id), host = root.querySelector(`[data-dt="${id}"]`); if (!entry || !host) return;
    const { cfg, state } = entry, rows = processRows(entry), size = pageSize(entry, rows.length), pages = Math.max(1, Math.ceil(rows.length / size));
    state.page = Math.min(state.page, pages - 1);
    const slice = rows.slice(state.page * size, state.page * size + size);
    const tbody = $('tbody', host);
    tbody.innerHTML = slice.length ? slice.map((r, i) => `<tr ${cfg.onRow ? `class="clickable" data-dt-row="${state.page * size + i}" tabindex="0"` : ''}>${cfg.columns.map(c => `<td class="${c.align || ''} ${c.cls || ''}">${c.render ? c.render(r, state.q) : highlight(r[c.key], state.q)}</td>`).join('')}</tr>`).join('')
      : `<tr class="dt-empty"><td colspan="${cfg.columns.length}">${state.q || state.filter !== 'all' ? H.empty('Sem resultados', 'Nenhum registo corresponde aos filtros atuais.', 'search', `<button class="button tiny" data-dt-clear="${id}">Limpar filtros</button>`) : (cfg.empty || H.empty('Sem registos', 'Ainda não existem dados para mostrar.', 'folder'))}</td></tr>`;
    entry.visible = rows;
    $$('th[data-dt-sort]', host).forEach(th => { const on = state.sort?.[0] === th.dataset.dtSort; th.classList.toggle('sorted', on); th.setAttribute('aria-sort', on ? (state.sort[1] === 'asc' ? 'ascending' : 'descending') : 'none'); $('.sort-ind', th).textContent = on ? (state.sort[1] === 'asc' ? '↑' : '↓') : '↕'; });
    const chips = $(`[data-dt-chips="${id}"]`, host);
    if (chips && cfg.filters) {
      const counts = {}; (cfg.rows || []).forEach(r => { const k = String(cfg.filters.get(r)); counts[k] = (counts[k] || 0) + 1; });
      chips.innerHTML = [{ value: 'all', label: 'Todos' }, ...cfg.filters.options].map(o => `<button type="button" class="chip ${state.filter === o.value ? 'active' : ''}" data-dt-filter="${id}" data-value="${esc(o.value)}">${esc(o.label)}<span class="n">${o.value === 'all' ? (cfg.rows || []).length : counts[o.value] || 0}</span></button>`).join('');
    }
    const foot = $('.dt-foot', host);
    const showFoot = rows.length > 10 || state.size === 0 || cfg.footer !== false && (cfg.rows || []).length > 8;
    foot.hidden = !showFoot;
    if (showFoot) {
      const from = rows.length ? state.page * size + 1 : 0, to = Math.min(rows.length, (state.page + 1) * size);
      const current = state.size === 0 ? 0 : (state.size || cfg.pageSize || 25);
      const sizes = [...new Set([...PAGE_SIZES.filter(Boolean), current].filter(Boolean))].sort((a, b) => a - b);
      const picker = `<label class="dt-size"><span>${esc(I18n.t('Tamanho da página'))}:</span><select data-dt-size="${id}" aria-label="${esc(I18n.t('Tamanho da página'))}">${sizes.map(n => `<option value="${n}" ${n === current ? 'selected' : ''}>${n}</option>`).join('')}<option value="0" ${current === 0 ? 'selected' : ''}>${esc(I18n.t('Todas'))}</option></select></label>`;
      const nav = (page, label, glyph, off) => `<button type="button" class="dt-nav" data-dt-page="${id}" data-page="${page}" aria-label="${esc(I18n.t(label))}" title="${esc(I18n.t(label))}" ${off ? 'disabled' : ''}>${glyph}</button>`;
      const pager = pages > 1 ? `${nav(0, 'Primeira página', '«', state.page === 0)}${nav(state.page - 1, 'Página anterior', '‹', state.page === 0)}<span class="dt-pageof">${esc(I18n.t('Página'))} <b>${state.page + 1}</b> ${esc(I18n.t('de'))} <b>${pages}</b></span>${nav(state.page + 1, 'Página seguinte', '›', state.page >= pages - 1)}${nav(pages - 1, 'Última página', '»', state.page >= pages - 1)}` : '';
      foot.innerHTML = `${picker}<span class="dt-range"><b>${from}</b> ${esc(I18n.t('para'))} <b>${to}</b> ${esc(I18n.t('de'))} <b>${rows.length}</b>${rows.length !== (cfg.rows || []).length ? ` <span class="faint">(${esc(I18n.t('filtrados de'))} ${(cfg.rows || []).length})</span>` : ''}</span><div class="pager">${pager}</div>`;
    }
    hydrate(tbody);
  }
  function mountTables(root = document) { $$('[data-dt]', root).forEach(el => renderTable(el.dataset.dt, root)); }
  function updateTable(id, rows) { const e = tables.get(id); if (!e) return; e.cfg.rows = rows; renderTable(id); }
  function forgetTables() { for (const [id] of tables) if (!document.querySelector(`[data-dt="${id}"]`)) tables.delete(id); }

  document.addEventListener('input', debounce(e => {
    const id = e.target.dataset?.dtSearch; if (!id) return; const t = tables.get(id); if (!t) return;
    t.state.q = e.target.value.trim(); t.state.page = 0; renderTable(id);
  }, 120));
  document.addEventListener('click', e => {
    const sort = e.target.closest('[data-dt-sort]');
    if (sort) { const id = sort.closest('[data-dt]').dataset.dt, t = tables.get(id), k = sort.dataset.dtSort; t.state.sort = t.state.sort?.[0] === k ? (t.state.sort[1] === 'asc' ? [k, 'desc'] : null) : [k, 'asc']; renderTable(id); return; }
    const chip = e.target.closest('[data-dt-filter]');
    if (chip) { const t = tables.get(chip.dataset.dtFilter); t.state.filter = chip.dataset.value; t.state.page = 0; renderTable(chip.dataset.dtFilter); return; }
    const pg = e.target.closest('[data-dt-page]');
    if (pg) { const t = tables.get(pg.dataset.dtPage); t.state.page = Number(pg.dataset.page); renderTable(pg.dataset.dtPage); return; }
    const clear = e.target.closest('[data-dt-clear]');
    if (clear) { const id = clear.dataset.dtClear, t = tables.get(id); t.state.q = ''; t.state.filter = 'all'; const s = $(`[data-dt-search="${id}"]`); if (s) s.value = ''; renderTable(id); return; }
    const row = e.target.closest('[data-dt-row]');
    if (row && !e.target.closest('a,button,input,select')) { const id = row.closest('[data-dt]').dataset.dt, t = tables.get(id); t.cfg.onRow?.(t.visible[Number(row.dataset.dtRow)]); }
  });
  document.addEventListener('change', e => {
    const sel = e.target.closest?.('[data-dt-size]'); if (!sel) return;
    const id = sel.dataset.dtSize, t = tables.get(id); if (!t) return;
    const value = Number(sel.value); t.state.size = PAGE_SIZES.includes(value) ? value : null; t.state.page = 0;
    try { localStorage.setItem(sizeKey(id), String(value)); } catch { }
    renderTable(id);
  });
  document.addEventListener('keydown', e => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const th = e.target.closest?.('th[data-dt-sort]'); if (th) { e.preventDefault(); th.click(); return; }
    const row = e.target.closest?.('tr[data-dt-row]'); if (row && e.target === row) { e.preventDefault(); row.click(); }
  });

  return { toast, dialog, confirm, form, table, mountTables, updateTable, forgetTables, top, closeAll, stack };
})();

/* ---------------- step-by-step creation wizard in a modal ----------------
   UI.wizard({ title, eyebrow, icon, steps:[{ title, render(st) -> html, mount?(body, st, ctl), validate?(st) -> {key: msg} | null, next?(st, ctl) async }],
               state, submitLabel, onSubmit(st, h) })
   Inputs with data-s="key" are bound to state (checkbox → boolean, type=number → Number). ctl.redraw() re-renders the step. */
const W = {
  field(key, label, control, help = '', cls = '') { return `<label class="field ${cls}" data-field="${key}"><span class="field-label"><span>${label}</span></span>${control}${help ? `<span class="help">${help}</span>` : ''}<span class="field-error" hidden></span></label>`; },
  input(st, key, attrs = '') { return `<input data-s="${key}" value="${esc(st[key] ?? '')}" autocomplete="off" spellcheck="false" ${attrs}>`; },
  select(st, key, options, attrs = '') { return `<select data-s="${key}" ${attrs}>${options.map(o => { const [v, l] = Array.isArray(o) ? o : [o.value, o.label]; return `<option value="${esc(v)}" ${String(st[key] ?? '') === String(v) ? 'selected' : ''}>${esc(l)}</option>`; }).join('')}</select>`; },
  toggle(st, key, label, help = '') { return `<label class="check field wide" data-field="${key}"><span class="switch"><input type="checkbox" data-s="${key}" ${st[key] ? 'checked' : ''}><span></span></span><span>${label}${help ? `<span class="help">${help}</span>` : ''}</span></label>`; },
  cards(st, key, options) { return `<div class="pick-grid" role="radiogroup">${options.map(o => `<button type="button" class="pick ${String(st[key]) === String(o.value) ? 'on' : ''} ${o.disabled ? 'disabled' : ''}" data-pick="${key}" data-value="${esc(o.value)}" role="radio" aria-checked="${String(st[key]) === String(o.value)}" ${o.disabled ? 'disabled' : ''}>${o.icon ? H.tile(o.icon, o.tone || 'info') : ''}<strong>${esc(o.label)}</strong>${o.description ? `<small>${esc(o.description)}</small>` : ''}${o.badge ? `<span class="badge ${o.badgeTone || 'mute'}">${esc(o.badge)}</span>` : ''}</button>`).join('')}</div>`; },
};
UI.wizard = function (opts) {
  const st = opts.state || {}; let cur = 0; const steps = opts.steps;
  const h = UI.dialog({ title: opts.title, eyebrow: opts.eyebrow, icon: opts.icon, size: opts.size || 'lg', cls: 'wizard', body: '', footer: `<span class="left faint" data-wl></span><button type="button" class="button" data-wb>Cancelar</button><button type="button" class="button primary" data-wn>Continuar</button>`, onClose: opts.onClose });
  const ctl = { h, state: st, redraw: () => draw(true), go: i => { cur = i; draw(); }, error(msg) { const e = $('[data-werr]', h.el); if (e) { e.innerHTML = msg ? icon('warning') + `<span>${esc(msg)}</span>` : ''; e.hidden = !msg; } } };
  const draw = (keep) => {
    const bar = `<div class="wsteps">${steps.map((s, i) => `<button type="button" class="wstep ${i < cur ? 'done' : i === cur ? 'current' : ''}" data-wgo="${i}" ${i > cur ? 'disabled' : ''}><b>${i < cur ? '✓' : i + 1}</b><span>${esc(s.title)}</span></button>`).join('')}</div>`;
    const scroll = h.body.scrollTop;
    h.setBody(bar + `<p class="form-error" data-werr hidden></p><div class="wbody">${steps[cur].render(st, ctl)}</div>`);
    if (keep) h.body.scrollTop = scroll;
    setText($('[data-wl]', h.el), `Passo ${cur + 1} de ${steps.length}`);
    $('[data-wb]', h.el).textContent = cur ? 'Anterior' : 'Cancelar';
    $('[data-wn]', h.el).innerHTML = cur === steps.length - 1 ? `${icon(opts.submitIcon || 'check')}${esc(opts.submitLabel || 'Criar')}` : `Continuar ${icon('arrow-right')}`;
    steps[cur].mount?.(h.body, st, ctl);
    if (!keep) $('.wbody input:not([type=checkbox]):not([readonly]), .wbody select', h.el)?.focus();
  };
  const read = e => { const el = e.target.closest('[data-s]'); if (!el) return; st[el.dataset.s] = el.type === 'checkbox' ? el.checked : el.type === 'number' ? (el.value === '' ? null : Number(el.value)) : el.value; const box = el.closest('.field.invalid'); if (box) { box.classList.remove('invalid'); $('.field-error', box).hidden = true; } steps[cur].onInput?.(el.dataset.s, st, ctl, el); };
  h.el.addEventListener('input', read); h.el.addEventListener('change', read);
  h.el.addEventListener('click', e => {
    const p = e.target.closest('[data-pick]'); if (p && !p.disabled) { st[p.dataset.pick] = p.dataset.value; steps[cur].onInput?.(p.dataset.pick, st, ctl, p); draw(true); return; }
    const g = e.target.closest('[data-wgo]'); if (g && !g.disabled) { cur = Number(g.dataset.wgo); draw(); return; }
    const c = e.target.closest('[data-copy]'); if (c) copyText(c.dataset.copy);
  });
  const showErrors = errs => {
    $$('.wbody .field', h.el).forEach(box => { const m = errs?.[box.dataset.field]; box.classList.toggle('invalid', !!m); const e = $('.field-error', box); if (e) { e.textContent = m || ''; e.hidden = !m; } });
    if (errs?._) ctl.error(errs._);
    $('.wbody .field.invalid input, .wbody .field.invalid select', h.el)?.focus();
  };
  $('[data-wb]', h.el).onclick = () => cur ? (cur--, draw()) : h.close();
  $('[data-wn]', h.el).onclick = async () => {
    const btn = $('[data-wn]', h.el); ctl.error('');
    const errs = steps[cur].validate?.(st); if (errs && Object.keys(errs).length) { showErrors(errs); return; }
    btn.classList.add('is-busy'); btn.disabled = true;
    try {
      if (steps[cur].next) { const r = await steps[cur].next(st, ctl); if (r === false) return; }
      if (cur < steps.length - 1) { cur++; draw(); return; }
      const r = await opts.onSubmit?.(st, h); if (r !== false) h.close(st);
    } catch (e) { ctl.error(e.message); }
    finally { btn.classList.remove('is-busy'); btn.disabled = false; }
  };
  draw();
  return h;
};

/* ---------------- server folder explorer (restricted to allowed roots) ---------------- */
const Explorer = {
  pick({ start = '', title = 'Escolher pasta', allowCreate = true } = {}) {
    return new Promise(resolve => {
      let path = start, picked = null, data = null;
      const h = UI.dialog({ title, eyebrow: 'Explorador do servidor', icon: 'folder', size: 'lg', body: H.skeleton(), footer: `<span class="left faint mono" data-xp></span>${allowCreate ? `<button type="button" class="button" data-xmk>${icon('plus')}Nova pasta</button>` : ''}<button type="button" class="button primary" data-xok>${icon('check')}Escolher esta pasta</button>`, onClose: () => resolve(picked) });
      const load = async p => {
        try { data = await api('/fs/browse?path=' + encodeURIComponent(p || ''), { force: true }); path = data.path; }
        catch (e) { h.setBody(H.notice(esc(e.message), 'danger')); return; }
        const parts = path.split(/[\\/]/).filter(Boolean), sep = path.includes('\\') ? '\\' : '/', root = data.roots.find(r => path.startsWith(r)) || '';
        const crumbs = `<div class="xp-roots">${data.roots.map(r => `<button type="button" class="chip ${path.startsWith(r) ? 'active' : ''}" data-xgo="${esc(r)}">${icon('disk')}${esc(r)}</button>`).join('')}</div><div class="file-breadcrumb">${icon('folder')}${parts.map((p, i) => { const full = (path.startsWith('/') ? '/' : '') + parts.slice(0, i + 1).join(sep) + (i === 0 && /:$/.test(p) ? sep : ''); return full.length >= root.length ? `<button type="button" data-xgo="${esc(full)}">${esc(p)}</button>` : `<span class="faint">${esc(p)}</span>`; }).join(`<span class="faint">${sep}</span>`)}</div>`;
        const det = data.detected ? H.notice(`Projeto detetado: <strong>${esc(data.detected.framework)}</strong> · runtime <code>${esc(data.detected.runtime)}</code>${data.detected.start_command ? ` · arranque <code>${esc(data.detected.start_command)}</code>` : ''}`, 'success', 'sparkles') : '';
        const rows = (data.parent ? `<button type="button" class="xp-row" data-xgo="${esc(data.parent)}">${icon('arrow-left')}<span>..</span><small></small></button>` : '') + data.entries.map(e => e.dir ? `<button type="button" class="xp-row" data-xgo="${esc(path + sep + e.name)}">${icon('folder')}<span>${esc(e.name)}</span><small>${fmt.ago(e.modified)}</small></button>` : `<div class="xp-row file ${e.sensitive ? 'sensitive' : ''}">${icon(e.sensitive ? 'lock' : 'file')}<span>${esc(e.name)}</span><small>${fmt.bytes(e.size)}</small></div>`).join('');
        h.setBody(crumbs + det + `<div class="xp-list">${rows || H.empty('Pasta vazia', 'Podes escolher esta pasta ou criar uma subpasta.', 'folder')}</div>`);
        setText($('[data-xp]', h.el), path);
      };
      h.el.addEventListener('click', e => { const g = e.target.closest('[data-xgo]'); if (g) load(g.dataset.xgo); });
      $('[data-xok]', h.el).onclick = () => { picked = { path, detected: data?.detected || null }; h.close(); };
      $('[data-xmk]', h.el)?.addEventListener('click', () => UI.form({ title: 'Nova pasta', eyebrow: path, icon: 'folder', size: 'sm', submitLabel: 'Criar pasta', fields: [{ name: 'name', label: 'Nome', required: true, pattern: '[A-Za-z0-9][A-Za-z0-9._-]{0,80}', patternMessage: 'Letras, números, ponto, hífen e _.', mono: true, wide: true }], async onSubmit(v) { const r = await post('/fs/mkdir', { path, name: v.name }); load(r.path); } }));
      load(path);
    });
  },
};

/* ---------------- GitHub repository check widget (used by site and API wizards) ---------------- */
const GitCheck = {
  credentials: null,
  async load(force) { if (!GitCheck.credentials || force) GitCheck.credentials = await api('/git/credentials', { force: true }).catch(() => []); return GitCheck.credentials; },
  fields(st) {
    const creds = GitCheck.credentials || [];
    return `<div class="form-grid">${W.field('repository', 'Repositório GitHub', W.input(st, 'repository', 'type="url" placeholder="https://github.com/organizacao/projeto"'), 'URL HTTPS, sem tokens. Repositórios privados precisam de uma conta GitHub ligada.', 'wide')}`
      + W.field('credential', 'Conta GitHub', `<div class="input-group">${W.select(st, 'credential', [['', 'Repositório público (sem conta)'], ...creds.filter(c => c.purpose !== 'panel' && c.label !== 'Atualizações do painel').map(c => [c.id, `${c.label} · @${c.login}`])])}<button type="button" class="button" data-git-add>${icon('plus')}Ligar conta</button></div>`, 'Token guardado só no servidor; nunca volta ao navegador.')
      + W.field('branch', 'Branch', st.branches?.length ? W.select(st, 'branch', st.branches.map(b => [b, b])) : W.input(st, 'branch', 'placeholder="main"'))
      + `<div class="wide" data-git-result>${GitCheck.result(st)}</div><div class="wide"><button type="button" class="button" data-git-verify>${icon('refresh')}Verificar ligação ao GitHub</button></div></div>`;
  },
  result(st) {
    const v = st.verify; if (!v) return H.notice('Verifica a ligação antes de continuar: confirmamos acesso, branches e o último commit.', '', 'github');
    if (!v.ok) return H.notice(`<strong>Sem acesso.</strong> ${esc(v.message)}${v.reason === 'needs_auth' ? ' <button type="button" class="button tiny" data-git-add>Ligar conta GitHub</button>' : ''}`, 'danger', 'github');
    const c = v.commit;
    return `<div class="git-ok">${H.tile('github', 'ok')}<div class="grow2"><strong>${esc(v.full_name)}</strong> ${badge(v.private ? 'warn' : 'info', v.private ? 'Privado' : 'Público')} ${v.auth ? badge('ok', 'Autenticado') : ''}<small class="muted">${esc(v.description || 'Sem descrição')} · ${v.branches.length} branches${v.language ? ' · ' + esc(v.language) : ''}</small>${v.branch_fallback ? `<small class="tone-warn">A branch “${esc(v.requested_branch)}” não existe; foi escolhida a predefinida “${esc(v.branch)}”.</small>` : ''}${c ?`<div class="commit-line">${icon('commit')}<code>${esc(c.sha.slice(0, 7))}</code><span class="truncate">${esc(c.message)}</span><small>${esc(c.author || '')} · ${c.date ? fmt.ago(Date.parse(c.date) / 1000) : ''}</small></div>` : H.notice('A branch indicada não existe neste repositório.', 'warning')}${(v.candidates && v.candidates[0]) || v.detected ? `<small class="tone-acc">${icon('sparkles')} Detetado: ${esc((v.candidates && v.candidates[0] ? v.candidates[0].label : v.detected.framework))}</small>` : ''}</div></div>`;
  },
  mount(body, st, ctl, onDetected) {
    const verify = async () => {
      const box = $('[data-git-result]', body), btn = $('[data-git-verify]', body);
      if (!/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+?(\.git)?\/?$/.test(st.repository || '')) { box.innerHTML = H.notice('Indica o URL HTTPS do repositório (https://github.com/dono/projeto).', 'warning'); return; }
      btn.classList.add('is-busy'); btn.disabled = true;
      try { st.verify = await post('/git/verify', { repository: st.repository, branch: st.branch || null, credential: st.credential || null }); if (st.verify.ok) { st.branches = st.verify.branches; if (!st.branches.includes(st.branch)) st.branch = st.verify.branch; onDetected?.(st.verify.detected); } }
      catch (e) { st.verify = { ok: false, message: e.message }; }
      ctl.redraw();
    };
    $('[data-git-verify]', body).onclick = verify;
    $('select[data-s=branch]', body)?.addEventListener('change', () => { if (st.verify?.ok) verify(); });
    $$('[data-git-add]', body).forEach(b => b.onclick = () => GitCheck.connect().then(c => { if (c) { st.credential = c.id; st.verify = null; ctl.redraw(); verify(); } }));
  },
  invalidate(key, st) { if (['repository', 'credential'].includes(key)) { st.verify = null; st.branches = null; } },
  connect() {
    return new Promise(resolve => {
      let created = null;
      UI.form({
        title: 'Ligar conta GitHub', eyebrow: 'Autenticação', icon: 'github', submitLabel: 'Validar e ligar', onClose: () => resolve(created),
        intro: H.notice('Cria um <strong>fine-grained personal access token</strong> em GitHub → Settings → Developer settings, com acesso só aos repositórios necessários e permissão <code>Contents: Read-only</code> (e <code>Metadata: Read-only</code>). O token é validado no GitHub e fica guardado apenas no servidor.'),
        fields: [
          { name: 'label', label: 'Nome desta ligação', placeholder: 'Conta da empresa', maxlength: 60, wide: true },
          { name: 'token', label: 'Token GitHub', type: 'password', required: true, minlength: 20, wide: true, mono: true, placeholder: 'github_pat_…' },
        ],
        async onSubmit(v) { created = await post('/git/credentials', v); await GitCheck.load(true); UI.toast(`Conta @${created.login} ligada.`, { type: 'success' }); },
      });
    });
  },
};
