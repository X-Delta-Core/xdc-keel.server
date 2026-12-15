/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:b86484dab68cecdb - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* E-mail automático: o envio de e-mail dos sites (verificação de conta, recuperação de palavra-passe, notificações) a partir do
   próprio painel. Separadores: Resumo, Definições, Sites e chaves, Entregabilidade, Registo, Supressões e Teste.
   O motor, a API para os sites e o verificador de DNS estão em server/mail*.py (docs/mail.md). */

const MAIL_TABS = [['resumo', 'Resumo', 'activity'], ['assistente', 'Envio gratuito', 'rocket'], ['definicoes', 'Definições', 'settings'], ['chaves', 'Sites e chaves', 'key'], ['entregabilidade', 'Entregabilidade', 'shield-check'],
  ['registo', 'Registo', 'list'], ['supressoes', 'Supressões', 'x-circle'], ['teste', 'Teste', 'zap']];
const MAIL_STATUS = { queued: ['info', 'Na fila'], sending: ['info', 'A enviar'], sent: ['ok', 'Enviado'], failed: ['bad', 'Falhou'], bounced: ['bad', 'Rejeitado'], suppressed: ['mute', 'Suprimido'] };
const MAIL_CHECK = { pass: ['ok', 'Certo', 'check-circle'], warn: ['warn', 'Melhorar', 'warning'], fail: ['bad', 'Corrigir', 'x-circle'], info: ['info', 'Opcional', 'info'], skip: ['mute', 'Não se aplica', 'minus'] };
const MAIL_REASON = { hard_bounce: ['bad', 'Caixa inexistente'], complaint: ['warn', 'Queixa'], manual: ['mute', 'Manual'] };
const Mail = { filters: { q: '', status: '', category: '', offset: 0 }, check: null, checking: false, pageSize: 50, wiz: { step: 1 }, presets: null };
const MAIL_WIZ_STEPS = ['Escolher o serviço', 'Credenciais', 'DNS: SPF, DKIM e DMARC', 'Enviar um teste', 'Nota e ligar'];
const mailPreset = (id, list = Mail.presets) => (list || []).find(p => p.id === id);

const mailStatus = s => badge(MAIL_STATUS[s]?.[0] || 'mute', MAIL_STATUS[s]?.[1] || s);
const mailWhen = t => t ? fmt.date(t) : '—';
const mailCopy = (text, label = 'Copiar') => `<button type="button" class="button sm" data-copy="${esc(text)}" aria-label="${esc(label)}">${icon('copy')}${label}</button>`;
const mailRecord = r => `<div class="mail-rec"><div><small>Tipo</small><code>${esc(r.type)}</code></div><div class="mail-rec-name"><small>Nome</small><code class="break">${esc(r.name)}</code>${mailCopy(r.name, 'Copiar nome')}</div><div class="mail-rec-value"><small>Valor</small><code class="break">${esc(r.value)}</code>${mailCopy(r.value, 'Copiar valor')}</div></div>`;

const mailScore = r => {
  const tone = r.score >= 90 ? 'ok' : r.score >= 55 ? 'warn' : 'bad';
  return `<section class="panel pad mail-score"><div class="mail-score-num ${tone}" role="img" aria-label="Pontuação ${r.score} em 100"><strong data-tween>${r.score}</strong><small>de 100</small></div><div class="grow"><h2>Nota <span>${esc(r.grade)}</span></h2><span class="sb-meter ${tone}"><i data-w="${r.score}"></i></span><p class="muted">${r.score >= 90 ? 'O teu e-mail está bem preparado para chegar à caixa de entrada.' : r.score >= 55 ? 'Funciona, mas há pontos que aumentam o risco de spam.' : 'Há falhas que fazem o correio ir para spam ou ser recusado. Corrige primeiro as marcadas «Corrigir».'}</p></div></section>`;
};
const mailRecordsBlock = r => {
  const cf = r.cloudflare.available
    ? `<div class="row wrap">${H.btn('Criar os registos na Cloudflare', 'mail-dns-plan', 'cloud', 'primary')}<small class="muted">Vês primeiro o que vai mudar e confirmas. A zona <code>${esc(r.cloudflare.zone)}</code> está ligada com um token.</small></div>`
    : H.notice('Este domínio não está ligado à Cloudflare com um token. Copia os registos abaixo para o teu DNS (ou liga o token em Domínios → Zonas DNS para o painel os criar por ti).', 'info');
  return cf + r.records.map(rec => `<div class="mail-rec-group"><strong>${esc({ spf: 'SPF', dkim: 'DKIM', dmarc: 'DMARC', tls_rpt: 'TLS-RPT' }[rec.id] || 'Serviço de envio')}</strong>${mailRecord(rec)}</div>`).join('');
};

Pages.mail = {
  title: 'E-mail',
  async render(ctx) {
    const tab = MAIL_TABS.some(t => t[0] === ctx.id) ? ctx.id : 'resumo';
    const st = ctx.state;
    st.tab = tab;
    try {
      st.ov = await api('/mail/overview', { force: true });
      const loaders = {
        assistente: async () => { st.config = await api('/mail/config', { force: true }); Mail.presets = (await api('/mail/presets')).presets; },
        definicoes: async () => { st.config = await api('/mail/config', { force: true }); Mail.presets = (await api('/mail/presets')).presets; },
        chaves: async () => { st.keys = await api('/mail/keys', { force: true }); },
        entregabilidade: async () => { st.config = await api('/mail/config', { force: true }); },
        registo: async () => { const f = Mail.filters; st.keys = await api('/mail/keys', { force: true }); st.log = await api(`/mail/messages?${new URLSearchParams({ q: f.q, status: f.status, category: f.category, key: f.key || '', limit: Mail.pageSize, offset: f.offset })}`, { force: true }); },
        supressoes: async () => { st.supp = await api('/mail/suppressions', { force: true }); },
        teste: async () => { st.config = await api('/mail/config', { force: true }); },
      };
      await loaders[tab]?.();
      st.error = '';
    } catch (e) { st.error = e.message; }
    return Pages.mail.html(ctx);
  },
  html(ctx) {
    const st = ctx.state, ov = st.ov, tab = st.tab;
    const cfg = ov?.config || {};
    const state = !ov ? badge('mute', '—') : cfg.enabled ? badge('ok', 'Ligado') : badge('warn', 'Desligado');
    const head = H.head('E-mail', 'Envio automático de e-mail para os teus sites: verificação de conta, recuperação de palavra-passe e notificações, sem sair do painel.',
      `<span class="mail-state">${state}</span><a class="button primary" href="#mail/teste">${icon('zap')}Enviar teste</a>`)
      + `<div class="tabs" role="tablist" aria-label="E-mail">${MAIL_TABS.map(([id, label, ico]) => { const n = id === 'resumo' && ov?.counts.queue_depth ? ov.counts.queue_depth : null; return `<a href="#mail/${id}" role="tab" class="${id === tab ? 'active' : ''}" aria-selected="${id === tab}">${icon(ico)}${label}${n ? `<span class="count">${n}</span>` : ''}</a>`; }).join('')}</div>`;
    if (st.error) return head + H.notice(esc(st.error), 'danger') + `<div class="row"><button type="button" class="button" data-action="mail-reload">${icon('refresh')}Tentar de novo</button></div>`;
    return head + `<div id="mail-tab" class="stack">${MailTabs[tab](st)}</div>`;
  },
  mount(ctx, content) {
    const st = ctx.state;
    if ((st.tab === 'entregabilidade' || (st.tab === 'assistente' && Mail.wiz.step >= 3)) && !Mail.check && !Mail.checking) MailActions.runCheck(ctx);
    if (st.tab === 'registo') {
      const search = $('[data-mail-q]', content);
      if (search) search.oninput = debounce(() => { Mail.filters.q = search.value.trim(); Mail.filters.offset = 0; Pages.mail.refresh(ctx, true); }, 300);
      $$('[data-mail-filter]', content).forEach(el => el.onchange = () => { Mail.filters[el.dataset.mailFilter] = el.value; Mail.filters.offset = 0; Pages.mail.refresh(ctx, true); });
    }
    if (st.tab === 'resumo' || st.tab === 'registo') {
      ctx.every(8000, () => {
        const typing = document.activeElement?.matches?.('#content input, #content select, #content textarea');
        if (UI.stack.length || App.paused || typing) return;
        Pages.mail.refresh(ctx);
      });
    }
  },
  async refresh(ctx, focusSearch) {
    const html = await Pages.mail.render(ctx);
    if (App.ctx !== ctx) return;
    patchInto($('#content'), html); UI.mountTables($('#content'));
    Pages.mail.mount(ctx, $('#content'));
    if (focusSearch) { const s = $('[data-mail-q]'); if (s) { s.focus(); s.setSelectionRange(s.value.length, s.value.length); } }
  },
};

/* ---------------- separadores ---------------- */
const MailTabs = {
  resumo(st) {
    const { config: cfg, counts: c, keys, recent_failures: failed } = st.ov;
    const tone = cfg.enabled && cfg.configured ? 'ok' : 'warn';
    const bar = `<div class="sb-item"><small>Estado</small><strong class="${tone}">${cfg.enabled ? 'Ligado' : 'Desligado'}</strong><span class="sb-sub">${cfg.transport === 'direct' ? 'entrega direta' : cfg.relay_host ? esc(cfg.relay_host) : 'sem servidor SMTP'}</span></div>`
      + `<div class="sb-item"><small>Na fila</small><strong data-tween>${c.queue_depth}</strong><span class="sb-sub">a aguardar entrega</span></div>`
      + `<div class="sb-item"><small>Enviados hoje</small><strong data-tween>${c.sent_today}</strong><span class="sb-sub">${fmt.num(c.sent_14d)} em 14 dias</span></div>`
      + `<div class="sb-item"><small>Falhas (24 h)</small><strong class="${c.failed_24h ? 'bad' : ''}" data-tween>${c.failed_24h}</strong><span class="sb-sub">falhadas ou rejeitadas</span></div>`
      + `<div class="sb-item"><small>Suprimidos</small><strong data-tween>${c.suppressed_total}</strong><span class="sb-sub">endereços bloqueados</span></div>`;
    const todo = [
      ['Configurar o servidor SMTP', cfg.configured, 'Escolhe um serviço gratuito no assistente ou indica o teu SMTP em Definições.', 'assistente'],
      ['Gerar a chave DKIM', cfg.dkim_present, 'Assina o correio com o teu domínio.', 'definicoes'],
      ['Publicar SPF, DKIM e DMARC no DNS', Mail.check ? Mail.check.score >= 75 : false, 'Verifica e cria os registos em Entregabilidade.', 'entregabilidade'],
      ['Criar uma chave para o site', keys > 0, 'Cada site usa a sua própria chave.', 'chaves'],
      ['Enviar um e-mail de teste', (c.by_status.sent || 0) > 0, 'Confirma que chega à caixa de entrada.', 'teste'],
      ['Ligar o envio', cfg.enabled, 'Só então os sites podem enviar.', 'definicoes'],
    ];
    const first = todo.findIndex(t => !t[1]);
    const steps = todo.map(([title, done, text, to], i) => `<a class="plan-step ${done ? 'done' : i === first ? 'cur' : ''} mail-step" href="#mail/${to}"><b>${done ? '✓' : i + 1}</b><div><strong>${title}</strong><small>${text}</small></div></a>`).join('');
    const max = Math.max(1, ...c.series.map(d => d.sent));
    const bars = c.series.map((d, i) => { const h = Math.round(64 * d.sent / max); return `<rect class="k1 ${d.sent ? '' : 'mail-zero'}" x="${i * 20 + 3}" y="${72 - Math.max(h, d.sent ? 2 : 1)}" width="14" height="${Math.max(h, d.sent ? 2 : 1)}" rx="2"><title>${esc(d.day)}: ${d.sent}</title></rect>`; }).join('');
    const failures = failed.length ? `<div class="mail-fail">${failed.map(m => `<button type="button" class="mail-fail-row" data-action="mail-msg-open" data-id="${esc(m.id)}"><span>${mailStatus(m.status)}</span><span class="grow">${esc(m.subject)}<small class="muted"> · ${esc(m.to)}</small></span><small class="muted">${esc(m.last_error)}</small></button>`).join('')}</div>`
      : H.empty('Sem falhas recentes', 'Quando uma mensagem falhar ou for rejeitada, aparece aqui com o motivo.', 'check-circle');
    return `<div class="statusbar panel" role="group" aria-label="Estado do e-mail">${bar}</div>`
      + `<div class="row-wrap top"><section class="panel grow pad stack"><div class="panel-head"><div><h2>Enviados nos últimos 14 dias</h2></div></div>`
      + `<svg class="mail-chart" viewBox="0 0 280 80" role="img" aria-label="Mensagens enviadas por dia nos últimos 14 dias" preserveAspectRatio="none">${bars}<line class="gridline" x1="0" x2="280" y1="73" y2="73"/></svg>`
      + `<div class="row between"><small class="muted">${esc(c.series[0].day)}</small><small class="muted">${esc(c.series[13].day)}</small></div>`
      + `<div class="panel-head"><div><h2>Falhas recentes</h2></div><a class="button sm" href="#mail/registo">Ver o registo</a></div>${failures}</section>`
      + `<aside class="panel side-col pad stack"><div class="panel-head"><div><h2>Pôr a funcionar</h2><p>${todo.filter(t => t[1]).length} de ${todo.length} passos feitos.</p></div></div>${steps}</aside></div>`;
  },

  assistente(st) {
    const c = st.config, w = Mail.wiz, step = Math.min(5, Math.max(1, w.step)), p = mailPreset(c.preset), r = Mail.check, sent = (st.ov.counts.by_status.sent || 0) > 0;
    const done = [!!c.preset, !!(c.relay.host && (c.smtp_password_set || !c.relay.user)), !!(r && r.score >= 75), sent, !!c.enabled];
    const list = `<ol class="mail-wiz-steps" aria-label="Passos">${MAIL_WIZ_STEPS.map((label, i) => `<li class="${i + 1 === step ? 'cur' : ''} ${done[i] ? 'done' : ''}"><button type="button" class="mail-wiz-go" data-action="mail-wiz-go" data-step="${i + 1}" ${i + 1 === step ? 'aria-current="step"' : ''}><b>${done[i] ? '✓' : i + 1}</b><span>${label}</span></button></li>`).join('')}</ol>`;
    let body = '';
    if (step === 1) {
      const cards = (Mail.presets || []).map(x => `<button type="button" class="mail-preset" data-action="mail-wiz-preset" data-id="${esc(x.id)}" aria-pressed="${c.preset === x.id}"><strong>${esc(x.name)}${x.free && x.id !== 'custom' ? badge('ok', 'Grátis') : ''}</strong><small>${esc(x.limit_text)}</small></button>`).join('');
      body = H.notice('<strong>Sendo franco:</strong> um IP de casa ou de escritório não se torna «limpo» por software. Os fornecedores de acesso bloqueiam a porta 25, não deixam definir o PTR (DNS inverso) e os intervalos dinâmicos estão em listas de spam. Por isso o caminho gratuito é enviar por um serviço de reencaminhamento que já tem boa reputação, assinando com o teu domínio.', 'info')
        + `<div class="mail-presets">${cards}</div>`;
    } else if (step === 2) {
      body = !p ? H.notice('Escolhe primeiro o serviço no passo 1.', 'warning')
        : `<div class="panel-head"><div><h2>${esc(p.name)}</h2><p>${esc(p.limit_text)}</p></div>${p.url ? `<a class="button sm" href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">${icon('external')}Abrir o serviço</a>` : ''}</div>`
          + H.kv([['Servidor', p.host ? `<code>${esc(p.host)}:${p.port}</code>` : '<span class="muted">o teu servidor</span>'], ['Utilizador', p.user_hint ? esc(p.user_hint) : '—'], ['Palavra-passe', p.password_hint ? esc(p.password_hint) : '—']])
          + (p.tips.length ? `<ul class="mail-tips">${p.tips.map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : '')
          + `<h3 class="mail-sub">Neste painel</h3>` + H.kv([['Servidor', c.relay.host ? `<code>${esc(c.relay.host)}:${c.relay.port}</code>` : '<span class="muted">por indicar</span>'], ['Utilizador', c.relay.user ? `<code>${esc(c.relay.user)}</code>` : '<span class="muted">por indicar</span>'], ['Palavra-passe', c.smtp_password_set ? badge('ok', 'Guardada, cifrada') : badge('mute', 'Não definida')]])
          + `<div class="row wrap">${H.btn('Colar as credenciais', 'mail-transport', 'key', 'primary')}</div>`;
    } else if (step === 3) {
      const needsProvider = !p || p.dkim === 'provider';
      const recs = c.provider_records.length ? `<ul class="mail-list">${c.provider_records.map(x => `<li><span class="chip">${esc(x.type)}</span><code class="break">${esc(x.name)}</code></li>`).join('')}</ul>` : '<p class="muted">Ainda não colaste nenhum.</p>';
      const checks = r ? `<div class="stack">${r.checks.filter(x => ['spf', 'dkim', 'provider', 'dmarc', 'mx'].includes(x.id)).map(x => { const [t, , ico] = MAIL_CHECK[x.status] || MAIL_CHECK.info; return `<div class="mail-li ${t}">${icon(ico)}<div><strong>${esc(x.title)}</strong><small>${esc(x.summary)}</small></div></div>`; }).join('')}</div>${mailRecordsBlock(r)}` : H.notice(Mail.checking ? 'A consultar o DNS…' : 'Ainda não verificado.', 'info');
      body = H.notice('Três coisas provam que o e-mail é teu: SPF (quem pode enviar), DKIM (assinatura) e DMARC (o que fazer se falhar). O Keel assina sempre com a sua própria chave DKIM; alguns serviços pedem ainda os seus próprios registos.', 'info')
        + `<div class="panel-head"><div><h2>Chave DKIM do Keel</h2></div>${c.dkim_info.present ? badge('ok', 'Gerada') : H.btn('Gerar chave', 'mail-dkim-gen', 'key', 'sm primary')}</div>`
        + (needsProvider ? `<div class="panel-head"><div><h2>Registos pedidos pelo serviço</h2><p>Se o serviço mostrar registos CNAME ou TXT para publicar, cola-os aqui para o painel os verificar e criar.</p></div>${H.btn('Colar registos', 'mail-provider-records', 'edit', 'sm')}</div>${recs}` : '')
        + `<div class="panel-head"><div><h2>Verificação</h2></div>${H.btn(Mail.checking ? 'A verificar…' : 'Verificar de novo', 'mail-check', 'refresh', 'sm', Mail.checking ? 'disabled' : '')}</div>${checks}`;
    } else if (step === 4) {
      body = MailTabs.teste(st);
    } else {
      body = (r ? mailScore(r) : H.notice('Ainda não verificado. Volta ao passo 3.', 'info'))
        + `<div class="row wrap">${H.btn(c.enabled ? 'Desligar o envio' : 'Ligar o envio', 'mail-toggle', 'power', c.enabled ? 'danger' : 'primary')}<a class="button" href="#mail/chaves">${icon('key')}Criar a chave do site</a><a class="button" href="#mail/entregabilidade">${icon('shield-check')}Ver tudo em Entregabilidade</a></div>`
        + H.notice('Começa devagar: umas dezenas de mensagens por dia e duplica de dois em dois dias durante duas a três semanas. Num domínio novo, um pico de volume parece spam.', 'info');
    }
    const nav = `<div class="mail-wiz-nav">${step > 1 ? H.btn('Anterior', 'mail-wiz-go', 'arrow-left', '', `data-step="${step - 1}"`) : '<span></span>'}${step < 5 ? H.btn('Seguinte', 'mail-wiz-go', 'arrow-right', 'primary', `data-step="${step + 1}"`) : '<span></span>'}</div>`;
    return `<div class="mail-wiz"><nav class="panel pad" aria-label="Assistente">${list}</nav><section class="panel pad stack"><div class="panel-head"><div><h2><span>${step}.</span> <span>${MAIL_WIZ_STEPS[step - 1]}</span></h2><p>Envio gratuito em cinco passos, sem programar nada.</p></div></div>${body}${nav}</section></div>`;
  },

  definicoes(st) {
    const c = st.config, d = c.dkim_info, relay = c.relay;
    const transport = c.transport === 'direct'
      ? H.kv([['Modo', badge('warn', 'Entrega direta')], ['IP público', c.direct.ip ? `<code>${esc(c.direct.ip)}</code>` : '<span class="muted">por indicar</span>'], ['Nome HELO', c.direct.helo ? `<code>${esc(c.direct.helo)}</code>` : '<span class="muted">por omissão</span>'], ['TLS obrigatório', c.direct.require_tls ? 'Sim' : 'Oportunista']])
      : H.kv([['Modo', badge('ok', 'Reencaminhamento SMTP')], ['Serviço', mailPreset(c.preset) ? `${esc(mailPreset(c.preset).name)} <small class="muted">${esc(mailPreset(c.preset).limit_text)}</small>` : '<span class="muted">Outro serviço</span>'], ['Servidor', relay.host ? `<code>${esc(relay.host)}:${relay.port}</code>` : '<span class="muted">por indicar</span>'], ['Segurança', relay.security === 'tls' ? 'TLS (465)' : relay.security === 'starttls' ? 'STARTTLS (587)' : 'Sem TLS (só testes locais)'],
        ['Utilizador', relay.user ? `<code>${esc(relay.user)}</code>` : '<span class="muted">sem autenticação</span>'], ['Palavra-passe', c.smtp_password_set ? badge('ok', 'Guardada, cifrada') : badge('mute', 'Não definida')], ['Include SPF', relay.spf_include ? `<code>${esc(relay.spf_include)}</code>` : '<span class="muted">por indicar</span>']]);
    const note = c.transport === 'direct'
      ? H.notice('<strong>Só para servidores com IP fixo limpo, PTR (DNS inverso) e a porta 25 aberta.</strong> Um IP de casa ou de escritório quase sempre cai em spam. Prefere o reencaminhamento.', 'warning')
      : H.notice('O reencaminhamento envia por um serviço que já tem boa reputação junto do Gmail, Outlook e Yahoo. É a forma recomendada, sobretudo num servidor com IP de casa. Um IP de casa não se torna «limpo» por software: o fornecedor bloqueia a porta 25 e não deixa definir o PTR.', 'info')
        + (c.provider_records.length ? `<p class="muted">${c.provider_records.length} registo(s) do serviço de envio para verificar. <a href="#mail/assistente">Abrir o assistente</a></p>` : '');
    const who = c.identities.map(i => `<li><code>${esc(i.address)}</code>${i.name ? ` <span class="muted">${esc(i.name)}</span>` : ''}${i.address === c.default_from ? ` ${badge('info', 'Por omissão')}` : ''}</li>`).join('');
    const dkim = d.present
      ? H.kv([['Estado', badge('ok', 'Chave gerada')], ['Seletor', `<code>${esc(d.selector)}</code>`], ['Assinar o correio', d.enabled ? badge('ok', 'Ativo') : badge('warn', 'Desligado')], ['Criada', mailWhen(d.created)]]) + `<h3 class="mail-sub">Registo a publicar</h3>${mailRecord({ type: 'TXT', name: d.record_name, value: d.record_value })}`
      : H.empty('Ainda não há chave DKIM', 'Gera uma chave RSA de 2048 bits. A parte privada fica cifrada no servidor e nunca é mostrada.', 'key');
    return `<div class="row-wrap top"><section class="panel grow pad stack"><div class="panel-head"><div><h2>Envio</h2><p>Enquanto estiver desligado, a API recusa pedidos e nada sai.</p></div>${badge(c.enabled ? 'ok' : 'warn', c.enabled ? 'Ligado' : 'Desligado')}</div>`
      + `<div class="row wrap">${H.btn(c.enabled ? 'Desligar o envio' : 'Ligar o envio', 'mail-toggle', 'power', c.enabled ? 'danger' : 'primary')}</div>`
      + `<div class="panel-head"><div><h2>Transporte</h2></div>${H.btn('Configurar', 'mail-transport', 'edit', 'sm')}</div>${note}${transport}</section>`
      + `<section class="panel side-col pad stack"><div class="panel-head"><div><h2>Remetentes</h2><p>Só estes endereços podem aparecer em «De».</p></div>${H.btn('Editar', 'mail-identities', 'edit', 'sm')}</div><ul class="mail-list">${who}</ul>`
      + `<div class="panel-head"><div><h2>Limites e retenção</h2></div>${H.btn('Editar', 'mail-limits', 'edit', 'sm')}</div>`
      + H.kv([['Conteúdo guardado', `${c.retention_days} dias`], ['Registo guardado', `${c.log_days} dias`], ['Tamanho máximo', `${c.max_size_kb} KB`], ['Limite global', `${c.rate_global_per_min} por minuto`], ['Limite diário', `${fmt.num(c.daily_limit)}`], ['Tentativas', `${c.max_attempts}`], ['Pedidos de outros servidores', c.api_remote ? badge('warn', 'Aceites') : badge('ok', 'Só desta máquina')], ['Segurança em endereços suprimidos', c.transactional_override ? badge('warn', 'Permitida') : badge('ok', 'Nunca')]])
      + `</section></div>`
      + `<section class="panel pad stack"><div class="panel-head"><div><h2>Assinatura DKIM</h2><p>Prova que o e-mail saiu mesmo do teu domínio. Sem ela, grande parte do correio vai para spam.</p></div><div class="row wrap">${d.present ? H.btn('Ligar ou desligar', 'mail-dkim-toggle', 'power', 'sm') : ''}${H.btn(d.present ? 'Gerar nova chave' : 'Gerar chave', 'mail-dkim-gen', 'key', d.present ? 'sm' : 'primary')}</div></div>${dkim}</section>`;
  },

  chaves(st) {
    const { keys, identities } = st.keys;
    const rows = keys.map(k => `<tr class="${k.revoked ? 'mail-revoked' : ''}"><td><strong>${esc(k.name)}</strong><br><code>${esc(k.prefix)}</code></td><td>${k.from_addresses.length ? k.from_addresses.map(a => `<code>${esc(a)}</code>`).join('<br>') : '<span class="muted">o remetente por omissão</span>'}</td>`
      + `<td>${k.rate_per_min} / min</td><td>${k.ips.length ? k.ips.map(i => `<code>${esc(i)}</code>`).join('<br>') : '<span class="muted">qualquer</span>'}</td><td>${k.last_used ? `${fmt.ago(k.last_used)}<br><small class="muted">${fmt.num(k.used)} pedidos</small>` : '<span class="muted">nunca</span>'}</td>`
      + `<td>${k.revoked ? badge('mute', 'Revogada') : badge('ok', 'Ativa')}${k.manage_suppressions ? `<br>${badge('info', 'Gere supressões')}` : ''}</td>`
      + `<td class="right"><div class="row wrap end">${k.revoked ? '' : H.btn('Editar', 'mail-key-edit', 'edit', 'sm', `data-id="${esc(k.id)}"`) + H.btn('Revogar', 'mail-key-revoke', 'lock', 'sm danger', `data-id="${esc(k.id)}" data-name="${esc(k.name)}"`)}${H.btn('Apagar', 'mail-key-delete', 'trash', 'sm ghost', `data-id="${esc(k.id)}" data-name="${esc(k.name)}" aria-label="Apagar a chave: ${esc(k.name)}"`)}</div></td></tr>`).join('');
    const table = keys.length ? `<div class="table-wrap"><table class="mail-table"><thead><tr><th>Site</th><th>Remetentes</th><th>Limite</th><th>IPs permitidos</th><th>Último uso</th><th>Estado</th><th><span class="sr-only">Ações</span></th></tr></thead><tbody>${rows}</tbody></table></div>`
      : H.empty('Ainda não há chaves', 'Cria uma chave por site. A chave só é mostrada uma vez, ao criar.', 'key', H.btn('Nova chave', 'mail-key-new', 'plus', 'primary'));
    const base = location.origin;
    const sample = `curl -X POST ${base}/api/mail/v1/send \\\n  -H "Authorization: Bearer xdcm_..." \\\n  -H "Content-Type: application/json" \\\n  -d '{"to":["pessoa@exemplo.pt"],"subject":"Confirma o teu e-mail",\n       "html":"<p>Olá!</p>","text":"Olá!","category":"transactional",\n       "idempotency_key":"verify-123","tags":["verify"]}'`;
    return `<section class="panel pad stack"><div class="panel-head"><div><h2>Chaves dos sites</h2><p>Cada site tem a sua chave, com remetentes, limite e IPs próprios. Podes revogá-la a qualquer momento.</p></div>${H.btn('Nova chave', 'mail-key-new', 'plus', 'primary')}</div>${table}</section>`
      + `<section class="panel pad stack"><div class="panel-head"><div><h2>Como o site envia</h2><p>Um pedido HTTPS com a chave. Responde 202 e entrega em segundo plano; se falhar, repete sozinho.</p></div></div><pre class="code">${esc(sample)}</pre>`
      + `<div class="row wrap">${mailCopy(sample, 'Copiar exemplo')}<small class="muted">Consulta o estado em <code>GET /api/mail/v1/messages/{id}</code>. Remetentes configurados: ${identities.map(i => `<code>${esc(i.address)}</code>`).join(' ')}</small></div></section>`;
  },

  entregabilidade(st) {
    const r = Mail.check;
    const domain = st.config.domain;
    const head = `<section class="panel pad stack"><div class="panel-head"><div><h2>Domínio remetente</h2><p>Verifica o DNS de <code>${esc(r?.domain || domain)}</code> como o veria o Gmail ou o Outlook.</p></div><div class="row wrap">${H.btn(Mail.checking ? 'A verificar…' : 'Verificar de novo', 'mail-check', 'refresh', '', Mail.checking ? 'disabled' : '')}</div></div></section>`;
    if (!r) return head + H.notice(Mail.checking ? 'A consultar o DNS…' : 'Ainda não verificado.', 'info');
    const score = mailScore(r);
    const cards = r.checks.map(c => { const [t, label, ico] = MAIL_CHECK[c.status] || MAIL_CHECK.info;
      return `<article class="panel pad mail-check ${t}"><div class="mail-check-head">${H.tile(ico, t, 'sm')}<h3>${esc(c.title)}</h3>${badge(t, label)}</div><p>${esc(c.summary)}</p>`
        + (c.found?.length ? `<details class="mail-found"><summary>O que o DNS devolveu</summary>${c.found.map(f => `<code class="break">${esc(f)}</code>`).join('')}</details>` : '')
        + (c.expected && c.status !== 'pass' ? `<div class="mail-expected"><small>Regista assim${c.fix ? ': ' + esc(c.fix) : ''}</small>${mailRecord(c.expected)}</div>` : c.fix && c.status !== 'pass' && c.status !== 'skip' ? `<p class="muted">${esc(c.fix)}</p>` : '') + '</article>'; }).join('');
    const list = r.checklist.map(i => { const [t, , ico] = MAIL_CHECK[i.status] || MAIL_CHECK.info; return `<li class="mail-li ${t}">${icon(ico)}<div><span>${esc(i.title)}</span>${i.tip ? `<small>${esc(i.tip)}</small>` : ''}</div></li>`; }).join('');
    return head + score + `<div class="g-auto-l">${cards}</div>`
      + `<section class="panel pad stack"><div class="panel-head"><div><h2>Registos a publicar</h2><p>O MX e o PTR não são criados por aqui: o MX é da tua caixa de correio e o PTR é do fornecedor do IP.</p></div></div>${mailRecordsBlock(r)}</section>`
      + `<section class="panel pad stack"><div class="panel-head"><div><h2>Lista de verificação anti-spam</h2><p>O que o painel já faz sozinho e o que depende de ti.</p></div></div><ul class="mail-checklist">${list}</ul></section>`;
  },

  registo(st) {
    const f = Mail.filters, { total, messages } = st.log;
    const opt = (list, cur) => list.map(([v, l]) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${l}</option>`).join('');
    const tools = `<div class="mail-tools"><div class="search">${icon('search')}<input type="search" data-mail-q placeholder="Pesquisar assunto, destinatário ou identificador" value="${esc(f.q)}" aria-label="Pesquisar no registo"></div>`
      + `<select data-mail-filter="status" aria-label="Estado">${opt([['', 'Todos os estados'], ...Object.entries(MAIL_STATUS).map(([k, v]) => [k, v[1]])], f.status)}</select>`
      + `<select data-mail-filter="category" aria-label="Categoria">${opt([['', 'Todas as categorias'], ['transactional', 'Transacional'], ['notification', 'Notificação']], f.category)}</select>`
      + `<select data-mail-filter="key" aria-label="Site">${opt([['', 'Todos os sites'], ['panel', 'Painel (teste)'], ...st.keys.keys.map(k => [k.id, k.name])], f.key || '')}</select></div>`;
    const rows = messages.map(m => `<tr class="clickable" tabindex="0" data-action="mail-msg-open" data-id="${esc(m.id)}"><td><span class="nowrap">${mailWhen(m.created)}</span></td><td>${mailStatus(m.status)}</td><td class="break">${esc(m.to)}</td><td class="break">${esc(m.subject)}${m.tags.length ? `<br>${m.tags.map(t => `<small class="chip">${esc(t)}</small>`).join(' ')}` : ''}</td><td>${esc(m.key)}</td><td class="num">${m.attempts}</td><td class="break"><small class="muted">${esc(m.last_error)}</small></td></tr>`).join('');
    const table = messages.length ? `<div class="table-wrap"><table class="mail-table"><thead><tr><th>Quando</th><th>Estado</th><th>Para</th><th>Assunto</th><th>Site</th><th>Tentativas</th><th>Último erro</th></tr></thead><tbody>${rows}</tbody></table></div>`
      : H.empty(f.q || f.status || f.category || f.key ? 'Sem resultados' : 'Ainda não saiu nenhuma mensagem', f.q || f.status || f.category || f.key ? 'Nenhuma mensagem corresponde aos filtros.' : 'As mensagens enviadas pelos sites aparecem aqui, com o destinatário mascarado.', 'list');
    const from = total ? f.offset + 1 : 0, to = f.offset + messages.length;
    const pager = total > Mail.pageSize ? `<div class="mail-pager"><small class="muted">${from}–${to} de ${fmt.num(total)}</small>${H.btn('Anterior', 'mail-page', 'arrow-left', 'sm', `data-dir="-1" ${f.offset ? '' : 'disabled'}`)}${H.btn('Seguinte', 'mail-page', 'arrow-right', 'sm', `data-dir="1" ${to >= total ? 'disabled' : ''}`)}</div>` : `<small class="muted">${fmt.num(total)} ${total === 1 ? 'mensagem' : 'mensagens'}</small>`;
    return `<section class="panel pad stack"><div class="panel-head"><div><h2>Registo de mensagens</h2><p>Só guarda o assunto, o destinatário mascarado e o estado. O conteúdo é apagado ao fim de ${st.ov.config.retention_days} dias.</p></div></div>${tools}${table}${pager}</section>`;
  },

  supressoes(st) {
    const rows = st.supp.suppressions.map(s => `<tr><td class="break"><code>${esc(s.address)}</code></td><td>${badge(MAIL_REASON[s.reason]?.[0] || 'mute', MAIL_REASON[s.reason]?.[1] || s.reason)}</td><td>${esc(s.source)}</td><td>${mailWhen(s.created)}</td><td class="break"><small class="muted">${esc(s.note)}</small></td><td class="right">${H.btn('Remover', 'mail-supp-del', 'trash', 'sm', `data-address="${esc(s.address)}" aria-label="Remover da lista: ${esc(s.address)}"`)}</td></tr>`).join('');
    const table = st.supp.suppressions.length ? `<div class="table-wrap"><table class="mail-table"><thead><tr><th>Endereço</th><th>Motivo</th><th>Origem</th><th>Desde</th><th>Nota</th><th><span class="sr-only">Ações</span></th></tr></thead><tbody>${rows}</tbody></table></div>`
      : H.empty('A lista está vazia', 'Os endereços que não existem entram aqui sozinhos e deixam de receber correio.', 'check-circle');
    return `<section class="panel pad stack"><div class="panel-head"><div><h2>Lista de supressão</h2><p>Endereços a quem nunca se envia. Insistir em moradas inexistentes é o caminho mais rápido para a lista negra.</p></div>${H.btn('Adicionar', 'mail-supp-add', 'plus', 'primary')}</div>`
      + H.notice('<strong>Regra:</strong> quem rejeitou por «caixa inexistente» nunca recebe nada. Para queixas e supressões manuais, o correio de segurança só passa se ligares essa exceção em Definições; as notificações nunca passam.', 'info') + table + '</section>';
  },

  teste(st) {
    const c = st.config;
    if (!c.configured) return H.notice('Configura primeiro o servidor SMTP em Definições.', 'warning') + `<div class="row"><a class="button" href="#mail/definicoes">${icon('settings')}Ir para as Definições</a></div>`;
    const res = Mail.test;
    const result = res ? `<section class="panel pad stack"><div class="panel-head"><div><h2>Resultado</h2></div>${mailStatus(res.message.status)}</div>`
      + H.kv([['Identificador', `<code>${esc(res.message.id)}</code>`], ['Destinatário', esc(res.message.to)], ['Tentativas', String(res.message.attempts)], ['Erro', res.message.last_error ? esc(res.message.last_error) : '—']])
      + `<h3 class="mail-sub">Conversa com o servidor SMTP</h3><pre class="code" tabindex="0">${esc(res.transcript.join('\n'))}</pre><small class="muted">Sem o corpo da mensagem e sem credenciais.</small></section>` : '';
    return `<section class="panel pad stack"><div class="panel-head"><div><h2>Enviar um e-mail de teste</h2><p>Envia agora, sem passar pela fila, e mostra o que o servidor respondeu.</p></div></div>`
      + `<form class="mail-test" data-mail-form novalidate><label class="field"><span class="field-label"><span>Para</span></span><input type="email" id="mail-test-to" autocomplete="email" placeholder="a-tua-caixa@exemplo.pt" required aria-describedby="mail-test-help"></label>`
      + `<label class="field"><span class="field-label"><span>De</span></span><select id="mail-test-from">${c.identities.map(i => `<option value="${esc(i.address)}" ${i.address === c.default_from ? 'selected' : ''}>${esc(i.address)}</option>`).join('')}</select></label>`
      + `<button type="submit" class="button primary" data-action="mail-test">${icon('zap')}Enviar teste</button></form><small class="muted" id="mail-test-help">Usa uma caixa tua (Gmail, Outlook…). Confirma que chega à caixa de entrada e não ao spam; abre «Mostrar original» e vê SPF, DKIM e DMARC como «PASS».</small></section>` + result;
  },
};

/* ---------------- ações ---------------- */
const MailActions = {
  async runCheck(ctx) {
    Mail.checking = true; if (ctx) Pages.mail.refresh(ctx);
    try { Mail.check = await post('/mail/check', {}); } catch (e) { UI.toast(e.message, { type: 'error' }); Mail.check = null; }
    Mail.checking = false;
    if (App.ctx?.page === 'mail') App.rerender();
  },
  identityLines: list => list.map(i => i.name ? `${i.address} | ${i.name}` : i.address).join('\n'),
};

Object.assign(ACTIONS, {
  'mail-reload': () => App.rerender(),
  'mail-wiz-go': el => { Mail.wiz.step = Math.min(5, Math.max(1, +el.dataset.step || 1)); App.rerender(); },
  'mail-wiz-preset': async el => {
    const p = mailPreset(el.dataset.id); if (!p) return;
    const c = await api('/mail/config', { force: true });
    const changing = c.preset && c.preset !== p.id;
    if (changing && c.relay.host && !await UI.confirm({ title: 'Trocar de serviço de envio', message: 'O utilizador e a palavra-passe guardados são apagados: vais pôr os do novo serviço no passo seguinte. O que já está na fila fica à espera.', confirmLabel: 'Trocar', icon: 'cloud' })) return;
    const relay = { host: p.host || (changing ? '' : c.relay.host), port: p.port, security: p.security, spf_include: p.spf_include, spf_optional: p.spf_optional, ...(changing ? { user: '' } : {}) };
    const body = { transport: 'relay', preset: p.id, relay, ...(p.daily_limit ? { daily_limit: Math.min(p.daily_limit, c.daily_limit) } : {}), ...(changing ? { smtp_password: '', provider_records: [] } : {}) };
    await api('/mail/config', { method: 'PUT', body: JSON.stringify(body) });
    Mail.check = null; Mail.wiz.step = 2; App.rerender();
  },
  'mail-provider-records': async () => {
    const c = await api('/mail/config', { force: true });
    UI.form({
      title: 'Registos pedidos pelo serviço', eyebrow: 'E-mail', icon: 'cloud', submitLabel: 'Guardar', size: 'lg',
      intro: H.notice('Um registo por linha, no formato TIPO nome valor. O tipo é CNAME ou TXT; o nome pode ser relativo ao teu domínio (por exemplo brevo1._domainkey).', 'info'),
      values: { list: c.provider_records.map(r => `${r.type} ${r.name} ${r.value}`).join('\n') },
      fields: [{ name: 'list', label: 'Registos', type: 'textarea', rows: 6, wide: true, mono: true, placeholder: 'CNAME brevo1._domainkey b1.exemplo-pt.dkim.brevo.com' }],
      async onSubmit(v) {
        const provider_records = v.list.split('\n').map(l => l.trim()).filter(Boolean).map(l => { const [type, name, ...value] = l.split(/\s+/); return { type, name, value: value.join(' ') }; });
        await api('/mail/config', { method: 'PUT', body: JSON.stringify({ provider_records }) });
        UI.toast('Registos guardados.', { type: 'success' }); Mail.check = null; App.rerender();
      },
    });
  },
  'mail-toggle': async () => {
    const c = await api('/mail/config', { force: true });
    if (!c.enabled && !await UI.confirm({ title: 'Ligar o envio de e-mail', message: 'Os sites com uma chave passam a poder enviar e-mail em nome do teu domínio.', confirmLabel: 'Ligar', icon: 'power' })) return;
    if (c.enabled && !await UI.confirm({ title: 'Desligar o envio de e-mail', message: 'A API recusa novos pedidos. O que já está na fila fica à espera até voltares a ligar.', confirmLabel: 'Desligar', danger: true, icon: 'power' })) return;
    await api('/mail/config', { method: 'PUT', body: JSON.stringify({ enabled: !c.enabled }) });
    UI.toast(c.enabled ? 'Envio desligado.' : 'Envio ligado.', { type: 'success' }); App.rerender();
  },
  'mail-transport': async () => {
    const c = await api('/mail/config', { force: true });
    Mail.presets = (await api('/mail/presets')).presets;
    let lastPreset = c.preset;
    UI.form({
      title: 'Transporte do e-mail', eyebrow: 'E-mail', icon: 'server', submitLabel: 'Guardar', size: 'lg',
      values: { transport: c.transport, preset: c.preset, host: c.relay.host, port: c.relay.port, security: c.relay.security, user: c.relay.user, password: '', spf_include: c.relay.spf_include, helo: c.relay.helo, ip: c.direct.ip, direct_helo: c.direct.helo, require_tls: c.direct.require_tls },
      fields: [
        { name: 'transport', label: 'Como enviar', type: 'choice', wide: true, options: [{ value: 'relay', label: 'Reencaminhamento SMTP (recomendado)', description: 'Envia por um serviço com boa reputação: Brevo, Amazon SES, Mailgun ou a caixa de correio do domínio.', icon: 'cloud', tone: 'ok' }, { value: 'direct', label: 'Entrega direta ao destinatário', description: 'Só para servidores com IP fixo limpo, PTR e porta 25 aberta.', icon: 'server', tone: 'warn' }] },
        { name: 'preset', label: 'Serviço (preenche o servidor, a porta e o «include» SPF)', type: 'select', wide: true, showIf: d => d.transport === 'relay', options: [{ value: '', label: 'Outro serviço' }, ...Mail.presets.map(p => ({ value: p.id, label: p.name + (p.free && p.id !== 'custom' ? ' · ' + I18n.t('grátis') : '') }))], help: 'Sem programar: podes trocar de serviço mais tarde. Qualquer servidor SMTP serve.' },
        { name: 'host', label: 'Servidor SMTP', mono: true, placeholder: 'smtp.exemplo.pt', showIf: d => d.transport === 'relay' },
        { name: 'port', label: 'Porta', type: 'number', min: 1, max: 65535, showIf: d => d.transport === 'relay', help: '587 com STARTTLS ou 465 com TLS.' },
        { name: 'security', label: 'Segurança', type: 'select', showIf: d => d.transport === 'relay', options: [{ value: 'starttls', label: 'STARTTLS (587)' }, { value: 'tls', label: 'TLS direto (465)' }, { value: 'none', label: 'Sem TLS (só testes nesta máquina)' }] },
        { name: 'user', label: 'Utilizador', showIf: d => d.transport === 'relay', autocomplete: 'off' },
        { name: 'password', label: 'Palavra-passe', type: 'password', showIf: d => d.transport === 'relay', autocomplete: 'new-password', placeholder: c.smtp_password_set ? 'Deixa vazio para manter a atual' : '', help: 'Guardada cifrada. Nunca volta a ser mostrada.' },
        { name: 'spf_include', label: 'Include SPF do serviço', mono: true, placeholder: 'spf.brevo.com', showIf: d => d.transport === 'relay', help: 'Serve para verificar o teu registo SPF. Vem na documentação do serviço.' },
        { name: 'ip', label: 'IP público do servidor', mono: true, placeholder: '203.0.113.10', showIf: d => d.transport === 'direct' },
        { name: 'direct_helo', label: 'Nome HELO (igual ao PTR)', mono: true, placeholder: 'mail.exemplo.com', showIf: d => d.transport === 'direct' },
        { name: 'require_tls', type: 'switch', label: 'Exigir TLS (recusa servidores sem STARTTLS)', showIf: d => d.transport === 'direct' },
      ],
      onChange(d, h) {
        if (d.preset === lastPreset) return;
        lastPreset = d.preset;
        const p = mailPreset(d.preset); if (!p || d.transport !== 'relay') return;
        const put = (name, value) => { const e = h.el.querySelector(`[name="${name}"]`); if (e) e.value = value; };
        if (p.host) put('host', p.host);
        put('port', p.port); put('security', p.security); put('spf_include', p.spf_include);
      },
      async onSubmit(v) {
        const p = mailPreset(v.preset);
        const body = v.transport === 'relay'
          ? { transport: 'relay', preset: v.preset, relay: { host: v.host, port: +v.port || 587, security: v.security, user: v.user, spf_include: v.spf_include, spf_optional: p ? p.spf_optional : false } }
          : { transport: 'direct', direct: { ip: v.ip, helo: v.direct_helo, require_tls: !!v.require_tls } };
        if (v.transport === 'relay' && p && p.daily_limit && p.daily_limit < c.daily_limit) body.daily_limit = p.daily_limit;      // o teto do plano gratuito
        if (v.transport === 'relay' && v.password) body.smtp_password = v.password;
        await api('/mail/config', { method: 'PUT', body: JSON.stringify(body) });
        UI.toast('Transporte guardado.', { type: 'success' }); App.rerender();
      },
    });
  },
  'mail-identities': async () => {
    const c = await api('/mail/config', { force: true });
    UI.form({
      title: 'Remetentes', eyebrow: 'E-mail', icon: 'user', submitLabel: 'Guardar',
      intro: H.notice('Usa só endereços do domínio que assinas com DKIM. Um por linha, no formato <code>endereço | Nome</code>', 'info'),
      values: { list: MailActions.identityLines(c.identities), default_from: c.default_from },
      fields: [
        { name: 'list', label: 'Endereços permitidos', type: 'textarea', rows: 5, wide: true, required: true, mono: true },
        { name: 'default_from', label: 'Remetente por omissão', wide: true, required: true, type: 'email' },
      ],
      async onSubmit(v) {
        const identities = v.list.split('\n').map(l => l.trim()).filter(Boolean).map(l => { const [address, ...name] = l.split('|'); return { address: address.trim(), name: name.join('|').trim() }; });
        await api('/mail/config', { method: 'PUT', body: JSON.stringify({ identities, default_from: v.default_from }) });
        UI.toast('Remetentes guardados.', { type: 'success' }); App.rerender();
      },
    });
  },
  'mail-limits': async () => {
    const c = await api('/mail/config', { force: true });
    UI.form({
      title: 'Limites e retenção', eyebrow: 'E-mail', icon: 'gauge', submitLabel: 'Guardar', size: 'lg',
      values: { ...c },
      fields: [
        { name: 'retention_days', label: 'Dias que o conteúdo fica guardado', type: 'number', min: 1, max: 90, help: 'Depois, só ficam o assunto, o estado e o destinatário mascarado.' },
        { name: 'log_days', label: 'Dias que o registo fica guardado', type: 'number', min: 7, max: 730 },
        { name: 'max_size_kb', label: 'Tamanho máximo da mensagem (KB)', type: 'number', min: 16, max: 10240 },
        { name: 'max_attempts', label: 'Máximo de tentativas', type: 'number', min: 1, max: 20, help: 'Com espera crescente: 1 min, 5 min, 15 min, 1 h, 3 h, 6 h, 12 h.' },
        { name: 'rate_global_per_min', label: 'Limite global por minuto', type: 'number', min: 1, max: 6000 },
        { name: 'daily_limit', label: 'Limite diário', type: 'number', min: 1, max: 100000, help: 'Um teto protege a reputação do domínio se uma chave for abusada.' },
        { name: 'api_remote', type: 'switch', label: 'Aceitar pedidos de outros servidores', help: 'Desligado: só esta máquina fala com a API. Liga se o xdc-api estiver noutro servidor e limita os IPs em cada chave.' },
        { name: 'transactional_override', type: 'switch', label: 'Deixar o correio de segurança chegar a quem pediu para não receber', help: 'Só mensagens transacionais com a etiqueta security, e nunca a caixas inexistentes.' },
      ],
      async onSubmit(v) {
        await api('/mail/config', { method: 'PUT', body: JSON.stringify({ ...Object.fromEntries(['retention_days', 'log_days', 'max_size_kb', 'max_attempts', 'rate_global_per_min', 'daily_limit'].map(k => [k, +v[k]])), api_remote: !!v.api_remote, transactional_override: !!v.transactional_override }) });
        UI.toast('Definições guardadas.', { type: 'success' }); App.rerender();
      },
    });
  },
  'mail-dkim-gen': async () => {
    const c = await api('/mail/config', { force: true });
    const again = c.dkim_info.present;
    UI.form({
      title: again ? 'Gerar nova chave DKIM' : 'Gerar chave DKIM', eyebrow: 'E-mail', icon: 'key', submitLabel: 'Gerar', danger: again,
      intro: H.notice(again ? '<strong>A chave atual deixa de ser usada já.</strong> Até publicares o registo novo, o correio sai com uma assinatura que não verifica. Usa um seletor novo para trocar sem falhas.' : 'Cria uma chave RSA de 2048 bits. A parte privada fica cifrada neste servidor.', again ? 'warning' : 'info'),
      values: { selector: again ? c.dkim_info.selector + '2' : c.dkim_info.selector },
      fields: [{ name: 'selector', label: 'Seletor', mono: true, required: true, pattern: '[a-z0-9][a-z0-9-]{0,30}', patternMessage: 'Letras minúsculas, números e hífenes.', help: 'O registo fica em <code>seletor._domainkey.o-teu-dominio</code>.' }],
      async onSubmit(v) { await post('/mail/dkim/generate', { selector: v.selector }); UI.toast('Chave gerada. Publica o registo em Entregabilidade.', { type: 'success' }); Mail.check = null; App.rerender(); },
    });
  },
  'mail-dkim-toggle': async () => {
    const c = await api('/mail/config', { force: true });
    await api('/mail/config', { method: 'PUT', body: JSON.stringify({ dkim: { enabled: !c.dkim.enabled } }) });
    UI.toast(c.dkim.enabled ? 'Assinatura desligada.' : 'Assinatura ligada.', { type: 'success' }); App.rerender();
  },
  'mail-key-new': async () => {
    const { identities } = await api('/mail/keys', { force: true });
    UI.form({
      title: 'Nova chave', eyebrow: 'E-mail · Sites', icon: 'key', submitLabel: 'Criar chave', size: 'lg',
      values: { rate: 30 },
      fields: [
        { name: 'name', label: 'Nome do site', required: true, wide: true, maxlength: 60, placeholder: 'meu-site (exemplo.com)' },
        { type: 'section', label: 'Remetentes permitidos (nenhum marcado = só o remetente por omissão)' },
        ...identities.map((i, n) => ({ name: 'from_' + n, type: 'checkbox', label: esc(i.address) })),
        { name: 'rate', label: 'Mensagens por minuto', type: 'number', min: 1, max: 1000 },
        { name: 'ips', label: 'IPs permitidos (opcional, um por linha)', type: 'textarea', rows: 3, wide: true, mono: true, placeholder: '203.0.113.7\n198.51.100.0/24', help: 'Vazio = qualquer endereço. Recomendado quando o site tem IP fixo.' },
        { name: 'manage', type: 'checkbox', label: 'Pode gerir a lista de supressão (para ligar queixas e cancelamentos)' },
      ],
      async onSubmit(v) {
        const r = await post('/mail/keys', { name: v.name, rate_per_min: +v.rate || 30, from_addresses: identities.filter((_, n) => v['from_' + n]).map(i => i.address), ips: v.ips.split('\n').map(s => s.trim()).filter(Boolean), manage_suppressions: !!v.manage });
        setTimeout(() => MailActions.showSecret(r), 200); App.rerender();
      },
    });
  },
  'mail-key-edit': async el => {
    const { keys, identities } = await api('/mail/keys', { force: true });
    const k = keys.find(x => x.id === el.dataset.id); if (!k) return;
    UI.form({
      title: 'Editar chave', eyebrow: 'E-mail · Sites', icon: 'key', submitLabel: 'Guardar', size: 'lg',
      values: { name: k.name, rate: k.rate_per_min, ips: k.ips.join('\n'), manage: k.manage_suppressions, ...Object.fromEntries(identities.map((i, n) => ['from_' + n, k.from_addresses.includes(i.address)])) },
      fields: [
        { name: 'name', label: 'Nome do site', required: true, wide: true, maxlength: 60 },
        { type: 'section', label: 'Remetentes permitidos (nenhum marcado = só o remetente por omissão)' },
        ...identities.map((i, n) => ({ name: 'from_' + n, type: 'checkbox', label: esc(i.address) })),
        { name: 'rate', label: 'Mensagens por minuto', type: 'number', min: 1, max: 1000 },
        { name: 'ips', label: 'IPs permitidos (opcional, um por linha)', type: 'textarea', rows: 3, wide: true, mono: true },
        { name: 'manage', type: 'checkbox', label: 'Pode gerir a lista de supressão' },
      ],
      async onSubmit(v) {
        await api('/mail/keys/' + encodeURIComponent(k.id), { method: 'PATCH', body: JSON.stringify({ name: v.name, rate_per_min: +v.rate || 30, from_addresses: identities.filter((_, n) => v['from_' + n]).map(i => i.address), ips: v.ips.split('\n').map(s => s.trim()).filter(Boolean), manage_suppressions: !!v.manage }) });
        UI.toast('Chave atualizada.', { type: 'success' }); App.rerender();
      },
    });
  },
  'mail-key-revoke': async el => {
    if (!await UI.confirm({ title: 'Revogar a chave', message: `O site «${esc(el.dataset.name)}» deixa de conseguir enviar e-mail de imediato. Não se pode desfazer.`, confirmLabel: 'Revogar', danger: true, icon: 'lock' })) return;
    await post('/mail/keys/' + encodeURIComponent(el.dataset.id) + '/revoke'); UI.toast('Chave revogada.', { type: 'success' }); App.rerender();
  },
  'mail-key-delete': async el => {
    if (!await UI.confirm({ title: 'Apagar a chave', message: `A chave «${esc(el.dataset.name)}» desaparece da lista. O registo das mensagens que enviou mantém-se até expirar.`, confirmLabel: 'Apagar', danger: true, icon: 'trash' })) return;
    await api('/mail/keys/' + encodeURIComponent(el.dataset.id), { method: 'DELETE' }); UI.toast('Chave apagada.', { type: 'success' }); App.rerender();
  },
  'mail-check': () => { Mail.check = null; MailActions.runCheck(App.ctx); },
  'mail-dns-plan': async () => {
    const plan = await post('/mail/dns/plan', { tls_rpt: false });
    const label = { create: ['ok', 'Criar'], update: ['warn', 'Atualizar'], unchanged: ['mute', 'Já está certo'], skip: ['bad', 'Saltar'] };
    const rows = plan.entries.map(e => `<tr><td>${badge(label[e.action][0], label[e.action][1])}</td><td><code class="break">${esc(e.name)}</code></td><td>${e.before ? `<small class="muted">Antes</small><code class="break">${esc(e.before)}</code>` : ''}${e.action === 'skip' ? `<small>${esc(e.note)}</small>` : `<small class="muted">Depois</small><code class="break">${esc(e.value)}</code>`}</td></tr>`).join('');
    const h = UI.dialog({ title: 'Registos DNS a criar', eyebrow: 'E-mail · Cloudflare', icon: 'cloud', size: 'lg',
      body: `<p class="muted">Nada é apagado: o SPF existente é acrescentado, nunca substituído, e o DMARC que já exista fica como está. Zona <code>${esc(plan.zone)}</code></p><div class="table-wrap"><table class="mail-table"><thead><tr><th>Ação</th><th>Nome</th><th>Valor</th></tr></thead><tbody>${rows}</tbody></table></div>`,
      footer: `<button type="button" class="button" data-close>Cancelar</button><button type="button" class="button primary" data-ok ${plan.changes ? '' : 'disabled'}>${plan.changes ? 'Criar ' + plan.changes + ' registo(s)' : 'Nada a fazer'}</button>` });
    $('[data-ok]', h.el).onclick = async ev => {
      const b = ev.currentTarget; b.disabled = true; b.classList.add('is-busy');
      try { await post('/mail/dns/apply', { plan_id: plan.plan_id, tls_rpt: false }); h.close(true); UI.toast('Registos publicados. O DNS pode demorar alguns minutos a propagar.', { type: 'success' }); Mail.check = null; App.rerender(); }
      catch (e) { b.disabled = false; b.classList.remove('is-busy'); UI.toast(e.message, { type: 'error' }); }
    };
  },
  'mail-page': el => { Mail.filters.offset = Math.max(0, Mail.filters.offset + (+el.dataset.dir) * Mail.pageSize); App.rerender(); },
  'mail-msg-open': async el => {
    const r = await api('/mail/messages?q=' + encodeURIComponent(el.dataset.id) + '&limit=1', { force: true });
    const m = r.messages.find(x => x.id === el.dataset.id); if (!m) { UI.toast('Mensagem já não existe.', { type: 'warning' }); return; }
    const can = ['failed', 'bounced'].includes(m.status) && m.has_content, wait = m.status === 'queued';
    const h = UI.dialog({ title: m.subject, eyebrow: 'E-mail · Mensagem', icon: 'mail', size: 'lg',
      body: H.kv([['Estado', mailStatus(m.status)], ['Identificador', `<code>${esc(m.id)}</code>`], ['De', `<code>${esc(m.from)}</code>`], ['Para', esc(m.to)], ['Site', esc(m.key)], ['Categoria', m.category === 'notification' ? 'Notificação' : 'Transacional'],
        ['Etiquetas', m.tags.length ? m.tags.map(t => `<span class="chip">${esc(t)}</span>`).join(' ') : '—'], ['Criada', mailWhen(m.created)], ['Enviada', mailWhen(m.sent_at)], ['Tentativas', String(m.attempts)], ['Próxima tentativa', wait ? mailWhen(m.next_attempt) : '—'], ['Último erro', m.last_error ? esc(m.last_error) : '—'], ['Conteúdo', m.has_content ? 'Guardado, cifrado' : 'Já apagado']]),
      footer: `<button type="button" class="button" data-close>Fechar</button>${wait ? '<button type="button" class="button danger" data-cancel>Cancelar o envio</button>' : ''}${can ? '<button type="button" class="button primary" data-retry>Tentar de novo</button>' : ''}` });
    const act = (sel, path, ok) => { const b = $(sel, h.el); if (b) b.onclick = async () => { try { await post(`/mail/messages/${encodeURIComponent(m.id)}/${path}`); h.close(true); UI.toast(ok, { type: 'success' }); App.rerender(); } catch (e) { UI.toast(e.message, { type: 'error' }); } }; };
    act('[data-retry]', 'retry', 'Mensagem de novo na fila.'); act('[data-cancel]', 'cancel', 'Envio cancelado.');
  },
  'mail-supp-add': () => UI.form({
    title: 'Adicionar à lista de supressão', eyebrow: 'E-mail', icon: 'x-circle', submitLabel: 'Adicionar',
    values: { reason: 'manual' },
    fields: [{ name: 'address', label: 'Endereço', type: 'email', required: true, wide: true }, { name: 'reason', label: 'Motivo', type: 'select', wide: true, options: [{ value: 'manual', label: 'Manual' }, { value: 'complaint', label: 'Queixa (marcou como spam)' }, { value: 'hard_bounce', label: 'Caixa inexistente' }] }, { name: 'note', label: 'Nota (opcional)', wide: true, maxlength: 200 }],
    async onSubmit(v) { await post('/mail/suppressions', { address: v.address, reason: v.reason, note: v.note || '' }); UI.toast('Endereço adicionado.', { type: 'success' }); App.rerender(); },
  }),
  'mail-supp-del': async el => {
    if (!await UI.confirm({ title: 'Remover da lista de supressão', message: `Só o faças se tiveres a certeza de que o endereço existe e quer recebê-lo. Volta a poder receber correio: <code>${esc(el.dataset.address)}</code>`, confirmLabel: 'Remover', danger: true, icon: 'trash' })) return;
    await api('/mail/suppressions?address=' + encodeURIComponent(el.dataset.address), { method: 'DELETE' }); UI.toast('Endereço removido.', { type: 'success' }); App.rerender();
  },
  'mail-test': async el => {
    const to = $('#mail-test-to')?.value.trim(), from = $('#mail-test-from')?.value;
    if (!to || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(to)) { UI.toast('Indica um endereço de e-mail válido.', { type: 'warning' }); $('#mail-test-to')?.focus(); return; }
    el.disabled = true; el.classList.add('is-busy');
    try { Mail.test = await post('/mail/test', { to, from_address: from }); } catch (e) { UI.toast(e.message, { type: 'error' }); el.disabled = false; el.classList.remove('is-busy'); return; }
    await App.rerender();
  },
});

MailActions.showSecret = r => {
  const sample = `Authorization: Bearer ${r.secret}`;
  UI.dialog({ title: 'Chave criada', eyebrow: 'E-mail · Sites', icon: 'key', size: 'lg',
    body: H.notice('<strong>Copia a chave agora.</strong> Por segurança só é mostrada esta vez; depois só ficam os primeiros caracteres. Guarda-a nas variáveis de ambiente do servidor do site, nunca no navegador.', 'warning')
      + `<div class="copy-field"><input readonly value="${esc(r.secret)}" aria-label="Chave de API" class="mono"><button type="button" class="button primary" data-copy="${esc(r.secret)}">${icon('copy')}Copiar</button></div>`
      + `<h3 class="mail-sub">Como usar</h3><pre class="code">${esc(sample)}\nPOST ${esc(location.origin)}/api/mail/v1/send</pre>`,
    footer: '<button type="button" class="button primary" data-close>Já guardei a chave</button>' });
};

/* o submit do formulário de teste (Enter) faz o mesmo que o botão */
document.addEventListener('submit', e => { const f = e.target.closest?.('[data-mail-form]'); if (f) { e.preventDefault(); $('[data-action="mail-test"]', f)?.click(); } });
