/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:f4e2977ba9c51947 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* Servidor → Manutenção, Tarefas agendadas (cron), Acessos (utilizadores Linux e chaves SSH) e Disponibilidade (uptime). */

SERVER_TABS.push(['manutencao', 'Manutenção'], ['cron', 'Tarefas agendadas'], ['acessos', 'Acessos SSH']);   // Disponibilidade passou para Monitorização (0.9)
const Maint = {
  keep: 3,
  row(i) {
    const has = i.count > 0;
    const entries = i.entries.length ? `<details class="clean-list"><summary>Ver ${i.count} ${i.count === 1 ? 'item' : 'itens'}</summary><ul>${i.entries.slice(0, 100).map(e => `<li><code>${esc(e.name)}</code>${e.size ? ` <small class="muted">${esc(e.size)}</small>` : ''}</li>`).join('')}${i.count > 100 ? `<li class="muted">… e mais ${i.count - 100}</li>` : ''}</ul></details>` : '';
    const keep = i.id === 'docker-images' ? `<label class="clean-keep">Manter por nome <select data-maint-keep aria-label="Versões a manter">${[0, 1, 2, 3, 5, 10].map(n => `<option value="${n}" ${Maint.keep === n ? 'selected' : ''}>${n}</option>`).join('')}</select></label>` : '';
    return `<div class="clean-row ${has ? '' : 'is-clean'}"><label class="clean-main"><input type="checkbox" data-clean="${esc(i.id)}" ${has && i.default ? 'checked' : ''} ${has ? '' : 'disabled'}><span><strong>${esc(i.title)}</strong><small>${esc(i.detail)}</small></span></label><div class="clean-side"><b>${i.size ? fmt.bytes(i.size) : has ? `${i.count}` : '0 B'}</b>${has ? badge(i.default ? 'warn' : 'info', i.default ? 'Libertável' : 'Escolhe tu') : badge('ok', 'Limpo')}</div>${keep || entries ? `<div class="clean-extra">${keep}${entries}</div>` : ''}</div>`;
  },
};
ServerLoad.manutencao = () => api('/ops/maintenance?keep=' + Maint.keep, { force: true });
document.addEventListener('change', async e => {
  if (!e.target.matches?.('[data-maint-keep]')) return;
  Maint.keep = Number(e.target.value); e.target.disabled = true;
  App.ctx.state.extra = await ServerLoad.manutencao(); App.rerender();
});
ServerLoad.cron = () => api('/ops/cron', { force: true });
ServerLoad.acessos = () => api('/ops/access', { force: true });
ServerLoad.uptime = () => api('/ops/uptime', { force: true });

const CRON_PRESETS = [['*/5 * * * *', 'A cada 5 minutos'], ['0 * * * *', 'De hora a hora'], ['0 3 * * *', 'Todos os dias às 03:00'], ['0 4 * * 0', 'Aos domingos às 04:00'], ['0 5 1 * *', 'No dia 1 de cada mês'], ['@reboot', 'Ao arrancar o servidor'], ['', 'Personalizado…']];
const cronHuman = s => {
  const preset = CRON_PRESETS.find(p => p[0] === s); if (preset && preset[0]) return preset[1];
  const m = /^(\d+) (\d+) \* \* \*$/.exec(s); if (m) return `Todos os dias às ${m[2].padStart(2, '0')}:${m[1].padStart(2, '0')}`;
  const e = /^\*\/(\d+) \* \* \* \*$/.exec(s); if (e) return `A cada ${e[1]} minutos`;
  return s.startsWith('@') ? s.slice(1) : 'Horário personalizado';
};
const opsNotSupported = (title, text) => `<section class="panel">${H.empty(title, text, 'server')}</section>`;

Object.assign(ServerTabs, {
  manutencao(sys, procs, st) {
    const d = st.extra; if (!d) return H.skeleton();
    if (!d.supported) return opsNotSupported('Manutenção disponível em Linux', 'Num servidor Linux o painel mostra o espaço por pasta e limpa caches, logs e imagens Docker sem tocar nos dados dos sites.');
    const total = d.items.reduce((a, i) => a + i.size, 0);
    return `<section class="panel"><div class="panel-head"><div><h2>Espaço em disco</h2><p>Uso por volume montado</p></div>${H.btn('Atualizar', 'ops-refresh', 'refresh', 'sm')}</div><div class="panel-body stack">${d.disks.map(x => `<div class="disk-line"><div class="row"><strong class="mono">${esc(x.mount)}</strong><span class="spacer"></span><span class="muted">${fmt.bytes(x.used)} de ${fmt.bytes(x.total)} · ${fmt.bytes(x.free)} livres</span></div>${H.bar(x.percent)}</div>`).join('')}</div></section>`
      + `<section class="panel"><div class="panel-head"><div><h2>Limpeza do servidor</h2><p>${total ? `Há cerca de <strong>${fmt.bytes(total)}</strong> que podem ser libertados.` : 'Nada para limpar neste momento.'} Volumes, bases de dados e ficheiros dos sites nunca são apagados.</p></div>${H.btn('Limpar selecionados', 'ops-clean', 'trash', 'primary sm', d.privileged && d.items.some(i => i.count) ? '' : 'disabled')}</div>`
      + (d.privileged ? '' : H.notice('O painel não corre com privilégios de administrador: só consegue mostrar o espaço, não limpar.', 'warning', 'lock'))
      + `<div class="clean-rows">${d.items.map(Maint.row).join('')}</div></section>`
      + `<section class="panel"><div class="panel-head"><div><h2>Pastas que mais ocupam</h2><p>Onde o espaço está a ir (/var, /srv, /opt, /home, /usr, /root)</p></div></div><div class="panel-body">${d.top.length ? `<div class="kv-list">${d.top.map(t => `<div><span class="mono">${esc(t.path)}</span><strong>${fmt.bytes(t.size)}</strong></div>`).join('')}</div>` : '<p class="muted">A calcular… volta a abrir esta página dentro de instantes.</p>'}</div></section>`
      + `<section class="panel"><div class="panel-head"><div><h2>ASP.NET</h2><p>Instala o SDK .NET 10 se faltar, publica uma aplicação de ensaio, arranca-a e confirma que responde. No fim apaga o ensaio.</p></div>${H.btn('Verificar ASP.NET', 'dotnet-check', 'zap', 'sm')}</div></section>`
      + `<section class="panel restart-card">${H.tile('power', 'warn', 'lg')}<div class="restart-text"><h2>Reiniciar ou desligar o servidor</h2><p>Aplica atualizações do kernel e liberta memória. Os sites e serviços voltam sozinhos quando o sistema arranca, normalmente em 1 a 3 minutos.</p><ul class="restart-facts"><li>${icon('lock')}Pede a tua palavra-passe</li><li>${icon('clock')}Podes cancelar nos 5 segundos antes</li><li>${icon('activity')}O painel espera e volta sozinho</li></ul></div><div class="restart-actions">${H.btn('Reiniciar…', 'power-open', 'power', 'danger')}</div></section>`;
  },

  cron(sys, procs, st) {
    const d = st.extra; if (!d) return H.skeleton();
    if (!d.supported) return opsNotSupported('Tarefas agendadas disponíveis em Linux', 'Num servidor Linux o painel gere um ficheiro cron próprio (/etc/cron.d/xdc-panel) com as tuas tarefas, e regista a saída de cada uma.');
    return (d.daemon ? '' : H.notice('O serviço <code>cron</code> não está instalado, por isso as tarefas não correm. Instala-o: <code>sudo apt install cron</code>.', 'warning'))
      + `<section class="panel"><div class="panel-head"><div><h2>Tarefas agendadas</h2><p>Comandos que o servidor corre sozinho, no horário que escolheres. Cada execução fica registada.</p></div>${H.btn('Nova tarefa', 'cron-new', 'plus', 'primary sm')}</div>`
      + (d.jobs.length ? UI.table({ id: 'cron', rows: d.jobs, search: false, footer: false, columns: [
        { key: 'name', label: 'Tarefa', render: j => `<span class="table-name">${H.tile('clock', j.enabled ? 'info' : 'mute', 'sm')}<span><strong>${esc(j.name)}</strong><small class="mono truncate">${esc(j.command)}</small></span></span>` },
        { key: 'schedule', label: 'Quando', render: j => `<strong>${esc(cronHuman(j.schedule))}</strong><small class="muted mono">${esc(j.schedule)}</small>` },
        { key: 'user', label: 'Utilizador', render: j => `<span class="mono">${esc(j.user)}</span>` },
        { key: 'last_run', label: 'Última execução', render: j => j.last_run ? fmt.ago(j.last_run) : '<span class="faint">ainda não correu</span>' },
        { key: 'enabled', label: 'Estado', render: j => badge(j.enabled ? 'ok' : 'mute', j.enabled ? 'Ativa' : 'Pausada') },
        { label: '', sort: false, align: 'right', render: j => `<span class="row-actions"><button class="icon-button" data-action="cron-run" data-id="${esc(j.id)}" aria-label="Executar agora" title="Executar agora">${icon('play')}</button><button class="icon-button" data-action="cron-log" data-id="${esc(j.id)}" aria-label="Ver saída" title="Ver a última saída">${icon('terminal')}</button><button class="icon-button" data-action="cron-edit" data-id="${esc(j.id)}" aria-label="Editar" title="Editar">${icon('edit')}</button><button class="icon-button danger" data-action="cron-del" data-id="${esc(j.id)}" data-name="${esc(j.name)}" aria-label="Apagar" title="Apagar">${icon('trash')}</button></span>` },
      ] }) : `<div class="panel-body">${H.empty('Sem tarefas agendadas', 'Cria, por exemplo, uma cópia de segurança diária às 03:00 ou uma limpeza semanal.', 'clock', H.btn('Criar a primeira tarefa', 'cron-new', 'plus', 'primary'))}</div>`) + `</section>`;
  },

  acessos(sys, procs, st) {
    const d = st.extra; if (!d) return H.skeleton();
    if (!d.supported) return opsNotSupported('Acessos disponíveis em Linux', 'Num servidor Linux podes gerir os utilizadores com shell e as chaves SSH autorizadas, e desligar o login por palavra-passe.');
    const ssh = d.sshd || {}, anyKey = d.users.some(u => u.keys?.length), blind = d.users.some(u => u.keys == null);      // null = o painel não consegue ver a pasta pessoal
    return `<section class="panel pad stack"><div class="row wrap">${H.tile(ssh.password_auth ? 'warning' : 'shield-check', ssh.password_auth ? 'warn' : 'ok', 'lg')}<div class="grow2"><h2>Segurança do SSH</h2><p class="muted">${ssh.password_auth ? 'O SSH aceita palavra-passe: é o alvo preferido de ataques de força bruta.' : 'O SSH só aceita chaves. Mesmo com a palavra-passe certa ninguém entra sem a chave.'} Porta <code>${esc(ssh.port || 22)}</code> · login root: <code>${esc(ssh.root_login || '—')}</code></p></div>${ssh.password_auth ? H.btn('Desativar palavra-passe', 'ssh-harden', 'lock', 'primary', anyKey ? '' : 'disabled') : H.btn('Voltar a permitir palavra-passe', 'ssh-open', 'unlock', 'danger sm')}</div>${!ssh.password_auth || anyKey ? '' : blind ? H.notice('Não consigo ver as chaves SSH deste servidor. Confirma por SSH que entras com chave antes de desativar a palavra-passe.', 'warning') : H.notice('Antes de desativar a palavra-passe adiciona uma chave SSH a um utilizador administrador, para não ficares sem acesso.', 'warning')}</section>`
      + `<section class="panel"><div class="panel-head"><div><h2>Utilizadores e chaves</h2><p>Contas com shell de login e as chaves públicas autorizadas a entrar.</p></div>${H.btn('Novo utilizador', 'linuxuser-new', 'plus', 'primary sm')}</div><div class="panel-body stack">`
      + d.users.map(u => `<div class="user-card"><div class="row">${H.tile('user', u.sudo ? 'warn' : 'info', 'sm')}<div class="grow2"><strong>${esc(u.name)}</strong> ${u.sudo ? badge('warn', 'Administrador') : ''}<small class="muted mono">${esc(u.home)} · ${esc(u.shell)}</small></div>${H.btn('Adicionar chave', 'key-add', 'key', 'sm', `data-user="${esc(u.name)}"`)}</div>`
        + (u.keys == null ? `<small class="muted">${icon('help')} Não consigo ver as chaves desta conta.</small>` : u.keys.length ? `<div class="kv-list">${u.keys.map(k => `<div><span><code>${esc(k.type)}</code> ${esc(k.comment || 'sem comentário')} <small class="mono muted">${esc(k.fp)}</small></span><button class="button tiny danger" data-action="key-del" data-user="${esc(u.name)}" data-fp="${esc(k.fp)}">Remover</button></div>`).join('')}</div>` : '<small class="faint">Sem chaves autorizadas.</small>') + `</div>`).join('')
      + `</div></section>`;
  },

  uptime(sys, procs, st) {
    const d = st.extra; if (!d) return H.skeleton();
    const known = new Set(d.monitors.map(m => m.target)), sugg = d.suggestions.filter(s => !known.has(s.url));
    const spark = h => h.length ? `<span class="spark" role="img" aria-label="Últimas verificações">${h.map(p => `<i class="${p[1] ? 'up' : 'down'}"></i>`).join('')}</span>` : '';
    return `<section class="panel"><div class="panel-head"><div><h2>Monitor de disponibilidade</h2><p>Verifica de minuto a minuto se os teus sites e serviços respondem, e avisa por email ou Telegram (Definições → Geral → Alertas) quando caem e quando voltam.</p></div><div class="row">${sugg.length ? H.btn(`Monitorizar ${sugg.length} ${sugg.length === 1 ? 'site' : 'sites'}`, 'uptime-sites', 'globe', 'sm') : ''}${H.btn('Novo monitor', 'uptime-new', 'plus', 'primary sm')}</div></div>`
      + (d.monitors.length ? `<div class="panel-body stack">${d.monitors.map(m => `<div class="mon ${m.up === false ? 'down' : m.up ? 'up' : ''}"><span class="mon-dot" aria-hidden="true"></span><div class="grow2"><strong>${esc(m.name)}</strong><small class="mono muted truncate">${esc(m.kind === 'tcp' ? 'TCP ' : '')}${esc(m.target)}</small></div>${spark(m.history)}<div class="mon-stats"><strong>${m.up == null ? 'A verificar…' : m.up ? 'Online' : 'Em baixo'}</strong><small class="muted">${m.uptime != null ? m.uptime + '% · ' : ''}${m.latency != null ? m.latency + ' ms' : ''}</small></div><span class="row-actions"><button class="icon-button" data-action="uptime-check" data-id="${esc(m.id)}" aria-label="Verificar agora" title="Verificar agora">${icon('refresh')}</button><button class="icon-button" data-action="uptime-edit" data-id="${esc(m.id)}" aria-label="Editar">${icon('edit')}</button><button class="icon-button danger" data-action="uptime-del" data-id="${esc(m.id)}" data-name="${esc(m.name)}" aria-label="Apagar">${icon('trash')}</button></span></div>`).join('')}</div>`
        : `<div class="panel-body">${H.empty('Sem monitores', 'Adiciona o endereço de um site (https://…) ou uma porta (127.0.0.1:5432) e o painel vigia por ti.', 'activity', H.btn('Criar o primeiro monitor', 'uptime-new', 'plus', 'primary'))}</div>`) + `</section>`;
  },
});

/* ---------- ações ---------- */
const opsRefresh = tab => async () => { App.ctx.state.extra = await ServerLoad[tab](); App.rerender(); };
const cronForm = job => UI.form({
  title: job ? 'Editar tarefa' : 'Nova tarefa agendada', icon: 'clock', submitLabel: 'Guardar tarefa',
  intro: H.notice('O comando corre como o utilizador escolhido. Para ver o resultado usa o botão do terminal na lista.', ''),
  values: job ? { ...job, preset: CRON_PRESETS.find(p => p[0] === job.schedule)?.[0] ?? '' } : { user: 'root', preset: '0 3 * * *', schedule: '0 3 * * *', enabled: true },
  fields: [
    { name: 'name', label: 'Nome', required: true, maxlength: 80, wide: true, placeholder: 'Cópia de segurança diária' },
    { name: 'preset', label: 'Quando correr', type: 'select', wide: true, options: CRON_PRESETS.map(([value, label]) => ({ value, label })) },
    { name: 'schedule', label: 'Horário (cron)', required: true, mono: true, wide: true, placeholder: '0 3 * * *', help: 'minuto hora dia mês dia-da-semana. Ex.: <code>*/10 * * * *</code> = a cada 10 minutos.' },
    { name: 'user', label: 'Utilizador', type: 'select', options: (App.ctx.state.extra?.users?.length ? App.ctx.state.extra.users : ['root']).map(u => ({ value: u, label: u })) },
    { name: 'command', label: 'Comando', required: true, wide: true, mono: true, maxlength: 500, placeholder: '/usr/bin/certbot renew --quiet' },
    { name: 'enabled', label: 'Tarefa ativa', type: 'switch', wide: true },
  ],
  onChange(d, h) { if (d.preset) { const s = $('[name=schedule]', h.el); if (s && s.value !== d.preset) s.value = d.preset; } },
  async onSubmit(v) { await post('/ops/cron', { id: job?.id || null, name: v.name, schedule: v.schedule, user: v.user, command: v.command, enabled: !!v.enabled }); UI.toast('Tarefa guardada.', { type: 'success' }); App.ctx.state.extra = await ServerLoad.cron(); App.rerender(); },
});
const monitorForm = m => UI.form({
  title: m ? 'Editar monitor' : 'Novo monitor', icon: 'activity', submitLabel: 'Guardar',
  values: m || { kind: 'http', interval: 2, enabled: true },
  fields: [
    { name: 'name', label: 'Nome', required: true, maxlength: 80, wide: true, placeholder: 'Site principal' },
    { name: 'kind', label: 'Tipo', type: 'choice', wide: true, options: [{ value: 'http', label: 'Site (HTTP/HTTPS)', description: 'Falha se não responder ou der erro 5xx/404' }, { value: 'tcp', label: 'Porta (TCP)', description: 'Falha se a porta não aceitar ligações' }] },
    { name: 'target', label: 'Endereço', required: true, wide: true, mono: true, placeholder: 'https://exemplo.pt ou 127.0.0.1:5432' },
    { name: 'interval', label: 'Verificar de (minutos)', type: 'number', min: 1, max: 60 },
    { name: 'enabled', label: 'Monitor ativo', type: 'switch', wide: true },
  ],
  async onSubmit(v) { await post('/ops/uptime', { id: m?.id || null, name: v.name, kind: v.kind, target: v.target, interval: Number(v.interval) || 2, enabled: !!v.enabled }); UI.toast('Monitor guardado.', { type: 'success' }); App.ctx.state.extra = await ServerLoad.uptime(); App.rerender(); },
});
const keyForm = user => UI.form({
  title: 'Adicionar chave SSH', eyebrow: user, icon: 'key', submitLabel: 'Autorizar chave',
  intro: H.notice('Cola a chave <strong>pública</strong> (ficheiro <code>id_ed25519.pub</code>). Nunca coles a chave privada. Para criar uma: <code>ssh-keygen -t ed25519</code>.', ''),
  fields: [{ name: 'key', label: 'Chave pública', type: 'textarea', rows: 4, required: true, wide: true, mono: true, placeholder: 'ssh-ed25519 AAAAC3Nz… o-teu-portatil' }],
  async onSubmit(v) { await post('/ops/access/keys', { user, key: v.key }); UI.toast('Chave autorizada.', { type: 'success' }); App.ctx.state.extra = await ServerLoad.acessos(); App.rerender(); },
});

Object.assign(ACTIONS, {
  'page-refresh': async el => { el.classList.add('is-busy'); Net.cache.clear(); await App.navigate({ keepScroll: true, forced: true }); UI.toast('Atualizado.', { type: 'success', duration: 1200 }); },
  'ops-refresh': async () => { Net.cache.clear(); await opsRefresh('manutencao')(); UI.toast('Atualizado.', { type: 'success', duration: 1500 }); },
  'ops-clean': () => {
    const ids = $$('[data-clean]:checked:not(:disabled)').map(c => c.dataset.clean), items = App.ctx.state.extra.items.filter(i => ids.includes(i.id));
    if (!ids.length) { UI.toast('Seleciona o que limpar.', { type: 'warning' }); return; }
    const risky = items.some(i => !i.default);
    operation({ title: 'Limpar o servidor', icon: 'trash', danger: risky, confirmLabel: 'Limpar', message: risky ? 'Vais eliminar imagens ou containers do Docker. Confirma a lista: o que sair não volta. Volumes e bases de dados ficam intactos.' : 'Só se apagam caches e logs já arquivados. Os teus sites, bases de dados e volumes ficam intactos.', details: items.map(i => `${esc(i.title)} · ${i.count} ${i.count === 1 ? 'item' : 'itens'}${i.size ? ' · ' + fmt.bytes(i.size) : ''}`), request: () => post('/ops/maintenance/clean', { ids, keep: Maint.keep }) });
  },
  'cron-new': () => cronForm(null),
  'cron-edit': el => cronForm(App.ctx.state.extra.jobs.find(j => j.id === el.dataset.id)),
  'cron-del': el => operation({ title: 'Apagar tarefa', danger: true, icon: 'trash', confirmLabel: 'Apagar', message: `A tarefa <strong>${esc(el.dataset.name)}</strong> deixa de correr.`, request: () => api('/ops/cron/' + el.dataset.id, { method: 'DELETE' }), success: 'Tarefa apagada.' }),
  'cron-run': el => operation({ title: 'Executar agora', icon: 'play', confirmLabel: 'Executar', message: 'A tarefa corre já uma vez, fora do horário, e o resultado aparece no log da operação.', request: () => post(`/ops/cron/${el.dataset.id}/run`) }),
  'cron-log': async el => { const r = await api(`/ops/cron/${el.dataset.id}/log`, { force: true }); const h = UI.dialog({ title: 'Última saída da tarefa', icon: 'terminal', size: 'lg', body: `<pre class="log">${esc(r.log || 'Ainda não há saída: a tarefa não correu pelo horário.')}</pre>` }); h.setFooter('<button class="button primary" data-close>Fechar</button>'); },
  'key-add': el => keyForm(el.dataset.user),
  'key-del': el => operation({ title: 'Remover chave SSH', danger: true, icon: 'key', confirmLabel: 'Remover', message: `A chave <code>${esc(el.dataset.fp)}</code> deixa de poder entrar como <strong>${esc(el.dataset.user)}</strong>.`, request: () => api(`/ops/access/keys?user=${encodeURIComponent(el.dataset.user)}&fp=${encodeURIComponent(el.dataset.fp)}`, { method: 'DELETE' }), success: 'Chave removida.' }),
  'linuxuser-new': () => UI.form({
    title: 'Novo utilizador', icon: 'user', submitLabel: 'Criar utilizador',
    intro: H.notice('A conta é criada <strong>sem palavra-passe</strong> e só entra com a chave SSH que colares. É a forma mais segura.', ''),
    fields: [{ name: 'name', label: 'Nome de utilizador', required: true, pattern: '[a-z_][a-z0-9_-]{0,30}', patternMessage: 'Minúsculas, números, - e _.', wide: true, mono: true }, { name: 'sudo', label: 'Administrador (pode usar sudo)', type: 'switch', wide: true }, { name: 'key', label: 'Chave pública SSH', type: 'textarea', rows: 4, required: true, wide: true, mono: true }],
    async onSubmit(v) { await post('/ops/access/users', { name: v.name, sudo: !!v.sudo, key: v.key }); UI.toast('Utilizador criado.', { type: 'success' }); App.ctx.state.extra = await ServerLoad.acessos(); App.rerender(); },
  }),
  'ssh-harden': () => operation({ title: 'Desativar a palavra-passe no SSH', icon: 'lock', confirmLabel: 'Desativar', message: 'O SSH passa a aceitar só chaves e o root só entra com chave. Confirma que consegues entrar com a tua chave noutra janela antes de fechar esta sessão.', request: () => post('/ops/access/sshd', { password_auth: false, root_login: 'prohibit-password' }), success: 'SSH protegido: só aceita chaves.' }),
  'ssh-open': () => operation({ title: 'Voltar a permitir a palavra-passe', danger: true, icon: 'unlock', confirmLabel: 'Permitir', message: 'O SSH volta a aceitar palavra-passe. É menos seguro.', request: () => post('/ops/access/sshd', { password_auth: true, root_login: 'prohibit-password' }), success: 'Palavra-passe permitida.' }),
  'uptime-new': () => monitorForm(null),
  'uptime-edit': el => monitorForm(App.ctx.state.extra.monitors.find(m => m.id === el.dataset.id)),
  'uptime-del': el => operation({ title: 'Apagar monitor', danger: true, icon: 'trash', confirmLabel: 'Apagar', message: `<strong>${esc(el.dataset.name)}</strong> deixa de ser vigiado.`, request: () => api('/ops/uptime/' + el.dataset.id, { method: 'DELETE' }), success: 'Monitor apagado.' }),
  'uptime-check': async el => { const r = await post(`/ops/uptime/${el.dataset.id}/check`); UI.toast(r.ok ? `Online · ${r.latency} ms` : `Sem resposta: ${r.detail}`, { type: r.ok ? 'success' : 'error' }); },
  'uptime-sites': async () => { for (const s of App.ctx.state.extra.suggestions.filter(s => !App.ctx.state.extra.monitors.some(m => m.target === s.url))) await post('/ops/uptime', { name: s.name, kind: 'http', target: s.url, interval: 2, enabled: true }); App.ctx.state.extra = await ServerLoad.uptime(); App.rerender(); UI.toast('Sites adicionados ao monitor.', { type: 'success' }); },
});

Object.assign(ACTIONS, {
  'dotnet-check': () => operation({ title: 'Verificar ASP.NET', icon: 'zap', confirmLabel: 'Verificar', message: 'Pode descarregar o SDK .NET da Microsoft (cerca de 220 MB) e demorar alguns minutos.', request: () => post('/runtimes/dotnet/check') }),
});
