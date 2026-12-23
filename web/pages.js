/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:0ecff6f226d0e963 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* Page modules. Each page: { title, render(ctx) -> html, mount?(ctx, root) }.
   ctx gives lifecycle helpers: every(ms, fn), onLive(fn), onLeave(fn), rerender(), go(hash). */

const RUNTIMES = { static: ['Site estático', 'globe', 'Ficheiros servidos diretamente pelo Nginx.'], node: ['Node.js', 'box', 'Processo npm start gerido pelo systemd.'], php: ['PHP-FPM', 'terminal', 'Pedidos PHP processados pelo PHP-FPM.'], python: ['Python', 'cpu', 'Gunicorn ou Uvicorn num ambiente virtual, gerido pelo systemd.'], docker: ['Docker Compose', 'layers', 'Stack Compose do repositório, publicada em 127.0.0.1.'] };
const CATALOG = {
  nginx: ['Nginx', 'Web server e reverse proxy para múltiplos domínios.', 'globe', 'nginx'],
  postgresql: ['PostgreSQL', 'Base de dados relacional com inventário e backups.', 'database'],
  mariadb: ['MariaDB', 'Motor de base de dados compatível com MySQL.', 'database'],
  redis: ['Redis', 'Cache em memória e filas para as aplicações.', 'layers'],
  restic: ['restic', 'Cópias de segurança cifradas e incrementais.', 'database'],
  rclone: ['rclone', 'Liga as cópias de segurança à nuvem (Google Drive, S3, Dropbox…).', 'globe'],
  certbot: ['Certbot', 'Certificados TLS e renovação com Let’s Encrypt.', 'lock', 'certbot'],
  fail2ban: ['Fail2ban', 'Proteção contra tentativas repetidas de acesso.', 'shield'],
  nodejs: ['Node.js + npm', 'Runtime e dependências para aplicações JavaScript.', 'box'],
  php: ['PHP-FPM', 'Processamento PHP para os teus sites.', 'terminal'],
  docker: ['Docker', 'Motor de containers e Docker Compose.', 'layers'],
  ufw: ['UFW', 'Firewall simples para fechar as portas que não usas.', 'shield'],
  'certbot-cloudflare': ['Certbot Cloudflare', 'Certificados wildcard validados pela API da Cloudflare.', 'lock'],
  'python-venv': ['Python (venv)', 'Ambientes virtuais e pip para aplicações Python.', 'cpu'],
  composer: ['Composer', 'Gestor de dependências PHP.', 'box'],
  'build-tools': ['Ferramentas de compilação', 'Compilador e make para dependências nativas.', 'terminal'],
};
const slugify = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').replace(/^[^a-z]+/, '').slice(0, 31);
const DOMAIN_RE = /^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/;
/* Os títulos dos trabalhos são texto do painel, mesmo dentro de tabelas (onde os nomes não se traduzem). */
const jobKind = kind => { const [label, ico] = jobKindRaw(kind); return [I18n.t(label), ico]; };
const jobKindRaw = kind => {
  const p = String(kind || '').split('.');
  const map = { delete: 'Eliminar', deploy: 'Deploy', rollback: 'Rollback', tls: 'Certificado TLS', install: 'Instalação', backup: 'Backup', start: 'Iniciar', stop: 'Parar', restart: 'Reiniciar', reload: 'Recarregar' };
  if (p[0] === 'site') return [`${map[p[2]] || p[2]} · ${p[1]}`, p[2] === 'tls' ? 'lock' : p[2] === 'rollback' ? 'refresh' : 'rocket'];
  if (p[0] === 'package') return [`${p[1] === 'remove' ? 'Remover' : 'Instalar'} ${p[2]}`, p[1] === 'remove' ? 'trash' : 'download'];
  if (p[0] === 'catalog') return [`Instalar container ${p[1]}`, 'download'];
  if (p[0] === 'adopted') return [`${p[2] === 'rollback' ? 'Repor versão' : 'Publicar'} · ${p[1]}`, p[2] === 'rollback' ? 'refresh' : 'rocket'];
  if (p[0] === 'app') return [`${({ start: 'Iniciar', stop: 'Parar', restart: 'Reiniciar', remove: 'Eliminar', clean: 'Limpar' })[p.at(-1)] || p.at(-1)} aplicação ${p[1]}`, 'box'];
  if (['image', 'volume', 'network'].includes(p[0])) return [p[1] === 'cleanup' ? 'Limpar imagens antigas' : `Eliminar ${({ image: 'imagem', volume: 'volume', network: 'rede' })[p[0]]} ${p[1]}`, 'trash'];
  if (p[0] === 'service') return [`${map[p[2]] || p[2]} ${p[1]}`, 'layers'];
  if (p[0] === 'container') return [`${map[p[2]] || p[2]} container ${p[1].slice(0, 12)}`, 'box'];
  if (p[0] === 'database') return p[1] === 'restore' ? [`Repor base de dados ${p.slice(2).join('.')}`, 'refresh'] : p[1] === 'drop' ? [`Eliminar ${p.slice(2).join(' ')}`, 'trash'] : [({ scheduled: 'Backup agendado', all: 'Backup das bases de dados', upload: 'Envio de backup' })[p[2]] || `Backup ${p.slice(2).join('.')}`, 'database'];
  if (p[0] === 'maintenance') return ['Limpeza do servidor', 'trash'];
  if (p[0] === 'tuning') return [p[1] === 'revert' ? 'Reverter ajustes' : 'Aplicar ajustes', 'settings'];
  if (p[0] === 'snapshot') return [p[1] === 'restore' ? 'Restaurar cópia do painel' : 'Cópia do painel', 'archive'];
  if (p[0] === 'backup' && p[1] === 'test') return ['Teste de ligação ao destino', 'archive'];
  if (p[0] === 'backup') return [(({ run: 'Backup', restore: 'Restauro de backup', upload: 'Envio para destino' })[p[1]] || 'Backup') + (p[2] ? ` · ${p[2] === 'files' ? 'ficheiros' : p.slice(2).join('.')}` : ''), 'archive'];
  if (p[0] === 'cron') return [`Tarefa agendada · ${p.slice(1).join(' ')}`, 'clock'];
  if (p[0] === 'timer') return [`${p.at(-1) === 'enable' ? 'Ativar' : 'Desativar'} ${p.slice(1, -1).join('.')}`, 'clock'];
  if (p[0] === 'stack') return [`${({ up: 'Publicar', delete: 'Eliminar', stop: 'Parar', restart: 'Reiniciar', pull: 'Atualizar' })[p[1]] || p[1]} stack ${p.slice(2).join('.')}`, 'box'];
  if (p[0] === 'fail2ban') return [`${p[1] === 'ban' ? 'Banir' : 'Desbloquear'} ${p.slice(2).join('.')}`, 'shield'];
  if (p[0] === 'zone') return ['Certificado wildcard', 'lock'];
  if (p[0] === 'api') return [`${map[p[2]] || ({ nginx: 'Nginx', delete: 'Remover' }[p[2]] || p[2])} · API ${p[1]}`, 'plug'];
  if (p[0] === 'panel') return [p[1] === 'rollback' ? 'Repor versão do painel' : 'Atualizar o painel', 'download'];
  if (p[0] === 'firewall') return [`Firewall · ${p.slice(1).join(' ')}`, 'shield'];
  if (p[0] === 'domain') return [`${({ create: 'Criar', delete: 'Remover', connect: 'Ligar', tls: 'HTTPS' }[p.at(-1)] || p.at(-1))} ${p.slice(1, -1).join('.')}`, 'globe'];
  if (p[0] === 'certificate') return [`Renovar certificado ${p.slice(1, -1).join('.')}`, 'lock'];
  return [kind, 'activity'];
};
const jobDuration = j => j.finished ? fmt.duration(j.finished - j.created) : j.status === 'running' ? fmt.duration(Date.now() / 1000 - j.created) : '—';

/* ---------------- shared widgets ---------------- */
function jobsTable(id, jobs, compact = false) {
  return UI.table({
    id, rows: jobs, pageSize: compact ? 6 : 20, search: !compact, footer: !compact, sort: ['created', 'desc'],
    filters: compact ? null : { get: j => j.status, options: [{ value: 'running', label: 'Em execução' }, { value: 'success', label: 'Concluídas' }, { value: 'failed', label: 'Falhadas' }, { value: 'interrupted', label: 'Interrompidas' }] },
    searchKeys: j => [j.kind, j.id, j.status], searchPlaceholder: 'Pesquisar operações…',
    onRow: j => Jobs.open(j.id),
    columns: [
      { key: 'kind', label: 'Operação', render: (j, q) => { const [label, ico] = jobKind(j.kind); return `<span class="table-name">${H.tile(ico, j.status === 'failed' ? 'red' : j.status === 'success' ? 'teal' : '', 'sm')}<span><strong>${highlight(label, q)}</strong><small class="mono">${esc(j.id)}</small></span></span>`; } },
      { key: 'status', label: 'Estado', render: j => badge(j.status) },
      { key: 'created', label: 'Início', render: j => `<span title="${esc(fmt.date(j.created))}">${fmt.ago(j.created)}</span>` },
      ...(compact ? [] : [{ key: 'duration', label: 'Duração', sort: j => (j.finished || Date.now() / 1000) - j.created, render: j => `<span class="num">${jobDuration(j)}</span>` }]),
      { label: '', sort: false, align: 'right', render: j => `<button class="button tiny" data-action="job" data-id="${esc(j.id)}">${icon('terminal')}Log</button>` },
    ],
    empty: H.empty('Ainda sem operações', 'Deploys, instalações e backups aparecem aqui com o respetivo log.', 'git'),
  });
}
/* Atividade recente em lista: cabe sempre na largura do cartão, sem barras de deslocamento. */
function activityList(jobs, limit = 6) {
  const rows = [...(jobs || [])].sort((a, b) => b.created - a.created).slice(0, limit);
  if (!rows.length) return `<div class="panel-body">${H.empty('Ainda sem operações', 'Deploys, instalações e backups aparecem aqui com o respetivo log.', 'git')}</div>`;
  return `<ul class="activity">${rows.map(j => {
    const [label, ico] = jobKind(j.kind), tone = ['failed', 'interrupted'].includes(j.status) ? 'bad' : j.status === 'success' ? 'ok' : 'info';
    return `<li><button type="button" data-action="job" data-id="${esc(j.id)}">${H.tile(ico, tone, 'sm')}<span class="act-text"><strong>${esc(label)}</strong><small title="${esc(fmt.date(j.created))}">${fmt.ago(j.created)}</small></span>${badge(j.status)}</button></li>`;
  }).join('')}</ul>`;
}
function sitesTable(id, sites, compact = false) {
  return UI.table({
    id, rows: sites, pageSize: compact ? 5 : 20, search: !compact, footer: !compact, searchPlaceholder: 'Pesquisar sites, domínios, repositórios…',
    searchKeys: s => [s.name, s.domain, s.id, s.repository, s.runtime], onRow: s => App.go('sites/' + s.id),
    filters: compact ? null : { get: s => s.runtime, options: Object.entries(RUNTIMES).map(([v, [l]]) => ({ value: v, label: l })) },
    columns: [
      { key: 'name', label: 'Site / aplicação', render: (s, q) => `<span class="table-name">${H.tile(RUNTIMES[s.runtime]?.[1] || 'globe', s.runtime === 'node' ? 'teal' : s.runtime === 'php' ? 'violet' : '', 'sm')}<span><strong>${highlight(s.name, q)}</strong><small>${highlight(s.domain, q)}</small></span></span>` },
      { key: 'status', label: 'Estado', render: s => badge(...siteStatus(s)) },     // o mesmo estado que em Sites e aplicações
      ...(compact ? [] : [{ key: 'runtime', label: 'Runtime', render: s => `<span class="badge plain">${esc(RUNTIMES[s.runtime]?.[0] || s.runtime)}</span>` }, { key: 'branch', label: 'Branch', render: s => `<code>${esc(s.branch)}</code>` }]),
      { key: 'deployed_at', label: 'Último deploy', render: s => s.deployed_at ? `<strong class="mono">${esc(s.commit?.slice(0, 7) || '—')}</strong><small>${fmt.ago(s.deployed_at)}</small>` : '<span class="faint">Por publicar</span>' },
      { label: '', sort: false, align: 'right', render: s => `<a class="icon-button" href="#sites/${esc(s.id)}" aria-label="Gerir ${esc(s.name)}">${icon('chevron')}</a>` },
    ],
    empty: H.empty('O teu próximo projeto começa aqui', 'Adiciona um domínio e um repositório GitHub. O XDC prepara a estrutura para publicares o site.', 'globe', H.btn('Criar primeiro site', 'new-site', 'plus', 'primary')),
  });
}
/* «O que mais pesa»: por aplicação (somando os processos com o mesmo nome), para responder a «quem está a gastar a memória, o CPU ou o disco?» */
const Cons = {
  row(name, sub, value, pct, cls = '') {
    return `<div class="cons-row"><div class="cons-name"><strong class="truncate" title="${esc(name)}">${esc(name)}</strong>${sub ? `<small class="muted">${esc(sub)}</small>` : ''}</div><span class="num">${value}</span>${H.bar(Math.max(2, Math.min(100, pct || 0)), cls)}</div>`;
  },
  sub: g => g.count > 1 ? `${g.count} processos` : '1 processo',
  mem: (rows, total, n = 8) => (rows || []).slice(0, n).map(g => Cons.row(g.name, Cons.sub(g), fmt.bytes(g.memory), g.memory / Math.max(1, total) * 100, 'teal')),
  cpu: (rows, n = 8) => (rows || []).slice(0, n).map(g => Cons.row(g.name, Cons.sub(g), fmt.pct(g.cpu), g.cpu, '')),
  io(rows, n = 8) { const max = Math.max(1, ...(rows || []).map(g => g.io)); return (rows || []).slice(0, n).map(g => Cons.row(g.name, Cons.sub(g), fmt.rate(g.io), g.io / max * 100, 'orange')); },
  panel(title, sub, rows, empty, link = '') {
    return `<section class="panel"><div class="panel-head"><div><h2>${title}</h2><p>${sub}</p></div>${link ? `<a class="section-link" href="${link[0]}">${link[1]} ${icon('chevron')}</a>` : ''}</div>${rows.length ? `<div class="cons-list">${rows.join('')}</div>` : `<div class="panel-body"><p class="muted">${empty}</p></div>`}</section>`;
  },
};
function processTable(id, rows, compact = false) {
  return UI.table({
    id, rows, pageSize: compact ? 6 : 25, search: !compact, footer: !compact, sort: compact ? null : ['memory', 'desc'], searchPlaceholder: 'Pesquisar por nome, PID ou utilizador…',
    searchKeys: p => [p.name, p.pid, p.user], onRow: p => Processes.open(p.pid),
    columns: [
      { key: 'name', label: 'Processo', render: (p, q) => `<strong>${highlight(p.name, q)}</strong><small>${highlight(p.user || '—', q)}</small>` },
      { key: 'pid', label: 'PID', align: 'right', render: (p, q) => `<span class="num">${highlight(p.pid, q)}</span>` },
      { key: 'cpu', label: 'CPU', align: 'right', render: p => `<span class="num">${fmt.pct(p.cpu)}</span>` },
      { key: 'memory', label: 'Memória', align: 'right', render: p => `<span class="num">${fmt.bytes(p.memory)}</span>` },
    ],
    empty: H.empty('A recolher processos', 'A recolha corre em segundo plano a cada 15 segundos.', 'cpu'),
  });
}
function recommendationsMarkup(alerts = []) {
  return alerts.length ? alerts.map(a => `<div class="recommendation ${a.level}"><i>${icon(a.level === 'warning' ? 'warning' : 'info')}</i><div><h3>${esc(a.title)}</h3><p>${esc(a.detail)}</p></div></div>`).join('')
    : `<div class="healthy">${icon('check-circle')}<div><strong>Recursos dentro dos limites</strong><p>Sem pressão elevada de CPU, memória ou armazenamento na amostra atual.</p></div></div>`;
}

/* ---------------- process & job drawers ---------------- */
const Processes = {
  async open(pid) {
    const h = UI.dialog({ drawer: true, title: 'Processo ' + pid, eyebrow: 'Inspeção de processo', icon: 'cpu', body: H.skeleton().replace('metrics-grid', 'grid grid-2') });
    const load = async () => {
      try {
        const p = await api('/processes/' + encodeURIComponent(pid));
        h.setTitle(`${p.name} · ${p.pid}`);
        const mem = p.memory || {}, cpu = p.cpu_times || {};
        h.setBody(`<div class="grid grid-2 mb">
            <div class="panel"><div class="panel-body pad"><small class="muted">Memória residente</small><div class="metric-value">${fmt.bytes(mem.rss)}</div><small class="muted">${fmt.pct(p.memory_percent, 2)} da RAM total</small></div></div>
            <div class="panel"><div class="panel-body pad"><small class="muted">Tempo de CPU</small><div class="metric-value">${fmt.duration((cpu.user || 0) + (cpu.system || 0))}</div><small class="muted">utilizador ${fmt.num(cpu.user, 1)} s · sistema ${fmt.num(cpu.system, 1)} s</small></div></div>
          </div>
          ${H.panel('Identificação', `<div class="panel-body">${H.kv([['Estado', badge(p.status)], ['Utilizador', esc(p.username)], ['Iniciado', `${esc(fmt.date(p.created))} <small class="muted">(${fmt.ago(p.created)})</small>`], ['Threads', fmt.num(p.threads)], ['Prioridade (nice)', esc(p.nice ?? '—')], ['Processo pai', p.parent ? `<button class="file-link" data-action="process" data-pid="${p.parent.pid}">${esc(p.parent.name)} · ${p.parent.pid}</button>` : '—'], ['Ligações de rede', fmt.num(p.connections)], ['Ficheiros abertos', fmt.num(p.open_files)], ['Memória virtual', fmt.bytes(mem.vms)], p.io ? ['I/O lido / escrito', `${fmt.bytes(p.io.read_bytes)} / ${fmt.bytes(p.io.write_bytes)}`] : null])}</div>`)}
          ${p.exe || p.cmdline ? H.panel('Execução', `<div class="panel-body">${H.kv([['Executável', `<code class="break">${esc(p.exe || '—')}</code>`], ['Diretório', `<code class="break">${esc(p.cwd || '—')}</code>`]], 'left')}${p.cmdline ? `<pre class="mt">${esc(p.cmdline)}</pre>` : ''}</div>`) : ''}
          ${p.children?.length ? H.panel(`Processos filho <span class="count">${p.children.length}</span>`, `<div class="panel-body">${p.children.map(c => `<button class="chip" data-action="process" data-pid="${c.pid}">${esc(c.name)} · ${c.pid}</button>`).join(' ')}</div>`) : ''}
          <p class="faint mb"><small>Inspeção apenas de leitura. O painel não envia sinais a processos.</small></p>`);
        h.setFooter(`<span class="left">${icon('clock')} Atualizado ${fmt.time(Date.now() / 1000)}</span><button class="button" data-close>Fechar</button><button class="button" data-refresh>${icon('refresh')}Atualizar</button>`);
        $('[data-refresh]', h.el).onclick = load;
      } catch (e) { h.setBody(H.empty('Processo indisponível', esc(e.message), 'warning')); }
    };
    await load();
  },
};

const Jobs = {
  async open(id) {
    let timer, follow = true, lastLog = null;
    const h = UI.dialog({ drawer: true, size: 'lg', title: 'Operação', eyebrow: 'Detalhes da operação', icon: 'terminal', body: H.skeleton(), onClose: () => clearInterval(timer) });
    const render = async first => {
      const j = await api('/jobs/' + encodeURIComponent(id), { noCache: true }).catch(e => { if (e.status === 404) return null; throw e; });
      if (!j) { h.setBody(H.empty('Operação não encontrada', 'Pode ter sido removida do histórico recente.', 'warning')); clearInterval(timer); return; }
      const [label, ico] = jobKind(j.kind);
      if (first) {
        h.setTitle(label);
        h.setBody(`<div class="job-meta"><div><small>Estado</small><strong data-j="status">${badge(j.status)}</strong></div><div><small>Início</small><strong>${esc(fmt.date(j.created))}</strong></div><div><small>Duração</small><strong class="num" data-j="duration">${jobDuration(j)}</strong></div></div>
          <div class="row mb"><span class="muted"><small>ID <code>${esc(j.id)}</code> · <code>${esc(j.kind)}</code></small></span><span class="spacer"></span><label class="check field" data-j-follow><span class="switch"><input type="checkbox" checked data-follow><span></span></span><small>Seguir log</small></label></div>
          <pre class="log" data-j="log"></pre>`);
        h.setFooter(`<span class="left" data-j="foot"></span><button class="button" data-copy-log>${icon('copy')}Copiar</button><button class="button" data-dl-log>${icon('download')}Descarregar</button><button class="button primary" data-close>Fechar</button>`);
        $('[data-follow]', h.el).onchange = e => follow = e.target.checked;
        $('[data-copy-log]', h.el).onclick = () => copyText(lastLog || '');
        $('[data-dl-log]', h.el).onclick = () => downloadFile(lastLog || '', `xdc-${j.kind}-${j.id}.log`);
      }
      $('[data-j="status"]', h.el).innerHTML = badge(j.status);
      setText($('[data-j="duration"]', h.el), jobDuration(j));
      setText($('[data-j="foot"]', h.el), ['running', 'queued'].includes(j.status) ? 'A atualizar automaticamente…' : 'Operação terminada');
      if (j.log !== lastLog) {
        lastLog = j.log; const pre = $('[data-j="log"]', h.el);
        pre.innerHTML = (j.log || 'A aguardar execução…').split('\n').map(l => { const e = esc(l); return /error|erro|failed|falhou|fatal/i.test(l) ? `<span class="l-err">${e}</span>` : /warn|aviso/i.test(l) ? `<span class="l-warn">${e}</span>` : /conclu|success|ok\b|✓/i.test(l) ? `<span class="l-ok">${e}</span>` : e; }).join('\n');
        if (follow) pre.scrollTop = pre.scrollHeight;
      }
      if (!['running', 'queued'].includes(j.status)) clearInterval(timer);
    };
    try { await render(true); timer = setInterval(() => render(false).catch(() => {}), 2000); } catch (e) { h.setBody(H.empty('Não foi possível abrir a operação', esc(e.message), 'warning')); }
  },
};

/** Confirm, run, then follow the queued job. */
async function operation({ title, message, details, danger, confirmLabel = 'Executar', icon: ico, request, typeToConfirm, success = 'Operação concluída.' }) {
  const result = await UI.confirm({ title, message, details, danger, confirmLabel, icon: ico, typeToConfirm, action: request });
  if (!result) return;
  if (result.job_id) { Jobs.track(result.job_id, title); Jobs.open(result.job_id); }
  else UI.toast(success, { type: 'success' });
  App.refreshSoon();
}

/* ---------------- forms ---------------- */
const Forms = {
  async editSite(id) {
    const { site: s } = await api('/sites/' + encodeURIComponent(id), { force: true });
    UI.form({
      title: 'Editar projeto', eyebrow: s.id, icon: 'edit', values: s, submitLabel: 'Guardar alterações', footnote: 'Publica para aplicar as alterações.',
      fields: [
        { name: 'name', label: 'Nome', required: true, maxlength: 80, wide: true },
        { name: 'repository', label: 'Repositório GitHub', type: 'url', required: true, wide: true },
        { name: 'branch', label: 'Branch', required: true },
        ...(['static', 'node'].includes(s.runtime) ? [{ name: 'runtime', label: 'Tipo', type: 'select', options: [{ value: 'static', label: 'Site estático (só ficheiros, Nginx)' }, { value: 'node', label: 'Node.js (processo com npm start)' }], help: 'Escolhe Node.js quando o projeto tem o seu próprio servidor.' }] : []),
        ...(s.runtime === 'static' ? [{ name: 'public_dir', label: 'Pasta publicada', mono: true, help: 'Só para site estático.' }] : []),
        { name: 'build', label: 'Build', type: 'select', options: [{ value: 'none', label: 'Sem build' }, { value: 'npm', label: 'npm ci + npm run build' }] },
        { name: 'credential', label: 'Conta GitHub', type: 'select', value: s.credential || '', options: [{ value: '', label: 'Repositório público' }, ...(await GitCheck.load(true)).map(c => ({ value: c.id, label: `${c.label} · @${c.login}` }))] },
        { name: 'auto_deploy', label: 'Publicar automaticamente quando houver commits novos', type: 'switch', value: !!s.auto_deploy, help: 'O painel verifica o GitHub a cada 10 minutos.' },
      ],
      async onSubmit(data) { await patch('/sites/' + id, { ...data, credential: data.credential || null }); UI.toast('Projeto atualizado. Publica para aplicar.', { type: 'success' }); App.rerender(); },
    });
  },
  async environment(id) {
    const data = await api('/sites/' + id + '/environment', { force: true });
    UI.form({
      title: 'Substituir todas as variáveis', eyebrow: id, icon: 'key', size: 'lg', submitLabel: 'Substituir variáveis',
      intro: H.notice('Os valores atuais nunca são enviados ao navegador. Ao guardar, o conjunto completo é substituído.', 'warning'),
      fields: [
        { type: 'html', name: 'current', html: `<p class="mb"><small class="muted">Variáveis definidas:</small> ${data.keys.length ? data.keys.map(k => `<code>${esc(k)}</code>`).join(' ') : '<span class="faint">nenhuma</span>'}</p>` },
        { name: 'variables', label: 'Conjunto completo', type: 'textarea', rows: 10, wide: true, trim: false, mono: true, placeholder: 'DATABASE_URL=postgresql://…\nAPI_KEY=…', help: 'Uma variável por linha, no formato NOME=valor. Linhas iniciadas por # são ignoradas.' },
        { name: 'confirm', label: 'Confirmo que quero substituir todas as variáveis', type: 'checkbox', required: true },
      ],
      onSubmit: v => saveEnv(id, { mode: 'replace', dotenv: v.variables, restart: true }),
    });
  },
  tls(id, domain) {
    UI.form({
      title: 'Ativar HTTPS', eyebrow: domain, icon: 'lock', tone: 'teal', submitLabel: 'Emitir certificado',
      intro: H.notice(`O domínio <strong>${esc(domain)}</strong> deve apontar para este servidor e as portas 80/443 devem estar acessíveis.`),
      fields: [
        { name: 'email', label: 'Email para avisos do certificado', type: 'email', required: true, placeholder: 'admin@exemplo.pt', wide: true, autocomplete: 'email' },
        { name: 'terms', label: 'Aceito os termos de serviço do Let’s Encrypt', type: 'checkbox', required: true },
      ],
      async onSubmit(data) { const r = await post('/sites/' + id + '/tls', { email: data.email }); Jobs.track(r.job_id, 'Certificado TLS'); Jobs.open(r.job_id); },
    });
  },
  async webhook(id) {
    const ok = await UI.confirm({ title: 'Configurar deploy automático', icon: 'git', message: 'Será gerado um novo segredo para o webhook GitHub.', details: ['Se já existir um webhook, o segredo anterior deixa de funcionar.', 'O segredo é mostrado apenas uma vez.'], confirmLabel: 'Gerar segredo', action: () => post('/sites/' + id + '/webhook') });
    if (!ok) return;
    UI.form({
      title: 'Webhook GitHub', eyebrow: 'Deploy automático', icon: 'git', tone: 'teal', submitLabel: 'Concluído',
      intro: H.notice('No GitHub: <strong>Settings → Webhooks → Add webhook</strong>. Content type <code>application/json</code>, apenas o evento <code>push</code>. Copia o segredo antes de fechar.', 'warning'),
      fields: [{ name: 'url', label: 'Payload URL', type: 'copy', value: location.origin + ok.path, wide: true }, { name: 'secret', label: 'Secret · mostrado apenas agora', type: 'copy', value: ok.secret, wide: true }],
      dismissible: false, onSubmit: () => true,
    });
  },
  cloudflare() {
    UI.form({
      title: 'Ligar Cloudflare', eyebrow: 'Integração DNS', icon: 'cloud', tone: 'orange', submitLabel: 'Validar e ligar',
      intro: H.notice('O token fica guardado apenas no servidor. A integração cria registos sem alterar os existentes.'),
      fields: [
        { name: 'zone_id', label: 'Zone ID', required: true, pattern: '[a-f0-9]{32}', patternMessage: '32 caracteres hexadecimais (painel da zona → API).', mono: true, wide: true },
        { name: 'token', label: 'API Token', type: 'password', required: true, minlength: 20, wide: true, help: 'Permissões <code>Zone:Read</code> e <code>DNS:Edit</code> limitadas à zona pretendida.' },
      ],
      async onSubmit(data) { await post('/cloudflare/config', data); UI.toast('Cloudflare ligada com sucesso.', { type: 'success' }); App.rerender(); },
    });
  },
  dnsRecord() {
    UI.form({
      title: 'Criar registo DNS', eyebrow: 'Cloudflare', icon: 'cloud', tone: 'orange', submitLabel: 'Criar registo',
      fields: [
        { name: 'type', label: 'Tipo', type: 'choice', wide: true, value: 'A', options: [{ value: 'A', label: 'A', description: 'Endereço IPv4' }, { value: 'AAAA', label: 'AAAA', description: 'Endereço IPv6' }, { value: 'CNAME', label: 'CNAME', description: 'Alias para outro domínio' }] },
        { name: 'name', label: 'Nome completo', required: true, placeholder: 'app.exemplo.pt', validate: v => DOMAIN_RE.test(v.toLowerCase()) ? null : 'Domínio inválido.' },
        { name: 'content', label: 'Destino', required: true, placeholder: 'IP do servidor ou domínio', validate: (v, d) => d.type === 'A' ? (/^(\d{1,3}\.){3}\d{1,3}$/.test(v) ? null : 'IPv4 inválido.') : d.type === 'AAAA' ? (v.includes(':') ? null : 'IPv6 inválido.') : (DOMAIN_RE.test(v.toLowerCase()) ? null : 'Domínio inválido.') },
        { name: 'proxied', label: 'Ativar proxy Cloudflare', type: 'switch', help: 'Oculta o IP de origem e ativa a CDN.' },
      ],
      async onSubmit(data) { await post('/cloudflare/records', data); UI.toast('Registo DNS criado.', { type: 'success' }); App.rerender(); },
    });
  },
  async browseFiles(id, path = '') {
    const data = await api('/sites/' + encodeURIComponent(id) + '/files?path=' + encodeURIComponent(path), { force: true });
    const parts = path ? path.split('/') : [];
    const crumbs = `<div class="file-breadcrumb">${icon('folder')}<button data-action="browse-files" data-id="${esc(id)}" data-path="">${esc(id)}</button>${parts.map((p, i) => `<span class="faint">/</span><button data-action="browse-files" data-id="${esc(id)}" data-path="${esc(parts.slice(0, i + 1).join('/'))}">${esc(p)}</button>`).join('')}</div>`;
    const body = crumbs + (data.entries.length ? `<div class="panel">${UI.table({
      id: 'files', rows: data.entries, pageSize: 50, searchPlaceholder: 'Filtrar ficheiros…', footer: false,
      columns: [
        { key: 'name', label: 'Nome', render: (e, q) => e.directory ? `<button class="file-link" data-action="browse-files" data-id="${esc(id)}" data-path="${esc([path, e.name].filter(Boolean).join('/'))}">${icon('folder')}${highlight(e.name, q)}</button>` : `<span class="table-name">${icon('file')}<span>${highlight(e.name, q)}${e.symlink ? '<small>Ligação simbólica</small>' : ''}</span></span>` },
        { key: 'size', label: 'Tamanho', align: 'right', render: e => e.directory ? '<span class="faint">—</span>' : fmt.bytes(e.size) },
        { key: 'modified', label: 'Modificado', render: e => `<span title="${esc(fmt.date(e.modified))}">${fmt.ago(e.modified)}</span>` },
      ] })}</div>` : H.empty('Pasta vazia', 'Os ficheiros aparecem após o primeiro deploy.', 'folder'));
    const existing = UI.top();
    if (existing?.el.dataset.files === id) { existing.setBody(body); UI.mountTables(existing.el); return; }
    const h = UI.dialog({ title: 'Ficheiros do projeto', eyebrow: id, icon: 'folder', size: 'lg', drawer: true, body });
    h.el.dataset.files = id; UI.mountTables(h.el);
  },
};

/* ---------------- pages ---------------- */
const Pages = {};
const ACTIONS = {};
const PERIODS = [[1, '1 h'], [6, '6 h'], [24, '24 h'], [168, '7 d']];
const xlabels = hours => { const now = Date.now() / 1000; return Array.from({ length: 6 }, (_, i) => { const t = now - hours * 3600 * (1 - i / 5); return i === 5 ? 'agora' : new Date(t * 1000).toLocaleString(LOCALE, hours > 24 ? { day: '2-digit', month: 'short' } : { hour: '2-digit', minute: '2-digit' }); }); };
const xlabelsRange = times => { if (times.length < 2) return ['', '', '', '', '', 'agora']; const a = times[0], b = times.at(-1); return Array.from({ length: 6 }, (_, i) => i === 5 ? 'agora' : new Date((a + (b - a) * i / 5) * 1000).toLocaleTimeString(LOCALE, { hour: '2-digit', minute: '2-digit', second: '2-digit' })); };
const avg = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : 0;
const seg = (items, active, action, attr = 'value') => `<div class="button-group" role="group">${items.map(([v, l]) => `<button type="button" data-action="${action}" data-${attr}="${esc(v)}" aria-pressed="${String(v) === String(active)}" class="${String(v) === String(active) ? 'active' : ''}">${esc(l)}</button>`).join('')}</div>`;
const vtabs = (items, active, action) => `<div class="tabs" role="tablist">${items.map(([id, label, n]) => `<button type="button" role="tab" data-action="${action}" data-tab="${id}" class="${id === active ? 'active' : ''}" aria-selected="${id === active}">${esc(label)}${n != null ? `<span class="count">${n}</span>` : ''}</button>`).join('')}</div>`;
const switchBtn = (on, action, extra = '') => `<button type="button" class="switch-btn ${on ? 'on' : ''}" role="switch" aria-checked="${!!on}" data-action="${action}" ${extra}><span></span></button>`;

/* ---------------- Internet: velocidade real, latência, ligação e quantos visitantes o servidor consegue servir ---------------- */
const Internet = {
  LEVELS: { excellent: ['ok', 'Excelente'], good: ['ok', 'Boa'], fair: ['warn', 'Razoável'], poor: ['bad', 'Fraca'], offline: ['bad', 'Sem ligação'] },
  mbps: v => v == null ? '—' : `${v >= 100 ? Math.round(v) : Number(v).toFixed(1)} Mb/s`,
  link(l) {
    if (!l || !l.iface) return '—';
    const parts = [l.kind === 'wifi' ? 'Wi-Fi' : 'Cabo'];
    if (l.kind === 'wifi' && l.signal != null) parts.push(`${l.signal} dBm`);
    if (l.speed) parts.push(l.speed >= 1000 ? `${l.speed / 1000} Gb/s` : `${Math.round(l.speed)} Mb/s`);
    return parts.join(' · ');
  },
  strip(q) {
    const s = q.speed, lat = q.latency, loss = lat?.loss;
    return [['Descarga', Internet.mbps(s?.down)], ['Envio', Internet.mbps(s?.up)], ['Latência', lat?.avg != null ? `${Math.round(lat.avg)} ms` : '—'],
            ['Variação', lat ? `${Math.round(lat.jitter || 0)} ms` : '—'], ['Perda', loss != null ? `${loss}%` : '—'], ['Ligação', esc(Internet.link(q.link))]]
      .map(([k, v]) => `<div><small>${k}</small><strong>${v}</strong></div>`).join('');
  },
  advice(q) {
    const cap = q.capacity, why = q.grade?.reasons || [];
    return (cap ? `<p class="muted mt">Com esta ligação o servidor consegue servir cerca de <strong>${fmt.num(cap.visitors_per_min)}</strong> visitantes por minuto (páginas de ${Math.round(cap.page_kb / 1024)} MB), a ${Internet.mbps(cap.up)} de envio.</p>` : '<p class="muted mt">A velocidade ainda não foi medida: carrega em «Testar agora».</p>')
      + why.map(w => H.notice(esc(w), 'warning')).join('');
  },
  /** Ping no cartão «Rede» da Visão geral: a latência medida agora, com a cor da nota. */
  ping(q) {
    const avg = q?.latency?.avg;
    if (q?.disabled || avg == null) return '';
    return ` <em class="k-note ${(Internet.LEVELS[q.grade?.level] || ['mute'])[0]}">· ping ${Math.round(avg)} ms</em>`;
  },
  /** Gráfico da Visão geral: a latência de minuto a minuto, com a velocidade medida e a ligação por baixo. */
  card(q) {
    if (!q) return '';
    if (q.disabled) return `<section class="panel grow inet-card">${H.notice('As medições à internet estão desligadas (XDC_NO_PUBLIC_LOOKUP=1).')}</section>`;
    const g = Internet.LEVELS[q.grade?.level] || ['mute', '—'], tested = q.speed?.at ? `velocidade medida ${fmt.ago(q.speed.at)}` : 'velocidade por medir', vals = q.lat_history || [];
    return `<section class="panel grow inet-card"><div class="panel-head"><div><h2>Internet</h2><p>Latência de minuto a minuto · ${tested}</p></div><div class="row">${badge(g[0], g[1])}${H.btn(q.running ? 'A medir…' : 'Testar agora', 'net-test', 'refresh', 'sm', q.running ? 'disabled' : '')}<a class="section-link" href="#server/rede">Detalhes ${icon('chevron')}</a></div></div>`
      + `<div class="chart-box">${vals.length > 1 ? Chart.lines([{ vals, cls: 'k2', area: true, name: 'Latência' }], { w: 400, h: 140, cls: 'h-140', label: 'Latência até à internet', unit: 'ms', axis: true }) : H.empty('A recolher medições…', 'A latência é medida de minuto a minuto.', 'activity')}</div>`
      + `<div class="stat-strip">${Internet.strip(q)}</div>${(q.grade?.reasons || []).length ? `<div class="panel-body">${q.grade.reasons.map(w => H.notice(esc(w), 'warning')).join('')}</div>` : ''}</section>`;
  },
  /** Gráfico da Visão geral: visitas aos sites nas últimas 24 horas (registos do Nginx). */
  visits(v) {
    if (!v) return '';
    const s = v.series || [], tot = v.totals || {}, top = (v.top_sites || [])[0];
    const chart = v.available && s.length > 1
      ? Chart.lines([{ vals: s.map(x => x.pages || 0), cls: 'k1', area: true, name: 'Páginas vistas' }, { vals: s.map(x => x.requests || 0), cls: 'k2', dash: true, name: 'Pedidos' }], { w: 400, h: 140, cls: 'h-140', label: 'Visitas aos sites', axis: true, times: s.map(x => x.ts) }) + `<div class="legend"><span><i></i>Páginas vistas</span><span><i class="k2"></i>Pedidos</span></div>`
      : H.empty('Sem visitas registadas', 'As visitas aos sites publicados neste servidor aparecem aqui.', 'activity');
    return `<section class="panel grow visits-card"><div class="panel-head"><div><h2>Visitas aos sites</h2><p>Últimas 24 horas${top ? ` · mais visitado: ${esc(top.host)}` : ''}</p></div><a class="section-link" href="#sites">Sites ${icon('chevron')}</a></div>`
      + `<div class="chart-box">${chart}</div><div class="stat-strip">${[['Visitantes', tot.visitors], ['Páginas vistas', tot.pages], ['Pedidos', tot.requests]].map(([k, n]) => `<div><small>${k}</small><strong>${n == null ? '—' : fmt.num(n)}</strong></div>`).join('')}</div></section>`;
  },
  /** Página Servidor → Rede: tudo o que se mediu, com histórico. */
  panel(q) {
    if (!q) return '';
    if (q.disabled) return H.notice('As medições à internet estão desligadas (XDC_NO_PUBLIC_LOOKUP=1).');
    const g = Internet.LEVELS[q.grade?.level] || ['mute', '—'], lat = q.latency, hist = q.speed_history || [], sites = q.sites || [];
    const chart = (vals, cls, empty) => vals.length > 1 ? Chart.spark(vals, cls) : `<div class="sp-empty" aria-hidden="true"></div><small class="muted">${empty}</small>`;
    const speedRows = hist.slice(-8).reverse().map(x => `<tr><td>${fmt.date(x.t)}</td><td class="num">${Internet.mbps(x.down)}</td><td class="num">${Internet.mbps(x.up)}</td></tr>`).join('');
    const siteRows = sites.map(s => `<tr><td>${esc(s.name)}</td><td>${badge(s.up === true ? 'ok' : s.up === false ? 'bad' : 'mute', s.up === true ? 'Online' : s.up === false ? 'Em baixo' : '—')}</td><td class="num">${s.latency != null ? Math.round(s.latency) + ' ms' : '—'}</td></tr>`).join('');
    return `<section class="panel"><div class="panel-head"><div><h2>Qualidade da internet</h2><p>O que o servidor recebe e consegue entregar aos visitantes dos teus sites</p></div><div class="row">${badge(g[0], `${g[1]}${q.grade?.score != null ? ' · ' + q.grade.score : ''}`)}${H.btn(q.running ? 'A medir…' : 'Testar agora', 'net-test', 'refresh', 'primary sm', q.running ? 'disabled' : '')}</div></div>`
      + `<div class="stat-strip">${Internet.strip(q)}</div><div class="panel-body">${Internet.advice(q)}${q.error ? H.notice(esc(q.error), 'danger') : ''}</div></section>`
      + `<div class="g-auto-l"><section class="panel"><div class="panel-head"><div><h2>Latência até à internet</h2><p>${lat?.avg != null ? `Agora ${Math.round(lat.avg)} ms · mín. ${Math.round(lat.min)} · máx. ${Math.round(lat.max)} · de minuto a minuto` : 'De minuto a minuto'}</p></div></div><div class="chart-box">${chart(q.lat_history || [], 'k2', 'A recolher medições…')}</div></section>`
      + `<section class="panel"><div class="panel-head"><div><h2>Testes de velocidade</h2><p>Feitos de ${q.auto?.hours || 6} em ${q.auto?.hours || 6} horas${q.auto?.enabled === false ? ' (automático desligado)' : ''} · cerca de 25 MB cada</p></div><button type="button" class="button sm" data-action="net-auto">${q.auto?.enabled === false ? 'Ligar' : 'Desligar'} automático</button></div>${speedRows ? `<div class="table-wrap"><table><thead><tr><th>Quando</th><th class="num">Descarga</th><th class="num">Envio</th></tr></thead><tbody>${speedRows}</tbody></table></div>` : '<div class="panel-body"><p class="muted">Ainda sem testes.</p></div>'}</section>`
      + `<section class="panel"><div class="panel-head"><div><h2>Resposta dos sites</h2><p>Medida a partir do servidor</p></div><a class="section-link" href="#server/uptime">Disponibilidade ${icon('chevron')}</a></div>${siteRows ? `<div class="table-wrap"><table><thead><tr><th>Site</th><th>Estado</th><th class="num">Resposta</th></tr></thead><tbody>${siteRows}</tbody></table></div>` : '<div class="panel-body"><p class="muted">Sem monitores. Cria-os em Servidor → Disponibilidade.</p></div>'}</section></div>`;
  },
  async poll() {
    for (let i = 0; i < 25; i++) {
      await new Promise(done => setTimeout(done, 3000));
      let q; try { q = await api('/netquality', { force: true }); } catch { return; }
      const st = App.ctx?.state;
      if (st) { if (st.netq !== undefined) st.netq = q; if (st.extra?.netq) st.extra.netq = q; }
      if (!q.running) { App.rerender(); if (q.error) UI.toast(q.error, { type: 'warning', title: 'Teste de velocidade' }); else if (q.speed) UI.toast(`↓ ${Internet.mbps(q.speed.down)} · ↑ ${Internet.mbps(q.speed.up)}`, { type: 'success', title: 'Teste de velocidade' }); return; }
    }
  },
};
Object.assign(ACTIONS, {
  'net-test': async el => {
    el.classList.add('is-busy');
    try { await post('/netquality/test'); UI.toast('A medir a ligação… demora cerca de 30 segundos.', { type: 'info', title: 'Internet' }); Internet.poll(); }
    catch (e) { UI.toast(e.message, { type: 'warning', title: 'Internet' }); }
    finally { el.classList.remove('is-busy'); }
  },
  'net-auto': async el => {
    const cur = App.ctx?.state?.extra?.netq || App.ctx?.state?.netq, on = cur?.auto?.enabled === false;
    try { await post('/netquality/auto', { enabled: on, hours: cur?.auto?.hours || 6 }); UI.toast(on ? 'Testes automáticos ligados.' : 'Testes automáticos desligados.', { type: 'success', title: 'Internet' }); const q = await api('/netquality', { force: true }); if (App.ctx.state.extra?.netq) App.ctx.state.extra.netq = q; if (App.ctx.state.netq !== undefined) App.ctx.state.netq = q; App.rerender(); }
    catch (e) { UI.toast(e.message, { type: 'warning', title: 'Internet' }); }
  },
});

Pages.overview = {
  title: 'Visão geral',
  async render(ctx) {
    const st = ctx.state;
    if (!st.data || ctx.forced || st.hours !== App.hours) {
      // Primeiro desenho só com o essencial (métricas ao vivo e histórico): alertas, serviços e aplicações chegam logo depois
      // e preenchem-se no mesmo sítio, em vez de a página esperar pelo mais lento dos cinco pedidos.
      const [data, hist] = await Promise.all([App.live ? Promise.resolve(App.live) : api('/live'), api('/metrics?hours=' + App.hours).catch(() => [])]);
      Object.assign(st, { data, hist: hist.length ? hist : [data.metrics], hours: App.hours });
      App.live = data;
      // null = não se conseguiu ler: a página diz isso, em vez de «Sem alertas» ou «Sem systemd»
      const slow = Promise.all([api('/notifications').catch(() => st.notes || null), api('/services/detail').catch(() => st.svc || null),api('/sites').catch(() => ({ detected: [] })), api('/netquality').catch(() => st.netq || null), api('/visits').catch(() => st.visits || null), api('/ready/summary').catch(() => st.ready || null), api('/overview/status').catch(() => st.strip || null)]);
      if (st.notes && st.svc) st.pending = false; else st.pending = true;
      slow.then(([notes, svc, found, netq, visits, ready, strip]) => {
        Object.assign(st, { notes, svc, netq, visits, ready, strip, apps: (found.detected || []).filter(a => a.role === 'app'), pending: false });
        if (App.ctx !== ctx || UI.stack.length) return;
        patchInto($('#content'), Overview.html(ctx)); UI.mountTables($('#content'));
      });
    }
    return Overview.html(ctx);
  },
  mount(ctx) {
    ctx.onLive(data => {
      const st = ctx.state; if (!st.data || App.paused) return;
      st.data = data; const m = data.metrics;
      if (App.hours <= 24 && (!st.hist.length || m.time > st.hist.at(-1).time)) { st.hist.push(m); const from = m.time - App.hours * 3600; while (st.hist.length > 2 && st.hist[0].time < from) st.hist.shift(); }
      if (UI.stack.length) return;
      patchInto($('#content'), Overview.html(ctx)); UI.mountTables($('#content'));
    });
    ctx.every(60000, async () => { if (App.paused || UI.stack.length) return; try { [ctx.state.notes, ctx.state.svc, ctx.state.netq, ctx.state.visits] = await Promise.all([api('/notifications', { force: true }), api('/services/detail', { force: true }), api('/netquality', { force: true }).catch(() => ctx.state.netq || null), api('/visits', { force: true }).catch(() => ctx.state.visits || null)]); } catch { } });
  },
};
const Overview = {
  // «4 online · 1 desligado · 2 apps em execução»: um site desligado de propósito não conta como publicado
  sitesLine(sites, apps) {
    const live = sites.filter(s => s.status === 'deployed' && !s.offline).length, off = sites.filter(s => s.offline).length;
    const failed = sites.filter(s => s.status === 'failed' && !s.offline).length, running = apps.filter(a => a.state === 'running').length;
    return [`${live} online`, off && `${off} ${off === 1 ? 'desligado' : 'desligados'}`, failed && `${failed} com falha`, running && `${running} ${running === 1 ? 'app em execução' : 'apps em execução'}`].filter(Boolean).join(' · ');
  },
  /** Faixa «Estado do servidor»: backups, sites, certificados, atualizações, segurança e alertas, cada um com cor e link. */
  strip(s) {
    if (!s?.cards?.length) return '';
    const tone = { ok: 'ok', warn: 'warn', bad: 'bad', mute: 'mute' };
    return `<section class="status-strip" aria-label="Estado do servidor">${s.cards.map(c => `<a class="status-card ${tone[c.tone] || 'mute'}" ${c.href ? `href="${esc(c.href)}"` : ''}><span class="sc-top"><span class="sdot ${c.tone === 'ok' ? '' : c.tone === 'mute' ? 'mute' : c.tone}" aria-hidden="true"></span>${esc(c.title)}</span><strong>${esc(c.value)}</strong><small>${esc(c.detail)}</small></a>`).join('')}</section>`;
  },
  html(ctx) {
    const { data, hist } = ctx.state, notes = ctx.state.notes || [], svc = ctx.state.svc || { services: [] }, pending = !!ctx.state.pending, unread = !pending && !ctx.state.notes, hours = App.hours, m = data.metrics, h = data.host;
    const times = hist.map(x => x.time);
    const cpu = hist.map(x => x.cpu), mem = hist.map(x => x.memory.percent), rx = hist.map(x => x.network.rx / 1048576), tx = hist.map(x => x.network.tx / 1048576);
    const rd = hist.map(x => (x.io?.read || 0) / 1048576), wr = hist.map(x => (x.io?.write || 0) / 1048576);
    const step = Math.max(1, Math.floor(rd.length / 28)), pairs = [];
    for (let i = 0; i < rd.length; i += step) pairs.push([avg(rd.slice(i, i + step)), avg(wr.slice(i, i + step))]);
    const loads = (App.history || []).filter(x => x.load).map(x => x.load);
    const alerts = notes.filter(n => ['warning', 'danger'].includes(n.level)), updates = notes.filter(n => n.level === 'update');
    const traffic = fmt.bytes((m.network.rx || 0) + (m.network.tx || 0)).split(' ');
    // o ponto diz o estado (bem, atenção, crítico) e não a cor do gráfico; sem limite conhecido (rede) não há ponto
    const dot = (tone, title) => `<span class="k-dot ${tone}" role="img" aria-label="${title}" title="${title}"></span>`;
    const load = v => { const l = level(v); return l === 'crit' ? dot('bad', 'Crítico') : l === 'warn' ? dot('warn', 'Atenção') : dot('ok', 'Normal'); };
    const failedSites = (data.sites || []).some(s => s.status === 'failed' && !s.offline);
    const state = { '#sites': failedSites ? dot('bad', 'Com falha') : (data.sites || []).length ? dot('ok', 'Normal') : '' };
    const kpi = (label, value, unit, sub, vals, cls, href, max) => `<a class="panel kpi" href="${href}"><div class="k-top"><span>${label}</span>${max ? load(vals.at(-1) ?? 0) : state[href] || ''}</div><div class="k-val"><span data-tween>${value}</span><small>${unit}</small></div><div class="k-sub">${sub}</div>${vals.length > 1 ? Chart.spark(vals.slice(-60), cls, max) : `<div class="sp-empty" aria-hidden="true"></div>`}</a>`;
    const essentials = svc.services.filter(s => s.manageable || s.active === 'failed').slice(0, 8);
    const big = (title, sub, series, limit, stats, legend) => `<section class="panel grow"><div class="panel-head"><div><h2>${title}</h2><p>${sub}</p></div><div class="legend">${legend}</div></div><div class="chart-box">${Chart.lines(series, { max: 100, limit, label: title, times, format: 'pct' })}<div class="axis">${xlabels(hours).map(x => `<span>${x}</span>`).join('')}</div></div><div class="stat-strip">${stats.map(([k, v]) => `<div><small>${k}</small><strong data-tween>${v}</strong></div>`).join('')}</div></section>`;
    return `<div class="page-head"><div><h1>${greeting()}, administrador</h1><p>${esc(h.hostname)} ${pending ? 'a verificar alertas…' : unread ? 'está ligado, mas não consegui ler os alertas.' : alerts.length ? `tem ${alerts.length} ${alerts.length === 1 ? 'alerta que precisa' : 'alertas que precisam'} da tua atenção.` : ctx.state.strip?.attention ? `está a funcionar · ${ctx.state.strip.attention} ${ctx.state.strip.attention === 1 ? 'ponto para ver' : 'pontos para ver'}.` : 'está saudável.'}${updates.length ? ` ${updates.length} ${updates.length === 1 ? 'atualização disponível' : 'atualizações disponíveis'}.` : ''}</p></div><div class="head-actions">${seg(PERIODS, hours, 'period', 'hours')}<button class="button" data-action="pause-live" aria-pressed="${App.paused}">${icon(App.paused ? 'play' : 'pause')}<span>${App.paused ? 'Retomar' : 'Pausar'}</span></button>${H.btn('Novo projeto', 'new-site', 'plus', 'primary')}</div></div>`
      // 0.9.1: a faixa de cartões saiu da Visão geral (o utilizador não a quis); o resumo fica na frase do cabeçalho
      + `<div class="kpi6">${kpi('CPU', fmt.num(m.cpu, 1), '%', `${h.cores} núcleos · ${fmt.num(m.process_count)} proc.`, cpu, 'k1', '#server/cpu', 100)}${kpi('Memória', fmt.num(m.memory.percent, 1), '%', `${fmt.bytes(m.memory.used)} de ${fmt.bytes(m.memory.total)}`, mem, 'k2', '#server/memoria', 100)}${kpi('Disco', fmt.num(m.disk.percent, 1), '%', `${fmt.bytes(m.disk.free)} livres`, hist.map(x => x.disk.percent), 'k3', '#server/armazenamento', 100)}${kpi('Rede' + Internet.ping(ctx.state.netq), traffic[0], (traffic[1] || 'B') + '/s', `↓ ${fmt.rate(m.network.rx)} · ↑ ${fmt.rate(m.network.tx)}`, rx.map((v, i) => v + tx[i]), 'k4', '#server/rede')}${kpi('Swap', fmt.num(m.swap.percent, 1), '%', m.swap.total ? `${fmt.bytes(m.swap.used)} de ${fmt.bytes(m.swap.total)}` : 'sem swap', hist.map(() => m.swap.percent), 'k1', '#server/memoria', 100)}${kpi('Sites e aplicações', (data.sites || []).length + (ctx.state.apps || []).length, '', Overview.sitesLine(data.sites || [], ctx.state.apps || []), [], 'k2', '#sites')}</div>`
      + `<div class="row-wrap">${big('Processador', 'Utilização total do CPU', [{ vals: cpu, cls: 'k1', area: true, name: 'CPU' }], 85, [['Média', fmt.pct(avg(cpu))], ['Pico', fmt.pct(Math.max(0, ...cpu))], ['Agora', fmt.pct(m.cpu)]], `<span><i></i>CPU&nbsp;<strong class="num" data-tween>${fmt.num(m.cpu, 1)}</strong>%</span>`)}${big('Memória', 'Memória em uso pelas aplicações', [{ vals: mem, cls: 'k2', area: true, name: 'Memória' }], 90, [['Em uso', fmt.bytes(m.memory.used)], ['Disponível', fmt.bytes(m.memory.available)], ['Swap', m.swap.total ? fmt.bytes(m.swap.used) : '—']], `<span><i class="k2"></i>Memória&nbsp;<strong class="num" data-tween>${fmt.num(m.memory.percent, 1)}</strong>%</span>`)}</div>`
      + `<div class="g-auto-l"><section class="panel"><div class="panel-head"><div><h2>Tráfego de rede</h2><p>Entrada e saída · MB/s</p></div><span class="badge info">${fmt.rate((m.network.rx || 0) + (m.network.tx || 0))}</span></div><div class="chart-box">${Chart.lines([{ vals: rx, cls: 'k1', area: true, name: 'Entrada' }, { vals: tx, cls: 'k2', dash: true, name: 'Saída' }], { w: 400, h: 140, cls: 'h-140', label: 'Tráfego de rede', times, axis: true, format: 'rate' })}<div class="legend"><span><i></i>Entrada ${fmt.rate(m.network.rx)}</span><span><i class="k2"></i>Saída ${fmt.rate(m.network.tx)}</span></div></div></section>`
      + `<section class="panel"><div class="panel-head"><div><h2>Disco · leitura e escrita</h2><p>MB/s no intervalo</p></div></div><div class="chart-box">${Chart.bars(pairs.length ? pairs : [[0, 0]])}<div class="legend"><span><i></i>Leitura ${fmt.rate(m.io?.read)}</span><span><i class="k3"></i>Escrita ${fmt.rate(m.io?.write)}</span></div></div></section>`
      + `<section class="panel"><div class="panel-head"><div><h2>Carga média</h2><p>1 · 5 · 15 min, para ${h.cores} núcleos</p></div>${m.load ? `<span class="badge ${m.load[0] > h.cores ? 'warn' : 'ok'}">${m.load[0] > h.cores ? 'Elevada' : 'Normal'}</span>` : ''}</div><div class="chart-box">${m.load ? Chart.lines([{ vals: loads.map(l => l[0]), cls: 'k1', name: '1 min' }, { vals: loads.map(l => l[1]), cls: 'k4', name: '5 min' }, { vals: loads.map(l => l[2]), cls: 'k2', name: '15 min' }], { w: 400, h: 140, cls: 'h-140', max: Math.max(1, h.cores), label: 'Carga média', axis: true, times: (App.history || []).filter(x => x.load).map(x => x.time) }) + `<div class="legend"><span><i></i>1 min ${m.load[0].toFixed(2)}</span><span><i class="k4"></i>5 min ${m.load[1].toFixed(2)}</span><span><i class="k2"></i>15 min ${m.load[2].toFixed(2)}</span></div>` : H.empty('Indisponível', 'A carga média só existe em Linux.', 'gauge')}</div></section></div>`
      + (typeof Ready !== 'undefined' ? Ready.strip(ctx.state.ready) : '')
      + (typeof Staging !== 'undefined' ? Staging.strip() : '')
      + (ctx.state.netq || ctx.state.visits ? `<div class="row-wrap">${Internet.visits(ctx.state.visits)}${Internet.card(ctx.state.netq)}</div>` : '')
      + `<div class="row-wrap"><section class="panel half"><div class="panel-head"><div><h2>${notes.length ? `${notes.length} ${notes.length === 1 ? 'ponto de atenção' : 'pontos de atenção'}` : pending ? 'A verificar…' : unread ? 'Alertas por ler' : 'Tudo dentro dos limites'}</h2></div><button class="section-link" data-action="open-notify">Ver todos ${icon('chevron')}</button></div><div class="panel-body stack">${notes.length ? notes.slice(0, 5).map(i => `<div class="insight"><span class="tile sm ${i.level === 'update' ? 'info' : i.level === 'danger' ? 'bad' : 'warn'}">${icon(i.level === 'update' ? 'download' : i.level === 'danger' ? 'x-circle' : 'warning')}</span><div><h3>${esc(i.title)}</h3><p>${esc(i.detail)}</p></div>${i.kind === 'panel-update' ? `<button class="button sm primary" data-action="panel-update" data-sha="${esc(i.sha)}">Atualizar</button>` : i.href ? `<a class="button sm" href="${esc(i.href)}">Abrir</a>` : ''}</div>`).join('') : pending ? H.empty('A carregar…', 'A ler métricas, serviços, certificados e tarefas.', 'refresh') : unread ? H.empty('Não consegui ler os alertas', 'O painel não respondeu a este pedido. Volta a tentar daqui a pouco.', 'help') : H.empty('Sem alertas', 'Métricas, serviços, certificados, atualizações e tarefas estão em ordem.', 'check-circle')}</div></section>`
      + `<section class="panel half"><div class="panel-head"><div><h2>Serviços essenciais</h2><p>systemd</p></div><a class="section-link" href="#services">Gerir ${icon('chevron')}</a></div><div class="panel-body">${essentials.length ? `<div class="g-2">${essentials.map(s => `<a class="svc-tile" href="#services"><span class="sdot ${s.active === 'active' ? '' : s.active === 'failed' ? 'bad' : 'mute'}"></span><span><strong>${esc(s.name)}</strong><small>${s.active === 'active' ? (s.memory ? fmt.bytes(s.memory) : 'ativo') : esc(STATUS[s.active] || s.active)}</small></span></a>`).join('')}</div>` : pending ? H.empty('A carregar…', 'A ler os serviços do servidor.', 'refresh') : !ctx.state.svc ? H.empty('Não consegui ler os serviços', 'O painel não respondeu a este pedido. Volta a tentar daqui a pouco.', 'help') : h.capabilities?.systemd ? H.empty('Sem serviços para mostrar', 'Ainda não há serviços geridos por este painel.', 'layers') : H.empty('Sem systemd', 'A gestão de serviços fica disponível num servidor Linux.', 'layers')}</div></section>`
      + `<section class="panel side-col"><div class="panel-head"><div><h2>Capacidade</h2><p>Recursos do host</p></div></div><div class="panel-body stack">${[['Disco /', m.disk.percent, `${fmt.bytes(m.disk.used)} / ${fmt.bytes(m.disk.total)}`, 'orange'], ['Memória', m.memory.percent, `${fmt.bytes(m.memory.available)} disponíveis`, 'teal'], ['Swap', m.swap.percent, m.swap.total ? fmt.bytes(m.swap.total) : 'sem swap', 'violet'], ['CPU', m.cpu, `${fmt.num(m.process_count)} processos`, '']].map(([k, v, d, c]) => `<div><div class="resource-top"><strong>${k}</strong><span data-tween>${fmt.pct(v)}</span></div>${H.bar(v, c)}<div class="resource-foot">${d}</div></div>`).join('')}</div></section></div>`
      + `<div class="row-wrap"><section class="panel grow">${sitesTable('ov-sites', data.sites || [], true)}</section><section class="panel side-col activity-panel"><div class="panel-head"><div><h2>Atividade</h2><p>Operações recentes</p></div><a class="section-link" href="#monitoring/operacoes">Histórico ${icon('chevron')}</a></div>${activityList(data.jobs)}</section></div>`;
  },
};
const greeting = () => { const hr = new Date().getHours(); return hr < 12 ? 'Bom dia' : hr < 20 ? 'Boa tarde' : 'Boa noite'; };
ACTIONS['open-notify'] = () => Notify.center('alertas');

/* ---------------- server ---------------- */
const SERVER_TABS = [['resumo', 'Resumo'], ['cpu', 'CPU'], ['memoria', 'Memória'], ['armazenamento', 'Armazenamento'], ['rede', 'Rede'], ['processos', 'Processos'], ['sistema', 'Sistema']];
const ServerLoad = {};
Pages.server = {
  title: 'Servidor',
  async render(ctx) {
    const tab = SERVER_TABS.some(t => t[0] === ctx.id) ? ctx.id : 'resumo';
    const loader = ServerLoad[tab];
    const [sys, procs, upd, extra] = await Promise.all([api('/system'), tab === 'processos' ? api('/processes', { force: true }) : Promise.resolve(ctx.state.procs || []), tab === 'resumo' ? api('/updates').catch(() => ctx.state.upd || { updates: [], unread: true }) : Promise.resolve(ctx.state.upd), loader ? loader().catch(e => ({ error: e.message })) : Promise.resolve(null)]);
    ctx.state = { ...ctx.state, tab, sys, procs, upd, extra };
    return Pages.server.html(ctx);
  },
  html(ctx) {
    const { tab, sys, procs } = ctx.state, h = sys.host, x = sys.extra || {};
    const ips = h.addresses.filter(a => !a.address.startsWith('127.') && a.address !== '::1' && !a.address.startsWith('fe80')).slice(0, 2).map(a => a.address).join(' · ');
    return `<div class="page-head"><div class="row">${H.tile('server', 'info', 'lg')}<div><h1>${esc(h.hostname)}</h1><p>${esc(h.os)} · kernel ${esc(h.kernel)} · ${esc(h.arch)}${ips ? ' · ' + esc(ips) : ''}</p></div></div><div class="head-actions">${x.reboot_required ? badge('warn', 'Reinício pendente') : ''}<span class="badge ok">Ligado há ${fmt.duration(Date.now() / 1000 - sys.boot_time)}</span>${H.btn('Exportar inventário', 'export-system', 'download')}${MoreMenu.button([{ label: 'Reiniciar ou desligar o servidor…', icon: 'power', action: 'power-open', danger: true }])}</div></div>`
      + `<div class="tabs" role="tablist">${SERVER_TABS.map(([id, l]) => `<a href="#server/${id}" role="tab" class="${id === tab ? 'active' : ''}" aria-selected="${id === tab}">${l}</a>`).join('')}</div>`
      + `<div id="server-tab">${ctx.state.extra?.error ? H.notice(esc(ctx.state.extra.error), 'danger') : ServerTabs[tab](sys, procs, ctx.state)}</div>`;
  },
  mount(ctx) {
    ctx.every(5000, async () => {
      if (UI.stack.length || App.paused) return;
      try {
        if (ctx.state.tab === 'processos') UI.updateTable('procs', await api('/processes', { force: true }));
        else { ctx.state.sys = await api('/system'); if (ServerLoad[ctx.state.tab] && !['hardware', 'ajustes', 'manutencao', 'cron', 'acessos', 'uptime'].includes(ctx.state.tab)) ctx.state.extra = await ServerLoad[ctx.state.tab](); patchInto($('#content'), Pages.server.html(ctx)); UI.mountTables($('#content')); }
      } catch { }
    });
  },
};
const ring = (p, label, detail, k) => `<div class="panel pad row ring-card"><div class="ring ${k}" data-p="${p}"><strong data-tween>${fmt.num(p, 0)}</strong><small>%</small></div><div><small class="muted">${label}</small><div class="stat-big">${detail}</div></div></div>`;
const ServerTabs = {
  resumo(sys, procs, st = {}) {
    const h = sys.host, c = h.capabilities, root = h.disks.find(d => d.mount === '/') || h.disks[0], x = sys.extra || {}, upd = st.upd || { updates: [] };
    const hist = App.history.slice(-120), times = hist.map(p => p.time), top = (App.live?.processes || []).slice(0, 5);
    const cpuNow = avg(sys.cpu.per_cpu), rows = [
      ['CPU', cpuNow, `${sys.cpu.logical} núcleos${sys.cpu.load ? ' · carga ' + sys.cpu.load[0].toFixed(2) : ''}`, 'k1', hist.map(p => p.cpu), '#server/cpu'],
      ['Memória', sys.memory.percent, `${fmt.bytes(sys.memory.used)} de ${fmt.bytes(sys.memory.total)}`, 'k2', hist.map(p => p.memory.percent), '#server/memoria'],
      ['Disco ' + (root?.mount || '/'), root?.percent || 0, root ? `${fmt.bytes(root.free)} livres de ${fmt.bytes(root.total)}` : '—', 'k3', hist.map(p => p.disk.percent), '#server/armazenamento'],
      ['Swap', sys.swap.percent, sys.swap.total ? `${fmt.bytes(sys.swap.used)} de ${fmt.bytes(sys.swap.total)}` : 'não configurada', 'k4', hist.map(() => sys.swap.percent), '#server/memoria'],
    ];
    const security = upd.updates.filter(u => u.security).length;
    const temps = sys.temperatures.map(t => t.current), inode = (x.inodes || []).find(i => i.mount === '/');
    // três estados: true = bem, false = precisa de atenção, null = não se sabe (sem visto verde)
    const checks = [
      ['Reinício do servidor', x.reboot_required == null ? null : !x.reboot_required, x.reboot_required == null ? 'Sem informação' : x.reboot_required ? 'Pendente após atualizações do sistema' : 'Não é necessário', '#server/sistema'],
      ['Unidades systemd', x.failed_units == null ? null : !x.failed_units,x.failed_units == null ? 'Indisponível neste sistema' : x.failed_units ? `${x.failed_units} falhada(s)` : 'Todas em ordem', '#services'],
      ['Relógio (NTP)', x.ntp_synced ?? null,x.ntp_synced == null ? 'Sem informação' : x.ntp_synced ? 'Sincronizado' : 'Não sincronizado; os certificados e logs podem falhar', '#server/sistema'],
      ['Atualizações', upd.unread || !upd.manager ? null : !upd.updates.length, upd.unread || !upd.manager ? 'Sem informação' : upd.updates.length ? `${upd.updates.length} disponíveis${security ? ` · ${security} de segurança` : ''}` : 'Sistema atualizado', '#services'],
      ['Espaço em disco', root ? root.percent < 85 : null,root ? `${fmt.pct(root.percent, 0)} usado em ${root.mount}${inode ? ` · inodes ${fmt.pct(inode.percent, 0)}` : ''}` : '—', '#server/armazenamento'],
      ['Temperatura', temps.length ? Math.max(...temps) < 80 : null,temps.length ? `máx. ${fmt.num(Math.max(...temps), 0)} °C` : 'Sem sensores', '#server/temperatura'],
    ];
    const caps = [['Linux', c.linux], ['Privilégios', c.privileged], ['systemd', c.systemd], ['Nginx', c.nginx], ['Git', c.git], ['Certbot', c.certbot], ['Docker', c.docker]];
    return `<div class="row-wrap"><section class="panel side-col"><div class="panel-head"><div><h2>Recursos</h2><p>Agora e nos últimos minutos</p></div></div><div class="res-list">${rows.map(([k, v, d, cls, vals, href]) => `<a class="res-row ${level(v)}" href="${href}"><span class="res-name">${esc(k)}</span><strong class="res-val" data-tween>${fmt.pct(v, 0)}</strong>${Chart.mini(vals, cls, 72, 22)}${H.bar(v, '')}<small>${esc(d)}</small></a>`).join('')}</div></section>`
      + `<section class="panel grow"><div class="panel-head"><div><h2>Tempo real</h2><p>CPU e memória · atualiza a cada 5 s</p></div><div class="legend"><span><i></i>CPU</span><span><i class="k2"></i>Memória</span></div></div><div class="chart-box">${Chart.lines([{ vals: hist.map(p => p.cpu), cls: 'k1', area: true, name: 'CPU' }, { vals: hist.map(p => p.memory.percent), cls: 'k2', name: 'Memória' }], { max: 100, h: 200, cls: 'h-200', label: 'CPU e memória', times, format: 'pct' })}<div class="axis">${xlabelsRange(times).map(l => `<span>${l}</span>`).join('')}</div></div></section></div>`
      + `<div class="row-wrap"><section class="panel half"><div class="panel-head"><div><h2>Saúde do sistema</h2><p>Verificações que costumam falhar em silêncio</p></div></div><div class="health-list">${checks.map(([k, ok, d, href]) => `<a class="health ${ok == null ? 'mute' : ok ? 'ok' : 'bad'}" href="${href}"><span class="tile sm ${ok == null ? 'mute' : ok ? 'ok' : 'warn'}">${icon(ok == null ? 'help' : ok ? 'check' : 'warning')}</span><span><strong>${esc(k)}</strong><small>${esc(d)}</small></span></a>`).join('')}</div></section>`
      + `<section class="panel half"><div class="panel-head"><div><h2>Maiores consumidores</h2><p>Processos com mais memória</p></div><a class="section-link" href="#server/processos">Todos ${icon('chevron')}</a></div>${top.length ? `<div class="proc-list">${top.map(p => `<div class="proc" data-action="process" data-pid="${p.pid}" role="button" tabindex="0"><strong class="truncate">${esc(p.name)}</strong><small class="muted">PID ${p.pid} · ${esc(p.user || '')}</small><span class="num">${fmt.bytes(p.memory_rss ?? p.memory ?? 0)}</span></div>`).join('')}</div>` : `<div class="panel-body">${H.empty('Sem dados', 'A lista de processos aparece após a primeira recolha.', 'cpu')}</div>`}</section></div>`
      + `<div class="row-wrap"><section class="panel half pad"><h2>Informação do sistema</h2><div class="kv-list mt">${[['Hostname', h.hostname], ['Sistema operativo', h.os], ['Kernel', h.kernel], ['Arquitetura', h.arch], ['Virtualização', x.virtualization || '—'], ['Hardware', [x.vendor, x.product].filter(Boolean).join(' ') || '—'], ['Processador', sys.cpu.model], ['Núcleos', `${sys.cpu.physical || '—'} físicos · ${sys.cpu.logical} lógicos`], ['Fuso horário', x.timezone || sys.timezone], ['Arranque', fmt.date(sys.boot_time)], ['Painel', 'v' + sys.version + ' · Python ' + sys.python]].map(([k, v]) => `<div><span>${k}</span><strong>${esc(v)}</strong></div>`).join('')}</div></section>`
      + `<section class="panel half pad"><h2>Capacidades</h2><p class="muted">O que este servidor permite gerir a partir do painel.</p><div class="chips mt">${caps.map(([k, v]) => `<span class="chip ${v ? 'ok' : ''}">${icon(v ? 'check' : 'close')}${esc(k)}${typeof v === 'string' ? `<span class="n">${esc(v)}</span>` : ''}</span>`).join('')}</div><div class="kv-list mt"><div><span>Ligações TCP</span><strong>${fmt.num(sys.connections.ESTABLISHED || 0)} estabelecidas · ${fmt.num(sys.connections.LISTEN || 0)} à escuta</strong></div><div><span>Sessões no sistema</span><strong>${esc(sys.users.map(u => u.name + (u.host ? ' @ ' + u.host : '')).join(', ') || '—')}</strong></div></div></section></div>`;
  },
  cpu(sys, procs, st = {}) {
    const c = sys.cpu, t = c.times || {}, k = st.extra || {};
    const parts = [['user', 'Utilizador', ''], ['system', 'Sistema', 'k3'], ['iowait', 'Espera I/O', 'k4'], ['steal', 'Steal (VM)', 'k2'], ['idle', 'Inativo', 'mute']].filter(([k]) => t[k] != null);
    const hist = App.history.slice(-120), temps = sys.temperatures.map(x => x.current);
    return `<section class="panel"><div class="panel-head"><div><h2>${esc(c.model)}</h2><p>${c.physical || '—'} físicos · ${c.logical} lógicos${c.frequency ? ` · ${fmt.num(c.frequency.current)} MHz${c.frequency.max ? ' (máx. ' + fmt.num(c.frequency.max) + ')' : ''}` : ''}</p></div>${temps.length ? `<span class="badge ${Math.max(...temps) > 80 ? 'warn' : 'ok'}">${fmt.num(Math.max(...temps), 0)} °C</span>` : ''}</div><div class="chart-box">${Chart.lines([{ vals: hist.map(p => p.cpu), cls: 'k1', area: true, name: 'CPU' }], { max: 100, h: 150, cls: 'h-150', label: 'CPU', axis: true, times: hist.map(p => p.time), format: 'pct' })}</div><div class="stat-strip">${[['Utilização média', fmt.pct(avg(c.per_cpu))], ['Carga 1 · 5 · 15', c.load ? c.load.map(v => v.toFixed(2)).join(' · ') : 'indisponível'], ['Trocas de contexto', fmt.num(c.stats?.ctx_switches)]].map(([k, v]) => `<div><small>${k}</small><strong>${v}</strong></div>`).join('')}</div></section>`
      + `<div class="row-wrap"><section class="panel grow pad"><h2>Utilização por núcleo</h2><div class="core-grid mt">${c.per_cpu.map((v, i) => `<div class="core ${level(v)}" data-w="${v}"><small>CPU ${i}</small><strong data-tween>${fmt.pct(v, 0)}</strong></div>`).join('')}</div></section>`
      + `<section class="panel side-col pad"><h2>Distribuição do tempo</h2><div class="stacked mt">${parts.map(([k, , cls]) => `<span class="${cls}" data-w="${t[k]}"></span>`).join('')}</div><div class="kv-list mt">${parts.map(([k, l]) => `<div><span>${l}</span><strong data-tween>${fmt.pct(t[k])}</strong></div>`).join('')}</div>${sys.temperatures.length ? `<h2 class="mt">Temperaturas</h2><div class="kv-list">${sys.temperatures.slice(0, 8).map(x => `<div><span>${esc(x.label)}</span><strong>${fmt.num(x.current, 0)} °C${x.high ? ` <small class="muted">/ ${fmt.num(x.high, 0)}</small>` : ''}</strong></div>`).join('')}</div>` : ''}</section></div>`
      + `<div class="row-wrap">${Cons.panel('Aplicações que mais usam o CPU', 'Somando todos os processos de cada aplicação', Cons.cpu(k.cpu, 10), 'Nada relevante: o CPU está livre.', ['#server/processos', 'Todos os processos'])}`
      + `${Cons.panel('Containers', 'Docker · CPU agora', (k.containers || []).slice().sort((a, b) => b.cpu - a.cpu).slice(0, 8).map(x => Cons.row(x.name, '', fmt.pct(x.cpu), x.cpu)), 'Sem containers em execução.')}</div>`;
  },
  memoria(sys, procs, st = {}) {
    const m = sys.memory, s = sys.swap, k = st.extra || {};
    const segs = [['used', 'Em uso', 'k2'], ['buffers', 'Buffers', 'k4'], ['cached', 'Cache', 'k1'], ['free', 'Livre', 'mute']].filter(([k]) => m[k] != null);
    const hist = App.history.slice(-120);
    return `<div class="row-wrap"><section class="panel half pad"><div class="row"><h2 class="grow2">Memória RAM · ${fmt.bytes(m.total)}</h2>${Chart.donut(segs.map(([k, , cls]) => ({ v: m[k], cls })), 96, 12)}</div><div class="stacked mt">${segs.map(([k, , cls]) => `<span class="${cls}" data-w="${m[k] / m.total * 100}"></span>`).join('')}</div><div class="legend mt">${segs.map(([k, l, cls]) => `<span><i class="${cls}"></i>${l} ${fmt.bytes(m[k])}</span>`).join('')}</div><div class="kv-list mt"><div><span>Disponível</span><strong>${fmt.bytes(m.available)}</strong></div><div><span>Em uso</span><strong data-tween>${fmt.pct(m.percent)}</strong></div>${m.shared != null ? `<div><span>Partilhada</span><strong>${fmt.bytes(m.shared)}</strong></div>` : ''}</div></section>`
      + `<section class="panel half pad"><h2>Swap · ${s.total ? fmt.bytes(s.total) : 'não configurada'}</h2>${s.total ? `${H.bar(s.percent, 'violet thick')}<div class="kv-list mt"><div><span>Em uso</span><strong>${fmt.bytes(s.used)}</strong></div><div><span>Entradas / saídas</span><strong>${fmt.bytes(s.sin)} / ${fmt.bytes(s.sout)}</strong></div></div>` : H.empty('Sem swap', 'Uma pequena área de swap evita terminações por falta de memória em picos.', 'memory')}</section></div>`
      + `<section class="panel"><div class="panel-head"><div><h2>Memória em tempo real</h2></div></div><div class="chart-box">${Chart.lines([{ vals: hist.map(p => p.memory.percent), cls: 'k2', area: true, name: 'Memória' }, { vals: hist.map(p => p.swap?.percent ?? 0), cls: 'k4', dash: true, name: 'Swap' }], { max: 100, h: 150, cls: 'h-150', axis: true, times: hist.map(p => p.time), format: 'pct', label: 'Memória' })}</div></section>`
      + `<div class="row-wrap">${Cons.panel('Aplicações que mais memória usam', 'Somando todos os processos de cada aplicação · parte da RAM total', Cons.mem(k.memory, m.total, 10), 'A recolher dados…', ['#server/processos', 'Todos os processos'])}`
      + `<div class="stack grow">${Cons.panel('Serviços do sistema', 'systemd · inclui os processos filhos', (k.services || []).map(x => Cons.row(x.name, '', fmt.bytes(x.memory), x.memory / Math.max(1, m.total) * 100, 'violet')), 'Sem dados de serviços neste sistema.', ['#services', 'Gerir'])}`
      + `${Cons.panel('Containers', 'Docker · memória em uso', (k.containers || []).map(x => Cons.row(x.name, '', x.memory || '—', x.memory_percent, 'teal')), 'Sem containers em execução.')}</div></div>`
      + `<section class="panel"><div class="panel-head"><div><h2>Processos com mais memória</h2><p>Atualizado a cada 15 s · clica para inspecionar</p></div><a class="section-link" href="#server/processos">Todos ${icon('chevron')}</a></div>${processTable('mem-proc', (App.live?.processes || []).slice(0, 8), true)}</section>`;
  },
  armazenamento(sys, procs, st = {}) {
    const k = st.extra || {};
    const ino = Object.fromEntries((sys.extra?.inodes || []).map(i => [i.mount, i]));
    return `<div class="g-auto-l">${sys.host.disks.map(d => `<div class="panel pad stack"><div class="row"><div class="grow2"><strong class="mono">${esc(d.mount)}</strong><small class="muted"> ${esc(d.device)}</small></div><span class="badge plain">${esc(d.filesystem)}</span></div>${H.bar(d.percent, 'orange thick')}<div class="row"><strong class="num" data-tween>${fmt.pct(d.percent)}</strong><span class="spacer"></span><small class="muted">${fmt.bytes(d.used)} de ${fmt.bytes(d.total)} · ${fmt.bytes(d.free)} livres</small></div>${ino[d.mount] ? `<small class="muted">Inodes: ${fmt.pct(ino[d.mount].percent)} usados (${fmt.num(ino[d.mount].free)} livres)</small>` : ''}</div>`).join('') || H.empty('Sem volumes', 'Não foram detetados volumes montados.', 'disk')}</div>`
      + `<section class="panel"><div class="panel-head"><div><h2>I/O por dispositivo</h2><p>Leitura e escrita agora</p></div></div>${UI.table({ id: 'disk-io', rows: sys.disk_io || [], search: false, footer: false, columns: [{ key: 'name', label: 'Dispositivo', render: d => `<strong class="mono">${esc(d.name)}</strong>` }, { key: 'read', label: 'Leitura', align: 'right', render: d => fmt.rate(d.read) }, { key: 'write', label: 'Escrita', align: 'right', render: d => fmt.rate(d.write) }, { key: 'read_total', label: 'Total lido', align: 'right', render: d => fmt.bytes(d.read_total) }, { key: 'write_total', label: 'Total escrito', align: 'right', render: d => fmt.bytes(d.write_total) }], empty: H.empty('Sem dados', 'Os contadores de I/O aparecem após a segunda leitura.', 'disk') })}</section>`
      + `<div class="row-wrap">${Cons.panel('Aplicações que mais leem e escrevem', 'Débito agora, somando os processos de cada aplicação', Cons.io(k.io, 10), 'Sem atividade de disco relevante.', ['#server/processos', 'Todos os processos'])}`
      + `<section class="panel side-col pad"><h2>Onde está o espaço?</h2><p class="muted">Para saber que pastas ocupam mais disco e limpar caches, logs e imagens com segurança.</p><a class="button mt" href="#server/manutencao">${icon('disk')}Abrir Manutenção</a></section></div>`;
  },
  rede(sys, procs, st = {}) {
    const x = sys.extra || {}, k = st.extra || {};
    return Internet.panel(k.netq) + `<div class="g-auto-l g-top">${sys.interfaces.map(n => { const addrs = sys.host.addresses.filter(a => a.interface === n.name).map(a => a.address).slice(0, 3).join(' · ') || '—'; return `<section class="panel"><div class="panel-head"><div class="row">${H.tile('network', n.up ? 'info' : 'mute', 'sm')}<div><h2 class="mono" title="${esc(n.name)}">${esc(n.name)}</h2><p class="mono" title="${esc(addrs)}">${esc(addrs)}</p></div></div>${badge(n.up ? 'active' : 'inactive', n.up ? (n.speed ? n.speed + ' Mb/s' : 'Ligada') : 'Desligada')}</div><div class="stat-strip">${[['↓ agora', fmt.rate(n.rx)], ['↑ agora', fmt.rate(n.tx)], ['Total', fmt.bytes(n.received + n.sent)]].map(([k, v]) => `<div><small>${k}</small><strong>${v}</strong></div>`).join('')}</div>${n.errors || n.drops ? `<div class="panel-body">${H.notice(`${fmt.num(n.errors)} erros · ${fmt.num(n.drops)} pacotes descartados`, 'warning')}</div>` : ''}</section>`; }).join('')}</div>`
      + `<section class="panel pad"><h2>Resolução de nomes e ligações</h2><div class="kv-list mt"><div><span>Servidores DNS</span><strong class="mono">${esc((x.dns || []).join(', ') || '—')}</strong></div><div><span>Ligações por estado</span><strong>${Object.entries(sys.connections).slice(0, 6).map(([k, v]) => `${esc(k)} ${v}`).join(' · ') || '—'}</strong></div></div><a class="section-link mt" href="#network">Firewall e portas ${icon('chevron')}</a></section>`
      + `<div class="row-wrap">${Cons.panel('Quem tem mais ligações', 'Ligações estabelecidas por aplicação · as externas são de fora da rede local', (k.network || []).map(x => Cons.row(x.name, x.external ? `${x.external} externas` : '', `${x.connections}`, x.connections / Math.max(1, ...(k.network || []).map(y => y.connections)) * 100, 'violet')), 'Sem ligações estabelecidas.', ['#network', 'Ligações'])}</div>`;
  },
  processos(sys, procs) {
    return H.notice('Os 60 processos com mais memória, recolhidos a cada 15 segundos. Clica num processo para o inspecionar (só leitura).') + `<section class="panel">${processTable('procs', procs)}</section>`;
  },
  sistema(sys) {
    const h = sys.host, x = sys.extra || {};
    return `<div class="row-wrap"><section class="panel half pad"><h2>Sistema operativo</h2><div class="kv-list mt">${[['Distribuição', h.os], ['Kernel', h.kernel], ['Build do kernel', x.kernel_full || '—'], ['Gestor de pacotes', x.package_manager || '—'], ['Fuso horário', x.timezone || sys.timezone], ['Sincronização NTP', x.ntp_synced == null ? '—' : x.ntp_synced ? 'Sim' : 'Não'], ['Reinício pendente', x.reboot_required ? 'Sim' : 'Não']].map(([k, v]) => `<div><span>${k}</span><strong>${esc(v)}</strong></div>`).join('')}</div></section>`
      + `<section class="panel half pad"><h2>Hardware</h2><div class="kv-list mt">${[['Fabricante', x.vendor || '—'], ['Modelo', x.product || '—'], ['Virtualização', x.virtualization || '—'], ['Processador', sys.cpu.model], ['Memória', fmt.bytes(sys.memory.total)], ['Bateria', sys.battery ? `${fmt.pct(sys.battery.percent, 0)}${sys.battery.plugged ? ' · ligada à corrente' : ''}` : '—']].map(([k, v]) => `<div><span>${k}</span><strong>${esc(v)}</strong></div>`).join('')}</div></section></div>`;
  },
};

