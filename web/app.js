/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:e441a586923aa1c0 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* Application shell: auth, routing with page lifecycle and DOM morphing, live SSE stream, theme circles,
   notification centre (alerts + activity), panel update banner, command palette, shortcuts, global actions. */

// 0.9 · Backups e Monitorização com entrada própria (antes escondidos em Definições e no Servidor)
const NAV = [
  ['Estado', [['overview', 'Visão geral', 'grid'], ['monitoring', 'Monitorização', 'activity'], ['ready', 'Servidor pronto', 'shield-check'], ['server', 'Servidor', 'server']]],
  ['Aplicações', [['sites', 'Sites e aplicações', 'globe'], ['apis', 'APIs protegidas', 'plug'], ['databases', 'Bases de dados', 'database'], ['containers', 'Containers', 'box'], ['services', 'Serviços', 'layers']]],
  ['Rede', [['domains', 'Domínios e SSL', 'lock'], ['network', 'Rede e firewall', 'network'], ['ligacoes', 'Ligações e failover', 'wifi'], ['mail', 'E-mail', 'mail']]],
  ['Sistema', [['backups', 'Backups', 'archive'], ['console', 'Consola', 'terminal'], ['settings', 'Definições', 'settings']]],
];
const NAV_FLAT = NAV.flatMap(([, items]) => items);
const ALIASES = { deploys: 'monitoring', logs: 'monitoring', alerts: 'monitoring', uptime: 'monitoring', audit: 'settings', install: 'settings', axon: 'overview', ligacoes: 'server' };
const ALIAS_ID = { ligacoes: 'ligacoes', deploys: 'operacoes', logs: 'logs', alerts: 'alertas', uptime: 'disponibilidade', audit: 'auditoria', install: 'instalacao' };

const App = {
  live: null, history: [], sites: [], page: 'overview', paused: false, connected: false,
  hours: [1, 6, 24, 168].includes(Number(localStorage.getItem('xdc-chart-hours'))) ? Number(localStorage.getItem('xdc-chart-hours')) : 6,
  source: null, retry: null, renderId: 0, ctx: null, liveListeners: new Set(), setupRequired: false, jobs: [],

  go(hash) { if (location.hash === '#' + hash) App.navigate(); else location.hash = hash; },
  rerender() { App.navigate({ keepScroll: true, forced: true }); },
  /* Recarrega a página atual. O log de uma operação (gaveta) não bloqueia; um formulário aberto sim, e nesse caso volta a tentar até fechar. */
  refreshSoon(tries = 0) {
    Net.cache.clear(); clearTimeout(App._refreshTimer);
    App._refreshTimer = setTimeout(() => {
      const blocking = UI.stack.some(h => !h.el.classList.contains('drawer'));
      if (!blocking) App.navigate({ keepScroll: true, forced: true });
      else if (tries < 40) App.refreshSoon(tries + 1);
    }, tries ? 1500 : 400);
  },

  /* ---------- routing ---------- */
  async navigate(opts = {}) {
    const [raw, query = ''] = location.hash.slice(1).split('?');
    const route = raw.split('/').map(decodeURIComponent), params = new URLSearchParams(query);
    const moved = typeof movedRoute === 'function' && movedRoute(location.hash);
    if (moved) { history.replaceState(null, '', '#' + moved); return App.navigate(opts); }      // endereço antigo de uma secção que mudou de sítio
    if (route[0] === 'new' || route[0] === 'new-api') { history.replaceState(null, '', route[0] === 'new' ? '#sites' : '#apis'); setTimeout(() => route[0] === 'new' ? SiteWizard.open() : ApiWizard.open(), 60); return App.navigate(opts); }
    let page = ALIASES[route[0]] || route[0], id = route[1] || ALIAS_ID[route[0]] || null;
    if (!Pages[page]) { page = 'overview'; id = null; }
    const prev = App.ctx, samePage = prev && prev.page === page && prev.id === id;
    if (prev) prev.leave();
    App.page = page;
    const own = $(`#main-nav a[data-page="${CSS.escape(route[0])}"]`) || (id && page === 'server' && $(`#main-nav a[data-page="${CSS.escape(id)}"]`));      // «Ligações e failover» é um separador do Servidor com entrada própria no menu
    $$('#main-nav a').forEach(a => { const on = own ? a === own : a.dataset.page === page; a.classList.toggle('active', on); on ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'); });
    $('#breadcrumb').innerHTML = id ? `<a href="#${page}">${esc(Pages[page].title)}</a> <span class="slash">/</span> <strong>${['server', 'settings', 'monitoring', 'network', 'mail'].includes(page) ? '…' : esc(id.startsWith('linked~') ? id.slice(7) : id.length > 24 ? id.slice(0, 12) + '…' : id.replace('~', ' · '))}</strong>` : `<strong>${esc(Pages[page].title)}</strong>`;
    document.title = `${Pages[page].title} · ${Brand.data.name}`;
    App.closeSidebar();
    const ctx = App.makeContext(page, id, params, opts.forced); ctx.hash = raw + (query ? '?' + query : '');
    App.ctx = ctx;
    const renderId = ++App.renderId, content = $('#content');
    if (!samePage) content.innerHTML = H.skeleton();
    try {
      let html;
      Net.instant = !opts.forced;
      try { html = await Pages[page].render(ctx); } finally { Net.instant = false; }
      if (renderId !== App.renderId) return;
      const scroll = window.scrollY;
      if (samePage) patchInto(content, html); else { content.replaceChildren(); patchInto(content, html); }
      if (samePage || opts.keepScroll) window.scrollTo(0, scroll); else window.scrollTo({ top: 0, behavior: 'instant' });
      UI.forgetTables(); UI.mountTables(content);
      Pages[page].mount?.(ctx, content);
      App.crumbFromTab(id);
      if (ctx.state.crumb) setText('#breadcrumb strong', ctx.state.crumb);
      setText('#last-update', 'Atualizado às ' + new Date().toLocaleTimeString(LOCALE));
      if (!samePage && !opts.keepScroll) content.focus({ preventScroll: true });
      Notify.banner(); if (typeof Tour !== 'undefined' && !samePage) Tour.page();
    } catch (error) {
      if (renderId !== App.renderId) return;
      if (samePage && content.querySelector('.page-head')) UI.toast(error.message, { type: 'error' });
      else content.innerHTML = `<div class="page">${H.head(esc(Pages[page].title))}<div class="panel"><div class="error-state">${icon('warning')}<h2>Não foi possível carregar esta página</h2><p>${esc(error.message)}</p>${H.btn('Tentar novamente', 'retry', 'refresh', 'primary')}</div></div></div>`;
    }
  },
  /** O caminho no topo mostra o nome do separador («Interfaces»), não o identificador do URL («if»). */
  crumbFromTab(id) {
    const tab = id && $('#content .tabs a.active, #content .tabs a[aria-current], #content .tabs .active, #content .settings-nav a.active, #content .settings-nav [aria-current]');
    const strong = $('#breadcrumb strong');
    if (strong && !tab && strong.textContent === '…') strong.textContent = Pages[App.page].title;
    if (!tab || !strong) return;
    const clone = tab.cloneNode(true); clone.querySelectorAll('svg, .badge, .count, .nav-count, small').forEach(n => n.remove());
    const label = clone.textContent.trim(); if (label) strong.textContent = label;
  },
  /** Re-render the current page in place (no skeleton, no scroll jump) and morph the DOM so values animate. */
  async patch() {
    const ctx = App.ctx; if (!ctx || UI.stack.length) return;
    try { const html = await Pages[ctx.page].render(ctx); if (App.ctx !== ctx) return; patchInto($('#content'), html); UI.mountTables($('#content')); } catch { }
  },
  makeContext(page, id, params, forced) {
    const cleanups = [];
    return {
      page, id, params, forced, state: {},
      every(ms, fn) { const t = setInterval(() => { if (!document.hidden) fn(); }, ms); cleanups.push(() => clearInterval(t)); },
      onLive(fn) { App.liveListeners.add(fn); cleanups.push(() => App.liveListeners.delete(fn)); },
      onLeave(fn) { cleanups.push(fn); },
      rerender: () => App.navigate({ keepScroll: true, forced: true }),
      leave() { cleanups.splice(0).forEach(fn => { try { fn(); } catch { } }); },
    };
  },

  /* ---------- auth ---------- */
  /* A criação do administrador só existe enquanto o servidor não tem nenhum; depois disso só se vê o login. */
  showAuth(setup, info) {
    App.stopLive(); UI.closeAll();
    $('#shell').hidden = true; $('#auth').hidden = false; App.setupRequired = setup;
    $('#setup-label').hidden = $('#setup-group').hidden = !setup; $('#setup-label input').required = setup; $('#confirm-label').hidden = !setup; $('#confirm-label input').required = setup; $('#auth-steps').hidden = !setup; $('#password-meter').hidden = !setup;
    setText('#auth-title', setup ? 'Vamos preparar o servidor' : 'Bem-vindo de volta');
    setText('#auth-description', setup ? 'Falta só criar a conta de administrador. Usa a chave de instalação que o instalador mostrou no terminal.' : 'Entra para gerir a tua infraestrutura.');
    setText('#auth-submit', setup ? 'Criar administrador' : 'Entrar no painel');
    setText('#auth-foot', setup ? 'Esta etapa desaparece depois de criares o administrador.' : 'Cookie HttpOnly · proteção CSRF · tentativas limitadas');
    $('#auth-form [name=password]').autocomplete = setup ? 'new-password' : 'current-password';
    info = info || App.authInfo || {}; App.authInfo = info;
    const badge = $('#auth-badge');
    if (info.via_tunnel === undefined) badge.hidden = true;
    else {
      badge.hidden = false;
      badge.className = 'auth-badge ' + (info.via_tunnel ? 'ok' : info.secure ? 'ok' : 'warn');
      badge.innerHTML = info.via_tunnel ? `${icon('lock')}<span><strong>Ligação por túnel SSH</strong> cifrada de ponta a ponta</span>`
        : info.secure ? `${icon('lock')}<span><strong>Ligação HTTPS</strong> cifrada</span>`
          : `${icon('warning')}<span><strong>Ligação direta sem HTTPS</strong> a palavra-passe viaja sem cifra; prefere o túnel SSH</span>`;
    }
    setTimeout(() => $('#auth-form [name=username]')?.focus(), 50);
  },
  async enter() {
    $('#auth').hidden = true; $('#shell').hidden = false;
    // Já não se espera por estes pedidos para desenhar: a página pede os mesmos (em voo, sem repetir) e desenha assim que tem o essencial.
    Promise.all([api('/live').then(d => App.setLive(d)), api('/metrics?hours=1').then(h => { App.history = h; })].map(p => p.catch(() => { })));
    await App.navigate(); App.startLive(); Tour.offer(); SessionWatch.start();
    clearInterval(App.clock); App.clock = setInterval(App.updateFreshness, 1000);
    clearInterval(App.jobTimer); App.jobTimer = setInterval(Jobs.poll, 5000); Jobs.poll();
    Notify.start();
    api('/sessions').then(s => { const me = s.find(x => x.current); if (me) App.sessionEnds = me.expires; App.updateSession(); }).catch(() => { });
  },
  updateSession() { if (App.sessionEnds) { const left = App.sessionEnds - Date.now() / 1000; setText('#session-left', left > 0 ? `Expira em ${fmt.duration(left).replace(/ \d+ s$/, '').replace(/ /g, ' ')}` : 'Sessão expirada'); } },

  /* ---------- live stream ---------- */
  setLive(data) {
    if (!data) return;
    const firstRev = App.rev === undefined;
    // O painel foi atualizado enquanto esta página estava aberta: recarrega logo para correr o código novo, sem esperar que alguém o faça.
    if (data.build) { if (!App.build) App.build = data.build; else if (data.build !== App.build) { App.reloadNew(); return; } }
    App.live = data; App.sites = data.sites || App.sites;
    if (data.rev && data.rev !== App.rev) { const was = App.rev; App.rev = data.rev; if (!firstRev && was !== undefined) App.onRevision(); }
    const m = data.metrics;
    setText('#server-name', data.host.hostname);
    setText('#crumb-server', data.host.hostname);
    setText('#server-stats', `CPU ${fmt.pct(m.cpu, 0)} · RAM ${fmt.pct(m.memory.percent, 0)} · Disco ${fmt.pct(m.disk.percent, 0)}`);
    App.navCounts();
    if (data.version) setText('#app-version', 'v' + data.version);
    if (!App.history.length || m.time > App.history.at(-1).time) { App.history.push(m); if (App.history.length > 720) App.history.shift(); }
    App.liveListeners.forEach(fn => { try { fn(data); } catch (e) { console.error(e); } });
  },
  startLive() {
    if (App.paused || document.hidden || $('#shell').hidden) return;
    App.stopLive(); App.source = new EventSource('/api/stream');
    App.source.addEventListener('metrics', e => { try { App.connected = true; App.setLive(JSON.parse(e.data)); App.updateFreshness(); } catch (err) { console.error('Snapshot inválido', err); } });
    App.source.addEventListener('expired', () => { App.stopLive(); App.showAuth(false); UI.toast('A sessão expirou. Inicia sessão novamente.', { type: 'warning' }); });
    App.source.addEventListener('vigil-denied', () => App.vigilDenied());
    App.source.onerror = () => { App.connected = false; App.updateFreshness(); App.watchBack(); };
  },
  vigilDenied() {
    App.stopLive();
    $('#shell').hidden = true;
    location.replace('/');
  },
  /** O painel caiu (reinício de uma atualização, por exemplo): pergunta de segundo a segundo, sem sessão, e volta a ligar assim que responde. */
  watchBack() {
    if (App.watching) return;
    App.watching = true;
    const tick = async () => {
      try {
        const response = await fetch('/api/health', { cache: 'no-store' });
        if (response.status === 403 && document.querySelector('meta[name="vigil-tunnel-session"]')) {
          App.watching = false;
          App.vigilDenied();
          return;
        }
        const h = await response.json();
        if (h.build && App.build && h.build !== App.build) { App.watching = false; App.reloadNew(); return; }
        if (h.status === 'ok') { App.watching = false; App.stopLive(); App.startLive(); try { App.setLive(await api('/live')); } catch { } return; }
      } catch { }
      setTimeout(tick, 1000);
    };
    tick();
  },
  reloadNew() {
    let last = 0; try { last = Number(sessionStorage.getItem('xdc-reloaded') || 0); sessionStorage.setItem('xdc-reloaded', String(Date.now())); } catch { }
    if (Date.now() - last > 15000) location.reload();     // no máximo de 15 em 15 s: nunca entra em ciclo
  },
  stopLive() { App.source?.close(); App.source = null; clearTimeout(App.retry); App.retry = null; },
  updateFreshness() {
    const el = $('#connection'); if (!el || $('#shell').hidden) return;
    const age = App.live ? Math.max(0, Math.floor(Date.now() / 1000 - App.live.metrics.time)) : null;
    const state = App.paused ? 'paused' : !App.connected || age > 20 ? 'stale' : 'live';
    el.className = 'connection ' + state;
    const label = state === 'paused' ? 'Em pausa' : state === 'stale' ? 'A restabelecer' : 'Em direto';
    if (el.dataset.state !== state) { el.innerHTML = `<span class="live-dot"></span><span>${label}</span>`; el.dataset.state = state; }
    if (Date.now() % 30000 < 1000) App.updateSession();
  },

  /** O GitHub, o painel ou uma operação mudou no servidor: atualiza alertas e a página atual sem recarregar. */
  onRevision() {
    Net.cache.clear(); Notify.poll(true);
    clearTimeout(App.revTimer);
    App.revTimer = setTimeout(() => { if (!UI.stack.length && ['overview', 'sites', 'apis', 'settings', 'domains'].includes(App.page)) App.navigate({ keepScroll: true, forced: true }); }, 600);
  },

  /* ---------- sidebar / theme ---------- */
  renderNav() {
    $('#main-nav').innerHTML = NAV.map(([group, items]) => `<div class="nav-label">${group}</div>${items.map(([id, label, ico]) => `<a class="nav-a" href="#${id}" data-page="${id}">${icon(ico)}<span>${esc(label)}</span>${id === 'sites' ? '<span class="nav-count" id="nav-count-sites">0</span>' : id === 'overview' ? '<span class="nav-count warn" id="nav-count-overview" hidden title="Alertas">0</span>' : id === 'settings' ? '<span class="nav-count info" id="nav-count-settings" hidden title="Atualização disponível">1</span>' : `<span class="nav-count warn" data-nav-count="${id}" hidden></span>`}</a>`).join('')}`).join('');
    App.navCounts();
  },
  /** 0.9 · contadores que pedem ação: em cada entrada, os alertas (aviso/crítico) que apontam para essa página; em Sites, os sites
   *  com falha ou em baixo (e não o número de sites, que nunca muda). Sem nada para ver, a entrada fica limpa. */
  navCounts() {
    const by = {};
    for (const i of Notify.items || []) {
      if (!['warning', 'danger'].includes(i.level) || !i.href) continue;
      const page = (movedRoute(i.href) || i.href.replace(/^#/, '')).split(/[/?]/)[0];
      (by[page] = by[page] || { n: 0, bad: false }).n++; if (i.level === 'danger') by[page].bad = true;
    }
    $$('[data-nav-count]').forEach(el => { const c = by[el.dataset.navCount]; el.hidden = !c; if (c) { el.textContent = c.n; el.classList.toggle('bad', c.bad); el.title = `${c.n} ${c.n === 1 ? 'alerta' : 'alertas'}`; } });
    const sites = App.sites || [], failed = sites.filter(s => !s.offline && s.status === 'failed').length + (by.sites?.n || 0);
    const c = $('#nav-count-sites'); if (c) { c.textContent = failed; c.hidden = !failed; c.className = 'nav-count bad'; c.title = 'Sites com falha'; }
  },
  renderThemeDots() {
    const cur = Theme.current(), host = $('#theme-dots'); if (!host) return;
    host.innerHTML = THEMES.map(([id, label, c]) => `<button class="tdot ${id === 'claro' ? 'claro' : ''} ${cur === id ? 'on' : ''}" data-action="theme" data-theme="${id}" data-sw="${c}" role="radio" aria-checked="${cur === id}" aria-label="Tema ${label}" title="${label}"></button>`).join('')
      + `<span class="tdot-sep" aria-hidden="true"></span><button class="tdot ${cur === 'custom' ? 'custom-on on' : 'rainbow'}" data-action="theme-custom" role="radio" aria-checked="${cur === 'custom'}" aria-haspopup="dialog" aria-label="Cor personalizada" title="Personalizar cor">${icon('plus')}</button>`;
    hydrate(host);
  },
  openSidebar() { $('#sidebar').classList.add('open'); $('#scrim').hidden = false; },
  closeSidebar() { $('#sidebar').classList.remove('open'); $('#scrim').hidden = true; },
  cycleTheme() { const order = THEMES.map(t => t[0]), i = order.indexOf(Theme.current()); Theme.set(order[(i + 1) % order.length]); },
};

/* ---------- notifications: alerts, project updates, panel update proposal ---------- */
const Notify = {
  items: [], panelUpdate: null, bannerHidden: sessionStorage.getItem('xdc-banner-hidden') || '',
  start() { Notify.poll(); clearInterval(Notify.timer); Notify.timer = setInterval(() => Notify.poll(), 60000); },
  async poll(force) {
    if ($('#shell').hidden || (document.hidden && !force)) return;
    try { Notify.items = await api('/notifications', { force: !!force }); } catch { return; }
    const ids = new Set(Notify.items.map(i => i.id));
    if (Notify.known) Notify.items.filter(i => !Notify.known.has(i.id) && ['project-update', 'panel-update'].includes(i.kind)).forEach(i => UI.toast(i.detail, { type: 'info', title: i.title, actions: i.href ? [{ label: 'Ver', onClick: () => { location.hash = i.href.replace(/^#/, ''); } }] : [] }));
    Notify.known = ids;
    Notify.panelUpdate = Notify.items.find(i => i.kind === 'panel-update') || null;
    const alerts = Notify.items.filter(i => ['warning', 'danger'].includes(i.level)).length;
    const n = $('#nav-count-overview'); if (n) { n.hidden = !alerts; n.textContent = alerts; }
    const s = $('#nav-count-settings'); if (s) s.hidden = !Notify.panelUpdate;
    App.navCounts();
    // os conselhos (nível «info») vêem-se no centro de notificações mas não acendem o contador: esse é para o que pede atenção
    const pending = Notify.items.filter(i => i.level !== 'info').length;
    const badgeEl = $('#notify-count'); if (badgeEl) { badgeEl.hidden = !pending; badgeEl.textContent = pending > 9 ? '9+' : pending; }
    Notify.banner();
  },
  banner() {
    const host = $('#new-version'); if (!host) return;
    const u = Notify.panelUpdate;
    if (!u || Notify.bannerHidden === u.sha) { host.hidden = true; host.innerHTML = ''; return; }
    host.hidden = false;
    host.innerHTML = `<div class="new-version">${icon('download')}<div class="grow2"><strong>Nova versão do painel disponível</strong><small>${esc(u.detail)}</small></div><div class="row nv-actions"><a class="button sm" href="#settings/atualizacoes">Ver alterações</a><button class="button sm primary" data-action="panel-update" data-sha="${esc(u.sha)}">Atualizar agora</button></div><button class="icon-button" data-action="banner-hide" aria-label="Esconder até à próxima sessão">${icon('close')}</button></div>`;
  },
  async center(tab = 'alertas') {
    const h = UI.dialog({ drawer: true, title: 'Notificações', eyebrow: 'Centro de atividade', icon: 'bell', body: H.skeleton() });
    let current = tab;
    const render = async () => {
      const [jobs] = await Promise.all([api('/jobs'), Notify.poll(true)]); App.jobs = jobs;
      const running = jobs.filter(j => ['running', 'queued'].includes(j.status));
      const tabs = `<div class="seg-tabs wide">${[['alertas', 'Alertas', Notify.items.length], ['atividade', 'Atividade', running.length || null]].map(([id, l, n]) => `<button type="button" class="${current === id ? 'active' : ''}" data-ntab="${id}">${l}${n ? `<span class="count">${n}</span>` : ''}</button>`).join('')}</div>`;
      // por gravidade, cada grupo com o seu título: primeiro o que está mal, depois as atualizações e por fim os conselhos
      const GROUPS = [['Problemas', i => i.level === 'danger'], ['Avisos', i => i.level === 'warning'], ['Atualizações', i => i.level === 'update'], ['Conselhos', i => i.level === 'info']];
      const card = i => `<div class="notif ${i.level}">${H.tile(i.level === 'update' ? 'download' : i.level === 'danger' ? 'x-circle' : i.level === 'info' ? 'shield' : 'warning', i.level === 'update' || i.level === 'info' ? 'info' : i.level === 'danger' ? 'bad' : 'warn', 'sm')}<div class="grow2"><strong>${esc(i.title)}</strong><small>${esc(i.detail)}</small><div class="row wrap">${i.kind === 'panel-update' ? `<button class="button tiny primary" data-action="panel-update" data-sha="${esc(i.sha)}">Atualizar</button><button class="button tiny" data-action="panel-dismiss" data-sha="${esc(i.sha)}">Agora não</button>` : ''}${i.job ? `<button class="button tiny" data-action="job" data-id="${esc(i.job)}">Ver log</button>` : ''}${i.href ? `<a class="button tiny" href="${esc(i.href)}" data-close>Abrir</a>` : ''}</div></div></div>`;
      const alerts = Notify.items.length ? GROUPS.map(([title, own]) => { const rows = Notify.items.filter(own); return rows.length ? `<section class="notif-group"><h4 class="notif-title"><span>${title}</span> · ${rows.length}</h4>${rows.map(card).join('')}</section>` : ''; }).join('') : H.empty('Tudo em ordem', 'Sem alertas, falhas ou atualizações pendentes.', 'check-circle');
      const activity = (running.length ? H.notice(`<strong>${running.length}</strong> operação(ões) em curso. Recebes uma notificação quando terminarem.`, '', 'activity') : '') + (jobs.length ? `<div>${jobs.slice(0, 30).map(j => { const [label, ico] = jobKind(j.kind); return `<div class="activity-item" data-action="job" data-id="${esc(j.id)}" role="button" tabindex="0">${H.tile(ico, j.status === 'failed' ? 'bad' : j.status === 'success' ? 'ok' : 'info', 'sm')}<div class="grow"><strong>${esc(label)}</strong><small>${fmt.ago(j.created)} · ${jobDuration(j)}</small></div>${badge(j.status)}</div>`; }).join('')}</div>` : H.empty('Sem atividade', 'Deploys, instalações e backups aparecem aqui.', 'bell'));
      h.setBody(tabs + (current === 'alertas' ? alerts : activity));
      h.setFooter(`<a class="button" href="#monitoring/operacoes" data-close>Histórico completo</a><button class="button primary" data-close>Fechar</button>`);
    };
    h.el.addEventListener('click', e => { const t = e.target.closest('[data-ntab]'); if (t) { current = t.dataset.ntab; render(); } });
    render(); const t = setInterval(() => render().catch(() => { }), 5000); h.done.then(() => clearInterval(t));
  },
};

/* ---------- job tracking ---------- */
Object.assign(Jobs, {
  watched: new Map(),
  track(id, label) { Jobs.watched.set(id, label); Jobs.updateDot(); setTimeout(Jobs.poll, 1500); },
  async poll() {
    if ($('#shell').hidden || document.hidden) return;
    try {
      const jobs = await api('/jobs'); App.jobs = jobs;
      for (const [id, label] of Jobs.watched) {
        const j = jobs.find(x => x.id === id); if (!j || ['running', 'queued'].includes(j.status)) continue;
        Jobs.watched.delete(id);
        const ok = j.status === 'success';
        UI.toast(ok ? 'Operação concluída com sucesso.' : 'A operação falhou. Consulta o log para detalhes.', { type: ok ? 'success' : 'error', title: label || jobKind(j.kind)[0], actions: [{ label: 'Ver log', onClick: () => Jobs.open(id) }] });
        App.refreshSoon(); Notify.poll(true);
      }
      for (const j of jobs) if (['running', 'queued'].includes(j.status) && !Jobs.watched.has(j.id)) Jobs.watched.set(j.id, jobKind(j.kind)[0]);
      Jobs.updateDot();
    } catch { }
  },
  updateDot() {
    const running = App.jobs.filter(j => ['running', 'queued'].includes(j.status)).length || Jobs.watched.size;
    const dot = $('#activity-dot'); if (dot) { dot.hidden = !running; dot.className = 'dot' + (running ? ' running' : ''); }
  },
});

/* ---------- command palette ---------- */
function commandPalette() {
  if (UI.top()?.el.classList.contains('palette')) return;
  const commands = [
    ...NAV_FLAT.map(([id, name, ico]) => ({ group: 'Navegar', name, ico, hint: 'Página', run: () => App.go(id) })),
    ...SERVER_TABS.slice(1).map(([t, n]) => ({ group: 'Servidor', name: n, ico: 'server', hint: 'Servidor', run: () => App.go('server/' + t) })),
    ...SETTINGS.map(([id, n, ico]) => ({ group: 'Definições', name: n, ico, hint: 'Definições', run: () => App.go('settings/' + id) })),
    ...App.sites.map(s => ({ group: 'Sites', name: s.name, ico: 'globe', hint: s.domain, run: () => App.go('sites/' + s.id) })),
    { group: 'Ajuda', name: 'Tour guiado do painel', ico: 'compass', hint: 'Tour', run: () => Tour.start('global') },
    { group: 'Ajuda', name: 'Tour desta página', ico: 'compass', hint: 'Tour', run: () => Tour.start(Tour.pageKey() || 'global') },
    { group: 'Ações', name: 'Novo site ou aplicação', ico: 'plus', hint: 'N', run: () => SiteWizard.open() },
    { group: 'Ações', name: 'Nova API protegida', ico: 'plug', hint: 'API', run: () => ApiWizard.open() },
    { group: 'Ações', name: 'Criar subdomínio', ico: 'globe', hint: 'DNS', run: () => SubdomainWizard.open() },
    { group: 'Ações', name: 'Ligar domínio externo', ico: 'link', hint: 'DNS', run: () => DomainWizard.open() },
    { group: 'Ações', name: 'Recomendações da firewall', ico: 'shield-check', hint: 'Firewall', run: () => App.go('network/recomendado') },
    { group: 'Ações', name: 'Verificar atualizações do painel', ico: 'download', hint: 'Git', run: () => App.go('settings/atualizacoes') },
    { group: 'Ajuda', name: 'Guias e tutoriais', ico: 'info', hint: 'Ajuda', run: () => Guide.index() },
    ...Object.entries(GUIDES).map(([id, g]) => ({ group: 'Ajuda', name: g.title, ico: g.icon, hint: 'Guia', run: () => Guide.open(id) })),
    { group: 'Ações', name: 'Notificações', ico: 'bell', hint: 'A', run: () => Notify.center() },
    { group: 'Ações', name: 'Mudar tema', ico: 'sun', hint: 'T', run: () => App.cycleTheme() },
    { group: 'Ações', name: sidePinned() ? 'Recolher o menu a ícones' : 'Manter o menu aberto com nomes', ico: 'sidebar', hint: 'Menu', run: () => setSidePin(!sidePinned()) },
    { group: 'Ações', name: 'Atualizar dados',ico: 'refresh', hint: 'R', run: () => { Net.cache.clear(); App.rerender(); } },
    { group: 'Ações', name: App.paused ? 'Retomar atualizações em direto' : 'Pausar atualizações em direto', ico: App.paused ? 'play' : 'pause', hint: 'Live', run: () => togglePause() },
    { group: 'Ações', name: 'Atalhos de teclado', ico: 'keyboard', hint: '?', run: () => shortcutsHelp() },
    { group: 'Ações', name: 'Terminar sessão', ico: 'logout', hint: 'Sessão', run: () => logout() },
  ];
  const h = UI.dialog({ palette: true, body: `<div class="palette-input">${icon('search')}<input id="palette-q" placeholder="Procurar páginas, sites e ações…" autocomplete="off" aria-label="Pesquisar comandos"><kbd>Esc</kbd></div><div class="palette-list" id="palette-list" role="listbox"></div><div class="palette-foot"><span><kbd>↑</kbd><kbd>↓</kbd> navegar</span><span><kbd>Enter</kbd> abrir</span><span><kbd>Esc</kbd> fechar</span></div>` });
  let active = 0, shown = [];
  const render = raw => {
    const q = raw.trim().toLowerCase();
    shown = commands.filter(c => !q || (c.name + ' ' + c.hint + ' ' + c.group).toLowerCase().includes(q))
      .sort((a, b) => q ? (a.name.toLowerCase().startsWith(q) ? -1 : 0) - (b.name.toLowerCase().startsWith(q) ? -1 : 0) : 0);
    active = Math.min(active, Math.max(0, shown.length - 1)); let group = '';
    $('#palette-list').innerHTML = shown.map((c, i) => `${c.group !== group ? `<div class="palette-group">${esc(group = c.group)}</div>` : ''}<button class="palette-item ${i === active ? 'active' : ''}" data-i="${i}" role="option" aria-selected="${i === active}">${H.tile(c.ico, '', 'sm')}<span>${highlight(c.name, q)}</span><small>${esc(c.hint)}</small></button>`).join('') || H.empty('Sem resultados', 'Experimenta outro termo.', 'search');
    $('.palette-item.active', h.el)?.scrollIntoView({ block: 'nearest' });
  };
  const run = i => { const c = shown[i]; if (!c) return; h.close(); setTimeout(c.run, 60); };
  const input = $('#palette-q'); input.focus(); render('');
  input.oninput = () => { active = 0; render(input.value); };
  input.onkeydown = e => {
    if (e.key === 'ArrowDown') { e.preventDefault(); active = Math.min(shown.length - 1, active + 1); render(input.value); }
    if (e.key === 'ArrowUp') { e.preventDefault(); active = Math.max(0, active - 1); render(input.value); }
    if (e.key === 'Enter') { e.preventDefault(); run(active); }
  };
  $('#palette-list').onclick = e => { const b = e.target.closest('[data-i]'); if (b) run(Number(b.dataset.i)); };
}
function shortcutsHelp() {
  const rows = [['Procurar', 'Ctrl K'], ['Novo site ou aplicação', 'N'], ['Notificações', 'A'], ['Mudar tema', 'T'], ['Atualizar dados', 'R'], ['Pesquisar na tabela', '/'], ['Visão geral', 'G depois O'], ['Sites', 'G depois S'], ['Servidor', 'G depois V'], ['APIs', 'G depois A'], ['Bases de dados', 'G depois B'], ['Domínios', 'G depois D'], ['Rede e firewall', 'G depois N'], ['Definições', 'G depois P'], ['Fechar janela', 'Esc'], ['Esta ajuda', '?']];
  UI.dialog({ title: 'Atalhos de teclado', icon: 'keyboard', size: 'sm', body: `<div class="shortcuts">${rows.map(([l, k]) => `<span>${l}</span><span>${k.split(' ').map(x => x === 'depois' ? '<small class="muted">depois</small>' : `<kbd>${x}</kbd>`).join(' ')}</span>`).join('')}</div>` });
}
function togglePause() {
  App.paused = !App.paused;
  if (App.paused) App.stopLive(); else { App.connected = false; App.startLive(); }
  $$('[data-action="pause-live"]').forEach(b => { if (b.classList.contains('switch-btn')) { b.classList.toggle('on', !App.paused); b.setAttribute('aria-checked', !App.paused); } else { b.setAttribute('aria-pressed', App.paused); b.innerHTML = `${icon(App.paused ? 'play' : 'pause')}<span>${App.paused ? 'Retomar' : 'Pausar'}</span>`; } });
  App.updateFreshness();
}
async function logout() {
  const ok = await UI.confirm({ title: 'Terminar sessão', message: 'Vais sair do painel neste navegador.', icon: 'logout', confirmLabel: 'Terminar sessão' });
  if (!ok) return;
  try { App.stopLive(); await post('/auth/logout'); } catch { }
  if (document.querySelector('meta[name="vigil-tunnel-session"]')) {
    App.vigilDenied();
    return;
  }
  Net.csrf = ''; Net.cache.clear(); App.showAuth(false);
}

/* ---------- global actions ---------- */
Object.assign(ACTIONS, {
  'new-site': () => SiteWizard.open(),
  retry: () => { Net.cache.clear(); App.navigate({ forced: true }); },
  job: el => Jobs.open(el.dataset.id),
  process: el => Processes.open(el.dataset.pid),
  'pause-live': () => togglePause(),
  'banner-hide': () => { Notify.bannerHidden = Notify.panelUpdate?.sha || ''; sessionStorage.setItem('xdc-banner-hidden', Notify.bannerHidden); Notify.banner(); },
  period: el => { App.hours = Number(el.dataset.hours); localStorage.setItem('xdc-chart-hours', App.hours); App.rerender(); },
  deploy: el => operation({ title: 'Publicar atualização', icon: 'rocket', message: 'O repositório será obtido e preparado numa nova release.', details: ['O build corre com o utilizador isolado deste site, nunca como root.', 'A release anterior fica disponível para rollback.', 'Aplicações Node passam por um health check antes de concluir.'], confirmLabel: 'Publicar', request: () => post('/sites/' + el.dataset.id + '/deploy') }),
  rollback: el => operation({ title: 'Restaurar release anterior', icon: 'refresh', danger: true, message: 'O site passará a usar a release anterior.', details: ['Migrações de base de dados <strong>não</strong> são revertidas.'], confirmLabel: 'Fazer rollback', request: () => post('/sites/' + el.dataset.id + '/rollback') }),
  install: el => operation({ title: 'Instalar ' + (CATALOG[el.dataset.name]?.[0] || el.dataset.name), icon: 'download', message: 'O gestor de pacotes da distribuição instalará este componente e as suas dependências.', details: ['A instalação não substitui a configuração de produção específica do componente.'], confirmLabel: 'Instalar', request: () => post('/packages/' + el.dataset.name) }),
  service: el => { const op = el.dataset.op, n = el.dataset.name, label = { start: 'Iniciar', stop: 'Parar', restart: 'Reiniciar' }[op] || op; operation({ title: `${label} ${n}`, icon: op === 'stop' ? 'stop' : op === 'start' ? 'play' : 'refresh', danger: op === 'stop', message: `Executar <code>${esc(op)}</code> no serviço <strong>${esc(n)}</strong>.`, details: ['Aplicações que dependem deste serviço podem ser afetadas.', ...(n === 'nginx' ? ['A configuração do Nginx é testada antes do arranque.'] : [])], typeToConfirm: op === 'stop' ? n : undefined, confirmLabel: label, request: () => post(`/services/${n}/${op}`) }); },
  'service-logs': async el => {
    const name = el.dataset.name;
    const h = UI.dialog({ drawer: true, size: 'lg', title: name, eyebrow: 'Journal do serviço', icon: 'terminal', body: H.skeleton() });
    try { const r = await api(`/services/${encodeURIComponent(name)}/journal?lines=200`, { force: true }); h.setBody(`<pre class="log">${esc(r.log || 'Sem entradas.')}</pre>`); h.setFooter(`<button class="button" data-copy-j>${icon('copy')}Copiar</button><button class="button primary" data-close>Fechar</button>`); $('[data-copy-j]', h.el).onclick = () => copyText(r.log || ''); const pre = $('pre', h.el); pre.scrollTop = pre.scrollHeight; }
    catch (e) { h.setBody(H.notice(esc(e.message), 'danger')); }
  },
  backup: el => operation({ title: 'Criar backup', icon: 'database', message: `Será criado um dump SQL da base de dados <strong>${esc(el.dataset.name)}</strong> (${esc(el.dataset.engine)}).`, details: ['O ficheiro fica guardado no servidor com permissões restritas.', 'Mantém também uma cópia externa cifrada.'], confirmLabel: 'Criar backup', request: () => post('/backups', { name: el.dataset.name, engine: el.dataset.engine, container: el.dataset.container || null }) }),
  'container-action': el => { const op = el.dataset.op, label = { start: 'Iniciar', stop: 'Parar', restart: 'Reiniciar' }[op]; operation({ title: `${label} container`, icon: 'box', danger: op === 'stop', message: `Executar <code>${op}</code> no container <strong>${esc(el.dataset.name || el.dataset.id)}</strong>.`, details: ['Aplicações dependentes podem ser afetadas.'], confirmLabel: label, request: () => post('/containers/' + el.dataset.id + '/' + op) }); },
  tls: el => Forms.tls(el.dataset.id, el.dataset.domain),
  webhook: el => Forms.webhook(el.dataset.id),
  'edit-site': el => Forms.editSite(el.dataset.id),
  environment: el => Forms.environment(el.dataset.id),
  'browse-files': el => Forms.browseFiles(el.dataset.id, el.dataset.path || ''),
  cloudflare: () => Forms.cloudflare(),
  'dns-record': () => Forms.dnsRecord(),
  'export-system': async () => { const data = await api('/system'); downloadFile(JSON.stringify(data, null, 2), `xdc-inventario-${data.host.hostname}-${new Date().toISOString().slice(0, 10)}.json`, 'application/json'); UI.toast('Inventário exportado.', { type: 'success' }); },
});
document.addEventListener('click', async e => {
  const copy = e.target.closest('[data-copy]'); if (copy) { copyText(copy.dataset.copy); if (!copy.dataset.action) return; }
  const el = e.target.closest('[data-action]'); if (!el || el.disabled) return;
  const fn = ACTIONS[el.dataset.action]; if (!fn) return;
  e.preventDefault();
  try { await fn(el); } catch (error) { UI.toast(error.message, { type: 'error' }); }
});
document.addEventListener('keydown', e => {
  const el = e.target.closest?.('.activity-item[data-action]'); if (el && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); el.click(); }
});

/* ---------- keyboard shortcuts ---------- */
let gPending = 0;
document.addEventListener('keydown', e => {
  if ($('#shell').hidden) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); commandPalette(); return; }
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
  if (typing || e.ctrlKey || e.metaKey || e.altKey || UI.stack.length) return;
  const k = e.key.toLowerCase();
  if (gPending && Date.now() - gPending < 1200) {
    gPending = 0; const map = { o: 'overview', s: 'sites', v: 'server', b: 'databases', c: 'containers', e: 'services', d: 'domains', n: 'network', a: 'apis', p: 'settings' };
    if (map[k]) { e.preventDefault(); App.go(map[k]); } return;
  }
  if (k === 'g') { gPending = Date.now(); return; }
  const map = { n: () => SiteWizard.open(), t: () => App.cycleTheme(), r: () => { Net.cache.clear(); App.rerender(); }, a: () => Notify.center(), '?': () => shortcutsHelp(), '/': () => $('[data-dt-search], #log-filter')?.focus() };
  if (map[e.key] || map[k]) { e.preventDefault(); (map[e.key] || map[k])(); }
});

/* ---------- boot ---------- */
Net.onUnauthorized = async () => { let info; try { info = await api('/auth/status'); } catch { } App.showAuth(false, info); };
// 0.9 · o servidor exige 2FA a esta conta e ela ainda não o tem: um só diálogo, que não se fecha, até o segundo passo estar ativo
Net.onTwofaRequired = () => {
  if (Net.twofaAsked) return; Net.twofaAsked = true;
  const h = UI.dialog({
    title: 'Ativa a verificação em dois passos', icon: 'shield-check', size: 'sm', dismissible: false, eyebrow: 'Segurança',
    body: `<p>Este servidor exige um segundo passo (código da aplicação de autenticação) a contas como a tua. Demora um minuto: lês um código QR com o telemóvel e escreves o código de 6 dígitos.</p>`,
    footer: `<button type="button" class="button" data-twofa-out>Sair</button><button type="button" class="button primary" data-twofa-go>${icon('shield-check')}Ativar agora</button>`,
  });
  $('[data-twofa-out]', h.el).onclick = () => post('/auth/logout').finally(() => location.reload());
  $('[data-twofa-go]', h.el).onclick = () => { Net.twofaReload = true; ACTIONS['2fa-setup'](); };
};
$('#auth-form').addEventListener('submit', async e => {
  e.preventDefault(); const form = e.target, btn = $('#auth-submit'), err = $('#auth-error');
  if (!form.checkValidity()) { const bad = form.querySelector(':invalid'); err.textContent = bad.name === 'password' ? 'A palavra-passe deve ter pelo menos 12 caracteres.' : bad.name === 'username' ? 'O utilizador deve ter pelo menos 3 caracteres.' : bad.name === 'confirm' ? 'Repete a palavra-passe.' : bad.name === 'otp' ? 'Escreve o código de verificação.' : 'Preenche a chave de instalação.'; bad.focus(); return; }
  if (App.setupRequired && form.elements.confirm.value !== form.elements.password.value) { err.textContent = 'As palavras-passe não coincidem.'; form.elements.confirm.focus(); return; }
  btn.classList.add('is-busy'); btn.disabled = true; err.textContent = '';
  try { const data = Object.fromEntries(new FormData(form)); delete data.confirm; if (App.setupRequired) data.lang = I18n.lang; else delete data.setup_token; const auth = await post(App.setupRequired ? '/auth/setup' : '/auth/login', data); Net.csrf = auth.csrf; form.reset(); $('#otp-label').hidden = true; await App.enter(); }
  catch (error) { err.textContent = error.message; if (error.data?.otp_required) { $('#otp-label').hidden = false; const o = $('#otp-label input'); o.required = true; o.focus(); } }
  finally { btn.classList.remove('is-busy'); btn.disabled = false; }
});
const passwordStrength = v => {
  let s = 0; if (v.length >= 12) s++; if (v.length >= 16) s++; if (/[a-z]/.test(v) && /[A-Z]/.test(v)) s++; if (/\d/.test(v)) s++; if (/[^A-Za-z0-9]/.test(v)) s++;
  if (/^(.)\1+$/.test(v) || /(password|123456|qwerty|admin)/i.test(v)) s = Math.min(s, 1);
  return v.length < 12 ? 0 : Math.max(1, Math.min(4, s - 1));
};
$('#auth-form [name=password]').addEventListener('input', e => {
  if (!App.setupRequired) return;
  const v = e.target.value, s = passwordStrength(v), meter = $('#password-meter');
  meter.dataset.level = v ? s : ''; meter.querySelector('i').style.width = (v ? Math.max(8, s * 25) : 0) + '%';
  setText('#password-hint', !v ? 'Usa 12 ou mais caracteres.' : v.length < 12 ? `Faltam ${12 - v.length} caracteres.` : ['', 'Fraca: mistura letras, números e símbolos.', 'Razoável: junta símbolos ou aumenta o tamanho.', 'Boa.', 'Excelente.'][s]);
});
$('#toggle-password').onclick = () => { const i = $('#auth-form [name=password]'); i.type = i.type === 'password' ? 'text' : 'password'; $('#auth-form [name=confirm]').type = i.type; $('#toggle-password').innerHTML = icon(i.type === 'password' ? 'eye' : 'eye-off'); };
$('#logout').onclick = logout;
$('#menu-toggle').onclick = () => App.openSidebar();
/* a barra lateral vive recolhida a ícones; fixá-la mantém-na aberta e empurra o conteúdo */
const sidePin = on => { document.documentElement.classList.toggle('side-pinned', on); $('#side-pin').setAttribute('aria-pressed', on); };
const sidePinned = () => document.documentElement.classList.contains('side-pinned');
const setSidePin = on => { localStorage.setItem('xdc-side', on ? 'pinned' : 'rail'); sidePin(on); };
sidePin(localStorage.getItem('xdc-side') === 'pinned');
$('#side-pin').onclick = () => { const on = !sidePinned(); setSidePin(on); if (!on) $('#side-pin').blur(); };
ACTIONS['side-menu'] = el => { setSidePin(el.dataset.menu === 'pinned'); App.rerender(); };      // Definições → Aparência → Menu lateral
$('#scrim').onclick = () => App.closeSidebar();
/* Abrir ao passar o rato: o espaço do conteúdo muda uma única vez e o movimento é feito com transform (fluido mesmo com muitos gráficos). */
(() => {
  const root = document.documentElement, side = $('#sidebar'), wrap = $('#main-wrap'), wide = matchMedia('(min-width: 861px)');
  let timer = 0;
  const set = on => {
    if (root.classList.contains('side-open') === on) return;
    const before = wrap.getBoundingClientRect().left;
    root.classList.toggle('side-open', on);
    const shift = before - wrap.getBoundingClientRect().left;
    if (shift && wide.matches && !reduceMotion() && !root.classList.contains('lite')) wrap.animate([{ transform: `translateX(${shift}px)` }, { transform: 'none' }], { duration: 260, easing: 'cubic-bezier(.32,.72,0,1)' });
  };
  const plan = (on, delay) => { clearTimeout(timer); timer = setTimeout(() => set(on), delay); };
  const keyboard = () => !!side.querySelector(':focus-visible');
  side.addEventListener('pointerenter', e => { if (e.pointerType !== 'touch') plan(true, 30); });
  side.addEventListener('pointerleave', () => { if (!keyboard()) plan(false, 90); });
  side.addEventListener('focusin', () => { if (keyboard()) plan(true, 0); });
  side.addEventListener('focusout', () => setTimeout(() => { if (!side.contains(document.activeElement) && !side.matches(':hover')) plan(false, 0); }));
})();
$('#command-search').onclick = commandPalette;
$('#activity').onclick = () => Notify.center();
window.addEventListener('hashchange', () => { if (!$('#shell').hidden) App.navigate(); });
document.addEventListener('visibilitychange', () => { if (document.hidden) App.stopLive(); else if (!$('#shell').hidden) { App.startLive(); Jobs.poll(); } });
window.addEventListener('online', () => { if (!$('#shell').hidden) App.startLive(); });
window.addEventListener('offline', () => { App.connected = false; App.updateFreshness(); });

/* Arranque em paralelo: os pedidos da Visão geral saem já, ao mesmo tempo que a verificação da sessão, em vez de um depois do outro.
   Ficam «em voo» em Net.inflight e a página, quando os pedir, recebe os mesmos. Sem sessão a resposta é 401 e é ignorada. */
const Warm = {
  start() {
    for (const url of ['/live', '/metrics?hours=' + App.hours, '/notifications', '/services/detail', '/sites']) {
      if (Net.inflight.has(url)) continue;
      const p = fetch('/api' + url, { signal: AbortSignal.timeout(25000) }).then(r => r.ok ? r.json() : Promise.reject(Error(String(r.status))));
      p.catch(() => { });
      Net.inflight.set(url, p);
      p.then(() => Net.inflight.delete(url), () => Net.inflight.delete(url));
    }
  },
};

/* 0.9.1 · Aviso antes de a sessão expirar: 5 minutos antes aparece «Continuar sessão» (até 3× o tempo da sessão, máx. 72 h desde o
   login). Sem isto o painel saía a meio de um formulário e o trabalho perdia-se. Lê /auth/session de 5 em 5 minutos (barato). */
const SessionWatch = {
  expires: 0, warned: 0, timer: null, toast: null,
  async start() { clearInterval(SessionWatch.timer); await SessionWatch.read(); SessionWatch.timer = setInterval(SessionWatch.tick, 30000); },
  async read() { try { const s = await api('/auth/session', { force: true }); SessionWatch.expires = s.expires; SessionWatch.skew = s.now * 1000 - Date.now(); SessionWatch.canExtend = s.can_extend; } catch { } },
  left() { return SessionWatch.expires * 1000 - (Date.now() + (SessionWatch.skew || 0)); },
  async tick() {
    if (!SessionWatch.expires) return;
    if (Date.now() % 300000 < 30000) await SessionWatch.read();
    const left = SessionWatch.left();
    if (left > 5 * 60000 || left <= 0 || SessionWatch.warned === SessionWatch.expires) return;
    SessionWatch.warned = SessionWatch.expires;
    const at = new Date(SessionWatch.expires * 1000).toLocaleTimeString(LOCALE, { hour: '2-digit', minute: '2-digit' });
    SessionWatch.toast = UI.toast(SessionWatch.canExtend ? `A tua sessão termina às ${at}.` : `A tua sessão termina às ${at} e já não pode ser prolongada: guarda o que estás a fazer e volta a entrar.`, {
      type: 'warning', title: 'Sessão a terminar', duration: 0,
      actions: SessionWatch.canExtend ? [{ label: 'Continuar sessão', onClick: SessionWatch.extend }] : [],
    });
  },
  async extend() {
    try { const r = await post('/auth/session/extend'); SessionWatch.expires = r.expires; UI.toast('Sessão prolongada.', { type: 'success' }); await SessionWatch.read(); }
    catch (e) { UI.toast(e.message, { type: 'error' }); }
  },
};

(async function bootstrap() {
  if (document.querySelector('meta[name="vigil-tunnel-session"]')) {
    let checking = false;
    const check = async () => {
      if (checking) return;
      checking = true;
      try {
        const status = await fetch('/api/health', { cache: 'no-store', signal: AbortSignal.timeout(3500) });
        if (!status.ok) App.vigilDenied();
      } catch {
        App.vigilDenied();
      } finally {
        checking = false;
      }
    };
    setInterval(check, 5000);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) check(); });
  }
  App.renderNav(); App.renderThemeDots(); hydrate();
  Warm.start();
  Brand.load();
  try {
    const auth = await api('/auth/status');
    I18n.serverDefault(auth.lang);
    if (!auth.authenticated) { App.showAuth(auth.setup_required, auth); return; }
    Net.csrf = auth.csrf; await App.enter();
  } catch (e) { App.showAuth(false); $('#auth-error').textContent = 'Não foi possível ligar ao backend: ' + e.message; }
})();
