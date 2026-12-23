/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:a4b95be4035bbbcf - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* «Pôr o servidor pronto»: assistente por passos (retomável), pontuação na Visão geral, vigia externo (Definições → Alertas),
   restauro de teste automático (Definições → Backups) e DNS local (Rede e firewall → DNS local).
   Cada «Fazer agora» usa as rotas que já existem no painel, com as proteções delas, e pede sempre confirmação. */

const READY_TONE = { ok: ['ok', 'Feito', 'check-circle'], todo: ['warn', 'Por fazer', 'warning'], manual: ['info', 'Confirmar', 'help'], unknown: ['mute', 'Sem leitura', 'help'], na: ['mute', 'Não se aplica', 'minus'] };
const readyState = s => s.skipped ? ['mute', 'Saltado', 'chevrons-left'] : (READY_TONE[s.status] || READY_TONE.unknown);
const agoDays = t => t ? fmt.ago(t) : '—';
const daysAgo = n => !n ? 'hoje' : n === 1 ? 'ontem' : `há ${n} dias`;          // nunca «há 0 dias»

const Ready = {
  tone: part => part.done >= part.total ? 'ok' : 'warn',
  /** Faixa da Visão geral: «Servidor pronto: X de Y», o vigia externo e o último restauro testado. */
  strip(s) {
    if (!s || !s.total) return '';
    // o que conta é o obrigatório; o recomendado aparece ao lado, sem alarme
    const req = s.required || s, rec = s.recommended, pct = req.total ? Math.round(100 * req.done / req.total) : 100, tone = Ready.tone(req);
    const hb = s.heartbeat, rt = s.restore;
    const hbText = !hb || !hb.mode ? badge('warn', 'Desligado') : hb.level === 'ok' ? badge('ok', 'A vigiar') : hb.level === 'pending' ? badge('info', 'A ligar') : badge('bad', 'Sem sinal');
    const rtText = !rt || !rt.last ? badge('warn', 'Nunca testado') : `${rt.ok ? badge(rt.stale ? 'warn' : 'ok', 'OK') : badge('bad', 'Falhou')} <small class="muted">${daysAgo(rt.days)}</small>`;
    const next = (s.pending || []).map(p => `<a class="chip" href="#ready/${esc(p.id)}">${esc(p.title)}</a>`).join('');
    return `<section class="panel ready-strip"><a class="ready-score ${tone}" href="#ready" aria-label="Obrigatório: ${req.done} de ${req.total}"><small>Obrigatório feito</small><strong><span data-tween>${req.done}</span> de ${req.total}</strong><span class="sb-meter ${tone}"><i data-w="${pct}"></i></span>${rec?.total ? `<small>Recomendado: ${rec.done} de ${rec.total}</small>` : ''}</a>`
      + `<div class="ready-facts"><div><small>Vigia externo</small><span>${hbText}</span></div><div><small>Último restauro testado</small><span>${rtText}</span></div></div>`
      + `<div class="ready-next">${next ? `<small>A seguir</small><div class="row wrap">${next}</div>` : `<small>Tudo feito</small><p class="muted">O servidor cumpre todos os passos que escolheste.</p>`}</div>`
      + `<a class="button sm" href="#ready">${icon('shield-check')}${s.done < s.total ? 'Continuar' : 'Rever'}</a></section>`;
  },
  async load(ctx) {
    try { ctx.state.ready = await api('/ready/summary', { force: true }); } catch { ctx.state.ready = null; }
  },
};

/* ---------------- página do assistente ---------------- */
Pages.ready = {
  title: 'Servidor pronto',
  async render(ctx) {
    const data = await api('/ready', { force: true });
    data.steps = [...data.steps.filter(s => s.required), ...data.steps.filter(s => !s.required)];      // o obrigatório primeiro, também no «Seguinte»
    const pick = data.steps.some(s => s.id === ctx.id) ? ctx.id : (ctx.state.pick && data.steps.some(s => s.id === ctx.state.pick) ? ctx.state.pick : data.current || data.steps[0].id);
    ctx.state = { data, pick };
    return Pages.ready.html(ctx);
  },
  html(ctx) {
    const { data, pick } = ctx.state, sc = data.score, req = sc.required, rec = sc.recommended;
    const share = p => p.total ? Math.round(100 * p.done / p.total) : 100;
    const step = data.steps.find(s => s.id === pick) || data.steps[0], idx = data.steps.indexOf(step);
    const item = s => { const i = data.steps.indexOf(s), [tone, label] = readyState(s); return `<button type="button" class="ready-item ${s.id === step.id ? 'active' : ''} ${tone}" data-action="ready-pick" data-id="${esc(s.id)}" ${s.id === step.id ? 'aria-current="step"' : ''}><span class="ready-dot ${tone}">${s.status === 'ok' ? icon('check') : `<b>${i + 1}</b>`}</span><span><strong>${esc(s.title)}</strong><small>${esc(label)}</small></span></button>`; };
    const list = [['Obrigatório', data.steps.filter(s => s.required)], ['Recomendado', data.steps.filter(s => !s.required)]].filter(([, rows]) => rows.length)
      .map(([title, rows]) => `<h2 class="ready-group">${title}</h2>${rows.map(item).join('')}`).join('');
    const [tone, label] = readyState(step), act = step.action;
    const doIt = act && step.status !== 'ok' && step.status !== 'na' ? `<button type="button" class="button primary" data-action="ready-do" data-id="${esc(step.id)}">${icon(act.kind === 'link' ? 'arrow-right' : act.kind === 'confirm' ? 'check' : act.kind === 'recheck' ? 'refresh' : 'zap')}${esc(act.kind === 'link' ? act.label : act.kind === 'confirm' || act.kind === 'recheck' ? act.label : 'Fazer agora: ' + act.label)}</button>` : '';
    const skip = step.status === 'ok' || step.status === 'na' ? '' : step.skipped ? H.btn('Retomar este passo', 'ready-skip', 'refresh', '', `data-id="${esc(step.id)}" data-skip="0"`) : H.btn('Saltar', 'ready-skip', 'chevrons-left', 'ghost', `data-id="${esc(step.id)}" data-skip="1"`);
    const nav = `<div class="row">${idx > 0 ? `<button type="button" class="button sm ghost" data-action="ready-pick" data-id="${esc(data.steps[idx - 1].id)}">${icon('arrow-left')}Anterior</button>` : ''}<span class="spacer"></span>${idx < data.steps.length - 1 ? `<button type="button" class="button sm ghost" data-action="ready-pick" data-id="${esc(data.steps[idx + 1].id)}">Seguinte${icon('arrow-right')}</button>` : ''}</div>`;
    const confirm = act?.confirm?.length ? `<div class="ready-plan"><small>O que acontece quando carregas em «Fazer agora»</small><ul>${act.confirm.map(c => `<li>${esc(c)}</li>`).join('')}</ul></div>` : '';
    return H.head('Pôr o servidor pronto', 'Passo a passo, o que falta para este servidor ficar seguro e autónomo. Cada passo mostra o estado real; nada é aplicado sem confirmares. Podes sair e voltar: o painel lembra-se de onde ficaste.', H.btn('Verificar de novo', 'ready-refresh', 'refresh'))
      + `<div class="statusbar panel"><div class="sb-item"><small>Obrigatório</small><strong class="${Ready.tone(req)}">${req.done} de ${req.total}</strong><span class="sb-meter ${Ready.tone(req)}"><i data-w="${share(req)}"></i></span></div><div class="sb-item"><small>Recomendado</small><strong>${rec.done} de ${rec.total}</strong><span class="sb-meter"><i data-w="${share(rec)}"></i></span></div><div class="sb-item"><small>Saltados</small><strong>${sc.skipped}</strong><span class="sb-sub">por escolha tua</span></div><div class="sb-item"><small>Não se aplicam</small><strong>${sc.na}</strong><span class="sb-sub">neste sistema</span></div></div>`
      + `<div class="row-wrap top"><nav class="panel side-col ready-list" aria-label="Passos">${list}</nav>`
      + `<section class="panel grow pad stack ready-detail"><div class="row wrap"><div class="grow2"><small class="muted">Passo ${idx + 1} de ${data.steps.length}</small><h2>${esc(step.title)}</h2></div>${badge(tone, label)}</div>`
      + `<div class="ready-why">${icon('warning')}<div><strong>Porque importa</strong><p>${esc(step.risk)}</p></div></div>`
      + `<div class="ready-now">${icon(step.status === 'ok' ? 'check-circle' : 'info')}<div><strong>Estado agora</strong><p>${esc(step.detail)}</p></div></div>`
      + (step.help ? `<div class="ready-help">${icon('help')}<div><strong>Como fazer</strong><p>${esc(step.help)}</p></div></div>` : '')
      + confirm + `<div class="row wrap">${doIt}${skip}</div>${nav}</section></div>`;
  },
};

async function readyRun(step) {
  const act = step.action;
  if (!act) return;
  if (act.kind === 'link') { App.go(act.href.replace(/^#/, '')); return; }
  if (act.kind === 'recheck') { App.rerender(); return; }
  if (act.kind === 'action') { await ACTIONS[act.name === 'backup-key' ? 'bk-key' : act.name]?.(); return; }
  if (act.kind === 'confirm') {
    const ok = await UI.confirm({ title: step.title, icon: 'power', confirmLabel: 'Confirmo', message: `<p>Confirmas que <strong>testaste</strong> e que o servidor volta a arrancar sozinho depois de lhe faltar a energia?</p><p class="muted">${esc(step.help || '')}</p>`, action: () => post('/ready/confirm', { id: step.id, confirmed: true }) });
    if (ok) { UI.toast('Confirmado.', { type: 'success' }); App.rerender(); }
    return;
  }
  if (act.kind === 'ssh-key') {
    UI.form({
      title: 'Adicionar a tua chave SSH', icon: 'key', submitLabel: 'Autorizar a chave',
      intro: `<p class="muted">No teu computador, mostra a chave pública com <code>cat ~/.ssh/id_ed25519.pub</code> (se não existir, cria-a com <code>ssh-keygen -t ed25519</code>). Cola a linha inteira. Só a parte pública sai do teu computador.</p>`,
      fields: [{ name: 'user', label: 'Utilizador do servidor', type: 'select', wide: true, options: act.users.map(u => ({ value: u, label: u })) },
        { name: 'key', label: 'Chave pública', type: 'textarea', rows: 4, mono: true, wide: true, required: true, placeholder: 'ssh-ed25519 AAAA… eu@portatil' }],
      async onSubmit(v) { await post('/ops/access/keys', { user: v.user, key: v.key.trim() }); UI.toast('Chave autorizada. Testa já num terminal novo: ssh ' + v.user + '@servidor', { type: 'success' }); App.rerender(); },
    });
    return;
  }
  if (act.kind === 'api') {
    await operation({
      title: act.label, icon: 'shield-check', confirmLabel: 'Fazer agora', danger: ['ssh', 'firewall', 'dns'].includes(step.id),
      message: `<p>${esc(step.risk)}</p>`, details: (act.confirm || []).map(esc),
      request: async () => { if (act.schedule) await post('/backup/restore-test', { enabled: true, every: 'monthly', day: 1, weekday: 6, at: '05:00' }); return post(act.path, act.body); },
      success: 'Feito.',
    });
  }
}

Object.assign(ACTIONS, {
  'ready-pick': el => { const ctx = App.ctx; if (!ctx?.state?.data) return; ctx.state.pick = el.dataset.id; history.replaceState(null, '', '#ready/' + el.dataset.id); patchInto($('#content'), Pages.ready.html(ctx)); post('/ready/visit', { id: el.dataset.id }).catch(() => {}); },
  'ready-refresh': () => App.rerender(),
  'ready-do': async el => { const step = App.ctx?.state?.data?.steps.find(s => s.id === el.dataset.id); if (step) { try { await readyRun(step); } catch (e) { UI.toast(e.message, { type: 'error' }); } } },
  'ready-skip': async el => { await post('/ready/skip', { id: el.dataset.id, skip: el.dataset.skip === '1' }); UI.toast(el.dataset.skip === '1' ? 'Passo saltado. Podes retomá-lo quando quiseres.' : 'Passo retomado.', { type: 'success' }); App.rerender(); },
});

/* ---------------- Definições → Alertas: vigia externo ---------------- */
const Heartbeat = {
  html(hb) {
    if (!hb || hb.error) return `<section class="panel pad stack"><h2>Vigia externo</h2>${H.notice(esc(hb?.error || 'Sem informação.'), 'warning')}</section>`;
    const rt = hb.runtime || {}, on = !!hb.mode;
    const state = !on ? badge('warn', 'Desligado') : hb.level === 'ok' ? badge('ok', 'A vigiar') : hb.level === 'pending' ? badge('info', 'À espera do primeiro sinal') : badge('bad', 'Os sinais não chegam');
    const intro = `<div class="row"><div class="grow2"><h2>Vigia externo (servidor em baixo)</h2><p class="muted">Se faltar a luz ou a internet, o servidor não consegue avisar ninguém. Um vigia fora de casa recebe um sinal deste servidor a cada minuto e avisa-te quando os sinais param, e outra vez quando voltam.</p></div>${state}</div>`;
    if (on) {
      const where = hb.mode === 'worker' ? `Cloudflare Worker · <code>${esc(hb.url || '')}</code>` : `Serviço externo · <code>${esc(hb.service || '')}</code>`;
      return `<section class="panel pad stack">${intro}${kvRows([['Onde', where], ['Avisa ao fim de', hb.mode === 'worker' ? `${hb.minutes} minutos sem sinal (pelo Telegram)` : 'o prazo definido no serviço'], ['Último sinal recebido', rt.last_ok ? fmt.ago(rt.last_ok) : '—'], rt.last_error ? ['Último erro', `<span class="bad">${esc(rt.last_error)}</span> (${rt.failures} seguido(s))`] : null, ['Teste enviado', hb.tested ? fmt.ago(hb.tested) : 'ainda não']])}`
        + `<div class="row wrap">${H.btn('Enviar teste', 'hb-test', 'bell', 'primary')}${hb.mode === 'worker' ? H.btn('O que o vigia vê', 'hb-remote', 'eye') + H.btn('Atualizar o vigia', 'hb-worker', 'refresh', '', `data-zone="${esc(hb.zone || '')}" data-minutes="${hb.minutes}"`) : ''}${H.btn('Desligar', 'hb-off', 'power', 'danger')}</div>`
        + (hb.mode === 'worker' ? `<p class="set-note">Para não gastar o limite gratuito do Workers KV, o Worker regista o sinal no máximo de 2 em 2 minutos: o aviso chega entre ${hb.minutes} e ${hb.minutes + 3} minutos depois de o servidor se calar. Se mudares o token ou o chat do Telegram, carrega em «Atualizar o vigia».</p>` : '')
        + '</section>';
    }
    const zones = hb.zones || [];
    const worker = zones.length
      ? `<form class="form-grid" id="hb-worker-form"><label class="field">Conta Cloudflare (do domínio)<select name="zone">${zones.map(z => `<option value="${esc(z)}">${esc(z)}</option>`).join('')}</select></label><label class="field">Avisar ao fim de (minutos sem sinal)<input name="minutes" type="number" min="5" max="120" value="5"></label></form>`
        + (hb.telegram_ready ? '' : H.notice('O Worker avisa pelo Telegram: liga primeiro o Telegram nesta página (acima) e guarda.', 'warning'))
        + `<div class="row wrap">${H.btn('Verificar permissões do token', 'hb-perms', 'key')}${H.btn('Criar o vigia', 'hb-worker', 'cloud', 'primary', hb.telegram_ready ? '' : 'disabled')}</div><div id="hb-perms-out"></div>`
      : H.notice('Liga um domínio à Cloudflare (com token) em Domínios e SSL para o painel criar o Worker. Entretanto podes usar um serviço por endereço (abaixo).', 'info');
    return `<section class="panel pad stack">${intro}<h3>Opção recomendada: Cloudflare Worker (gratuito)</h3><p class="muted">O painel cria um Worker na tua conta Cloudflare com o token que já guardou. O servidor assina cada sinal (HMAC), por isso ninguém o consegue imitar. O token do bot do Telegram vai para o Worker como segredo cifrado.</p>${worker}`
      + `<h3>Alternativa: serviço por endereço</h3><p class="muted">Healthchecks.io, Uptime Kuma (noutro sítio), Better Stack… Cria lá uma verificação de 1 minuto, copia o endereço de «ping» e cola-o aqui. É o serviço que te avisa.</p><form class="form-grid" id="hb-url-form"><label class="field wide">Endereço de ping<input name="url" class="mono" placeholder="https://hc-ping.com/…" autocomplete="off"></label></form><div class="row wrap">${H.btn('Guardar e enviar o primeiro sinal', 'hb-url', 'check')}</div></section>`;
  },
};
{
  const baseAlerts = SettingsTabs.alertas;
  SettingsTabs.alertas = async function (ctx) {
    const [html, hb] = await Promise.all([baseAlerts.call(this, ctx), api('/heartbeat', { force: true }).catch(e => ({ error: e.message }))]);
    return html + Heartbeat.html(hb);
  };
}
Object.assign(ACTIONS, {
  'hb-perms': async () => {
    const f = $('#hb-worker-form'), out = $('#hb-perms-out');
    out.innerHTML = H.skeleton();
    try {
      const r = await api('/heartbeat/permissions?zone=' + encodeURIComponent(f.zone.value), { force: true });
      out.innerHTML = `<div class="kv-list">${r.rows.map(x => `<div><span>${esc(x.permission)}</span><strong>${x.ok ? badge('ok', 'Tem') : badge('bad', 'Falta')}${x.detail ? `<small>${esc(x.detail)}</small>` : ''}</strong></div>`).join('')}</div>` + (r.help ? H.notice(esc(r.help), 'warning') : H.notice('O token tem tudo o que o vigia precisa.', 'success'));
    } catch (e) { out.innerHTML = H.notice(esc(e.message), 'danger'); }
  },
  'hb-worker': async el => {
    const f = $('#hb-worker-form'), zone = el.dataset.zone || f?.zone.value, minutes = Number(el.dataset.minutes || f?.minutes.value) || 5;
    await operation({ title: el.dataset.zone ? 'Atualizar o vigia externo' : 'Criar o vigia externo', icon: 'cloud', confirmLabel: el.dataset.zone ? 'Atualizar' : 'Criar',
      message: `<p>O painel cria (ou atualiza) na conta Cloudflare de <strong>${esc(zone)}</strong>:</p>`,
      details: ['Um espaço Workers KV que guarda a hora do último sinal.', 'Um Worker com o código do vigia e, como segredos cifrados, a chave de assinatura e o token do bot do Telegram.', 'Uma verificação de minuto a minuto (Cron Trigger): ao fim de ' + minutes + ' minutos sem sinal envia-te um aviso pelo Telegram, e outro quando o servidor voltar.', 'Tudo dentro do plano gratuito dos Workers.'].map(esc),
      request: () => post('/heartbeat/worker', { zone, minutes }) });
  },
  'hb-url': async () => {
    const url = $('#hb-url-form').url.value.trim();
    if (!url) { UI.toast('Cola o endereço de ping.', { type: 'warning' }); return; }
    try { await post('/heartbeat/url', { url }); UI.toast('Vigia ligado: o primeiro sinal foi recebido.', { type: 'success' }); App.rerender(); } catch (e) { UI.toast(e.message, { type: 'error', title: 'Vigia externo' }); }
  },
  'hb-test': async () => { try { const r = await post('/heartbeat/test'); UI.toast(r.detail, { type: 'success', title: 'Vigia externo' }); App.rerender(); } catch (e) { UI.toast(e.message, { type: 'error', title: 'Teste falhou' }); } },
  'hb-remote': async () => {
    try {
      const r = await api('/heartbeat/remote', { force: true });
      UI.dialog({ title: 'O que o vigia vê', icon: 'eye', size: 'sm', body: kvRows([['Último sinal registado', r.last ? fmt.date(r.last) + ` (${fmt.ago(r.last)})` : '—'], ['Estado', r.down ? badge('bad', 'Servidor dado como em baixo') : badge('ok', 'Servidor a responder')], ['Avisa ao fim de', `${r.minutes} minutos`]]) + '<p class="set-note">O Worker só regista o sinal de 2 em 2 minutos (limite gratuito do KV): uma diferença até 2 minutos é normal.</p>' });
    } catch (e) { UI.toast(e.message, { type: 'error', title: 'Vigia externo' }); }
  },
  'hb-off': () => operation({ title: 'Desligar o vigia externo', icon: 'power', danger: true, confirmLabel: 'Desligar', message: 'O servidor deixa de enviar sinais. Se for um Worker, o painel apaga-o (e o espaço KV) da Cloudflare.', request: () => api('/heartbeat', { method: 'DELETE' }) }),
});

/* ---------------- Definições → Backups: restauro de teste automático ---------------- */
const RestoreTest = {
  html(d) {
    if (!d || d.error) return `<section class="panel pad stack"><h2>Restauro de teste automático</h2>${H.notice(esc(d?.error || 'Sem informação.'), 'warning')}</section>`;
    const s = d.summary, c = d.config, last = d.last;
    const line = !s.last ? `${badge('warn', 'Nunca testado')} Ainda não se provou que as cópias se recuperam.` : `Último restauro testado: <strong>${daysAgo(s.days)}</strong>,${s.ok ? badge(s.stale ? 'warn' : 'ok', 'OK') : badge('bad', 'falhou')}`;
    const opts = (list, v) => list.map(([k, l]) => `<option value="${k}" ${String(k) === String(v) ? 'selected' : ''}>${l}</option>`).join('');
    const form = `<form class="form-grid" id="rt-form"><label class="field">Quando<select name="every">${opts([['monthly', 'Todos os meses'], ['weekly', 'Todas as semanas']], c.every)}</select></label><label class="field">Dia do mês<select name="day">${opts(Array.from({ length: 28 }, (_, i) => [i + 1, i + 1]), c.day)}</select></label><label class="field">Dia da semana<select name="weekday">${opts(WEEKDAYS.map((w, i) => [i, w]), c.weekday)}</select></label><label class="field">Hora<input name="at" type="time" value="${esc(c.at)}"></label></form>`;
    const report = last ? `<details class="clean-list" ${last.ok ? '' : 'open'}><summary>Relatório de ${fmt.date(last.time)} · ${Math.round(last.seconds)} s</summary>${last.error ? H.notice(esc(last.error), 'danger') : ''}${(last.tasks || []).map(t => `<div class="rt-task"><strong>${esc(t.task)}</strong> ${t.ok === null ? badge('mute', 'sem cópias') : t.ok ? badge('ok', 'OK') : badge('bad', 'falhou')}<small class="muted">${t.snapshot ? `cópia ${esc(t.snapshot)} · ${esc(t.destination || '')} · ${t.mode === 'sample' ? 'amostra' : 'cópia inteira'} · ${t.files || 0} ficheiros (${fmt.bytes(t.bytes || 0)}) · SHA-256 igual ao original: ${t.hashes_matched || 0}/${t.hashes_compared || 0}` : ''}</small>`
      + ((t.databases || []).length ? `<ul>${t.databases.map(b => `<li><code>${esc(b.database)}</code> (${esc(b.engine)}) ${b.ok === null ? badge('mute', 'motor ausente') : b.ok ? badge('ok', `${b.tables} tabelas · ${b.rows} linhas`) : badge('bad', 'falhou')}${b.detail ? ` <small class="muted">${esc(b.detail)}</small>` : ''}</li>`).join('')}</ul>` : '')
      + ((t.problems || []).length ? `<ul class="bad">${t.problems.slice(0, 8).map(p => `<li>${esc(p)}</li>`).join('')}</ul>` : '') + '</div>').join('')}</details>` : '';
    return `<section class="panel pad stack"><div class="row wrap"><div class="grow2"><h2>Restauro de teste automático</h2><p class="muted">Recupera a cópia mais recente de cada tarefa numa pasta temporária, confere ficheiros, tamanhos e somas SHA-256, carrega cada base de dados numa base temporária <code>xdc_restore_test_*</code> e conta as linhas. No fim apaga tudo e guarda o relatório; se falhar, envia um alerta.</p></div>${switchBtn(c.enabled, 'rt-toggle', 'aria-label="Restauro de teste agendado"')}</div>`
      + `<p>${line}${s.enabled && s.next ? ` <small class="muted">· próximo ${fmt.date(s.next)}</small>` : ''}</p>${form}`
      + `<div class="row wrap">${H.btn('Guardar agenda', 'rt-save', 'check')}${H.btn(d.running ? 'A testar…' : 'Testar agora', 'rt-run', 'play', 'primary', d.running ? 'disabled' : '')}</div>${report}</section>`;
  },
};
{
  const baseBackups = SettingsTabs.backups;
  SettingsTabs.backups = async function (ctx) {
    const [html, rt] = await Promise.all([baseBackups.call(this, ctx), api('/backup/restore-test', { force: true }).catch(e => ({ error: e.message }))]);
    return html + RestoreTest.html(rt);
  };
}
const rtBody = () => { const f = $('#rt-form'); return { enabled: $('[data-action="rt-toggle"]').classList.contains('on'), every: f.every.value, day: Number(f.day.value), weekday: Number(f.weekday.value), at: f.at.value || '05:00' }; };
Object.assign(ACTIONS, {
  'rt-toggle': el => { const on = !el.classList.contains('on'); el.classList.toggle('on', on); el.setAttribute('aria-checked', on); },
  'rt-save': async () => { await post('/backup/restore-test', rtBody()); UI.toast('Agenda do restauro de teste guardada.', { type: 'success' }); App.rerender(); },
  'rt-run': () => operation({ title: 'Restauro de teste', icon: 'refresh', confirmLabel: 'Testar agora', message: '<p>Para cada tarefa, a cópia mais recente é recuperada à parte e conferida. Nada do servidor é substituído.</p>', details: ['Ficheiros numa pasta temporária (se a cópia inteira não couber, as bases de dados e uma amostra).', 'Bases de dados em bases temporárias xdc_restore_test_*, apagadas no fim.', 'Pode demorar e gastar tráfego se a cópia estiver só na nuvem.'].map(esc), request: () => post('/backup/restore-test/run', {}) }),
});

/* ---------------- Rede e firewall → DNS local ---------------- */
NET_TABS.push(['dns', 'DNS local', 'globe']);
const LocalDns = {
  data: null, loading: false,
  async load(check = false) {
    if (LocalDns.loading) return; LocalDns.loading = true;
    try { LocalDns.data = await api('/localdns' + (check ? '?check=1' : ''), { force: true }); } catch (e) { LocalDns.data = { error: e.message }; } finally { LocalDns.loading = false; }
    const box = $('#net-tab'); if (box && App.ctx?.page === 'network' && App.ctx.state.tab === 'dns') patchInto(box, NetTabs.dns(App.ctx.state));
  },
};
NetTabs.dns = () => {
  const d = LocalDns.data;
  if (!d) { LocalDns.load(); return H.skeleton(); }
  if (d.error) return H.notice(esc(d.error), 'danger');
  if (!d.supported) return `<section class="panel">${H.empty('DNS local disponível em Linux', d.summary, 'globe')}</section>`;
  const f = d.facts, ts = f.tailscale || {}, chk = d.last_check;
  const tone = { ok: 'ok', bad: 'bad', todo: 'warn' }[d.level] || 'mute';
  const rows = chk ? `<div class="kv-list">${chk.rows.map(r => `<div><span>${esc(r.label)}</span><strong>${r.ok ? badge('ok', 'OK') : badge(r.required === false ? 'warn' : 'bad', 'Falhou')}${r.detail?.ms != null ? ` <small class="muted">${r.detail.ms} ms${r.detail.rcode ? ' · ' + esc(r.detail.rcode) : ''}</small>` : ''}</strong></div>`).join('')}</div><p class="set-note">Verificado ${fmt.ago(chk.time)}.</p>` : '<p class="muted">Ainda sem verificação.</p>';
  return `<section class="panel pad stack"><div class="row wrap"><div class="grow2"><h2>DNS local (unbound)</h2><p class="muted">O servidor passa a encontrar os nomes sozinho: pergunta diretamente aos servidores da internet, confirma as respostas com DNSSEC (não aceita respostas falsificadas) e guarda-as em cache. Escuta só em 127.0.0.1 e ::1, por isso ninguém de fora o pode usar.</p></div>${badge(tone, d.level === 'ok' ? 'Ativo' : d.level === 'bad' ? 'Com problemas' : 'Por instalar')}</div>`
    + H.notice(esc(d.summary), d.level === 'ok' ? 'success' : d.level === 'bad' ? 'danger' : 'warning')
    + kvRows([['DNS atual do servidor', `<code>${esc((d.upstream || []).join(', ') || '—')}</code>`], ['Quem gere o DNS', { resolved: 'systemd-resolved', networkmanager: 'NetworkManager', file: 'ficheiro /etc/resolv.conf' }[d.mode] || '—'], ['unbound', f.installed ? (f.active ? 'instalado e a correr' : 'instalado, parado') : 'não instalado'], ['Tailscale', ts.present ? `${ts.running ? 'ligado' : 'parado'}${ts.suffix ? ` · <code>${esc(ts.suffix)}</code>` : ''}${ts.accept_dns === true ? ' · gere o DNS do servidor' : ts.accept_dns === false ? ' · não gere o DNS' : ''}` : 'não instalado']])
    + (d.conflicts?.length ? H.notice('A porta 53 já está ocupada por ' + esc(d.conflicts.map(c => c.process || '?').join(', ')) + '. Desliga esse serviço antes.', 'danger') : '')
    + (ts.present ? `<p class="set-note">Com o Tailscale, os nomes <code>*.ts.net</code> continuam a funcionar: o unbound encaminha-os para <code>100.100.100.100</code>. O Tailscale deixa de reescrever o DNS do servidor (accept-dns=false); a VPN continua igual.</p>` : '')
    + `<h3>Verificação</h3>${rows}<div class="row wrap">${H.btn('Verificar agora', 'dns-check', 'refresh')}${d.applied ? H.btn('Reverter', 'dns-revert', 'arrow-left', 'danger') : H.btn('Instalar o DNS local', 'dns-apply', 'download', 'primary', d.conflicts?.length || !d.apt ? 'disabled' : '')}</div>`
    + (!d.applied && d.plan?.length ? `<div class="ready-plan"><small>O que «Instalar» faz, por esta ordem</small><ol>${d.plan.map(p => `<li>${esc(p)}</li>`).join('')}</ol></div>` : '') + '</section>';
};
Object.assign(ACTIONS, {
  'dns-check': async () => { UI.toast('A verificar o DNS…', { type: 'info' }); await LocalDns.load(true); },
  'dns-apply': () => operation({ title: 'Instalar o DNS local', icon: 'globe', danger: true, confirmLabel: 'Instalar', message: '<p>O DNS do servidor muda. Cada passo é verificado antes do seguinte e, se a verificação final falhar, tudo volta atrás sozinho.</p>', details: (LocalDns.data?.plan || []).map(esc), request: () => post('/localdns/apply', { confirm: true }) }).then(() => { LocalDns.data = null; }),
  'dns-revert': () => operation({ title: 'Reverter o DNS local', icon: 'arrow-left', danger: true, confirmLabel: 'Reverter', message: '<p>O servidor volta ao DNS que tinha antes (incluindo o Tailscale a gerir o DNS, se era o caso). O unbound é parado mas fica instalado.</p>', request: () => post('/localdns/revert', { confirm: true }) }).then(() => { LocalDns.data = null; }),
});
