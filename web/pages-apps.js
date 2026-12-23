/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:6a2c388e5a6a4650 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* Applications: sites list and detail (overview, Git, analytics, domains, environment, logs, settings),
   the site creation wizard (modal) and the isolated API gateway (list, detail, creation wizard). */

const RUNTIME_TONE = r => r === 'node' ? 'ok' : r === 'php' ? 'warn' : r === 'docker' ? 'bad' : 'info';
const REQUIREMENTS = {
  static: { ram: 64 * 1048576, cpu: 0.1, disk: 200 * 1048576, note: 'Servido diretamente pelo Nginx; quase sem custo de CPU.' },
  php: { ram: 256 * 1048576, cpu: 0.5, disk: 1024 * 1048576, note: 'Workers PHP-FPM partilhados; conta ~40 MB por worker ativo.' },
  node: { ram: 512 * 1048576, cpu: 1, disk: 1024 * 1048576, note: 'Processo dedicado gerido pelo systemd, com limite próprio de memória.' },
  python: { ram: 256 * 1048576, cpu: 0.5, disk: 1024 * 1048576, note: 'Ambiente virtual por release e processo systemd; conta ~60 MB por worker.' },
  docker: { ram: 1024 * 1048576, cpu: 1, disk: 4096 * 1048576, note: 'Imagens e containers ocupam disco extra; define limites de memória no Compose.' },
  app: { ram: 1024 * 1048576, cpu: 1, disk: 3072 * 1048576, note: 'Um serviço por componente; o build de .NET e Node precisa de memória livre.' },
};
const SITE_MODES = { offline: 'Offline', soon: 'Em desenvolvimento', off: 'Desligado' };
const siteStatus = s => s.offline ? [s.offline_mode === 'soon' ? 'info' : s.offline_mode === 'off' ? 'mute' : 'warn', SITE_MODES[s.offline_mode] || 'Offline'] :s.status === 'deployed' ? ['ok', 'Publicado'] : s.status === 'failed' ? ['bad', 'Falhou'] : ['warn', 'Por publicar'];
const repoName = url => String(url || '').replace('https://github.com/', '').replace(/\.git$/, '');
const commitAgo = c => c?.date ? (typeof c.date === 'number' ? fmt.ago(c.date) : fmt.ago(Date.parse(c.date) / 1000)) : '';
const gitBadge = g => !g ? '' : g.error ? badge('mute', 'Git sem acesso') : g.behind ? badge('info', `${g.compare?.ahead_by || 'Nova'} ${g.compare?.ahead_by === 1 ? 'atualização' : 'atualizações'}`) : g.remote ? badge('ok', 'Atualizado') : '';
let ZONES = null;
const loadZones = async () => (ZONES = ZONES || await api('/zones').then(r => r.zones).catch(() => []));

/* ---------------- peças comuns a projetos, aplicações ligadas e aplicações detetadas ---------------- */
const AppUI = {
  link: (url, label) => url ? `<a class="app-url" href="${esc(url)}" target="_blank" rel="noopener" translate="no"><span>${esc(label)}</span>${icon('external')}</a>` : `<span class="app-url none">${esc(label)}</span>`,
  fact: (ico, label, value) => `<div><dt>${icon(ico)}<span>${label}</span></dt><dd>${value}</dd></div>`,
  card({ tone, status, ico, name, href, url, urlLabel, body = '', alert = '', tags = '', actions = '', tools = '' }) {
    return `<article class="panel app-card ${tone}"><header class="app-head">${H.tile(ico, tone, 'lg')}<div class="app-title"><a class="app-name" href="${esc(href)}" translate="no">${esc(name)}</a>${AppUI.link(url, urlLabel)}</div><span class="status-pill ${tone}"><i></i>${status}</span></header>`
      + `<div class="app-body">${body}</div>${alert ? `<a class="app-alert" href="${esc(href)}">${icon('download')}<span>${alert}</span>${icon('chevron')}</a>` : ''}`
      + (tags ? `<div class="app-tags">${tags}</div>` : '') + `<footer class="app-foot">${actions}<span class="spacer"></span>${tools}</footer></article>`;
  },
  /** Ícone do tipo de projeto que dá lugar ao favicon do próprio site assim que este carrega (sem favicon, fica o ícone). */
  favTile: (ico, tone, size, src) => src ? `<span class="fav-wrap ${size}">${H.tile(ico, tone, size)}<img class="site-fav" alt="" decoding="async" loading="lazy" src="${esc(src)}"></span>` : H.tile(ico, tone, size),
  hero({ tone, status, ico, name, url, urlLabel, actions = '', meta = [], alert = '', favicon = '' }) {
    return `<section class="panel app-hero ${tone}"><div class="hero-top">${AppUI.favTile(ico, tone, 'lg', favicon)}<div class="hero-title"><div class="hero-name"><h1 translate="no">${esc(name)}</h1><span class="status-pill ${tone}"><i></i>${status}</span></div><div class="hero-url">${AppUI.link(url, urlLabel)}${url ? `<button type="button" class="icon-button sm" data-copy="${esc(url)}" title="Copiar endereço" aria-label="Copiar endereço">${icon('copy')}</button>` : ''}</div></div><div class="hero-actions">${actions}</div></div>`
      + `<dl class="hero-meta">${meta.filter(Boolean).map(([k, v]) => `<div><dt>${k}</dt><dd>${v || '—'}</dd></div>`).join('')}</dl>${alert}</section>`;
  },
  stats: items => `<div class="app-stats">${items.map(([label, value, hint, ico, tone]) => `<div class="panel app-stat">${H.tile(ico, tone, 'sm')}<div><small>${label}</small><strong data-tween>${value}</strong><span>${hint}</span></div></div>`).join('')}</div>`,
  shortcut: (ico, label, hint, attrs, tag = 'button') => `<${tag} ${tag === 'button' ? 'type="button"' : ''} class="shortcut" ${attrs}>${H.tile(ico, 'info', 'sm')}<span><strong>${label}</strong><small>${hint}</small></span></${tag}>`,
  heading: (title, text, count) => `<div class="section-head"><div><h2>${title}</h2><p>${text}</p></div>${count != null ? `<span class="count">${count}</span>` : ''}</div>`,
  /** Secção recolhível (fechada por omissão); o estado aberto/fechado fica guardado neste navegador. */
  fold(key, title, text, extra, body, cls = '') {
    let open = false;
    try { open = localStorage.getItem('xdc-fold-' + key) === '1'; } catch { /* sem armazenamento */ }
    return `<details class="panel fold ${cls}" data-fold="${esc(key)}"${open ? ' open' : ''}><summary class="panel-head"><span class="fold-chevron">${icon('chevron')}</span><div class="grow2"><h2>${title}</h2><p>${text}</p></div>${extra || ''}</summary>${body}</details>`;
  },
};
// favicon carregado (resposta 200 com imagem): troca o ícone do tipo de projeto; 204 ou erro deixam o ícone como está
document.addEventListener('load', e => {
  const img = e.target;
  if (img instanceof HTMLImageElement && img.classList.contains('site-fav') && img.naturalWidth > 0) img.parentElement?.classList.add('has-fav');
}, true);
document.addEventListener('toggle', e => {
  const d = e.target;
  if (d instanceof HTMLDetailsElement && d.dataset.fold) try { localStorage.setItem('xdc-fold-' + d.dataset.fold, d.open ? '1' : '0'); } catch { /* sem armazenamento */ }
}, true);

/* ---------------- sites list ---------------- */
Pages.sites = {
  title: 'Sites e aplicações',
  async render(ctx) {
    if (ctx.id?.startsWith('linked~')) return Linked.detail(ctx);
    if (ctx.id?.startsWith('app~')) return DetectedApp.render(ctx);
    if (ctx.id) return SiteDetail.render(ctx);
    const [data, linked] = await Promise.all([api('/sites', { force: ctx.forced }), Linked.load(ctx.forced)]); App.sites = data.sites;
    // as aplicações já ligadas ao Git aparecem como projetos, não repetidas na lista do que foi detetado
    const detected = (data.detected || []).filter(a => !linked.some(r => r.project === a.id));
    const detectedApps = detected.filter(a => a.role === 'app').length;   // o mesmo número da Visão geral
    const filter = ctx.params.get('f') || 'all';
    const rows = data.sites.filter(s => filter === 'all' || s.runtime === filter);
    const shownLinked = ['all', 'docker'].includes(filter) ? linked : [];
    const total = data.sites.length + linked.length;
    const deployed = data.sites.filter(s => s.status === 'deployed').length, behind = [...data.sites, ...linked].filter(s => s.git?.behind).length;
    const card = s => {
      const [tone, label] = siteStatus(s), id = esc(s.id), type = esc(RUNTIMES[s.runtime]?.[0] || s.runtime);
      const when = s.deployed_at ? `Publicado ${fmt.ago(s.deployed_at)}` : `Criado em ${s.created_at ? new Date(s.created_at * 1000).toLocaleDateString(LOCALE) : '—'}`;
      return `<article class="panel site-card" data-site-card="${id}"><a class="site-thumb" href="#sites/${id}" aria-label="Gerir ${esc(s.name)}" data-preview="${id}">${Previews.placeholder(s)}<span class="status-pill ${tone}"><i></i>${label}</span></a>`
        + `<div class="site-meta"><div class="site-title"><a class="site-name" href="#sites/${id}" translate="no">${esc(s.access === 'internal' ? s.name : siteHost(s) || s.name)}</a><small>${type} · ${when}${s.access !== 'internal' && siteHost(s) !== s.name ? ` · <span translate="no">${esc(s.name)}</span>` : ''}</small></div>`
        + `<div class="site-tools"><button type="button" class="button sm ${s.git?.behind ? 'primary' : ''}" data-action="deploy" data-id="${id}" aria-label="${s.git?.behind ? 'Atualizar' : 'Publicar'} ${esc(s.name)}">${icon('rocket')}${s.git?.behind ? 'Atualizar' : 'Publicar'}</button><span class="spacer"></span>${s.deployed_at && s.access !== 'internal' ? `<a class="icon-button" href="${esc(siteUrl(s))}" target="_blank" rel="noopener" title="Abrir" aria-label="Abrir ${esc(siteHost(s))}">${icon('external')}</a>` : ''}${iconButton('site-preview', 'image', 'Atualizar a pré-visualização', `data-id="${id}"`)}${iconButton('site-delete', 'trash', 'Eliminar ' + s.name, `data-id="${id}"`, 'danger')}</div></div>`
        + (s.git?.behind ? `<a class="app-alert" href="#sites/${id}?tab=git">${icon('download')}<span>Há uma versão nova no GitHub</span>${icon('chevron')}</a>` : '')
        + '</article>';
    };
    const view = ['grid', 'list'].includes(ctx.params.get('v')) ? ctx.params.get('v') : (localStorage.getItem('xdc-sites-view') || 'grid');
    const listRows = rows.map(s => ({ ...s, _status: siteStatus(s)[1] }));
    const kinds = [['all', 'Todos', total], ...Object.entries(RUNTIMES).map(([k, [l]]) => [k, l, data.sites.filter(s => s.runtime === k).length + (k === 'docker' ? linked.length : 0)]).filter(([k, , n]) => n || ['static', 'node', 'php'].includes(k))];
    const toolbar = `<div class="toolbar app-toolbar"><div class="chips">${kinds.map(([k, l, n]) => `<a class="chip ${filter === k ? 'active' : ''}" href="#sites?f=${k}&v=${view}">${l}<span class="n">${n}</span></a>`).join('')}</div><span class="spacer"></span><label class="search-field">${icon('search')}<input type="search" id="site-search" placeholder="Filtrar projetos…" aria-label="Filtrar projetos" autocomplete="off"></label><div class="button-group" role="group" aria-label="Vista">${[['grid', 'Cartões', 'grid'], ['list', 'Lista', 'menu']].map(([v, l, i]) => `<a class="${view === v ? 'active' : ''}" href="#sites?f=${filter}&v=${v}" aria-label="${l}" aria-pressed="${view === v}" title="${l}">${icon(i)}</a>`).join('')}</div></div>`;
    const newCard = `<button type="button" class="panel app-card new-card" data-action="new-site">${H.tile('plus', 'info', 'lg')}<strong>Novo projeto</strong><small class="muted">Estático, Node.js, Python, PHP ou Docker a partir do GitHub</small></button>`;
    const table = rows.length ? `<section class="panel">${UI.table({ id: 'sites-list', rows: listRows, search: false, footer: false, onRow: s => App.go('sites/' + s.id), columns: [
      { key: 'name', label: 'Projeto', render: s => `<a class="table-name" href="#sites/${esc(s.id)}"><span class="site-thumb mini" data-preview="${esc(s.id)}">${s.deployed_at && Previews.known[s.id] ? Previews.placeholder(s) : AppUI.favTile(RUNTIMES[s.runtime]?.[1] || 'globe', siteStatus(s)[0], 'sm', s.deployed_at ? `/api/sites/${encodeURIComponent(s.id)}/favicon?v=${Math.round(s.deployed_at)}` : '')}</span><span><strong>${esc(s.name)}</strong><small class="mono">${esc(siteHost(s))}</small></span></a>` },
      { key: 'runtime', label: 'Tipo', render: s => `<span class="badge plain">${esc(RUNTIMES[s.runtime]?.[0] || s.runtime)}</span>${['node', 'python', 'docker'].includes(s.runtime) ? `<small class="mono">:${s.port}</small>` : ''}` },
      { key: '_status', label: 'Estado', render: s => { const [tone, label] = siteStatus(s); return `<span class="status-pill ${tone}"><i></i>${label}</span>`; } },
      { key: 'branch', label: 'Código', render: s => `${s.source === 'manual' ? '<span class="muted">Ficheiros enviados</span>' : `<span class="mono">${esc(repoName(s.repository))}</span><small>${esc(s.branch)}${s.commit ? ' · ' + esc(s.commit.slice(0, 7)) : ''}</small>`}` },
      { key: 'git', label: 'Git', sort: false, render: s => gitBadge(s.git) || '—' },
      { label: '', sort: false, align: 'right', render: s => `<div class="row-actions">${s.deployed_at ? `<a class="icon-button" href="${esc(siteUrl(s))}" target="_blank" rel="noopener" aria-label="Abrir ${esc(siteHost(s))}">${icon('external')}</a>` : ''}<button class="button tiny ${s.git?.behind ? 'primary' : ''}" data-action="deploy" data-id="${esc(s.id)}">${icon('rocket')}${s.git?.behind ? 'Atualizar' : 'Publicar'}</button>${iconButton('site-delete', 'trash', 'Eliminar ' + s.name, `data-id="${esc(s.id)}"`, 'danger')}</div>` },
    ] })}</section>` : '';
    const projects = !total ? `<section class="panel">${H.empty('O teu próximo projeto começa aqui', 'Escolhe o tipo de aplicação, liga um repositório GitHub e o domínio. O XDC prepara utilizador isolado, Nginx e releases com rollback.', 'rocket', H.btn('Criar projeto', 'new-site', 'plus', 'primary'))}</section>`
      : AppUI.heading('Os teus projetos', 'Criados ou ligados ao Git por este painel: publicam-se do repositório, com versões e reversão.', total) + toolbar
        + (view === 'list' ? table + (shownLinked.length ? `<div class="app-grid">${shownLinked.map(Linked.card).join('')}</div>` : '') : `<div class="app-grid">${shownLinked.map(Linked.card).join('')}${rows.map(card).join('')}${newCard}</div>`);
    return `<div class="page-head"><div><h1>Sites e aplicações</h1><p>Tudo o que este servidor publica: os teus projetos e as aplicações que já cá estavam.</p></div><div class="head-actions"><a class="button" href="#apis">${icon('plug')}APIs</a>${H.btn('Novo projeto', 'new-site', 'plus', 'primary')}</div></div>`
      + `<div class="statusbar panel" role="group" aria-label="Resumo dos projetos">${[['Projetos', total, linked.length ? `${linked.length} ligado${linked.length === 1 ? '' : 's'} ao Git` : 'no total'], ['Publicados', deployed + linked.filter(r => r.state === 'running').length, `${data.sites.length - deployed} por publicar`], ['Com atualização', behind, behind ? 'novos commits no GitHub' : 'tudo em dia'], ['Já no servidor', detectedApps, detected.length > detectedApps ? `+ ${detected.length - detectedApps} de apoio (proxy, bases, ferramentas)` : 'detetadas no Docker']].map(([k, v, d]) => `<div class="sb-item"><small>${k}</small><strong data-tween>${v}</strong><span class="sb-sub">${d}</span></div>`).join('')}</div>`
      + projects
      + (typeof Staging !== 'undefined' ? await Staging.section() : '')
      + Detected.apps(detected, data.services)
      + '<!--xdc:usage-->'
      + (!data.nginx.length ? '' : AppUI.fold('nginx', 'Descobertos no Nginx', `Virtual hosts existentes em conf.d e sites-enabled (só leitura) · diretório gerido <code>${esc(data.root)}</code>`, `<span class="count">${data.nginx.length}</span>`, UI.table({ id: 'nginx', rows: data.nginx, footer: false, searchKeys: n => [n.file, ...n.domains, ...n.roots, ...n.upstreams], columns: [
        { key: 'file', label: 'Configuração', render: (n, q) => `<code>${highlight(n.file, q)}</code>` },
        { key: 'domains', label: 'Domínios', render: n => `<span class="break">${esc(n.domains.join(', ') || '—')}</span>` },
        { key: 'roots', label: 'Raiz / upstream', render: n => `<span class="break mono">${esc([...n.roots, ...n.upstreams].join(', ') || '—')}</span>` },
        { key: 'tls', label: 'TLS', render: n => badge(n.tls ? 'ok' : 'mute', n.tls ? 'HTTPS' : 'HTTP') },
      ] })));
  },
};

/** Capturas reais da página inicial de cada projeto (tiradas pelo servidor com o Chromium headless). */
const Previews = {
  timer: null,
  // Capturas já conhecidas (id → data da captura). Guardadas entre visitas: a lista desenha logo a imagem, que o navegador tem em cache,
  // em vez de começar pelo marcador vazio e esperar pelo estado de cada vez que a página se redesenha.
  known: (() => { try { return JSON.parse(localStorage.getItem('xdc-previews') || '{}') || {}; } catch { return {}; } })(),
  src: (id, at) => `/api/sites/${encodeURIComponent(id)}/preview?v=${Math.round(at)}`,
  remember(list) {
    const next = {};
    for (const [id, p] of Object.entries(list)) if (p.at && p.capturable) next[id] = Math.round(p.at);
    Previews.known = next;
    try { localStorage.setItem('xdc-previews', JSON.stringify(next)); } catch { /* sem armazenamento: fica só nesta visita */ }
  },
  placeholder(s) {
    const at = s.deployed_at && Previews.known[s.id];
    if (at) return `<img class="thumb-img ready" alt="" decoding="async" src="${esc(Previews.src(s.id, at))}">`;
    // projetos «Só interno» também têm captura: o servidor abre-os pela porta interna, sem endereço público
    const internal = s.access === 'internal', waiting = !!s.deployed_at;
    return `<span class="thumb-empty">${H.tile(internal ? 'lock' : RUNTIMES[s.runtime]?.[1] || 'globe', internal ? 'mute' : 'info', 'lg')}<small>${waiting ? 'A preparar a pré-visualização…' : 'Publica para ver a pré-visualização'}</small></span>`;
  },
  apply(root, list) {
    for (const [id, p] of Object.entries(list)) {
      const box = $(`[data-preview="${CSS.escape(id)}"]`, root);
      $$(`[data-action="site-preview"][data-id="${CSS.escape(id)}"]`, root).forEach(b => { b.hidden = !p.capturable; b.classList.toggle('is-busy', p.busy); });
      if (!box) continue;
      const small = $('.thumb-empty small', box);
      if (p.at && p.capturable) {
        const src = Previews.src(id, p.at), img = $('img', box);
        if (img?.getAttribute('src') !== src) {
          // a captura nova só troca a antiga depois de carregada: o cartão nunca fica vazio pelo meio
          const next = new Image(); next.alt = ''; next.decoding = 'async'; next.className = img ? 'thumb-img ready' : 'thumb-img';
          next.onload = () => { if (!box.isConnected) return; $('.thumb-empty', box)?.remove(); $$('img', box).forEach(old => old.remove()); box.prepend(next); };
          next.src = src;
        }
      } else if (!p.capturable && $('img', box)) {
        $$('img', box).forEach(old => old.remove());      // deixou de ter página para capturar
      } else if (small && p.capturable) small.textContent = p.busy ? 'A tirar a captura…' : p.error ? 'Sem captura: ' + p.error.split(/(?<=\.)\s/)[0].slice(0, 90) : 'A preparar a pré-visualização…';
      box.classList.toggle('busy', !!p.busy);
    }
  },
  async load(root, ask = true) {
    clearTimeout(Previews.timer);
    const r = await api('/previews', { force: true }).catch(() => null);
    if (!r || !root.isConnected) return;
    // projetos publicados ainda sem captura: pede uma (o servidor tira uma de cada vez e não repete a que já está a correr)
    if (ask && r.browser) for (const [id, p] of Object.entries(r.previews)) if (p.capturable && !p.at && !p.busy && !p.error) { p.busy = true; post(`/sites/${encodeURIComponent(id)}/preview`).catch(() => { }); }
    Previews.remember(r.previews);
    Previews.apply(root, r.previews);
    if (Object.values(r.previews).some(p => p.busy)) Previews.timer = setTimeout(() => Previews.load(root, false), 4000);
  },
};
Object.assign(ACTIONS, {
  'site-preview': async el => {
    try { await post(`/sites/${encodeURIComponent(el.dataset.id)}/preview`); el.classList.add('is-busy'); UI.toast('A captura fica pronta dentro de alguns segundos.', { type: 'info', title: 'Pré-visualização' }); Previews.load(document.querySelector('#content') || document.body, false); }
    catch (e) { UI.toast(e.message, { type: 'error' }); }
  },
});

/** Testa, a partir do navegador de quem está a ver, se cada endereço abre: o servidor pode estar bem e a rede desse computador não saber ainda o nome. */
const Reach = {
  HINTS: {
    public: 'O DNS da tua rede ainda não conhece este endereço (cache do router ou do operador, até 48 h depois de mudar os nameservers). O site está online: abre noutra rede, ou muda o DNS deste computador para 1.1.1.1.',
    tunnel: 'O DNS da tua rede ainda não conhece este endereço (cache do router ou do operador, até 48 h depois de mudar os nameservers). O site está online: abre noutra rede, ou muda o DNS deste computador para 1.1.1.1.',
    subdomain: 'O DNS da tua rede ainda não conhece este endereço (cache do router ou do operador, até 48 h depois de mudar os nameservers). O site está online: abre noutra rede, ou muda o DNS deste computador para 1.1.1.1.',
    domain: 'O DNS da tua rede ainda não conhece este endereço ou não aponta para este servidor.',
    tailscale: 'Liga o Tailscale neste computador (e confirma que a firewall deixa passar a porta).',
    lan: 'Só abre a partir da mesma rede do servidor.',
  },
  test: url => new Promise(done => {
    const stop = new AbortController(), timer = setTimeout(() => { stop.abort(); finish(false); }, 7000);
    // endereço criado depois de a página abrir: a política de segurança ainda não o conhece e o teste não diz nada (null), em vez de dizer «não abre»
    let blocked = false;
    const origin = url.split('/').slice(0, 3).join('/'), onBlock = e => { if (String(e.blockedURI || '').startsWith(origin)) blocked = true; };
    const finish = ok => { clearTimeout(timer); document.removeEventListener('securitypolicyviolation', onBlock); done(blocked ? null : ok); };
    document.addEventListener('securitypolicyviolation', onBlock);
    fetch(url, { mode: 'no-cors', cache: 'no-store', signal: stop.signal }).then(() => finish(true)).catch(() => setTimeout(() => finish(false), 50));
  }),
  async run(root) {
    await Promise.all($$('[data-reach]', root).map(async node => {
      node.innerHTML = '<span class="badge">A testar neste computador…</span>';
      const ok = await Reach.test(node.dataset.reach);
      if (!node.isConnected) return;
      if (ok === null) { node.innerHTML = '<span class="badge">Atualiza a página para testar</span>'; return; }
      node.innerHTML = ok ? badge('ok', 'Abre neste computador') : badge('warn', 'Não abre neste computador');
      if (!ok) node.title = Reach.HINTS[node.dataset.kind] || '';
      if (!ok && Reach.HINTS[node.dataset.kind]) node.closest('.row')?.insertAdjacentHTML('afterend', `<p class="muted reach-hint">${esc(Reach.HINTS[node.dataset.kind])}</p>`);
    }));
  },
};

Pages.sites.mount = (ctx, root) => {
  if (ctx.id && ctx.state.tab === 'resumo') { Reach.run(root); Previews.load(root, false); }
  // a política de segurança não deixa usar style="" no HTML: a largura de cada barra é posta aqui
  if (ctx.id && ctx.state.tab === 'analytics') $$('.traffic-list li[data-w]', root).forEach(li => li.style.setProperty('--w', li.dataset.w + '%'));
  if (!ctx.id) {
    const v = ctx.params.get('v');
    if (v === 'list' || v === 'grid') localStorage.setItem('xdc-sites-view', v);
    Previews.load(root);
    const input = $('#site-search', root); if (!input) return;
    input.oninput = () => { const q = input.value.trim().toLowerCase(); $$('.app-card:not(.new-card), .site-card', root).forEach(c => { c.hidden = !!q && !c.textContent.toLowerCase().includes(q); }); const dt = $('[data-dt-search]', root); if (dt) { dt.value = input.value; dt.dispatchEvent(new Event('input')); } };
  } else if (ctx.state.tab === 'ficheiros') FileManager.mount($('#fm-root', root), 'site', ctx.id);
};

/* ---------------- site detail ---------------- */
const SITE_TABS = [['resumo', 'Resumo', 'grid'], ['git', 'Git e deploys', 'git'], ['analytics', 'Análises', 'activity'], ['dominios', 'Domínios', 'globe'], ['ficheiros', 'Ficheiros', 'folder'], ['ambiente', 'Variáveis', 'key'], ['logs', 'Registos', 'terminal'], ['definicoes', 'Definições', 'settings']];
/** Todos os endereços do projeto, quem consegue abrir cada um, e o link público temporário. */
const siteAccess = (s, a) => {
  if (!a) return '';
  const rows = a.list.map(x => `<div class="row wrap"><div class="grow2"><strong>${esc(x.label)}</strong><br><small class="muted">${esc(x.hint)}</small></div><a class="app-url" href="${esc(x.url)}" target="_blank" rel="noopener" translate="no"><span>${esc(x.url)}</span>${icon('external')}</a><button type="button" class="button tiny" data-copy="${esc(x.url)}">${icon('copy')}Copiar</button><span class="reach" data-reach="${esc(x.url)}" data-kind="${esc(x.kind)}"></span>${x.can_primary ? H.btn('Usar como endereço principal', 'site-primary', 'check', 'tiny primary', `data-id="${esc(s.id)}" data-domain="${esc(x.host)}"`) : ''}</div>`).join('');
  const share = !s.deployed_at ? '' : a.quick.active ? H.btn('Desligar link público', 'site-unshare', 'close', 'sm', `data-id="${esc(s.id)}"`) : H.btn('Criar link público temporário', 'site-share', 'cloud', a.behind_nat ? 'primary sm' : 'sm', `data-id="${esc(s.id)}"`);
  return `<section class="panel"><div class="panel-head"><div><h2>Como aceder</h2><p>${a.behind_nat ? 'O servidor não tem IP público: de fora da rede usa Tailscale, um link público ou um domínio com Cloudflare Tunnel.' : 'Endereços por onde este projeto responde.'}</p></div>${share}</div><div class="panel-body stack">${rows || '<p class="muted">Ainda sem endereços.</p>'}</div></section>`;
};

Object.assign(ACTIONS, {
  'site-primary': el => operation({ title: 'Usar como endereço principal', icon: 'globe', confirmLabel: 'Usar', message: `O projeto passa a abrir por <code>${esc(el.dataset.domain)}</code> (HTTPS da Cloudflare). O acesso por IP e porta é desligado e as estatísticas e a limpeza de cache seguem este endereço.`, details: ['Os ficheiros e as versões do projeto não são tocados.', 'Podes voltar ao acesso por IP em Definições.'], request: () => post('/sites/' + encodeURIComponent(el.dataset.id) + '/primary-domain', { domain: el.dataset.domain }), success: 'Endereço principal atualizado.' }).then(() => App.rerender()),
  'site-share': el => operation({ title: 'Criar link público temporário', icon: 'cloud', confirmLabel: 'Criar link', message: 'A Cloudflare cria um endereço <code>trycloudflare.com</code> que abre este projeto de qualquer lugar. <strong>Quem tiver o link consegue entrar.</strong>', details: ['Não precisa de conta, domínio nem portas abertas.', 'Instala o cloudflared se faltar.', 'O endereço muda se for desligado ou se o servidor reiniciar.'], request: () => post('/tunnel/quick/' + encodeURIComponent(el.dataset.id)) }),
  'site-unshare': el => operation({ title: 'Desligar o link público', icon: 'close', confirmLabel: 'Desligar', message: 'O endereço temporário deixa de funcionar.', request: () => api('/tunnel/quick/' + encodeURIComponent(el.dataset.id), { method: 'DELETE' }), success: 'Link desligado.' }),
});

/* ---------------- variáveis de ambiente e base de dados do projeto ---------------- */
const restartField = { name: 'restart', label: 'Reiniciar o projeto para carregar já', type: 'switch', value: true };
const ENV_MANAGED = ['PORT', 'HOST', 'NODE_ENV', 'PATH', 'HOME', 'LD_PRELOAD', 'LD_LIBRARY_PATH', 'ASPNETCORE_URLS'];
const ENV_PUBLIC = /^(VITE_|REACT_APP_|NEXT_PUBLIC_|NUXT_PUBLIC_|PUBLIC_)/;
const ENV_NAME = /^[A-Za-z_][A-Za-z0-9_]{0,99}$/;
/** O que a página de variáveis sabe: nomes vindos do servidor e só os valores que um administrador pediu para ver (nunca guardados). */
const EnvState = { site: null, rows: [], values: {}, shown: new Set(), all: false, canReveal: false, canEdit: true };
const envTableId = id => 'env-' + id;
const envServiced = s => ['node', 'python', 'docker', 'app'].includes(s?.runtime);

/** Depois de gravar: as variáveis só entram quando o processo volta a arrancar. Pergunta se é agora ou depois. */
function envAfterSave(id, skipped = []) {
  const s = EnvState.site?.id === id ? EnvState.site : (App.sites || []).find(x => x.id === id);
  if (skipped.length) UI.toast(`Ignoradas por serem geridas pelo painel: ${skipped.join(', ')}`, { type: 'warning', title: 'Algumas variáveis não entraram' });
  if (!s?.deployed_at || !envServiced(s)) {
    UI.toast(s?.runtime === 'static' ? 'Num site estático as variáveis VITE_/REACT_APP_ entram no próximo «Publicar».' : s?.runtime === 'php' ? 'O PHP lê o .env a cada pedido: já está em uso.' : 'Entram na primeira publicação.', { type: 'success', title: 'Variáveis guardadas' });
    return;
  }
  const h = UI.dialog({ title: 'Reiniciar o projeto?', eyebrow: s.name, icon: 'refresh', size: 'sm',
    body: `<p>As variáveis ficaram guardadas no servidor. O projeto só as lê quando volta a arrancar: reiniciar agora corta as ligações abertas durante uns segundos.</p>`,
    footer: `<button type="button" class="button" data-close>Depois</button><button type="button" class="button primary" data-restart-now>${icon('refresh')}Reiniciar agora</button>` });
  $('[data-restart-now]', h.el).onclick = async () => {
    try { const r = await post(`/sites/${encodeURIComponent(id)}/restart`); if (r.job_id) Jobs.track(r.job_id, 'Reiniciar ' + id); h.close(); }
    catch (e) { UI.toast(e.message, { type: 'error' }); }
  };
}

async function saveEnv(id, body, ask = !('restart' in body)) {
  const r = await post(`/sites/${encodeURIComponent(id)}/environment`, { mode: 'merge', ...body, restart: !!body.restart });
  if (r.job_id) Jobs.track(r.job_id, 'Variáveis de ' + id);
  if (ask) envAfterSave(id, r.skipped);
  else UI.toast(r.skipped?.length ? `Ignoradas por serem geridas pelo painel: ${r.skipped.join(', ')}` : 'Guardadas no servidor.', { type: 'success', title: 'Variáveis guardadas' });
  App.rerender();
}

/** Célula «Valor»: pontos por omissão; o olho pede o valor ao servidor (só administradores, fica no registo de auditoria). */
function envValueCell(r) {
  const id = EnvState.site?.id || '';
  if (r.managed && !r.in_file) return `<span class="env-value"><span class="mono">${esc(r.value || '')}</span></span>`;
  const shown = EnvState.shown.has(r.name) && r.name in EnvState.values, value = EnvState.values[r.name];
  const eye = EnvState.canReveal ? `<button type="button" class="icon-button sm" data-action="env-reveal" data-id="${esc(id)}" data-name="${esc(r.name)}" aria-label="${shown ? 'Ocultar' : 'Mostrar'} ${esc(r.name)}" title="${shown ? 'Ocultar' : 'Mostrar valor'}">${icon(shown ? 'eye' : 'eye-off')}</button>` : `<span class="faint" title="Só administradores veem os valores">${icon('eye-off')}</span>`;
  const text = shown ? (value === '' ? '<span class="faint">(vazia)</span>' : `<span class="mono env-plain">${esc(value)}</span><button type="button" class="icon-button sm" data-copy="${esc(value)}" aria-label="Copiar" title="Copiar">${icon('copy')}</button>`) : '<span class="env-dots" aria-label="Oculto">••••••••••••</span>';
  return `<span class="env-value">${eye}${text}</span>`;
}
function envRedraw() {
  if (!EnvState.site) return;
  UI.updateTable(envTableId(EnvState.site.id), EnvState.rows);
  const all = $('[data-action="env-reveal-all"]');
  if (all) all.innerHTML = `${icon(EnvState.all ? 'eye-off' : 'eye')}${EnvState.all ? 'Ocultar valores' : 'Mostrar todos os valores'}`;
}
// os valores revelados só vivem enquanto a página do projeto está aberta
window.addEventListener('hashchange', () => { if (!location.hash.includes('tab=ambiente')) Object.assign(EnvState, { values: {}, shown: new Set(), all: false }); });

/** Resumo do que um .env importado muda (só nomes: os valores atuais não saem do servidor). */
function envDiffHtml(d) {
  const group = (label, tone, names) => names.length ? `<div class="env-diff-group"><strong>${badge(tone, `${label}: ${names.length}`)}</strong><div class="env-diff-names">${names.map(n => `<code>${esc(n)}</code>`).join(' ')}</div></div>` : '';
  return `<div class="env-diff"><p>${[d.add.length && `adicionar <strong>${d.add.length}</strong>`, d.change.length && `alterar <strong>${d.change.length}</strong>`, d.same.length && `sem mudança <strong>${d.same.length}</strong>`].filter(Boolean).join(', ')}.</p>`
    + group('Novas', 'ok', d.add) + group('Alteradas', 'warn', d.change) + group('Sem mudança', 'mute', d.same) + group('Ignoradas (geridas pelo painel)', 'mute', d.skipped)
    + (d.empty.length ? `<p class="muted">Ficam vazias: ${d.empty.map(n => `<code>${esc(n)}</code>`).join(' ')}.</p>` : '')
    + (d.kept.length ? `<p class="muted">As outras ${d.kept.length} variáveis do projeto ficam como estão.</p>` : '') + '</div>';
}

/** Valida em direto uma chave e um valor, como o servidor faz. Devolve { error, warn }. */
function envCheck(name, value, editing) {
  const n = name.trim();
  if (!n) return { error: '' };
  if (!ENV_NAME.test(n)) return { error: 'Usa letras, números e _ (sem espaços), a começar por letra ou _.' };
  if (ENV_MANAGED.includes(n.toUpperCase())) return { error: `${n} é definida pelo painel em cada serviço e não se altera aqui.` };
  if (/[\r\n]/.test(value)) return { error: 'O valor tem de ficar numa só linha.' };
  if (value.length > 8192) return { error: 'O valor é demasiado longo (máximo 8192 caracteres).' };
  const warn = [];
  if (!editing && EnvState.rows.some(r => r.name === n && r.in_file)) warn.push(`${n} já existe: o valor atual é substituído.`);
  if (ENV_PUBLIC.test(n)) warn.push('Começa por um prefixo de frontend: entra no build e fica visível no navegador. Não metas segredos.');
  if (value !== value.trim()) warn.push('O valor tem espaços no início ou no fim.');
  return { error: '', warn };
}

const EnvForms = {
  /** Modal simples Chave/Valor, como na Hostinger: o botão só acende quando a variável é válida. */
  add(id, name = '') {
    const editing = !!name, known = EnvState.values[name];
    const h = UI.dialog({ title: editing ? 'Editar variável de ambiente' : 'Adicione variável de ambiente', eyebrow: EnvState.site?.name || id, icon: 'key', size: 'sm',
      body: `<form class="ui-form env-form" novalidate><p class="form-error" hidden></p>
        <label class="field wide"><span class="field-label"><span>Chave</span></span><input name="name" class="mono" autocomplete="off" spellcheck="false" placeholder="ex. NOME_EXEMPLO" value="${esc(name)}" ${editing ? 'readonly' : 'autofocus'}></label>
        <label class="field wide"><span class="field-label"><span>Valor</span></span><div class="input-group"><input name="value" class="mono" type="${editing && known != null ? 'text' : 'password'}" autocomplete="off" spellcheck="false" placeholder="${editing && known == null ? 'Novo valor (o atual não é mostrado)' : 'por exemplo l9JU23NF394R6HH'}" value="${esc(known ?? '')}" ${editing ? 'autofocus' : ''}><button type="button" class="icon-button" data-reveal aria-label="Mostrar">${icon('eye')}</button></div></label>
        <div class="env-live" aria-live="polite"></div></form>`,
      footer: `<button type="button" class="button" data-close>Cancelar</button><button type="button" class="button primary" data-ok disabled>${editing ? 'Guardar' : 'Adicionar'}</button>` });
    const form = $('form', h.el), ok = $('[data-ok]', h.el), live = $('.env-live', h.el), err = $('.form-error', h.el);
    const sync = () => {
      const r = envCheck(form.elements.name.value, form.elements.value.value, editing);
      live.innerHTML = r.error ? `<p class="field-error">${esc(r.error)}</p>` : (r.warn || []).map(w => `<p class="help">${icon('info')} ${esc(w)}</p>`).join('');
      ok.disabled = !!r.error || !form.elements.name.value.trim() || (editing && known != null && form.elements.value.value === known);
    };
    form.addEventListener('input', sync);
    form.addEventListener('click', e => { const r = e.target.closest('[data-reveal]'); if (r) { const i = r.previousElementSibling; i.type = i.type === 'password' ? 'text' : 'password'; r.innerHTML = icon(i.type === 'password' ? 'eye' : 'eye-off'); } });
    form.addEventListener('submit', e => { e.preventDefault(); if (!ok.disabled) ok.click(); });
    form.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); if (!ok.disabled) ok.click(); } });
    ok.onclick = async () => {
      const n = form.elements.name.value.trim(), v = form.elements.value.value;
      ok.classList.add('is-busy'); ok.disabled = true; err.hidden = true;
      try {
        await post(`/sites/${encodeURIComponent(id)}/environment`, { mode: 'merge', values: { [n]: v } }).then(r => { h.close(); delete EnvState.values[n]; envAfterSave(id, r.skipped); App.rerender(); });
      } catch (e2) { err.textContent = e2.message; err.hidden = false; ok.classList.remove('is-busy'); ok.disabled = false; }
    };
    sync();
    return h;
  },
  paste: id => UI.form({ title: 'Importar .env', eyebrow: EnvState.site?.name || id, icon: 'upload', size: 'lg', submitLabel: 'Importar variáveis',
    intro: H.notice('Cola o conteúdo de um ficheiro <code>.env</code> ou escolhe o ficheiro. As variáveis juntam-se às que já existem (as com o mesmo nome são substituídas). <code>PORT</code>, <code>HOST</code> e <code>NODE_ENV</code> são do painel e ficam de fora.'),
    fields: [{ type: 'html', name: 'pick', html: `<label class="button sm">${icon('file')}Escolher ficheiro .env<input type="file" hidden data-env-file></label>` },
      { name: 'dotenv', label: 'Conteúdo do .env', type: 'textarea', rows: 12, wide: true, required: true, trim: false, mono: true, placeholder: 'APP_ORIGIN=https://exemplo.pt\nDATA_ENCRYPTION_KEY=…',
        validate: v => { const bad = String(v || '').split(/\r?\n/).map((l, i) => [l.trim().replace(/^export\s+/, ''), i + 1]).find(([l]) => l && !l.startsWith('#') && !/^[A-Za-z_][A-Za-z0-9_]*\s*=/.test(l)); return bad ? `Linha ${bad[1]}: usa NOME=valor.` : ''; },
        help: 'Lido no teu computador: o ficheiro só vai para o servidor quando carregas em «Importar variáveis».' },
      { type: 'html', name: 'summary', html: '<p class="muted env-import-summary"></p>' }],
    onChange: (v, h) => {
      const lines = String(v.dotenv || '').split(/\r?\n/).map(l => l.trim().replace(/^export\s+/, '')).filter(l => /^[A-Za-z_][A-Za-z0-9_]*\s*=/.test(l));
      const names = lines.map(l => l.split('=')[0].trim()), managed = names.filter(n => ENV_MANAGED.includes(n.toUpperCase()));
      const replaced = names.filter(n => EnvState.rows.some(r => r.name === n && r.in_file && !r.managed));
      const out = $('.env-import-summary', h.el);
      if (out) out.textContent = names.length ? `${names.length} variáve${names.length === 1 ? 'l' : 'is'} reconhecida${names.length === 1 ? '' : 's'}${replaced.length ? ` · ${replaced.length} substitui${replaced.length === 1 ? '' : 'em'} valores atuais` : ''}${managed.length ? ` · ignoradas: ${managed.join(', ')}` : ''}.` : '';
    },
    async onSubmit(v) {
      const d = await post(`/sites/${encodeURIComponent(id)}/environment/diff`, { dotenv: v.dotenv });
      if (!d.add.length && !d.change.length) { UI.toast(d.same.length ? 'Todas as variáveis do ficheiro já têm estes valores: nada a mudar.' : 'O ficheiro não tem variáveis para importar.', { type: 'info' }); return false; }
      const ok = await UI.confirm({ title: 'Confirmar importação', icon: 'upload', eyebrow: EnvState.site?.name || id, confirmLabel: 'Aplicar alterações', message: envDiffHtml(d) });
      if (!ok) return false;
      await saveEnv(id, { dotenv: v.dotenv });
    } }),
  generate: id => UI.form({ title: 'Gerar segredo no servidor', eyebrow: id, icon: 'key', submitLabel: 'Gerar',
    intro: H.notice('O valor é criado no servidor e nunca é mostrado. Se estás a migrar dados já cifrados, não geres: cola a chave que usavas.', 'warning'),
    fields: [{ name: 'name', label: 'Nome', required: true, mono: true, placeholder: 'DATA_ENCRYPTION_KEY', pattern: '[A-Za-z_][A-Za-z0-9_]*', patternMessage: 'Letras, números e _.' },
      { name: 'kind', label: 'Formato', type: 'select', options: [{ value: 'hex32', label: '64 caracteres hexadecimais (32 bytes)' }, { value: 'base64', label: 'Texto longo aleatório' }, { value: 'password', label: 'Palavra-passe' }] }, restartField],
    onSubmit: v => saveEnv(id, { generate: { [v.name]: v.kind }, restart: !!v.restart }) }),
};

const ProjectLinks = {
  async connect(id) {
    const { projects } = await api(`/sites/${encodeURIComponent(id)}/neighbors`, { force: true });
    const options = projects.flatMap(p => [p.internal ? { value: p.internal, label: `${p.name} · ${I18n.t('interno')} (${p.internal})` } : null, p.public ? { value: p.public, label: `${p.name} · ${I18n.t('público')} (${p.public})` } : null].filter(Boolean));
    if (!options.length) { UI.toast('Ainda não há outro projeto a que ligar.', { type: 'info' }); return; }
    UI.form({ title: 'Ligar a outro projeto', eyebrow: id, icon: 'link', size: 'lg', submitLabel: 'Guardar ligação',
      intro: H.notice('<strong>Público</strong> para tudo o que corre no navegador (e para redirecionamentos). <strong>Interno</strong> só para pedidos feitos pelo próprio servidor do projeto: é mais rápido e não sai da máquina, mas o navegador não o consegue abrir.'),
      fields: [{ name: 'value', label: 'Destino', type: 'select', wide: true, options },
        { name: 'name', label: 'Nome da variável', required: true, mono: true, wide: true, placeholder: 'API_INTERNAL_URL', pattern: '[A-Za-z_][A-Za-z0-9_]*', patternMessage: 'Letras, números e _.', help: 'Usa o nome que o teu código lê, por exemplo REACT_APP_API_URL (público) ou API_INTERNAL_URL (interno).' }, restartField],
      onSubmit: v => saveEnv(id, { values: { [v.name]: v.value }, restart: !!v.restart }) });
  },
  async check(id) {
    const handle = UI.dialog({ title: 'Testar ligações', eyebrow: id, icon: 'activity', size: 'lg', body: '<div class="typing"><i></i><i></i><i></i></div>', footer: '<span class="left"></span><button type="button" class="button" data-close>Fechar</button>' });
    try {
      const { results } = await post(`/sites/${encodeURIComponent(id)}/check-links`);
      handle.setBody(`<div class="stack">${H.notice('Os pedidos saem do próprio servidor, para cada endereço do .env e para cada base de dados ligada. Os valores não são mostrados.')}${results.map(r => `<div class="row wrap">${badge(r.ok ? 'ok' : 'bad', r.ok ? 'Responde' : 'Falhou')}<div class="grow2"><strong class="mono">${esc(I18n.t(r.name))}</strong><br><small class="muted"><span class="mono">${esc(r.target)}</span> · <span>${esc(r.detail)}</span></small></div></div>`).join('') || '<p class="muted">Não há endereços nem bases de dados para testar.</p>'}</div>`);
    } catch (e) { handle.setBody(H.notice(esc(e.message), 'warning')); }
  },
};

document.addEventListener('change', async e => {
  const input = e.target.closest?.('[data-env-file]');
  if (!input || !input.files[0]) return;
  if (input.files[0].size > 200000) { UI.toast('O ficheiro é demasiado grande para um .env.', { type: 'error' }); return; }
  const area = input.closest('form')?.querySelector('textarea[name="dotenv"]');
  if (area) { area.value = await input.files[0].text(); area.dispatchEvent(new Event('input', { bubbles: true })); }
});

const ProjectDb = {
  async panel(s) {
    const d = await api('/projectdb/' + encodeURIComponent(s.id), { force: true }).catch(() => null);
    if (!d) return '';
    const id = `data-id="${esc(s.id)}"`;
    const rows = d.links.map(l => `<div class="row wrap"><div class="grow2"><strong class="mono">${esc(l.name)}</strong><br><small class="muted">${l.engine === 'postgresql' ? 'PostgreSQL' : 'MariaDB'} · variáveis ${esc(l.prefix)}DB_*</small></div>${H.btn('Importar .sql', 'db-import', 'upload', 'sm', `${id} data-prefix="${esc(l.prefix)}"`)}${d.files.length ? H.btn('Importar do repositório', 'db-import-repo', 'download', 'sm', `${id} data-prefix="${esc(l.prefix)}"`) : ''}</div>`).join('');
    return `<section class="panel"><div class="panel-head"><div><h2>Base de dados do projeto</h2><p>O painel cria a base e uma conta só dela, e escreve a ligação no .env. A palavra-passe é gerada no servidor.</p></div>${H.btn('Criar base de dados', 'db-project', 'database', 'primary sm', id)}</div><div class="panel-body stack">${rows || '<p class="muted">Sem base de dados ligada.</p>'}</div></section>`;
  },
  create(id) {
    const name = id.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^[^a-z]+/, '').slice(0, 30);
    UI.form({ title: 'Criar base de dados', eyebrow: id, icon: 'database', submitLabel: 'Criar', values: { name },
      fields: [{ name: 'engine', label: 'Motor', type: 'select', options: [{ value: 'mariadb', label: 'MariaDB (compatível com MySQL)' }, { value: 'postgresql', label: 'PostgreSQL' }] },
        { name: 'name', label: 'Nome da base', required: true, mono: true, pattern: '[a-z][a-z0-9_]{1,30}', patternMessage: 'Minúsculas, números e _.' },
        { name: 'prefix', label: 'Prefixo das variáveis (opcional)', mono: true, placeholder: 'TIM_', pattern: '([A-Z][A-Z0-9]{0,20}_)?', patternMessage: 'Maiúsculas terminadas em _.', help: 'Vazio: DB_HOST, DB_NAME… Para uma segunda base usa, por exemplo, TIM_.' },
        { name: 'overwrite', label: 'Substituir a ligação que já esteja no .env', type: 'switch', value: false }],
      async onSubmit(v) { const r = await post('/projectdb/' + encodeURIComponent(id), { engine: v.engine, name: v.name, prefix: v.prefix || '', overwrite: !!v.overwrite }); Jobs.track(r.job_id, 'Base de dados de ' + id); Jobs.open(r.job_id); App.refreshSoon(); } });
  },
  upload(id, prefix) {
    UI.form({ title: 'Importar ficheiro SQL', eyebrow: id, icon: 'upload', submitLabel: 'Importar',
      intro: H.notice('Aceita <code>.sql</code> ou <code>.sql.gz</code>, por exemplo a exportação do phpMyAdmin. Corre só dentro da base deste projeto e para no primeiro erro.'),
      fields: [{ type: 'html', name: 'pick', html: `<label class="field wide"><span>Ficheiro</span><input type="file" accept=".sql,.gz" data-sql-file required></label>` }],
      async onSubmit(v, handle) {
        const file = (handle?.el || document).querySelector('[data-sql-file]')?.files[0];
        if (!file) throw Error('Escolhe um ficheiro .sql.');
        const response = await fetch(`/api/projectdb/${encodeURIComponent(id)}/import?prefix=${encodeURIComponent(prefix)}`, { method: 'PUT', body: file, headers: { 'X-CSRF-Token': Net.csrf } });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw Error(data.detail || 'Não foi possível enviar o ficheiro.');
        Jobs.track(data.job_id, 'Importação de ' + id); Jobs.open(data.job_id);
      } });
  },
  async repository(id, prefix) {
    const d = await api('/projectdb/' + encodeURIComponent(id), { force: true });
    UI.form({ title: 'Importar do repositório', eyebrow: id, icon: 'download', submitLabel: 'Importar',
      intro: H.notice('Corre um ficheiro SQL que vem no código (o esquema, por exemplo) na base deste projeto.'),
      fields: [{ name: 'file', label: 'Ficheiro', type: 'select', options: d.files.map(f => ({ value: f, label: f })) }],
      async onSubmit(v) { const r = await post(`/projectdb/${encodeURIComponent(id)}/import-repository`, { file: v.file, prefix }); Jobs.track(r.job_id, 'Importação de ' + id); Jobs.open(r.job_id); } });
  },
};

Object.assign(ACTIONS, {
  'env-add': el => EnvForms.add(el.dataset.id),
  'env-link': el => ProjectLinks.connect(el.dataset.id),
  'env-check': el => ProjectLinks.check(el.dataset.id),
  'env-paste': el => EnvForms.paste(el.dataset.id),
  'env-generate': el => EnvForms.generate(el.dataset.id),
  'env-edit': el => EnvForms.add(el.dataset.id, el.dataset.name),
  'env-export': async el => {
    const id = el.dataset.id;
    const ok = await UI.confirm({ title: 'Exportar .env', icon: 'download', eyebrow: EnvState.site?.name || id, confirmLabel: 'Descarregar', message: 'O ficheiro tem <strong>todos os valores, incluindo segredos</strong> (palavras-passe, chaves de API).', details: ['Guarda-o num local seguro e não o envies para o Git nem por email.', 'A exportação fica registada na auditoria.'] });
    if (!ok) return;
    const a = document.createElement('a'); a.href = `/api/sites/${encodeURIComponent(id)}/environment/export`; a.download = `${id}.env`; document.body.append(a); a.click(); a.remove();
  },
  'env-remove': async el => {
    const { id, name } = el.dataset;
    const done = await UI.confirm({ title: 'Apagar variável', icon: 'trash', danger: true, confirmLabel: 'Apagar', eyebrow: EnvState.site?.name || id,
      message: `Apagar <code>${esc(name)}</code> do ficheiro <code>.env</code> deste projeto?`, details: ['O código que a lê passa a receber um valor vazio depois de reiniciar.', 'Não há forma de recuperar o valor depois de apagado.'],
      action: () => post(`/sites/${encodeURIComponent(id)}/environment`, { mode: 'merge', remove: [name] }) });
    if (!done) return;
    delete EnvState.values[name]; EnvState.shown.delete(name);
    envAfterSave(id); App.rerender();
  },
  'env-reveal': async el => {
    const { id, name } = el.dataset;
    if (EnvState.shown.has(name)) { EnvState.shown.delete(name); envRedraw(); return; }
    try {
      if (!(name in EnvState.values)) Object.assign(EnvState.values, (await post(`/sites/${encodeURIComponent(id)}/environment/reveal`, { names: [name] })).values);
      EnvState.shown.add(name); envRedraw();
    } catch (e) { UI.toast(e.message, { type: 'error' }); }
  },
  'env-reveal-all': async el => {
    const id = el.dataset.id;
    if (EnvState.all) { EnvState.all = false; EnvState.shown.clear(); envRedraw(); return; }
    try {
      Object.assign(EnvState.values, (await post(`/sites/${encodeURIComponent(id)}/environment/reveal`, { all: true })).values);
      EnvState.all = true; EnvState.rows.forEach(r => r.in_file && EnvState.shown.add(r.name)); envRedraw();
    } catch (e) { UI.toast(e.message, { type: 'error' }); }
  },
  'db-project': el => ProjectDb.create(el.dataset.id),
  'db-import': el => ProjectDb.upload(el.dataset.id, el.dataset.prefix),
  'db-import-repo': el => ProjectDb.repository(el.dataset.id, el.dataset.prefix),
});

const SiteDetail = {
  async render(ctx) {
    const data = await api('/sites/' + encodeURIComponent(ctx.id), { force: true });
    const s = data.site, tab = SITE_TABS.some(t => t[0] === ctx.params.get('tab')) ? ctx.params.get('tab') : 'resumo';
    ctx.state = { site: s, tab };
    const [tone, label] = siteStatus(s), manual = s.source === 'manual', ci = s.commit_info, behind = data.git?.behind;
    const head = `<div class="crumbs"><a href="#sites">Sites e aplicações</a><span class="slash">/</span><span class="mono">${esc(s.id)}</span></div>`
      + AppUI.hero({
        tone, status: label, ico: RUNTIMES[s.runtime]?.[1] || 'globe', name: s.name, url: s.deployed_at ? siteUrl(s) : '', urlLabel: siteHost(s),
        favicon: s.deployed_at ? `/api/sites/${encodeURIComponent(s.id)}/favicon?v=${Math.round(s.deployed_at)}` : '',
        actions: (s.deployed_at ? `<a class="button" href="${esc(siteUrl(s))}" target="_blank" rel="noopener">${icon('external')}Abrir</a>` : '')
          + (s.deployed_at && s.access !== 'internal' ? H.btn(s.offline ? 'Estado: ' + (SITE_MODES[s.offline_mode] || 'Offline') : 'Tirar do ar', 'site-offline', 'power', s.offline ? 'primary' : '',`data-id="${esc(s.id)}" data-on="${s.offline ? '' : '1'}"`) : '') + MoreMenu.button([{ label: 'Rollback para a versão anterior', icon: 'refresh', action: 'rollback', danger: true, data: { id: s.id }, disabled: s.previous ? '' : 'Sem release anterior' }]) + H.btn(behind ? 'Publicar última versão' : 'Publicar', 'deploy', 'rocket', 'primary', `data-id="${esc(s.id)}"`),
        meta: [['Tipo', esc(RUNTIMES[s.runtime]?.[0] || s.runtime)], ['Código', manual ? 'Ficheiros enviados' : `<a class="section-link" href="${esc(s.repository.replace(/\.git$/, ''))}" target="_blank" rel="noopener" translate="no">${esc(repoName(s.repository))}</a>`], !manual && ['Branch', `<code>${esc(s.branch)}</code>`],
          ['Versão', s.commit ? `<code>${esc(s.commit.slice(0, 7))}</code> <span title="${esc(ci?.message || '')}">${esc(ci?.message || '')}</span>` : ''], ['Publicado', s.deployed_at ? fmt.ago(s.deployed_at) : ''], ['Deploy automático', s.auto_deploy ? 'Ativo' : 'Desligado']],
        alert: behind ? `<a class="app-alert" href="#sites/${esc(s.id)}?tab=git">${icon('download')}<span><strong>Nova versão no GitHub:</strong> ${data.git.compare?.ahead_by || ''} commit(s) em <code>${esc(s.branch)}</code> · <code>${esc(data.git.remote.sha.slice(0, 7))}</code> ${esc(data.git.remote.message)}</span>${icon('chevron')}</a>` : '',
      })
      + `<div class="tabs" role="tablist">${SITE_TABS.filter(([id]) => !(manual && id === 'git')).map(([id, l, i]) => `<a href="#sites/${esc(s.id)}?tab=${id}" role="tab" class="${id === tab ? 'active' : ''}" aria-selected="${id === tab}">${icon(i)}${l}${id === 'git' && behind ? '<span class="count">!</span>' : ''}</a>`).join('')}</div>`;
    const closed = (data.firewall?.ports || []).filter(p => p.blocked).map(p => p.port);
    const wall = closed.length ? H.notice(`<strong>A firewall bloqueia ${closed.map(p => `<code>${esc(p)}</code>`).join(' ')}:</strong> de fora ninguém consegue abrir este projeto. <button type="button" class="button tiny" data-action="site-firewall" data-id="${esc(s.id)}">Abrir na firewall</button>`, 'warning', 'shield') : '';
    return head + wall + `<div id="site-tab" class="stack">${tab === 'resumo' ? siteAccess(s, data.addresses) + (typeof Staging !== 'undefined' ? await Staging.panel(s) : '') : ''}${await SiteTabs[tab](s, data, ctx)}</div>`;
  },
};
/** Histórico permanente de publicações do projeto: deploys, atualizações automáticas, webhooks, rollbacks, promoções e ligar/desligar. */
const DeployHistory = {
  ICONS: { deploy: ['rocket', 'info'], auto: ['refresh', 'info'], webhook: ['github', 'info'], rollback: ['refresh', 'warn'], promote: ['eye', 'info'], offline: ['power', 'mute'], online: ['power', 'ok'] },
  FILTERS: [['all', 'Todas'], ['deploys', 'Publicações'], ['rollback', 'Rollbacks'], ['power', 'Ligar/desligar'], ['failed', 'Falhadas']],
  STATUS: { success: ['ok', 'Concluída'], failed: ['bad', 'Falhou'], running: ['info', 'A correr'], queued: ['info', 'Em fila'], interrupted: ['warn', 'Interrompida'] },
  match(r, f) {
    return f === 'all' || (f === 'deploys' && ['deploy', 'auto', 'webhook', 'promote'].includes(r.kind)) || (f === 'rollback' && r.kind === 'rollback')
      || (f === 'power' && ['offline', 'online'].includes(r.kind)) || (f === 'failed' && r.status === 'failed');
  },
  commitUrl: (s, sha) => s.repository && /github\.com/.test(s.repository) ? `${s.repository.replace(/\.git$/, '')}/commit/${sha}` : '',
  row(s, r) {
    const [ico, tone] = DeployHistory.ICONS[r.kind] || ['rocket', 'info'], [stTone, stLabel] = DeployHistory.STATUS[r.status] || ['mute', r.status];
    const sha = r.commit_after, url = sha ? DeployHistory.commitUrl(s, sha) : '';
    const code = sha ? (url ? `<a href="${esc(url)}" target="_blank" rel="noopener"><code>${esc(sha.slice(0, 7))}</code></a>` : `<code>${esc(sha.slice(0, 7))}</code>`) : '';
    const change = r.commit_before && sha && r.commit_before !== sha ? `<code class="faint">${esc(r.commit_before.slice(0, 7))}</code> → ` : '';
    const when = r.started || r.created, date = new Date(when * 1000).toLocaleString(LOCALE, { dateStyle: 'medium', timeStyle: 'short' });
    const who = r.actor ? ` · ${r.kind === 'webhook' ? 'push de ' : r.kind === 'auto' ? '' : 'por '}<span translate="no">${esc(r.actor)}</span>` : '';
    const detail = r.status === 'failed' && r.error ? `<p class="dh-error">${icon('warning')}<span>${esc(r.error)}</span></p>` : '';
    const commit = sha && !['offline', 'online'].includes(r.kind) ? `<div class="commit-line">${icon('commit')}${change}${code}<span class="truncate">${esc(r.message || '')}</span></div>` : '';
    return `<li class="dh-row ${r.status}">${H.tile(ico, r.status === 'failed' ? 'bad' : tone, 'sm')}<div class="dh-main"><div class="dh-title"><strong>${esc(r.label)}</strong><span class="status-pill ${stTone}"><i></i>${stLabel}</span>${r.branch && !['offline', 'online'].includes(r.kind) ? `<span class="badge plain">${esc(r.branch)}</span>` : ''}</div>${commit}${detail}<small class="muted"><time datetime="${new Date(when * 1000).toISOString()}" title="${esc(date)}">${esc(date)} · ${fmt.ago(when)}</time>${r.duration != null ? ` · ${fmt.duration(r.duration)}` : ''}${who}${r.author && r.author !== r.actor ? ` · commit de <span translate="no">${esc(r.author)}</span>` : ''}</small></div>`
      + `<div class="dh-actions">${r.job_id ? `<button type="button" class="button tiny" data-action="dh-log" data-job="${esc(r.job_id)}">${icon('terminal')}Log</button>` : ''}</div></li>`;
  },
  async section(s, ctx) {
    const f = DeployHistory.FILTERS.some(x => x[0] === ctx?.params?.get('h')) ? ctx.params.get('h') : 'all';
    const r = await api(`/sites/${encodeURIComponent(s.id)}/deploys?limit=100`, { force: true }).catch(e => ({ error: e.message, items: [], stats: {} }));
    const st = r.stats || {}, items = (r.items || []).filter(x => DeployHistory.match(x, f));
    const chips = `<div class="chips">${DeployHistory.FILTERS.map(([k, l]) => `<a class="chip ${k === f ? 'active' : ''}" href="#sites/${esc(s.id)}?tab=git&h=${k}">${l}</a>`).join('')}</div>`;
    const stats = `<div class="dh-stats">${[['Total', fmt.num(st.total || 0)], ['Concluídas', fmt.num(st.success || 0)], ['Falharam', fmt.num(st.failed || 0)], ['Duração média', st.avg_duration ? fmt.duration(st.avg_duration) : '—'], ['Última publicação', st.last_success ? fmt.ago(st.last_success) : '—']].map(([k, v]) => `<div><small>${k}</small><strong>${v}</strong></div>`).join('')}</div>`;
    const list = r.error ? H.notice(esc(r.error), 'danger') : items.length ? `<ol class="dh-list" data-site="${esc(s.id)}">${items.map(x => DeployHistory.row(s, x)).join('')}</ol>` : `<div class="panel-body">${H.empty(f === 'all' ? 'Ainda sem publicações registadas' : 'Nada neste filtro', 'Cada publicação, atualização automática, rollback e cada vez que o site é ligado ou desligado ficam aqui, com o commit e o resultado.', 'clock')}</div>`;
    const more = r.more && f === 'all' ? `<div class="panel-foot"><button type="button" class="button sm" data-action="dh-more" data-id="${esc(s.id)}" data-before="${r.items[r.items.length - 1].id}">Carregar mais</button></div>` : '';
    return `<section class="panel dh"><div class="panel-head wrap"><div><h2>Histórico de publicações</h2><p>Tudo o que mudou neste projeto: cada deploy cria uma release nova e o link current só muda no fim. Guardado de forma permanente (até 1000 entradas).</p></div><div class="row head-actions">${H.btn('Rollback', 'rollback', 'refresh', 'sm', `data-id="${esc(s.id)}" ${s.previous ? '' : 'disabled title="Sem release anterior"'}`)}</div></div>`
      + `<div class="panel-body stack">${stats}${chips}</div>${list}${more}</section>`;
  },
};
Object.assign(ACTIONS, {
  'dh-log': el => Jobs.open(el.dataset.job),
  'dh-more': async el => {
    const s = App.ctx?.state?.site; if (!s) return;
    el.classList.add('is-busy');
    try {
      const r = await api(`/sites/${encodeURIComponent(s.id)}/deploys?limit=100&before=${encodeURIComponent(el.dataset.before)}`, { force: true });
      $('.dh-list')?.insertAdjacentHTML('beforeend', r.items.map(x => DeployHistory.row(s, x)).join(''));
      if (r.more && r.items.length) el.dataset.before = r.items[r.items.length - 1].id; else el.closest('.panel-foot')?.remove();
    } finally { el.classList.remove('is-busy'); }
  },
});
/** Acesso privado: fora dos caminhos públicos (p.ex. /api) o domínio só responde ao servidor, ao Tailscale e à rede de casa. */
const PrivateAccess = {
  async panel(s) {
    if (s.access === 'internal' || s.access === 'preview') return '';
    const p = await api(`/sites/${encodeURIComponent(s.id)}/private`, { force: true }).catch(() => null);
    if (!p) return '';
    const id = `data-id="${esc(s.id)}"`;
    const state = p.enabled ? `<span class="badge ok">${icon('lock')}Ligado</span>` : '<span class="badge mute">Desligado</span>';
    const body = !p.supported ? '<p class="muted">Disponível para projetos Node, Python e Docker com domínio.</p>'
      : p.enabled ? `<div class="stack"><div><strong>Abertos a todos</strong><p class="muted">${p.public.length ? p.public.map(x => `<code>${esc(x)}/…</code>`).join(' ') : 'nenhum caminho: todo o domínio é privado'}</p></div>`
        + `<div><strong>Resto do domínio</strong><p class="muted">Só a partir de ${p.sources.map(x => `<code>${esc(x)}</code>`).join(' ')}${p.home && p.home_ip ? ` (o último é o IP público deste servidor: entra quem usa o servidor como «exit node» do Tailscale ou está na mesma rede)` : ''}. Os outros recebem «Acesso negado» antes de o pedido chegar à aplicação.</p></div></div>`
        : '<p class="muted">Todo o domínio responde a qualquer pessoa. Liga para que só os caminhos que escolheres (por exemplo <code>/api</code>) fiquem públicos e o resto (páginas de administração, estado, interface) só abra pelo túnel privado.</p>';
    return `<section class="panel"><div class="panel-head"><div><h2>Acesso privado ${state}</h2><p>O login e o 2FA da aplicação continuam a ser pedidos depois desta verificação</p></div>${p.supported ? H.btn('Configurar', 'private-access', 'lock', 'sm', id) : ''}</div><div class="panel-body">${body}</div></section>`;
  },
  async edit(siteId) {
    const p = await api(`/sites/${encodeURIComponent(siteId)}/private`, { force: true });
    UI.form({ title: 'Acesso privado', eyebrow: siteId, icon: 'lock', submitLabel: 'Guardar', values: { enabled: p.enabled, public: (p.public.length ? p.public : ['/api']).join('\n'), home: p.home },
      intro: H.notice('Fora dos caminhos públicos, o domínio só responde a este servidor, ao Tailscale e, se escolheres, à rede deste servidor (o teu computador com o Tailscale e este servidor como «exit node»). Os sites e as apps continuam a usar os caminhos públicos.'),
      fields: [{ name: 'enabled', label: 'Ligar o acesso privado', type: 'switch' },
        { name: 'public', label: 'Caminhos públicos (um por linha)', type: 'textarea', rows: 3, mono: true, wide: true, placeholder: '/api',
          validate: v => String(v || '').split(/\s+/).filter(Boolean).find(x => !/^\/[a-z0-9][a-z0-9_-]{0,40}(\/[a-z0-9][a-z0-9_-]{0,40}){0,3}\/?$/.test(x)) ? 'Usa caminhos como /api (minúsculas, números e hífen).' : '',
          help: 'Tudo o que começa por um destes caminhos fica aberto a todos. Vazio: o domínio inteiro fica privado.' },
        { name: 'home', label: `Aceitar a rede deste servidor${p.home_ip ? ` (${p.home_ip})` : ''}`, type: 'switch', help: 'Atualizado sozinho quando o IP de casa muda.' }],
      async onSubmit(v) {
        const r = await post(`/sites/${encodeURIComponent(siteId)}/private`, { enabled: !!v.enabled, home: !!v.home, public: String(v.public || '').split(/\s+/).filter(Boolean) });
        if (r.job_id) { Jobs.track(r.job_id, 'Acesso privado de ' + siteId); setTimeout(() => Jobs.open(r.job_id), 200); }
        App.refreshSoon();
      } });
  },
};
Object.assign(ACTIONS, { 'private-access': el => PrivateAccess.edit(el.dataset.id) });
/** Análises de um site: períodos, métricas e o «Tráfego principal» (países, endereços IP, pedidos e domínios). */
const Traffic = {
  PERIODS: [['1h', 'Última hora', 'Última hora'], ['6h', '6 horas', 'Últimas 6 horas'], ['24h', '24 horas', 'Últimas 24 horas'], ['7d', '7 dias', 'Últimos 7 dias']],
  METRICS: [['visitors', 'Visitantes'], ['requests', 'Pedidos'], ['bytes', 'Largura de banda'], ['errors', 'Erros do servidor']],
  flag: code => /^[A-Z]{2}$/.test(code) && code !== 'XX' ? String.fromCodePoint(...[...code].map(c => 0x1F1E6 + c.charCodeAt(0) - 65)) : '🌐',
  country(code) {
    if (!/^[A-Z]{2}$/.test(code) || code === 'XX') return 'Desconhecido';
    try { return new Intl.DisplayNames([LOCALE], { type: 'region' }).of(code) || code; } catch { return code; }
  },
  list(rows, total, name) {
    if (!rows.length) return '';
    return `<ol class="traffic-list">${rows.map(([key, n]) => { const pct = n / Math.max(1, total) * 100; return `<li data-w="${Math.max(2, pct).toFixed(1)}"><span class="tl-name">${name(key)}</span><span class="tl-pct">${pct < 1 ? '<1' : Math.round(pct)}%</span><strong class="tl-n">${fmt.num(n)}</strong></li>`; }).join('')}</ol>`;
  },
  top(t) {
    const total = t.totals.requests, rest = rows => { const shown = rows.reduce((a, [, n]) => a + n, 0); return shown < total && rows.length ? [...rows, ['__outros', total - shown]] : rows; };
    const other = fn => k => k === '__outros' ? '<span class="muted">Outros</span>' : fn(k);
    const countries = t.top.countries.map(c => [c.code, c.requests]);
    const ctotal = t.countries_source === 'cloudflare' ? countries.reduce((a, [, n]) => a + n, 0) : total;
    const tabs = [
      ['countries', 'Países', 'País', countries.length ? Traffic.list(t.countries_source === 'cloudflare' ? countries : rest(countries), ctotal, other(c => `<span class="flag" aria-hidden="true">${Traffic.flag(c)}</span>${esc(Traffic.country(c))}`))
        + (t.countries_source === 'cloudflare' ? '<p class="faint">Segundo a Cloudflare, para o domínio principal deste projeto.</p>' : '')
        : `<p class="muted">${t.countries_missing ? 'Os registos ainda não têm o país do visitante. Fica disponível para as visitas que passam pela Cloudflare depois da próxima publicação (o painel passa a gravar o cabeçalho CF-IPCountry).' : 'Sem dados.'}</p>`],
      ['ips', 'Endereços IP', t.full_ips ? 'Endereço IP' : 'Rede', Traffic.list(rest(t.top.ips), total, other(k => `<span class="mono">${esc(k)}</span>`))],
      ['paths', 'Pedidos', 'Caminho', Traffic.list(rest(t.top.paths), total, other(k => `<span class="mono truncate" title="${esc(k)}">${esc(k)}</span>`))],
      ['domains', 'Domínios', 'Domínio', Traffic.list(t.top.domains, total, k => `<span class="mono">${esc(k)}</span>`) || '<p class="muted">Sem dados.</p>'],
    ];
    return `<section class="panel traffic-top" data-traffic-top><div class="panel-head"><div><h2>Tráfego principal</h2></div><div class="button-group" role="tablist">${tabs.map(([k, l], i) => `<button type="button" role="tab" data-traffic-tab="${k}" aria-selected="${!i}" class="${i ? '' : 'active'}">${l}</button>`).join('')}</div></div>`
      + tabs.map(([k, , col, body], i) => `<div class="panel-body" data-traffic-pane="${k}" ${i ? 'hidden' : ''}><div class="traffic-cols"><span>${col}</span><span>Pedidos</span></div>${body || '<p class="muted">Sem dados.</p>'}</div>`).join('') + '</section>';
  },
};
document.addEventListener('click', e => {
  const b = e.target.closest?.('[data-traffic-tab]'); if (!b) return;
  const box = b.closest('[data-traffic-top]');
  $$('[data-traffic-tab]', box).forEach(x => { const on = x === b; x.classList.toggle('active', on); x.setAttribute('aria-selected', on); });
  $$('[data-traffic-pane]', box).forEach(p => { p.hidden = p.dataset.trafficPane !== b.dataset.trafficTab; });
});

/* Limites de memória e CPU de cada projeto: um site descontrolado abranda ou reinicia, sem parar o servidor nem os outros. */
const SiteLimits = {
  cores: cpu => cpu % 100 ? `${fmt.num(cpu / 100, 2)} núcleos` : `${cpu / 100} ${cpu === 100 ? 'núcleo' : 'núcleos'}`,
  async open(id) {
    const enc = encodeURIComponent(id), d = await api(`/sites/${enc}/limits`, { force: true }), max = d.machine.memory_mb;
    const memory = [256, 512, 1024, 2048, 4096, 8192, 16384, 32768].filter(v => v <= max), cpu = [50, 100, 200, 300, 400, 600, 800, 1200, 1600].filter(v => v <= d.machine.cores * 100);
    const add = (list, v) => v && !list.includes(v) ? [...list, v].sort((x, y) => x - y) : list;
    UI.form({
      title: 'Limites do projeto', eyebrow: id, icon: 'gauge', submitLabel: 'Guardar limites',
      intro: '<p class="muted mb">Acima da memória, o projeto é terminado e volta a arrancar. Acima do processador, só fica mais lento. Os outros sites não são afetados. Ao guardar, o projeto reinicia; se não arrancar com o limite novo, volta o anterior.</p>',
      values: { memory: String(d.chosen.memory_mb || ''), cpu: String(d.chosen.cpu || '') },
      fields: [
        { name: 'memory', label: 'Memória máxima', type: 'select', wide: true, options: [{ value: '', label: `Automático (${fmt.bytes(d.default.memory_mb * 1048576)})` }, ...add(memory, d.chosen.memory_mb).map(v => ({ value: String(v), label: fmt.bytes(v * 1048576) }))] },
        { name: 'cpu', label: 'Processador máximo', type: 'select', wide: true, options: [{ value: '', label: `Automático (${SiteLimits.cores(d.default.cpu)})` }, ...add(cpu, d.chosen.cpu).map(v => ({ value: String(v), label: SiteLimits.cores(v) }))], help: `Este servidor tem ${d.machine.cores} núcleos.` },
      ],
      async onSubmit(v) {
        const r = await post(`/sites/${enc}/limits`, { memory_mb: Number(v.memory) || null, cpu: Number(v.cpu) || null });
        UI.toast(r.job ? 'Limites guardados. O projeto está a reiniciar.' : 'Limites guardados: entram na próxima publicação.', { type: 'success', actions: r.job ? [{ label: 'Ver log', onClick: () => Jobs.open(r.job.job_id) }] : [] });
        App.rerender();
      },
    });
  },
};
ACTIONS['site-limits'] = el => SiteLimits.open(el.dataset.id);

const SiteTabs = {
  async resumo(s, data) {
    const m = data.metrics, req = REQUIREMENTS[s.runtime] || REQUIREMENTS.static;
    const [a, lim] = await Promise.all([api(`/sites/${s.id}/analytics?hours=24`).catch(() => null), api(`/sites/${s.id}/limits`).catch(() => null)]);
    const memPct = m.memory != null ? m.memory / req.ram * 100 : null;
    const check = (ok, label, detail) => `<div class="plan-step ${ok === true ? 'done' : ok === false ? 'err' : ''}"><b>${ok === true ? '✓' : ok === false ? '!' : '·'}</b><div><strong>${label}</strong><small>${detail}</small></div></div>`;
    const views = a?.available ? a.series.map(x => x.views) : [];
    const id = `data-id="${esc(s.id)}"`, tab = t => `href="#sites/${esc(s.id)}?tab=${t}"`;
    return AppUI.stats([
      ['Estado do serviço', m.active ? (STATUS[m.active] || m.active) : (s.deployed_at ? 'Servido pelo Nginx' : 'Por publicar'), s.deployed_at ? 'publicado ' + fmt.ago(s.deployed_at) : 'sem releases', 'activity', m.active === 'failed' ? 'bad' : 'ok'],
      ['Memória', m.memory != null ? fmt.bytes(m.memory) : '—', ['node', 'python', 'app'].includes(s.runtime) ? 'cgroup do serviço' : 'partilhada (Nginx/PHP-FPM)', 'memory', 'info'],
      ['Tempo de CPU', m.cpu_ns != null ? fmt.duration(m.cpu_ns / 1e9) : '—', 'acumulado desde o arranque', 'cpu', 'info'],
      ['Pedidos 24 h', a?.available ? fmt.num(a.requests) : '—', a?.available ? `${fmt.pct(a.error_rate, 2)} de erros` : 'sem log de acesso', 'transfer', a?.error_rate > 2 ? 'warn' : 'ok'],
    ])
      + `<div class="app-columns"><div class="stack">`
      + (views.length ? `<section class="panel"><div class="panel-head"><div><h2>Visualizações nas últimas 24 h</h2></div><a class="section-link" ${tab('analytics')}>Análises ${icon('chevron')}</a></div><div class="chart-box">${Chart.lines([{ vals: views, cls: 'k1', area: true, name: 'Visualizações' }], { h: 150, cls: 'h-140', label: 'Visualizações', axis: true, times: a.series.map(x => x.t) })}</div></section>` : '')
      + `<section class="panel"><div class="panel-head"><div><h2>Verificação do projeto</h2><p>Estado real do ciclo de publicação</p></div></div><div class="panel-body check-grid">${check(!!s.deployed_at, 'Primeiro deploy', s.deployed_at ? `commit ${esc(s.commit?.slice(0, 12) || '')}` : 'publica a partir do GitHub')}${check(data.git ? !data.git.behind && !data.git.error : null, 'Igual ao GitHub', data.git?.error ? esc(data.git.error) : data.git?.behind ? 'há commits novos por publicar' : data.git ? 'release = último commit' : 'verificado após o primeiro deploy')}${check(s.auto_deploy || data.webhook_enabled ? true : null, 'Deploy automático', s.auto_deploy ? 'verificação a cada 10 min' : data.webhook_enabled ? 'webhook GitHub configurado' : 'opcional')}${check(!!s.previous || null, 'Rollback disponível', s.previous ? 'release anterior preservada' : 'disponível após o segundo deploy')}${check(a?.available ? a.error_rate < 2 : null, 'Taxa de erros < 2%', a?.available ? fmt.pct(a.error_rate, 2) + ' nas últimas 24 h' : 'sem dados de acesso')}${check(m.active ? m.active === 'active' : null, 'Serviço ativo', m.active ? esc(STATUS[m.active] || m.active) : 'sem processo dedicado')}</div></section>`
      + `<section class="panel"><div class="panel-head"><div><h2>Atividade deste projeto</h2><p>Deploys, certificados e reversões</p></div>${s.source === 'manual' ? '' : `<a class="section-link" ${tab('git')}>Publicações ${icon('chevron')}</a>`}</div>${activityList(data.jobs, 5)}</section>`
      + `</div><div class="stack">`
      + (s.access === 'internal' ? '' : `<section class="panel site-preview-panel"><div class="panel-head"><div><h2>Pré-visualização</h2><p>Captura real da página inicial</p></div>${s.deployed_at ? iconButton('site-preview', 'refresh', 'Tirar uma captura nova', id) : ''}</div><div class="panel-body"><a class="site-thumb" data-preview="${esc(s.id)}" ${s.deployed_at ? `href="${esc(siteUrl(s))}" target="_blank" rel="noopener"` : ''} aria-label="Abrir ${esc(siteHost(s))}">${Previews.placeholder(s)}</a></div></section>`)
      + `<section class="panel"><div class="panel-head"><div><h2>Atalhos</h2></div></div><div class="panel-body shortcuts">${AppUI.shortcut('folder', 'Ficheiros', 'pasta partilhada', `data-action="browse-files" ${id}`)}${AppUI.shortcut('key', 'Variáveis de ambiente', 'chaves, segredos e .env', tab('ambiente'), 'a')}${AppUI.shortcut('globe', 'Domínios', 'endereços do projeto', tab('dominios'), 'a')}${AppUI.shortcut('terminal', 'Registos', 'acessos e erros', tab('logs'), 'a')}${AppUI.shortcut('lock', 'Ativar HTTPS', s.deployed_at && s.access !== 'ip' ? 'certificado Let’s Encrypt' : 'precisa de um domínio publicado', `data-action="tls" ${id} data-domain="${esc(siteHost(s))}" ${s.deployed_at && s.access !== 'ip' ? '' : 'disabled'}`)}${AppUI.shortcut('edit', 'Editar', 'nome, branch e build', `data-action="edit-site" ${id}`)}</div></section>`
      + (lim?.applies ? `<section class="panel"><div class="panel-head"><div><h2>Limites</h2><p>O máximo que este projeto pode usar do servidor</p></div>${H.btn('Alterar', 'site-limits', 'edit', 'sm', id)}</div><div class="panel-body"><div class="kv-list"><div><span>Memória</span><strong>${fmt.bytes(lim.limits.memory_mb * 1048576)}${lim.chosen.memory_mb ? '' : ' <small class="muted">automático</small>'}</strong></div><div><span>Processador</span><strong>${SiteLimits.cores(lim.limits.cpu)}${lim.chosen.cpu ? '' : ' <small class="muted">automático</small>'}</strong></div></div></div></section>` : '')
      + `<section class="panel"><div class="panel-head"><div><h2>Requisitos de desempenho</h2><p>${esc(req.note)}</p></div></div><div class="panel-body stack">${[['Memória recomendada', fmt.bytes(req.ram), memPct], ['CPU recomendada', `${req.cpu} vCPU`, null], ['Disco por release', fmt.bytes(req.disk), null]].map(([k, v, p]) => `<div><div class="resource-top"><strong>${k}</strong><span>${v}</span></div>${p != null ? H.bar(p, 'teal') + `<div class="resource-foot">${fmt.pct(p, 0)} do recomendado em uso</div>` : ''}</div>`).join('')}</div></section>`
      + `</div></div>`;
  },
  async git(s, data, ctx) {
    const g = await api(`/sites/${s.id}/git`, { force: true }).catch(e => ({ error: e.message }));
    const cmp = g.compare, ci = s.commit_info;
    return `<div class="row-wrap"><section class="panel grow"><div class="panel-head"><div><h2>Repositório</h2><p><a class="section-link" href="${esc(s.repository.replace(/\.git$/, ''))}" target="_blank" rel="noopener">${esc(repoName(s.repository))} ${icon('external')}</a> · branch <code>${esc(s.branch)}</code>${s.credential ? ' · conta privada' : ' · público'}</p></div><div class="row">${H.btn('Verificar agora', 'site-git-check', 'refresh', 'sm', `data-id="${esc(s.id)}"`)}${H.btn(g.behind ? 'Publicar última versão' : 'Publicar', 'deploy', 'rocket', 'primary sm', `data-id="${esc(s.id)}"`)}</div></div><div class="panel-body stack">`
      + (g.error ? H.notice(`<strong>Sem acesso ao GitHub:</strong> ${esc(g.error)} <button class="button tiny" data-action="edit-site" data-id="${esc(s.id)}">Configurar conta</button>`, 'danger', 'github') : '')
      + `<div class="git-compare"><div><span class="hud-label">Publicado</span>${s.commit ? `<div class="commit-line">${icon('commit')}<code>${esc(s.commit.slice(0, 7))}</code><span class="truncate">${esc(ci?.message || '—')}</span></div><small class="muted">${esc(ci?.author || '')} · ${s.deployed_at ? 'publicado ' + fmt.ago(s.deployed_at) : ''}</small>` : '<p class="muted">Ainda sem publicação.</p>'}</div>${icon('arrow-right')}<div><span class="hud-label">GitHub · ${esc(s.branch)}</span>${g.remote ? `<div class="commit-line">${icon('commit')}<code>${esc(g.remote.sha.slice(0, 7))}</code><span class="truncate">${esc(g.remote.message)}</span></div><small class="muted">${esc(g.remote.author || '')} · ${commitAgo(g.remote)}</small>` : '<p class="muted">—</p>'}</div></div>`
      + (g.behind ? `${H.notice(`<strong>${cmp?.ahead_by || 'Novos'} commit(s) por publicar</strong>${cmp ? ` · ${cmp.files} ficheiro(s) alterados` : ''}.`, '', 'download')}${cmp?.commits?.length ? `<div class="changelog">${cmp.commits.map(c => `<div class="commit-row">${icon('commit')}<code>${esc(c.sha.slice(0, 7))}</code><span class="grow2 truncate">${esc(c.message)}</span><small class="muted">${esc(c.author || '')} · ${commitAgo(c)}</small></div>`).join('')}</div>` : ''}` : g.remote && s.commit ? H.notice('A release publicada corresponde ao último commit da branch.', 'success') : '')
      + `<small class="faint">Verificado ${g.checked ? fmt.ago(g.checked) : '—'} · o painel verifica automaticamente a cada 10 minutos.</small></div></section>`
      + `<section class="panel side-col pad stack"><h2>Atualização automática</h2><div class="kv-list"><div><span>Publicar quando houver commits novos</span>${switchBtn(!!s.auto_deploy, 'site-auto', `data-id="${esc(s.id)}"`)}</div><div><span>Webhook GitHub (instantâneo)</span>${data.webhook_enabled ? badge('ok', 'Ativo') : badge('mute', 'Desligado')}</div></div>${H.btn(data.webhook_enabled ? 'Rodar segredo do webhook' : 'Configurar webhook', 'webhook', 'git', 'sm', `data-id="${esc(s.id)}"`)}`
      + (s.runtime === 'static' ? '' : `<h2 class="mt">Antes de pôr no ar</h2><p class="muted">${s.release_command ? `Em cada publicação corre <code>${esc(s.release_command)}</code> na versão nova, antes de ela entrar no ar. Se falhar, a versão anterior continua no ar.` : 'Nenhum comando. Se a aplicação usa uma base de dados com migrações, corre-as aqui: assim a versão nova nunca arranca com o esquema antigo (erros 500 até a migração correr).'}</p>${H.btn(s.release_command ? 'Alterar comando' : 'Definir comando', 'site-release-cmd', 'terminal', 'sm', `data-id="${esc(s.id)}"`)}`)
      + `<h2 class="mt">Pipeline</h2>${['Clonar ' + s.branch + ' (utilizador isolado)', s.build === 'npm' ? 'npm ci + npm run build' : s.runtime === 'node' ? 'npm ci --omit=dev' : 'Sem build', 'Ligar shared/.env', ...(s.release_command ? ['Correr ' + s.release_command + ' (falha = não publica)'] : []), 'Trocar link current (sem downtime)', s.runtime === 'node' ? 'Health check + reiniciar serviço' : 'Recarregar Nginx', 'Manter as 3 últimas releases'].map((t, i) => `<div class="plan-step done"><b>${i + 1}</b><div><strong>${esc(t)}</strong></div></div>`).join('')}</section></div>`
      + await DeployHistory.section(s, ctx);
  },
  async analytics(s, data, ctx) {
    const period = Traffic.PERIODS.some(p => p[0] === ctx.params.get('p')) ? ctx.params.get('p') : '24h';
    const metric = Traffic.METRICS.some(m => m[0] === ctx.params.get('m')) ? ctx.params.get('m') : 'visitors';
    const hours = { '1h': 1, '6h': 6, '24h': 24, '7d': 168 }[period];
    const [t, a] = await Promise.all([api(`/sites/${s.id}/traffic?period=${period}`), api(`/sites/${s.id}/analytics?hours=${hours}`).catch(() => null)]);
    const periods = `<div class="button-group" role="group" aria-label="Período">${Traffic.PERIODS.map(([p, l]) => `<a href="#sites/${esc(s.id)}?tab=analytics&p=${p}&m=${metric}" class="${p === period ? 'active' : ''}" aria-pressed="${p === period}">${l}</a>`).join('')}</div>`;
    const head = `<div class="page-head traffic-head"><div><h2>Análises</h2><p class="muted">${esc(t.privacy)}</p></div><div class="head-actions">${periods}<a class="button sm" href="#sites/${esc(s.id)}?tab=logs&k=access">${icon('terminal')}Registos de acesso</a></div></div>`;
    if (!t.available || !t.totals.requests && !t.previous.requests) return head + `<section class="panel">${H.empty('Ainda sem tráfego neste período', `O painel lê os registos do Nginx deste projeto (${t.sources.map(x => `<code>${esc(x)}</code>`).join(', ')}). Os números aparecem com as primeiras visitas ao site publicado.`, 'activity')}</section>`;
    const pctTag = (k, up) => { const c = t.change[k]; if (c == null) return `<span class="tchg mute">${t.previous[k] || !t.totals[k] ? '—' : 'novo'}</span>`; const good = k === 'errors' ? c <= 0 : c >= 0; return `<span class="tchg ${c === 0 ? 'mute' : good ? 'good' : 'bad'}">${c > 0 ? '↑' : c < 0 ? '↓' : ''} ${c > 0 ? '+' : ''}${fmt.num(c)}%</span>`; };
    const value = (k, v) => k === 'bytes' ? fmt.bytes(v) : fmt.num(v);
    const label = Traffic.PERIODS.find(p => p[0] === period)[2];
    const cards = `<div class="traffic-cards" role="tablist" aria-label="Métrica do gráfico">${Traffic.METRICS.map(([k, l]) => `<a role="tab" aria-selected="${k === metric}" class="traffic-card ${k === metric ? 'active' : ''}" href="#sites/${esc(s.id)}?tab=analytics&p=${period}&m=${k}"><small>${l}</small><strong>${value(k, t.totals[k])} ${pctTag(k)}</strong><span>${label}</span></a>`).join('')}</div>`;
    const vals = t.series.map(x => metric === 'bytes' ? x.bytes / 1048576 : x[metric]), times = t.series.map(x => x.t);
    const chart = `<div class="chart-box">${Chart.lines([{ vals, cls: metric === 'errors' ? 'k4' : 'k1', area: true, name: Traffic.METRICS.find(m => m[0] === metric)[1] }], { h: 220, cls: 'h-190', label: Traffic.METRICS.find(m => m[0] === metric)[1], axis: true, times, unit: metric === 'bytes' ? 'MB' : '' })}</div>`;
    const compare = t.change.requests == null ? '<p class="faint">Sem dados do período anterior para comparar.</p>' : `<p class="faint">Variação face ${{ '1h': 'à hora anterior', '6h': 'às 6 horas anteriores', '24h': 'às 24 horas anteriores', '7d': 'aos 7 dias anteriores' }[period]}.</p>`;
    const top = Traffic.top(t);
    const more = !a?.available ? '' : `<details class="panel traffic-more"><summary class="panel-head"><div><h2>Mais detalhes</h2><p>Páginas, origem, dispositivos e códigos de resposta</p></div>${icon('chevron')}</summary><div class="g-auto-l panel-body">${[['Páginas mais vistas', a.pages, a.views], ['Origem', a.referrers, a.views], ['Dispositivos', a.devices, a.views], ['Navegadores', a.browsers, a.views]].map(([h, rows, total]) => `<section class="stack"><h3>${h}</h3>${rows.length ? rows.map(([k, n]) => `<div><div class="resource-top"><strong class="truncate mono">${esc(k)}</strong><span>${fmt.num(n)}</span></div>${H.bar(n / Math.max(1, total) * 100)}</div>`).join('') : '<p class="muted">Sem dados.</p>'}</section>`).join('')}<section class="stack"><h3>Códigos de resposta</h3>${Object.entries(a.status).sort().map(([c, n]) => `<div class="row"><span class="badge ${c < '3' ? 'ok' : c < '4' ? 'info' : c < '5' ? 'warn' : 'bad'}">${esc(c)}</span><span class="spacer"></span><strong class="num">${fmt.num(n)}</strong></div>`).join('')}</section></div></details>`;
    return head + `<section class="panel traffic-main">${cards}${chart}${compare}</section>` + top + more;
  },
  async dominios(s) {
    const d = await api('/domains').catch(() => ({ domains: [], server_ips: [] }));
    const mine = d.domains.filter(x => x.site === s.id);
    return `<section class="panel"><div class="panel-head"><div><h2>Domínios deste projeto</h2><p>Cada domínio aponta apenas para a pasta pública deste projeto.</p></div><div class="row">${H.btn('Criar subdomínio', 'sub-new', 'globe', 'sm', `data-site="${esc(s.id)}"`)}${H.btn('Ligar domínio externo', 'domain-connect', 'link', 'primary sm', `data-site="${esc(s.id)}"`)}</div></div>${UI.table({ id: 'site-domains', rows: mine, search: false, footer: false, columns: DomainCols })}</section>`
      + H.notice(`IP do servidor: <code>${esc(d.server_ips.join(', ') || '—')}</code>. Em <a class="section-link" href="#domains">Domínios e SSL</a> vês a propagação e os certificados.`)
      + await PrivateAccess.panel(s);
  },
  ficheiros(s) {
    return `<section class="panel pad stack"><div><h2>Ficheiros partilhados</h2><p class="muted">Pasta <code>shared</code> do projeto: persiste entre releases (uploads, configuração, dados). O código publicado vem sempre do GitHub.</p></div><div id="fm-root"></div></section>`;
  },
  async ambiente(s) {
    const env = await api(`/sites/${s.id}/environment`, { force: true }).catch(e => ({ keys: [], variables: [], error: e.message }));
    if (EnvState.site?.id !== s.id) Object.assign(EnvState, { values: {}, shown: new Set(), all: false });
    Object.assign(EnvState, { site: s, rows: env.variables || env.keys.map(name => ({ name, in_file: true })), canReveal: !!env.can_reveal, canEdit: env.can_edit !== false });
    const id = `data-id="${esc(s.id)}"`, edit = EnvState.canEdit;
    const more = edit ? `<details class="menu-more"><summary class="button sm" aria-label="Mais opções">${icon('more')}Mais</summary><div class="menu-pop">${H.btn('Ligar a outro projeto', 'env-link', 'link', 'ghost sm', id)}${H.btn('Testar ligações', 'env-check', 'activity', 'ghost sm', id)}${H.btn('Gerar segredo no servidor', 'env-generate', 'key', 'ghost sm', id)}${H.btn('Substituir tudo', 'environment', 'edit', 'ghost sm', id)}</div></details>` : '';
    const buttons = (EnvState.canReveal && EnvState.rows.some(r => r.in_file) ? H.btn('Exportar .env', 'env-export', 'download', 'sm', id) : '') + (edit ? H.btn('Importar .env', 'env-paste', 'upload', 'sm', id) + H.btn('Adicione variável de ambiente', 'env-add', 'plus', 'primary sm', id) + more : '');
    const hint = s.runtime === 'static' ? H.notice('Num site estático não há processo no servidor: só as variáveis <code>VITE_</code>, <code>REACT_APP_</code> e <code>PUBLIC_</code> entram no build, e ficam visíveis no navegador. Nunca metas segredos nelas.', 'warning') : '';
    const reveal = EnvState.canReveal && EnvState.rows.some(r => r.in_file) ? `<button type="button" class="button sm" data-action="env-reveal-all" ${id}>${icon(EnvState.all ? 'eye-off' : 'eye')}${EnvState.all ? 'Ocultar valores' : 'Mostrar todos os valores'}</button>` : '';
    const table = UI.table({ id: envTableId(s.id), rows: EnvState.rows, pageSize: 10, searchPlaceholder: 'Pesquisar', searchKeys: r => [r.name], toolbar: reveal, footer: true,
      empty: H.empty('Ainda sem variáveis', 'Define DATABASE_URL, chaves de API e outros segredos. Ficam só no servidor.', 'key', edit ? H.btn('Adicione variável de ambiente', 'env-add', 'plus', 'primary sm', id) : ''),
      columns: [
        { key: 'name', label: 'Chave', render: (r, q) => `<span class="env-key"><strong class="mono">${highlight(r.name, q)}</strong>${r.managed ? `<span class="badge mute" title="${r.in_file ? 'Está no ficheiro, mas é o painel que a define em cada serviço. Apaga-a para o valor do painel ser o único.' : 'O painel define-a em cada arranque do serviço: não se edita aqui.'}">${icon('lock')}Gerida pelo painel</span>` : r.public ? '<span class="badge info" title="Entra no build e fica visível no navegador">Pública no build</span>' : ''}${r.empty ? '<span class="badge warn">Vazia</span>' : ''}</span>` },
        { key: '_value', label: 'Valor', sort: false, render: envValueCell },
        { label: 'Ações', sort: false, align: 'right', render: r => r.managed && !r.in_file ? `<span class="faint" title="Definida pelo painel">${icon('lock')}</span>`
          : !edit ? '' : `<div class="row-actions">${r.managed ? '' : `<button type="button" class="icon-button" data-action="env-edit" ${id} data-name="${esc(r.name)}" aria-label="Editar ${esc(r.name)}" title="Editar">${icon('edit')}</button>`}<button type="button" class="icon-button danger" data-action="env-remove" ${id} data-name="${esc(r.name)}" aria-label="Apagar ${esc(r.name)}" title="Apagar">${icon('trash')}</button></div>` },
      ] });
    const managedNote = EnvState.rows.some(r => r.managed) ? `<p class="faint env-foot">${icon('lock')} <strong>Geridas pelo painel</strong>: ${envServiced(s) ? '<code>NODE_ENV</code>, <code>PORT</code> e <code>HOST</code> são definidas pelo painel em cada arranque do serviço, para o Nginx encontrar o projeto.' : 'nomes reservados ao painel.'} Não se editam aqui.</p>` : '';
    const panel = `<div class="page-head env-head"><div><h2>Variáveis de ambiente</h2><p class="muted">Ficam só no servidor, em <code>shared/.env</code> (permissões 600), legíveis apenas por este projeto. Os valores não vão para o navegador a menos que um administrador os peça${EnvState.canReveal ? '' : ' (a tua conta não os vê)'}.</p></div><div class="head-actions">${buttons}</div></div>`
      + (env.error ? H.notice(esc(env.error), 'warning') : hint + `<section class="panel env-table">${table}</section>` + managedNote);
    return s.runtime === 'static' ? panel : panel + await ProjectDb.panel(s);
  },
  async logs(s, data, ctx) {
    const hasProcess = ['node', 'python', 'app'].includes(s.runtime);
    const kind = ['access', 'error', 'app'].includes(ctx.params.get('k')) ? ctx.params.get('k') : hasProcess ? 'app' : 'access';
    const r = await api(`/sites/${s.id}/logs?kind=${kind}`, { force: true }).catch(e => ({ log: e.message }));
    const kinds = [['access', 'Acesso Nginx'], ['error', 'Erros Nginx'], ...(hasProcess ? [['app', 'Aplicação']] : [])];
    return `<section class="panel"><div class="panel-head"><div class="chips">${kinds.map(([k, l]) => `<a class="chip ${k === kind ? 'active' : ''}" href="#sites/${esc(s.id)}?tab=logs&k=${k}">${l}</a>`).join('')}</div><button class="button sm" data-copy="${esc(r.log || '')}">${icon('copy')}Copiar</button></div><div class="panel-body"><pre class="log">${r.log ? esc(r.log) : '<span class="faint">Sem entradas.</span>'}</pre></div></section>`;
  },
  definicoes(s, data) {
    return `<div class="row-wrap"><section class="panel half pad"><div class="row"><h2 class="grow2">Configuração</h2>${H.btn('Acesso', 'site-access', 'globe', 'sm')}${s.access === 'internal' ? '' : H.btn('Caminhos', 'site-routes', 'git', 'sm')}${s.source === 'manual' ? '' : H.btn('Editar', 'edit-site', 'edit', 'sm', `data-id="${esc(s.id)}"`)}</div><div class="kv-list mt">${[['Identificador', `<code>${esc(s.id)}</code>`], ['Nome', esc(s.name)], [s.access === 'ip' || s.access === 'internal' ? 'Acesso' : 'Domínio', esc(siteHost(s))], (s.routes || []).length ? ['Caminhos', s.routes.map(r => `<code>${esc(r.path)}</code> → ${esc(r.site)}`).join('<br>')] : null, ['Runtime', esc(RUNTIMES[s.runtime]?.[0] || s.runtime)], ['Diretório público', `<code>${esc(s.public_dir)}</code>`], s.runtime === 'node' ? ['Porta interna', esc(s.port)] : null, s.runtime === 'php' ? ['Socket PHP-FPM', `<code>${esc(s.php_socket)}</code>`] : null, ['Repositório', esc(repoName(s.repository))], ['Conta GitHub', s.credential ? 'Ligada (privado)' : 'Público'], ['Deploy automático', s.auto_deploy ? 'Ativo' : 'Desligado'], ['Criado', fmt.date(s.created_at)], ['Release anterior', s.previous ? `<code class="break">${esc(s.previous.split('/').pop())}</code>` : '—']].filter(Boolean).map(([k, v]) => `<div><span>${k}</span><strong>${v}</strong></div>`).join('')}</div></section>`
      + `<section class="panel half"><div class="panel-head"><div><h2>Virtual host Nginx</h2><p>Gerado pelo XDC; certificados do Certbot são preservados.</p></div><button class="button sm" data-copy="${esc(data.nginx)}">${icon('copy')}Copiar</button></div><div class="panel-body"><pre class="code">${esc(data.nginx)}</pre></div></section></div>`
      + `<section class="panel pad stack danger-zone"><h2>Zona de perigo</h2><div class="row wrap"><div class="grow2"><strong>Eliminar este projeto</strong><small class="muted">Remove o serviço, o virtual host e os domínios. Podes escolher manter os ficheiros.</small></div>${H.btn('Eliminar projeto', 'site-delete', 'trash', 'danger', `data-id="${esc(s.id)}"`)}</div></section>`;
  },
};

/* ---------------- site creation wizard (modal) ---------------- */
const APP_TYPES = [
  { value: 'static', label: 'Site estático', icon: 'globe', description: 'HTML, React, Vue, Astro ou Vite compilados. Servido pelo Nginx.', tone: 'info' },
  { value: 'node', label: 'Node.js', icon: 'box', description: 'Next.js, Express, Nest. Processo systemd numa porta interna.', tone: 'ok' },
  { value: 'php', label: 'PHP', icon: 'terminal', description: 'Laravel, WordPress ou PHP puro via PHP-FPM.', tone: 'warn' },
  { value: 'python', label: 'Python', icon: 'cpu', description: 'Django, Flask ou FastAPI com Gunicorn/Uvicorn e ambiente virtual.', tone: 'info' },
  { value: 'docker', label: 'Docker Compose', icon: 'layers', description: 'Stack do repositório (docker-compose.yml) publicada em 127.0.0.1.', tone: 'bad' },
  { value: 'api', label: 'API protegida', icon: 'plug', description: 'Node, Python ou PHP atrás do gateway com chaves.', tone: 'info' },
];
const DomainPick = {
  /** Domain step shared by the site and API wizards: subdomain of a connected main domain or a custom domain. */
  render(st) {
    const zones = ZONES || [];
    const mode = st.domain_mode || (zones.length ? 'sub' : 'custom');
    const fq = mode === 'sub' && st.zone ? `${st.sub || 'nome'}.${st.zone}` : st.domain;
    return W.cards({ ...st, domain_mode: mode }, 'domain_mode', [{ value: 'sub', label: 'Subdomínio', icon: 'globe', description: zones.length ? `De ${zones.map(z => z.name).join(', ')}` : 'Liga primeiro um domínio principal', disabled: !zones.length }, { value: 'custom', label: 'Domínio próprio', icon: 'link', description: 'Qualquer domínio; o DNS aponta-se no fornecedor' }])
      + `<div class="form-grid mt">${mode === 'sub' ? W.field('sub', 'Subdomínio', `<div class="input-group">${W.input(st, 'sub', 'placeholder="loja" class="mono"')}<span class="addon after">.</span>${W.select(st, 'zone', zones.map(z => [z.name, z.name]))}</div>`, 'O registo DNS é criado automaticamente (Cloudflare) ou coberto pelo wildcard.', 'wide') : W.field('domain', 'Domínio', W.input(st, 'domain', 'placeholder="app.exemplo.pt" class="mono"'), 'Aponta o registo A deste domínio para o servidor antes de ativar HTTPS.', 'wide')}<div class="wide"><span class="hud-label">Endereço final</span><div class="url-preview">${icon('lock')}<span>https://${esc(fq || '…')}${st.url_suffix || ''}</span></div></div></div>`;
  },
  finalize(st) { st.domain_mode = st.domain_mode || ((ZONES || []).length ? 'sub' : 'custom'); if (st.domain_mode === 'sub') { st.zone = st.zone || ZONES[0]?.name; st.domain = `${(st.sub || '').trim().toLowerCase()}.${st.zone}`; } else st.domain = (st.domain || '').trim().toLowerCase().replace(/^https?:\/\//, '').replace(/\/.*$/, ''); },
  validate(st) { DomainPick.finalize(st); if (st.domain_mode === 'sub' && !/^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/.test(st.sub || '')) return { sub: 'Usa letras minúsculas, números e hífen.' }; if (!DOMAIN_RE.test(st.domain)) return { [st.domain_mode === 'sub' ? 'sub' : 'domain']: 'Domínio inválido.' }; return null; },
  async dns(st) { if (st.domain_mode === 'sub' && st.zone) { try { const r = await post(`/zones/${encodeURIComponent(st.zone)}/records`, { name: st.domain }); if (r.message) UI.toast(r.message, { type: 'info', title: 'DNS' }); } catch (e) { UI.toast(e.message, { type: 'warning', title: 'DNS' }); } } },
};
const SiteWizard = {
  async open() {
    await Promise.all([GitCheck.load(), loadZones()]);
    if (!App.sites.length) { try { App.sites = (await api('/sites')).sites; } catch { } }
    const ports = App.sites.filter(s => ['node', 'python', 'docker'].includes(s.runtime)).map(s => s.port);
    const st = { runtime: 'static', build: 'none', branch: 'main', public_dir: '.', port: Math.max(3000, ...ports.map(p => p + 1)), php_socket: '/run/php/php8.3-fpm.sock', start_command: '.venv/bin/gunicorn app:app --bind 127.0.0.1:$PORT', compose_file: 'docker-compose.yml', name: '', id: '', domain: '', repository: '', credential: '', auto_deploy: true, deploy_now: true, touched: false };
    UI.wizard({
      title: 'Novo site ou aplicação', eyebrow: 'Assistente de criação', icon: 'rocket', submitLabel: 'Criar projeto', submitIcon: 'rocket', state: st,
      steps: [
        { title: 'Tipo', render: s => `<h3 class="wtitle">Que tipo de aplicação vais publicar?</h3>${W.cards(s, 'runtime', APP_TYPES)}`, onInput: (k, s) => { if (s.runtime === 'api') { UI.top()?.close(); setTimeout(() => ApiWizard.open(), 200); } } },
        { title: 'Código', render: s => `<h3 class="wtitle">De onde vem o código?</h3>${GitCheck.fields(s)}${s.verify?.detected && s.verify.detected.runtime !== s.runtime && ['static', 'node', 'php'].includes(s.verify.detected.runtime) ? H.notice(`O repositório parece ser <strong>${esc(s.verify.detected.framework)}</strong>. <button type="button" class="button tiny" data-apply-detect>Usar ${esc(RUNTIMES[s.verify.detected.runtime][0])}</button>`, 'warning', 'sparkles') : ''}`,
          mount: (body, s, ctl) => { GitCheck.mount(body, s, ctl, det => { if (det?.build) s.build = det.build; if (det?.public_dir) s.public_dir = det.public_dir; }); $('[data-apply-detect]', body)?.addEventListener('click', () => { const d = s.verify.detected; s.runtime = d.runtime; s.build = d.build || 'none'; s.public_dir = d.public_dir || '.'; ctl.redraw(); }); },
          onInput: (k, s, ctl) => { GitCheck.invalidate(k, s); if (k === 'credential') ctl.redraw(); },
          validate: s => !s.verify ? { _: 'Verifica a ligação ao GitHub antes de continuar.' } : !s.verify.ok ? { _: s.verify.message } : null },
        { title: 'Domínio', render: s => `<h3 class="wtitle">Nome e endereço</h3><div class="form-grid">${W.field('name', 'Nome do projeto', W.input(s, 'name', 'maxlength="80" placeholder="Loja online"'))}${W.field('id', 'Identificador / pasta', W.input(s, 'id', 'maxlength="31" class="mono"'), 'Pasta /srv/xdc/sites/&lt;id&gt; e utilizador isolado. Não muda depois.')}</div>${DomainPick.render(s)}`,
          onInput: (k, s, ctl, el) => { if (k === 'id') s.touched = true; if (k === 'name' && !s.touched) { s.id = slugify(el.value); const i = $('[data-s=id]'); if (i) i.value = s.id; if (!s.sub) { s.sub = s.id; const sub = $('[data-s=sub]'); if (sub) sub.value = s.sub; } } if (['domain_mode', 'zone'].includes(k)) ctl.redraw(); if (k === 'sub' || k === 'domain' || k === 'zone') { DomainPick.finalize(s); const p = $('.url-preview span'); if (p) p.textContent = 'https://' + (s.domain || '…'); } },
          validate: s => { const e = {}; if (!s.name.trim()) e.name = 'Campo obrigatório.'; if (!/^[a-z][a-z0-9-]{1,30}$/.test(s.id)) e.id = 'Minúsculas, números e hífen; começa por letra (2–31).'; else if (App.sites.some(x => x.id === s.id)) e.id = 'Já existe um projeto com este identificador.'; Object.assign(e, DomainPick.validate(s) || {}); if (!e.domain && !e.sub && App.sites.some(x => x.domain === s.domain)) e[s.domain_mode === 'sub' ? 'sub' : 'domain'] = 'Domínio já usado por outro projeto.'; return e; } },
        { title: 'Execução', render: s => `<h3 class="wtitle">Como corre no servidor</h3><div class="form-grid">${['node', 'python', 'docker'].includes(s.runtime) ? W.field('port', 'Porta interna', W.input(s, 'port', 'type="number" min="1024" max="65535"'), s.runtime === 'docker' ? 'Disponível no Compose como ${PORT}; publica-a como 127.0.0.1:${PORT}:porta-do-container.' : 'A aplicação deve escutar em PORT (127.0.0.1).') : W.field('public_dir', 'Diretório público', W.input(s, 'public_dir', 'placeholder="dist, public ou ."'), 'Relativo à raiz do repositório.')}${s.runtime === 'python' ? W.field('start_command', 'Comando de arranque', W.input(s, 'start_command', 'class="mono"'), 'Relativo à release; o venv é criado a partir de requirements.txt.', 'wide') : s.runtime === 'docker' ? W.field('compose_file', 'Ficheiro Compose', W.input(s, 'compose_file', 'class="mono"'), 'Privilégios, rede do host e o socket do Docker são recusados.', 'wide') : s.runtime === 'php' ? W.field('php_socket', 'Socket PHP-FPM', W.input(s, 'php_socket', 'class="mono"')) : W.field('build', 'Build', W.select(s, 'build', [['none', 'Sem build'], ['npm', 'npm ci + npm run build']]))}${W.toggle(s, 'auto_deploy', 'Publicar automaticamente quando houver commits novos', 'O painel verifica o GitHub a cada 10 minutos.')}${W.toggle(s, 'deploy_now', 'Fazer a primeira publicação logo a seguir')}</div><div class="req-card">${icon('gauge')}<div><strong>Requisitos estimados</strong><small>${esc(REQUIREMENTS[s.runtime].note)} RAM recomendada ${fmt.bytes(REQUIREMENTS[s.runtime].ram)}.</small></div></div>`,
          validate: s => { const proxied = ['node', 'python', 'docker'].includes(s.runtime); if (proxied && (!(s.port >= 1024 && s.port <= 65535) || App.sites.some(x => ['node', 'python', 'docker'].includes(x.runtime) && x.port === s.port))) return { port: 'Porta entre 1024 e 65535, livre.' }; if (s.runtime === 'python' && !/^[A-Za-z0-9_./-]+( [A-Za-z0-9_./:=$@,-]+){0,12}$/.test(s.start_command || '')) return { start_command: 'Comando simples, sem ; | & ou aspas.' }; if (s.runtime === 'docker' && !/^[A-Za-z0-9_./-]{1,80}\.ya?ml$/.test(s.compose_file || '')) return { compose_file: 'Ex.: docker-compose.yml' }; if (!proxied && !String(s.public_dir).trim()) return { public_dir: 'Campo obrigatório.' }; return null; } },
        { title: 'Revisão', render: s => `<h3 class="wtitle">Confirma antes de criar</h3>${kvRows([['Tipo', APP_TYPES.find(t => t.value === s.runtime).label], ['Nome', esc(s.name)], ['Identificador', `<code>${esc(s.id)}</code>`], ['Endereço', `<code>${esc(siteHost(s))}</code>`], ['Repositório', `${esc(repoName(s.repository))} · <code>${esc(s.branch)}</code>${s.verify?.private ? ' · privado' : ''}`], ['Último commit', s.verify?.commit ? `<code>${esc(s.verify.commit.sha.slice(0, 7))}</code> ${esc(s.verify.commit.message)}` : '—'], ['Build', s.build === 'npm' ? 'npm ci + npm run build' : 'Sem build'], ['node', 'python', 'docker'].includes(s.runtime) ? ['Porta', s.port] : ['Diretório público', `<code>${esc(s.public_dir)}</code>`], s.runtime === 'python' ? ['Arranque', `<code>${esc(s.start_command)}</code>`] : s.runtime === 'docker' ? ['Compose', `<code>${esc(s.compose_file)}</code>`] : null, ['Deploy automático', s.auto_deploy ? 'Sim' : 'Não'], ['Publicar agora', s.deploy_now ? 'Sim' : 'Não']])}` },
      ],
      async onSubmit(s) {
        const payload = { id: s.id, name: s.name.trim(), domain: s.domain, repository: s.repository.trim(), branch: s.branch, runtime: s.runtime, build: ['php', 'python', 'docker'].includes(s.runtime) ? 'none' : s.build, public_dir: ['docker', 'python'].includes(s.runtime) ? '.' : (s.public_dir || '.'), port: Number(s.port) || 3000, php_socket: s.php_socket, start_command: s.runtime === 'python' ? s.start_command : '', compose_file: s.compose_file || 'docker-compose.yml', credential: s.credential || null, auto_deploy: !!s.auto_deploy };
        await post('/sites', payload);
        await DomainPick.dns(s);
        UI.toast(s.deploy_now ? 'A primeira publicação está em curso.' : 'Já podes fazer o primeiro deploy.', { type: 'success', title: 'Projeto criado' });
        App.go('sites/' + s.id);
        if (s.deploy_now) { try { const r = await post('/sites/' + s.id + '/deploy'); Jobs.track(r.job_id, 'Primeiro deploy'); Jobs.open(r.job_id); } catch (e) { UI.toast(e.message, { type: 'warning', title: 'Deploy' }); } }
      },
    });
  },
};

/* ---------------- APIs ---------------- */
const SCOPE_RE = /^[a-z][a-z0-9_-]{0,30}:(read|write|admin|\*)$/;
const API_RUNTIMES = { node: ['Node.js', 'box', 'ok'], python: ['Python', 'cpu', 'info'], php: ['PHP', 'terminal', 'warn'], proxy: ['Serviço existente', 'route', 'mute'] };
Pages.apis = {
  title: 'APIs protegidas',
  async render(ctx) {
    if (ctx.id) return ApiDetail.render(ctx);
    const list = await api('/apis', { force: true });
    return `<div class="page-head"><div><h1>APIs protegidas</h1><p>Cada API corre com utilizador, pasta e processo próprios, escuta só em 127.0.0.1 e só é alcançável pelo gateway: chaves por cliente (hash), âmbitos por método, limites, quotas, IPs permitidos e caminho oculto.</p></div><div class="head-actions">${H.btn('Nova API', 'api-new', 'plus', 'primary')}</div></div>`
      + `<div class="statusbar panel" role="group">${[['APIs', list.length, 'plug', 'info'], ['Chaves ativas', list.reduce((a, x) => a + x.active_keys, 0), 'key', 'ok'], ['Pedidos hoje', fmt.num(list.reduce((a, x) => a + x.today, 0)), 'transfer', 'info'], ['Recusados hoje', fmt.num(list.reduce((a, x) => a + x.denied_today, 0)), 'shield', list.some(x => x.denied_today) ? 'warn' : 'mute']].map(([k, v, i, t]) => `<div class="sb-item"><small>${k}</small><strong class="${t === 'bad' ? 'bad' : t === 'warn' ? 'warn' : ''}" data-tween>${v}</strong></div>`).join('')}</div>`
      + (list.length ? `<div class="site-grid">${list.map(a => { const rt = API_RUNTIMES[a.runtime] || API_RUNTIMES.proxy; const [tone, label] = siteStatus(a); return `<article class="panel site-card"><a class="site-main" href="#apis/${esc(a.id)}"><div class="row">${H.tile(rt[1], rt[2], 'lg')}<div class="grow2"><strong class="truncate">${esc(a.name)}</strong><small class="muted mono truncate">${esc(a.domain)}${esc(a.hidden_prefix ? '/•••' + a.prefix.slice(a.hidden_prefix.length + 1) : a.prefix)}</small></div><span class="status-pill ${tone}"><i></i>${label === 'Publicado' ? 'Online' : label}</span></div><div class="stat-strip mt"><div><small>Hoje</small><strong>${fmt.num(a.today)}</strong></div><div><small>Chaves</small><strong>${a.active_keys}/${a.keys}</strong></div><div><small>Limite</small><strong>${a.default_rate}/min</strong></div></div><div class="row wrap tags"><span class="badge plain">${rt[0]}</span><span class="badge plain">${a.source === 'git' ? 'GitHub' : a.source === 'path' ? 'Pasta' : 'Proxy'}</span>${a.hidden_prefix ? badge('ok', 'Caminho oculto') : ''}${a.allow_ips?.length ? badge('info', 'IPs restritos') : ''}${gitBadge(a.git)}</div></a></article>`; }).join('')}<button type="button" class="panel site-card new-card" data-action="api-new">${H.tile('plus', 'info', 'lg')}<strong>Nova API</strong><small class="muted">A partir do GitHub, de uma pasta do servidor ou de um serviço existente</small></button></div>`
        : `<section class="panel">${H.empty('Nenhuma API protegida', 'Publica uma API a partir do GitHub ou de uma pasta do servidor. O XDC cria o utilizador isolado, o serviço e o gateway com chaves.', 'plug', H.btn('Criar API', 'api-new', 'plus', 'primary'))}</section>`)
      + `<section class="panel pad"><h2>Como cada pedido é verificado</h2><div class="g-auto mt">${[['1', 'Nginx', 'Só o prefixo da API responde (tudo o resto é 404) e há limite por IP.'], ['2', 'Gateway', 'auth_request ao XDC por loopback: chave, âmbito, IP, origem, limite e quota.'], ['3', 'Limpeza', 'A chave é removida do pedido; a app recebe X-XDC-Client.'], ['4', 'Aplicação', 'Processo isolado em 127.0.0.1, sem acesso às outras APIs.']].map(([n, t, d]) => `<div class="plan-step done"><b>${n}</b><div><strong>${t}</strong><small>${d}</small></div></div>`).join('')}</div></section>`;
  },
};
const API_TABS = [['resumo', 'Resumo', 'grid'], ['chaves', 'Chaves', 'key'], ['git', 'Git e deploys', 'git'], ['seguranca', 'Segurança', 'shield'], ['logs', 'Logs', 'terminal'], ['nginx', 'Nginx', 'file']];
const ApiDetail = {
  async render(ctx) {
    const d = await api('/apis/' + encodeURIComponent(ctx.id), { force: true }), a = d.api;
    const tab = API_TABS.some(t => t[0] === ctx.params.get('tab')) ? ctx.params.get('tab') : 'resumo';
    ctx.state = { api: a, detail: d };
    const rt = API_RUNTIMES[a.runtime] || API_RUNTIMES.proxy, [tone, label] = siteStatus(a);
    const tabs = API_TABS.filter(([id]) => id !== 'git' || a.source === 'git');
    return `<div class="crumbs"><a href="#apis">APIs protegidas</a><span class="slash">/</span><span class="mono">${esc(a.id)}</span></div>`
      + `<div class="page-head"><div class="row">${H.tile(rt[1], rt[2], 'lg')}<div><h1>${esc(a.name)} <span class="status-pill ${tone}"><i></i>${label === 'Publicado' ? 'Online' : label}</span></h1><p class="mono">${esc(d.url)}</p></div></div><div class="head-actions">${a.source === 'git' ? H.btn('Rollback', 'api-rollback', 'refresh', '', `data-id="${esc(a.id)}" ${a.previous ? '' : 'disabled'}`) : ''}${H.btn('Nova chave', 'api-key-new', 'key', '', `data-id="${esc(a.id)}"`)}${H.btn(a.status === 'deployed' ? 'Republicar' : 'Publicar', 'api-deploy', 'rocket', 'primary', `data-id="${esc(a.id)}"`)}</div></div>`
      + `<div class="tabs" role="tablist">${tabs.map(([id, l, i]) => `<a href="#apis/${esc(a.id)}?tab=${id}" role="tab" class="${id === tab ? 'active' : ''}">${icon(i)}${l}${id === 'chaves' ? `<span class="count">${d.keys.filter(k => !k.revoked).length}</span>` : ''}</a>`).join('')}</div>`
      + await ApiTabs[tab](a, d);
  },
};
const ApiTabs = {
  resumo(a, d) {
    const days = d.usage.map(u => u.day), ok = d.usage.map(u => u.count), denied = d.usage.map(u => u.denied);
    const curl = `curl -H "Authorization: Bearer <chave>" ${d.url}`;
    return `<div class="g-auto-s">${[['Pedidos (30 d)', fmt.num(ok.reduce((x, y) => x + y, 0))], ['Recusados (30 d)', fmt.num(denied.reduce((x, y) => x + y, 0))], ['Chaves ativas', d.keys.filter(k => !k.revoked && (!k.expires || k.expires > Date.now() / 1000)).length], ['Limite padrão', a.default_rate + '/min']].map(([k, v]) => `<div class="panel pad"><small class="muted">${k}</small><div class="stat-big" data-tween>${v}</div></div>`).join('')}</div>`
      + `<section class="panel"><div class="panel-head"><div><h2>Pedidos por dia</h2><p>Autorizados e recusados pelo gateway</p></div><div class="legend"><span><i class="kok"></i>Autorizados</span><span><i class="kbad"></i>Recusados</span></div></div><div class="chart-box">${ok.length ? Chart.bars(ok.map((v, i) => [v, denied[i]]), { clsA: 'kok', clsB: 'kbad', h: 140 }) + `<div class="axis"><span>${esc(days[0] || '')}</span><span>${esc(days.at(-1) || '')}</span></div>` : H.empty('Ainda sem pedidos', 'Os pedidos aparecem aqui depois de publicada a API e criada uma chave.', 'activity')}</div></section>`
      + `<div class="row-wrap"><section class="panel half pad stack"><h2>Endereço</h2>${kvRows([['URL pública', `<code class="break">${esc(d.url)}</code>`], ['Caminho oculto', a.hidden_prefix ? badge('ok', 'Ativo') + ` <button class="button tiny" data-action="api-rotate" data-id="${esc(a.id)}">Rodar</button>` : badge('mute', 'Desligado')], ['Runtime', esc((API_RUNTIMES[a.runtime] || [])[0] || a.runtime)], ['Origem', a.source === 'git' ? esc(repoName(a.repository)) + ` · <code>${esc(a.branch)}</code>` : a.source === 'path' ? `<code class="break">${esc(a.path)}</code>` : `127.0.0.1:${a.port}`], ['Porta interna', `<code>127.0.0.1:${a.port}</code>`], ['Utilizador isolado', `<code>${esc(d.user)}</code>`], d.unit ? ['Serviço systemd', `<code>${esc(d.unit)}</code>`] : null, ['Criada', fmt.date(a.created)]])}<div class="copy-row"><code class="grow2 break">${esc(curl)}</code><button class="button sm" data-copy="${esc(curl)}">${icon('copy')}</button></div></section>`
      + `<section class="panel half pad stack"><h2>Isolamento</h2>${['Utilizador de sistema próprio e pasta 0750 (root:' + d.user + ')', 'Processo em 127.0.0.1 com ProtectSystem=strict, PrivateTmp e NoNewPrivileges', `Memória máxima ${a.memory_mb} MB`, 'Tudo fora do prefixo responde 404; a chave nunca chega à aplicação', a.allow_ips.length ? `Apenas os IPs: ${a.allow_ips.join(', ')}` : 'Qualquer IP com chave válida', a.cors.length ? `CORS: ${a.cors.join(', ')}` : 'CORS bloqueado para navegadores'].map(t => `<div class="plan-step done"><b>✓</b><div><strong>${esc(t)}</strong></div></div>`).join('')}</section></div>`;
  },
  chaves(a, d) {
    return `<section class="panel"><div class="panel-head"><div><h2>Chaves de clientes</h2><p>O segredo é mostrado uma única vez; aqui só fica o prefixo. Uma chave por cliente permite revogar acessos individualmente.</p></div>${H.btn('Nova chave', 'api-key-new', 'key', 'primary sm', `data-id="${esc(a.id)}"`)}</div>${UI.table({ id: 'api-keys', rows: d.keys, footer: false, searchKeys: k => [k.client, k.prefix, ...k.scopes], columns: [
      { key: 'client', label: 'Cliente', render: (k, q) => `<strong>${highlight(k.client, q)}</strong><small class="mono">${esc(k.prefix)}</small>` },
      { key: 'scopes', label: 'Âmbitos', sort: false, render: k => k.scopes.map(s => `<code>${esc(s)}</code>`).join(' ') },
      { key: 'rate', label: 'Limite', align: 'right', render: k => `${k.rate}/min${k.quota ? `<small>quota ${fmt.num(k.quota)}</small>` : ''}` },
      { key: 'used', label: 'Uso', align: 'right', render: k => `<span class="num">${fmt.num(k.used || 0)}</span><small>${k.last_used ? fmt.ago(k.last_used) : 'nunca'}</small>` },
      { key: 'expires', label: 'Estado', render: k => k.revoked ? badge('bad', 'Revogada') : k.expires && k.expires < Date.now() / 1000 ? badge('warn', 'Expirada') : badge('ok', k.expires ? 'Expira ' + new Date(k.expires * 1000).toLocaleDateString(LOCALE) : 'Sem validade') },
      { label: '', sort: false, align: 'right', render: k => k.revoked ? '' : `<button class="button tiny danger" data-action="api-key-revoke" data-id="${esc(a.id)}" data-key="${esc(k.id)}" data-client="${esc(k.client)}">Revogar</button>` },
    ], empty: H.empty('Sem chaves', 'Cria uma chave por cliente.', 'key', H.btn('Nova chave', 'api-key-new', 'key', 'primary sm', `data-id="${esc(a.id)}"`)) })}</section>`;
  },
  async git(a, d) {
    const g = await api(`/apis/${a.id}/git`, { force: true }).catch(e => ({ error: e.message })) || {};
    const ci = a.commit_info, cmp = g.compare;
    return `<section class="panel"><div class="panel-head"><div><h2>Repositório</h2><p>${esc(repoName(a.repository))} · <code>${esc(a.branch)}</code></p></div><div class="row">${H.btn('Verificar agora', 'api-git-check', 'refresh', 'sm', `data-id="${esc(a.id)}"`)}${H.btn(g.behind ? 'Publicar última versão' : 'Publicar', 'api-deploy', 'rocket', 'primary sm', `data-id="${esc(a.id)}"`)}</div></div><div class="panel-body stack">${g.error ? H.notice(esc(g.error), 'danger', 'github') : ''}<div class="git-compare"><div><span class="hud-label">Publicado</span>${a.commit ? `<div class="commit-line">${icon('commit')}<code>${esc(a.commit.slice(0, 7))}</code><span class="truncate">${esc(ci?.message || '—')}</span></div>` : '<p class="muted">Ainda sem publicação.</p>'}</div>${icon('arrow-right')}<div><span class="hud-label">GitHub</span>${g.remote ? `<div class="commit-line">${icon('commit')}<code>${esc(g.remote.sha.slice(0, 7))}</code><span class="truncate">${esc(g.remote.message)}</span></div><small class="muted">${commitAgo(g.remote)}</small>` : '<p class="muted">—</p>'}</div></div>${cmp?.commits?.length ? `<div class="changelog">${cmp.commits.map(c => `<div class="commit-row">${icon('commit')}<code>${esc(c.sha.slice(0, 7))}</code><span class="grow2 truncate">${esc(c.message)}</span><small class="muted">${commitAgo(c)}</small></div>`).join('')}</div>` : ''}<div class="kv-list"><div><span>Publicar automaticamente commits novos</span>${switchBtn(!!a.auto_deploy, 'api-auto', `data-id="${esc(a.id)}"`)}</div></div></div></section>`
      + `<section class="panel"><div class="panel-head"><div><h2>Operações</h2></div></div>${jobsTable('api-jobs', d.jobs)}</section>`;
  },
  seguranca(a) {
    return `<section class="panel pad stack"><div><h2>Acesso e limites</h2><p class="muted">Alterações ao CORS, limite e corpo máximo aplicam-se ao republicar (o Nginx é regenerado).</p></div><form class="form-grid" id="api-sec-form"><label class="field">Limite padrão (pedidos/min)<input type="number" name="default_rate" min="1" max="100000" value="${a.default_rate}"></label><label class="field">Corpo máximo (KB)<input type="number" name="max_body_kb" min="1" max="102400" value="${a.max_body_kb}"></label><label class="field">Memória máxima (MB)<input type="number" name="memory_mb" min="64" max="65536" value="${a.memory_mb}"></label><label class="field">Comando de arranque<input name="start_command" class="mono" value="${esc(a.start_command || '')}" placeholder="${a.runtime === 'node' ? 'npm start' : a.runtime === 'python' ? '.venv/bin/uvicorn main:app --host 127.0.0.1 --port $PORT' : '—'}" ${['node', 'python'].includes(a.runtime) ? '' : 'disabled'}></label><label class="field wide">IPs permitidos (API inteira)<input name="allow_ips" class="mono" value="${esc(a.allow_ips.join(', '))}" placeholder="vazio = qualquer IP com chave"><span class="help">IPs ou redes separados por vírgula, ex.: 203.0.113.10, 198.51.100.0/24</span></label><label class="field wide">Origens CORS<input name="cors" class="mono" value="${esc(a.cors.join(', '))}" placeholder="https://app.cliente.pt"><span class="help">Vazio bloqueia chamadas de navegadores de outros domínios.</span></label><div class="wide row end">${H.btn('Guardar', 'api-sec-save', 'check', 'primary', `data-id="${esc(a.id)}"`)}</div></form></section>`
      + `<section class="panel pad stack danger-zone"><h2>Zona de perigo</h2><div class="row wrap"><div class="grow2"><strong>Remover esta API</strong><small class="muted">Para o serviço, remove o Nginx e todas as chaves. Os ficheiros são mantidos.</small></div>${H.btn('Remover API', 'api-delete', 'trash', 'danger', `data-id="${esc(a.id)}"`)}</div></section>`;
  },
  async logs(a) {
    const r = await api(`/apis/${a.id}/logs?kind=app`, { force: true }).catch(e => ({ log: e.message }));
    return `<section class="panel"><div class="panel-head"><div><h2>Logs da aplicação</h2></div><button class="button sm" data-copy="${esc(r.log || '')}">${icon('copy')}Copiar</button></div><div class="panel-body"><pre class="log">${r.log ? esc(r.log) : '<span class="faint">Sem entradas.</span>'}</pre></div></section>`;
  },
  nginx(a, d) {
    return `<section class="panel"><div class="panel-head"><div><h2>Configuração Nginx gerada</h2><p>Um ficheiro por domínio de APIs; o certificado é preservado em cada regeneração.</p></div><button class="button sm" data-copy="${esc(d.nginx)}">${icon('copy')}Copiar</button></div><div class="panel-body"><pre class="code">${esc(d.nginx)}</pre></div></section>`;
  },
};

const ApiWizard = {
  async open() {
    await Promise.all([GitCheck.load(), loadZones()]);
    const dbs = await api('/databases').then(r => r.databases.filter(x => !x.error)).catch(() => []);
    const st = { source: 'git', runtime: 'node', repository: '', branch: 'main', credential: '', build: 'none', path: '', port: null, name: '', id: '', sub: 'api', base_path: '/', version: 'v1', hidden: true, default_rate: 120, max_body_kb: 1024, cors: '', allow_ips: '', memory_mb: 512, start_command: '', auto_deploy: true, deploy_now: true, database: '', touched: false };
    const urlSuffix = s => `/${s.hidden ? '••••••/' : ''}${(s.base_path || '/').replace(/^\/|\/$/g, '')}${s.base_path && s.base_path !== '/' ? '/' : ''}${s.version ? s.version + '/' : ''}`.replace(/\/+/g, '/');
    UI.wizard({
      title: 'Nova API protegida', eyebrow: 'Gateway isolado', icon: 'plug', submitLabel: 'Criar API', state: st,
      steps: [
        { title: 'Origem', render: s => `<h3 class="wtitle">De onde vem a API?</h3>${W.cards(s, 'source', [{ value: 'git', label: 'GitHub', icon: 'github', description: 'Clonada para uma pasta isolada; atualizações por commit.' }, { value: 'path', label: 'Pasta do servidor', icon: 'folder', description: 'Código que já existe no servidor (explorador).' }, { value: 'proxy', label: 'Serviço existente', icon: 'route', description: 'Algo já a correr numa porta local; só o gateway.' }])}${s.source !== 'proxy' ? `<h3 class="wtitle mt">Runtime</h3>${W.cards(s, 'runtime', [{ value: 'node', label: 'Node.js', icon: 'box', tone: 'ok', description: 'Express, Fastify, Nest…' }, { value: 'python', label: 'Python', icon: 'cpu', description: 'FastAPI, Flask, Django…' }, { value: 'php', label: 'PHP', icon: 'terminal', tone: 'warn', description: 'Laravel, Slim… (pool FPM própria)' }])}` : ''}`,
          onInput: (k, s) => { if (k === 'source') s.runtime = s.source === 'proxy' ? 'proxy' : (s.runtime === 'proxy' ? 'node' : s.runtime); } },
        { title: 'Código', render: s => s.source === 'git' ? `<h3 class="wtitle">Repositório GitHub</h3>${GitCheck.fields(s)}`
            : s.source === 'path' ? `<h3 class="wtitle">Pasta da API no servidor</h3><div class="picked">${icon('folder')}<div class="grow2"><strong class="mono break">${esc(s.path || 'Nenhuma pasta escolhida')}</strong><small class="muted">${s.detected ? `Detetado: ${esc(s.detected.framework)}${s.detected.start_command ? ' · ' + esc(s.detected.start_command) : ''}` : 'Só pastas dentro das raízes permitidas (ex.: /srv, /var/www, /opt).'}</small></div><button type="button" class="button primary" data-pick-folder>${icon('folder')}Explorar</button></div>${H.notice('O serviço corre com o utilizador isolado desta API: garante que esse utilizador pode ler a pasta (pastas dentro de /srv/xdc/apis recebem as permissões automaticamente).', 'warning')}`
            : `<h3 class="wtitle">Serviço existente</h3><div class="form-grid">${W.field('port', 'Porta local', W.input(s, 'port', 'type="number" min="1" max="65535" placeholder="8080"'), 'O serviço deve escutar em 127.0.0.1 nesta porta.')}</div>`,
          mount: (body, s, ctl) => { if (s.source === 'git') GitCheck.mount(body, s, ctl, det => { if (det?.runtime && ['node', 'python', 'php'].includes(det.runtime)) s.runtime = det.runtime; }); $('[data-pick-folder]', body)?.addEventListener('click', async () => { const r = await Explorer.pick({ start: s.path, title: 'Pasta da API' }); if (r) { s.path = r.path; s.detected = r.detected; if (r.detected?.runtime && ['node', 'python', 'php'].includes(r.detected.runtime)) { s.runtime = r.detected.runtime; s.start_command = r.detected.start_command || s.start_command; } ctl.redraw(); } }); },
          onInput: (k, s, ctl) => { GitCheck.invalidate(k, s); if (k === 'credential') ctl.redraw(); },
          validate: s => s.source === 'git' ? (!s.verify ? { _: 'Verifica a ligação ao GitHub antes de continuar.' } : !s.verify.ok ? { _: s.verify.message } : null) : s.source === 'path' ? (!s.path ? { _: 'Escolhe a pasta da API.' } : null) : (!(s.port >= 1 && s.port <= 65535) ? { port: 'Porta inválida.' } : null) },
        { title: 'Endereço', render: s => { s.url_suffix = urlSuffix(s); return `<h3 class="wtitle">Nome e endereço público</h3><div class="form-grid">${W.field('name', 'Nome', W.input(s, 'name', 'maxlength="80" placeholder="API de encomendas"'))}${W.field('id', 'Identificador', W.input(s, 'id', 'maxlength="31" class="mono"'))}</div>${DomainPick.render(s)}<div class="form-grid mt">${W.field('base_path', 'Caminho base', W.input(s, 'base_path', 'class="mono" placeholder="/encomendas"'))}${W.field('version', 'Versão', W.input(s, 'version', 'class="mono" placeholder="v1"'))}${W.toggle(s, 'hidden', 'Caminho oculto (segmento aleatório)', 'Acrescenta um segmento secreto ao URL: a API fica invisível a varrimentos e a quem não o conhece.')}</div>`; },
          onInput: (k, s, ctl, el) => { if (k === 'id') s.touched = true; if (k === 'name' && !s.touched) { s.id = slugify(el.value); const i = $('[data-s=id]'); if (i) i.value = s.id; } if (['domain_mode', 'zone', 'hidden'].includes(k)) ctl.redraw(); if (['sub', 'domain', 'zone', 'base_path', 'version'].includes(k)) { DomainPick.finalize(s); s.url_suffix = urlSuffix(s); const p = $('.url-preview span'); if (p) p.textContent = 'https://' + (s.domain || '…') + s.url_suffix; } },
          validate: s => { const e = {}; if ((s.name || '').trim().length < 2) e.name = 'Mínimo 2 caracteres.'; if (!/^[a-z][a-z0-9-]{1,30}$/.test(s.id)) e.id = 'Minúsculas, números e hífen; começa por letra.'; if (!/^\/[A-Za-z0-9/_-]{0,60}$/.test(s.base_path)) e.base_path = 'Ex.: /encomendas'; if (s.version && !/^v\d{1,2}$/.test(s.version)) e.version = 'Ex.: v1'; Object.assign(e, DomainPick.validate(s) || {}); return e; } },
        { title: 'Segurança', render: s => `<h3 class="wtitle">Limites e acesso</h3><div class="form-grid">${W.field('default_rate', 'Limite por IP (pedidos/min)', W.input(s, 'default_rate', 'type="number" min="1" max="100000"'))}${W.field('max_body_kb', 'Corpo máximo (KB)', W.input(s, 'max_body_kb', 'type="number" min="1" max="102400"'))}${W.field('allow_ips', 'IPs permitidos', W.input(s, 'allow_ips', 'class="mono" placeholder="vazio = qualquer IP com chave"'), 'IPs ou redes separados por vírgula.', 'wide')}${W.field('cors', 'Origens CORS', W.input(s, 'cors', 'class="mono" placeholder="https://app.cliente.pt"'), 'Só para chamadas a partir de navegadores.', 'wide')}${s.source !== 'proxy' ? W.field('memory_mb', 'Memória máxima (MB)', W.input(s, 'memory_mb', 'type="number" min="64" max="65536"')) : ''}${['node', 'python'].includes(s.runtime) ? W.field('start_command', 'Comando de arranque', W.input(s, 'start_command', `class="mono" placeholder="${s.runtime === 'node' ? 'npm start' : '.venv/bin/uvicorn main:app --host 127.0.0.1 --port $PORT'}"`), 'A API deve escutar em 127.0.0.1:$PORT.') : ''}${dbs.length ? W.field('database', 'Base de dados ligada', W.select(s, 'database', [['', 'Nenhuma'], ...dbs.map(x => [x.name, `${x.name} · ${x.engine}`])])) : ''}${s.source === 'git' ? W.toggle(s, 'auto_deploy', 'Publicar automaticamente commits novos') : ''}${s.source !== 'proxy' || true ? W.toggle(s, 'deploy_now', 'Publicar logo a seguir') : ''}</div>`,
          validate: s => { const e = {}; for (const ip of String(s.allow_ips).split(',').map(x => x.trim()).filter(Boolean)) if (!/^[0-9a-f:.]+(\/\d{1,3})?$/i.test(ip)) e.allow_ips = `IP inválido: ${ip}`; for (const o of String(s.cors).split(',').map(x => x.trim()).filter(Boolean)) if (!/^https:\/\/[a-z0-9.-]+(:\d+)?$/.test(o)) e.cors = 'Usa https://dominio (sem barra final).'; return e; } },
        { title: 'Revisão', render: s => `<h3 class="wtitle">Confirma antes de criar</h3>${kvRows([['Nome', esc(s.name)], ['Origem', s.source === 'git' ? `${esc(repoName(s.repository))} · <code>${esc(s.branch)}</code>` : s.source === 'path' ? `<code class="break">${esc(s.path)}</code>` : `127.0.0.1:${s.port}`], ['Runtime', esc((API_RUNTIMES[s.runtime] || [])[0] || s.runtime)], ['URL', `<code>https://${esc(siteHost(s))}${esc(urlSuffix(s))}</code>`], ['Caminho oculto', s.hidden ? 'Sim (gerado ao criar)' : 'Não'], ['Limite', `${s.default_rate}/min por IP`], ['IPs permitidos', esc(s.allow_ips || 'qualquer')], ['Publicar agora', s.deploy_now ? 'Sim' : 'Não']])}${H.notice('Depois de criada, gera uma chave para cada cliente no separador Chaves.', '', 'key')}` },
      ],
      async onSubmit(s) {
        const list = v => String(v || '').split(',').map(x => x.trim()).filter(Boolean);
        const r = await post('/apis', { id: s.id, name: s.name.trim(), runtime: s.source === 'proxy' ? 'proxy' : s.runtime, source: s.source, repository: s.repository, branch: s.branch || 'main', credential: s.credential || null, path: s.path, port: s.source === 'proxy' ? Number(s.port) : null, domain: s.domain, base_path: s.base_path || '/', version: s.version || '', hidden: !!s.hidden, default_rate: Number(s.default_rate) || 120, max_body_kb: Number(s.max_body_kb) || 1024, cors: list(s.cors), allow_ips: list(s.allow_ips), memory_mb: Number(s.memory_mb) || 512, start_command: s.start_command || '', auto_deploy: !!s.auto_deploy, database: s.database || null });
        await DomainPick.dns(s);
        UI.toast(`URL: ${r.url}`, { type: 'success', title: 'API criada' });
        App.go('apis/' + s.id);
        if (s.deploy_now) { try { const j = await post(`/apis/${s.id}/deploy`); Jobs.track(j.job_id, 'Publicar API'); Jobs.open(j.job_id); } catch (e) { UI.toast(e.message, { type: 'warning', title: 'Publicação' }); } }
      },
    });
  },
};

Object.assign(ACTIONS, {
  'site-period': el => { const s = App.ctx?.state?.site; if (s) App.go(`sites/${s.id}?tab=analytics&h=${el.dataset.hours}`); },
  'site-git-check': async el => { el.classList.add('is-busy'); try { await api(`/sites/${el.dataset.id}/git?force=true`, { force: true }); Notify.poll(true); App.rerender(); } finally { el.classList.remove('is-busy'); } },
  'site-auto': async el => { const { site: s } = await api('/sites/' + el.dataset.id, { force: true }); await patch('/sites/' + s.id, { name: s.name, repository: s.repository, branch: s.branch, build: s.build, credential: s.credential || null, auto_deploy: !el.classList.contains('on') }); UI.toast('Preferência guardada.', { type: 'success' }); App.rerender(); },
  // Comando de publicação: corre na versão nova antes de ela entrar no ar (migrações da base de dados)
  'site-release-cmd': async el => {
    const id = el.dataset.id, enc = encodeURIComponent(id);
    const s = (App.ctx?.state?.site?.id === id ? App.ctx.state.site : null) || (await api('/sites/' + enc, { force: true })).site;
    // sugestão: o comando de uma tarefa agendada que já migra a base de dados deste projeto
    const tasks = await api(`/sites/${enc}/tasks`, { force: true }).catch(() => ({ tasks: [] }));
    // só tarefas ativas (uma desligada pode estar desligada de propósito); a que corre mais vezes primeiro (é a que mantém o esquema em dia)
    const hint = (tasks.tasks || []).filter(t => t.enabled && !t.shell && /migrat|migrate/i.test(t.command + ' ' + t.name))
      .sort((a, b) => (a.kind === 'interval' ? 0 : 1) - (b.kind === 'interval' ? 0 : 1))[0];
    UI.form({
      title: 'Antes de pôr no ar', eyebrow: id, icon: 'terminal', submitLabel: 'Guardar',
      intro: H.notice('Em cada publicação, depois do build e <b>antes</b> de a versão nova entrar no ar, o painel corre este comando na pasta da versão nova, como o utilizador isolado do projeto e com o <code>shared/.env</code>. Se falhar (código de saída ≠ 0), a publicação pára e a versão anterior continua no ar. Deixa vazio para desligar.', 'info')
        + (hint && hint.command !== s.release_command ? H.notice(`Sugestão: a tarefa «${esc(hint.name)}» já corre <code>${esc(hint.command)}</code>. Usa o mesmo comando aqui para a migração acontecer em cada publicação.`, 'success') : ''),
      values: { command: s.release_command || (hint ? hint.command : ''), timeout: String(s.release_timeout || 300) },
      fields: [
        { name: 'command', label: 'Comando', mono: true, wide: true, maxlength: 400, placeholder: 'dotnet .xdc/api/Xdc.Api.dll migrate default', help: 'Programa e argumentos simples, como o comando de arranque. Ex.: php artisan migrate --force · npx prisma migrate deploy.' },
        { name: 'timeout', label: 'Tempo máximo', type: 'select', wide: true, options: [[60, '1 min'], [300, '5 min'], [600, '10 min'], [1800, '30 min'], [3600, '1 h']].map(([v, l]) => ({ value: String(v), label: l })) },
      ],
      async onSubmit(v) {
        await post(`/sites/${enc}/release-command`, { command: (v.command || '').trim(), timeout: Number(v.timeout) || 300 });
        UI.toast((v.command || '').trim() ? 'Guardado: corre em cada publicação, antes de a versão nova entrar no ar.' : 'Comando de publicação desligado.', { type: 'success' });
        App.rerender();
      },
    });
  },
  // Estado do site: no ar, «Offline» (página com mensagem), «Em desenvolvimento» (página «Em preparação») ou desligado por completo
  'site-offline': async el => {
    const id = el.dataset.id, enc = encodeURIComponent(id);
    const s = (App.ctx?.state?.site?.id === id ? App.ctx.state.site : null) || (await api('/sites/' + enc, { force: true })).site;
    const current = s.offline ? (SITE_MODES[s.offline_mode] ? s.offline_mode : 'offline') : 'online';
    // acesso de desenvolvimento: senha só deste site; quem a souber vê o site verdadeiro enquanto o domínio mostra «Em preparação»
    const dev = await api(`/sites/${enc}/devaccess`, { force: true }).catch(() => ({ configured: false, enabled: false, sessions: [] }));
    const open = (dev.sessions || []).length;
    const devHelp = dev.configured
      ? `Deixa vazio para manter a senha atual. Trocar a senha termina as sessões abertas.${open ? ` Sessões abertas agora: ${open}.` : ''}`
      : 'Pelo menos 10 caracteres. Não fica guardada: só o hash (scrypt). Usa uma senha só para este site.';
    const preview = mode => `<a href="/api/sites/${enc}/offline/preview?mode=${mode}" target="_blank" rel="noopener">Pré-visualizar a página ${mode === 'soon' ? '«Em preparação»' : '«Offline»'}</a>`;
    const intro = mode => mode === 'online' ? 'Os processos do projeto arrancam e o domínio volta a servir o site.'
      : mode === 'off' ? 'O domínio deixa de responder: não aparece página nenhuma (a ligação fecha sem resposta). Os processos param. A monitorização mostra «Desligado de propósito».'
        : `Quem abrir o domínio vê a página ${mode === 'soon' ? '«Em preparação · Projeto em desenvolvimento»' : '«Offline»'} com a tua marca. ${mode === 'soon' ? 'Os processos param, exceto com o acesso de desenvolvimento ligado.' : 'Os processos param.'} A página não recarrega: abre o site sozinha quando ele voltar. ${preview(mode)}`;
    const devTime = m => m < 60 ? `${m} min` : `${m / 60} h`;
    const devIntro = '<b>Acesso de desenvolvimento:</b> na página «Em preparação», clica <b>no cadeado</b> do canto inferior esquerdo (no telemóvel, canto superior esquerdo) e escreve a senha. Podes pedir mais cliques seguidos em «Cliques no cadeado» para o deixar mais escondido. O site abre logo, só nesse navegador; os outros visitantes continuam a ver «Em preparação». Quando acaba o tempo escolhido, a página volta sozinha a «Em preparação». Só funciona por HTTPS. Para sair antes: <code>/__xdc_dev/logout</code> no domínio.';
    UI.form({
      title: 'Estado do site', eyebrow: id, icon: 'power', submitLabel: 'Aplicar',
      intro: `<div data-site-mode-intro>${H.notice(intro(current === 'online' ? 'offline' : current), 'info')}${current === 'soon' && dev.enabled ? H.notice(devIntro, 'info') : ''}</div>`,
      values: { mode: current === 'online' ? 'offline' : current, message: s.offline_message || '', dev: !!dev.enabled, dev_password: '', dev_minutes: String(dev.minutes || 60), dev_clicks: String(dev.clicks || 1), end_sessions: false },
      fields: [
        { name: 'mode', label: 'Como fica o domínio', type: 'choice', wide: true, options: [
          ...(s.offline ? [{ value: 'online', label: 'No ar', description: 'Volta a servir o site.', icon: 'check-circle', tone: 'ok' }] : []),
          { value: 'offline', label: 'Offline', description: 'Página «Offline» com uma mensagem (HTTP 503).', icon: 'power', tone: 'warn' },
          { value: 'soon', label: 'Em desenvolvimento', description: 'Página «Em preparação» (HTTP 503).', icon: 'code', tone: 'info' },
          { value: 'off', label: 'Desligado', description: 'Sem página: o domínio não responde nada.', icon: 'x-circle', tone: 'red' },
        ] },
        { name: 'message', label: 'Mensagem (opcional)', type: 'textarea', maxlength: 280, wide: true, placeholder: 'Ex.: Voltamos na segunda-feira. · Lançamento em janeiro.', showIf: d => d.mode === 'offline' || d.mode === 'soon' },
        { name: 'dev', label: 'Acesso de desenvolvimento (com senha)', type: 'switch', wide: true, help: 'O site continua a correr e só quem souber a senha o vê, no navegador onde a escreveu.', showIf: d => d.mode === 'soon' },
        { name: 'dev_password', label: dev.configured ? 'Nova senha de desenvolvimento (opcional)' : 'Senha de desenvolvimento', type: 'password', minlength: 10, maxlength: 200, wide: true, autocomplete: 'new-password', help: devHelp, showIf: d => d.mode === 'soon' && d.dev },
        { name: 'dev_minutes', label: 'Tempo de acesso depois da senha', type: 'select', wide: true, help: 'Passado este tempo, a página volta sozinha a «Em preparação» e é preciso escrever a senha outra vez.',
          options: (dev.options || [15, 30, 60, 120, 240, 480, 720]).map(m => ({ value: String(m), label: devTime(m) })), showIf: d => d.mode === 'soon' && d.dev },
        { name: 'dev_clicks', label: 'Cliques no cadeado para abrir a senha', type: 'select', wide: true, help: 'Um clique é o mais simples (ideal para mostrar o protótipo a um cliente). Mais cliques seguidos deixam o acesso mais escondido.',
          options: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(n => ({ value: String(n), label: n === 1 ? '1 clique (abre logo)' : `${n} cliques seguidos` })), showIf: d => d.mode === 'soon' && d.dev },
        ...(open ? [{ name: 'end_sessions', label: `Terminar as ${open} sessão(ões) abertas agora`, type: 'switch', wide: true, showIf: d => d.mode === 'soon' && d.dev }] : []),
      ],
      onChange: (d, h) => { const box = $('[data-site-mode-intro]', h.el); if (box) box.innerHTML = H.notice(intro(d.mode), d.mode === 'online' ? 'info' : 'warning') + (d.mode === 'soon' && d.dev ? H.notice(devIntro, 'info') : ''); },
      async onSubmit(v) {
        const withText = v.mode === 'offline' || v.mode === 'soon';
        const wantDev = v.mode === 'soon' && !!v.dev, password = wantDev ? (v.dev_password || '') : '';
        if (wantDev && !dev.configured && password.length < 10) throw new Error('Escolhe uma senha de desenvolvimento com pelo menos 10 caracteres.');
        if (password && password.length < 10) throw new Error('A senha de desenvolvimento precisa de pelo menos 10 caracteres.');
        if (wantDev && v.end_sessions && !password) { const r = await api(`/sites/${enc}/devaccess/sessions`, { method: 'DELETE' }); UI.toast(`${r.ended} sessão(ões) terminada(s).`, { type: 'success' }); }
        const minutes = wantDev ? Number(v.dev_minutes) || 60 : null, sameMinutes = !wantDev || minutes === (dev.minutes || 60);
        const clicks = wantDev ? Number(v.dev_clicks) || 1 : null, sameClicks = !wantDev || clicks === (dev.clicks || 1);
        if (v.mode === current && (!withText || (v.message || '') === (s.offline_message || '')) && wantDev === !!dev.enabled && !password && sameMinutes && sameClicks) { App.rerender(); return; }
        const body = v.mode === 'online' ? { offline: false } : { offline: true, mode: v.mode, message: withText ? v.message || '' : '', dev: wantDev, ...(password ? { dev_password: password } : {}), ...(wantDev ? { dev_minutes: minutes, dev_clicks: clicks } : {}) };
        const r = await post(`/sites/${enc}/offline`, body);
        if (r?.job_id) { Jobs.track(r.job_id, (v.mode === 'online' ? 'Ligar ' : SITE_MODES[v.mode] + ' · ') + id); setTimeout(() => Jobs.open(r.job_id), 200); App.refreshSoon(); }
        else { UI.toast('Guardado.', { type: 'success' }); App.rerender(); }
      },
    });
  },
  'api-new': () => ApiWizard.open(),
  'api-deploy': el => operation({ title: 'Publicar API', icon: 'rocket', confirmLabel: 'Publicar', message: 'O serviço da API é (re)configurado com o utilizador isolado e o Nginx é regenerado para este domínio.', details: ['Releases Git preservam a anterior para rollback.', 'A API só fica concluída quando abrir a porta interna.'], request: () => post(`/apis/${el.dataset.id}/deploy`) }),
  'api-rollback': el => operation({ title: 'Rollback da API', icon: 'refresh', danger: true, confirmLabel: 'Fazer rollback', message: 'A API volta à release anterior.', request: () => post(`/apis/${el.dataset.id}/rollback`) }),
  'api-rotate': el => operation({ title: 'Rodar caminho oculto', icon: 'refresh', danger: true, confirmLabel: 'Rodar', message: 'É gerado um novo segmento secreto. Os clientes têm de passar a usar o novo URL.', request: () => post(`/apis/${el.dataset.id}/rotate-path`), success: 'Caminho rodado.' }),
  'api-git-check': async el => { el.classList.add('is-busy'); try { await api(`/apis/${el.dataset.id}/git?force=true`, { force: true }); App.rerender(); } finally { el.classList.remove('is-busy'); } },
  'api-auto': async el => { await patch('/apis/' + el.dataset.id, { auto_deploy: !el.classList.contains('on') }); UI.toast('Preferência guardada.', { type: 'success' }); App.rerender(); },
  'api-sec-save': async el => { const f = $('#api-sec-form'), list = v => v.split(',').map(x => x.trim()).filter(Boolean); await patch('/apis/' + el.dataset.id, { default_rate: Number(f.default_rate.value), max_body_kb: Number(f.max_body_kb.value), memory_mb: Number(f.memory_mb.value), start_command: f.start_command.disabled ? null : f.start_command.value.trim(), allow_ips: list(f.allow_ips.value), cors: list(f.cors.value) }); UI.toast('Guardado. Republica para aplicar ao Nginx e ao serviço.', { type: 'success' }); App.rerender(); },
  'api-delete': el => operation({ title: 'Remover API', danger: true, icon: 'trash', confirmLabel: 'Remover', typeToConfirm: el.dataset.id, message: 'O serviço e a configuração Nginx são removidos e todas as chaves deixam de funcionar.', request: () => api('/apis/' + el.dataset.id, { method: 'DELETE', body: JSON.stringify({ confirm: el.dataset.id }) }) }).then(() => setTimeout(() => App.go('apis'), 600)),
  'api-key-new': el => {
    const id = el.dataset.id;
    UI.form({
      title: 'Nova chave de cliente', eyebrow: id, icon: 'key', submitLabel: 'Gerar chave',
      fields: [
        { name: 'client', label: 'Cliente', required: true, minlength: 2, maxlength: 80, placeholder: 'App móvel · Cliente X', wide: true },
        { name: 'scopes', label: 'Âmbitos', required: true, wide: true, value: 'api:read', mono: true, help: 'recurso:read|write|admin|* separados por vírgula. GET exige read, POST/PUT/PATCH write, DELETE admin.', validate: v => String(v).split(',').map(x => x.trim()).filter(Boolean).every(s => SCOPE_RE.test(s)) ? null : 'Formato: recurso:read' },
        { name: 'rate', label: 'Limite por minuto', type: 'number', value: 120, min: 1, max: 100000 },
        { name: 'quota', label: 'Quota total (0 = sem quota)', type: 'number', value: 0, min: 0 },
        { name: 'days', label: 'Validade (dias, 0 = sem validade)', type: 'number', value: 90, min: 0, max: 3650 },
        { name: 'ips', label: 'IPs permitidos', placeholder: '203.0.113.10, 198.51.100.0/24', help: 'Vazio = qualquer IP.' },
      ],
      async onSubmit(v) {
        const r = await post(`/apis/${id}/keys`, { ...v, scopes: v.scopes.split(',').map(x => x.trim()).filter(Boolean), ips: v.ips.split(',').map(x => x.trim()).filter(Boolean) });
        const url = App.ctx?.state?.detail?.url || 'https://…';
        setTimeout(() => UI.form({ title: 'Chave criada', eyebrow: 'Mostrada uma única vez', icon: 'lock', tone: 'ok', submitLabel: 'Já guardei a chave', dismissible: false, intro: H.notice('Copia e entrega a chave ao cliente por um canal seguro. O XDC guarda apenas o hash.', 'warning'), fields: [{ name: 'secret', label: 'Chave secreta', type: 'copy', value: r.secret, wide: true }, { name: 'usage', label: 'Exemplo', type: 'copy', value: `curl -H "Authorization: Bearer ${r.secret}" ${url}`, wide: true }], onSubmit: () => true, onClose: () => App.rerender() }), 50);
      },
    });
  },
  'api-key-revoke': el => operation({ title: 'Revogar chave', danger: true, confirmLabel: 'Revogar', message: `A chave de <strong>${esc(el.dataset.client)}</strong> deixa de funcionar em segundos.`, request: () => api(`/apis/${el.dataset.id}/keys/${el.dataset.key}`, { method: 'DELETE' }), success: 'Chave revogada.' }),
});
