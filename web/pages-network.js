/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:181de687462ee7a7 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* Rede e firewall: postura de segurança, regras (UFW e firewalld), portas expostas, Fail2ban, ligações ativas e interfaces. */

const NET_TABS = [['resumo', 'Resumo', 'shield-check'], ['fw', 'Firewall', 'shield'], ['ports', 'Portas', 'globe'], ['f2b', 'Fail2ban', 'lock'], ['conn', 'Ligações', 'transfer'], ['if', 'Interfaces', 'network'], ['turn', 'Videochamadas', 'users']];
const FW_ACTION = { ALLOW: ['active', 'Permitir'], LIMIT: ['pending', 'Limitar'], DENY: ['failed', 'Negar'], DROP: ['failed', 'Negar'], REJECT: ['failed', 'Rejeitar'] };
const FW_PRESETS = [['', 'Personalizado'], ['80/tcp', 'HTTP (80/tcp)'], ['443/tcp', 'HTTPS (443/tcp)'], ['22/tcp', 'SSH (22/tcp)'], ['3306/tcp', 'MySQL (3306/tcp)'], ['5432/tcp', 'PostgreSQL (5432/tcp)'], ['6379/tcp', 'Redis (6379/tcp)'], ['51820/udp', 'WireGuard (51820/udp)']];
const FW_LEVEL = { critical: ['bad', 'Crítico'], warning: ['warn', 'Recomendado'], info: ['info', 'Opcional'] };
const EXPOSURE = { tunnel: ['ok', 'Só por túnel / rede privada'], public: ['warn', 'Pública'], docker: ['pending', 'Exposta pelo Docker'], local: ['ok', 'Local'] };

Pages.network = {
  title: 'Rede e firewall',
  async render(ctx) {
    const tab = NET_TABS.some(t => t[0] === ctx.id) ? ctx.id : 'resumo';
    const access = tab === 'fw' ? await api('/firewall/services', { force: true }).catch(() => null) : null;
    const turn = tab === 'turn' ? await api('/turn', { force: true }).catch(e => ({ error: e.message })) : null;
    const [sys, fw, ports, recs, f2b, conn] = await Promise.all([
      api('/system'), api('/firewall', { force: true }), api('/ports'),
      api('/firewall/recommendations', { force: true }).catch(() => ({ recommendations: [], score: null })),
      api('/fail2ban', { force: true }).catch(() => ({ installed: false, jails: [] })),
      api('/connections', { force: true }).catch(() => ({ connections: [], total: 0, states: {}, external: 0, top_remotes: [] })),
    ]);
    ctx.state = { tab, sys, fw, ports, recs, f2b, conn, access, turn, showApplied: ctx.state.showApplied || false };
    return Pages.network.html(ctx);
  },
  html(ctx) {
    const { tab, sys, fw, ports, recs, f2b, conn } = ctx.state;
    const openPorts = ports.filter(p => p.open), unknown = ports.some(p => p.open == null), pending = recs.recommendations.filter(r => !r.applied && r.op !== 'info' && !r.optional);
    const banned = f2b.jails.reduce((a, j) => a + j.banned, 0), engine = fw.engine ? fw.engine.toUpperCase().replace('FIREWALLD', 'firewalld') : null;
    const tone = recs.score == null ? 'mute' : recs.score >= 80 ? 'ok' : recs.score >= 50 ? 'warn' : 'bad';
    const actions = fw.engine ? `${H.btn(fw.active ? 'Desativar' : 'Ativar firewall', 'fw-state', 'power', fw.active ? 'danger' : 'primary', `data-on="${fw.active ? 0 : 1}"`)}${H.btn('Nova regra', 'fw-add', 'plus', fw.active ? 'primary' : '')}` : (fw.installable ? H.btn('Instalar firewall', 'fw-install', 'download', 'primary') : '');
    const head = H.head('Rede e firewall', 'Regras e política da firewall, portas expostas, bloqueios automáticos e ligações em curso deste servidor.', actions)
      + `<div class="statusbar panel" role="group" aria-label="Estado da proteção"><div class="sb-item"><small>Proteção</small><strong class="${tone}" data-tween>${recs.score == null ? '—' : recs.score}</strong><span class="sb-meter ${tone}"><i data-w="${recs.score || 0}"></i></span></div>`
      + `<div class="sb-item"><small>Firewall</small><strong>${engine ? (fw.active ? 'Ativa' : 'Inativa') : 'Ausente'}</strong><span class="sb-sub">${engine ? esc(engine) + (fw.zone ? ' · zona ' + esc(fw.zone) : '') : 'sem motor instalado'}</span></div>`
      + `<div class="sb-item"><small>Portas abertas</small><strong data-tween>${unknown ? '—' : openPorts.length}</strong><span class="sb-sub">${unknown ? 'não consegui ler a firewall' : `de ${ports.length} à escuta`}</span></div>`
      + `<div class="sb-item"><small>IPs bloqueados</small><strong data-tween>${banned}</strong><span class="sb-sub">${f2b.installed ? f2b.jails.length + ' jails' : 'Fail2ban ausente'}</span></div>`
      + `<div class="sb-item"><small>Ligações externas</small><strong data-tween>${conn.external}</strong><span class="sb-sub">${conn.total} estabelecidas</span></div></div>`
      + `<div class="tabs" role="tablist">${NET_TABS.map(([id, l, i]) => { const n = { fw: fw.rules.length, ports: ports.length, f2b: banned || null, conn: conn.total || null, resumo: pending.length || null }[id]; return `<a href="#network/${id}" role="tab" class="${id === tab ? 'active' : ''}" aria-selected="${id === tab}">${icon(i)}${l}${n ? `<span class="count">${n}</span>` : ''}</a>`; }).join('')}</div>`;
    return head + `<div id="net-tab">${NetTabs[tab](ctx.state, pending)}</div>`;
  },
  mount(ctx) {
    if (ctx.id === 'recomendado') setTimeout(() => FwRec.open(), 250);
    ctx.every(6000, async () => {
      if (UI.stack.length || App.paused) return;
      try {
        const st = ctx.state;
        [st.sys, st.ports] = await Promise.all([api('/system'), api('/ports', { force: true })]);
        [st.conn, st.f2b] = await Promise.all([api('/connections', { force: true }), api('/fail2ban', { force: true })]);
        if (st.tab === 'fw') st.access = await api('/firewall/services', { force: true });
        if (st.tab === 'turn') st.turn = await api('/turn', { force: true });
        patchInto($('#content'), Pages.network.html(ctx)); UI.mountTables($('#content'));
      } catch { }
    });
  },
};

const ruleBadge = a => badge(FW_ACTION[a]?.[0] || 'mute', FW_ACTION[a]?.[1] || a);

const NetTabs = {
  resumo({ fw, ports, recs, f2b, conn }, pending) {
    const hist = App.history.slice(-120), times = hist.map(p => p.time), rx = hist.map(p => p.network.rx / 1048576), tx = hist.map(p => p.network.tx / 1048576), m = hist.at(-1);
    const risky = ports.filter(p => p.open ?? p.exposure === 'public').sort((a, b) => (DANGEROUS_PORTS[b.port] ? 1 : 0) - (DANGEROUS_PORTS[a.port] ? 1 : 0)).slice(0, 8);
    const todo = recs.recommendations.filter(r => !r.applied && r.op !== 'info').slice(0, 5);
    const states = Object.entries(conn.states || {}).sort((a, b) => b[1] - a[1]);
    const segs = states.slice(0, 4).map(([k, v], i) => ({ v, cls: ['k1', 'k2', 'k3', 'k4'][i], k }));
    return `<div class="row-wrap"><section class="panel grow"><div class="panel-head"><div><h2>Tráfego de rede</h2><p>Entrada e saída do servidor · MB/s</p></div><div class="legend"><span><i></i>Entrada ${m ? fmt.rate(m.network.rx) : '—'}</span><span><i class="k2"></i>Saída ${m ? fmt.rate(m.network.tx) : '—'}</span></div></div><div class="chart-box">${Chart.lines([{ vals: rx, cls: 'k1', area: true, name: 'Entrada' }, { vals: tx, cls: 'k2', dash: true, name: 'Saída' }], { h: 150, cls: 'h-150', label: 'Tráfego de rede', times, axis: true, format: 'rate' })}</div></section>`
      + `<section class="panel side-col pad stack"><h2>Estado das ligações TCP</h2>${segs.length ? `<div class="row">${Chart.donut(segs, 92, 12)}<div class="kv-list grow2">${states.slice(0, 5).map(([k, v]) => `<div><span>${esc(k)}</span><strong data-tween>${fmt.num(v)}</strong></div>`).join('')}</div></div>` : H.empty('Sem dados', 'Sem permissões para listar ligações.', 'transfer')}</section></div>`
      + `<div class="row-wrap"><section class="panel half"><div class="panel-head"><div><h2>${pending.length ? `${pending.length} ${pending.length === 1 ? 'ação recomendada' : 'ações recomendadas'}` : 'Configuração alinhada'}</h2><p>Análise automática das portas, serviços e política deste servidor</p></div><a class="section-link" href="#network/fw">Rever regras ${icon('chevron')}</a></div><div class="panel-body stack">${todo.length ? todo.map(r => `<div class="insight"><span class="tile sm ${FW_LEVEL[r.level][0]}">${icon(r.level === 'critical' ? 'warning' : r.op === 'install' ? 'download' : 'shield')}</span><div><h3>${esc(r.title)}</h3><p>${esc(r.detail)}</p></div></div>`).join('') + `<div class="row">${H.btn('Aplicar recomendações', 'fw-rec-open', 'shield-check', 'primary sm')}</div>` : H.empty('Tudo em ordem', 'A firewall está alinhada com os serviços detetados.', 'check-circle')}</div></section>`
      + `<section class="panel half"><div class="panel-head"><div><h2>Portas abertas</h2><p>As que a firewall deixa abrir de fora deste servidor</p></div><a class="section-link" href="#network/ports">Todas ${icon('chevron')}</a></div><div class="panel-body">${risky.length ? `<div class="exposure-list">${risky.map(p => `<div class="exposure ${DANGEROUS_PORTS[p.port] ? 'danger' : ''}"><strong class="mono">${p.port}<small>/${esc(p.proto.toLowerCase())}</small></strong><span class="truncate">${esc(p.process)}</span>${DANGEROUS_PORTS[p.port] ? badge('bad', DANGEROUS_PORTS[p.port]) : p.access === 'lan' ? badge('info', 'Rede local') : badge('warn', 'Aberta')}</div>`).join('')}</div>` : H.empty('Nenhuma porta aberta', 'De fora não se chega a nenhum serviço.', 'shield-check')}</div></section></div>`
      + `<div class="row-wrap"><section class="panel half"><div class="panel-head"><div><h2>Origens mais ativas</h2><p>Ligações externas estabelecidas agora</p></div><a class="section-link" href="#network/conn">Ver ligações ${icon('chevron')}</a></div><div class="panel-body stack">${conn.top_remotes.length ? conn.top_remotes.map(r => `<div><div class="resource-top"><strong class="mono">${esc(r.ip)}</strong><span>${r.count}</span></div>${H.bar(r.count / Math.max(1, conn.top_remotes[0].count) * 100)}</div>`).join('') : H.empty('Sem ligações externas', 'Não há clientes externos ligados neste momento.', 'transfer')}</div></section>`
      + `<section class="panel half"><div class="panel-head"><div><h2>Bloqueios recentes</h2><p>IPs banidos pelo Fail2ban</p></div><a class="section-link" href="#network/f2b">Gerir ${icon('chevron')}</a></div><div class="panel-body">${f2b.installed ? (f2b.jails.some(j => j.ips.length) ? `<div class="chips">${f2b.jails.flatMap(j => j.ips.map(ip => `<span class="chip mono">${esc(ip)}<span class="n">${esc(j.jail)}</span></span>`)).slice(0, 18).join('')}</div>` : H.empty('Sem IPs bloqueados', 'Nenhum IP está banido neste momento.', 'lock')) : H.empty('Fail2ban não instalado', 'Bloqueia automaticamente IPs com tentativas repetidas de login.', 'lock', H.btn('Instalar Fail2ban', 'install', 'download', 'sm', 'data-name="fail2ban"'))}</div></section></div>`;
  },
  fw({ fw, recs, access }, pending) {
    if (!fw.engine) return `<section class="panel">${H.empty('Sem firewall instalada', fw.installable ? 'Instala uma firewall para filtrar as ligações de entrada. O painel gere UFW (Debian/Ubuntu) e firewalld (Fedora/RHEL).' : 'Este sistema não permite instalar uma firewall a partir do painel.', 'shield', fw.installable ? H.btn('Instalar firewall', 'fw-install', 'download', 'primary') : '')}</section>`;
    const rows = fw.rules.map(r => ({ ...r }));
    return (pending.length ? H.notice(`<strong>${pending.length} ${pending.length === 1 ? 'recomendação pendente' : 'recomendações pendentes'}.</strong> <button class="section-link" data-action="fw-rec-open">Rever e aplicar</button>`, pending.some(r => r.level === 'critical') ? 'danger' : 'warning', 'shield-check') : '')
      + accessPanel(access)
      + `<div class="row-wrap"><section class="panel grow"><div class="panel-head"><div><h2>Regras ${esc(fw.engine === 'ufw' ? 'UFW' : 'firewalld')}</h2><p>${fw.engine === 'ufw' ? 'Validadas antes de aplicar; regras que cortem o SSH são recusadas.' : `Zona <strong>${esc(fw.zone || 'public')}</strong>${fw.zone_info?.interfaces?.length ? ' · ' + esc(fw.zone_info.interfaces.join(', ')) : ''}. As alterações são permanentes e recarregadas de imediato.`}</p></div>${badge(fw.active ? 'active' : 'inactive', fw.active ? 'Ativa' : 'Inativa')}</div>`
      + (rows.length ? UI.table({ id: 'fw', rows, search: rows.length > 8, footer: false, columns: [
        { key: 'n', label: '#', render: r => `<span class="num">${r.n}</span>` },
        { key: 'action', label: 'Ação', render: r => ruleBadge(r.action) },
        { key: 'to', label: 'Porta / destino', render: r => `<strong class="mono">${esc(r.to)}</strong>` },
        { key: 'from', label: 'Origem', render: r => `<span class="mono">${esc(r.from)}</span>` },
        { key: 'comment', label: 'Nota', render: r => `<span class="muted">${esc(r.comment || '')}</span>` },
        { label: '', sort: false, align: 'right', render: r => `<button class="button tiny danger" data-action="fw-del" data-n="${r.n}" data-to="${esc(r.to)}" aria-label="Remover regra ${esc(r.to)}">${icon('trash')}Remover</button>` },
      ] }) : `<div class="panel-body">${H.empty('Sem regras', 'Adiciona regras ou aplica as recomendações.', 'shield', '<a class="button sm primary" data-action="fw-rec-open">Ver recomendações</a>')}</div>`)
      + `</section><section class="panel side-col pad stack"><h2>Política padrão</h2><div class="kv-list">${[['Entradas', badge(['deny', 'reject'].includes(fw.defaults.incoming) ? 'ok' : 'warn', { deny: 'Negar', reject: 'Rejeitar', allow: 'Permitir' }[fw.defaults.incoming] || fw.defaults.incoming || '—')], ['Saídas', esc({ allow: 'Permitir', deny: 'Negar' }[fw.defaults.outgoing] || fw.defaults.outgoing || '—')], fw.engine === 'ufw' ? ['Encaminhadas', esc(fw.defaults.routed || '—')] : null, fw.engine === 'ufw' ? ['Registo', esc(fw.logging || '—')] : ['Zona', esc(fw.zone || '—')], ['Porta SSH', `<code>${fw.ssh_port}</code>`]].filter(Boolean).map(([k, v]) => `<div><span>${k}</span><strong>${v}</strong></div>`).join('')}</div><div class="row wrap">${H.btn('Negar entradas', 'fw-default', 'shield', 'sm', 'data-v="deny"')}${H.btn('Permitir entradas', 'fw-default', '', 'sm danger', 'data-v="allow"')}</div>${H.notice('A regra SSH é garantida antes de qualquer mudança de política ou ativação.', '', 'lock')}</section></div>`;
  },
  ports({ ports }) {
    // três situações: aberta de fora, à escuta mas fechada pela firewall, e só deste servidor
    const kind = p => (p.open ?? p.exposure === 'public') ? 'open' : p.exposure === 'public' ? 'closed' : 'local', n = k => ports.filter(p => kind(p) === k).length;
    const STATE = { open: ['warn', 'Aberta'], closed: ['ok', 'Fechada pela firewall'], local: ['mute', 'Só neste servidor'] };
    return `<div class="chips"><span class="chip">${ports.length}<span class="n">à escuta</span></span><span class="chip ${n('open') ? 'warn' : ''}">${n('open')}<span class="n">abertas</span></span><span class="chip">${n('closed')}<span class="n">fechadas pela firewall</span></span><span class="chip">${n('local')}<span class="n">só neste servidor</span></span></div>`
      + `<section class="panel">${UI.table({ id: 'ports', rows: ports, searchPlaceholder: 'Pesquisar porta ou processo…', filters: { get: kind, options: [{ value: 'open', label: 'Abertas' }, { value: 'closed', label: 'Fechadas' }, { value: 'local', label: 'Locais' }] }, columns: [
        { key: 'port', label: 'Porta', render: p => `<strong class="mono">${p.port}</strong>` },
        { key: 'proto', label: 'Protocolo' },
        { key: 'process', label: 'Processo', render: (p, q) => `<strong>${highlight(p.process, q)}</strong>${DANGEROUS_PORTS[p.port] ? ` <small class="muted">${esc(DANGEROUS_PORTS[p.port])}</small>` : ''}` },
        { key: 'address', label: 'Endereço', render: p => `<span class="mono">${esc(p.address)}</span>` },
        { key: 'exposure', label: 'Exposição', render: p => { const k = kind(p); return k === 'open' && p.exposure === 'docker' ? badge('warn', 'Aberta pelo Docker') : k === 'open' && p.access === 'lan' ? badge('info', 'Rede local') : k === 'local' && p.exposure === 'tunnel' ? badge(EXPOSURE.tunnel[0], EXPOSURE.tunnel[1]) : badge(STATE[k][0], STATE[k][1]); } },
        { label: '', sort: false, align: 'right', render: p => kind(p) === 'open' && p.exposure === 'public' ? `<button class="button tiny" data-action="fw-add" data-port="${p.port}/${p.proto.toLowerCase()}" data-act="deny">${icon('shield')}Bloquear</button>` : '' },
      ] })}</section>`;
  },
  f2b({ f2b }) {
    if (!f2b.installed) return `<section class="panel">${H.empty('Fail2ban não instalado', 'O Fail2ban lê os registos do SSH e do Nginx e bloqueia automaticamente os IPs com tentativas repetidas de login.', 'lock', H.btn('Instalar Fail2ban', 'install', 'download', 'primary', 'data-name="fail2ban"'))}</section>`;
    return `<div class="row"><p class="muted grow2">Os bloqueios são temporários e aplicados pela firewall. Desbloquear um IP é imediato.</p>${H.btn('Bloquear um IP', 'f2b-ban', 'plus', 'primary')}</div>`
      + (f2b.jails.length ? `<div class="g-auto-l">${f2b.jails.map(j => `<section class="panel"><div class="panel-head"><div class="row">${H.tile('lock', j.banned ? 'warn' : 'ok', 'sm')}<div><h2 class="mono">${esc(j.jail)}</h2><p>${j.failed} falhas recentes · ${j.total} bloqueios no total</p></div></div>${badge(j.banned ? 'warn' : 'ok', `${j.banned} ${j.banned === 1 ? 'bloqueado' : 'bloqueados'}`)}</div><div class="panel-body">${j.ips.length ? `<div class="ban-list">${j.ips.map(ip => `<div class="ban"><span class="mono">${esc(ip)}</span><button class="button tiny" data-action="f2b-unban" data-jail="${esc(j.jail)}" data-ip="${esc(ip)}" aria-label="Desbloquear ${esc(ip)}">Desbloquear</button></div>`).join('')}</div>` : '<p class="muted">Nenhum IP bloqueado.</p>'}</div></section>`).join('')}</div>` : `<section class="panel">${H.empty('Sem jails ativas', 'Ativa jails como sshd ou nginx-http-auth na configuração do Fail2ban.', 'lock')}</section>`);
  },
  conn({ conn }) {
    return `<div class="chips"><span class="chip">${conn.total}<span class="n">estabelecidas</span></span><span class="chip">${conn.external}<span class="n">externas</span></span><span class="chip">${conn.total - conn.external}<span class="n">internas</span></span></div>`
      + `<section class="panel">${UI.table({ id: 'conns', rows: conn.connections, searchPlaceholder: 'Pesquisar IP, porta ou processo…', filters: { get: c => c.external ? 'ext' : 'int', options: [{ value: 'ext', label: 'Externas' }, { value: 'int', label: 'Internas' }] }, columns: [
        { key: 'remote', label: 'Origem', render: (c, q) => `<strong class="mono">${highlight(c.remote, q)}</strong><small class="muted">:${c.remote_port}</small>` },
        { key: 'local', label: 'Local', render: c => `<span class="mono">${esc(c.local)}</span>` },
        { key: 'process', label: 'Processo', render: (c, q) => highlight(c.process, q) },
        { key: 'external', label: 'Tipo', render: c => badge(c.external ? 'warn' : 'mute', c.external ? 'Externa' : 'Interna') },
        { label: '', sort: false, align: 'right', render: c => c.external ? `<button class="button tiny" data-action="f2b-ban" data-ip="${esc(c.remote)}">${icon('lock')}Bloquear</button>` : '' },
      ], empty: H.empty('Sem ligações', 'Não há ligações TCP estabelecidas neste momento.', 'transfer') })}</section>`;
  },
  if: ({ sys }) => ServerTabs.rede(sys),
};
const DANGEROUS_PORTS = { 3306: 'MySQL/MariaDB', 5432: 'PostgreSQL', 6379: 'Redis', 27017: 'MongoDB', 9200: 'Elasticsearch', 11211: 'Memcached', 2375: 'Docker API sem TLS', 5984: 'CouchDB', 15672: 'RabbitMQ' };

const ACCESS = { all: ['warn', 'Qualquer pessoa'], open: ['warn', 'Aberta (firewall desligada)'], lan: ['ok', 'Só a rede local'], some: ['info', 'Endereços escolhidos'], none: ['ok', 'Fechada'], local: ['mute', 'Só o próprio servidor'], docker: ['pending', 'Aberta pelo Docker'] };
function accessPanel(data) {
  if (!data || !data.services.length) return '';
  const outside = data.services.filter(s => s.access !== 'local'), inside = data.services.length - outside.length;
  const control = s => {
    if (s.locked) return `<small class="muted">${icon('lock')} Protegida</small>`;
    if (s.access === 'docker') return `<a class="button tiny" href="#containers">${icon('box')}Ver container</a>`;
    if (s.access === 'local') return '<small class="muted">Escuta só em 127.0.0.1</small>';
    return `<button class="button tiny" data-action="fw-access" data-port="${s.port}" data-proto="${s.proto}" data-name="${esc(s.name)}" data-now="${s.access}">${icon('settings')}Alterar acesso</button>`;
  };
  return `<section class="panel"><div class="panel-head"><div><h2>Quem pode aceder a cada serviço</h2><p>Cada porta em uso e quem lhe chega.${data.networks.length ? ` Rede local: <code>${esc(data.networks.join(', '))}</code>.` : ''}${inside ? ` ${inside} serviço(s) só respondem dentro do servidor.` : ''}</p></div><span class="count">${outside.length}</span></div>`
    + (outside.length ? UI.table({ id: 'fw-access', rows: outside, search: outside.length > 8, footer: false, columns: [
      { key: 'name', label: 'Serviço', render: s => `<span class="table-name">${H.tile(s.container ? 'box' : 'globe', ACCESS[s.access][0] === 'warn' ? 'warn' : 'info', 'sm')}<span><strong translate="no">${esc(s.name)}</strong><small translate="no">${esc(s.process)}</small></span></span>` },
      { key: 'port', label: 'Porta', render: s => `<strong class="mono">${s.port}</strong><small>/${esc(s.proto)}</small>` },
      { key: 'access', label: 'Acesso', render: s => badge(ACCESS[s.access][0], ACCESS[s.access][1]) },
      { label: '', sort: false, align: 'right', render: control },
    ] }) : `<div class="panel-body">${H.empty('Nada acessível de fora', 'Todos os serviços respondem apenas dentro do servidor.', 'shield-check')}</div>`)
    + (data.services.some(s => s.access === 'docker') ? `<div class="panel-body">${H.notice('As portas abertas pelo Docker passam por cima da firewall. Para as fechar, publica-as no Compose como <code>127.0.0.1:PORTA:PORTA</code> e expõe a aplicação através do proxy (Domínios → Encaminhar domínio).', 'warning')}</div>` : '')
    + '</section>';
}

const FwRec = {
  row(r) {
    const tone = FW_LEVEL[r.level][0], locked = r.applied || r.op === 'info';
    return `<label class="rec ${r.applied ? 'applied' : ''}"><input type="checkbox" data-rec="${esc(r.id)}" ${locked ? 'disabled' : ''} ${!locked && r.level === 'critical' ? 'checked' : ''}><span class="tile sm ${r.applied ? 'ok' : tone}">${icon(r.applied ? 'check' : r.level === 'critical' ? 'warning' : r.op === 'install' ? 'download' : 'shield')}</span><div class="grow2"><strong>${esc(r.title)}</strong><small>${esc(r.detail)}</small>${r.rule && r.op !== 'remove' ? `<code class="rule">${esc(r.rule.action)} ${esc(r.rule.source)} → ${esc(r.rule.port)}</code>` : r.op === 'remove' ? `<code class="rule">remover permitir ${esc(r.rule.port)}</code>` : ''}${r.link ? `<a class="section-link" href="${esc(r.link)}" data-close>Abrir Ajustes</a>` : ''}${r.op === 'info' && !r.link ? '<small class="faint">Correção manual: não é aplicada automaticamente.</small>' : ''}</div>${r.applied ? badge('ok', 'Aplicada') : badge(tone, FW_LEVEL[r.level][1])}</label>`;
  },
  open() {
    const st = App.ctx.state, r0 = st.recs, items = r0.recommendations, cats = [...new Set(items.map(r => r.category || 'Outras'))];
    const pending = items.filter(r => !r.applied && r.op !== 'info' && !r.optional), tone = r0.score >= 80 ? 'ok' : r0.score >= 55 ? 'warn' : 'bad';
    const head = `<div class="posture"><div class="grade ${tone}" title="Pontuação ${r0.score}/100">${esc(r0.grade || '—')}</div><div class="posture-list">${(r0.posture || []).map(p => `<div class="posture-item ${p.state}"><i></i><span>${esc(p.label)}<small>${esc(p.detail)}</small></span></div>`).join('')}</div></div>`;
    const body = items.length ? `${head}<p class="muted">Analisa portas à escuta, regras existentes, SSH (porta ${st.recs.ssh_port}), painel, Fail2ban, Docker e o kernel. O SSH é sempre permitido antes de ativar a política de bloqueio${r0.your_ip ? ` · o teu IP: <code>${esc(r0.your_ip)}</code>` : ''}.</p>`
      + `<div class="rec-quick"><button class="button sm" data-action="fw-rec-select" data-mode="critical">Só críticas</button><button class="button sm" data-action="fw-rec-select" data-mode="all">Todas as automáticas</button><button class="button sm" data-action="fw-rec-select" data-mode="none">Limpar</button></div>`
      + cats.map(c => `<div class="rec-cat">${esc(c)}</div><div class="stack">${items.filter(r => (r.category || 'Outras') === c).map(r => FwRec.row(r)).join('')}</div>`).join('')
      : H.empty('Sem recomendações', 'A configuração da firewall está alinhada com os serviços deste servidor.', 'shield-check');
    const h = UI.dialog({ title: 'Configuração recomendada', icon: 'shield-check', size: 'lg', body });
    h.setFooter(`<button class="button" data-close>Fechar</button>${pending.length ? `<button class="button primary" data-action="fw-rec-apply">Aplicar selecionadas</button>` : ''}`);
  },
};
Object.assign(ACTIONS, {
  'fw-access': el => {
    const { port, proto, name, now } = el.dataset, data = App.ctx.state.access;
    UI.form({
      title: 'Acesso a ' + name, eyebrow: `${port}/${proto}`, icon: 'shield', submitLabel: 'Aplicar',
      values: { access: ['lan', 'none'].includes(now) ? now : 'all' },
      fields: [{ name: 'access', label: 'Quem pode aceder', type: 'choice', wide: true, options: [
        { value: 'all', label: 'Qualquer pessoa', description: 'Internet e rede local' },
        { value: 'lan', label: 'Só a rede local', description: data.networks.join(', ') || 'rede de casa ou do escritório' },
        { value: 'me', label: 'Só o meu endereço', description: data.your_ip },
        { value: 'none', label: 'Ninguém de fora', description: 'Só o próprio servidor' },
      ] }],
      intro: data.active ? '' : H.notice('A firewall está desligada: a regra fica guardada e passa a valer quando a ativares.', 'warning'),
      async onSubmit(v) { const r = await post('/firewall/access', { port: Number(port), proto, access: v.access }); Jobs.track(r.job_id, 'Acesso à porta ' + port); UI.toast('Alteração enviada.', { type: 'success' }); App.refreshSoon(); },
    });
  },
  'fw-rec-open': () => FwRec.open(),
  'fw-install': () => { const pkg = App.ctx.state.fw.installable && /fedora|rhel|rocky|alma|centos/i.test(App.ctx.state.sys.host.os) ? 'firewalld' : 'ufw'; operation({ title: 'Instalar ' + pkg, icon: 'download', message: `O gestor de pacotes instala a firewall ${pkg}. Fica inativa até a ativares, e o SSH é garantido primeiro.`, confirmLabel: 'Instalar', request: () => post('/packages/' + pkg) }); },
  'fw-add': el => {
    const st = App.ctx.state.fw || {};
    return UI.form({
      title: 'Nova regra de firewall', eyebrow: st.engine === 'firewalld' ? 'firewalld' : 'UFW', icon: 'shield', submitLabel: 'Adicionar regra',
      intro: H.notice('Regras que neguem a porta SSH são recusadas para não perderes o acesso.', 'warning'),
      values: { port: el.dataset.port || '', action: el.dataset.act || 'allow' },
      fields: [
        { name: 'preset', label: 'Atalho', type: 'select', wide: true, options: FW_PRESETS.map(([value, label]) => ({ value, label })) },
        { name: 'action', label: 'Ação', type: 'choice', wide: true, value: el.dataset.act || 'allow', options: [{ value: 'allow', label: 'Permitir' }, { value: 'limit', label: 'Limitar', description: 'Bloqueia após 6 ligações em 30 s' }, { value: 'deny', label: 'Negar', description: 'Descarta em silêncio' }, { value: 'reject', label: 'Rejeitar', description: 'Responde a recusar' }] },
        { name: 'port', label: 'Porta / protocolo', required: true, placeholder: '8443/tcp', pattern: '[0-9]{1,5}(:[0-9]{1,5})?/(tcp|udp)', patternMessage: 'Formato 8443/tcp ou 6000:6010/udp.', mono: true },
        { name: 'source', label: 'Origem', value: 'any', placeholder: 'any ou 203.0.113.0/24', mono: true, help: 'IP ou rede autorizada; "any" para todos.' },
        { name: 'comment', label: 'Comentário', maxlength: 60, wide: true },
      ],
      onChange(d, h) { if (d.preset) { const p = $('[name=port]', h.el); if (p && p.value !== d.preset) p.value = d.preset; } },
      async onSubmit(v) { const r = await post('/firewall/rules', { action: v.action, port: v.port, source: v.source || 'any', comment: v.comment || '' }); if (r.job_id) Jobs.track(r.job_id, 'Regra de firewall'); UI.toast('Regra enviada para aplicação.', { type: 'success' }); App.refreshSoon(); },
    });
  },
  'fw-del': el => operation({ title: 'Remover regra ' + el.dataset.n, danger: true, confirmLabel: 'Remover', icon: 'shield', message: `A regra <code>${esc(el.dataset.to || '')}</code> deixa de ser aplicada imediatamente.`, request: () => api('/firewall/rules/' + el.dataset.n, { method: 'DELETE' }), success: 'Regra removida.' }),
  'fw-state': el => operation({ title: el.dataset.on === '1' ? 'Ativar firewall' : 'Desativar firewall', danger: el.dataset.on !== '1', icon: 'power', confirmLabel: el.dataset.on === '1' ? 'Ativar' : 'Desativar', message: el.dataset.on === '1' ? 'A regra SSH é garantida antes de ativar.' : 'O servidor fica sem filtragem de entradas.', typeToConfirm: el.dataset.on === '1' ? undefined : 'desativar', request: () => post('/firewall/state', { enabled: el.dataset.on === '1' }) }),
  'fw-default': el => operation({ title: el.dataset.v === 'allow' ? 'Permitir todas as entradas' : 'Negar entradas por omissão', danger: el.dataset.v === 'allow', icon: 'shield', confirmLabel: 'Aplicar', message: el.dataset.v === 'allow' ? 'Tudo o que não tiver regra fica acessível da Internet.' : 'Só as portas com regra explícita ficam acessíveis. A regra SSH é garantida antes.', request: () => post('/firewall/default', { incoming: el.dataset.v }) }),
  'fw-rec-select': el => $$('[data-rec]:not(:disabled)').forEach(c => { const r = App.ctx.state.recs.recommendations.find(x => x.id === c.dataset.rec); c.checked = el.dataset.mode === 'all' ? !r?.optional : el.dataset.mode === 'none' ? false : r?.level === 'critical'; }),
  'fw-rec-apply': () => {
    const ids = $$('[data-rec]:checked:not(:disabled)').map(c => c.dataset.rec);
    if (!ids.length) { UI.toast('Seleciona pelo menos uma recomendação.', { type: 'warning' }); return; }
    const recs = App.ctx.state.recs.recommendations.filter(r => ids.includes(r.id));
    UI.closeAll();
    operation({ title: 'Aplicar recomendações da firewall', icon: 'shield-check', confirmLabel: `Aplicar ${ids.length}`, message: 'As alterações são aplicadas por esta ordem: instalações, SSH, regras, política padrão e ativação.', details: recs.map(r => esc(r.title)), request: () => post('/firewall/apply', { ids }) });
  },
  'f2b-unban': el => operation({ title: 'Desbloquear ' + el.dataset.ip, icon: 'lock', confirmLabel: 'Desbloquear', message: `O IP <code>${esc(el.dataset.ip)}</code> deixa de estar bloqueado na jail <strong>${esc(el.dataset.jail)}</strong>.`, request: () => post('/fail2ban/unban', { jail: el.dataset.jail, ip: el.dataset.ip }), success: 'IP desbloqueado.' }),
  'f2b-ban': async el => {
    const f2b = App.ctx.state.f2b.installed ? App.ctx.state.f2b : await api('/fail2ban', { force: true });
    if (!f2b.installed || !f2b.jails.length) { UI.toast('Instala o Fail2ban e ativa pelo menos uma jail.', { type: 'warning' }); return; }
    return UI.form({
      title: 'Bloquear um IP', icon: 'lock', submitLabel: 'Bloquear', intro: H.notice('O bloqueio aplica-se à jail escolhida. O teu próprio IP e endereços locais são recusados.', 'warning'),
      values: { ip: el.dataset.ip || '', jail: f2b.jails[0].jail },
      fields: [{ name: 'jail', label: 'Jail', type: 'select', wide: true, options: f2b.jails.map(j => ({ value: j.jail, label: j.jail })) }, { name: 'ip', label: 'Endereço IP', required: true, mono: true, placeholder: '203.0.113.7', wide: true }],
      async onSubmit(v) { const r = await post('/fail2ban/ban', { jail: v.jail, ip: v.ip.trim() }); if (r.job_id) Jobs.track(r.job_id, 'Bloquear IP'); UI.toast('Bloqueio enviado.', { type: 'success' }); App.refreshSoon(); },
    });
  },
});
