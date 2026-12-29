/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:e8ab7d87519a3c26 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* Assistente «Novo projeto»: origem (GitHub ou ficheiros) → análise do código e tipo de projeto → nome e acesso
   (subdomínio, domínio próprio ou IP:porta) → execução → revisão. Substitui o assistente anterior. */

const siteIp = () => (App.live?.host?.addresses || []).map(a => a.address).find(a => /^\d+\.\d+\.\d+\.\d+$/.test(a) && !a.startsWith('127.') && !a.startsWith('169.254.')) || 'IP-DO-SERVIDOR';
const siteHost = s => s.access === 'internal' ? `só interno · 127.0.0.1:${s.port}` : s.access === 'preview' ? 'pré-visualização · sem domínio' :s.access === 'ip' ? (s.linked?.length ? s.linked[0] : `${siteIp()}:${s.ip_port}`) : (s.domain || '—');
const siteUrl = s => s.access === 'preview' ? `#sites/${s.id}` : `${s.access === 'ip' && s.linked?.length ? 'https' : 'http'}://${siteHost(s)}`;

const RUNTIME_CHOICES = [
  { value: 'static', label: 'Site estático', icon: 'globe', description: 'HTML, React, Vue, Astro ou Vite compilados. Servido pelo Nginx.' },
  { value: 'node', label: 'Node.js', icon: 'box', description: 'Next.js, Express, Nest. Processo systemd numa porta interna.' },
  { value: 'php', label: 'PHP', icon: 'terminal', description: 'Laravel, WordPress ou PHP puro via PHP-FPM.' },
  { value: 'python', label: 'Python', icon: 'cpu', description: 'Django, Flask ou FastAPI com Gunicorn/Uvicorn.' },
  { value: 'docker', label: 'Docker Compose', icon: 'layers', description: 'Stack do repositório publicada em 127.0.0.1.' },
  { value: 'app', label: 'Aplicação completa', icon: 'layers', description: 'Frontend + backend: React ou Node com ASP.NET, Node ou Python.' },
];
const DEFAULT_COMPONENTS = [{ id: 'web', kind: 'static', dir: 'frontend', path: '/', output: 'dist', build: true }, { id: 'api', kind: 'dotnet', dir: 'backend', project: '', path: '/api', port: 5080, health: '/' }];
const KIND_LABEL = { static: 'Ficheiros estáticos (Nginx)', node: 'Processo Node.js', dotnet: 'ASP.NET (.NET)', python: 'Processo Python' };

const Components = {
  editor(s) {
    const field = (i, key, label, value, attrs = '') => `<label class="field"><span class="field-label"><span>${label}</span></span><input data-comp="${i}" data-key="${key}" value="${esc(value ?? '')}" autocomplete="off" spellcheck="false" ${attrs}></label>`;
    return `<div class="comp-editor">${s.components.map((c, i) => `<div class="comp-row"><div class="row"><strong class="grow">${esc(c.id)}</strong><select data-comp="${i}" data-key="kind" aria-label="Tipo do componente">${Object.entries(KIND_LABEL).map(([v, l]) => `<option value="${v}" ${c.kind === v ? 'selected' : ''}>${l}</option>`).join('')}</select>${s.components.length > 1 ? `<button type="button" class="icon-button danger" data-comp-remove="${i}" aria-label="Retirar componente">${icon('trash')}</button>` : ''}</div><div class="form-grid mt">`
      + field(i, 'dir', 'Pasta no repositório', c.dir, 'class="mono"') + field(i, 'path', 'Responde em', c.path, 'class="mono"')
      + (c.kind === 'static' ? field(i, 'output', 'Pasta gerada pelo build', c.output, 'class="mono" placeholder="dist"') : field(i, 'port', 'Porta interna', c.port, 'type="number" min="1024" max="65535" class="mono"') + field(i, 'health', 'Caminho de verificação', c.health || '/', 'class="mono"'))
      + (c.kind === 'dotnet' ? field(i, 'project', 'Ficheiro .csproj (vazio: detetar)', c.project, 'class="mono"') : '')
      + (c.kind === 'python' ? field(i, 'start_command', 'Comando de arranque', c.start_command, 'class="mono" placeholder=".venv/bin/uvicorn main:app --host 127.0.0.1 --port $PORT"') : '')
      + '</div></div>').join('')}${s.components.length < 4 ? `<button type="button" class="button sm" data-comp-add>${icon('plus')}Acrescentar componente</button>` : ''}</div>`;
  },
  mount(body, s, ctl) {
    $$('[data-comp]', body).forEach(el => el.oninput = el.onchange = () => {
      const c = s.components[Number(el.dataset.comp)], key = el.dataset.key;
      if (c[key] === el.value) return;
      c[key] = key === 'port' ? Number(el.value) : el.value;
      if (key !== 'kind') return;
      if (c.kind === 'static') Object.assign(c, { path: '/', output: c.output || 'dist', build: true });
      else Object.assign(c, { port: c.port || 3000 + Number(el.dataset.comp), health: c.health || '/', build: true });
      ctl.redraw();
    });
    $$('[data-comp-remove]', body).forEach(b => b.onclick = () => { s.components.splice(Number(b.dataset.compRemove), 1); ctl.redraw(); });
    $('[data-comp-add]', body)?.addEventListener('click', () => { let n = s.components.length + 1; while (s.components.some(c => c.id === 'c' + n)) n++; s.components.push({ id: 'c' + n, kind: 'node', dir: '.', path: '/c' + n, port: 3000 + n, health: '/', build: true }); ctl.redraw(); });
  },
  validate(s) {
    const c = s.components || [], paths = c.map(x => x.path), ports = c.filter(x => x.kind !== 'static').map(x => Number(x.port));
    if (!c.length) return 'Acrescenta pelo menos um componente.';
    if (!paths.includes('/')) return 'Um dos componentes tem de responder em /.';
    if (new Set(paths).size !== paths.length) return 'Cada componente precisa de um caminho diferente.';
    if (c.some(x => x.kind === 'static' && x.path !== '/')) return 'Ficheiros estáticos só podem responder em /.';
    if (ports.some(p => !(p >= 1024 && p <= 65535)) || new Set(ports).size !== ports.length) return 'Cada processo precisa de uma porta própria entre 1024 e 65535.';
    const used = new Set(App.sites.flatMap(x => [x.ip_port, PROXIED_RT.includes(x.runtime) ? x.port : null, ...(x.components || []).map(y => y.port)]));
    const clash = ports.find(p => used.has(p) || (s.access === 'ip' && p === Number(s.ip_port)));
    return clash ? `A porta ${clash} já está a ser usada.` : null;
  },
  checks(list) { return list?.length ? `<div class="panel pad stack mt"><strong>Ficheiros de arranque verificados</strong>${list.map(x => `<div class="row"><span class="sdot ${x.ok ? '' : 'warn'}"></span><span class="grow2">${esc(x.text)}</span>${badge(x.ok ? 'ok' : 'warn', x.ok ? 'Encontrado' : 'Em falta')}</div>`).join('')}</div>` : ''; },
};
const PROXIED_RT = ['node', 'python', 'docker'];
const RUNTIME_DEFAULTS = { static: { build: 'none', public_dir: '.' }, php: { build: 'none', public_dir: '.' }, node: { build: 'none', public_dir: '.' }, python: { build: 'none', public_dir: '.', start_command: '.venv/bin/gunicorn app:app --bind 127.0.0.1:$PORT' }, docker: { build: 'none', public_dir: '.', compose_file: 'docker-compose.yml' } };

const SiteWizard2 = {
  applyCandidate(s, c) {
    s.cand = c.id; s.runtime = c.runtime; s.build = c.build || 'none'; s.public_dir = c.public_dir || '.';
    if (c.start_command) s.start_command = c.start_command;
    if (c.compose_file) s.compose_file = c.compose_file;
    s.notes = c.notes || []; s.framework = c.label; s.checks = c.checks || [];
    s.components = c.runtime === 'app' ? structuredClone(c.components) : null;
  },
  applyRuntime(s, runtime) { s.runtime = runtime; s.cand = null; s.notes = []; s.checks = []; s.components = runtime === 'app' ? structuredClone(DEFAULT_COMPONENTS) : null; Object.assign(s, { build: 'none', public_dir: '.' }, RUNTIME_DEFAULTS[runtime]); },
  envCount(text) { const n = String(text || '').split(/\r?\n/).filter(l => /^\s*(export\s+)?[A-Za-z_]\w*\s*=/.test(l)).length; return n ? `${n} variáve${n === 1 ? 'l' : 'is'}` : ''; },
  freePort(sites, from = 3000) { const used = new Set(sites.flatMap(x => [x.port, x.ip_port]).filter(Boolean)); let p = from; while (used.has(p)) p++; return p; },
  fqdn(s) { return s.access === 'sub' ? `${(s.sub || '').trim().toLowerCase()}.${s.zone}` : s.access === 'custom' ? (s.domain_raw || '').trim().toLowerCase().replace(/^https?:\/\//, '').replace(/\/.*$/, '') : ''; },
  address(s, ip) { if (s.access === 'internal') return `http://127.0.0.1:${s.port || '…'} (sem endereço público)`; if (s.access === 'preview') return 'Link temporário de pré-visualização (criado depois de publicar)'; return s.access === 'ip' ? `http://${ip || 'IP-DO-SERVIDOR'}:${s.ip_port || '…'}` : `https://${SiteWizard2.fqdn(s) || '…'}`; },

  /** Portas que o projeto precisa e que a firewall ainda não deixa passar. */
  blocked(fw, s) { return s.access === 'internal' || s.access === 'preview' || SiteWizard2.tunnelled(s) ? [] : (s.access === 'ip' ? [Number(s.ip_port)] : [80, 443]).filter(p => p && portBlocked(fw, p)); },

  /** O endereço escolhido é servido pelo Cloudflare Tunnel: não há portas para abrir. */
  tunnelled(s) {
    if (s.access === 'ip') return false;
    const host = SiteWizard2.fqdn(s);
    return (ZONES || []).some(z => z.tunnel && (host.endsWith('.' + z.name) || (z.tunnel.apex && host === z.name)));
  },

  async open() {
    const [, zonesRes, pkgs, fw] = await Promise.all([GitCheck.load(), api('/zones').catch(() => ({ zones: [], server_ips: [] })), api('/packages', { force: true }).catch(() => ({})), api('/firewall', { force: true }).catch(() => ({}))]);
    const proxyOwner = pkgs.web_ports_taken;
    ZONES = zonesRes.zones; const reach = zonesRes.reach || {}, behindNat = !!reach.behind_nat; const ips = [reach.public, reach.tailscale, reach.lan, ...zonesRes.server_ips.filter(ip => !ip.includes(':'))].filter(Boolean);
    if (!App.sites.length) { try { App.sites = (await api('/sites')).sites; } catch { } }
    const st = {
      source: 'git', runtime: 'static', build: 'none', branch: 'main', public_dir: '.', port: SiteWizard2.freePort(App.sites.filter(x => PROXIED_RT.includes(x.runtime))), php_socket: '/run/php/php8.3-fpm.sock',
      start_command: RUNTIME_DEFAULTS.python.start_command, compose_file: 'docker-compose.yml', name: '', id: '', repository: '', credential: '', auto_deploy: true, deploy_now: true, touched: false,
      open_fw: true, access: proxyOwner ? 'ip' : ZONES.length ? 'sub' : 'custom', components: null, checks: [], zone: ZONES[0]?.name || '', sub: '', domain_raw: '', ip_port: SiteWizard2.freePort(App.sites, 8100), notes: [], cand: null, override: false,
    };
    UI.wizard({
      title: 'Novo site ou aplicação', eyebrow: 'Assistente de criação', icon: 'rocket', submitLabel: 'Criar projeto', submitIcon: 'rocket', state: st, size: 'lg',
      steps: [
        /* 1 · Origem */
        { title: 'Origem',
          render: s => `<h3 class="wtitle">De onde vem o projeto?</h3>${W.cards(s, 'source', [
            { value: 'git', label: 'Repositório GitHub', icon: 'github', description: 'Deploys com um clique, releases com rollback e atualização automática a cada commit.', badge: 'Recomendado', badgeTone: 'ok' },
            { value: 'manual', label: 'Enviar ficheiros', icon: 'upload', description: 'Sem Git: envias os ficheiros pelo navegador. Só sites estáticos e PHP.' }])}`
            + (s.source === 'git' ? `<div class="mt">${GitCheck.fields(s)}</div>` : `<div class="mt">${H.notice('O projeto é criado com uma página inicial. Depois envias os teus ficheiros em <strong>Sites → Ficheiros</strong> (arrastar e largar).', '', 'upload')}</div>`),
          mount: (body, s, ctl) => { if (s.source === 'git') GitCheck.mount(body, s, ctl, () => { s.cand = null; }); },
          onInput: (k, s, ctl) => { if (k === 'source') { if (s.source === 'manual' && !['static', 'php'].includes(s.runtime)) SiteWizard2.applyRuntime(s, 'static'); ctl.redraw(); return; } GitCheck.invalidate(k, s); if (k === 'credential') ctl.redraw(); },
          validate: s => s.source === 'manual' ? null : !s.verify ? { _: 'Escolhe um repositório e verifica a ligação ao GitHub antes de continuar.' } : !s.verify.ok ? { _: s.verify.message } : null },

        /* 2 · Análise e tipo */
        { title: 'Tipo de projeto',
          render: s => {
            if (s.source === 'manual') return `<h3 class="wtitle">Que tipo de site vais publicar?</h3>${W.cards(s, 'runtime', RUNTIME_CHOICES.filter(r => ['static', 'php'].includes(r.value)))}`;
            const cands = s.verify?.candidates || [];
            if (cands.length && s.cand == null && !s.override) SiteWizard2.applyCandidate(s, cands[0]);
            const v = s.verify;
            const list = cands.map((c, i) => `<button type="button" class="cand ${s.cand === c.id ? 'on' : ''}" data-cand="${esc(c.id)}" aria-pressed="${s.cand === c.id}">${H.tile(RUNTIMES[c.runtime]?.[1] || 'globe', RUNTIME_TONE(c.runtime), 'sm')}<span class="cand-main"><strong>${esc(c.label)}</strong><small>${esc(RUNTIMES[c.runtime]?.[0] || c.runtime)} · ${esc(c.reason)}</small></span>${i === 0 ? badge('ok', 'Recomendado') : badge('mute', c.confidence + '%')}</button>`).join('');
            return `<h3 class="wtitle">Analisámos o repositório</h3><div class="analysis">${H.tile('github', 'ok')}<div class="grow2"><strong>${esc(v.full_name)}</strong> ${badge(v.private ? 'warn' : 'info', v.private ? 'Privado' : 'Público')}<small class="muted">${esc(v.description || 'Sem descrição')} · ${v.branches.length} branches${v.language ? ' · ' + esc(v.language) : ''}</small></div></div>`
              + `<p class="muted mb">${cands.length ? 'Este é o tipo de projeto que detetámos. Confirma, ou escolhe outro se não estiver certo.' : 'Não reconhecemos o tipo de projeto. Escolhe como o queres publicar.'}</p>`
              + (cands.length && !s.override ? `<div class="cand-list">${list}</div><button type="button" class="button sm mt" data-override>${icon('settings')}Nenhum destes: escolher outro tipo</button>` : `${W.cards(s, 'runtime', RUNTIME_CHOICES)}${cands.length ? `<button type="button" class="button sm mt" data-back-cands>${icon('arrow-left')}Voltar às sugestões</button>` : ''}`)
              + (s.runtime === 'app' && s.components ? `<h3 class="wtitle mt">Como arranca cada parte</h3>${Components.editor(s)}${s.override ? '' : Components.checks(s.checks)}` : '')
              + (s.notes?.length && !s.override ? `<div class="mt">${H.notice('<strong>A ter em conta:</strong><ul class="mt-sm">' + s.notes.map(n => `<li>${esc(n)}</li>`).join('') + '</ul>', 'warning', 'sparkles')}</div>` : '');
          },
          mount: (body, s, ctl) => {
            if (s.runtime === 'app' && s.components) Components.mount(body, s, ctl);
            $$('[data-cand]', body).forEach(b => b.onclick = () => { const c = s.verify.candidates.find(x => x.id === b.dataset.cand); SiteWizard2.applyCandidate(s, c); ctl.redraw(); });
            $('[data-override]', body)?.addEventListener('click', () => { s.override = true; ctl.redraw(); });
            $('[data-back-cands]', body)?.addEventListener('click', () => { s.override = false; s.cand = null; ctl.redraw(); });
          },
          onInput: (k, s, ctl) => { if (k === 'runtime') { const c = (s.verify?.candidates || []).find(x => x.runtime === s.runtime); if (c && !s.override) SiteWizard2.applyCandidate(s, c); else SiteWizard2.applyRuntime(s, s.runtime); ctl.redraw(); } },
          validate: s => !s.runtime ? { _: 'Escolhe o tipo de projeto.' } : s.runtime === 'app' && Components.validate(s) ? { _: Components.validate(s) } : null },

        /* 3 · Nome e acesso */
        { title: 'Nome e acesso',
          render: s => {
            const zones = ZONES || [], ip = ips[0];
            if (!s.name && s.source === 'git' && s.verify?.full_name) { const base = s.verify.full_name.split('/').pop(); s.name = base.replace(/[-_.]+/g, ' ').replace(/^\w/, c => c.toUpperCase()); if (!s.touched) { s.id = slugify(base); if (!s.sub) s.sub = s.id; } }
            const cards = [
              { value: 'sub', label: 'Subdomínio', icon: 'globe', description: zones.length ? `De ${zones.map(z => z.name).join(', ')}. DNS e HTTPS automáticos.` : 'Liga primeiro um domínio principal.', disabled: !zones.length, badge: zones.length ? 'Recomendado' : '', badgeTone: 'ok' },
              { value: 'custom', label: 'Domínio próprio', icon: 'link', description: 'Qualquer domínio; apontas o DNS no teu fornecedor.' },
              { value: 'ip', label: 'IP do servidor + porta', icon: 'server', description: 'Sem domínio: aceder por IP:porta. Só HTTP.' },
              { value: 'internal', label: 'Só interno', icon: 'lock', description: 'Sem endereço público. Só outro projeto deste servidor chega a ele (ex.: a API servida em /api do site).', disabled: !(PROXIED_RT.includes(s.runtime) || s.runtime === 'app'), badge: 'APIs', badgeTone: 'ok' },
              { value: 'preview', label: 'Pré-visualização', icon: 'eye', description: 'Ainda sem domínio: depois de publicar abre num link temporário (com prazo e proteção) para veres e partilhares.' },
            ];
            const input = s.access === 'preview'
              ? `<div class="wide">${H.notice('O projeto não fica num domínio: depois da primeira publicação o painel cria um <strong>link temporário</strong> (só abre com o link, fora dos motores de busca, 7 dias). Quando estiver pronto, muda o acesso para um domínio em Definições.', 'info', 'eye')}</div>`
              : s.access === 'internal'
              ? `<div class="wide">${H.notice('Nenhum domínio, porta ou túnel chega a este projeto: escuta só em 127.0.0.1. Depois de o publicar, abre o site público → Definições → <strong>Caminhos</strong> e encaminha por exemplo <code>/api</code> para ele.', 'info', 'lock')}</div>`
              : s.access === 'sub'
              ? W.field('sub', 'Subdomínio', `<div class="input-group">${W.input(s, 'sub', 'placeholder="loja" class="mono"')}<span class="addon after">.</span>${W.select(s, 'zone', zones.map(z => [z.name, z.name]))}</div>`, 'O registo DNS é criado automaticamente (Cloudflare) ou coberto pelo wildcard.', 'wide')
              : s.access === 'custom' ? W.field('domain_raw', 'Domínio', W.input(s, 'domain_raw', 'placeholder="app.exemplo.pt" class="mono"'), 'Aponta o registo A deste domínio para o servidor antes de ativar HTTPS.', 'wide')
                : W.field('ip_port', 'Porta de acesso', W.input(s, 'ip_port', 'type="number" min="1024" max="65535" class="mono"'), `Sugerida e livre: ${SiteWizard2.freePort(App.sites, 8100)}. Podes mudar o acesso mais tarde em Sites → Definições.`, 'wide');
            return (proxyOwner ? H.notice(`As portas 80/443 deste servidor já são usadas por <code>${esc(proxyOwner)}</code>. Publica por <strong>IP e porta</strong> e, no teu proxy, aponta o domínio para essa porta.`, 'warning') : '') + `<h3 class="wtitle">Nome do projeto</h3><div class="form-grid">${W.field('name', 'Nome', W.input(s, 'name', 'maxlength="80" placeholder="Loja online"'))}${W.field('id', 'Identificador / pasta', W.input(s, 'id', 'maxlength="31" class="mono"'), 'Pasta /srv/xdc/sites/&lt;id&gt; e utilizador isolado. Não muda depois.')}</div>`
              + `<h3 class="wtitle mt">Como vão aceder?</h3>${W.cards(s, 'access', cards)}<div class="form-grid mt">${input}<div class="wide"><span class="hud-label">Endereço final</span><div class="url-preview">${icon(s.access === 'ip' ? 'server' : 'lock')}<span data-addr>${esc(SiteWizard2.address(s, ip))}</span></div></div></div>`
              + (fw.engine && fw.active && SiteWizard2.blocked(fw, s).length ? `<div class="form-grid mt">${W.toggle(s, 'open_fw', s.access === 'ip' ? 'Abrir a porta de acesso na firewall' : 'Abrir as portas 80 e 443 na firewall', 'A firewall está ativa: sem isto o projeto só responde dentro do próprio servidor.')}</div>` : '')
              + (s.access === 'ip' ? `<div class="mt">${H.notice(behindNat ? 'Este servidor não tem IP público: por IP e porta o projeto só abre na rede local ou por Tailscale. Para abrir de qualquer lugar usa um subdomínio com Cloudflare Tunnel ou, depois de publicar, o link público temporário.' : 'Por IP e porta o acesso é só HTTP, sem cifra. Podes passar para um domínio com HTTPS depois, sem perder nada.', 'warning', 'shield')}</div>` : '');
          },
          onInput: (k, s, ctl, el) => {
            if (k === 'id') s.touched = true;
            if (k === 'sub') s.sub_touched = !!s.sub;   // o subdomínio acompanha o nome até ser escrito à mão
            if (k === 'name' && !s.touched) { s.id = slugify(el.value); const i = $('[data-s=id]'); if (i) i.value = s.id; if (!s.sub_touched) { s.sub = s.id; const sub = $('[data-s=sub]'); if (sub) sub.value = s.sub; } }
            if (['access', 'zone'].includes(k)) { ctl.redraw(); return; }
            const p = $('[data-addr]'); if (p) p.textContent = SiteWizard2.address(s, ips[0]);
          },
          validate: s => {
            const e = {};
            if (!s.name.trim()) e.name = 'Campo obrigatório.';
            if (!/^[a-z][a-z0-9-]{1,30}$/.test(s.id)) e.id = 'Minúsculas, números e hífen; começa por letra (2–31).'; else if (App.sites.some(x => x.id === s.id)) e.id = 'Já existe um projeto com este identificador.';
            if (s.access === 'preview') { /* sem domínio nem porta */ }
            else if (s.access === 'internal') { if (!(PROXIED_RT.includes(s.runtime) || s.runtime === 'app')) e._ = 'Só projetos com processo próprio podem ser apenas internos.'; }
            else if (s.access === 'ip') { const p = Number(s.ip_port); if (!(p >= 1024 && p <= 65535)) e.ip_port = 'Porta entre 1024 e 65535.'; else if (App.sites.some(x => x.ip_port === p || (PROXIED_RT.includes(x.runtime) && x.port === p))) e.ip_port = 'Porta já usada por outro projeto.'; }
            else {
              const d = SiteWizard2.fqdn(s);
              if (s.access === 'sub' && !/^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/.test((s.sub || '').trim().toLowerCase())) e.sub = 'Usa letras minúsculas, números e hífen.';
              else if (!DOMAIN_RE.test(d)) e[s.access === 'sub' ? 'sub' : 'domain_raw'] = 'Domínio inválido.';
              else if (App.sites.some(x => x.domain === d)) e[s.access === 'sub' ? 'sub' : 'domain_raw'] = 'Domínio já usado por outro projeto.';
            }
            return e;
          } },

        /* 4 · Execução */
        { title: 'Execução',
          render: s => {
            const proxied = PROXIED_RT.includes(s.runtime), req = REQUIREMENTS[s.runtime] || REQUIREMENTS.static;
            return `<h3 class="wtitle">Como corre no servidor</h3><div class="form-grid">`
              + (s.runtime === 'app' ? '' : proxied ? W.field('port', 'Porta interna', W.input(s, 'port', 'type="number" min="1024" max="65535"'), s.runtime === 'docker' ? 'Disponível no Compose como ${PORT}; publica-a como 127.0.0.1:${PORT}:porta-do-container.' : 'A aplicação deve escutar em PORT (127.0.0.1).') : W.field('public_dir', 'Pasta pública', W.input(s, 'public_dir', 'placeholder="dist, public ou ."'), 'Relativa à raiz do projeto.'))
              + (s.runtime === 'python' ? W.field('start_command', 'Comando de arranque', W.input(s, 'start_command', 'class="mono"'), 'Relativo à release; o ambiente virtual é criado a partir de requirements.txt.', 'wide')
                : s.runtime === 'docker' ? W.field('compose_file', 'Ficheiro Compose', W.input(s, 'compose_file', 'class="mono"'), 'Privilégios, rede do host e o socket do Docker são recusados.', 'wide')
                  : s.runtime === 'php' ? W.field('php_socket', 'Socket PHP-FPM', W.input(s, 'php_socket', 'class="mono"'))
                    : s.source === 'git' && s.runtime !== 'app' ? W.field('build', 'Build', W.select(s, 'build', [['none', 'Sem build'], ['npm', 'npm ci + npm run build']])) : '')
              + (s.source === 'git' ? W.toggle(s, 'auto_deploy', 'Publicar automaticamente quando houver commits novos', 'O painel verifica o GitHub a cada poucos minutos e atualiza a interface.') : '')
              + (s.source === 'git' ? W.field('dotenv', 'Variáveis de ambiente (.env, opcional)', `<textarea data-s="dotenv" name="dotenv" rows="5" class="mono" spellcheck="false" autocomplete="off" placeholder="NOME=valor">${esc(s.dotenv || '')}</textarea><span class="row wrap mt-sm"><label class="button tiny">${icon('file')}Escolher ficheiro .env<input type="file" hidden data-wizard-env></label><small class="muted" data-env-count>${SiteWizard2.envCount(s.dotenv)}</small></span>`, 'Guardadas só no servidor, antes da primeira publicação. Também podes defini-las depois no separador Variáveis do projeto.', 'wide') : '')
              + W.toggle(s, 'deploy_now', 'Fazer a primeira publicação logo a seguir') + `</div>`
              + (s.notes?.length ? `<div class="mt">${H.notice('<strong>Antes de publicar:</strong><ul class="mt-sm">' + s.notes.map(n => `<li>${esc(n)}</li>`).join('') + '</ul>', 'warning', 'sparkles')}</div>` : '')
              + `<div class="req-card">${icon('gauge')}<div><strong>Requisitos estimados</strong><small>${esc(req.note)} RAM recomendada ${fmt.bytes(req.ram)}.</small></div></div>`;
          },
          mount: (body, s) => {
            const area = $('[data-s=dotenv]', body), count = $('[data-env-count]', body);
            area?.addEventListener('input', () => { if (count) count.textContent = SiteWizard2.envCount(area.value); });
            $('[data-wizard-env]', body)?.addEventListener('change', async e => { const f = e.target.files[0]; if (!f) return; if (f.size > 200000) { UI.toast('O ficheiro é demasiado grande para um .env.', { type: 'error' }); return; } area.value = await f.text(); area.dispatchEvent(new Event('input', { bubbles: true })); });
          },
          validate: s => {
            const proxied = PROXIED_RT.includes(s.runtime);
            if (proxied && (!(s.port >= 1024 && s.port <= 65535) || App.sites.some(x => (PROXIED_RT.includes(x.runtime) && x.port === Number(s.port)) || x.ip_port === Number(s.port)) || (s.access === 'ip' && Number(s.port) === Number(s.ip_port)))) return { port: 'Porta entre 1024 e 65535, livre.' };
            if (s.runtime === 'python' && !/^[A-Za-z0-9_./-]+( [A-Za-z0-9_./:=$@,-]+){0,12}$/.test(s.start_command || '')) return { start_command: 'Comando simples, sem ; | & ou aspas.' };
            if (s.runtime === 'docker' && !/^[A-Za-z0-9_./-]{1,80}\.ya?ml$/.test(s.compose_file || '')) return { compose_file: 'Ex.: docker-compose.yml' };
            const bad = String(s.dotenv || '').split(String.fromCharCode(10)).findIndex(l => l.trim() && !l.trim().startsWith('#') && !/^\s*(export\s+)?[A-Za-z_]\w*\s*=/.test(l));
            if (bad >= 0) return { dotenv: `Linha ${bad + 1}: usa NOME=valor.` };
            if (s.runtime === 'app') return Components.validate(s) ? { _: Components.validate(s) } : null;
            if (!proxied && !String(s.public_dir).trim()) return { public_dir: 'Campo obrigatório.' };
            return null;
          } },

        /* 5 · Revisão */
        { title: 'Revisão',
          render: s => `<h3 class="wtitle">Confirma antes de criar</h3>${kvRows([
            ['Tipo', s.runtime === 'app' ? esc(RUNTIMES.app[0]) : `${esc(s.framework || RUNTIMES[s.runtime]?.[0] || s.runtime)} · ${esc(RUNTIMES[s.runtime]?.[0] || '')}`], ['Nome', esc(s.name)], ['Identificador', `<code>${esc(s.id)}</code>`],
            ['Endereço', `<code>${esc(SiteWizard2.address(s, ips[0]))}</code>`],
            s.source === 'git' ? ['Repositório', `${esc(repoName(s.repository))} · <code>${esc(s.branch)}</code>${s.verify?.private ? ' · privado' : ''}`] : ['Origem', 'Ficheiros enviados pelo navegador'],
            s.source === 'git' ? ['Último commit', s.verify?.commit ? `<code>${esc(s.verify.commit.sha.slice(0, 7))}</code> ${esc(s.verify.commit.message)}` : '—'] : null,
            s.runtime === 'app' ? ['Componentes', s.components.map(c => `<code>${esc(c.path)}</code> ${esc(KIND_LABEL[c.kind])} · ${esc(c.dir)}${c.port ? ' · porta ' + esc(c.port) : ''}`).join('<br>')] : PROXIED_RT.includes(s.runtime) ? ['Porta interna', s.port] : ['Pasta pública', `<code>${esc(s.public_dir)}</code>`],
            s.runtime === 'python' ? ['Arranque', `<code>${esc(s.start_command)}</code>`] : s.runtime === 'docker' ? ['Compose', `<code>${esc(s.compose_file)}</code>`] : s.source === 'git' && !['php', 'app'].includes(s.runtime) ? ['Build', s.build === 'npm' ? 'npm ci + npm run build' : 'Sem build'] : null,
            s.source === 'git' ? ['Deploy automático', s.auto_deploy ? 'Sim' : 'Não'] : null, ['Publicar agora', s.deploy_now ? 'Sim' : 'Não'],
            s.source === 'git' && String(s.dotenv || '').trim() ? ['Variáveis de ambiente', 'Guardadas no servidor antes de publicar'] : null,
            fw.engine && fw.active && SiteWizard2.blocked(fw, s).length ? ['Firewall', s.open_fw ? `Abrir ${SiteWizard2.blocked(fw, s).map(p => `<code>${p}/tcp</code>`).join(' ')}` : 'Portas continuam fechadas'] : null])}<div data-needs></div>`,
          async mount(body, s) {
            const box = $('[data-needs]', body); if (!box) return;
            try {
              const r = await api(`/ops/needs?runtime=${encodeURIComponent(s.runtime || '')}&build=${encodeURIComponent(s.build || 'none')}&kinds=${encodeURIComponent((s.components || []).map(c => c.kind).join(','))}`, { force: true });
              box.innerHTML = r.needs.length ? H.notice(`<strong>O painel vai instalar sozinho:</strong> ${r.needs.map(n => `<code>${esc(n)}</code>`).join(', ')}. Cada passo aparece no log da publicação.`, 'info', 'download') : H.notice('Este servidor já tem tudo o que o projeto precisa.', 'success', 'check-circle');
            } catch { }
          } },
      ],
      async onSubmit(s) {
        const proxied = PROXIED_RT.includes(s.runtime), domain = SiteWizard2.fqdn(s);
        const payload = {
          id: s.id, name: s.name.trim(), source: s.source, access: s.access === 'ip' ? 'ip' : s.access === 'internal' ? 'internal' : s.access === 'preview' ? 'preview' : 'domain', domain: ['internal', 'preview'].includes(s.access) ? '' : domain, ip_port: s.access === 'ip' ? Number(s.ip_port) : null,
          repository: s.source === 'git' ? s.repository.trim() : '', branch: s.branch || 'main', runtime: s.runtime, build: ['php', 'python', 'docker', 'app'].includes(s.runtime) ? 'none' : (s.build || 'none'),
          components: s.runtime === 'app' ? s.components : [], public_dir: ['docker', 'python', 'app'].includes(s.runtime) ? '.' : (s.public_dir || '.'), port: proxied ? Number(s.port) || 3000 : 3000, php_socket: s.php_socket,
          credential: s.source === 'git' ? (s.credential || null) : null, auto_deploy: s.source === 'git' && !!s.auto_deploy, start_command: s.runtime === 'python' ? s.start_command : '', compose_file: s.compose_file || 'docker-compose.yml',
        };
        await post('/sites', payload);
        let ready = true;
        if (s.source === 'git' && String(s.dotenv || '').trim()) {
          try { const r = await post(`/sites/${s.id}/environment`, { mode: 'merge', dotenv: s.dotenv }); if (r.skipped?.length) UI.toast(`Ignoradas por serem geridas pelo painel: ${r.skipped.join(', ')}`, { type: 'info', title: 'Variáveis' }); }
          catch (e) { ready = false; UI.toast(e.message, { type: 'warning', title: 'Variáveis' }); }
        }
        // subdomínio de um domínio principal ligado (escolhido ou escrito à mão): o painel trata do DNS na Cloudflare sem mais passos
        const zoneName = s.access === 'sub' ? s.zone : s.access === 'custom' ? (ZONES || []).find(z => domain.endsWith('.' + z.name))?.name : '';
        if (zoneName) { try { const r = await post(`/zones/${encodeURIComponent(zoneName)}/records`, { name: domain }); if (r.message) UI.toast(r.message, { type: 'info', title: 'DNS' }); } catch (e) { UI.toast(e.message, { type: 'warning', title: 'DNS' }); } }
        UI.toast(s.deploy_now ? 'A primeira publicação está em curso.' : 'Já podes fazer o primeiro deploy.', { type: 'success', title: 'Projeto criado' });
        if (s.open_fw && fw.engine && fw.active && SiteWizard2.blocked(fw, s).length) { try { const r = await post('/firewall/site/' + s.id); Jobs.track(r.job_id, 'Abrir portas na firewall'); } catch (e) { UI.toast(e.message, { type: 'warning', title: 'Firewall' }); } }
        App.go(`sites/${s.id}${s.source === 'manual' ? '?tab=ficheiros' : ready ? '' : '?tab=ambiente'}`);
        if (s.deploy_now && ready) { try { const r = await post('/sites/' + s.id + '/deploy'); Jobs.track(r.job_id, 'Primeira publicação'); if (s.source === 'git') Jobs.open(r.job_id); } catch (e) { UI.toast(e.message, { type: 'warning', title: 'Deploy' }); } }
        // «Pré-visualização»: o link temporário fica na fila logo a seguir à primeira publicação
        if (s.access === 'preview' && s.deploy_now && ready) { try { const r = await post(`/sites/${s.id}/staging/link`, { protection: 'token', expires: '7d' }); Jobs.track(r.job_id, 'Link de pré-visualização'); } catch (e) { UI.toast(e.message, { type: 'warning', title: 'Pré-visualização' }); } }
      },
    });
  },
};
SiteWizard.open = () => SiteWizard2.open();

/** A firewall está ativa e não há regra que deixe entrar nesta porta TCP. */
const portBlocked = (fw, port) => {
  if (!fw?.engine || !fw.active || fw.defaults?.incoming === 'allow') return false;
  const names = { 22: ['ssh', 'OpenSSH'], 80: ['http'], 443: ['https'] }[port] || [];
  return !fw.rules.some(r => { const to = String(r.to).split(' ')[0].replace('/tcp', ''); return (to === String(port) || names.includes(to)) && ['ALLOW', 'LIMIT'].includes(r.action); });
};

/** Se a firewall bloquear o projeto, pergunta se abre as portas; o servidor abre-as e confirma que ficaram abertas. */
const askOpenPorts = async id => {
  let data; try { data = await api('/sites/' + encodeURIComponent(id), { force: true }); } catch { return; }
  const fw = data.firewall, blocked = (fw?.ports || []).filter(p => p.blocked).map(p => p.port);
  if (!fw?.active || !blocked.length) { UI.toast('A firewall já deixa passar as portas deste projeto.', { type: 'info', title: 'Firewall' }); return; }
  const list = blocked.map(p => `<code>${esc(p)}</code>`).join(' ');
  const job = await UI.confirm({ title: 'Abrir na firewall?', icon: 'shield', confirmLabel: 'Abrir portas', message: `O projeto <strong>${esc(data.site.name)}</strong> está bloqueado de fora: ${list}. Abrir expõe esta aplicação a quem chegar ao servidor.`, action: () => post('/firewall/site/' + encodeURIComponent(id)) });
  if (job?.job_id) { Jobs.track(job.job_id, 'Abrir portas na firewall'); Jobs.open(job.job_id); }
};

/* ---------------- change how a project is reached (domain or IP:port), any time after creation ---------------- */
Object.assign(ACTIONS, {
  'site-firewall': el => askOpenPorts(el.dataset.id),
  'site-access': async el => {
    const site = App.ctx.state.site, zonesRes = await api('/zones').catch(() => ({ server_ips: [] })), ip = zonesRes.server_ips.find(i => !i.includes(':'));
    UI.form({
      title: 'Acesso ao projeto', icon: 'globe', submitLabel: 'Guardar acesso',
      intro: H.notice('Mudar o acesso reescreve o vhost do Nginx. Ficheiros, releases e variáveis não são tocados. Se passares a um domínio, ativa o HTTPS depois.', 'warning'),
      values: { access: site.access || 'domain', domain: site.domain || '', ip_port: site.ip_port || SiteWizard2.freePort(App.sites, 8100) },
      fields: [
        { name: 'access', label: 'Como acedem', type: 'choice', wide: true, options: [{ value: 'domain', label: 'Domínio', description: 'Subdomínio ou domínio próprio, com HTTPS.' }, { value: 'ip', label: 'IP + porta', description: ip ? `http://${ip}:porta` : 'Acesso direto por IP, só HTTP.' },
          ...(PROXIED_RT.includes(site.runtime) || site.runtime === 'app' ? [{ value: 'internal', label: 'Só interno', description: 'Sem endereço público; servido por outro projeto (ex.: /api do site).' }] : []),
          { value: 'preview', label: 'Pré-visualização', description: 'Ainda sem domínio: abre só por links temporários (página do projeto → Links de pré-visualização).' }] },
        { name: 'domain', label: 'Domínio', mono: true, wide: true, placeholder: 'app.exemplo.pt', showIf: d => d.access === 'domain' },
        { name: 'ip_port', label: 'Porta de acesso', type: 'number', min: 1024, max: 65535, mono: true, wide: true, showIf: d => d.access === 'ip', help: 'Se a firewall a bloquear, perguntamos se a queres abrir.' },
      ],
      async onSubmit(v) { const r = await post(`/sites/${site.id}/access`, { access: v.access, domain: v.access === 'domain' ? v.domain || '' : '', ip_port: v.access === 'ip' ? Number(v.ip_port) : null }); if (r.job_id) Jobs.track(r.job_id, 'Acesso de ' + site.name); UI.toast('Acesso atualizado.', { type: 'success' }); if (v.access !== 'internal') setTimeout(() => askOpenPorts(site.id), 400); App.refreshSoon(); },
    });
  },
  /* caminhos deste site servidos por outro projeto: p.ex. /api → a API, que fica só interna (sem nome nem porta própria) */
  'site-routes': async () => {
    const site = App.ctx.state.site;
    const targets = App.sites.filter(x => x.id !== site.id && (PROXIED_RT.includes(x.runtime) || x.runtime === 'app'));
    UI.form({
      title: 'Caminhos servidos por outro projeto', icon: 'git', submitLabel: 'Guardar caminhos',
      intro: H.notice(`Um caminho por linha: <code>/caminho projeto</code>. Exemplo: <code>/api xdc-api</code> serve <code>https://${esc(site.domain || 'site')}/api/…</code> pela API deste servidor, sem ela ter endereço público. O caminho chega inteiro à aplicação.${targets.length ? ' Projetos disponíveis: ' + targets.map(t => `<code>${esc(t.id)}</code>`).join(' ') : ' Ainda não há projetos com processo próprio.'}`, 'info'),
      values: { routes: (site.routes || []).map(r => `${r.path} ${r.site}`).join(String.fromCharCode(10)) },
      fields: [{ name: 'routes', label: 'Caminhos', type: 'textarea', rows: 4, mono: true, wide: true, placeholder: '/api xdc-api' }],
      async onSubmit(v) {
        const routes = String(v.routes || '').split(String.fromCharCode(10)).map(l => l.trim()).filter(Boolean).map(l => { const [path, target] = l.split(/\s+/); return { path, site: target || '' }; });
        const r = await post(`/sites/${site.id}/routes`, { routes });
        if (r.job_id) Jobs.track(r.job_id, 'Caminhos de ' + site.name);
        UI.toast(routes.length ? 'Caminhos guardados.' : 'Caminhos retirados.', { type: 'success' }); App.refreshSoon();
      },
    });
  },
});
