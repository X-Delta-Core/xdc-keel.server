/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:1f4dcf7947c5849a - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* System: themes and colour picker, branding, settings (general, appearance, panel updates, GitHub,
   security, logs, audit, scheduled tasks, installation) and the panel update proposal. */

/* ---------------- themes ---------------- */
const THEMES = [['azul', 'Azul', '#3d7bff'], ['indigo', 'Índigo', '#7c6cff'], ['esmeralda', 'Esmeralda', '#10b981'], ['ambar', 'Âmbar', '#f5a524'], ['rubi', 'Rubi', '#f43f5e'], ['claro', 'Claro', '#3b55d9']];
/** Curated honeycomb from the canvas prototype (rows 3-4-5-4-3). */
const HEX_ROWS = [['#d9dce3', '#f5f5f2', '#9aa0aa'], ['#4a4f58', '#2f6bff', '#233a66', '#167e86'], ['#1f5e3b', '#e0313b', '#0b0c0f', '#7a1f35', '#6a35c9'], ['#f2762e', '#f4c430', '#6f9b2e', '#c9b79c'], ['#8a5a3c', '#9fd3f2', '#ff4fa3']];
const hslHex = (h, s, l) => { s /= 100; l /= 100; const k = n => (n + h / 30) % 12, a = s * Math.min(l, 1 - l), f = n => Math.round(255 * (l - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1)))).toString(16).padStart(2, '0'); return '#' + f(0) + f(8) + f(4); };
const Theme = {
  current() { return localStorage.getItem('xdc-theme') || 'azul'; },
  accent() { return localStorage.getItem('xdc-accent') || '#ff4fa3'; },
  recent() { try { return JSON.parse(localStorage.getItem('xdc-recent-colors') || '[]').filter(c => /^#[0-9a-f]{6}$/i.test(c)).slice(0, 8); } catch { return []; } },
  set(theme, accent) {
    if (theme === 'custom') {
      accent = (accent || Theme.accent()).toLowerCase(); localStorage.setItem('xdc-accent', accent);
      localStorage.setItem('xdc-recent-colors', JSON.stringify([accent, ...Theme.recent().filter(c => c !== accent)].slice(0, 8)));
    }
    localStorage.setItem('xdc-theme', theme);
    XdcTheme.apply(theme, accent || Theme.accent());
    App.renderThemeDots?.();
    $$('[data-action="theme"]').forEach(b => b.classList.toggle('on', b.dataset.theme === theme));
    $$('.hex').forEach(b => b.classList.toggle('on', theme === 'custom' && b.dataset.hex === Theme.accent()));
    $$('.theme-card[data-action="theme-custom"]').forEach(card => { card.classList.toggle('on', theme === 'custom'); $('.prev', card)?.style.setProperty('--sw', Theme.accent()); });
  },
  /* Nas definições a janela da cor fica suspensa junto ao cartão «Personalizado»: por baixo se couber, senão por cima. */
  float(pop, card = $('.theme-card[data-action="theme-custom"]')) {
    if (!card) { pop.remove(); return; }
    if (innerWidth <= 640) { pop.style.removeProperty('left'); pop.style.removeProperty('top'); pop.style.removeProperty('max-height'); return; }
    const r = card.getBoundingClientRect(), gap = 10, edge = 12, width = pop.offsetWidth;
    const below = innerHeight - r.bottom - gap - edge, above = r.top - gap - edge, wanted = pop.scrollHeight;
    const down = below >= wanted || below >= above, room = Math.max(220, Math.min(wanted, down ? below : above));
    const beside = Math.max(below, above) < wanted;   // não cabe em cima nem em baixo: fica ao lado, com a altura do ecrã
    const left = beside ? (r.right + gap + width <= innerWidth - edge ? r.right + gap : Math.max(edge, r.left - gap - width)) : Math.min(Math.max(edge, r.left + r.width / 2 - width / 2), innerWidth - width - edge);
    const height = beside ? Math.min(wanted, innerHeight - 2 * edge) : room;
    const top = beside ? Math.min(Math.max(edge, r.top + r.height / 2 - height / 2), innerHeight - height - edge) : down ? r.bottom + gap : r.top - gap - height;
    pop.style.setProperty('left', left + 'px'); pop.style.setProperty('top', top + 'px'); pop.style.setProperty('max-height', height + 'px');
    pop.dataset.side = beside ? 'side' : down ? 'down' : 'up';
  },
  /** Fundo do tema personalizado: escuro, claro ou como o sistema. */
  setMode(mode) { localStorage.setItem('xdc-mode', mode); const t = Theme.current(); Theme.set(t === 'claro' ? 'azul' : t, Theme.accent());$$('[data-mode]').forEach(b => { const on = b.dataset.mode === mode; b.classList.toggle('active', on); b.setAttribute('aria-pressed', on); }); },
  modeSwitch() { return `<div class="mode-switch" role="group" aria-label="Fundo do tema">${[['dark', 'moon', 'Escuro'], ['light', 'sun', 'Claro'], ['auto', 'monitor', 'Automático']].map(([m, i, l]) => `<button type="button" data-mode="${m}" class="${XdcTheme.mode() === m ? 'active' : ''}" aria-pressed="${XdcTheme.mode() === m}">${icon(i)}<span>${l}</span></button>`).join('')}</div>`; },
  /** Janela de cor (paleta em hexágonos, espectro, recentes e código hex). Sem `opts` é a cor do tema do painel; com `opts`
   *  serve para outras cores (por exemplo a das páginas públicas): { id, title, note, value, mode: false, onPick(c), onClose() }. */
  picker(anchor, opts = {}) {
    const id = opts.id || 'theme-pop', own = !opts.onPick;
    if ($('#' + id)) { $('#' + id).remove(); return; }
    const pop = document.createElement('div'); pop.className = 'popover color-pop'; pop.id = id; pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', opts.title || 'Cor personalizada');
    let value = (opts.value || Theme.accent()).toLowerCase();
    const cur = own ? (Theme.current() === 'custom' ? Theme.accent() : '') : value;
    const render = tab => {
      const recent = Theme.recent(), shown = own ? (cur || value) : value;     // fora do tema: sempre a cor escolhida agora
      pop.innerHTML = `<div class="popover-head"><span class="hud-label">${esc(opts.title || 'Cor personalizada')}</span><span class="swatch-preview" data-sw="${esc(value)}"></span></div>`
        + (opts.mode === false ? '' : Theme.modeSwitch()) + `<small class="muted">${esc(opts.note || 'A cor escolhida pinta ícones, seleção e botões.')}</small>`
        + `<div class="seg-tabs" role="tablist"><button type="button" class="${tab === 'paleta' ? 'active' : ''}" data-ptab="paleta">Paleta</button><button type="button" class="${tab === 'espectro' ? 'active' : ''}" data-ptab="espectro">Espectro</button></div>`
        + (tab === 'paleta'
          ? `<div class="hex-grid">${HEX_ROWS.map(row => `<div class="hex-row">${row.map(c => `<button type="button" class="hex ${c === shown ? 'on' : ''}" data-sw="${c}" data-hex="${c}" aria-label="Cor ${c}" title="${c}"></button>`).join('')}</div>`).join('')}</div>`
          : `<div class="spectrum"><label class="field">Tom<input type="range" min="0" max="359" value="${Math.round(Theme.hue(value))}" data-hue class="hue-range"></label><div class="tone-row">${[[90, 70], [85, 62], [80, 55], [75, 48], [70, 40]].map(([s, l]) => `<button type="button" class="tone" data-tone="${s},${l}" aria-label="Variação"></button>`).join('')}</div><label class="field">Seletor do sistema<input type="color" value="${esc(value)}" data-native></label></div>`)
        + (recent.length ? `<div class="recent"><span class="hud-label">Recentes</span><div class="row">${recent.map(c => `<button type="button" class="tdot sm" data-sw="${c}" data-hex="${c}" aria-label="Cor ${c}"></button>`).join('')}</div></div>` : '')
        + `<label class="hex-input">Hex<input data-hexin class="mono" maxlength="7" value="${esc(shown.toUpperCase())}" aria-label="Código hexadecimal"></label><div class="row end"><button type="button" class="button sm primary" data-pdone>Concluir</button></div>`;
      hydrate(pop);
      if (tab === 'espectro') paintTones();
    };
    const paintTones = () => { const hue = Number($('[data-hue]', pop)?.value || 0); $$('[data-tone]', pop).forEach(b => { const [s, l] = b.dataset.tone.split(',').map(Number); const c = hslHex(hue, s, l); b.dataset.hex = c; b.style.setProperty('--sw', c); }); };
    const apply = c => { value = c; if (own) Theme.set('custom', c); else opts.onPick(c); const p = $('.swatch-preview', pop); if (p) p.style.setProperty('--sw', c); $$('.hex', pop).forEach(x => x.classList.toggle('on', x.dataset.hex === c)); };
    const pick = c => { apply(c); const i = $('[data-hexin]', pop); if (i) i.value = c.toUpperCase(); };
    const close = () => { if (!pop.isConnected) return; pop.remove(); opts.onClose?.(value); };
    render('paleta');
    const top = own && anchor.closest('.top-actions');
    if (top) top.append(pop);
    else {
      pop.classList.add('floating'); document.body.append(pop);
      const card = own ? undefined : anchor;
      let frame = 0;
      const follow = e => {
        if (!pop.isConnected) { removeEventListener('scroll', follow, true); removeEventListener('resize', follow); removeEventListener('hashchange', leave); return; }
        if (e?.target instanceof Node && pop.contains(e.target)) return;
        cancelAnimationFrame(frame); frame = requestAnimationFrame(() => Theme.float(pop, card));
      };
      const leave = () => { close(); follow(); };
      addEventListener('scroll', follow, true); addEventListener('resize', follow); addEventListener('hashchange', leave);
      requestAnimationFrame(() => Theme.float(pop, card));
    }
    pop.addEventListener('click', e => {
      const m = e.target.closest('[data-mode]'); if (m) { Theme.setMode(m.dataset.mode); return; }
      const t = e.target.closest('[data-ptab]'); if (t) { render(t.dataset.ptab); if (pop.classList.contains('floating')) { pop.style.removeProperty('max-height'); Theme.float(pop, own ? undefined : anchor); } return; }
      const b = e.target.closest('[data-hex]'); if (b) { pick(b.dataset.hex); return; }
      if (e.target.closest('[data-pdone]')) close();
    });
    pop.addEventListener('input', e => {
      if (e.target.matches('[data-hue]')) { paintTones(); pick(hslHex(Number(e.target.value), 85, 62)); }
      if (e.target.matches('[data-native]')) pick(e.target.value);
      if (e.target.matches('[data-hexin]')) { const h = e.target.value.trim().replace('#', ''); if (/^[0-9a-f]{6}$/i.test(h)) apply('#' + h.toLowerCase()); }
    });
    const opener = own ? '[data-action="theme-custom"]' : null;
    setTimeout(() => { const outside = e => { if (!pop.isConnected) { document.removeEventListener('pointerdown', outside); return; } if (!pop.contains(e.target) && !(opener ? e.target.closest(opener) : anchor.contains(e.target))) { close(); document.removeEventListener('pointerdown', outside); } }; document.addEventListener('pointerdown', outside); }, 0);
    document.addEventListener('keydown', function onEsc(e) { if (e.key === 'Escape') { close(); document.removeEventListener('keydown', onEsc); } });
  },
  hue(hex) { const n = parseInt(hex.slice(1), 16), r = (n >> 16) / 255, g = (n >> 8 & 255) / 255, b = (n & 255) / 255, mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn; if (!d) return 0; const h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; return (h * 60 + 360) % 360; },
};

/* ---------------- cor das páginas públicas («Site offline» e «Em breve») ----------------
   Uma bola com a cor atual abre a mesma janela do cabeçalho (paleta em hexágonos e espectro). Guarda sozinha, sem fechar a
   janela, um instante depois da última mudança (o espectro muda a cada movimento). */
const PageColor = {
  current(b) { return (b.page_color || (b.accent && b.accent.dark) || '#6c47ff').toLowerCase(); },
  timer: 0,
  saved: null,
  save(color, quiet) {
    clearTimeout(PageColor.timer);
    return new Promise(resolve => {
      PageColor.timer = setTimeout(async () => {
        try {
          Brand.data = await post('/branding/page-color', { color });
          PageColor.saved = color;
          if (!quiet) UI.toast(color ? 'Cor guardada: as páginas «Site offline» e «Em breve» já a usam.' : 'As páginas públicas voltam à cor da marca.', { type: 'success' });
        } catch (err) { UI.toast(err.message, { type: 'error' }); }
        resolve();
      }, quiet ? 450 : 0);
    });
  },
  open(ball) {
    const start = PageColor.current(Brand.data || {});
    Theme.picker(ball, {
      id: 'page-color-pop', title: 'Cor das páginas públicas', mode: false, value: start,
      note: 'Pinta o título, o globo e os efeitos das páginas «Site offline» e «Em breve».',
      onPick(c) {
        ball.style.setProperty('--sw', c); ball.title = c.toUpperCase();
        const label = $('span', ball); if (label) label.textContent = c.toUpperCase();
        PageColor.save(c, true);
      },
      async onClose(c) {
        if (c === start) return;
        await PageColor.save(c, true);
        UI.toast('Cor guardada: as páginas «Site offline» e «Em breve» já a usam.', { type: 'success' });
        App.rerender();
      },
    });
  },
};

/* ---------------- branding ---------------- */
/** Frases do painel que dizem «XDC Control» (ou só «XDC»): com outra marca passam a dizer o nome escolhido. O rodapé («© 2026 X DELTA CORE») e o código ficam como estão. */
const BrandText = {
  name: '', wrapped: false, obs: null,
  fix(s) {
    if (!BrandText.name || typeof s !== 'string' || !s.includes('XDC') || /XDC/i.test(BrandText.name)) return s;
    return s.replace(/(?<![\w./_-])XDC Control(?![\w./_-])/g, () => BrandText.name).replace(/(?<![\w./_@-])XDC(?![\w./_@-])/g, () => BrandText.name);
  },
  node(n) { const p = n.parentElement; if (!p || p.closest(I18N_KEEP + ',title,[data-brand-name],[data-brand-keep]')) return; const v = n.nodeValue; if (v.includes('XDC')) { const f = BrandText.fix(v); if (f !== v) n.nodeValue = f; } },
  walk(root) { const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) BrandText.node(n); },
  on(name) {
    // um nome que ainda contém «XDC» (ex.: «XDC SERVER») não se substitui: cada troca voltava a conter «XDC» e o observador repetia-a sem parar, a travar a página
    const active = name && name !== 'XDC Control' && !/XDC/i.test(name);
    BrandText.name = active ? name : '';
    if (!active) { BrandText.obs?.disconnect(); BrandText.obs = null; return; }
    // com outro idioma que não o português o tradutor corre depois (a cada imagem): a troca faz-se dentro dele, para a frase em português ainda se encontrar
    if (typeof I18n !== 'undefined' && I18n.look && !BrandText.wrapped && I18n.lang !== 'pt') {
      const base = I18n.look; BrandText.wrapped = true;
      I18n.look = s => { const r = base(s); if (r !== null && r !== undefined) return BrandText.fix(r); const f = BrandText.fix(s); return f !== s ? f : null; };
    }
    BrandText.walk(document.body);
    if (!BrandText.obs && (typeof I18n === 'undefined' || I18n.lang === 'pt')) {
      BrandText.obs = new MutationObserver(list => { for (const m of list) { if (m.type === 'characterData') BrandText.node(m.target); else m.addedNodes.forEach(n => { if (n.nodeType === 3) BrandText.node(n); else if (n.nodeType === 1) BrandText.walk(n); }); } });
      BrandText.obs.observe(document.body, { childList: true, subtree: true, characterData: true });
    }
  },
};
const Brand = {
  data: { name: 'XDC Control', subtitle: '', preset: '', logo: null, icon: null, favicon: null, wordmark: null },
  async load() { try { Brand.data = await api('/branding', { force: true }); } catch { } Brand.apply(); },
  markup(name) { const [first, ...rest] = String(name).split(' '); return `${esc(first)}${rest.length ? ` <span>${esc(rest.join(' '))}</span>` : ''}`; },
  /** Ícone da marca: o logótipo carregado, o da marca pronta ou o X original. */
  mark(d = Brand.data) { const src = d.logo || d.icon; return src ? `<img src="${esc(src)}" alt="" class="${d.logo ? '' : 'x-mark tl-mark'}">` : XMARK; },
  apply() {
    const d = Brand.data, wm = d.wordmark;
    $$('[data-brand-name]').forEach(el => el.innerHTML = Brand.markup(d.name));
    $$('[data-brand-sub]').forEach(el => { el.textContent = d.subtitle || ''; el.hidden = !d.subtitle; });
    $$('[data-brand-logo]').forEach(el => { el.innerHTML = Brand.mark(d); el.classList.toggle('has-img', !!(d.logo || d.icon)); });
    // logótipo completo (claro e escuro) no lugar do texto, quando a marca o tem
    // ecrã de entrada: com logótipo único (X + nome num só desenho) mostra-se só ele, sem o X à parte
    const big = d.lockup || wm;
    $$('[data-brand-wm]').forEach(el => { el.hidden = !big; const imgs = $$('img', el); if (big && imgs.length > 1) { imgs[0].src = big.dark; imgs[1].src = big.light; imgs[0].alt = imgs[1].alt = d.name; } });
    $$('.auth-logo [data-brand-logo]').forEach(el => { el.hidden = !!d.lockup; });
    document.documentElement.classList.toggle('brand-lockup', !!d.lockup);
    $$('[data-brand-text]').forEach(el => { el.hidden = !!wm; });
    // barra lateral: as marcas em que o ícone é a primeira letra do nome (X + «DELTA CORE») mostram o logótipo por extenso em vez do texto (CSS por data-brand)
    const side = d.lockup || wm;     // 0.9.1: com o logótipo XDC, a barra aberta mostra só ele (o X à parte fica para a barra fechada)
    $$('[data-brand-side-wm] img').forEach((img, i) => { const src = side ? (i ? side.light : side.dark) : ''; if (src && img.getAttribute('src') !== src) img.src = src; img.alt = side ? d.name : ''; });
    // a marca nunca liga a sites de terceiros
    $$('.auth-logo, .brand .brand-site').forEach(a => a.removeAttribute('href'));
    // favicon da marca (PNG ou SVG sem fundo); o iOS pede um ícone com fundo próprio (`touch`)
    $$('link[rel="icon"], link[rel="apple-touch-icon"]').forEach(l => {
      const href = d.favicon ? (l.rel === 'icon' ? d.favicon : d.touch || d.icon) : '/assets/favicon.svg';
      if (l.getAttribute('href') !== href) l.setAttribute('href', href);
      if (l.rel === 'icon') l.setAttribute('type', /\.svg(\?|$)/.test(href) ? 'image/svg+xml' : 'image/png');
    });
    // paleta da marca pronta (CSS em xdc.css); a cor personalizada do utilizador continua a mandar
    document.documentElement.dataset.brand = d.preset || '';
    document.documentElement.toggleAttribute('data-custom-brand-logo', Boolean(d.logo));
    XdcTheme.apply(Theme.current(), Theme.accent());
    BrandText.on(d.name);
    document.title = App.page && Pages[App.page] ? `${Pages[App.page].title} · ${d.name}` : d.name;
  },
};

/** Marcas prontas com pré-visualização do painel, da entrada e do monitor. */
const BRAND_CARDS = [
  { id: 'keel', key: 'xdc', name: 'Keel', sub: '', about: 'A marca padrão do Keel.', icon: '/assets/brand/keel-mark.svg', wm: null },
  { id: '', key: 'xdc', name: 'XDC Control', sub: '', about: 'A marca original do painel: azul, com o X.', icon: null, wm: null },
  // marca antiga: já não se oferece; só aparece a quem a tem aplicada (as instalações que a guardaram continuam a funcionar)
  { id: 'xdeltacore', key: 'xdeltacore', name: 'X Delta Core', sub: '', about: 'Preto, branco e dourado, com o X sem fundo seguido do nome por extenso.', icon: '/assets/brand/xdc-mark.svg', wm: '/assets/brand/xdeltacore-dark.svg', joined: true, legacy: true },
  { id: 'techlab', key: 'techlab', name: 'TechLab', sub: '', about: 'Ícone TL e logótipo TechLab em fundo escuro.', icon: '/assets/brand/tl-icon.png', wm: '/assets/brand/techlab-dark.png' },
];
const BrandGallery = {
  brand(c, wm = true) {
    const ico = `<span class="bp-ico">${c.icon ? `<img src="${esc(c.icon)}" alt="">` : XMARK}</span>`;
    return `<span class="bp-brand">${ico}${wm && c.wm ? `<img class="bp-wm" src="${esc(c.wm)}" alt="">` : `<span class="bp-txt">${Brand.markup(c.name)}</span>`}</span>`;
  },
  preview(c) {
    return `<div class="bp" aria-hidden="true"><div class="bp-app"><div class="bp-top"><i></i><i></i><i></i><b></b></div><div class="bp-side">${BrandGallery.brand(c)}<span class="bp-nav on"></span><span class="bp-nav"></span><span class="bp-nav"></span><span class="bp-nav"></span></div><div class="bp-main"><span></span><span></span><span></span></div><em class="bp-label">Painel</em></div>`
      + `<div class="bp-login">${c.wm && !c.joined ? `<img class="bp-wm" src="${esc(c.wm)}" alt="">` : BrandGallery.brand(c)}<span class="bp-field"></span><span class="bp-btn"></span><em class="bp-label">Entrada</em></div>`
      + `<div class="bp-screen">${BrandGallery.brand(c, !!c.joined)}<span class="bp-bars"><i></i><i></i><i></i><i></i><i></i><i></i></span><em class="bp-label">Monitor</em></div></div>`;
  },
  html(b) {
    const custom = !b.preset && (b.logo || b.name !== 'XDC Control' || b.subtitle);
    const cards = BRAND_CARDS.filter(c => !c.legacy || (b.preset || '') === c.id).map(c => {
      const on = !custom && (b.preset || '') === c.id;
      return `<article class="brand-card ${on ? 'on' : ''}" data-bc="${c.key}"><header><span class="bp-ico">${c.icon ? `<img src="${esc(c.icon)}" alt="">` : XMARK}</span><strong>${esc(c.name)}</strong>${c.id === 'keel' ? badge('info', 'Padrão') : ''}${on ? badge('ok', 'Em uso') : ''}</header>${BrandGallery.preview(c)}`
        + `<footer><small>${esc(c.about)}</small>${on ? `<button type="button" class="button sm" disabled>${icon('check')}Aplicada</button>` : H.btn('Aplicar', 'brand-preset', 'sparkles', 'sm primary', `data-preset="${c.id}"`)}</footer></article>`;
    }).join('');
    return `<section class="set-section" data-brand-keep><h3>Marcas prontas</h3><div class="panel set-card"><div class="brand-gallery">${cards}</div>`
      + `<div class="set-foot">${custom ? '<span class="muted">Estás a usar uma marca personalizada.</span>' : ''}${b.preset !== 'keel' ? H.btn('Repor padrão (Keel)', 'brand-preset', 'refresh', 'sm', 'data-preset="keel"') : ''}</div></div>`
      + '<p class="set-note">Cada marca muda o ícone, o logótipo (claro e escuro), o nome, o favicon, o título da página, o ecrã de entrada, o ecrã do monitor, o assunto dos alertas e o nome no autenticador de dois passos.</p></section>';
  },
};

/* ---------------- settings ---------------- */
const SETTINGS = [['geral', 'Geral', 'settings'], ['aparencia', 'Aparência e marca', 'palette'], ['ecra', 'Ecrã do servidor', 'monitor'], ['atualizacoes', 'Atualizações do painel', 'download'], ['copias', 'Cópias do painel', 'archive'], ['github', 'GitHub', 'github'], ['seguranca', 'Segurança e sessões', 'lock'], ['logs', 'Logs do sistema', 'terminal'], ['auditoria', 'Auditoria', 'shield'], ['tarefas', 'Tarefas e operações', 'clock'], ['instalacao', 'Instalação', 'server']];
const SETTINGS_GROUPS = [['Painel', ['geral', 'aparencia', 'ecra', 'atualizacoes', 'copias']], ['Acesso e segurança', ['utilizadores', 'seguranca', 'github']], ['Sistema', ['auditoria', 'instalacao']]];
const SETTINGS_ABOUT = {
  geral: ['Idioma, sessão, certificados e monitorização.', 'slate'], aparencia: ['Tema de cor, marca do painel e movimento.', 'purple'], ecra: ['Página gráfica do monitor ligado ao servidor: vistas, tema e proteção do ecrã.', 'teal'],
  atualizacoes: ['Versão instalada, novidades e canal de atualização.', 'blue'], copias: ['Instantâneos das contas, definições e projetos do painel.', 'teal'],
  utilizadores: ['Contas, funções e verificação em dois passos.', 'indigo'], seguranca: ['Sessões abertas e proteção do acesso.', 'red'], github: ['Contas ligadas para repositórios privados e atualizações.', 'slate'],
  backups: ['Cópias do servidor para outro disco e para a nuvem.', 'green'], alertas: ['Quando e para onde o painel avisa.', 'orange'],
  logs: ['Registos dos serviços do servidor.', 'slate'], auditoria: ['Quem fez o quê e quando.', 'teal'], tarefas: ['Tarefas agendadas e operações do painel.', 'blue'], instalacao: ['Onde o painel está instalado e como o manter.', 'indigo'],
};
const setNav = sec => SETTINGS_GROUPS.map(([group, ids]) => {
  const items = ids.map(id => SETTINGS.find(s => s[0] === id)).filter(Boolean);
  return `<div class="set-group"><p class="set-group-title">${group}</p>${items.map(([id, l, i]) => `<a class="vtab ${id === sec ? 'active' : ''}" href="#settings/${id}" ${id === sec ? 'aria-current="page"' : ''}><span class="set-ico ${SETTINGS_ABOUT[id]?.[1] || 'slate'}">${icon(i)}</span><span>${l}</span>${id === 'atualizacoes' && Notify.panelUpdate ? '<span class="nav-count info">1</span>' : ''}</a>`).join('')}</div>`;
}).join('');
const setHero = sec => { const [, title, ico] = SETTINGS.find(s => s[0] === sec), [about, tone] = SETTINGS_ABOUT[sec] || ['', 'slate']; return `<header class="set-hero"><span class="set-ico lg ${tone}">${icon(ico)}</span><div><h2>${title}</h2><p>${about}</p></div></header>`; };
/* lista agrupada ao estilo das definições do sistema: rótulo à esquerda, controlo à direita */
const setCard = (title, rows, footer = '', note = '') => `<section class="set-section">${title ? `<h3>${title}</h3>` : ''}<div class="panel set-card">${rows.join('')}${footer ? `<div class="set-foot">${footer}</div>` : ''}</div>${note ? `<p class="set-note">${note}</p>` : ''}</section>`;
const setRow = (label, help, control, cls = '') => `<div class="set-row ${cls}"><div class="set-label"><strong>${label}</strong>${help ? `<small>${help}</small>` : ''}</div><div class="set-control">${control}</div></div>`;
const LOG_SERVICES = ['nginx', 'postgresql', 'mariadb', 'redis-server', 'docker', 'ssh', 'fail2ban', 'cron', 'xdc-panel'];
Pages.settings = {
  title: 'Definições',
  async render(ctx) {
    const sec = SETTINGS.some(s => s[0] === ctx.id) ? ctx.id : 'geral';
    ctx.state = { sec };
    let body;
    try { body = await SettingsTabs[sec](ctx); } catch (e) { body = H.notice(esc(e.message), 'danger'); }
    return `<div class="page-head"><div><h1>Definições</h1><p>Preferências, marca, atualizações do painel, contas GitHub, segurança, registos e instalação.</p></div></div>`
      + `<div class="settings-layout"><nav class="panel vlist settings-nav" aria-label="Secções"><label class="set-search">${icon('search')}<input type="search" id="set-search" placeholder="Procurar definição" aria-label="Procurar definição"></label>${setNav(sec)}</nav><div class="stack settings-body" id="settings-body">${setHero(sec)}${body}</div></div>`;
  },
  mount(ctx) {
    const search = $('#set-search');
    if (search) search.oninput = () => {
      const q = search.value.trim().toLocaleLowerCase();
      $$('.settings-nav .set-group').forEach(group => {
        let shown = 0;
        $$('.vtab', group).forEach(a => { const id = a.getAttribute('href').split('/')[1]; const hit = !q || (a.textContent + ' ' + (I18n.t(SETTINGS_ABOUT[id]?.[0] || ''))).toLocaleLowerCase().includes(q); a.hidden = !hit; shown += hit; });
        group.hidden = !shown;
      });
    };
    const nav = $('.settings-nav'), active = $('.settings-nav .vtab.active');
    if (nav && active && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = active.offsetLeft - nav.clientWidth / 2 + active.clientWidth / 2;
    SettingsTabs[ctx.state.sec + 'Mount']?.(ctx);
  },
};
const kvRows = rows => `<div class="kv-list">${rows.filter(Boolean).map(([k, v]) => `<div><span>${k}</span><strong>${v}</strong></div>`).join('')}</div>`;
const SettingsTabs = {
  async geral() {
    const g = await api('/settings/general', { force: true });
    return `<form id="general-form" class="stack">`
      + setCard('Preferências', [
        setRow('Idioma · Language', 'Muda os textos do painel. A escolha fica guardada neste navegador.', I18n.picker()),
        setRow('Duração da sessão', 'Aplica-se a novos inícios de sessão.', `<select name="session_hours" aria-label="Duração da sessão">${[2, 4, 8, 12, 24].map(h => `<option value="${h}" ${g.session_hours === h ? 'selected' : ''}>${h} horas</option>`).join('')}</select>`),
        setRow('Email para certificados HTTPS', 'Usado pelo Let’s Encrypt em subdomínios, APIs e domínios ligados.', `<input name="acme_email" type="email" aria-label="Email para certificados HTTPS" value="${esc(g.acme_email)}" placeholder="admin@exemplo.pt">`),
      ], H.btn('Guardar', 'general-save', 'check', 'primary'))
      + `</form>`
      + setCard('Monitorização', [
        setRow('Atualização em direto (5 s)', 'Métricas e estados atualizam sozinhos.', switchBtn(!App.paused, 'pause-live', 'aria-label="Atualização em direto (5 s)"')),
        setRow('Período padrão dos gráficos', '', seg(PERIODS, App.hours, 'period', 'hours')),
        setRow('Retenção de métricas', '', '<span class="set-value">7 dias · SQLite com amostragem que preserva picos</span>'),
        setRow('Recolha', '', '<span class="set-value">métricas 5 s · processos 15 s · Git 1 min (em segundo plano)</span>'),
      ]);
  },
  aparencia() {
    const cur = Theme.current(), b = Brand.data, reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
    return setCard('Aparência', [
      setRow('Claro ou escuro', '«Automático» segue o sistema operativo (claro de dia, escuro à noite, se o tiveres assim). Vale para todas as cores.', Theme.modeSwitch()),
      setRow('Menu lateral', 'Só ícones (abre ao passar o rato) ou sempre aberto, com o nome de cada página. No telemóvel o menu abre pelo botão do topo.', seg([['rail', 'Só ícones'], ['pinned', 'Com nomes']], document.documentElement.classList.contains('side-pinned') ? 'pinned' : 'rail', 'side-menu', 'menu')),
    ], '')
      + setCard('Cor de destaque', [
      `<div class="set-block"><div class="theme-grid">${THEMES.map(([id, l, c]) => `<button class="theme-card ${id === cur ? 'on' : ''}" data-action="theme" data-theme="${id}"><span class="prev ${id === 'claro' ? 'light' : ''}" data-sw="${c}"><i></i><b></b></span>${l}</button>`).join('')}<button class="theme-card ${cur === 'custom' ? 'on' : ''}" data-action="theme-custom"><span class="prev" data-sw="${esc(Theme.accent())}"><i></i><b></b></span>Personalizado…</button></div></div>`,
    ], '', 'A cor pinta ícones, seleção, botões e gráficos. Também está disponível nos círculos do topo.')
      + setCard('Movimento e desempenho', [
        setRow('Efeitos visuais', 'Em «Leve» o painel desliga animações e desfoques: ideal para computadores antigos ou acesso remoto lento.', seg([['auto', 'Automático'], ['full', 'Completos'], ['lite', 'Leve']], XdcTheme.effects(), 'fx', 'v')),
        setRow('Animações de gráficos e transições', '', `<span class="set-value">${reduced ? 'Reduzidas (definição do sistema)' : 'Segue os efeitos visuais'}</span>`),
      ])
      + BrandGallery.html(b)
      + setCard('Marca do painel', [
        `<div class="set-block brand-editor"><div class="brand-preview"><span class="brand-x ${b.logo || b.icon ? 'has-img' : ''}">${Brand.mark(b)}</span>${b.wordmark ? `<span class="brand-name"><img class="tl-wordmark tl-wm-dark" src="${esc(b.wordmark.dark)}" alt="${esc(b.name)}"><img class="tl-wordmark tl-wm-light" src="${esc(b.wordmark.light)}" alt="${esc(b.name)}"></span>` : `<span class="brand-name"><b>${Brand.markup(b.name)}</b><small>${esc(b.subtitle || '')}</small></span>`}</div></div>`,
        setRow('Nome (barra lateral)', 'A primeira palavra fica a negrito, o resto na cor de acento. Substitui também o nome original nos textos do painel.', `<form id="brand-form"><input name="name" maxlength="28" required aria-label="Nome (barra lateral)" value="${esc(b.name)}"></form>`),
        setRow('Subtítulo', 'Texto pequeno por baixo do nome. Deixa vazio para não mostrar nenhum.', `<input form="brand-form" name="subtitle" maxlength="32" aria-label="Subtítulo" placeholder="sem subtítulo" value="${esc(b.subtitle || '')}">`),
        setRow('Logótipo', 'PNG, SVG, WebP ou JPEG até 256 KB · quadrado, fundo transparente.', `<label class="button">${icon('upload')}Carregar imagem<input type="file" accept="image/png,image/svg+xml,image/webp,image/jpeg" id="logo-file" hidden></label>${b.logo ? H.btn('Repor o símbolo original', 'logo-remove', 'refresh') : ''}`),
        setRow('Logótipo secundário', 'Usado nas páginas públicas «Em breve» e «Site offline»: é convertido em pontos animados. Usa um símbolo com fundo transparente; sem ele usa-se o símbolo da marca.', `${b.logo_secondary ? `<img class="logo2-thumb" src="${esc(b.logo_secondary)}" alt="Logótipo secundário">` : ''}<label class="button">${icon('upload')}Carregar imagem<input type="file" accept="image/png,image/svg+xml,image/webp,image/jpeg" id="logo2-file" hidden></label>${b.logo_secondary ? H.btn('Remover', 'logo2-remove', 'trash') : ''}`),
        setRow('Cor das páginas públicas', 'A cor do título, do globo e dos efeitos nas páginas «Site offline» e «Em breve». Sem escolha, usa-se a cor da marca.', `<span class="row wrap page-color"><button type="button" class="color-ball" data-action="page-color-pick" data-sw="${esc(PageColor.current(b))}" aria-haspopup="dialog" aria-label="Escolher a cor das páginas públicas (${esc(PageColor.current(b))})" title="${esc(PageColor.current(b).toUpperCase())}"><span>${b.page_color ? esc(b.page_color.toUpperCase()) : 'Cor da marca'}</span></button>${b.page_color ? H.btn('Usar a cor da marca', 'page-color', 'refresh', 'sm', 'data-color=""') : ''}<a class="button sm" href="/api/branding/page-preview" target="_blank" rel="noopener">${icon('eye')}Pré-visualizar</a></span>`),
      ], H.btn('Repor predefinições', 'brand-reset', 'refresh') + H.btn('Guardar marca', 'brand-save', 'check', 'primary'), 'O nome, o subtítulo e o logótipo aparecem na barra lateral, no ecrã de entrada, no título da página e no ecrã do monitor do servidor.');
  },
  aparenciaMount() {
    $$('#settings-body [data-mode]').forEach(b => b.onclick = () => { Theme.setMode(b.dataset.mode); App.rerender(); });
    [['#logo-file', '/branding/logo', 'Logótipo atualizado.'], ['#logo2-file', '/branding/logo2', 'Logótipo secundário guardado: as páginas «Em breve» e «Site offline» já o usam.']].forEach(([sel, url, done]) => $(sel)?.addEventListener('change', async e => {
      const file = e.target.files[0]; if (!file) return;
      if (file.size > 256 * 1024) { UI.toast('O logótipo deve ter no máximo 256 KB.', { type: 'warning' }); return; }
      const data = await new Promise(r => { const fr = new FileReader(); fr.onload = () => r(fr.result); fr.readAsDataURL(file); });
      try { Brand.data = await post(url, { data }); Brand.apply(); UI.toast(done, { type: 'success' }); App.rerender(); } catch (err) { UI.toast(err.message, { type: 'error' }); }
    }));
  },
  async ecra() {
    const s = await api('/screen', { force: true }), c = s.config;
    const opt = (list, cur, suffix = '') => list.map(v => `<option value="${esc(v)}" ${String(v) === String(cur) ? 'selected' : ''}>${esc(v)}${suffix}</option>`).join('');
    const toggle = (name, on, label) => `<label class="check"><span class="switch"><input type="checkbox" name="${name}" ${on ? 'checked' : ''}><span></span></span><span>${label}</span></label>`;
    const VIEW_LABELS = [['main', 'Página 1: visão geral (tudo o que importa)'], ['details', 'Página 2: gráficos e detalhe (núcleos, internet, discos, containers, sessões…)'], ['traffic', s.traffic_source === 'file' ? 'Página 3: visitas aos sites (XDC_SCREEN_TRAFFIC), sensores e armazenamento' : 'Página 3: visitas aos sites (registos do Nginx), sensores e armazenamento']];
    const status = s.online ? `${badge('ok', 'Em funcionamento')} <span class="muted">porta ${s.port}, só neste servidor</span>` : `${badge('warn', 'Sem resposta')} <span class="muted">no servidor: <code>sudo xdc-screen enable</code></span>`;
    const dev = s.device || {}, mons = (dev.monitors || []).map(m => `${esc(m.connector)} · ${esc(m.mode)}`).join(', ');
    const modeBadge = dev.mode === 'kiosk' ? badge('ok', 'Ecrã gráfico') : dev.mode === 'text' ? badge('warn', dev.forced_text ? 'Consola de texto (escolhida)' : 'Consola de texto') : badge('mute', 'Desativado');
    const parts = [['Script desta versão', dev.script_current], ['cage (compositor)', dev.cage], [`Navegador${dev.browser ? ' (' + esc(dev.browser) + ')' : ''}`, !!dev.browser]].map(([k, ok]) => `<span class="chip ${ok ? 'ok' : 'warn'}">${icon(ok ? 'check' : 'warning')}${k}</span>`).join(' ');
    const device = [
      setRow('Ecrã no monitor', s.needs_repair || dev.mode !== 'kiosk' ? 'O monitor ainda mostra a versão antiga ou a consola de texto. A reparação instala o Chromium e o cage, atualiza o serviço e reinicia o ecrã; demora alguns minutos.' : 'O monitor mostra esta página em ecrã inteiro.', `${modeBadge} ${dev.mode === 'kiosk' && !s.needs_repair ? '' : H.btn('Instalar ou reparar o ecrã gráfico', 'screen-repair', 'download', 'primary')}`),
      setRow('Monitor ligado', 'Lido do próprio servidor (modo que o monitor pede).', mons ? `<span class="mono">${mons}</span>` : '<span class="muted">Nenhum monitor ligado</span>'),
      setRow('Componentes', 'O que o ecrã gráfico precisa de ter instalado no servidor.', `<div class="chip-row">${parts}</div>`),
    ];
    return setCard('Estado', [
      ...device,
      setRow('Serviço do ecrã', 'Corre no próprio servidor e mostra esta página em ecrã inteiro quando há um monitor ligado. Só reage ao rato ou ao teclado para mostrar o botão «Consola».', status),
      ...(dev.service?.unstable ? [setRow('Estabilidade', `O serviço reiniciou ${dev.service.restarts} vezes e está ligado há ${Math.round((dev.service.uptime || 0) / 60)} min: o monitor pode piscar. Atualiza o painel ou usa «Reparar».`, badge('bad', 'A reiniciar'))] : []),
      setRow('Pré-visualizar', 'Abre o mesmo desenho num novo separador, com os dados reais.', `<a class="button" href="/assets/screen/index.html?src=/api/screen/status.json" target="_blank" rel="noopener">${icon('external')}Abrir pré-visualização</a>`),
    ]) + `<form id="screen-form" class="stack">`
      + setCard('Aspeto', [
        setRow('Tema de cor', s.theme_locked ? 'Fixado pela variável XDC_SCREEN_THEME no servidor.' : 'O ecrã usa a cor que escolheres aqui, independente do tema do teu navegador.', `<select name="theme" aria-label="Tema de cor" ${s.theme_locked ? 'disabled' : ''}>${THEMES.map(([id, l]) => `<option value="${id}" ${id === c.theme ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select>`),
        setRow('Idioma do ecrã', 'Por omissão segue o idioma do painel.', `<select name="lang" aria-label="Idioma do ecrã"><option value="" ${c.lang === '' ? 'selected' : ''}>Igual ao do painel</option>${Object.entries(I18N_LANGS).map(([k, l]) => `<option value="${k}" ${k === c.lang ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select>`),
        setRow('Margem de segurança', 'Afasta o conteúdo das bordas: útil em televisores que cortam a imagem.', `<select name="margin" aria-label="Margem de segurança">${[0, 1, 2, 3, 4, 5, 6].map(v => `<option value="${v}" ${v === c.margin ? 'selected' : ''}>${v === 0 ? 'Nenhuma' : v + ' %'}</option>`).join('')}</select>`),
      ])
      + setCard('Páginas', [
        `<div class="set-block">${VIEW_LABELS.map(([id, l]) => toggle('view_' + id, c.views.includes(id), l)).join('')}</div>`,
        setRow('Trocar de página a cada', 'Com as duas páginas ligadas, o ecrã alterna sozinho.', `<select name="rotate" aria-label="Trocar de página a cada">${[5, 8, 10, 15, 20, 30].map(v => `<option value="${v}" ${v === c.rotate ? 'selected' : ''}>${v} segundos</option>`).join('')}</select>`),
        setRow('Passar de página a cada', 'Listas compridas mostram-se por páginas, sem barras de deslocação.', `<select name="page" aria-label="Passar de página a cada">${[3, 5, 8, 12, 20].map(v => `<option value="${v}" ${v === c.page ? 'selected' : ''}>${v} segundos</option>`).join('')}</select>`),
      ], '', 'Quando algo falha (um site em baixo, um certificado a expirar, o disco quase cheio), aparece uma faixa vermelha em todas as vistas.')
      + setCard('Proteção do ecrã e privacidade', [
        setRow('Deslocar o desenho', 'Move-o uns milímetros de vez em quando para não marcar ecrãs OLED ou de plasma.', toggle('shift', c.shift, 'Ativado')),
        setRow('Esconder parte dos IPs', 'Mostra 203.0.113.• em vez do endereço completo de quem se liga ao servidor.', toggle('mask_ips', c.mask_ips, 'Ativado')),
        setRow('Escurecer à noite', 'Baixa o brilho entre estas horas.', `${toggle('dim_enabled', c.dim_enabled, 'Ativado')}<div class="row wrap"><input type="time" name="dim_from" value="${esc(c.dim_from)}" aria-label="Escurecer a partir das"><span class="muted">até</span><input type="time" name="dim_to" value="${esc(c.dim_to)}" aria-label="Escurecer até às"></div>`),
        setRow('Brilho à noite', '', `<select name="dim_level" aria-label="Brilho à noite">${[25, 40, 55, 70, 85, 100].map(v => `<option value="${v}" ${v === c.dim_level ? 'selected' : ''}>${v} %</option>`).join('')}</select>`),
      ], H.btn('Repor predefinições', 'screen-reset', 'refresh') + H.btn('Guardar', 'screen-save', 'check', 'primary'), 'As alterações chegam ao monitor em poucos segundos, sem reiniciar.')
      + `</form>`;
  },
  async atualizacoes() {
    const [p, creds] = await Promise.all([api('/panel', { force: true }), GitCheck.load(true)]);
    const u = p.update, c = u.config, cmp = u.compare;
    const status = u.error ? H.notice(`<strong>Não foi possível verificar o repositório.</strong> ${esc(u.error)}`, 'danger', 'github')
      : u.available ? `<div class="update-card"><div class="row">${H.tile('download', 'info', 'lg')}<div class="grow2"><h2>${u.latest.tag ? `Versão ${esc(u.latest.tag)} disponível` : cmp ? `${cmp.ahead_by} ${cmp.ahead_by === 1 ? 'commit novo' : 'commits novos'}` : 'Commit mais recente diferente do instalado'}</h2><p class="muted"><code>${esc(u.latest.sha.slice(0, 7))}</code> · ${esc(u.latest.message)} · ${esc(u.latest.author || '')} ${u.latest.date ? '· ' + fmt.ago(Date.parse(u.latest.date) / 1000) : ''}</p></div><div class="row wrap">${u.dismissed ? badge('mute', 'Recusada') : ''}${H.btn('Agora não', 'panel-dismiss', '', '', `data-sha="${u.latest.sha}"`)}${H.btn('Atualizar o painel', 'panel-update', 'download', 'primary', `data-sha="${u.latest.sha}" ${u.can_apply ? '' : 'disabled title="Disponível no servidor Linux com o serviço instalado"'}`)}</div></div>${cmp?.commits?.length ? `<div class="changelog">${cmp.commits.map(x => `<div class="commit-row">${icon('commit')}<code>${esc(x.sha.slice(0, 7))}</code><span class="grow2 truncate">${esc(x.message)}</span><small class="muted">${esc(x.author || '')} · ${x.date ? fmt.ago(Date.parse(x.date) / 1000) : ''}</small></div>`).join('')}</div>` : ''}${u.can_apply ? '' : H.notice('A instalação automática só corre no servidor Linux com o painel instalado como serviço (systemd). Aqui vês a proposta, mas não é aplicada.', 'warning')}</div>`
      : `<div class="row">${H.tile('check-circle', 'ok', 'lg')}<div><h2>O painel está atualizado</h2><p class="muted">${u.latest ? `Último commit <code>${esc(u.latest.sha.slice(0, 7))}</code> · ${esc(u.latest.message)}` : 'Sem informação do repositório.'}</p></div></div>`;
    return `<section class="panel pad stack"><div class="row"><div class="grow2"><h2>Estado da instalação</h2></div>${H.btn('Verificar agora', 'panel-check', 'refresh', 'sm')}</div>${kvRows([['Versão instalada', `<strong>v${esc(p.version)}</strong>` + (u.current ? ` <code>${esc(u.current.slice(0, 12))}</code>` : ' <span class="faint">sem registo de commit (instalação manual)</span>')], ['Repositório', `<a class="section-link" href="${esc(c.repository.replace(/\.git$/, ''))}" target="_blank" rel="noopener">${esc(c.repository.replace('https://github.com/', ''))} ${icon('external')}</a> · <code>${esc(c.channel === "stable" ? "estável" : c.branch)}</code>`], ['Última verificação', u.checked ? fmt.ago(u.checked) : '—'], ['Pasta do painel', `<code>${esc(u.root)}</code>`]])}</section>`
      + `<section class="panel pad stack">${status}</section>`
      + `<section class="panel pad stack"><div><h2>Canal de atualização</h2><p class="muted">A instalação automática é opcional. O Keel usa o canal configurado e conserva a cópia e o restauro da atualização manual.</p></div><form class="form-grid" id="update-form"><label class="field wide">Repositório<input name="repository" value="${esc(c.repository)}" spellcheck="false"></label><label class="field">Origem<select name="channel"><option value="branch" ${c.channel !== "stable" ? "selected" : ""}>Commits da branch</option><option value="stable" ${c.channel === "stable" ? "selected" : ""}>Versões estáveis do GitHub</option></select></label><label class="field">Branch<input name="branch" value="${esc(c.branch)}" spellcheck="false"></label><label class="field">Conta GitHub<select name="credential"><option value="">Repositório público</option>${creds.map(x => `<option value="${esc(x.id)}" ${x.id === c.credential ? 'selected' : ''}>${esc(x.label)} · @${esc(x.login)}</option>`).join('')}</select></label><label class="field">Verificar a cada<select name="interval">${[[5, '5 minutos'], [15, '15 minutos'], [30, '30 minutos'], [60, '1 hora'], [360, '6 horas'], [1440, '1 dia']].map(([v, l]) => `<option value="${v}" ${c.interval === v ? 'selected' : ''}>${l}</option>`).join('')}</select></label><label class="check field"><span class="switch"><input type="checkbox" name="auto_check" ${c.auto_check ? 'checked' : ''}><span></span></span><span>Verificar automaticamente e notificar</span></label><label class="check field"><span class="switch"><input type="checkbox" name="auto_install" ${c.auto_install ? 'checked' : ''}><span></span></span><span>Instalar automaticamente</span></label><div class="wide row end">${H.btn('Guardar canal', 'update-config', 'check', 'primary')}</div></form></section>`
      + `<section class="panel"><div class="panel-head"><div><h2>Cópias de segurança do painel</h2><p>Criadas antes de cada atualização (mantém as 3 mais recentes).</p></div></div>${UI.table({ id: 'panel-backups', rows: u.backups, search: false, footer: false, columns: [{ key: 'name', label: 'Cópia', render: b => `<code>${esc(b.name)}</code>` }, { key: 'size', label: 'Tamanho', align: 'right', render: b => fmt.bytes(b.size) }, { key: 'created', label: 'Criada', render: b => fmt.ago(b.created) }, { label: '', sort: false, align: 'right', render: b => `<button class="button tiny" data-action="panel-rollback" data-name="${esc(b.name)}" ${u.can_apply ? '' : 'disabled'}>${icon('refresh')}Repor</button>` }], empty: H.empty('Sem cópias', 'A primeira cópia é criada na próxima atualização.', 'download') })}</section>`;
  },
  async github() {
    const creds = await GitCheck.load(true);
    return `<section class="panel"><div class="panel-head"><div><h2>Contas GitHub ligadas</h2><p>Usadas para repositórios privados, verificação de commits e atualizações automáticas. Os tokens ficam só no servidor.</p></div>${H.btn('Ligar conta', 'git-connect', 'plus', 'primary sm')}</div>${UI.table({ id: 'git-creds', rows: creds, search: false, footer: false, columns: [
      { key: 'label', label: 'Conta', render: c => `<span class="table-name">${H.tile('github', 'info', 'sm')}<span><strong>${esc(c.label)}</strong><small>@${esc(c.login)} · ${esc(c.kind)}</small></span></span>` },
      { key: 'expires', label: 'Validade', render: c => c.expires ? esc(c.expires) : '<span class="faint">sem data</span>' },
      { key: 'used_by', label: 'Em uso por', sort: false, render: c => c.used_by.length ? c.used_by.map(([k, i]) => `<span class="badge plain">${esc(k)} · ${esc(i)}</span>`).join(' ') : '<span class="faint">nada</span>' },
      { key: 'created', label: 'Ligada', render: c => fmt.ago(c.created) },
      { label: '', sort: false, align: 'right', render: c => `<button class="button tiny danger" data-action="git-remove" data-id="${esc(c.id)}" data-label="${esc(c.label)}" ${c.used_by.length ? 'disabled title="Em uso"' : ''}>${icon('trash')}Remover</button>` },
    ], empty: H.empty('Nenhuma conta ligada', 'Repositórios públicos funcionam sem conta. Para privados, liga uma conta com um token de leitura.', 'github') })}</section>`
      + `<section class="panel pad stack"><h2>Como criar o token</h2><div class="plan-list">${[['GitHub → Settings → Developer settings → Fine-grained tokens', 'Gera um token novo com validade definida.'], ['Repository access', 'Escolhe apenas os repositórios que o painel deve ler.'], ['Permissions', '<code>Contents: Read-only</code> e <code>Metadata: Read-only</code>.'], ['Cola o token aqui', 'O painel valida-o no GitHub e guarda-o cifrado pelo sistema de ficheiros (pasta de dados 0700).']].map(([t, d], i) => `<div class="plan-step done"><b>${i + 1}</b><div><strong>${t}</strong><small>${d}</small></div></div>`).join('')}</div></section>`;
  },
  logs(ctx) {
    const service = ctx.params.get('service') || 'xdc-panel';
    const sites = App.sites.filter(s => s.runtime === 'node').map(s => 'xdc-site-' + s.id);
    return `<section class="panel"><div class="panel-head wrap"><div class="row wrap"><select id="log-service" aria-label="Serviço">${[...LOG_SERVICES, ...sites].map(s => `<option ${s === service ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select><div class="search">${icon('search')}<input type="search" id="log-filter" placeholder="Filtrar linhas…" aria-label="Filtrar linhas"></div><div class="chips"><button class="chip" data-level="error">Erros</button><button class="chip" data-level="warn">Avisos</button></div></div><div class="row"><label class="check"><span class="switch"><input type="checkbox" id="log-auto"><span></span></span><small>Auto 10 s</small></label><button class="icon-button" data-action="load-logs" aria-label="Atualizar">${icon('refresh')}</button><button class="icon-button" data-action="copy-log" aria-label="Copiar">${icon('copy')}</button><button class="icon-button" data-action="download-log" aria-label="Descarregar">${icon('download')}</button></div></div><div class="log-wrap"><pre class="log" id="system-log">A carregar…</pre><small class="faint" id="log-meta"></small></div></section>`;
  },
  logsMount(ctx) {
    let raw = '', levelFilter = '';
    const show = () => {
      const q = ($('#log-filter')?.value || '').toLowerCase(), pre = $('#system-log'); if (!pre) return;
      const lines = raw.split('\n').filter(l => (!q || l.toLowerCase().includes(q)) && (!levelFilter || (levelFilter === 'error' ? /error|erro|fail|crit|fatal/i.test(l) : /warn|aviso/i.test(l))));
      pre.innerHTML = lines.map(l => { const m = l.match(/^(\S+T\S+|\w{3} \d+ [\d:]+)(.*)$/); const b = m ? `<span class="l-time">${esc(m[1])}</span>${esc(m[2])}` : esc(l); return /error|erro|fail|crit|fatal/i.test(l) ? `<span class="l-err">${b}</span>` : /warn|aviso/i.test(l) ? `<span class="l-warn">${b}</span>` : b; }).join('\n') || '<span class="faint">Sem linhas.</span>';
      setText('#log-meta', `${lines.length} de ${raw ? raw.split('\n').length : 0} linhas · ${$('#log-service').value} · ${new Date().toLocaleTimeString(LOCALE)}`);
    };
    const load = async () => { try { raw = (await api('/logs?service=' + encodeURIComponent($('#log-service').value), { force: true })).log || ''; show(); const pre = $('#system-log'); if (pre) pre.scrollTop = pre.scrollHeight; } catch (e) { UI.toast(e.message, { type: 'error' }); } };
    SettingsTabs.logState = { load, raw: () => raw };
    $('#log-service').onchange = e => { history.replaceState(null, '', '#' + (App.page === 'monitoring' ? 'monitoring' : 'settings') + '/logs?service=' + encodeURIComponent(e.target.value)); load(); };
    $('#log-filter').oninput = debounce(show, 120);
    $$('[data-level]').forEach(b => b.onclick = () => { levelFilter = levelFilter === b.dataset.level ? '' : b.dataset.level; $$('[data-level]').forEach(x => x.classList.toggle('active', x.dataset.level === levelFilter)); show(); });
    ctx.every(10000, () => { if ($('#log-auto')?.checked) load(); });
    load();
  },
  async auditoria() {
    const data = await api('/audit'); SettingsTabs.audit = data;
    return `<section class="panel"><div class="panel-head"><div><h2>Auditoria</h2><p>Todas as ações administrativas, com data e detalhe.</p></div>${H.btn('Exportar tudo (CSV)', 'export-audit', 'download', 'sm')}</div>${UI.table({ id: 'audit', rows: data, pageSize: 25, sort: ['time', 'desc'], searchKeys: a => [a.action, a.detail, a.actor], filters: { get: a => a.action.split('.')[0], options: [...new Set(data.map(a => a.action.split('.')[0]))].map(a => ({ value: a, label: a })) }, columns: [
      { key: 'time', label: 'Data', render: a => `<span class="nowrap">${esc(fmt.date(a.time))}</span><small>${fmt.ago(a.time)}</small>` },
      { key: 'actor', label: 'Ator', render: a => `<span class="badge plain">${esc(a.actor)}</span>` },
      { key: 'action', label: 'Ação', render: (a, q) => `<strong class="mono">${highlight(a.action, q)}</strong>` },
      { key: 'detail', label: 'Detalhe', render: (a, q) => `<span class="break">${highlight(a.detail, q)}</span>` },
    ], empty: H.empty('Sem eventos', 'As ações administrativas ficam registadas aqui.', 'shield') })}</section>`;
  },
  async tarefas() {
    const [timers, jobs] = await Promise.all([api('/timers').catch(() => []), api('/jobs')]);
    return `<section class="panel"><div class="panel-head"><div><h2>Tarefas agendadas</h2><p>Timers systemd: backups, renovação de certificados, limpezas.</p></div></div>${UI.table({ id: 'timers', rows: timers, footer: false, columns: [
      { key: 'name', label: 'Timer', render: (t, q) => `<strong class="mono">${highlight(t.name, q)}</strong><small>${esc(t.description || '')}</small>` },
      { key: 'next', label: 'Próxima execução', render: t => t.next ? `<span class="nowrap">${esc(fmt.date(t.next))}</span>` : '—' },
      { key: 'last', label: 'Última', render: t => t.last ? `<span class="nowrap">${esc(fmt.date(t.last))}</span><small>${fmt.ago(t.last)}</small>` : '—' },
      { key: 'active', label: 'Estado', render: t => badge(t.active ? 'ok' : 'mute', t.active ? 'Ativo' : 'Inativo') },
      { label: '', sort: false, align: 'right', render: t => switchBtn(t.active, 'timer-toggle', `data-name="${esc(t.name)}" aria-label="Ativar ${esc(t.name)}"`) },
    ], empty: H.empty('Sem timers', 'Os timers systemd aparecem num servidor Linux.', 'clock') })}</section>`
      + `<section class="panel"><div class="panel-head"><div><h2>Operações do painel</h2><p>Deploys, instalações, certificados, backups e atualizações.</p></div></div>${jobsTable('jobs', jobs)}</section>`;
  },
  tarefasMount(ctx) { ctx.every(4000, async () => { try { UI.updateTable('jobs', await api('/jobs')); } catch { } }); },
  async copias() {
    const d = await api('/panel/snapshots', { force: true });
    return `<section class="panel"><div class="panel-head"><div><h2>Cópias do painel</h2><p>Contas, definições, projetos, domínios e a chave de cifra. Criam-se à mão e automaticamente antes de cada atualização do painel (ficam as ${d.keep} mais recentes).</p></div><div class="row">${H.btn('Criar cópia', 'snap-new', 'archive', 'primary sm')}</div></div>`
      + (d.snapshots.length ? UI.table({ id: 'snaps', rows: d.snapshots, search: false, footer: false, columns: [
        { key: 'name', label: 'Cópia', render: s => `<span class="table-name">${H.tile('archive', s.encrypted ? 'ok' : 'info', 'sm')}<span><strong>${esc(s.reason.replace(/-/g, ' '))}</strong><small class="mono">${esc(s.name)}</small></span></span>` },
        { key: 'created', label: 'Criada', render: s => fmt.ago(s.created) },
        { key: 'size', label: 'Tamanho', align: 'right', render: s => fmt.bytes(s.size) },
        { key: 'encrypted', label: 'Proteção', render: s => s.encrypted ? badge('ok', 'Cifrada') : badge('mute', 'Sem palavra-passe') },
        { label: '', sort: false, align: 'right', render: s => `<span class="row-actions"><a class="icon-button" href="/api/panel/snapshots/${encodeURIComponent(s.name)}/download" aria-label="Descarregar" title="Descarregar">${icon('download')}</a><button class="icon-button" data-action="snap-restore" data-name="${esc(s.name)}" data-enc="${s.encrypted ? 1 : 0}" aria-label="Restaurar" title="Restaurar">${icon('refresh')}</button><button class="icon-button danger" data-action="snap-del" data-name="${esc(s.name)}" aria-label="Apagar" title="Apagar">${icon('trash')}</button></span>` },
      ] }) : `<div class="panel-body">${H.empty('Ainda não há cópias', 'Cria a primeira agora: demora segundos e podes descarregá-la para guardar fora do servidor.', 'archive', H.btn('Criar cópia', 'snap-new', 'archive', 'primary'))}</div>`)
      + H.notice('As cópias contêm a chave de cifra dos segredos. Guarda os ficheiros descarregados em local seguro, ou cria-os com palavra-passe para ficarem cifrados.', 'warning', 'lock') + `</section>`;
  },
  async seguranca() {
    const [sessions, fw, access] = await Promise.all([api('/sessions'), api('/firewall').catch(() => ({ engine: null, active: false, jails: [] })), api('/panel/access', { force: true }).catch(() => null)]);
    const tunnel = access?.tunnel_only !== false, port = access?.port || 8095;
    const accessCard = !access ? '' : `<section class="panel pad access-card"><div class="access-state">${H.tile(tunnel ? 'lock' : 'globe', tunnel ? 'ok' : 'warn', 'lg')}<div><h2>Acesso ao painel</h2><p class="muted">${tunnel ? 'O painel só abre por túnel SSH (port forwarding). Quem não tem SSH ao servidor nem vê o ecrã de login.' : 'O painel aceita ligações diretas pela rede. O login é sempre pedido, mas a palavra-passe viaja sem cifra se não usares HTTPS.'}</p></div>${badge(tunnel ? 'ok' : 'warn', tunnel ? 'Só por túnel SSH' : 'Acesso direto permitido')}</div>`
      + `<div class="access-modes" role="group" aria-label="Modo de acesso">`
      + `<button type="button" class="access-mode" data-action="access-set" data-tunnel="1" aria-pressed="${tunnel}"><strong>${icon('lock')}Só por túnel SSH ${tunnel ? badge('ok', 'Ativo') : badge('info', 'Recomendado')}</strong><small>Máxima segurança. A porta ${port} nem responde a quem vem da rede; só o próprio servidor (o túnel) a alcança.</small></button>`
      + `<button type="button" class="access-mode" data-action="access-set" data-tunnel="0" aria-pressed="${!tunnel}"><strong>${icon('globe')}Acesso direto ${!tunnel ? badge('warn', 'Ativo') : ''}</strong><small>Abre o painel em <code>http://IP:${port}</code> ou atrás de um domínio com HTTPS. Pede sempre login; usa HTTPS e restringe o teu IP na firewall.</small></button></div>`
      + (access.forced_open ? H.notice('A variável <code>XDC_ALLOW_REMOTE=1</code> está definida no servidor e ignora esta opção.', 'warning') : '')
      + (!access.bind_loopback ? '' : H.notice(`O serviço está a escutar só em <code>${esc(access.bind)}</code>. Para permitir acesso direto define <code>XDC_BIND=0.0.0.0</code> em <code>/etc/xdc-panel/panel.env</code> e reinicia o serviço (<code>sudo systemctl restart xdc-panel</code>).`, 'info'))
      + `<details class="disclose"${tunnel ? ' open' : ''}><summary><span>Como abrir o túnel (port forwarding)</span><small class="muted">no teu computador</small></summary><div class="access-how"><p class="muted">Corre isto no terminal do teu computador, deixa-o aberto e abre o painel no navegador:</p><pre class="code">${esc(`ssh -L ${port}:127.0.0.1:${port} utilizador@IP-DO-SERVIDOR`)}</pre><p class="muted">Depois abre <code>http://127.0.0.1:${port}</code>. No Windows podes usar o PowerShell, o Terminal ou o PuTTY (Connection → SSH → Tunnels).</p></div></details></section>`;
    return accessCard + `<div class="statusbar panel" role="group">${[['Sessões ativas', sessions.length, 'users', 'info'], ['Firewall', fw.engine ? (fw.active ? 'Ativa' : 'Inativa') : 'Ausente', 'shield', fw.active ? 'ok' : 'warn'], ['Fail2ban', fw.jails.length ? fw.jails.length + ' jails' : 'Inativo', 'lock', fw.jails.length ? 'ok' : 'warn'], ['Cookie', 'HttpOnly · CSRF', 'key', 'ok']].map(([k, v, i, t]) => `<div class="sb-item"><small>${k}</small><strong class="${t === 'bad' ? 'bad' : t === 'warn' ? 'warn' : ''}" data-tween>${v}</strong></div>`).join('')}</div>`
      + `<section class="panel pad stack"><div><h2>Palavra-passe do administrador</h2><p class="muted">Ao alterar, as outras sessões são terminadas.</p></div><form class="form-grid" id="password-form"><label class="field">Palavra-passe atual<input type="password" name="current" autocomplete="current-password" required></label><label class="field">Nova palavra-passe<input type="password" name="new" autocomplete="new-password" minlength="12" required><span class="help">Pelo menos 12 caracteres.</span></label><label class="field">Confirmar nova<input type="password" name="confirm" autocomplete="new-password" minlength="12" required></label><div class="wide row end">${H.btn('Alterar palavra-passe', 'password-save', 'lock', 'primary')}</div></form></section>`
      + `<section class="panel"><div class="panel-head"><div><h2>Sessões</h2><p>Termina as que não reconheces.</p></div></div>${UI.table({ id: 'sessions', rows: sessions, search: false, footer: false, columns: [
        { key: 'agent', label: 'Dispositivo', render: s => `<strong>${esc(/Mobile|Android|iPhone/.test(s.agent || '') ? 'Telemóvel' : 'Computador')} · ${esc((s.agent || '').match(/(Edg|Chrome|Firefox|Safari)\/[\d.]+/)?.[0] || 'navegador')}</strong>${s.current ? ' ' + badge('info', 'Esta sessão') : ''}` },
        { key: 'ip', label: 'IP', render: s => `<span class="mono">${esc(s.ip || '—')}</span>` },
        { key: 'created', label: 'Início', render: s => s.created ? fmt.ago(s.created) : '—' },
        { key: 'expires', label: 'Expira', render: s => fmt.date(s.expires) },
        { label: '', sort: false, align: 'right', render: s => s.current ? '' : `<button class="button tiny danger" data-action="session-end" data-id="${esc(s.id)}">Terminar</button>` },
      ] })}</section>`
      + `<section class="panel pad stack"><h2>Proteções ativas</h2>${kvRows([['Content-Security-Policy', 'scripts e estilos apenas do próprio painel'], ['Origem dos pedidos', 'verificada em todas as escritas'], ['Limite de tentativas', '10 por IP a cada 15 min (login e palavra-passe)'], ['Operações', 'fila única, auditadas, com confirmação'], ['Segredos', 'tokens GitHub, Cloudflare e chaves de API nunca voltam ao navegador'], ['Firewall', `<a class="section-link" href="#network/fw">Gerir regras e recomendações</a>`]])}</section>`;
  },
  async instalacao() {
    const p = await api('/panel').catch(() => ({ version: '—', data: '—', update: { config: { repository: 'https://github.com/X-Delta-Core/xdc-keel.server.git', branch: 'main' } } }));
    const repo = p.update.config.repository, raw = repo.replace('https://github.com/', 'https://raw.githubusercontent.com/').replace(/\.git$/, '') + '/' + p.update.config.branch + '/scripts/install.sh';
    return `<section class="panel pad stack"><div class="row">${H.tile('server', 'info', 'lg')}<div><h2>XDC Control v${esc(p.version)}</h2><p class="muted">Dados em <code>${esc(p.data)}</code></p></div></div></section>`
      + `<section class="panel pad stack"><h2>Instalar num servidor novo</h2><p class="muted">O instalador obtém o código do GitHub, prepara Python, venv, pastas com permissões restritas, o serviço systemd e o token de primeira instalação. Não instala nem substitui o servidor web.</p><pre class="code">${esc(`# Num servidor Linux com systemd (Ubuntu/Debian/Fedora/Arch)
curl -fsSL ${raw} | sudo bash

# ou a partir de um clone
git clone ${repo} xdc-src && cd xdc-src && sudo bash scripts/install.sh

# Token para criar o administrador
sudo cat /var/lib/xdc-panel/setup-token`)}</pre>${H.notice('Exposição pública: usa <code>scripts/nginx-panel.conf.example</code> com HTTPS e define <code>XDC_ORIGIN</code> e <code>XDC_SECURE_COOKIE=1</code> em /etc/xdc-panel/panel.env.')}</section>`
      + `<section class="panel pad stack"><h2>Atualizações</h2><p class="muted">As atualizações chegam pelo canal configurado em <a class="section-link" href="#settings/atualizacoes">Atualizações do painel</a>: o painel deteta commits novos, propõe a atualização e só instala depois de aceitares.</p><pre class="code">${esc(`# Atualização manual equivalente
sudo bash -c "cd /tmp && curl -fsSL ${raw} | bash"`)}</pre></section>`
      + `<section class="panel pad stack"><h2>Reiniciar a primeira instalação</h2><p class="muted">Remove administradores e sessões e gera um token novo. Sites, APIs, domínios e definições são mantidos.</p><pre class="code">${esc('sudo XDC_DATA=/var/lib/xdc-panel /opt/xdc-panel/.venv/bin/python -m server.reset --yes')}</pre></section>`;
  },
};

/* ---------------- panel update proposal (banner + dialog) ---------------- */
const PanelUpdate = {
  async review(sha) {
    const p = await api('/panel', { force: true }); const u = p.update;
    if (!u.latest || (sha && u.latest.sha !== sha)) { UI.toast('A proposta mudou; revê a versão mais recente.', { type: 'warning' }); App.go('settings/atualizacoes'); return; }
    const cmp = u.compare;
    UI.confirm({
      title: 'Atualizar o XDC Control', icon: 'download', confirmLabel: 'Atualizar agora', eyebrow: 'Atualização do painel',
      message: `Instalar <code>${esc(u.latest.sha.slice(0, 7))}</code> · ${esc(u.latest.message)}${cmp ? ` (${cmp.ahead_by} commit${cmp.ahead_by === 1 ? '' : 's'})` : ''}.`,
      details: ['É criada uma cópia de segurança da versão atual.', 'Se a nova versão falhar a verificação, a anterior é reposta automaticamente.', 'O serviço reinicia; a página volta a ligar sozinha em poucos segundos.', ...(cmp?.commits || []).slice(0, 6).map(c => `<code>${esc(c.sha.slice(0, 7))}</code> ${esc(c.message)}`)],
      action: () => post('/panel/update', { sha: u.latest.sha }),
    }).then(r => { if (r?.job_id) { Jobs.track(r.job_id, 'Atualizar o painel'); Jobs.open(r.job_id); PanelUpdate.awaitRestart(r.job_id); } });
  },
  async awaitRestart(jobId) {
    for (let i = 0; i < 120; i++) {
      await new Promise(r => setTimeout(r, 2500));
      try { const jobs = await api('/jobs', { force: true }); const j = jobs.find(x => x.id === jobId); if (j?.status === 'failed') return; if (j?.status !== 'success') continue; }
      catch { continue; }
      UI.toast('O painel está a reiniciar com a nova versão…', { type: 'info', duration: 0 });
      await new Promise(r => setTimeout(r, 4000));
      for (let k = 0; k < 60; k++) { try { const r = await fetch('/api/health', { cache: 'no-store' }); if (r.ok) { location.reload(); return; } } catch { } await new Promise(r => setTimeout(r, 2000)); }
      return;
    }
  },
};

Object.assign(ACTIONS, {
  theme: el => Theme.set(el.dataset.theme),
  'theme-custom': el => Theme.picker(el),
  'load-logs': () => SettingsTabs.logState?.load(),
  'copy-log': () => copyText(SettingsTabs.logState?.raw() || ''),
  'download-log': () => downloadFile(SettingsTabs.logState?.raw() || '', `xdc-${$('#log-service')?.value || 'log'}-${new Date().toISOString().slice(0, 19)}.log`),
  'export-audit': () => { const a = document.createElement('a'); a.href = '/api/audit/export'; a.download = ''; document.body.append(a); a.click(); a.remove(); UI.toast('Exportação completa da auditoria iniciada.', { type: 'success' }); },
  'timer-toggle': el => operation({ title: (el.classList.contains('on') ? 'Desativar ' : 'Ativar ') + el.dataset.name, confirmLabel: el.classList.contains('on') ? 'Desativar' : 'Ativar', icon: 'clock', message: `Alterar o timer <code>${esc(el.dataset.name)}</code>.`, request: () => post(`/timers/${encodeURIComponent(el.dataset.name)}/${el.classList.contains('on') ? 'disable' : 'enable'}`) }),
  'snap-new': () => UI.form({
    title: 'Criar cópia do painel', icon: 'archive', submitLabel: 'Criar cópia',
    intro: H.notice('Guarda a base de dados do painel, a chave de cifra e a marca. Opcionalmente inclui os ficheiros partilhados dos sites (envios e uploads, sem releases nem node_modules).', ''),
    values: { include_sites: false },
    fields: [{ name: 'include_sites', label: 'Incluir os ficheiros partilhados dos sites', type: 'switch', wide: true, help: 'Ficheiros com mais de 200 MB ficam de fora.' }, { name: 'passphrase', label: 'Palavra-passe da cópia (opcional)', type: 'password', wide: true, help: 'Se definires uma, a cópia fica cifrada e vais precisar dela para restaurar. Mínimo 8 caracteres.' }],
    async onSubmit(v) { const r = await post('/panel/snapshots', { include_sites: !!v.include_sites, passphrase: v.passphrase || '' }); if (r.job_id) { Jobs.track(r.job_id, 'Cópia do painel'); Jobs.open(r.job_id); } App.refreshSoon(); },
  }),
  'snap-restore': el => UI.form({
    title: 'Restaurar cópia', icon: 'refresh', submitLabel: 'Restaurar e reiniciar o painel',
    intro: H.notice('<strong>Substitui os dados atuais</strong> (contas, definições, projetos) pelos da cópia. O estado atual é guardado antes, o painel reinicia e tens de iniciar sessão com a conta que existia na cópia.', 'warning'),
    fields: el.dataset.enc === '1' ? [{ name: 'passphrase', label: 'Palavra-passe da cópia', type: 'password', required: true, wide: true }] : [],
    async onSubmit(v) { const r = await post(`/panel/snapshots/${encodeURIComponent(el.dataset.name)}/restore`, { passphrase: v.passphrase || '' }); if (r.job_id) { Jobs.track(r.job_id, 'Restaurar cópia'); Jobs.open(r.job_id); } },
  }),
  'snap-del': el => operation({ title: 'Apagar cópia', danger: true, icon: 'trash', confirmLabel: 'Apagar', message: `<code>${esc(el.dataset.name)}</code> é apagada do servidor.`, request: () => api('/panel/snapshots/' + encodeURIComponent(el.dataset.name), { method: 'DELETE' }), success: 'Cópia apagada.' }),
  'access-set': async el => {
    const want = el.dataset.tunnel === '1', now = (await api('/panel/access', { force: true })).tunnel_only;
    if (want === now) return;
    if (want) {
      const direct = !(await api('/panel/access', { force: true })).via_tunnel;
      return operation({ title: 'Exigir túnel SSH', icon: 'lock', confirmLabel: 'Exigir túnel', message: direct ? 'Estás a usar uma ligação direta: depois de confirmar esta sessão deixa de funcionar. Abre primeiro o túnel SSH e acede por <code>http://127.0.0.1:8095</code>.' : 'O painel deixa de responder a ligações diretas pela rede.', request: () => post('/panel/access', { tunnel_only: true }), success: 'Acesso só por túnel SSH ativo.', after: () => App.rerender() });
    }
    return UI.form({
      title: 'Permitir acesso direto', icon: 'globe', submitLabel: 'Permitir acesso direto',
      intro: H.notice('O painel passa a abrir em <code>http://IP-DO-SERVIDOR:PORTA</code>. O login continua a ser pedido sempre, mas sem HTTPS a palavra-passe viaja sem cifra. Depois restringe o teu IP na firewall (Rede e firewall → Recomendações) ou publica o painel atrás do Nginx com HTTPS.', 'warning'),
      fields: [{ name: 'password', label: 'Confirma a tua palavra-passe', type: 'password', required: true, wide: true, autocomplete: 'current-password' }],
      async onSubmit(v) { await post('/panel/access', { tunnel_only: false, password: v.password }); UI.toast('Acesso direto permitido.', { type: 'success' }); App.rerender(); },
    });
  },
  'session-end': el => operation({ title: 'Terminar sessão', danger: true, confirmLabel: 'Terminar', icon: 'logout', message: 'Esse dispositivo terá de iniciar sessão novamente.', request: () => api('/sessions/' + el.dataset.id, { method: 'DELETE' }), success: 'Sessão terminada.' }),
  fx: el => { XdcTheme.setEffects(el.dataset.v); App.rerender(); },
  'general-save': async () => { const f = $('#general-form').elements; await post('/settings/general', { acme_email: f.acme_email.value.trim(), session_hours: Number(f.session_hours.value) }); UI.toast('Preferências guardadas.', { type: 'success' }); },
  'screen-save': async () => {
    const f = $('#screen-form').elements, views = ['main', 'details', 'traffic'].filter(v => f['view_' + v]?.checked);
    if (!views.length) { UI.toast('Escolhe pelo menos uma página.', { type: 'warning' }); return; }
    const body = { lang: f.lang.value, views, rotate: Number(f.rotate.value), page: Number(f.page.value), margin: Number(f.margin.value), shift: f.shift.checked, mask_ips: f.mask_ips.checked, dim_enabled: f.dim_enabled.checked, dim_from: f.dim_from.value || '22:00', dim_to: f.dim_to.value || '07:00', dim_level: Number(f.dim_level.value) };
    if (!f.theme.disabled) body.theme = f.theme.value;
    try { await post('/screen', body); UI.toast('Ecrã do servidor atualizado.', { type: 'success' }); } catch (err) { UI.toast(err.message, { type: 'error' }); }
  },
  'screen-repair': () => operation({ title: 'Instalar ou reparar o ecrã gráfico', icon: 'download', confirmLabel: 'Instalar', message: 'Instala o Chromium e o cage (se faltarem), atualiza o serviço do ecrã e reinicia-o. O monitor pode piscar uns segundos.', request: () => post('/screen/repair') }),
  'screen-reset': async () => { try { await post('/screen', {}); UI.toast('Predefinições repostas.', { type: 'success' }); App.rerender(); } catch (err) { UI.toast(err.message, { type: 'error' }); } },
  'brand-save': async () => { const f = $('#brand-form'); if (!f.elements.name.value.trim()) { UI.toast('Indica um nome.', { type: 'warning' }); return; } Brand.data = await post('/branding', { name: f.elements.name.value.trim(), subtitle: (f.elements.subtitle?.value ?? $('[name=subtitle]')?.value ?? '').trim() }); Brand.apply(); UI.toast('Marca atualizada.', { type: 'success' }); App.rerender(); },
  'brand-preset': async el => { Brand.data = await post('/branding/preset', { preset: el.dataset.preset || '' }); Brand.apply(); UI.toast(el.dataset.preset ? `Marca ${Brand.data.name} aplicada.` : 'Marca padrão (XDC Control) reposta.', { type: 'success' }); App.rerender(); },
  'brand-reset': async () => { Brand.data = await post('/branding/preset', { preset: '' }); Brand.apply(); App.rerender(); },
  'page-color': async el => { await PageColor.save(el.dataset.color || ''); App.rerender(); },
  'page-color-pick': el => PageColor.open(el),
  'logo2-remove': async () => { Brand.data = await api('/branding/logo2', { method: 'DELETE' }); Brand.apply(); UI.toast('Logótipo secundário removido.', { type: 'success' }); App.rerender(); },
  'logo-remove': async () => { Brand.data = await api('/branding/logo', { method: 'DELETE' }); Brand.apply(); UI.toast('Logótipo reposto.', { type: 'success' }); App.rerender(); },
  'password-save': async () => {
    const f = $('#password-form');
    if (f.new.value.length < 12) { UI.toast('A nova palavra-passe deve ter pelo menos 12 caracteres.', { type: 'warning' }); return; }
    if (f.new.value !== f.confirm.value) { UI.toast('A confirmação não coincide.', { type: 'warning' }); return; }
    await post('/auth/password', { current: f.current.value, new: f.new.value }); f.reset(); UI.toast('Palavra-passe alterada. As outras sessões foram terminadas.', { type: 'success' });
  },
  'panel-check': async el => { el.classList.add('is-busy'); try { await api('/panel?force=true', { force: true }); Notify.poll(true); App.rerender(); } finally { el.classList.remove('is-busy'); } },
  'panel-update': el => PanelUpdate.review(el.dataset.sha),
  'panel-dismiss': async el => { await post('/panel/dismiss', { sha: el.dataset.sha }); Notify.poll(true); UI.toast('Atualização recusada. Voltamos a avisar quando houver uma versão mais recente.', { type: 'info' }); App.rerender(); },
  'panel-rollback': el => operation({ title: 'Repor versão anterior do painel', icon: 'refresh', danger: true, confirmLabel: 'Repor', message: `Repor a cópia <code>${esc(el.dataset.name)}</code> e reiniciar o serviço.`, request: () => post('/panel/rollback', { name: el.dataset.name }) }),
  'update-config': async () => { const f = $('#update-form'); await post('/panel/config', { repository: f.repository.value.trim(), branch: f.branch.value.trim(), channel: f.channel.value, credential: f.credential.value || null, interval: Number(f.interval.value), auto_check: f.auto_check.checked, auto_install: f.auto_install.checked }); UI.toast('Canal de atualização guardado.', { type: 'success' }); Notify.poll(true); App.rerender(); },
  'git-connect': () => GitCheck.connect().then(c => { if (c) App.rerender(); }),
  'git-remove': el => operation({ title: 'Remover conta GitHub', danger: true, icon: 'github', confirmLabel: 'Remover', message: `O token de <strong>${esc(el.dataset.label)}</strong> é apagado do servidor.`, request: () => api('/git/credentials/' + el.dataset.id, { method: 'DELETE' }), success: 'Conta removida.' }),
});
