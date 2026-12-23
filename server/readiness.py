# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:26eb9007e44c22a3 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""«Pôr o servidor pronto»: assistente de primeiro arranque, por passos e retomável.

Cada passo lê o estado REAL do servidor (nada é presumido), explica o risco em linguagem simples e propõe uma ação. As ações reaproveitam
as rotas que já existem no painel, com as proteções delas (a firewall garante o SSH antes de ativar, o SSH recusa desligar a
palavra-passe sem uma chave de administrador, o DNS local reverte-se sozinho se falhar…). Este módulo nunca altera o servidor: só lê e
guarda o que a pessoa decidiu saltar ou confirmar. A pontuação «Servidor pronto: X de Y» aparece na Visão geral."""
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as Timeout
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import store, system

router = APIRouter(prefix='/api/ready')
_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix='xdc-ready')
_summary = {'at': 0.0, 'value': None}

# id, título, porquê (o risco, em linguagem simples)
STEPS = (
    ('firewall', 'Firewall ativa, com o SSH garantido', 'Sem firewall, qualquer programa que abra uma porta fica à vista da internet. O SSH é permitido antes de a ligar, para não ficares de fora.'),
    ('ssh', 'SSH só com chaves', 'Palavras-passe adivinham-se: os robôs tentam milhares por dia. Com chaves SSH só entra quem tem o ficheiro da chave no computador.'),
    ('2fa', 'Verificação em dois passos no painel', 'Quem descobrir a tua palavra-passe entra no painel e abre um terminal como root. O segundo passo (código no telemóvel) impede-o.'),
    ('alerts', 'Canal de alertas testado', 'Se um serviço falhar ou o disco encher e ninguém souber, o problema só se nota quando os clientes reclamam.'),
    ('backup-key', 'Chave de recuperação das cópias guardada', 'As cópias estão cifradas. Se o disco do servidor morrer, sem esta chave as cópias na nuvem não se conseguem abrir.'),
    ('backups', 'Cópias de segurança automáticas fora deste disco', 'Um disco avariado, um erro ou um ataque de ransomware apagam tudo o que só existe neste servidor.'),
    ('domain', 'Domínio e Cloudflare Tunnel', 'O túnel põe os sites online sem abrir portas no router nem expor o IP de casa.'),
    ('kernel', 'Proteções de rede do kernel', 'Ajustes do Linux que travam ataques simples (SYN flood, pacotes falsificados, redirecionamentos).'),
    ('updates', 'Atualizações de segurança automáticas', 'As falhas de segurança são corrigidas todas as semanas. Sem atualizações automáticas o servidor fica vulnerável até te lembrares.'),
    ('dns', 'DNS local (unbound)', 'Se o DNS de que o servidor depende falhar, ele deixa de encontrar os teus próprios domínios e o monitor dá falsos «em baixo».'),
    ('heartbeat', 'Vigia externo', 'Se faltar a luz ou a internet, o servidor não consegue avisar ninguém. Um vigia fora de casa repara no silêncio e avisa-te.'),
    ('restore-test', 'Restauro de teste das cópias', 'Uma cópia que nunca foi restaurada é só uma esperança. O teste recupera-a à parte, confere-a e apaga-a.'),
    ('network', 'Ligação por cabo', 'A Wi-Fi perde-se com interferências e reinícios do router; um servidor deve estar ligado por cabo.'),
    ('power', 'Arrancar sozinho depois de uma falha de energia', 'Sem esta opção, depois de um corte de luz o servidor fica desligado até alguém carregar no botão.'),
)
TITLES = {s[0]: s[1] for s in STEPS}
# Sem isto o servidor não está pronto. O resto é recomendado: melhora, mas não o torna inseguro.
REQUIRED = ('firewall', 'ssh', '2fa', 'alerts', 'backup-key', 'backups', 'updates')


def state():
    return {'skipped': {}, 'confirmed': {}, 'current': None, **(store.setting('ready:state') or {})}


def _step(sid, status, detail, action=None, **extra):
    return {'id': sid, 'status': status, 'detail': detail, 'action': action, **extra}


def _link(href, label='Abrir'):
    return {'kind': 'link', 'href': href, 'label': label}


def _api(path, body, label, confirm, job=True):
    return {'kind': 'api', 'path': path, 'body': body, 'label': label, 'confirm': confirm, 'job': job}


# ---------------------------------------------------------------- verificações (cada uma só lê)
def check_firewall(request):
    from . import features
    if not system.LINUX:
        return _step('firewall', 'na', 'Disponível num servidor Linux.')
    fw = features.firewall_view()
    sp = features.ssh_port()
    ssh_ok = features._ssh_allowed(fw['rules'], sp)
    deny = fw['defaults'].get('incoming') in {'deny', 'reject'}
    if fw['active'] and deny and ssh_ok:
        return _step('firewall', 'ok', f"{fw['engine']} ativa, entradas bloqueadas por omissão, SSH (porta {sp}) permitido com limite de tentativas.")
    recs = features.firewall_recommendations(request)['recommendations']
    ids = [r['id'] for r in recs if r['id'] in ('install-ufw', 'ssh', 'default-deny', 'enable') and not r['applied']]
    if 'install-ufw' in ids:
        return _step('firewall', 'todo', 'Não há firewall instalada.', _link('#network/firewall', 'Abrir a firewall'))
    missing = [t for t, ok in (('ativa', fw['active']), ('entradas bloqueadas por omissão', deny), (f'SSH {sp} permitido', ssh_ok)) if not ok]
    detail = f"{fw['engine'] or 'Firewall'}: falta {', '.join(missing)}."
    if not ids:
        return _step('firewall', 'todo', detail, _link('#network/firewall', 'Abrir a firewall'))
    titles = {r['id']: r['title'] for r in recs}
    return _step('firewall', 'todo', detail, _api('/firewall/apply', {'ids': ids}, 'Ativar a firewall',
                 ['O SSH é permitido primeiro (com limite de tentativas), depois a política passa a «negar entradas» e só então a firewall liga.',
                  *[titles[i] for i in ids], 'Se tiveres sites a responder diretamente nas portas 80/443 (sem túnel), abre-as em Rede e firewall.']))


def check_ssh():
    from . import ops
    if not system.LINUX:
        return _step('ssh', 'na', 'Disponível num servidor Linux.')
    data = ops.access_get()
    sshd = data.get('sshd') or {}
    if not data.get('privileged'):
        return _step('ssh', 'unknown', 'O painel não corre como root: não consegue ver as chaves autorizadas.', _link('#server/acessos', 'Abrir acessos SSH'))
    admins = [u for u in data['users'] if u['sudo']]
    if any(u['keys'] is None for u in admins) and not any(u['keys'] for u in admins):
        return _step('ssh', 'unknown', ops.CANNOT_SEE, _link('#server/acessos', 'Abrir acessos SSH'))
    with_keys = [u['name'] for u in admins if u['keys']]
    users = [u['name'] for u in data['users']]
    if not with_keys:
        return _step('ssh', 'todo', 'Nenhum administrador (root ou sudo) tem uma chave SSH autorizada.',
                     {'kind': 'ssh-key', 'label': 'Adicionar a minha chave', 'users': [u['name'] for u in admins] or users})
    if sshd.get('password_auth'):
        return _step('ssh', 'todo', f"Chaves de {', '.join(with_keys)} autorizadas, mas o SSH ainda aceita palavra-passe.",
                     _api('/ops/access/sshd', {'password_auth': False, 'root_login': 'prohibit-password'}, 'Desligar a palavra-passe no SSH',
                          ['Antes: abre um terminal NOVO no teu computador e confirma que entras com a chave (ssh utilizador@servidor). Mantém este painel aberto.',
                           'O SSH passa a aceitar só chaves (PasswordAuthentication no) e o root só entra com chave.',
                           'O painel recusa se nenhum administrador tiver chave, e testa a configuração (sshd -t) antes de a aplicar.'], job=False))
    return _step('ssh', 'ok', f"Só chaves. Administradores com chave: {', '.join(with_keys)}.")


def check_2fa(request):
    from . import accounts
    try:
        me = accounts.current_user(request)
    except HTTPException:
        me = {}
    admins = store.query("SELECT username, totp_enabled FROM users WHERE role='admin' OR role IS NULL")
    missing = [a['username'] for a in admins if not a.get('totp_enabled')]
    if not missing:
        return _step('2fa', 'ok', 'Todos os administradores do painel usam verificação em dois passos.')
    mine = me.get('username') in missing
    return _step('2fa', 'todo', f"Sem segundo passo: {', '.join(missing)}.",
                 {'kind': 'action', 'name': '2fa-setup', 'label': 'Ativar na minha conta'} if mine else _link('#settings/utilizadores', 'Abrir utilizadores'))


def check_alerts():
    from . import alerts
    cfg = alerts.config()
    channels = [c for c in alerts.CHANNELS if cfg[c].get('enabled')]
    tested = store.setting('alerts:tested') or {}
    if cfg['enabled'] and channels and any(tested.get(c) for c in channels):
        return _step('alerts', 'ok', 'Alertas ligados por ' + ' e '.join({'email': 'email', 'telegram': 'Telegram', 'webhook': 'webhook'}[c] for c in channels) + ', com envio de teste confirmado.')
    if cfg['enabled'] and channels:
        return _step('alerts', 'todo', 'Canal ligado, mas ainda sem um envio de teste bem-sucedido.', _link('#settings/alertas', 'Enviar um teste'))
    return _step('alerts', 'todo', 'Nenhum canal de alertas ligado.', _link('#settings/alertas', 'Ligar Discord, Telegram ou email'))


def check_backup_key():
    if not store.setting('backup:key'):
        return _step('backup-key', 'todo', 'A chave é criada com o primeiro destino de cópias.', _link('#settings/backups', 'Configurar as cópias'))
    if store.setting('backup:key_saved'):
        return _step('backup-key', 'ok', 'Já mostraste (e guardaste) a chave de recuperação.')
    return _step('backup-key', 'todo', 'A chave existe mas nunca foi mostrada: guarda-a num gestor de palavras-passe, fora deste servidor.',
                 {'kind': 'action', 'name': 'backup-key', 'label': 'Mostrar a chave'})


def check_backups():
    from . import backupsets
    if not system.LINUX:
        return _step('backups', 'na', 'Disponível num servidor Linux.')
    st = backupsets.status()
    if not st['active_tasks']:
        return _step('backups', 'todo', 'Não há cópias automáticas.', _link('#settings/backups', 'Criar destino e tarefa'))
    if st['failed']:
        return _step('backups', 'todo', 'A última cópia falhou.', _link('#settings/backups', 'Ver o erro'))
    if st['local_only']:
        return _step('backups', 'todo', 'As cópias ficam no mesmo disco do sistema: se o disco avariar, perdem-se juntas.', _link('#settings/backups', 'Juntar a nuvem ou outro disco'))
    if not st['last']:
        return _step('backups', 'todo', f"{st['active_tasks']} tarefa(s) ativa(s), ainda sem nenhuma cópia feita.", _link('#settings/backups', 'Correr agora'))
    return _step('backups', 'ok', f"{st['active_tasks']} tarefa(s) ativa(s); última cópia bem-sucedida em {time.strftime('%d/%m %H:%M', time.localtime(st['last']))}.")


def check_domain():
    from . import tunnel, zones
    if not system.LINUX:
        return _step('domain', 'na', 'Disponível num servidor Linux.')
    rows = zones.zones_all()
    if not rows:
        return _step('domain', 'todo', 'Nenhum domínio ligado ao painel.', _link('#domains', 'Ligar um domínio'))
    t = tunnel.overview()
    if t['running'] and t['zones']:
        return _step('domain', 'ok', f"Túnel ativo para {', '.join(z['name'] for z in t['zones'])}.")
    if t['running']:
        return _step('domain', 'ok', 'Túnel Cloudflare ativo (criado na Cloudflare).')
    return _step('domain', 'todo', f"{len(rows)} domínio(s) ligado(s), sem túnel ativo.", _link('#domains', 'Ativar o túnel'))


def check_kernel():
    from . import hardware
    if not system.LINUX:
        return _step('kernel', 'na', 'Disponível num servidor Linux.'), _step('updates', 'na', 'Disponível num servidor Linux.')
    plan = hardware.build_plan(facts=hardware.collect_facts())
    pending = [p for p in plan if p['group'] == 'Segurança' and p['op'] == 'sysctl' and p['status'] == 'todo']
    if pending:
        kernel = _step('kernel', 'todo', f'{len(pending)} proteção(ões) em falta: ' + ', '.join(p['title'] for p in pending[:4]) + ('…' if len(pending) > 4 else '.'),
                       _api('/tuning/apply', {'ids': [p['id'] for p in pending]}, 'Aplicar as proteções',
                            ['Ficam num ficheiro próprio (/etc/sysctl.d), aplicam-se já e mantêm-se depois de reiniciar.', *[p['title'] for p in pending],
                             'Revertem-se em Servidor → Ajustes.']))
    else:
        kernel = _step('kernel', 'ok', 'As proteções de rede do kernel estão ativas.')
    item = next((p for p in plan if p['id'] == 'unattended'), None)
    if not item or item['status'] == 'na':
        updates = _step('updates', 'na', 'Só em Debian e Ubuntu (unattended-upgrades).')
    elif item['status'] == 'ok':
        updates = _step('updates', 'ok', 'As correções de segurança instalam-se sozinhas todos os dias.')
    else:
        updates = _step('updates', 'todo', 'As correções de segurança só se instalam quando alguém se lembra.',
                        _api('/tuning/apply', {'ids': ['unattended']}, 'Ligar as atualizações automáticas',
                             ['Instala o pacote unattended-upgrades e liga-o.', 'Só instala correções de segurança e não reinicia o servidor sozinho.']))
    return kernel, updates


def check_dns():
    from . import localdns
    st = localdns.status()
    if not st['supported']:
        return _step('dns', 'na', st['summary'])
    if st['level'] == 'ok':
        return _step('dns', 'ok', st['summary'])
    if st.get('conflicts'):
        return _step('dns', 'todo', 'A porta 53 já está ocupada por outro programa: ' + ', '.join(sorted({c['process'] or '?' for c in st['conflicts']})) + '.', _link('#network/dns', 'Ver detalhes'))
    if not st.get('apt'):
        return _step('dns', 'na', 'A configuração automática do DNS local só existe para Debian e Ubuntu.')
    return _step('dns', 'todo', st['summary'], _api('/localdns/apply', {'confirm': True}, 'Instalar o DNS local', st['plan']))


def check_heartbeat():
    from . import heartbeat
    hb = heartbeat.public()
    if hb['mode'] and hb['level'] in ('ok', 'pending'):
        where = 'Cloudflare Worker' if hb['mode'] == 'worker' else (hb.get('service') or 'serviço externo')
        return _step('heartbeat', 'ok', f"Ligado ({where}): avisa se o servidor ficar {hb['minutes'] if hb['mode'] == 'worker' else 'alguns'} minutos em silêncio.")
    if hb['mode']:
        return _step('heartbeat', 'todo', 'Ligado, mas os últimos sinais não chegaram ao vigia: ' + (hb['runtime'].get('last_error') or '?'), _link('#settings/alertas', 'Ver o vigia'))
    return _step('heartbeat', 'todo', 'Desligado: se faltar a luz ou a internet, ninguém é avisado.', _link('#settings/alertas', 'Ligar o vigia'))


def check_restore():
    from . import backupsets, restoretest
    if not system.LINUX:
        return _step('restore-test', 'na', 'Disponível num servidor Linux.')
    s = restoretest.summary()
    if not backupsets.tasks():
        return _step('restore-test', 'todo', 'Primeiro é preciso ter cópias de segurança.', _link('#settings/backups', 'Configurar as cópias'))
    run = _api('/backup/restore-test/run', {}, 'Fazer o primeiro restauro de teste',
               ['Para cada tarefa, recupera a cópia mais recente numa pasta temporária e confere ficheiros, tamanhos e somas.',
                'Carrega cada base de dados numa base temporária (xdc_restore_test_…) e conta as linhas.',
                'No fim apaga tudo. Nada do servidor é substituído.', 'Fica agendado para todos os meses (podes mudar em Definições → Backups).'])
    run['schedule'] = not s['enabled']
    if s['last'] and s['ok'] and not s['stale']:
        return _step('restore-test', 'ok', f"Último restauro testado há {s['days']} dia(s): OK." + ('' if s['enabled'] else ' Não está agendado.'))
    if s['last'] and not s['ok']:
        return _step('restore-test', 'todo', f"O último restauro de teste (há {s['days']} dia(s)) falhou.", _link('#settings/backups', 'Ver o relatório'))
    return _step('restore-test', 'todo', 'Nunca foi testado restaurar as cópias.' if not s['last'] else f"O último teste foi há {s['days']} dias.", run)


def default_interface():
    try:
        for line in Path('/proc/net/route').read_text().splitlines()[1:]:
            parts = line.split()
            if len(parts) > 2 and parts[1] == '00000000':
                return parts[0]
    except OSError:
        pass
    return None


def wireless(iface):
    base = Path('/sys/class/net') / iface
    return (base / 'wireless').exists() or (base / 'phy80211').exists() or iface.startswith('wl')


def wired_with_cable():
    out = []
    for base in Path('/sys/class/net').glob('*'):
        if (base / 'device').exists() and not wireless(base.name):
            try:
                if (base / 'carrier').read_text().strip() == '1':
                    out.append(base.name)
            except OSError:
                pass
    return out


def check_network():
    if not system.LINUX:
        return _step('network', 'na', 'Disponível num servidor Linux.')
    iface = default_interface()
    if not iface:
        return _step('network', 'unknown', 'Não encontrei a ligação por onde o servidor sai para a internet.')
    if not wireless(iface):
        return _step('network', 'ok', f'O servidor sai para a internet por cabo ({iface}).')
    cabled = wired_with_cable()
    hint = f" Há cabo ligado em {', '.join(cabled)}, mas a internet continua a sair pela Wi-Fi: confirma a configuração de rede." if cabled else \
        ' Liga um cabo de rede do router ao servidor; o sistema passa a usá-lo sozinho na maioria das instalações.'
    return _step('network', 'todo', f'O servidor está ligado por Wi-Fi ({iface}).' + hint, {'kind': 'recheck', 'label': 'Voltar a verificar'})


def vendor():
    read = lambda name: system._read(f'/sys/class/dmi/id/{name}').strip()
    return read('sys_vendor'), read('product_name')


def check_power():
    confirmed = state()['confirmed'].get('power')
    make, model = vendor() if system.LINUX else ('', '')
    if 'apple' in make.lower():
        help_text = (f'Este servidor é um {model or "Mac"}. No Mac a opção «arrancar depois de uma falha de energia» fica guardada no próprio '
                     'computador (SMC), por isso vale também com Linux: se ainda tiveres o macOS noutro disco, arranca-o uma vez e corre '
                     '«sudo pmset -a autorestart 1» no Terminal. Depois volta ao Linux. Num Mac mini sem macOS, o arranque automático '
                     'não se ativa a partir do Linux de forma fiável: a alternativa é uma tomada inteligente ou uma UPS.')
    else:
        help_text = ('Entra na BIOS/UEFI ao ligar o servidor (tecla Del, F2 ou F10) e procura «Restore on AC Power Loss», «AC Power Recovery» '
                     'ou «After Power Failure». Escolhe «Power On» (ligar) e grava.')
    help_text += ' Testa: com o servidor ligado, desliga-o da tomada, espera 10 segundos e volta a ligar. Deve arrancar sozinho.'
    if confirmed:
        return _step('power', 'ok', f"Confirmaste que testaste o arranque automático ({time.strftime('%d/%m/%Y', time.localtime(confirmed))}).", help=help_text)
    return _step('power', 'manual', 'Não se consegue ler a partir do sistema: confirma depois de testares.', {'kind': 'confirm', 'label': 'Já testei: arranca sozinho'}, help=help_text)


# ---------------------------------------------------------------- juntar tudo
def collect(request):
    jobs = {
        'firewall': lambda: check_firewall(request), 'ssh': check_ssh, '2fa': lambda: check_2fa(request), 'alerts': check_alerts,
        'backup-key': check_backup_key, 'backups': check_backups, 'domain': check_domain, 'kernel+updates': check_kernel, 'dns': check_dns,
        'heartbeat': check_heartbeat, 'restore-test': check_restore, 'network': check_network, 'power': check_power,
    }
    futures = {k: _pool.submit(fn) for k, fn in jobs.items()}
    found = {}
    for key, future in futures.items():
        try:
            value = future.result(timeout=25)
        except Timeout:
            value = None
            detail = 'A verificação demorou demasiado. Volta a tentar.'
        except Exception as exc:          # um passo que falha não pode esconder os outros
            value = None
            detail = f'Não foi possível verificar: {getattr(exc, "detail", None) or exc}'[:300]
        ids = key.split('+')
        if value is None:
            value = tuple(_step(i, 'unknown', detail) for i in ids)
        for item in (value if isinstance(value, tuple) else (value,)):
            found[item['id']] = item
    st = state()
    steps = []
    for sid, title, risk in STEPS:
        item = found.get(sid) or _step(sid, 'unknown', 'Sem informação.')
        item.update(title=title, risk=risk, required=sid in REQUIRED, skipped=bool(st['skipped'].get(sid)) and item['status'] != 'ok')
        steps.append(item)
    return steps, st


def score(steps):
    counted = [s for s in steps if s['status'] != 'na' and (s['status'] == 'ok' or not s['skipped'])]
    done = sum(1 for s in counted if s['status'] == 'ok')
    part = lambda rows: {'done': sum(1 for s in rows if s['status'] == 'ok'), 'total': len(rows)}
    return {'done': done, 'total': len(counted), 'required': part([s for s in counted if s['id'] in REQUIRED]),
            'recommended': part([s for s in counted if s['id'] not in REQUIRED]), 'skipped': sum(1 for s in steps if s['skipped']), 'na': sum(1 for s in steps if s['status'] == 'na')}


def first_open(steps, current=None):
    pending = [s for s in steps if s['status'] not in ('ok', 'na') and not s['skipped']]
    if current and any(s['id'] == current for s in pending):
        return current
    return pending[0]['id'] if pending else None


# ---------------------------------------------------------------- rotas
@router.get('')
def ready_get(request: Request):
    steps, st = collect(request)
    out = {'steps': steps, 'score': score(steps), 'current': first_open(steps, st.get('current'))}
    _summary.update(at=time.time(), value=_summary_from(out))
    return out


def _summary_from(full):
    from . import heartbeat, restoretest
    pending = [{'id': s['id'], 'title': s['title'], 'required': s['id'] in REQUIRED} for s in full['steps'] if s['status'] not in ('ok', 'na') and not s['skipped']]
    pending.sort(key=lambda p: not p['required'])        # o obrigatório primeiro
    try:
        hb = heartbeat.public()
        hb = {'mode': hb['mode'], 'level': hb['level'], 'last_ok': hb['runtime'].get('last_ok')}
    except Exception:
        hb = None
    try:
        restore = restoretest.summary()
    except Exception:
        restore = None
    return {**full['score'], 'pending': pending[:3], 'heartbeat': hb, 'restore': restore, 'time': time.time()}


@router.get('/summary')
def ready_summary(request: Request):
    """Para a Visão geral: a pontuação fica 2 minutos em cache (as verificações completas demoram alguns segundos)."""
    if not _summary['value'] or time.time() - _summary['at'] > 120:
        ready_get(request)
    return _summary['value']


class SkipIn(BaseModel):
    id: str = Field(max_length=40)
    skip: bool = True


@router.post('/skip')
def ready_skip(data: SkipIn):
    if data.id not in TITLES:
        raise HTTPException(404, 'Passo desconhecido.')
    st = state()
    if data.skip:
        st['skipped'][data.id] = time.time()
    else:
        st['skipped'].pop(data.id, None)
    store.set_setting('ready:state', st)
    _summary['at'] = 0
    store.audit('ready.skip' if data.skip else 'ready.unskip', data.id)
    return {'ok': True}


class ConfirmIn(BaseModel):
    id: str = Field(max_length=40)
    confirmed: bool = True


@router.post('/confirm')
def ready_confirm(data: ConfirmIn):
    if data.id != 'power':
        raise HTTPException(400, 'Este passo verifica-se sozinho.')
    st = state()
    if data.confirmed:
        st['confirmed'][data.id] = time.time()
    else:
        st['confirmed'].pop(data.id, None)
    store.set_setting('ready:state', st)
    _summary['at'] = 0
    store.audit('ready.confirm', f"{data.id}={'sim' if data.confirmed else 'não'}")
    return {'ok': True}


class VisitIn(BaseModel):
    id: str = Field(max_length=40)


@router.post('/visit')
def ready_visit(data: VisitIn):
    """Guarda o passo aberto: ao voltar ao assistente, continua onde ficaste."""
    if data.id not in TITLES:
        raise HTTPException(404, 'Passo desconhecido.')
    st = state()
    st['current'] = data.id
    store.set_setting('ready:state', st)
    return {'ok': True}


def invalidate():
    _summary['at'] = 0
