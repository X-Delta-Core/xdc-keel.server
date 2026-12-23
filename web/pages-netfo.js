/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:01aa6e80d99b5f11 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* Servidor → Ligações: cabo, Wi-Fi, pen 4G/5G e telemóvel com troca automática (server/netfailover.py e server/modem.py). */

SERVER_TABS.push(['ligacoes', 'Ligações']);
ServerLoad.ligacoes = async () => {
  const d = await api('/netfo/state', { force: true });
  if (d.pending && d.pending.seconds <= 50) post('/netfo/confirm', {}).catch(() => {});   // o painel respondeu depois da alteração: confirma a reversão automática
  return d;
};

const NetFo = {
  KIND: {
    ethernet: { ico: 'network', tone: 'blue', name: 'Cabo', absent: 'Nenhuma placa de rede com cabo.' },
    wifi: { ico: 'wifi', tone: 'indigo', name: 'Wi-Fi', absent: 'Este servidor não tem Wi-Fi.' },
    modem: { ico: 'signal', tone: 'green', name: 'Pen 4G/5G', absent: 'Nenhuma pen encaixada.' },
    phone: { ico: 'phone', tone: 'orange', name: 'Telemóvel', absent: 'Liga-o por USB e ativa a partilha de internet.' },
  },
  SPEED: { rapida: { interval: 3, fails: 2, recover: 10 }, equilibrada: { interval: 5, fails: 3, recover: 6 }, calma: { interval: 10, fails: 4, recover: 12 } },
  speedOf: c => Object.keys(NetFo.SPEED).find(k => Object.entries(NetFo.SPEED[k]).every(([f, v]) => c[f] === v)) || '',
  seconds: c => c.fails * (c.interval + 4),
  up: i => i.state.startsWith('connected') || !!i.ip,
  /* uma ligação já retirada (pen, telemóvel) deixa de estar na lista: o nome sai do tipo de placa */
  labelOf(d, name) { return d.interfaces.find(i => i.name === name)?.label || (/^ww/.test(name) ? 'Pen 4G/5G' : /^(usb|bnep)/.test(name) ? 'Telemóvel' : /^wl/.test(name) ? 'Wi-Fi' : /^e(n|th)/.test(name) ? 'Cabo' : name); },
  state: () => App.ctx?.state?.extra,

  /** Pede a palavra-passe e envia; se a ação puder cortar o acesso, mostra o aviso e reenvia com `ack`. */
  ask({ title, icon: ic = 'network', intro, fields = [], values = {}, path, submitLabel = 'Aplicar', done = 'Alteração aplicada.', body = v => v }) {
    UI.form({
      title, icon: ic, submitLabel, intro, values,
      fields: [...fields, { name: 'password', label: 'Confirma a tua palavra-passe', type: 'password', required: true, wide: true, autocomplete: 'current-password' }, { name: 'otp', label: 'Código 2FA (se tiveres ativo)', wide: true, mono: true, placeholder: '123456' }],
      async onSubmit(v) {
        const payload = { ...body(v), password: v.password, otp: v.otp || '' };
        let r = await post(path, payload);
        if (r?.needs_ack) {
          r = await UI.confirm({ title: 'Podes perder o acesso', message: r.message, icon: 'warning', confirmLabel: 'Continuar mesmo assim', action: () => post(path, { ...payload, ack: true }) });
          if (!r) return false;          // desistiu: fica tudo como estava
        }
        UI.toast(r?.message || done, { type: r?.connected === false ? 'warning' : 'success' });
        App.rerender?.();
      },
    });
  },
  save(values, title, intro, ico = 'settings') { NetFo.ask({ title, icon: ico, intro, path: '/netfo/config', submitLabel: 'Guardar', done: 'Definições guardadas.', body: () => values }); },

  async wifi() {
    const wait = UI.toast('À procura de redes Wi-Fi…', { type: 'info', duration: 6000 });
    const w = await api('/netfo/wifi', { force: true }).catch(() => ({ networks: [], saved: [] }));
    wait?.close?.();
    UI.form({
      title: 'Ligar a uma rede Wi-Fi', icon: 'wifi', submitLabel: 'Seguinte',
      intro: w.networks.length ? '' : H.notice('Não foram encontradas redes. Podes escrever o nome de uma rede escondida.', 'warning'),
      values: { ssid: w.networks[0]?.ssid || '*' },
      fields: [
        { name: 'ssid', label: 'Rede', type: 'choice', wide: true, options: [...w.networks.map(n => ({ value: n.ssid, label: n.ssid, description: `${n.signal}% · ${n.security}${n.in_use ? ' · ligada' : ''}` })), { value: '*', label: 'Outra rede…', description: 'Rede escondida' }] },
        { name: 'other', label: 'Nome da rede', wide: true, required: true, maxlength: 64, showIf: v => v.ssid === '*' },
      ],
      async onSubmit(v) {
        const hidden = v.ssid === '*', ssid = hidden ? v.other : v.ssid, net = w.networks.find(n => n.ssid === ssid);
        setTimeout(() => NetFo.ask({ title: `Ligar a «${ssid}»`, icon: 'wifi', submitLabel: 'Ligar', path: '/netfo/wifi/connect', done: 'Rede ligada.',
          intro: H.notice('A palavra-passe do Wi-Fi não fica nos registos nem na auditoria. A rede fica guardada para voltar a ligar sozinha.', 'info'),
          fields: net?.security === 'Aberta' ? [] : [{ name: 'psk', label: 'Palavra-passe do Wi-Fi', type: 'password', required: !hidden, wide: true, autocomplete: 'off' }],
          body: x => ({ ssid, psk: x.psk || '', hidden }) }), 50);
      },
    });
  },

  /** Ordem de prioridade, com setas (funciona com rato, teclado e toque). */
  order(d) {
    let draft = [...d.config.order];
    const list = () => draft.map((k, i) => `<li class="nf-order-row"><span class="nf-rank">${i + 1}</span><span class="set-ico ${NetFo.KIND[k].tone}">${icon(NetFo.KIND[k].ico)}</span><strong>${NetFo.KIND[k].name}</strong><span class="spacer"></span>`
      + `<button type="button" class="icon-button" data-move="${k}" data-by="-1" ${i ? '' : 'disabled'} aria-label="Subir ${NetFo.KIND[k].name}">${icon('arrow-up')}</button><button type="button" class="icon-button" data-move="${k}" data-by="1" ${i < draft.length - 1 ? '' : 'disabled'} aria-label="Descer ${NetFo.KIND[k].name}">${icon('arrow-down')}</button></li>`).join('');
    const h = UI.dialog({
      title: 'Ordem das ligações', icon: 'list', size: 'sm', description: 'O servidor usa a primeira que tiver internet.',
      body: `<ol class="nf-order">${list()}</ol>`,
      footer: '<button type="button" class="button" data-close>Cancelar</button><button type="button" class="button primary" data-next>Seguinte</button>',
    });
    h.el.addEventListener('click', e => {
      const b = e.target.closest('[data-move]');
      if (b) {
        const from = draft.indexOf(b.dataset.move), to = from + Number(b.dataset.by), key = b.dataset.move, by = b.dataset.by;
        draft.splice(to, 0, draft.splice(from, 1)[0]);
        $('.nf-order', h.el).innerHTML = list();
        const again = $(`[data-move="${key}"][data-by="${by}"]`, h.el);
        (again.disabled ? $(`[data-move="${key}"]:not(:disabled)`, h.el) : again)?.focus();
      }
      if (e.target.closest('[data-next]')) { h.close(); setTimeout(() => NetFo.save({ order: draft }, 'Guardar a ordem', `<p class="muted">${draft.map(k => esc(NetFo.KIND[k].name)).join(' › ')}</p>`, 'list'), 60); }
    });
  },

  advanced(c) {
    NetFo.ask({
      title: 'Opções avançadas', icon: 'settings', path: '/netfo/config', submitLabel: 'Guardar', done: 'Definições guardadas.',
      values: { ...c, targets: c.targets.join(', ') },
      fields: [
        { type: 'section', label: 'Quando trocar' },
        { name: 'interval', label: 'Testar a cada', type: 'number', min: 3, max: 120, suffix: 's', required: true },
        { name: 'fails', label: 'Falhas seguidas até trocar', type: 'number', min: 1, max: 20, required: true },
        { name: 'recover', label: 'Testes certos até voltar à principal', type: 'number', min: 1, max: 60, required: true },
        { name: 'max_ms', label: 'Trocar também se estiver muito lenta', type: 'number', min: 0, max: 5000, suffix: 'ms', required: true, help: 'Tempo de resposta acima deste valor conta como falha. 0 = não usar.' },
        { type: 'section', label: 'Testes' },
        { name: 'backup_probe', label: 'Testar as reservas a cada', type: 'number', min: 30, max: 3600, suffix: 's', required: true, help: 'De minuto a minuto gasta menos de 10 MB por mês.' },
        { name: 'targets', label: 'Endereços a testar', placeholder: '1.1.1.1, 8.8.8.8, 9.9.9.9', help: 'Até três IPs. Vazio usa os habituais.', mono: true },
      ],
      body: v => ({ interval: v.interval, fails: v.fails, recover: v.recover, max_ms: v.max_ms, backup_probe: v.backup_probe, targets: (v.targets || '').split(/[\s,;]+/).filter(Boolean) }),
    });
  },

  limits(c) {
    NetFo.ask({
      title: 'Limite de dados móveis', icon: 'gauge', path: '/netfo/config', submitLabel: 'Guardar', done: 'Limite guardado.',
      values: { gb: c.limit_mb ? c.limit_mb / 1024 : 0, limit_day: c.limit_day, limit_action: c.limit_action },
      fields: [
        { name: 'gb', label: 'Limite por mês', type: 'number', min: 0, max: 9000, suffix: 'GB', required: true, help: '0 = sem limite. Avisa aos 80% e no fim.' },
        { name: 'limit_day', label: 'O mês começa no dia', type: 'number', min: 1, max: 28, required: true, help: 'O dia em que a operadora renova os dados.' },
        { name: 'limit_action', label: 'Quando chegar ao limite', type: 'choice', wide: true, options: [{ value: 'warn', label: 'Só avisar', description: 'O servidor continua com internet.' }, { value: 'stop', label: 'Deixar de usar', description: 'Sem outra ligação, o servidor fica sem internet.' }] },
      ],
      body: v => ({ limit_mb: Math.round((v.gb || 0) * 1024), limit_day: v.limit_day, limit_action: v.limit_action }),
    });
  },

  options(d, name) {
    const i = d.interfaces.find(x => x.name === name); if (!i) return;
    const mine = d.config.ifaces[name] || {};
    NetFo.ask({
      title: i.label, icon: NetFo.KIND[i.kind].ico, path: '/netfo/config', submitLabel: 'Guardar', done: 'Definições guardadas.',
      intro: H.kv([['Placa', `<span class="mono">${esc(i.name)}</span>`], ['Endereço', `<span class="mono">${esc(i.ip || '—')}</span>`], ['Router', `<span class="mono">${esc(i.gateway || '—')}</span>`],
        i.ssid && ['Rede', `${esc(i.ssid)}${i.signal != null ? ` · ${i.signal}%` : ''}`], ['Tráfego desde o arranque', `↓ ${fmt.bytes(i.rx)} · ↑ ${fmt.bytes(i.tx)}`]]),
      values: { label: mine.label || '', role: mine.role || 'auto', kind: mine.kind || '' },
      fields: [
        { name: 'label', label: 'Nome', placeholder: NetFo.KIND[i.kind].name, maxlength: 40 },
        { name: 'kind', label: 'Tipo de ligação', type: 'select', options: [{ value: '', label: `Automático (${NetFo.KIND[i.found].name})` }, ...Object.entries(NetFo.KIND).map(([value, k]) => ({ value, label: k.name }))] },
        { name: 'role', label: 'Quando usar', type: 'choice', wide: true, options: [{ value: 'auto', label: 'Pela ordem', description: 'Segue a ordem das ligações.' }, { value: 'backup', label: 'Só em último caso', description: 'Depois de todas as outras.' }, { value: 'off', label: 'Fora das trocas', description: 'O Keel nunca muda para ela.' }] },
      ],
      body: v => ({ ifaces: { ...d.config.ifaces, [name]: { label: v.label || '', role: v.role, kind: v.kind } } }),
    });
  },

  use(d, name) {
    NetFo.ask({
      title: `Usar «${NetFo.labelOf(d, name)}»`, icon: 'check', path: '/netfo/use', submitLabel: 'Usar agora', done: 'Ligação mudada.',
      intro: H.notice('Se esta ligação falhar, o servidor passa sozinho à seguinte.', 'info'), values: { minutes: '60' },
      fields: [{ name: 'minutes', label: 'Durante', type: 'select', wide: true, options: [['30', '30 minutos'], ['60', '1 hora'], ['240', '4 horas'], ['1440', '1 dia'], ['0', 'Até eu mudar']].map(([value, label]) => ({ value, label })) }],
      body: v => ({ name, minutes: Number(v.minutes) }),
    });
  },

  modem(m) {
    const same = m.apns.findIndex(a => a.apn === m.apn && a.username === m.username), known = m.modems[0]?.modes;
    const modes = [['auto', 'Automático (a melhor rede)'], ['4g5g', 'Só 4G e 5G'], ['5g', 'Só 5G'], ['4g', 'Só 4G']].filter(([v]) => !known || known.includes(v));
    NetFo.ask({
      title: 'Dados móveis', icon: 'signal', path: '/netfo/modem', submitLabel: 'Guardar e ligar',
      intro: H.notice('Serve para pens que precisam de APN. As que têm página própria (por exemplo, Huawei HiLink) ligam-se sozinhas.', 'info'),
      values: { op: same >= 0 ? String(same) : m.apn ? 'x' : '0', apn: m.apn, username: m.username, roaming: m.roaming, mode: modes.some(([v]) => v === m.mode) ? m.mode : 'auto' },
      fields: [
        { name: 'op', label: 'Operadora', type: 'select', options: [...m.apns.map((a, i) => ({ value: String(i), label: `${a.name} · ${a.country}` })), { value: 'x', label: 'Outra operadora' }] },
        { name: 'mode', label: 'Rede preferida', type: 'select', options: modes.map(([value, label]) => ({ value, label })) },
        { name: 'apn', label: 'APN', required: true, mono: true, placeholder: 'internet', maxlength: 100, pattern: '[A-Za-z0-9._\\-]+', patternMessage: 'Só letras, números, pontos e traços.', showIf: v => v.op === 'x' },
        { name: 'username', label: 'Utilizador do APN', mono: true, maxlength: 100, showIf: v => v.op === 'x' },
        { name: 'apn_password', label: 'Palavra-passe do APN', type: 'password', maxlength: 100, placeholder: m.has_password ? 'Guardada' : '', showIf: v => v.op === 'x' },
        { name: 'pin', label: 'PIN do SIM', type: 'password', maxlength: 8, pattern: '\\d{4,8}', patternMessage: 'Entre 4 e 8 algarismos.', placeholder: m.has_pin ? 'Guardado' : 'Só se o cartão pedir', help: 'À terceira tentativa errada o SIM bloqueia.' },
        { name: 'roaming', label: 'Permitir roaming', type: 'switch', wide: true, help: 'Usar dados fora do país pode ter custos altos.' },
      ],
      body: v => { const a = m.apns[Number(v.op)], own = v.op === 'x'; return { apn: own ? v.apn : a.apn, username: own ? v.username || '' : a.username, apn_password: own ? v.apn_password || '' : a.password, pin: v.pin || '', roaming: v.roaming, mode: v.mode }; },
    });
  },

  /** Últimos testes: uma barra por teste, mais alta quando a resposta demora mais; vermelha quando falhou. */
  trail(rows = []) {
    if (rows.length < 6) return '';
    const ok = rows.filter(v => v == null || v >= 0), top = Math.max(60, ...ok.map(v => v || 0)), lost = rows.length - ok.length;
    return `<svg class="nf-trail" viewBox="0 0 ${rows.length * 5} 24" role="img" aria-label="${esc(I18n.t(`Últimos ${rows.length} testes, ${lost} falhados`))}">${rows.map((v, i) => { const h = v != null && v < 0 ? 24 : Math.max(4, Math.round((v || 0) / top * 24)); return `<rect x="${i * 5}" y="${24 - h}" width="3" height="${h}" rx="1.5" class="${v != null && v < 0 ? 'bad' : ''}"/>`; }).join('')}</svg>`;
  },
  status(d, i) {
    if (!NetFo.up(i)) return badge('mute', i.kind === 'ethernet' && i.carrier === false ? 'Sem cabo' : 'Desligada');
    if (d.drill?.name === i.name) return badge('warn', 'Falha simulada');
    if (d.health[i.name] === false) return badge('bad', 'Sem internet');
    if (d.active === i.name) return badge('ok', 'Em uso');
    if (i.role === 'off') return badge('mute', 'Fora das trocas');
    return badge('info', d.health[i.name] ? 'Pronta' : 'Por testar');
  },
  hero(d) {
    const c = d.config, i = d.interfaces.find(x => x.name === d.active), k = NetFo.KIND[i?.kind] || { ico: 'network', tone: 'slate' };
    const down = !i || d.offline || d.health[i.name] === false, ms = i && d.ms[i.name];
    const spare = d.interfaces.filter(x => x.name !== d.active && NetFo.up(x) && x.role !== 'off' && d.health[x.name] !== false);
    const next = !c.enabled ? 'Troca automática desligada.' : spare.length ? `Se falhar, passa para: ${esc(spare[0].label)}.` : 'Sem reserva: liga outra rede para o servidor não ficar sem internet.';
    return `<section class="panel nf-hero"><span class="set-ico lg ${down ? 'red' : k.tone}">${icon(down ? 'warning' : k.ico)}</span><div class="nf-hero-text"><h2>${i ? (down ? 'Sem internet' : `Ligado por ${esc(i.label)}`) : 'Sem ligação à internet'}</h2>`
      + `<p>${[i?.ssid && esc(i.ssid), i?.ip && `<span class="mono">${esc(i.ip.split('/')[0])}</span>`, !down && ms != null && `${fmt.num(ms, 0)} ms`].filter(Boolean).join(' · ') || '—'}</p><p>${next}</p></div>`
      + (i ? NetFo.trail(d.trail[i.name]) : '') + `</section>`;
  },
  links(d) {
    const c = d.config, seen = new Set(d.interfaces.map(i => i.kind));
    const row = (k, title, sub, control, rank = '') => `<div class="set-row nf-row"><div class="nf-id"><span class="nf-rank" aria-hidden="true">${rank}</span><span class="set-ico ${k.tone}">${icon(k.ico)}</span><div class="set-label"><strong>${title}</strong><small>${sub}</small></div></div><div class="set-control">${control}</div></div>`;
    let n = 0;
    const rows = d.interfaces.map(i => {
      const sub = [i.ssid && `${esc(i.ssid)}${i.signal != null ? ` ${i.signal}%` : ''}`, i.ip && `<span class="mono">${esc(i.ip.split('/')[0])}</span>`, NetFo.up(i) && d.ms[i.name] != null && d.health[i.name] && `${fmt.num(d.ms[i.name], 0)} ms`, i.role === 'backup' && 'Só em último caso', d.you === i.name && 'O teu acesso passa por aqui'].filter(Boolean).join(' · ') || `<span class="mono">${esc(i.name)}</span>`;
      const act = NetFo.up(i) && c.enabled && d.active !== i.name && i.role !== 'off' && d.health[i.name] !== false ? H.btn('Usar', 'netfo-use', '', 'sm', `data-name="${esc(i.name)}" aria-label="Usar ${esc(i.label)}"`)
        : !NetFo.up(i) && i.managed && i.kind === 'phone' ? H.btn('Ligar', 'netfo-link', '', 'sm', `data-name="${esc(i.name)}"`) : '';
      return row(NetFo.KIND[i.kind], esc(i.label), sub, `${NetFo.status(d, i)}${act}<button type="button" class="icon-button" data-action="netfo-options" data-name="${esc(i.name)}" aria-label="Opções de ${esc(i.label)}">${icon('more')}</button>`, i.role === 'off' ? '' : ++n);
    });
    for (const k of c.order) if (!seen.has(k)) rows.push(row(NetFo.KIND[k], NetFo.KIND[k].name, NetFo.KIND[k].absent, badge('mute', 'Não ligado')));
    return setCard('Ligações', rows, H.btn('Procurar Wi-Fi', 'netfo-wifi', 'wifi', 'sm') + H.btn('Mudar a ordem', 'netfo-order', 'list', 'sm'), 'A primeira com internet é a que o servidor usa. As outras ficam prontas a entrar.');
  },
  auto(d) {
    const c = d.config, speed = NetFo.speedOf(c);
    const pin = d.pin && setRow('Escolha manual', `A usar «${esc(NetFo.labelOf(d, d.pin.name))}»${d.pin.until ? ` até às ${new Date(d.pin.until * 1000).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}` : ''}.`, H.btn('Voltar ao automático', 'netfo-auto', '', 'sm'));
    return setCard('Troca automática', [
      setRow('Trocar sozinho quando falhar', 'Quando a ligação em uso perde a internet, o servidor passa à seguinte e volta quando ela recuperar.', switchBtn(c.enabled, 'netfo-toggle', 'data-key="enabled" aria-label="Trocar sozinho quando falhar"')),
      ...(c.enabled ? [
        ...(pin ? [pin] : []),
        setRow('Rapidez', `Cabo retirado: troca em segundos. Internet em baixo: troca em cerca de ${NetFo.seconds(c)} s.`, `<div class="button-group" role="group" aria-label="Rapidez">${[['rapida', 'Rápida'], ['equilibrada', 'Equilibrada'], ['calma', 'Calma']].map(([v, l]) => `<button type="button" data-action="netfo-speed" data-value="${v}" aria-pressed="${v === speed}" class="${v === speed ? 'active' : ''}">${l}</button>`).join('')}</div>${speed ? '' : badge('info', 'Personalizada')}`),
        setRow('Dados móveis só como reserva', 'A pen e o telemóvel quase não gastam dados enquanto não são precisos.', switchBtn(c.modem_backup_only, 'netfo-toggle', 'data-key="modem_backup_only" aria-label="Dados móveis só como reserva"')),
        setRow('Avisar em cada troca', 'Usa os canais da página Alertas (Discord, email, Telegram…).', switchBtn(c.notify, 'netfo-toggle', 'data-key="notify" aria-label="Avisar em cada troca"')),
      ] : []),
    ], c.enabled ? H.btn('Opções avançadas', 'netfo-advanced', 'settings', 'sm') + H.btn('Simular uma falha', 'netfo-drill', 'play', 'sm') : '');
  },
  mobile(d) {
    const m = d.modem, c = d.config, item = m.modems[0], phone = d.interfaces.some(i => i.kind === 'phone'), link = d.interfaces.find(i => i.kind === 'modem');
    const router = link && !item && link.gateway;
    /* não ter pen não é um erro: o primeiro passo só fica «à espera» */
    const mark = (s, i) => s.ok === true ? 'ok' : s.ok === false && i ? 'bad' : 'wait';
    const steps = m.checks.map((s, i) => `<li class="${mark(s, i)}">${icon({ ok: 'check-circle', bad: 'x-circle', wait: 'clock' }[mark(s, i)])}<div><strong>${esc(s.title)}</strong>${s.detail ? `<small>${esc(s.detail)}</small>` : ''}</div></li>`).join('');
    const used = d.data.bytes, limit = c.limit_mb * 1048576;
    const rows = [
      ...(m.checks.every(s => s.ok === true) ? [] : [`<div class="set-block"><ol class="nf-steps">${steps}</ol></div>`]),      // tudo certo: a lista só ocupava espaço
      ...(item ? [setRow(esc([item.maker, item.model].filter(Boolean).join(' ') || 'Modem'), [item.operator, item.tech, item.signal ? `sinal ${item.signal}%` : '', item.roaming ? 'roaming' : ''].filter(Boolean).map(esc).join(' · ') || esc(item.state_label), badge(item.state === 'connected' ? 'ok' : item.state === 'failed' || item.lock ? 'bad' : 'info', esc(item.state_label)))] : []),
      ...(router ? [setRow('Página da pen', 'É lá que se define o APN e o PIN. Só abre a partir da rede do servidor.', `<span class="set-value mono">http://${esc(link.gateway)}</span>`)] : [setRow('Operadora', m.apn ? `APN <span class="mono">${esc(m.apn)}</span>${m.has_pin ? ' · PIN guardado' : ''}${m.roaming ? ' · roaming permitido' : ''}` : item?.state === 'connected' ? 'Escolhida pelo sistema.' : 'Podes deixar já tudo pronto antes de encaixar a pen.', H.btn(m.apn ? 'Mudar' : 'Configurar', 'netfo-modem', '', m.apn ? 'sm' : 'primary sm'))]),
      setRow('Dados usados', c.limit_mb ? `${fmt.bytes(used)} de ${fmt.bytes(limit)}${d.data.over && c.limit_action === 'stop' ? ' · limite atingido, dados móveis parados' : ''}` : `${fmt.bytes(used)} neste mês · sem limite`, H.btn('Limite', 'netfo-limits', '', 'sm')) + (c.limit_mb ? `<div class="nf-usage">${H.bar(Math.min(100, used / limit * 100))}</div>` : ''),
    ];
    const seen = m.modems.length || m.pens.length || link;
    const foot = (seen ? H.btn('Reiniciar pen', 'netfo-modem-act', 'refresh', 'sm', 'data-act="restart"') : '') + (m.apn && item ? (item.state === 'connected' ? H.btn('Desligar', 'netfo-modem-act', 'power', 'sm', 'data-act="disconnect"') : H.btn('Ligar', 'netfo-modem-act', 'power', 'sm', 'data-act="connect"')) : '') + (m.apn ? H.btn('Esquecer operadora', 'netfo-modem-act', 'trash', 'sm danger', 'data-act="forget"') : '');
    return setCard('Dados móveis (4G/5G)', rows, foot, phone ? '' : 'Também podes partilhar a internet do telemóvel: por cabo USB aparece aqui sozinho; por Bluetooth, emparelha-o primeiro com o servidor.');
  },
  saved(d) {
    if (!d.saved_wifi.length) return '';
    return setCard('Redes Wi-Fi guardadas', d.saved_wifi.map(w => setRow(esc(w.name), `Prioridade ${w.priority}`, `${w.active ? badge('ok', 'Ligada') : ''}<button type="button" class="icon-button" data-action="netfo-prio" data-name="${esc(w.name)}" data-prio="${w.priority}" aria-label="Mudar a prioridade de ${esc(w.name)}">${icon('edit')}</button><button type="button" class="icon-button danger" data-action="netfo-forget" data-name="${esc(w.name)}" aria-label="Esquecer ${esc(w.name)}">${icon('trash')}</button>`)), '', 'Com várias redes ao alcance, liga-se à de maior prioridade.');
  },
  past(d) {
    const name = n => esc(NetFo.labelOf(d, n));
    const rows = d.history.map(e => setRow(e.from === e.to ? 'Internet de volta' : `<span>${name(e.from)}</span> → <span>${name(e.to)}</span>`, esc(e.reason), `<span class="set-value">${fmt.ago(e.ts)}${e.outage ? ` · ${e.outage} s sem internet` : ''}</span>`));
    return setCard('Histórico de trocas', rows.length ? rows : ['<div class="set-block"><p class="muted">Ainda não houve nenhuma troca de ligação.</p></div>']);
  },
};

Object.assign(ServerTabs, {
  ligacoes(sys, procs, st) {
    const d = st.extra; if (!d) return H.skeleton();
    if (!d.supported) return `<section class="panel">${H.empty('Ligações disponíveis em Linux', 'Num servidor Linux o painel gere o cabo, o Wi-Fi e a pen 4G/5G, e passa sozinho à ligação seguinte se a principal falhar.', 'network')}</section>`;
    return `<div class="nf-page">` + (d.pending ? H.notice(`<strong>Alteração por confirmar:</strong> ${esc(d.pending.description)}. Se o painel deixar de responder, é desfeita em ${d.pending.seconds} s. ${H.btn('Está tudo bem', 'netfo-confirm', 'check', 'sm')}`, 'warning') : '')
      + (d.drill ? H.notice(`A simular a falha de «${esc(NetFo.labelOf(d, d.drill.name))}». Volta ao normal daqui a ${d.drill.seconds} s.`, 'warning') : '')
      + (d.nmcli ? '' : H.notice('Falta o NetworkManager: o painel mostra as ligações, mas não consegue gerir o Wi-Fi nem a pen 4G/5G.', 'warning'))
      + NetFo.hero(d) + NetFo.links(d) + NetFo.auto(d) + NetFo.mobile(d) + NetFo.saved(d) + NetFo.past(d) + '</div>';
  },
});

Object.assign(ACTIONS, {
  'netfo-wifi': () => NetFo.wifi(),
  'netfo-order': () => NetFo.order(NetFo.state()),
  'netfo-advanced': () => NetFo.advanced(NetFo.state().config),
  'netfo-limits': () => NetFo.limits(NetFo.state().config),
  'netfo-options': el => NetFo.options(NetFo.state(), el.dataset.name),
  'netfo-use': el => NetFo.use(NetFo.state(), el.dataset.name),
  'netfo-auto': () => NetFo.ask({ title: 'Voltar ao automático', icon: 'refresh', path: '/netfo/use', submitLabel: 'Voltar', done: 'De volta ao automático.', body: () => ({ name: '' }) }),
  'netfo-link': el => NetFo.ask({ title: 'Ligar pelo telemóvel', icon: 'phone', path: '/netfo/link', submitLabel: 'Ligar', done: 'Telemóvel ligado.', intro: H.notice('Ativa primeiro a partilha de internet no telemóvel.', 'info'), body: () => ({ name: el.dataset.name, up: true }) }),
  'netfo-modem': () => NetFo.modem(NetFo.state().modem),
  'netfo-modem-act': el => {
    const [title, text, label] = { connect: ['Ligar os dados móveis', '', 'Ligar'], disconnect: ['Desligar os dados móveis', 'A pen deixa de servir de reserva até a voltares a ligar.', 'Desligar'], restart: ['Reiniciar a pen', 'Os dados móveis param durante cerca de um minuto.', 'Reiniciar'], forget: ['Esquecer a operadora', 'O APN e o PIN guardados são apagados do servidor.', 'Esquecer'] }[el.dataset.act];
    NetFo.ask({ title, icon: 'signal', path: '/netfo/modem/action', submitLabel: label, intro: text ? H.notice(text, 'warning') : '', body: () => ({ action: el.dataset.act }) });
  },
  'netfo-toggle': el => {
    const key = el.dataset.key, on = !NetFo.state().config[key];
    const title = { enabled: on ? 'Ligar a troca automática' : 'Desligar a troca automática', modem_backup_only: on ? 'Dados móveis só como reserva' : 'Usar os dados móveis normalmente', notify: on ? 'Avisar em cada troca' : 'Deixar de avisar' }[key];
    const text = key === 'enabled' && !on ? 'Se a ligação em uso falhar, o servidor fica sem internet até a resolveres.' : key === 'modem_backup_only' && !on ? 'A pen passa a ser testada tantas vezes como as outras ligações e gasta mais dados.' : '';
    NetFo.save({ [key]: on }, title, text ? H.notice(text, 'warning') : '');
  },
  'netfo-speed': el => { const v = NetFo.SPEED[el.dataset.value]; NetFo.save(v, 'Rapidez da troca', `<p class="muted">Se a internet cair, troca em cerca de ${NetFo.seconds(v)} s.</p>`, 'gauge'); },
  'netfo-drill': () => NetFo.ask({ title: 'Simular uma falha', icon: 'play', path: '/netfo/drill', submitLabel: 'Simular', done: 'Simulação iniciada. Vê a troca nesta página.',
    intro: H.notice('Durante cerca de um minuto, o servidor age como se a ligação em uso estivesse morta e passa à seguinte. Nada é desligado. Depois volta sozinho.', 'info') }),
  'netfo-confirm': async () => { await post('/netfo/confirm', {}); UI.toast('Alteração confirmada.', { type: 'success' }); App.rerender(); },
  'netfo-forget': el => NetFo.ask({ title: 'Esquecer rede', icon: 'trash', path: '/netfo/wifi/forget', submitLabel: 'Esquecer', done: 'Rede esquecida.', intro: H.notice(`O servidor deixa de se ligar à rede «${esc(el.dataset.name)}».`, 'warning'), body: () => ({ name: el.dataset.name }) }),
  'netfo-prio': el => NetFo.ask({ title: `Prioridade de «${el.dataset.name}»`, icon: 'wifi', path: '/netfo/wifi/priority', submitLabel: 'Guardar', done: 'Prioridade guardada.', values: { priority: Number(el.dataset.prio) || 0 },
    intro: H.notice('Números maiores ligam primeiro (por exemplo, 100 antes de 0).', 'info'), fields: [{ name: 'priority', label: 'Prioridade', type: 'number', min: -999, max: 999, required: true }],
    body: v => ({ name: el.dataset.name, priority: Number(v.priority) || 0 }) }),
});
