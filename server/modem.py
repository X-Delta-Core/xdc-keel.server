# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:ea63fe46ac9d8bce - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Dados móveis: pen ou modem 4G/5G por USB (ModemManager/mmcli) e telemóvel ligado ao servidor.

Há dois tipos de pen, e o painel trata os dois:
- «modem»: o ModemManager fala com ela (QMI, MBIM ou porta série). Precisa do APN da operadora e, às vezes, do PIN do SIM.
- «router» (HiLink e semelhantes): aparece como uma placa de rede e liga-se sozinha; o APN define-se na página da própria pen.

O APN, a palavra-passe do APN e o PIN ficam num perfil do NetworkManager que só o root lê. Nunca vão em argumentos de comandos
(que qualquer utilizador do servidor consegue ver), nem para a auditoria, nem voltam ao navegador."""
import json
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path

from . import store

KEY = 'netfo:modem'
PROFILE = 'Keel dados moveis'
PROFILE_FILE = Path('/etc/NetworkManager/system-connections/keel-modem.nmconnection')
USB = Path('/sys/bus/usb/devices')
DEFAULTS = {'apn': '', 'username': '', 'roaming': False, 'mode': 'auto', 'has_password': False, 'has_pin': False}
# mobile-broadband-provider-info (GNOME). São valores de partida: a operadora pode ter outro APN para cartões só de dados.
APNS = [('PT', 'MEO', 'internet', '', ''), ('PT', 'NOS', 'umts', '', ''), ('PT', 'Vodafone', 'internet.vodafone.pt', 'vodafone', 'vodafone'), ('PT', 'DIGI', 'internet', '', ''),
        ('BR', 'Vivo', 'zap.vivo.com.br', 'vivo', 'vivo'), ('BR', 'Claro', 'claro.com.br', 'claro', 'claro'), ('BR', 'TIM', 'tim.br', 'tim', 'tim')]
MODEM_VENDORS = {'12d1': 'Huawei', '19d2': 'ZTE', '1199': 'Sierra Wireless', '2c7c': 'Quectel', '1e0e': 'SIMCom', '1bbb': 'Alcatel', '2cb7': 'Fibocom', '1bc7': 'Telit', '05c6': 'Qualcomm', '2dee': 'MeiG'}
PHONE_VENDORS = {'05ac': 'Apple', '18d1': 'Google', '04e8': 'Samsung', '2717': 'Xiaomi', '22b8': 'Motorola', '2a70': 'OnePlus', '1004': 'LG', '0fce': 'Sony', '22d9': 'OPPO', '2d95': 'vivo'}
ADAPTER_VENDORS = {'0bda', '0b95', '17ef', '2357', '0b05', '13b1', '413c', '045e'}     # placas de rede USB: usam os mesmos controladores que as pens
TECH = (('5gnr', '5G'), ('lte', '4G'), ('hspa', '3G'), ('hsdpa', '3G'), ('hsupa', '3G'), ('umts', '3G'), ('evdo', '3G'), ('edge', '2G'), ('gprs', '2G'), ('gsm', '2G'))
STATES = {'failed': 'Com erro', 'unknown': 'Desconhecido', 'initializing': 'A arrancar', 'locked': 'SIM bloqueado', 'disabled': 'Desligado', 'disabling': 'A desligar', 'enabling': 'A ligar',
          'enabled': 'À procura de rede', 'searching': 'À procura de rede', 'registered': 'Com rede, sem dados', 'disconnecting': 'A desligar os dados', 'connecting': 'A ligar os dados', 'connected': 'Ligado'}


class ModemError(ValueError):
    pass


def _run(args, timeout=15):
    """Devolve (código, saída). LC_ALL=C: as respostas são lidas por este código, não por pessoas."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, env={**os.environ, 'LC_ALL': 'C'})
        return r.returncode, (r.stdout or '') + (r.stderr or '')
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, str(exc)


def _json(args):
    code, out = _run(args, 8)
    if code:
        return {}
    try:
        return json.loads(out)
    except ValueError:
        return {}


# ---------------------------------------------------------------- leitura
def _clean(value):
    return '' if value in (None, '--', 'unknown') else value


def parse_modes(rows):
    """«allowed: 4g, 5g; preferred: 5g» -> [({'4g','5g'}, '5g')]."""
    out = []
    for row in rows if isinstance(rows, list) else [rows or '']:
        m = re.match(r'allowed:\s*([^;]+);\s*preferred:\s*(\S+)', str(row).strip())
        if m:
            out.append((frozenset(re.findall(r'[2-5]g', m.group(1))), '' if m.group(2) == 'none' else m.group(2)))
    return out


def mode_options(supported):
    """As escolhas que este modem aceita mesmo, das que interessam a um servidor."""
    allowed = {a for a, _ in supported}
    return ['auto'] + [name for name, want in (('4g5g', {'4g', '5g'}), ('5g', {'5g'}), ('4g', {'4g'})) if frozenset(want) in allowed]


def mode_args(mode, supported):
    if not supported:
        return []
    if mode == 'auto':
        allowed = max((a for a, _ in supported), key=len)
    else:
        allowed = frozenset({'4g5g': ('4g', '5g'), '5g': ('5g',), '4g': ('4g',)}.get(mode, ()))
    preferred = [p for a, p in supported if a == allowed]
    if not preferred:
        return []
    best = max(preferred)                       # «5g» antes de «4g» antes de «sem preferência»
    return ['--set-allowed-modes=' + '|'.join(sorted(allowed))] + ([f'--set-preferred-mode={best}'] if best else [])


def parse_modem(data, index=''):
    """Resposta do `mmcli -m N -J` só com o que o painel mostra. O IMEI e o número de telefone ficam de fora de propósito."""
    m = data.get('modem') or {}
    g, net = m.get('generic') or {}, m.get('3gpp') or {}
    if not g:
        return None
    techs = [t.lower() for t in (g.get('access-technologies') or []) if t]
    tech = next((label for key, label in TECH if any(t.startswith(key) for t in techs)), '')
    ports = [str(p) for p in (g.get('ports') or [])]
    retries = {k: int(n) for k, n in re.findall(r'([\w-]+) \((\d+)\)', ' '.join(map(str, g.get('unlock-retries') or [])))}
    state = _clean(g.get('state')) or 'unknown'
    lock = _clean(g.get('unlock-required')) or 'none'
    supported = parse_modes(g.get('supported-modes'))
    try:
        signal = int((g.get('signal-quality') or {}).get('value') or 0)
    except ValueError:
        signal = 0
    return {'index': str(index), 'maker': _clean(g.get('manufacturer')), 'model': _clean(g.get('model')), 'state': state, 'state_label': STATES.get(state, state),
            'reason': _clean(g.get('state-failed-reason')) if state == 'failed' else '', 'operator': _clean(net.get('operator-name')),
            'registration': _clean(net.get('registration-state')), 'roaming': _clean(net.get('registration-state')).startswith('roaming'), 'tech': tech, 'signal': signal,
            'lock': '' if lock in ('none', 'sim-pin2', 'sim-puk2') else lock, 'pin_retries': retries.get('sim-pin'), 'port': _clean(g.get('primary-port')),
            'net': next((p.split(' ')[0] for p in ports if p.endswith('(net)')), ''), 'modes': mode_options(supported), 'supported': supported}


def modems():
    if not shutil.which('mmcli'):
        return []
    found = []
    for path in _json(['mmcli', '-L', '-J']).get('modem-list') or []:
        index = str(path).rsplit('/', 1)[-1]
        if index.isdigit():
            item = parse_modem(_json(['mmcli', '-m', index, '-J']), index)
            if item:
                found.append(item)
    return found


def public(item):
    return {k: v for k, v in item.items() if k != 'supported'}


def _read(path):
    try:
        return path.read_text(encoding='utf-8', errors='replace').strip()
    except OSError:
        return ''


def usb_vendor(name, base=Path('/sys/class/net')):
    """Fabricante USB (idVendor) da placa `name`, ou vazio se não for USB."""
    try:
        here = (base / name / 'device').resolve()
    except OSError:
        return ''
    for folder in (here, *list(here.parents)[:4]):
        vendor = _read(folder / 'idVendor')
        if vendor:
            return vendor.lower()
    return ''


def usb_pens(base=None):
    """Pens 4G/5G vistas no USB, mesmo que o sistema ainda não fale com elas. `storage`: ficou em modo de disco, com os programas do Windows."""
    pens = []
    base = base or USB
    try:
        folders = sorted(base.iterdir())
    except OSError:
        return pens
    for d in folders:
        vendor = _read(d / 'idVendor').lower()
        if vendor not in MODEM_VENDORS:
            continue
        classes = {_read(i / 'bInterfaceClass').lower() for i in folders if i.name.startswith(d.name + ':')} - {''}
        pens.append({'vendor': vendor, 'maker': _read(d / 'manufacturer') or MODEM_VENDORS[vendor], 'product': _read(d / 'product'), 'storage': classes == {'08'}})
    return pens


# ---------------------------------------------------------------- definições
def settings():
    saved = store.setting(KEY) or {}
    return {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}


def _escape(value):
    """Formato GKeyFile: a barra invertida e o espaço inicial têm de ir escapados."""
    value = value.replace('\\', '\\\\')
    return '\\s' + value[1:] if value.startswith(' ') else value


def _unescape(value):
    return re.sub(r'\\(.)', lambda m: ' ' if m.group(1) == 's' else m.group(1), value)


def profile_secrets(text):
    """Palavra-passe do APN e PIN já guardados no perfil (para não os perder quando se muda só o APN)."""
    out, section = {}, ''
    for line in text.splitlines():
        if line.startswith('['):
            section = line.strip('[] ')
        elif section == 'gsm' and '=' in line:
            key, value = line.split('=', 1)
            if key in ('password', 'pin', 'connection-uuid'):
                out[key] = _unescape(value)
        elif section == 'connection' and line.startswith('uuid='):
            out['uuid'] = line[5:]
    return out


def profile_text(cfg, password='', pin='', ident=''):
    for name, value in (('APN', cfg['apn']), ('utilizador', cfg['username']), ('palavra-passe', password)):
        if re.search(r'[\x00-\x1f\x7f]', value):
            raise ModemError(f'O campo «{name}» tem caracteres que não são permitidos.')
    if cfg['apn'] and not re.fullmatch(r'[A-Za-z0-9._-]{1,100}', cfg['apn']):
        raise ModemError('O APN só pode ter letras, números, pontos, traços e «_» (por exemplo, internet.vodafone.pt).')
    if pin and not re.fullmatch(r'\d{4,8}', pin):
        raise ModemError('O PIN do SIM tem entre 4 e 8 algarismos.')
    gsm = [f'apn={cfg["apn"]}'] if cfg['apn'] else ['auto-config=true']
    if cfg['username']:
        gsm.append(f'username={_escape(cfg["username"])}')
    if password:
        gsm.append(f'password={_escape(password)}')
    if pin:
        gsm.append(f'pin={pin}')
    if not cfg['roaming']:
        gsm.append('home-only=true')
    return '\n'.join(['[connection]', f'id={PROFILE}', f'uuid={ident or uuid.uuid4()}', 'type=gsm', 'autoconnect=true', 'autoconnect-priority=100', 'metered=1', '',
                      '[gsm]', *gsm, '', '[ipv4]', 'method=auto', '', '[ipv6]', 'method=auto', ''])


def write_profile(text, path=None):
    """Escreve já com 0600: os segredos nunca chegam a estar legíveis por outros utilizadores."""
    path = path or PROFILE_FILE
    temp = path.with_name('.' + path.name + '.tmp')
    temp.unlink(missing_ok=True)
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    os.replace(temp, path)


def explain(out):
    """Erro do NetworkManager em palavras simples."""
    low = out.lower()
    for words, message in ((('no suitable device', 'no device'), 'Não há nenhuma pen pronta a ligar. Confirma se está bem encaixada e se o SIM foi reconhecido.'),
                           (('sim-pin', 'pin', 'secrets were required'), 'O SIM pede um PIN, ou o PIN guardado está errado. Confirma-o antes de tentar outra vez: à terceira falha o SIM bloqueia.'),
                           (('apn', 'service-option', 'no-cellular'), 'A operadora recusou o APN. Confirma o nome certo com a operadora.'),
                           (('registration', 'not registered', 'roaming'), 'O SIM não conseguiu entrar na rede. Vê o sinal, se o cartão está ativo e se precisa de roaming.'),
                           (('timeout', 'timed out'), 'A rede não respondeu a tempo. Volta a tentar daqui a um minuto.')):
        if any(w in low for w in words):
            return message
    return 'Não foi possível ligar os dados móveis. Vê a verificação passo a passo para saber onde parou.'


def save(cfg, password, pin):
    """Guarda o perfil e liga. Campos secretos vazios mantêm o que já lá estava."""
    if not shutil.which('nmcli'):
        raise ModemError('Falta o NetworkManager neste servidor.')
    old = profile_secrets(_read(PROFILE_FILE)) if PROFILE_FILE.exists() else {}
    same_apn = settings()['apn'] == cfg['apn'] and settings()['username'] == cfg['username']
    password = password or (old.get('password', '') if same_apn else '')
    pin = pin or old.get('pin', '')
    locked = next((m for m in modems() if m['lock']), None)
    if locked and 'puk' in locked['lock']:
        raise ModemError('O SIM está bloqueado e pede o PUK. Põe-no num telemóvel, desbloqueia-o com o PUK da operadora e volta a encaixá-lo na pen.')
    if locked and pin and locked['pin_retries'] == 1:
        raise ModemError('Só resta uma tentativa de PIN antes de o SIM bloquear. Põe o SIM num telemóvel, confirma lá o PIN e volta a encaixá-lo na pen.')
    write_profile(profile_text(cfg, password, pin, old.get('uuid', '')))
    store.set_setting(KEY, {**cfg, 'has_password': bool(password), 'has_pin': bool(pin)})
    code, out = _run(['nmcli', 'connection', 'load', str(PROFILE_FILE)])
    if code:
        raise ModemError('O NetworkManager não aceitou as definições. Confirma o APN.')
    apply_mode(cfg['mode'])


def connect():
    _run(['nmcli', 'connection', 'modify', 'id', PROFILE, 'connection.autoconnect', 'yes'])
    code, out = _run(['nmcli', '-w', '60', 'connection', 'up', 'id', PROFILE], 70)
    if code:
        raise ModemError(explain(out))


def disconnect():
    _run(['nmcli', 'connection', 'modify', 'id', PROFILE, 'connection.autoconnect', 'no'])
    _run(['nmcli', 'connection', 'down', 'id', PROFILE], 30)


def forget():
    _run(['nmcli', 'connection', 'delete', 'id', PROFILE], 30)
    PROFILE_FILE.unlink(missing_ok=True)
    store.set_setting(KEY, None)


def apply_mode(mode, items=None):
    """4G, 5G ou os dois. A pen esquece esta escolha quando é desligada, por isso o monitor volta a aplicá-la."""
    for item in modems() if items is None else items:
        args = mode_args(mode, item['supported'])
        if args:
            _run(['mmcli', '-m', item['index'], *args], 30)


def restart():
    """Reinicia a pen (ou procura-a outra vez). Uma que ficou em modo de disco é mandada mudar para modo de modem."""
    items = modems()
    for item in items:
        _run(['mmcli', '-m', item['index'], '--reset'], 30)
    if not items:
        for pen in usb_pens():
            _run(['udevadm', 'trigger', '--action=add', '--subsystem-match=usb', f'--attr-match=idVendor={pen["vendor"]}'], 15)
        _run(['mmcli', '--scan-modems'], 15)
    return len(items)


# ---------------------------------------------------------------- verificação passo a passo
def checks(items, pens, cfg, ifaces, health, daemon):
    """Onde é que os dados móveis pararam. Cada passo: ok True/False, ou None quando depende de um passo anterior."""
    link = next((i for i in ifaces if i['kind'] == 'modem'), None)
    m = items[0] if items else None
    out = []

    def add(ident, ok, title, detail=''):
        out.append({'id': ident, 'ok': ok, 'title': title, 'detail': detail})
        return ok is True

    pen = pens[0] if pens else None
    seen = bool(m or pen or link)
    name = ' '.join(x for x in ((m or {}).get('maker') or (pen or {}).get('maker', ''), (m or {}).get('model') or (pen or {}).get('product', '')) if x)
    if not add('usb', seen, 'Pen ligada ao servidor', name or ('Vista como placa de rede.' if link else 'Encaixa a pen numa porta USB do servidor e espera cerca de um minuto.')):
        return out
    if link and not m:                          # tipo «router»: faz tudo sozinha
        ip = add('ip', bool(link['ip']), 'Endereço recebido da pen', link['ip'].split('/')[0] if link['ip'] else 'A pen ainda não deu um endereço ao servidor. Confirma na página dela se o SIM está ativo.')
        add('internet', health.get(link['name']) if ip else None, 'Internet a passar pela pen', '' if health.get(link['name']) is not False else 'Abre a página da pen e confirma o APN, o PIN e o saldo de dados.')
        return out
    if not add('service', daemon, 'Serviço de modems a funcionar', '' if daemon else 'Falta o ModemManager. No servidor: apt install modemmanager usb-modeswitch'):
        return out
    if not add('mode', bool(m), 'Pen em modo de modem', '' if m else 'Está em modo de disco. Usa «Reiniciar pen» para a mudar.' if pen and pen['storage'] else 'O servidor vê a pen, mas ainda não a reconhece como modem. Usa «Reiniciar pen».'):
        return out
    no_sim = m['reason'].startswith('sim')
    sim = not no_sim and not m['lock']
    left = f' Restam {m["pin_retries"]} tentativas.' if m['pin_retries'] is not None else ''
    if not add('sim', sim, 'Cartão SIM pronto', '' if sim else 'Não há SIM na pen, ou não foi lido.' if no_sim else 'Pede o PUK: desbloqueia o SIM num telemóvel.' if 'puk' in m['lock'] else f'Pede o PIN.{left}'):
        return out
    registered = m['registration'] in ('home', 'roaming') or m['state'] in ('registered', 'connecting', 'connected')
    where = ' · '.join(x for x in (m['operator'], m['tech'], f'sinal {m["signal"]}%' if m['signal'] else '') if x)
    if m['roaming'] and not cfg['roaming']:
        add('network', False, 'Rede da operadora', 'O SIM está em roaming e o roaming está desligado.')
        return out
    if not add('network', registered, 'Rede da operadora', where if registered else 'Ainda à procura de rede. Aproxima a pen de uma janela ou usa um cabo USB de extensão.'):
        return out
    up = bool(link and link['ip'])
    if not add('ip', up, 'Dados móveis ligados', link['ip'].split('/')[0] if up else 'Confirma o APN da operadora.' if cfg['apn'] else 'Falta escolher a operadora (APN).'):
        return out
    add('internet', health.get(link['name']), 'Internet a passar pela pen', 'A operadora deu endereço mas não há internet. Confirma o saldo de dados.' if health.get(link['name']) is False else '')
    return out


def daemon_running():
    return bool(shutil.which('mmcli')) and _run(['systemctl', 'is-active', '--quiet', 'ModemManager'], 5)[0] == 0
