/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:f8b832796efa1479 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* Administração: utilizadores e 2FA, alertas (email e Telegram), backups agendados com restauro e cópia externa,
   criação de containers e stacks Compose, utilizadores de bases de dados. */

const ROLE_LABEL = { admin: ['info', 'Administrador'], operator: ['ok', 'Operador'], viewer: ['mute', 'Só leitura'] };
const ROLE_HELP = { admin: 'Tudo, incluindo utilizadores, firewall, segredos e atualizações do painel.', operator: 'Deploys, serviços, bases de dados, containers e domínios. Sem utilizadores, firewall nem definições.', viewer: 'Consulta tudo; não pode alterar nada.' };
const linesOf = s => String(s || '').split('\n').map(x => x.trim()).filter(Boolean);
const secretBox = (label, value) => `<div class="secret"><small class="muted">${esc(label)}</small><div class="copy-field"><input value="${esc(value)}" readonly aria-label="${esc(label)}"><button type="button" class="button" data-copy="${esc(value)}">${icon('copy')}Copiar</button></div></div>`;

/* ---------------- settings sections ---------------- */
SETTINGS.splice(5, 0, ['utilizadores', 'Utilizadores e 2FA', 'users'], ['alertas', 'Alertas', 'bell'], ['backups', 'Backups', 'database']);

Object.assign(SettingsTabs, {
  async utilizadores() {
    const me = await api('/auth/me', { force: true });
    const [users, pol] = me.role === 'admin' ? await Promise.all([api('/users', { force: true }), api('/security/2fa-policy', { force: true }).catch(() => null)]) : [[], null];
    App.me = me;
    // 0.9 · exigir 2FA: a quem liga a regra pede-se o 2FA primeiro (o servidor recusa), para ninguém ficar fora do painel
    const policy = pol ? `<section class="panel pad stack"><div class="row"><div class="grow2"><h2>Exigir verificação em dois passos</h2><p class="muted">Quem a regra abranger e ainda não tiver 2FA entra, mas só pode ativá-lo (ou sair) até o fazer.${pol.without.length ? ` Hoje sem 2FA: <strong>${pol.without.map(esc).join(', ')}</strong>.` : ' Todas as contas já têm 2FA.'}</p></div></div>`
      + `<div class="button-group" role="group" aria-label="Exigir 2FA">${[['off', 'Não exigir'], ['admins', 'Administradores'], ['all', 'Todas as contas']].map(([v, l]) => `<button type="button" aria-pressed="${pol.policy === v}" class="${pol.policy === v ? 'active' : ''}" data-action="2fa-policy" data-policy="${v}" ${v !== 'off' && !me.totp_enabled ? 'disabled title="Ativa primeiro o 2FA na tua conta"' : ''}>${l}</button>`).join('')}</div></section>` : '';
    return `<section class="panel pad stack"><div class="row"><div class="grow2"><h2>A minha conta</h2><p class="muted"><strong>${esc(me.username)}</strong> · ${badge(ROLE_LABEL[me.role][0], ROLE_LABEL[me.role][1])}</p></div>${me.totp_enabled ? badge('ok', '2FA ativo') : badge('warn', '2FA desligado')}</div>`
      + `<p class="muted">A autenticação em dois passos pede um código de 6 dígitos da tua aplicação (Google Authenticator, Authy, 1Password…) depois da palavra-passe. Guarda os códigos de recuperação: cada um funciona uma vez.</p><div class="row wrap">${Guide.button('totp')}${me.totp_enabled ? H.btn('Desativar 2FA', '2fa-disable', 'lock', 'danger') : H.btn('Ativar 2FA', '2fa-setup', 'shield-check', 'primary')}</div></section>`
      + policy
      + (me.role === 'admin' ? `<section class="panel"><div class="panel-head"><div><h2>Utilizadores</h2><p>Cada pessoa tem a sua conta, função e 2FA. As ações ficam registadas com o nome de quem as fez.</p></div>${H.btn('Novo utilizador', 'user-new', 'plus', 'primary sm')}</div>${UI.table({ id: 'users', rows: users, search: false, footer: false, columns: [
        { key: 'username', label: 'Utilizador', render: u => `<span class="table-name">${H.tile('users', 'info', 'sm')}<span><strong>${esc(u.username)}</strong>${u.id === me.id ? ' <small class="muted">(tu)</small>' : ''}<small>${u.last_login ? 'último acesso ' + fmt.ago(u.last_login) : 'sem acessos'}</small></span></span>` },
        { key: 'role', label: 'Função', render: u => badge(ROLE_LABEL[u.role][0], ROLE_LABEL[u.role][1]) },
        { key: 'totp_enabled', label: '2FA', render: u => u.totp_enabled ? badge('ok', 'Ativo') : badge('mute', 'Desligado') },
        { label: '', sort: false, align: 'right', render: u => `<div class="row-actions"><button class="button tiny" data-action="user-edit" data-id="${u.id}" data-name="${esc(u.username)}" data-role="${esc(u.role)}">${icon('edit')}Editar</button>${u.totp_enabled ? `<button class="button tiny" data-action="user-2fa-reset" data-id="${u.id}" data-name="${esc(u.username)}">Repor 2FA</button>` : ''}${u.id === me.id ? '' : `<button class="icon-button danger" data-action="user-delete" data-id="${u.id}" data-name="${esc(u.username)}" aria-label="Apagar ${esc(u.username)}">${icon('trash')}</button>`}</div>` },
      ] })}</section>` : H.notice('Só os administradores gerem utilizadores.', '', 'lock'))
      + `<section class="panel pad stack"><h2>Funções</h2><div class="kv-list">${Object.entries(ROLE_LABEL).map(([k, [t, l]]) => `<div><span>${badge(t, l)}</span><strong>${esc(ROLE_HELP[k])}</strong></div>`).join('')}</div></section>`;
  },

  async alertas() {
    const a = await api('/alerts', { force: true }), e = a.email, t = a.telegram;
    const field = (label, control, help = '', cls = '') => `<label class="field ${cls}">${label}${control}${help ? `<span class="help">${help}</span>` : ''}</label>`;
    const level = (k, l) => `<label class="check"><input type="checkbox" name="lvl-${k}" ${a.levels.includes(k) ? 'checked' : ''}><span>${l}</span></label>`;
    // 0.9.1 · janela de manutenção: alertas em silêncio durante um trabalho planeado, acaba sozinha
    const m = a.maintenance, until = m ? new Date(m.until * 1000).toLocaleString(LOCALE, { weekday: 'short', hour: '2-digit', minute: '2-digit' }) : '';
    const maint = `<section class="panel pad stack maint-card ${m ? 'is-on' : ''}"><div class="row wrap"><div class="grow2"><h2>Janela de manutenção ${m ? badge('warn', 'Ativa') : ''}</h2><p class="muted">${m ? `Nenhum alerta é enviado até <strong>${esc(until)}</strong>${m.reason ? ` · ${esc(m.reason)}` : ''} (pedida por ${esc(m.by || 'admin')}). O que continuar por resolver é enviado quando a janela acabar.` : 'Vais atualizar o sistema, reiniciar ou migrar dados? Põe os alertas em silêncio durante esse tempo para não receberes avisos falsos. A janela acaba sozinha.'}</p></div>`
      + (m ? H.btn('Terminar agora', 'maint-end', 'check', 'sm') : `<div class="button-group" role="group" aria-label="Duração">${[[30, '30 min'], [60, '1 hora'], [120, '2 horas'], [240, '4 horas'], [720, '12 horas']].map(([n, l]) => `<button type="button" class="button sm" data-action="maint-start" data-min="${n}">${l}</button>`).join('')}</div>`)
      + '</div></section>';
    const NAMES = { email: 'o email', telegram: 'o Telegram', webhook: WEBHOOK_KINDS[a.webhook?.kind] && a.webhook.kind !== 'generic' ? `o ${WEBHOOK_KINDS[a.webhook.kind].name}` : 'o webhook' };
    const idle = a.idle?.length ? `<div class="notice warning alerts-idle">${icon('warning')}<div class="grow2"><strong>Os alertas estão desligados.</strong> Já tens ${a.idle.map(c => esc(NAMES[c])).join(' e ')} configurado, mas neste momento ninguém é avisado se algo falhar.</div>${H.btn('Ligar alertas', 'alerts-enable', 'bell', 'primary sm')}</div>` : '';
    return (idle || `<section class="panel pad"><div class="row"><div class="grow2"><h2>Envio de avisos ${a.enabled ? badge('ok', 'Ligados') : badge('mute', 'Desligados')}</h2><p class="muted">Este interruptor vale para todos os canais: webhooks, email e Telegram.</p></div>${switchBtn(a.enabled, 'alerts-master', 'aria-label="Avisos ligados"')}</div></section>`)
      + Alerts.hooks(a) + maint
      + `<section class="panel pad stack"><div><h2>Email e Telegram: o que enviar</h2><p class="muted">Estes dois canais recebem os problemas do servidor: processador e memória altos, disco a encher, certificados a expirar, serviços parados, sites em baixo e operações com erro. As publicações só vão para os webhooks.</p></div>`
      + `<form class="form-grid" id="alerts-form"><div class="wide"><span class="field-label"><span>Enviar alertas de nível</span></span><div class="row wrap">${level('warning', 'Aviso')}${level('danger', 'Crítico')}${level('update', 'Atualizações')}${level('info', 'Informação')}</div></div>${field('Repetir o mesmo alerta, no máximo, a cada (horas)', `<input name="cooldown" type="number" min="1" max="168" value="${a.cooldown_hours}">`, 'Vale também para os webhooks.')}</form></section>`
      + `<section class="panel pad stack"><div class="row"><div class="grow2"><h2>Email (SMTP)</h2><p class="muted">Usa o servidor de email do teu fornecedor. A palavra-passe fica cifrada no servidor e nunca volta ao navegador.</p></div>${Guide.button('smtp')}${switchBtn(e.enabled, 'alerts-email-toggle', 'aria-label="Email ativo"')}</div>`
      + `<form class="form-grid" id="alerts-email">${field('Servidor SMTP', `<input name="host" value="${esc(e.host)}" placeholder="smtp.exemplo.pt" class="mono">`)}${field('Porta', `<input name="port" type="number" min="1" max="65535" value="${e.port}">`)}${field('Segurança', `<select name="security">${[['starttls', 'STARTTLS (587)'], ['ssl', 'SSL/TLS (465)'], ['none', 'Nenhuma (só rede local)']].map(([v, l]) => `<option value="${v}" ${e.security === v ? 'selected' : ''}>${l}</option>`).join('')}</select>`)}${field('Utilizador', `<input name="username" value="${esc(e.username)}" autocomplete="off">`)}${field('Palavra-passe', `<input name="password" type="password" autocomplete="new-password" placeholder="${a.smtp_password_set ? '•••••••• (guardada; escreve para substituir)' : ''}">`)}${field('Remetente', `<input name="sender" type="email" value="${esc(e.sender)}" placeholder="alertas@exemplo.pt">`)}${field('Destinatários', `<input name="to" value="${esc(e.to)}" placeholder="eu@exemplo.pt, equipa@exemplo.pt">`, 'Separados por vírgula.', 'wide')}<div class="wide row end">${H.btn('Enviar teste', 'alerts-test', 'send', '', 'data-channel="email"')}</div></form></section>`
      + `<section class="panel pad stack"><div class="row"><div class="grow2"><h2>Telegram</h2><p class="muted">Cria um bot com o @BotFather, copia o token, envia uma mensagem ao bot e indica o ID do chat. O token fica cifrado no servidor.</p></div>${Guide.button('telegram')}${switchBtn(t.enabled, 'alerts-telegram-toggle', 'aria-label="Telegram ativo"')}</div>`
      + `<form class="form-grid" id="alerts-telegram">${field('Token do bot', `<input name="token" type="password" autocomplete="off" class="mono" placeholder="${a.telegram_token_set ? '•••••••• (guardado; escreve para substituir)' : '123456:ABC…'}">`)}${field('ID do chat', `<input name="chat_id" value="${esc(t.chat_id)}" placeholder="123456789 ou -100…" class="mono">`)}<div class="wide row end">${H.btn('Enviar teste', 'alerts-test', 'send', '', 'data-channel="telegram"')}</div></form></section>`
      + `<div class="row end">${H.btn('Guardar email e Telegram', 'alerts-save', 'check', 'primary')}</div>`
      + `<section class="panel"><div class="panel-head"><div><h2>Últimos envios</h2></div></div>${a.deliveries.length ? UI.table({ id: 'alert-deliveries', rows: a.deliveries, search: false, pageSize: 10, columns: [
        { key: 'created', label: 'Quando', render: d => `<span title="${esc(fmt.date(d.created))}">${fmt.ago(d.created)}</span>` },
        { key: 'title', label: 'Aviso', render: d => `<strong>${esc(d.title)}</strong>${d.error ? `<small class="wrap">${esc(d.error)}</small>` : ''}` },
        { key: 'label', label: 'Destino', render: d => esc(d.label) },
        { key: 'status', label: 'Resultado', render: d => d.status === 'sent' ? badge('ok', 'Entregue') : d.status === 'failed' ? badge('bad', 'Falhou') : badge('warn', d.attempts ? 'Vai repetir' : 'A enviar') }] })
        : `<div class="panel-body">${H.empty('Ainda sem envios', 'Cada aviso enviado aparece aqui, com o resultado.', 'bell')}</div>`}</section>`;
  },
});

/* ---------------- webhooks: Discord, Slack, Teams, ntfy, Gotify e genérico (assinado) ----------------
   Vários destinos, cada um com os acontecimentos que quer receber (servidor: `notify.py`). */
const WEBHOOK_KINDS = {
  discord: { name: 'Discord', help: 'No Discord: Definições do canal → Integrações → Webhooks → Novo webhook → Copiar URL. Não precisas de criar uma aplicação.', example: 'https://discord.com/api/webhooks/…' },
  slack: { name: 'Slack', help: 'Cria uma app com «Incoming Webhooks» e copia o URL do canal.', example: 'https://hooks.slack.com/services/…' },
  teams: { name: 'Microsoft Teams', help: 'No canal: Fluxos de trabalho → «Publicar num canal quando é recebido um pedido webhook».', example: 'https://…' },
  ntfy: { name: 'ntfy', help: 'O endereço do tópico (ntfy.sh ou o teu servidor).', example: 'https://ntfy.sh/o-meu-servidor-a8f3', secret: 'Token de acesso (só para tópicos protegidos)' },
  gotify: { name: 'Gotify', help: 'O endereço do teu servidor Gotify.', example: 'https://gotify.exemplo.pt', secret: 'Token da aplicação' },
  generic: { name: 'Outro serviço (JSON)', help: 'Recebe um pedido POST com event, title, level, fields e links em JSON.', example: 'https://exemplo.pt/hooks/avisos', secret: 'Segredo para assinar (opcional)', secretHelp: 'Com um segredo, cada pedido leva X-XDC-Signature: sha256=HMAC do corpo.' },
};
const HOOK_SAMPLES = [['deploy.success', 'Publicação concluída'], ['deploy.failed', 'Publicação falhada'], ['uptime.down', 'Site em baixo'], ['update.available', 'Atualização disponível'], ['server', 'Saúde do servidor']];
const Alerts = {
  data: null,
  hooks(a) {
    Alerts.data = a;
    const row = h => {
      const k = WEBHOOK_KINDS[h.kind] || WEBHOOK_KINDS.generic, id = `data-id="${esc(h.id)}"`;
      const state = !h.enabled ? badge('mute', 'Desligado') : h.last && !h.last.ok ? badge('bad', 'Último envio falhou') : !a.enabled ? badge('warn', 'Avisos desligados') : h.last ? badge('ok', 'A funcionar') : badge('warn', 'Por testar');
      const count = h.events.length === a.events.length ? 'Todos os avisos' : `${h.events.length} de ${a.events.length} avisos`;
      return `<div class="set-row hook-row"><div class="set-label"><strong>${esc(h.name)}</strong><small>${esc(k.name)} · ${count}${h.last ? ` · último envio ${fmt.ago(h.last.time)}` : ''}</small><span class="hook-state">${state}</span>${h.enabled && h.last && !h.last.ok ? `<small class="bad">${esc(h.last.error)}</small>` : ''}</div>`
        + `<div class="set-control">${H.btn('Testar', 'hook-test', 'bell', 'sm', id)}${H.btn('Editar', 'hook-edit', '', 'sm', id)}<button type="button" class="icon-button" data-action="hook-delete" ${id} aria-label="Apagar ${esc(h.name)}">${icon('trash')}</button>${switchBtn(h.enabled, 'hook-toggle', `${id} aria-label="Webhook ${esc(h.name)} ligado"`)}</div></div>`;
    };
    return `<section class="panel"><div class="panel-head"><div><h2>Webhooks</h2><p class="muted">Publicações, sites em baixo, atualizações e erros no Discord, Slack, Teams, ntfy, Gotify ou noutro serviço.</p></div>${a.hooks.length ? H.btn('Juntar webhook', 'hook-new', 'plus', 'primary sm') : ''}</div>`
      + (a.hooks.length ? `<div class="set-card">${a.hooks.map(row).join('')}</div>` : `<div class="panel-body">${H.empty('Ainda sem webhooks', 'Cola o endereço de um webhook do Discord e escolhe o que queres receber.', 'bell', H.btn('Juntar webhook', 'hook-new', 'plus', 'primary'))}</div>`) + '</section>';
  },
  form(h) {
    const a = Alerts.data, groups = [...new Set(a.events.map(e => e.group))];
    const is = k => d => d.kind === k;
    UI.form({
      title: h ? 'Editar ' + h.name : 'Juntar webhook', icon: 'bell', size: 'lg', submitLabel: h ? 'Guardar' : 'Guardar e enviar teste',
      values: h ? { kind: h.kind, name: h.name, sender: h.sender, ...Object.fromEntries(a.events.map(e => ['ev:' + e.id, h.events.includes(e.id)])) } : { kind: 'discord', ...Object.fromEntries(a.events.map(e => ['ev:' + e.id, true])) },
      steps: [{ title: 'Ligação', fields: [
        { name: 'kind', label: 'Serviço', type: 'select', wide: true, options: Object.entries(WEBHOOK_KINDS).map(([value, k]) => ({ value, label: k.name })) },
        ...Object.entries(WEBHOOK_KINDS).map(([k, v]) => ({ name: 'url:' + k, label: 'Endereço do webhook', type: 'url', wide: true, mono: true, required: !(h && h.kind === k), showIf: is(k), help: v.help, placeholder: h?.kind === k ? `•••••••• (${h.host}; cola aqui para substituir)` : v.example, maxlength: 1000 })),
        ...Object.entries(WEBHOOK_KINDS).filter(([, v]) => v.secret).map(([k, v]) => ({ name: 'secret:' + k, label: v.secret, type: 'password', wide: true, required: k === 'gotify' && !(h?.kind === k && h.secret_set), showIf: is(k), help: v.secretHelp, placeholder: h?.kind === k && h.secret_set ? '•••••••• (guardado; escreve para substituir)' : '', maxlength: 300, autocomplete: 'new-password' })),
        { name: 'name', label: 'Nome no painel (opcional)', maxlength: 60, placeholder: 'Equipa · avisos' },
        { name: 'sender', label: 'Quem assina a mensagem (opcional)', maxlength: 60, placeholder: 'O nome do painel', showIf: is('discord') },
      ] }, { title: 'O que avisar', fields: groups.flatMap(g => [{ type: 'section', label: g }, ...a.events.filter(e => e.group === g).map(e => ({ name: 'ev:' + e.id, type: 'checkbox', wide: false, label: `${esc(e.label)}<span class="help">${esc(e.help)}</span>` }))]) }],
      async onSubmit(v) {
        const events = a.events.map(e => e.id).filter(id => v['ev:' + id]);
        if (!events.length) throw new Error('Escolhe pelo menos um aviso.');
        const body = { kind: v.kind, url: v['url:' + v.kind] || null, secret: v['secret:' + v.kind] || null, name: v.name || '', sender: v.sender || '', events, enabled: h ? h.enabled : true };
        const r = h ? await patch('/alerts/hooks/' + h.id, body) : await post('/alerts/hooks', body);
        if (h) UI.toast('Webhook guardado.', { type: 'success' });
        else {
          try { await post(`/alerts/hooks/${r.id}/test`, {}); UI.toast(r.switched_on ? 'Teste enviado. Os avisos estavam desligados e ficaram ligados.' : 'Teste enviado. Confirma no canal.', { type: 'success', title: 'Webhook ligado' }); }
          catch (e) { UI.toast(e.message, { type: 'error', title: 'Guardado, mas o teste falhou' }); }
        }
        App.rerender();
      },
    });
  },
  find: el => Alerts.data?.hooks.find(h => h.id === el.dataset.id),
};
Object.assign(ACTIONS, {
  'hook-new': () => Alerts.form(null),
  'hook-edit': el => {
    const h = Alerts.find(el); if (!h) return;
    Alerts.form(h);
  },
  'hook-toggle': async el => {
    const h = Alerts.find(el); if (!h) return;
    try {
      const r = await post(`/alerts/hooks/${h.id}/enabled`, { enabled: !h.enabled });
      UI.toast(h.enabled ? `«${h.name}» desligado.` : r.switched_on ? `«${h.name}» ligado. Os avisos estavam desligados e ficaram ligados.` : `«${h.name}» ligado.`, { type: 'success' });
    } catch (e) { UI.toast(e.message, { type: 'error' }); }
    App.rerender();
  },
  'hook-test': el => {
    const h = Alerts.find(el); if (!h) return;
    UI.form({
      title: 'Testar ' + h.name, icon: 'bell', submitLabel: 'Enviar teste', values: { event: 'deploy.success' },
      fields: [{ name: 'event', label: 'Mensagem de exemplo', type: 'choice', wide: true, options: HOOK_SAMPLES.map(([value, label]) => ({ value, label })) }],
      async onSubmit(v) {
        try { const r = await post(`/alerts/hooks/${h.id}/test`, { event: v.event }); UI.toast(r.alerts_on ? 'Teste enviado. Confirma no canal.' : 'O teste chegou, mas os avisos estão desligados: liga-os no topo da página.', { type: r.alerts_on ? 'success' : 'warning' }); }
        finally { App.rerender(); }
      },
    });
  },
  'hook-delete': el => { const h = Alerts.find(el); if (h) operation({ title: 'Apagar ' + h.name, danger: true, icon: 'trash', confirmLabel: 'Apagar', message: 'O painel deixa de enviar avisos para este endereço. O webhook continua a existir no outro serviço.', request: () => api('/alerts/hooks/' + h.id, { method: 'DELETE' }), success: 'Webhook apagado.' }); },
});

/* ---------------- actions: users and 2FA ---------------- */
// quem pede confirma com a sua própria palavra-passe (e código, se tiver 2FA): uma sessão esquecida aberta não chega para mudar contas
const confirmFields = (showIf, help = '') => [
  { name: 'confirm_password', label: 'A tua palavra-passe', type: 'password', required: true, wide: true, autocomplete: 'current-password', help, ...(showIf ? { showIf } : {}) },
  { name: 'confirm_code', label: 'O teu código 2FA (se o tiveres ativo)', mono: true, maxlength: 20, wide: true, autocomplete: 'one-time-code', ...(showIf ? { showIf } : {}) },
];
const recoveryDialog = codes => { const h = UI.dialog({ title: '2FA ativo', icon: 'shield-check', size: 'sm', onClose: () => { if (Net.twofaReload) location.reload(); }, body:`${H.notice('Guarda estes códigos de recuperação num sítio seguro. Cada um funciona uma só vez e não voltam a ser mostrados.', 'warning')}<pre class="code recovery">${codes.map(esc).join('\n')}</pre>` }); h.setFooter(`<button class="button" data-copy="${esc(codes.join('\n'))}">${icon('copy')}Copiar</button><button class="button primary" data-close>Guardei os códigos</button>`); };
Object.assign(ACTIONS, {
  '2fa-setup': async () => {
    const s = await post('/auth/2fa/setup');
    UI.form({
      title: 'Ativar autenticação em dois passos', icon: 'shield-check', submitLabel: 'Confirmar e ativar',
      intro: (s.qr ? `<p class="muted">1. Na tua aplicação de autenticação (Google Authenticator, Microsoft Authenticator, Authy…) escolhe «Adicionar conta» → «Ler código QR» e aponta a câmara:</p><div class="totp-qr"><img src="${esc(s.qr)}" alt="Código QR para adicionar a conta à aplicação de autenticação" width="232" height="232"></div><p class="muted">Sem câmara? Escolhe «Introduzir chave de configuração» e cola a chave abaixo (tipo: baseado no tempo).</p>` : `<p class="muted">1. Na tua aplicação de autenticação escolhe «Adicionar conta» → «Introduzir chave de configuração» e cola a chave abaixo (tipo: baseado no tempo).</p>`)
        + `${secretBox('Chave secreta', s.secret)}${secretBox('Ligação otpauth (alternativa)', s.uri)}<p class="muted mt">2. Escreve o código de 6 dígitos que a aplicação mostra.</p>`,
      fields: [{ name: 'code', label: 'Código de 6 dígitos', required: true, mono: true, maxlength: 6, pattern: '[0-9]{6}', patternMessage: 'Seis dígitos.', autocomplete: 'one-time-code', wide: true }],
      async onSubmit(v) { const r = await post('/auth/2fa/enable', { code: v.code }); setTimeout(() => recoveryDialog(r.recovery_codes), 150); App.rerender(); },
    });
  },
  '2fa-disable': () => UI.form({
    title: 'Desativar 2FA', icon: 'lock', submitLabel: 'Desativar', intro: H.notice('A conta fica protegida só pela palavra-passe.', 'warning'),
    fields: [{ name: 'password', label: 'Palavra-passe', type: 'password', required: true, wide: true, autocomplete: 'current-password' }, { name: 'code', label: 'Código 2FA ou de recuperação', required: true, mono: true, wide: true }],
    async onSubmit(v) { await post('/auth/2fa/disable', v); UI.toast('2FA desativado.', { type: 'success' }); App.rerender(); },
  }),
  '2fa-policy': async el => {
    const v = el.dataset.policy;
    const done = () => post('/security/2fa-policy', { policy: v }).then(() => { UI.toast(v === 'off' ? 'O 2FA deixou de ser obrigatório.' : 'Regra guardada.', { type: 'success' }); App.rerender(); }, e => UI.toast(e.message, { type: 'error' }));
    if (v === 'off') return done();
    const ok = await UI.confirm({ title: v === 'all' ? 'Exigir 2FA a todas as contas' : 'Exigir 2FA aos administradores', confirmLabel: 'Exigir', message: 'No próximo pedido, cada conta abrangida sem 2FA vê um aviso e só pode ativá-lo (ou sair) até o fazer. Tu já tens 2FA, por isso continuas a entrar.' });
    if (ok) done();
  },
  'user-new': () => UI.form({
    title: 'Novo utilizador', icon: 'users', submitLabel: 'Criar utilizador',
    fields: [{ name: 'username', label: 'Nome de utilizador', required: true, minlength: 3, maxlength: 64, pattern: '[A-Za-z0-9._@-]+', patternMessage: 'Letras, números e . _ @ -', wide: true },
      { name: 'password', label: 'Palavra-passe inicial', type: 'password', required: true, minlength: 12, wide: true, help: 'Pelo menos 12 caracteres. A pessoa deve alterá-la no primeiro acesso.' },
      { name: 'role', label: 'Função', type: 'choice', wide: true, options: Object.entries(ROLE_LABEL).map(([value, [, label]]) => ({ value, label, description: ROLE_HELP[value] })), value: 'operator' }, ...confirmFields(d => d.role === 'admin', 'Um administrador pode tudo neste servidor.')],
    async onSubmit(v) { await post('/users', v); UI.toast('Utilizador criado.', { type: 'success' }); App.rerender(); },
  }),
  'user-edit': el => UI.form({
    title: 'Editar ' + el.dataset.name, icon: 'users', submitLabel: 'Guardar', values: { role: el.dataset.role },
    fields: [{ name: 'role', label: 'Função', type: 'choice', wide: true, options: Object.entries(ROLE_LABEL).map(([value, [, label]]) => ({ value, label, description: ROLE_HELP[value] })) },
      { name: 'password', label: 'Nova palavra-passe (opcional)', type: 'password', minlength: 12, wide: true, help: 'Deixa vazio para manter. Ao alterar, as sessões desta pessoa terminam.' },
      ...confirmFields(d => !!d.password || (d.role === 'admin' && el.dataset.role !== 'admin'), 'Mudar a palavra-passe ou dar acesso de administrador pede a tua confirmação.')],
    async onSubmit(v) { await patch('/users/' + el.dataset.id, { role: v.role, password: v.password || null, confirm_password: v.confirm_password || '', confirm_code: v.confirm_code || '' }); UI.toast('Utilizador atualizado.', { type: 'success' }); App.rerender(); },
  }),
  'user-delete': el => operation({ title: 'Apagar ' + el.dataset.name, danger: true, icon: 'trash', confirmLabel: 'Apagar', message: `A conta <strong>${esc(el.dataset.name)}</strong> e as suas sessões são removidas.`, request: () => api('/users/' + el.dataset.id, { method: 'DELETE' }), success: 'Utilizador apagado.' }),
  'user-2fa-reset': el => UI.form({
    title: 'Repor 2FA de ' + el.dataset.name, icon: 'lock', submitLabel: 'Repor 2FA',
    intro: H.notice('O 2FA desta conta é desligado; a pessoa pode voltar a ativá-lo depois de entrar.', 'warning'),
    fields: confirmFields(),
    async onSubmit(v) { await post(`/users/${el.dataset.id}/2fa/reset`, v); UI.toast('2FA reposto.', { type: 'success' }); App.rerender(); },
  }),

  /* ---------- alerts ---------- */
  'alerts-enable': async () => {
    try { await post('/alerts/enable'); UI.toast('Avisos ligados. Usa «Testar» para confirmar que chegam.', { type: 'success' }); App.rerender(); } catch (e) { UI.toast(e.message, { type: 'error' }); }
  },
  'alerts-master': async el => {       // muda logo: à espera de «Guardar» ficava desligado sem ninguém dar por isso
    const on = !el.classList.contains('on');
    try { await post('/alerts/switch', { enabled: on }); UI.toast(on ? 'Avisos ligados.' : 'Avisos desligados: ninguém é avisado se algo falhar.', { type: on ? 'success' : 'warning' }); } catch (e) { UI.toast(e.message, { type: 'error' }); }
    App.rerender();
  },
  'alerts-email-toggle': el => { const on = !el.classList.contains('on'); el.classList.toggle('on', on); el.setAttribute('aria-checked', on); },
  'alerts-telegram-toggle': el => { const on = !el.classList.contains('on'); el.classList.toggle('on', on); el.setAttribute('aria-checked', on); },
  'alerts-save': async () => {
    const f = $('#alerts-form'), e = $('#alerts-email'), t = $('#alerts-telegram'), master = $('[data-action="alerts-master"]');
    const body = {
      enabled: !!master?.classList.contains('on'), levels: ['warning', 'danger', 'update', 'info'].filter(k => f.elements['lvl-' + k].checked), cooldown_hours: Number(f.cooldown.value) || 6,
      email: { enabled: $('[data-action="alerts-email-toggle"]').classList.contains('on'), host: e.host.value.trim(), port: Number(e.port.value) || 587, security: e.security.value, username: e.username.value.trim(), sender: e.sender.value.trim(), to: e.to.value.trim(), password: e.password.value || null },
      telegram: { enabled: $('[data-action="alerts-telegram-toggle"]').classList.contains('on'), chat_id: t.chat_id.value.trim(), token: t.token.value || null },
    };
    await post('/alerts', body); UI.toast('Alertas guardados.', { type: 'success' }); App.rerender();
  },
  'alerts-test': async el => {
    await ACTIONS['alerts-save']();
    try { await post('/alerts/test', { channel: el.dataset.channel }); UI.toast('Teste enviado. Verifica a caixa de entrada ou o chat.', { type: 'success' }); } catch (e) { UI.toast(e.message, { type: 'error', title: 'Teste falhou' }); }
  },

  /* ---------- backups ---------- */
  'backup-delete': el => operation({ title: 'Apagar backup', danger: true, icon: 'trash', confirmLabel: 'Apagar', message: `<code>${esc(el.dataset.name)}</code> é apagado do servidor.`, request: () => api(`/backup/files/${encodeURIComponent(el.dataset.name)}`, { method: 'DELETE' }), success: 'Backup apagado.' }),
  'backup-restore': el => {
    const dbs = (App.dbList || []).filter(d => d.name), guess = dbs.find(d => el.dataset.name.startsWith(d.name + '-')) || dbs[0];
    if (!dbs.length) { UI.toast('Não há bases de dados para restaurar neste servidor.', { type: 'warning' }); return; }
    UI.form({
      title: 'Restaurar backup', icon: 'refresh', submitLabel: 'Restaurar', intro: H.notice(`<strong>Isto substitui os dados da base escolhida</strong> pelo conteúdo de <code>${esc(el.dataset.name)}</code>. Antes de restaurar é criado automaticamente um backup «pre-restore» da base atual.`, 'danger'),
      values: { target: guess ? `${guess.engine}:${guess.name}${guess.container ? ':' + guess.container : ''}` : '' },
      fields: [{ name: 'target', label: 'Base de dados de destino', type: 'select', wide: true, options: dbs.map(d => ({ value: `${d.engine}:${d.name}${d.container ? ':' + d.container : ''}`, label: `${d.name} · ${d.engine}${d.container ? ' · container ' + d.container : ''}` })) },
        { name: 'confirm', label: 'Escreve o nome da base de dados para confirmar', required: true, mono: true, wide: true, autocomplete: 'off' }],
      async onSubmit(v) { const [engine, database, container] = v.target.split(':'); const r = await post(`/backup/files/${encodeURIComponent(el.dataset.name)}/restore`, { engine, database, container: container || null, confirm: v.confirm }); Jobs.track(r.job_id, 'Restauro de ' + database); UI.toast('Restauro em curso.', { type: 'success' }); },
    });
  },

  /* ---------- containers and stacks ---------- */
  'container-new': () => UI.form({
    title: 'Novo container', icon: 'box', submitLabel: 'Criar e iniciar', size: 'lg',
    intro: H.notice('As portas ficam publicadas só em <code>127.0.0.1</code>; expõe-nas ao público através de um subdomínio com proxy. Privilégios elevados e o socket do Docker são recusados.', '', 'shield-check'),
    values: { restart: 'unless-stopped' },
    fields: [{ name: 'image', label: 'Imagem', required: true, mono: true, placeholder: 'nginx:1.27 ou ghcr.io/org/app:1.0', wide: true },
      { name: 'name', label: 'Nome', required: true, mono: true, pattern: '[a-z0-9][a-z0-9_.-]{1,62}', patternMessage: 'Minúsculas, números, ponto, hífen ou sublinhado.' },
      { name: 'restart', label: 'Reinício', type: 'select', options: [['unless-stopped', 'Sempre, exceto se parado'], ['always', 'Sempre'], ['on-failure', 'Só em falha'], ['no', 'Nunca']].map(([value, label]) => ({ value, label })) },
      { name: 'ports', label: 'Portas (uma por linha)', type: 'textarea', rows: 3, mono: true, placeholder: '8080:80', help: 'host:container, publicadas em 127.0.0.1.' },
      { name: 'volumes', label: 'Volumes (um por linha)', type: 'textarea', rows: 3, mono: true, placeholder: 'dados:/var/lib/app', help: 'Volume nomeado ou pasta fora de áreas do sistema.' },
      { name: 'env', label: 'Variáveis de ambiente (CHAVE=valor)', type: 'textarea', rows: 4, mono: true, wide: true },
      { name: 'memory', label: 'Limite de memória', mono: true, placeholder: '512m', pattern: '[0-9]{2,6}[mg]', patternMessage: 'Ex.: 512m ou 2g.' },
      { name: 'command', label: 'Comando (opcional)', mono: true }],
    async onSubmit(v) {
      const env = Object.fromEntries(linesOf(v.env).map(l => { const i = l.indexOf('='); return i > 0 ? [l.slice(0, i), l.slice(i + 1)] : [l, '']; }));
      const r = await post('/containers', { image: v.image, name: v.name, restart: v.restart, ports: linesOf(v.ports), volumes: linesOf(v.volumes), env, memory: v.memory || '', command: v.command || '' });
      Jobs.track(r.job_id, 'Criar container ' + v.name); UI.toast('A criar o container…', { type: 'success' }); App.refreshSoon();
    },
  }),
  'stack-new': el => UI.form({
    title: el.dataset.name ? 'Editar stack ' + el.dataset.name : 'Publicar stack Compose', icon: 'layers', size: 'lg', submitLabel: 'Validar e publicar',
    intro: H.notice('O ficheiro é validado com <code>docker compose config</code> antes de arrancar. Serviços privilegiados, rede do host e montagens do sistema são recusados.', '', 'shield-check'),
    values: { name: el.dataset.name || '', compose: el.dataset.name ? (App.ctx.state.stacksData || []).find(s => s.name === el.dataset.name)?.compose || '' : 'services:\n  web:\n    image: nginx:1.27\n    restart: unless-stopped\n    ports:\n      - "127.0.0.1:8080:80"\n' },
    onChange(d, h) { const tpl = STACK_TEMPLATES[d.template]; if (!tpl || h.__tpl === d.template) return; h.__tpl = d.template; const set = (n, v) => { const f = $('[name=${n}]', h.el); if (f && !f.readOnly) f.value = v; }; set('name', tpl.name); set('compose', tpl.compose); set('env', tpl.env()); },
    fields: [...(el.dataset.name ? [] : [{ name: 'template', label: 'Começar de um modelo', type: 'select', wide: true, help: 'Escolhe um modelo e o painel preenche o Compose e gera as palavras-passe. Podes editar tudo antes de publicar.', options: [{ value: '', label: 'Em branco / colar o meu Compose' }, ...Object.entries(STACK_TEMPLATES).map(([value, t]) => ({ value, label: t.label }))] }]), { name: 'name', label: 'Nome da stack', required: true, mono: true, readonly: !!el.dataset.name, pattern: '[a-z0-9][a-z0-9_.-]{1,62}', patternMessage: 'Minúsculas, números, ponto, hífen ou sublinhado.', wide: true },
      { name: 'compose', label: 'docker-compose.yml', type: 'textarea', rows: 14, required: true, mono: true, wide: true, trim: false },
      { name: 'env', label: 'Ficheiro .env (opcional)', type: 'textarea', rows: 4, mono: true, wide: true, help: 'Guardado com permissões 0600.' }],
    async onSubmit(v) { const r = await post('/stacks', { name: v.name, compose: v.compose, env: v.env || '' }); (r.warnings || []).forEach(w => UI.toast(w, { type: 'warning', title: 'Compose' })); if (r.job_id) Jobs.track(r.job_id, 'Stack ' + v.name); UI.toast('Stack enviada para publicação.', { type: 'success' }); App.refreshSoon(); },
  }),
  'stack-op': el => operation({ title: `${{ up: 'Atualizar e iniciar', down: 'Parar e remover containers de', restart: 'Reiniciar', pull: 'Atualizar imagens de', stop: 'Parar' }[el.dataset.op]} ${el.dataset.name}`, icon: el.dataset.op === 'down' ? 'stop' : 'layers', danger: el.dataset.op === 'down', confirmLabel: 'Executar', message: `Executar <code>${esc(el.dataset.op)}</code> na stack <strong>${esc(el.dataset.name)}</strong>.`, details: el.dataset.op === 'down' ? ['Os volumes são mantidos.'] : [], request: () => post(`/stacks/${encodeURIComponent(el.dataset.name)}/${el.dataset.op}`) }),
  'stack-del': el => operation({ title: 'Apagar stack ' + el.dataset.name, danger: true, icon: 'trash', confirmLabel: 'Apagar', typeToConfirm: el.dataset.name, message: 'Os containers são removidos e o ficheiro Compose apagado. Os volumes nomeados são mantidos.', request: () => api('/stacks/' + encodeURIComponent(el.dataset.name), { method: 'DELETE' }) }),
  'stack-logs': async el => {
    const h = UI.dialog({ drawer: true, size: 'lg', title: el.dataset.name, eyebrow: 'Logs da stack', icon: 'terminal', body: H.skeleton() });
    try { const r = await api(`/stacks/${encodeURIComponent(el.dataset.name)}/logs?lines=300`, { force: true }); h.setBody(`<pre class="log">${esc(r.log || 'Sem entradas.')}</pre>`); const pre = $('pre', h.el); pre.scrollTop = pre.scrollHeight; } catch (e) { h.setBody(H.notice(esc(e.message), 'danger')); }
  },

  /* ---------- database users ---------- */
  'dbuser-reset': el => {
    const { engine, db, user } = el.dataset;
    UI.form({
      title: 'Repor palavra-passe de ' + user, icon: 'key', submitLabel: 'Repor palavra-passe',
      intro: H.notice('As aplicações que usam este utilizador deixam de ligar até atualizares a variável de ambiente (ex.: <code>DATABASE_URL</code>). A nova palavra-passe é mostrada uma só vez.', 'warning'),
      fields: [{ name: 'password', label: 'Nova palavra-passe (opcional)', type: 'password', wide: true, help: 'Deixa vazio para gerar uma palavra-passe forte.' }],
      async onSubmit(v) { const r = await post(`/db/${engine}/${encodeURIComponent(db)}/users/${encodeURIComponent(user)}/password`, { password: v.password || null }); setTimeout(() => credentialsDialog(r), 150); },
    });
  },
  'dbuser-perms': el => {
    const { engine, db, user } = el.dataset;
    UI.form({
      title: 'Permissões de ' + user, icon: 'shield', submitLabel: 'Aplicar permissões', intro: `<p class="muted">Nível de acesso à base <code>${esc(db)}</code>. Substitui as permissões atuais nesta base.</p>`, values: { level: 'readwrite' },
      fields: [{ name: 'level', label: 'Nível', type: 'choice', wide: true, options: [{ value: 'readonly', label: 'Só leitura', description: 'SELECT' }, { value: 'readwrite', label: 'Leitura e escrita', description: 'SELECT, INSERT, UPDATE, DELETE' }, { value: 'owner', label: 'Controlo total', description: 'Também altera a estrutura' }] }],
      async onSubmit(v) { await post(`/db/${engine}/${encodeURIComponent(db)}/users/${encodeURIComponent(user)}/permissions`, { level: v.level }); UI.toast('Permissões atualizadas.', { type: 'success' }); },
    });
  },
  'dbuser-new': el => {
    const { engine, db } = el.dataset;
    UI.form({
      title: 'Novo utilizador em ' + db, icon: 'users', submitLabel: 'Criar utilizador', values: { level: 'readwrite' },
      fields: [{ name: 'user', label: 'Nome', required: true, mono: true, pattern: '[A-Za-z_][A-Za-z0-9_]{0,62}', patternMessage: 'Letras, números e sublinhado.', wide: true },
        { name: 'level', label: 'Nível', type: 'choice', wide: true, options: [{ value: 'readonly', label: 'Só leitura' }, { value: 'readwrite', label: 'Leitura e escrita' }, { value: 'owner', label: 'Controlo total' }] }],
      async onSubmit(v) { const r = await post(`/db/${engine}/${encodeURIComponent(db)}/users`, { user: v.user, level: v.level }); App.rerender(); setTimeout(() => credentialsDialog(r), 150); },
    });
  },
  'dbuser-delete': el => operation({ title: 'Remover ' + el.dataset.user, danger: true, icon: 'trash', confirmLabel: 'Remover', typeToConfirm: el.dataset.user, message: `O utilizador <code>${esc(el.dataset.user)}</code> perde o acesso. Os dados não são apagados.`, request: () => api(`/db/${el.dataset.engine}/${encodeURIComponent(el.dataset.db)}/users/${encodeURIComponent(el.dataset.user)}`, { method: 'DELETE' }), success: 'Utilizador removido.' }),
});
function credentialsDialog(r) {
  const h = UI.dialog({ title: 'Credenciais de ' + r.user, icon: 'key', size: 'sm', body: `${H.notice('Guarda estes dados agora: a palavra-passe não volta a ser mostrada.', 'warning')}${secretBox('Palavra-passe', r.password)}${secretBox('URL de ligação', r.url)}${r.note ? `<p class="muted mt">${esc(r.note)}</p>` : ''}` });
  h.setFooter('<button class="button primary" data-close>Concluído</button>');
}

/* Modelos prontos de stacks: o painel gera as palavras-passe e só publica em 127.0.0.1 (acesso externo, só por Nginx ou túnel). */
const randomSecret = (n = 24) => Array.from(crypto.getRandomValues(new Uint8Array(n)), b => 'abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'[b % 56]).join('');
const STACK_TEMPLATES = {
  postgres: { label: 'PostgreSQL 16', name: 'postgres', compose: 'services:\n  db:\n    image: postgres:16-alpine\n    restart: unless-stopped\n    environment:\n      POSTGRES_USER: app\n      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}\n      POSTGRES_DB: app\n    volumes:\n      - pgdata:/var/lib/postgresql/data\n    ports:\n      - "127.0.0.1:5432:5432"\nvolumes:\n  pgdata:\n', env: () => `POSTGRES_PASSWORD=${randomSecret()}\n` },
  mariadb: { label: 'MariaDB 11', name: 'mariadb', compose: 'services:\n  db:\n    image: mariadb:11\n    restart: unless-stopped\n    environment:\n      MARIADB_ROOT_PASSWORD: ${MARIADB_ROOT_PASSWORD}\n      MARIADB_DATABASE: app\n    volumes:\n      - mariadata:/var/lib/mysql\n    ports:\n      - "127.0.0.1:3306:3306"\nvolumes:\n  mariadata:\n', env: () => `MARIADB_ROOT_PASSWORD=${randomSecret()}\n` },
  redis: { label: 'Redis 7', name: 'redis', compose: 'services:\n  redis:\n    image: redis:7-alpine\n    restart: unless-stopped\n    command: ["redis-server", "--requirepass", "${REDIS_PASSWORD}", "--appendonly", "yes"]\n    volumes:\n      - redisdata:/data\n    ports:\n      - "127.0.0.1:6379:6379"\nvolumes:\n  redisdata:\n', env: () => `REDIS_PASSWORD=${randomSecret()}\n` },
  kuma: { label: 'Uptime Kuma (monitorização)', name: 'uptime-kuma', compose: 'services:\n  kuma:\n    image: louislam/uptime-kuma:1\n    restart: unless-stopped\n    volumes:\n      - kumadata:/app/data\n    ports:\n      - "127.0.0.1:3001:3001"\nvolumes:\n  kumadata:\n', env: () => '' },
  nginx: { label: 'Nginx (site de teste)', name: 'web', compose: 'services:\n  web:\n    image: nginx:1.27\n    restart: unless-stopped\n    ports:\n      - "127.0.0.1:8080:80"\n', env: () => '' },
};

Object.assign(ACTIONS, {
  // 0.9.1 · janela de manutenção dos alertas
  'maint-start': async el => {
    const minutes = +el.dataset.min;
    UI.form({ title: 'Janela de manutenção', eyebrow: 'Alertas', icon: 'clock', submitLabel: 'Silenciar alertas',
      intro: H.notice(`Durante ${minutes >= 60 ? minutes / 60 + (minutes === 60 ? ' hora' : ' horas') : minutes + ' minutos'} nenhum alerta é enviado (email, Telegram, webhook). Acaba sozinha.`, 'info'),
      fields: [{ name: 'reason', label: 'Motivo (opcional)', maxlength: 140, wide: true, placeholder: 'Ex.: atualização do sistema e reinício' }],
      async onSubmit(v) { await post('/alerts/maintenance', { minutes, reason: v.reason || '' }); UI.toast('Alertas em silêncio.', { type: 'success' }); App.rerender(); } });
  },
  'maint-end': async () => { await api('/alerts/maintenance', { method: 'DELETE' }); UI.toast('Janela de manutenção terminada: os alertas voltam a ser enviados.', { type: 'success' }); App.rerender(); },
});