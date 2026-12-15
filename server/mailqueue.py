# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:0d8fc527c0539148 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""E-mail automático (3/4): fila persistente (SQLite do painel), chaves dos sites, supressões, limites, tentativas e retenção.

Uma mensagem entra por `submit` (a API pública) ou `send_test` (o painel), fica na tabela `mail_messages` e um trabalhador em
segundo plano (`loop`) entrega-a. Tentativas: falhas transitórias (4xx, ligação, TLS, greylisting, autenticação) repetem-se com
espera crescente (1 min, 5 min, 15 min, 1 h, 3 h, 6 h, 12 h…) até ao máximo de tentativas; 5xx é definitivo. Só quando o servidor
diz que a caixa não existe (5.1.x) o destinatário entra na lista de supressão. O conteúdo (sempre cifrado com o cofre do painel)
é apagado ao fim de `retention_days`; o registo (assunto, destinatário mascarado, estado) ao fim de `log_days`."""
import asyncio
import hashlib
import ipaddress
import json
import random
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone

from . import mailcheck, mailcore, store, vault
from .mailcore import MailError, Transient

BACKOFF = (60, 300, 900, 3600, 10800, 21600, 43200)
STATUSES = ('queued', 'sending', 'sent', 'failed', 'bounced', 'suppressed')
SUPPRESSION_REASONS = ('hard_bounce', 'complaint', 'manual')
OVERRIDABLE = ('complaint', 'manual')            # nunca se envia a quem tem a caixa inexistente (hard_bounce)
# Servidores de reencaminhamento conhecidos (o assistente «envio gratuito» e as Definições). Os limites são os dos planos gratuitos à data
# desta versão: confirma-os no site do serviço. `dkim`: 'provider' = o serviço pede registos CNAME próprios (colados no assistente);
# a assinatura do Keel (DKIM próprio) funciona sempre, com qualquer serviço. `spf_optional`: o serviço envia com o seu próprio domínio
# de retorno, por isso o SPF do teu domínio não precisa de o incluir (o DMARC passa pela assinatura DKIM).
PRESETS = [
    {'id': 'brevo', 'name': 'Brevo', 'free': True, 'host': 'smtp-relay.brevo.com', 'port': 587, 'security': 'starttls', 'spf_include': 'spf.brevo.com', 'spf_optional': False,
     'daily_limit': 300, 'limit_text': '300 e-mails por dia (plano gratuito)', 'user_hint': 'O «Login SMTP» que o Brevo mostra em SMTP e API (não é a palavra-passe da conta).',
     'password_hint': 'Uma chave SMTP criada em SMTP e API → Chaves SMTP.', 'dkim': 'provider', 'url': 'https://www.brevo.com/',
     'tips': ['Autentica o domínio em Remetentes, domínios e IPs do Brevo: ele mostra os registos DKIM (CNAME) e o código de verificação a publicar.',
              'O plano gratuito junta uma linha de publicidade do Brevo no fim das mensagens; o plano pago retira-a.']},
    {'id': 'resend', 'name': 'Resend', 'free': True, 'host': 'smtp.resend.com', 'port': 465, 'security': 'tls', 'spf_include': '', 'spf_optional': True,
     'daily_limit': 100, 'limit_text': '100 e-mails por dia e 3000 por mês (plano gratuito)', 'user_hint': 'O utilizador é sempre «resend».', 'password_hint': 'Uma chave de API do Resend (começa por re_).',
     'dkim': 'provider', 'url': 'https://resend.com/',
     'tips': ['Adiciona o domínio no Resend e publica os registos que ele mostra (DKIM e um subdomínio «send» para o retorno).',
              'O Resend usa um subdomínio próprio no SPF, por isso aqui não é preciso nenhum «include».']},
    {'id': 'mailjet', 'name': 'Mailjet', 'free': True, 'host': 'in-v3.mailjet.com', 'port': 587, 'security': 'starttls', 'spf_include': 'spf.mailjet.com', 'spf_optional': False,
     'daily_limit': 200, 'limit_text': '200 e-mails por dia (plano gratuito)', 'user_hint': 'A chave de API (API Key) do Mailjet.', 'password_hint': 'A chave secreta (Secret Key) do Mailjet.',
     'dkim': 'provider', 'url': 'https://www.mailjet.com/',
     'tips': ['Valida primeiro o remetente ou o domínio em Contas → Remetentes e domínios; o Mailjet mostra os registos DKIM e SPF.']},
    {'id': 'gmail', 'name': 'Gmail / Google Workspace', 'free': True, 'host': 'smtp.gmail.com', 'port': 587, 'security': 'starttls', 'spf_include': '_spf.google.com', 'spf_optional': False,
     'daily_limit': 500, 'limit_text': 'cerca de 500 por dia numa conta Gmail e 2000 no Workspace', 'user_hint': 'O endereço completo da conta.',
     'password_hint': 'Uma palavra-passe de aplicação (exige a verificação em dois passos).', 'dkim': 'own', 'url': 'https://support.google.com/mail/answer/185833',
     'tips': ['O Gmail só deixa enviar «De» o próprio endereço da conta ou um alias já verificado em «Enviar como»; o resto é reescrito.',
              'Serve para começar e para volumes pequenos; um serviço de envio dedicado é mais fiável.']},
    {'id': 'ses', 'name': 'Amazon SES', 'free': False, 'host': 'email-smtp.eu-west-1.amazonaws.com', 'port': 587, 'security': 'starttls', 'spf_include': 'amazonses.com', 'spf_optional': False,
     'daily_limit': 0, 'limit_text': 'pago por mensagem (começa em modo de testes)', 'user_hint': 'As credenciais SMTP do SES (não as da conta AWS).', 'password_hint': 'A palavra-passe SMTP do SES.',
     'dkim': 'provider', 'url': 'https://aws.amazon.com/ses/', 'tips': ['O servidor muda com a região: troca «eu-west-1» pela tua.']},
    {'id': 'mailgun', 'name': 'Mailgun', 'free': False, 'host': 'smtp.mailgun.org', 'port': 587, 'security': 'starttls', 'spf_include': 'mailgun.org', 'spf_optional': False,
     'daily_limit': 0, 'limit_text': 'depende do plano', 'user_hint': 'O utilizador SMTP do domínio (postmaster@…).', 'password_hint': 'A palavra-passe SMTP do domínio.', 'dkim': 'provider',
     'url': 'https://www.mailgun.com/', 'tips': []},
    {'id': 'm365', 'name': 'Microsoft 365', 'free': False, 'host': 'smtp.office365.com', 'port': 587, 'security': 'starttls', 'spf_include': 'spf.protection.outlook.com', 'spf_optional': False,
     'daily_limit': 0, 'limit_text': 'cerca de 10000 por dia por caixa', 'user_hint': 'O endereço completo da caixa.', 'password_hint': 'A palavra-passe (o SMTP autenticado tem de estar ativo na caixa).',
     'dkim': 'own', 'url': 'https://learn.microsoft.com/exchange/mail-flow-best-practices/how-to-set-up-a-multifunction-device-or-application-to-send-email-using-microsoft-365-or-office-365',
     'tips': []},
    {'id': 'custom', 'name': 'O meu próprio SMTP', 'free': True, 'host': '', 'port': 587, 'security': 'starttls', 'spf_include': '', 'spf_optional': False,
     'daily_limit': 0, 'limit_text': 'o que o teu servidor permitir', 'user_hint': '', 'password_hint': '', 'dkim': 'own', 'url': '',
     'tips': ['Qualquer servidor SMTP serve: caixa de correio do domínio, Postfix noutra máquina ou um VPS. Pode trocar-se mais tarde sem mexer em código.']},
]
PRESET_IDS = [p['id'] for p in PRESETS]
DEFAULTS = {
    'enabled': False, 'transport': 'relay', 'preset': '', 'provider_records': [],
    'relay': {'host': '', 'port': 587, 'security': 'starttls', 'user': '', 'helo': '', 'spf_include': '', 'spf_optional': False},
    'direct': {'helo': '', 'ip': '', 'require_tls': False},
    'default_from': '', 'identities': [],
    'envelope_from': '', 'dkim': {'enabled': True, 'selector': 'keel', 'created': 0},
    'retention_days': 7, 'log_days': 90, 'max_size_kb': 512, 'rate_global_per_min': 120, 'daily_limit': 2000, 'max_attempts': 8,
    'api_remote': False, 'transactional_override': False,
}
SCHEMA = '''
CREATE TABLE IF NOT EXISTS mail_keys(id TEXT PRIMARY KEY, name TEXT, prefix TEXT, hash TEXT, from_addrs TEXT, rate INTEGER, ips TEXT,
    manage INTEGER DEFAULT 0, created REAL, revoked REAL, last_used REAL, used INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS mail_keys_hash ON mail_keys(hash);
CREATE TABLE IF NOT EXISTS mail_messages(id TEXT PRIMARY KEY, key_id TEXT, key_name TEXT, idem TEXT, phash TEXT, from_addr TEXT, rcpt TEXT,
    nrcpt INTEGER, subject TEXT, category TEXT, tags TEXT, size INTEGER, status TEXT, attempts INTEGER DEFAULT 0, next_attempt REAL,
    last_error TEXT, created REAL, sent_at REAL, locked REAL, payload TEXT);
CREATE INDEX IF NOT EXISTS mail_messages_due ON mail_messages(status, next_attempt);
CREATE INDEX IF NOT EXISTS mail_messages_created ON mail_messages(created);
CREATE UNIQUE INDEX IF NOT EXISTS mail_messages_idem ON mail_messages(key_id, idem) WHERE idem IS NOT NULL;
CREATE TABLE IF NOT EXISTS mail_suppressions(address TEXT PRIMARY KEY, reason TEXT, source TEXT, note TEXT, created REAL);
'''
_schema = set()
_lock = threading.Lock()
_windows = defaultdict(deque)
_failures = defaultdict(deque)
_touched = {}
_loop = None
_wake = None
_remote = {'at': 0.0, 'value': False}


def ensure_schema():
    marker = str(store.DATA)
    if marker in _schema:
        return
    with store.connect() as db:
        db.executescript(SCHEMA)
    _schema.add(marker)


def query(sql, args=()):
    ensure_schema()
    return store.query(sql, args)


def execute(sql, args=()):
    ensure_schema()
    store.execute(sql, args)


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z') if t else None


def day_start(now=None):
    t = time.localtime(now or time.time())
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))


# ---------------------------------------------------------------- configuração
def _merge(base, extra):
    out = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in base.items()}
    for k, v in (extra or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


# Até à 0.9.3 o remetente por omissão vinha de fábrica com uma conta do autor. Agora o painel não traz nenhum, mas as instalações que já têm
# a configuração do correio guardada sem remetente herdavam aquele valor e continuam a usá-lo, para o correio não deixar de sair.
LEGACY_SENDER = {'default_from': 'operations@xdeltacore.com', 'identities': [{'address': 'operations@xdeltacore.com', 'name': 'X Delta Core'}]}


def config():
    saved = store.setting('mail:config', {}) or {}
    if saved and 'default_from' not in saved and 'identities' not in saved:
        saved = {**LEGACY_SENDER, **saved}
    return _merge(DEFAULTS, saved)


def password():
    return store.setting('mail:smtp_password', '') or ''


def sending_domain(cfg=None):
    return mailcore.domain_of((cfg or config())['default_from'])


def configured(cfg=None):
    cfg = cfg or config()
    return cfg['transport'] == 'direct' or bool(cfg['relay']['host'])


def public_config():
    cfg = config()
    return {**cfg, 'smtp_password_set': bool(password()), 'domain': sending_domain(cfg), 'configured': configured(cfg), 'dkim_info': dkim_info(cfg)}


HOST = re.compile(r'(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*')
SPF_HOST = re.compile(r'(?=.{1,253}$)[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?(?:\.[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?)*')
SELECTOR = re.compile(r'[a-z0-9][a-z0-9-]{0,30}')


def _int(value, name, low, high):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{name}: indica um número.')
    if not low <= number <= high:
        raise ValueError(f'{name}: entre {low} e {high}.')
    return number


def clean_provider_records(items, domain):
    """Registos DNS que o serviço de envio pede (CNAME de DKIM, TXT de verificação). Só dentro do domínio remetente, para o painel
    nunca publicar nada fora dele. O nome pode vir relativo («brevo1._domainkey») ou completo."""
    if not isinstance(items, list) or len(items) > 10:
        raise ValueError('Registos do serviço: no máximo 10.')
    out = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('Registo do serviço inválido.')
        kind = str(item.get('type', '')).strip().upper()
        name = str(item.get('name', '')).strip().lower().rstrip('.')
        value = str(item.get('value', '')).strip()
        if kind not in ('CNAME', 'TXT'):
            raise ValueError('Registo do serviço: o tipo tem de ser CNAME ou TXT.')
        if not name or any(c in name for c in ' \r\n\x00'):
            raise ValueError('Registo do serviço: nome inválido.')
        if name != domain and not name.endswith('.' + domain):
            name = f'{name}.{domain}'
        if not SPF_HOST.fullmatch(name):
            raise ValueError('Registo do serviço: nome inválido.')
        if kind == 'CNAME':
            value = value.rstrip('.').lower()
            if not SPF_HOST.fullmatch(value):
                raise ValueError('Registo do serviço: o valor de um CNAME é um nome de domínio.')
        elif not value or len(value) > 1000 or mailcore.CONTROL.search(value):
            raise ValueError('Registo do serviço: valor inválido.')
        if not any(r['type'] == kind and r['name'] == name and r['value'] == value for r in out):
            out.append({'type': kind, 'name': name, 'value': value})
    return out


def save_config(patch):
    """Valida e guarda as definições. `smtp_password`: ausente = manter, '' = apagar, texto = trocar. Devolve a configuração pública."""
    cfg = config()
    patch = dict(patch or {})
    new_password = patch.pop('smtp_password', None)
    for key in ('enabled', 'api_remote', 'transactional_override'):
        if key in patch:
            cfg[key] = bool(patch[key])
    if 'transport' in patch:
        if patch['transport'] not in ('relay', 'direct'):
            raise ValueError('Transporte inválido (relay ou direct).')
        cfg['transport'] = patch['transport']
    if 'relay' in patch:
        r, new = cfg['relay'], patch['relay']
        host = str(new.get('host', r['host'])).strip()
        if host and not HOST.fullmatch(host):
            raise ValueError('Servidor SMTP inválido.')
        security = new.get('security', r['security'])
        if security not in ('starttls', 'tls', 'none'):
            raise ValueError('Segurança SMTP inválida (starttls, tls ou none).')
        if security == 'none' and host and not mailcore.is_loopback(host):
            raise ValueError('Sem TLS só é permitido para esta própria máquina (testes). Usa 587 com STARTTLS ou 465 com TLS.')
        user = str(new.get('user', r['user'])).strip()
        if len(user) > 255 or any(c in user for c in '\r\n\x00'):
            raise ValueError('Utilizador SMTP inválido.')
        include = str(new.get('spf_include', r['spf_include'])).strip().lower()
        if include and not SPF_HOST.fullmatch(include):
            raise ValueError('O «include» SPF tem de ser um nome de domínio (por exemplo spf.brevo.com).')
        helo = str(new.get('helo', r['helo'])).strip()
        if helo and not HOST.fullmatch(helo):
            raise ValueError('Nome HELO inválido.')
        cfg['relay'] = {'host': host, 'port': _int(new.get('port', r['port']), 'Porta', 1, 65535), 'security': security, 'user': user, 'helo': helo, 'spf_include': include,
                        'spf_optional': bool(new.get('spf_optional', r.get('spf_optional', False)))}
    if 'preset' in patch:
        if patch['preset'] and patch['preset'] not in PRESET_IDS:
            raise ValueError('Serviço de envio desconhecido.')
        cfg['preset'] = patch['preset'] or ''
    if 'direct' in patch:
        d, new = cfg['direct'], patch['direct']
        ip = str(new.get('ip', d['ip'])).strip()
        if ip:
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                raise ValueError('IP público inválido.')
        helo = str(new.get('helo', d['helo'])).strip()
        if helo and not HOST.fullmatch(helo):
            raise ValueError('Nome HELO inválido.')
        cfg['direct'] = {'ip': ip, 'helo': helo, 'require_tls': bool(new.get('require_tls', d['require_tls']))}
    if 'identities' in patch or 'default_from' in patch:
        identities = patch.get('identities', cfg['identities'])
        if not isinstance(identities, list):
            raise ValueError('Identidades inválidas.')
        clean = []
        for item in identities[:20]:
            try:
                address = mailcore.normalize_address(item.get('address') if isinstance(item, dict) else item, 'address')
                name = mailcore.clean_text((item.get('name') if isinstance(item, dict) else '') or '', 'name', 80, False)
            except MailError as exc:
                raise ValueError(exc.message)
            if address not in [c['address'] for c in clean]:
                clean.append({'address': address, 'name': name})
        default = mailcore.normalize_address(patch.get('default_from', cfg['default_from']), 'default_from') if patch.get('default_from', cfg['default_from']) else ''
        if not clean or not default:
            raise ValueError('Indica pelo menos um remetente.')
        if default not in [c['address'] for c in clean]:
            clean.insert(0, {'address': default, 'name': ''})
        cfg['identities'], cfg['default_from'] = clean, default
    if 'provider_records' in patch:                       # depois do remetente: os nomes são relativos ao domínio dele
        cfg['provider_records'] = clean_provider_records(patch['provider_records'], sending_domain(cfg))
    if 'envelope_from' in patch:
        value = str(patch['envelope_from'] or '').strip()
        cfg['envelope_from'] = mailcore.normalize_address(value, 'envelope_from') if value else ''
    if 'dkim' in patch:
        selector = str(patch['dkim'].get('selector', cfg['dkim']['selector'])).strip().lower()
        if not SELECTOR.fullmatch(selector):
            raise ValueError('Seletor DKIM inválido (letras minúsculas, números e hífenes).')
        cfg['dkim'] = {**cfg['dkim'], 'selector': selector, 'enabled': bool(patch['dkim'].get('enabled', cfg['dkim']['enabled']))}
    for key, label, low, high in (('retention_days', 'Dias de conservação do conteúdo', 1, 90), ('log_days', 'Dias de conservação do registo', 7, 730),
                                  ('max_size_kb', 'Tamanho máximo (KB)', 16, 10240), ('rate_global_per_min', 'Limite global por minuto', 1, 6000),
                                  ('daily_limit', 'Limite diário', 1, 100000), ('max_attempts', 'Máximo de tentativas', 1, 20)):
        if key in patch:
            cfg[key] = _int(patch[key], label, low, high)
    if cfg['enabled'] and not configured(cfg):
        raise ValueError('Antes de ligar, indica o servidor SMTP de reencaminhamento (ou escolhe a entrega direta).')
    store.set_setting('mail:config', cfg)
    if new_password is not None:
        store.set_setting('mail:smtp_password', str(new_password))
    store.audit('mail.config', f"transporte={cfg['transport']} ligado={cfg['enabled']}")
    return public_config()


# ---------------------------------------------------------------- DKIM
def dkim_private():
    return store.setting('mail:dkim_private', '') or ''


def dkim_info(cfg=None):
    cfg = cfg or config()
    pem = dkim_private()
    public = mailcore.public_from_private(pem) if pem else ''
    domain = sending_domain(cfg)
    selector = cfg['dkim']['selector']
    return {'present': bool(pem), 'selector': selector, 'enabled': cfg['dkim']['enabled'], 'public': public, 'created': cfg['dkim'].get('created', 0), 'record_name': f'{selector}._domainkey.{domain}',
            'record_value': mailcore.dkim_txt(public) if public else ''}


def dkim_generate(selector=None, bits=2048):
    cfg = config()
    if selector:
        selector = selector.strip().lower()
        if not SELECTOR.fullmatch(selector):
            raise ValueError('Seletor DKIM inválido.')
        cfg['dkim']['selector'] = selector
    pem, _ = mailcore.generate_dkim_key(bits)
    store.set_setting('mail:dkim_private', pem)
    cfg['dkim']['created'] = time.time()
    store.set_setting('mail:config', cfg)
    store.audit('mail.dkim.generated', f"seletor={cfg['dkim']['selector']}")
    return dkim_info(cfg)


# ---------------------------------------------------------------- chaves dos sites
def create_key(name, from_addresses=(), rate_per_min=30, ips=(), manage_suppressions=False):
    cfg = config()
    name = mailcore.clean_text(name, 'name', 60) if name else ''
    if not name:
        raise ValueError('Dá um nome à chave (por exemplo, o site que a vai usar).')
    allowed = []
    known = [i['address'] for i in cfg['identities']]
    for item in from_addresses or []:
        address = mailcore.normalize_address(item, 'from')
        if address not in known:
            raise ValueError(f'{address} não é uma identidade de remetente configurada.')
        allowed.append(address)
    networks = []
    for item in ips or []:
        try:
            networks.append(str(ipaddress.ip_network(str(item).strip(), strict=False)))
        except ValueError:
            raise ValueError(f'Endereço ou rede inválida: {str(item)[:60]}')
    rate = _int(rate_per_min, 'Limite por minuto', 1, 1000)
    secret = mailcore.new_key_secret()
    key_id = 'mk_' + uuid.uuid4().hex[:12]
    execute('INSERT INTO mail_keys(id,name,prefix,hash,from_addrs,rate,ips,manage,created,used) VALUES (?,?,?,?,?,?,?,?,?,0)',
            (key_id, name, secret[:13] + '…', hashlib.sha256(secret.encode()).hexdigest(), json.dumps(allowed), rate, json.dumps(networks), int(bool(manage_suppressions)), time.time()))
    store.audit('mail.key.created', f'{name} ({key_id})')
    return key_view(query('SELECT * FROM mail_keys WHERE id=?', (key_id,))[0]), secret


def key_view(row):
    return {'id': row['id'], 'name': row['name'], 'prefix': row['prefix'], 'from_addresses': json.loads(row['from_addrs'] or '[]'), 'rate_per_min': row['rate'],
            'ips': json.loads(row['ips'] or '[]'), 'manage_suppressions': bool(row['manage']), 'created': row['created'], 'revoked': row['revoked'],
            'last_used': row['last_used'], 'used': row['used'] or 0}


def list_keys():
    return [key_view(r) for r in query('SELECT * FROM mail_keys ORDER BY created DESC')]


def update_key(key_id, patch):
    rows = query('SELECT * FROM mail_keys WHERE id=?', (key_id,))
    if not rows:
        raise ValueError('Chave não encontrada.')
    row = key_view(rows[0])
    known = [i['address'] for i in config()['identities']]
    allowed = [mailcore.normalize_address(a, 'from') for a in patch.get('from_addresses', row['from_addresses'])]
    for address in allowed:
        if address not in known:
            raise ValueError(f'{address} não é uma identidade de remetente configurada.')
    networks = []
    for item in patch.get('ips', row['ips']):
        try:
            networks.append(str(ipaddress.ip_network(str(item).strip(), strict=False)))
        except ValueError:
            raise ValueError(f'Endereço ou rede inválida: {str(item)[:60]}')
    execute('UPDATE mail_keys SET name=?, from_addrs=?, rate=?, ips=?, manage=? WHERE id=?',
            (mailcore.clean_text(patch.get('name', row['name']), 'name', 60), json.dumps(allowed), _int(patch.get('rate_per_min', row['rate_per_min']), 'Limite por minuto', 1, 1000),
             json.dumps(networks), int(bool(patch.get('manage_suppressions', row['manage_suppressions']))), key_id))
    store.audit('mail.key.updated', f"{row['name']} ({key_id})")
    return key_view(query('SELECT * FROM mail_keys WHERE id=?', (key_id,))[0])


def revoke_key(key_id):
    rows = query('SELECT * FROM mail_keys WHERE id=?', (key_id,))
    if not rows:
        raise ValueError('Chave não encontrada.')
    execute('UPDATE mail_keys SET revoked=? WHERE id=? AND revoked IS NULL', (time.time(), key_id))
    store.audit('mail.key.revoked', f"{rows[0]['name']} ({key_id})")


def delete_key(key_id):
    execute('DELETE FROM mail_keys WHERE id=?', (key_id,))
    store.audit('mail.key.deleted', key_id)


def _in_networks(ip, networks):
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(address in ipaddress.ip_network(n, strict=False) for n in networks)


def authenticate(token, ip):
    """A chave (dicionário) do cabeçalho `Authorization: Bearer`. Levanta MailError invalid_key / ip_not_allowed / rate_limited."""
    now = time.time()
    with _lock:
        recent = _failures[ip]
        while recent and now - recent[0] > 60:
            recent.popleft()
        if len(recent) >= 10:
            raise MailError('rate_limited', 'Demasiadas tentativas com uma chave inválida. Espera um minuto.', None, 429)
    row = None
    if token and len(token) < 200:
        rows = query('SELECT * FROM mail_keys WHERE hash=?', (hashlib.sha256(token.encode()).hexdigest(),))
        row = rows[0] if rows else None
    if not row or row['revoked']:
        with _lock:
            _failures[ip].append(now)
        raise MailError('invalid_key', 'Chave de API inválida ou revogada.', None, 401)
    key = key_view(row)
    if key['ips'] and not _in_networks(ip, key['ips']):
        raise MailError('ip_not_allowed', 'Esta chave não pode ser usada a partir deste endereço.', None, 403)
    if now - _touched.get(key['id'], 0) > 30:
        _touched[key['id']] = now
        execute('UPDATE mail_keys SET last_used=? WHERE id=?', (now, key['id']))
    return key


def remote_api_allowed():
    """A API pública aceita pedidos de fora desta máquina? (definição «Aceitar pedidos de outros servidores»)."""
    if time.time() - _remote['at'] > 2:
        try:
            _remote['value'] = bool((store.setting('mail:config', {}) or {}).get('api_remote'))
        except Exception:
            _remote['value'] = False
        _remote['at'] = time.time()
    return _remote['value']


# ---------------------------------------------------------------- supressões
def suppression_reason(address):
    rows = query('SELECT reason FROM mail_suppressions WHERE address=?', (address.lower(),))
    return rows[0]['reason'] if rows else None


def add_suppression(address, reason='manual', source='panel', note=''):
    address = mailcore.normalize_address(address, 'address').lower()
    if reason not in SUPPRESSION_REASONS:
        raise ValueError('Motivo inválido (hard_bounce, complaint ou manual).')
    execute('INSERT OR REPLACE INTO mail_suppressions VALUES (?,?,?,?,?)', (address, reason, source, mailcore.short_error(note, 200), time.time()))
    return address


def remove_suppression(address):
    address = mailcore.normalize_address(address, 'address').lower()
    rows = query('SELECT address FROM mail_suppressions WHERE address=?', (address,))
    execute('DELETE FROM mail_suppressions WHERE address=?', (address,))
    return bool(rows)


def list_suppressions(q='', limit=200, offset=0):
    like = f'%{q.strip().lower()}%'
    return query('SELECT address, reason, source, note, created FROM mail_suppressions WHERE address LIKE ? ORDER BY created DESC LIMIT ? OFFSET ?', (like, min(limit, 1000), offset))


# ---------------------------------------------------------------- envio (entrada)
def backoff(attempts, jitter=True):
    delay = BACKOFF[min(max(attempts, 1) - 1, len(BACKOFF) - 1)]
    return delay * (random.uniform(0.9, 1.1) if jitter else 1)


def _rate(bucket, limit, now):
    with _lock:
        window = _windows[bucket]
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= limit:
            raise MailError('rate_limited', 'Limite de mensagens por minuto atingido.', None, 429)
        return window


def _resolve_sender(cfg, key, requested):
    allowed = key['from_addresses'] or [cfg['default_from']]
    sender = requested or (cfg['default_from'] if cfg['default_from'] in allowed else allowed[0])
    identity = next((i for i in cfg['identities'] if i['address'] == sender), None)
    if sender not in allowed or not identity:
        raise MailError('from_not_allowed', 'Esta chave não pode enviar com esse remetente.', 'from', 403)
    return sender, identity['name']


def _insert(row):
    cols = ','.join(row)
    execute(f'INSERT INTO mail_messages({cols}) VALUES ({",".join("?" * len(row))})', tuple(row.values()))


def seal_payload(payload):
    return vault.seal(json.dumps(payload))


def open_payload(text):
    return json.loads(vault.unseal(text)) if text else None


def submit(key, body, now=None):
    """Valida e põe na fila. Devolve {'id', 'status', 'replay'?, 'suppressed'?}. Levanta MailError com código estável."""
    now = now or time.time()
    cfg = config()
    if not cfg['enabled']:
        raise MailError('mail_disabled', 'O envio de e-mail está desligado neste servidor.', None, 503)
    if not configured(cfg):
        raise MailError('transport_not_configured', 'O transporte de e-mail não está configurado.', None, 503)
    req = mailcore.normalize_request(body, cfg['max_size_kb'] * 1024)
    sender, name = _resolve_sender(cfg, key, req['from'])
    phash = hashlib.sha256(json.dumps({k: req[k] for k in ('to', 'subject', 'html', 'text', 'reply_to', 'category', 'headers', 'tags')} | {'from': sender}, sort_keys=True).encode()).hexdigest()
    if req['idempotency_key']:
        found = query('SELECT id, status, phash FROM mail_messages WHERE key_id=? AND idem=?', (key['id'], req['idempotency_key']))
        if found:
            if found[0]['phash'] != phash:
                raise MailError('idempotency_conflict', 'Esta idempotency_key já foi usada com outra mensagem.', 'idempotency_key', 409)
            return {'id': found[0]['id'], 'status': found[0]['status'], 'replay': True}
    keep, dropped = [], []
    for address in req['to']:
        reason = suppression_reason(address)
        override = cfg['transactional_override'] and req['category'] == 'transactional' and 'security' in req['tags'] and reason in OVERRIDABLE
        (dropped if reason and not override else keep).append(address)
    message_id = f"msg_{uuid.uuid4().hex[:24]}"
    base = {'id': message_id, 'key_id': key['id'], 'key_name': key['name'], 'idem': req['idempotency_key'], 'phash': phash, 'from_addr': sender,
            'rcpt': ', '.join(mailcore.mask(a) for a in req['to']), 'nrcpt': len(req['to']), 'subject': req['subject'], 'category': req['category'],
            'tags': json.dumps(req['tags']), 'size': req['size'], 'created': now, 'attempts': 0}
    if not keep:
        _insert({**base, 'status': 'suppressed', 'last_error': 'destinatário suprimido', 'next_attempt': None})
        error = MailError('recipient_suppressed', 'Todos os destinatários estão na lista de supressão.', 'to', 422)
        error.extra = {'id': message_id, 'status': 'suppressed'}
        raise error
    _rate(f"key:{key['id']}", key['rate_per_min'], now)
    window = _rate('global', cfg['rate_global_per_min'], now)
    if query('SELECT COUNT(*) n FROM mail_messages WHERE created>=? AND status!=?', (day_start(now), 'suppressed'))[0]['n'] >= cfg['daily_limit']:
        raise MailError('rate_limited', 'Limite diário de mensagens atingido (protege a reputação do domínio).', None, 429)
    payload = {'from': sender, 'from_name': name, 'to': keep, 'subject': req['subject'], 'html': req['html'], 'text': req['text'], 'reply_to': req['reply_to'],
               'headers': req['headers'], 'message_id': mailcore.make_message_id(mailcore.domain_of(sender)), 'date': mailcore.email.utils.formatdate(now), 'state': {}}
    _insert({**base, 'status': 'queued', 'next_attempt': now, 'last_error': '', 'payload': seal_payload(payload)})
    with _lock:
        _windows[f"key:{key['id']}"].append(now)
        window.append(now)
    kick()
    result = {'id': message_id, 'status': 'queued'}
    if dropped:
        result['suppressed'] = [mailcore.mask(a) for a in dropped]
    return result


def public_view(row):
    return {'id': row['id'], 'status': row['status'], 'attempts': row['attempts'] or 0, 'last_error': row['last_error'] or '', 'created_at': iso(row['created']), 'sent_at': iso(row['sent_at'])}


def message_for_key(message_id, key):
    rows = query('SELECT * FROM mail_messages WHERE id=? AND key_id=?', (message_id, key['id']))
    if not rows:
        raise MailError('message_not_found', 'Mensagem não encontrada.', None, 404)
    return public_view(rows[0])


# ---------------------------------------------------------------- entrega (trabalhador)
def render(payload, cfg):
    msg = mailcore.build_message(payload, payload['from'], payload.get('from_name', ''))
    raw = msg.as_bytes()
    pem = dkim_private()
    if cfg['dkim']['enabled'] and pem and mailcore.domain_of(payload['from']) == sending_domain(cfg):
        raw = mailcore.dkim_sign(raw, sending_domain(cfg), cfg['dkim']['selector'], pem)
    return raw


def _resolver(name, rtype):
    return mailcheck.resolve(name, rtype)


def deliver(cfg, recipients, env_from, raw, transcript=None):
    if cfg['transport'] == 'direct':
        return mailcore.send_direct(cfg, env_from, recipients, raw, _resolver, transcript)
    return mailcore.send_relay(cfg, password(), env_from, recipients, raw, transcript)


def attempt(message_id, transcript=None, now=None):
    """Uma tentativa de entrega. Atualiza a linha e devolve-a (ou None). Seguro de chamar várias vezes: só age em queued/sending."""
    now = now or time.time()
    rows = query('SELECT * FROM mail_messages WHERE id=?', (message_id,))
    if not rows or rows[0]['status'] not in ('queued', 'sending'):
        return rows[0] if rows else None
    row = rows[0]
    execute("UPDATE mail_messages SET status='sending', locked=? WHERE id=?", (now, message_id))
    cfg = config()
    try:
        payload = open_payload(row['payload'])
    except RuntimeError:
        payload = None
    if not payload:
        execute("UPDATE mail_messages SET status='failed', last_error=?, payload=NULL WHERE id=?", ('conteúdo já apagado (retenção)', message_id))
        return query('SELECT * FROM mail_messages WHERE id=?', (message_id,))[0]
    state = payload.setdefault('state', {})
    pending = [a for a in payload['to'] if state.get(a, {}).get('state') not in ('sent', 'permanent')]
    attempts = (row['attempts'] or 0) + 1
    error = ''
    try:
        raw = render(payload, cfg)
        results = deliver(cfg, pending, cfg['envelope_from'] or payload['from'], raw, transcript) if pending else {}
    except (Transient, MailError) as exc:
        results, error = None, mailcore.short_error(getattr(exc, 'message', None) or str(exc))
    except Exception as exc:                                  # um erro de código nunca deve matar a fila
        results, error = None, mailcore.short_error(f'erro interno: {exc.__class__.__name__}')
    for address in pending:
        if results is None:
            state[address] = {'state': 'transient', 'code': 0, 'text': error}
            continue
        outcome, code, text = results.get(address, ('transient', 0, 'sem resposta do servidor'))
        state[address] = {'state': outcome, 'code': code, 'text': mailcore.short_error(text)}
        if outcome == 'permanent' and mailcore.bad_mailbox(code, text):
            add_suppression(address, 'hard_bounce', 'smtp', f'{code} {text}')
            state[address]['bad_mailbox'] = True
    states = [state[a]['state'] for a in payload['to']]
    sent = [a for a in payload['to'] if state[a]['state'] == 'sent']
    last = next((state[a]['text'] for a in reversed(payload['to']) if state[a]['state'] in ('transient', 'permanent')), '')
    update = {'attempts': attempts, 'payload': seal_payload(payload), 'locked': None}
    if 'transient' in states:
        if attempts >= cfg['max_attempts']:
            update.update(status='failed', last_error=mailcore.short_error('tentativas esgotadas: ' + last), next_attempt=None)
        else:
            update.update(status='queued', last_error=mailcore.short_error(last), next_attempt=now + backoff(attempts))
    elif sent:
        update.update(status='sent', sent_at=time.time(), last_error=mailcore.short_error(f'{len(states) - len(sent)} destinatário(s) recusado(s): {last}') if last else '', next_attempt=None)
    else:
        bounced = any(state[a].get('bad_mailbox') or str(state[a]['code']).startswith('5') for a in payload['to'])
        update.update(status='bounced' if bounced else 'failed', last_error=mailcore.short_error(last), next_attempt=None)
    execute(f"UPDATE mail_messages SET {', '.join(k + '=?' for k in update)} WHERE id=?", (*update.values(), message_id))
    return query('SELECT * FROM mail_messages WHERE id=?', (message_id,))[0]


def claim_due(limit=4, now=None):
    now = now or time.time()
    cfg = config()
    if not cfg['enabled'] or not configured(cfg):
        return []
    ensure_schema()
    claimed = []
    with store.connect() as db:
        for r in db.execute("SELECT id FROM mail_messages WHERE status='queued' AND next_attempt<=? ORDER BY next_attempt LIMIT ?", (now, limit)).fetchall():
            if db.execute("UPDATE mail_messages SET status='sending', locked=? WHERE id=? AND status='queued'", (now, r['id'])).rowcount:
                claimed.append(r['id'])
    return claimed


def process_due(limit=20, now=None):
    """Entrega, em série, o que já pode ser entregue. Usado pelos testes; o painel usa `loop`."""
    done = 0
    for message_id in claim_due(limit, now):
        attempt(message_id, now=now)
        done += 1
    return done


def reset_stale(now=None):
    now = now or time.time()
    execute("UPDATE mail_messages SET status='queued' WHERE status='sending' AND locked<?", (now - 600,))


def purge(now=None):
    """Apaga o conteúdo ao fim de retention_days e o registo ao fim de log_days. Mensagens ainda na fila nessa altura falham."""
    now = now or time.time()
    cfg = config()
    cutoff = now - cfg['retention_days'] * 86400
    execute("UPDATE mail_messages SET status='failed', last_error='expirou antes de ser entregue', next_attempt=NULL WHERE status IN ('queued','sending') AND created<?", (cutoff,))
    execute('UPDATE mail_messages SET payload=NULL WHERE payload IS NOT NULL AND created<?', (cutoff,))
    execute('DELETE FROM mail_messages WHERE created<?', (now - cfg['log_days'] * 86400,))


def kick():
    if _loop is not None and _wake is not None:
        try:
            _loop.call_soon_threadsafe(_wake.set)
        except RuntimeError:
            pass


async def loop():
    """O trabalhador: acorda quando chega uma mensagem ou de 5 em 5 segundos."""
    global _loop, _wake
    _loop, _wake = asyncio.get_running_loop(), asyncio.Event()
    await asyncio.to_thread(ensure_schema)
    last_purge = 0.0
    while True:
        try:
            if time.time() - last_purge > 3600:
                await asyncio.to_thread(purge)
                last_purge = time.time()
            await asyncio.to_thread(reset_stale)
            ids = await asyncio.to_thread(claim_due, 4)
            if ids:
                await asyncio.gather(*(asyncio.to_thread(attempt, i) for i in ids))
                continue
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        try:
            await asyncio.wait_for(_wake.wait(), timeout=5)
        except asyncio.TimeoutError:
            pass
        _wake.clear()


# ---------------------------------------------------------------- consulta para o painel
def retry(message_id):
    rows = query('SELECT * FROM mail_messages WHERE id=?', (message_id,))
    if not rows:
        raise ValueError('Mensagem não encontrada.')
    if rows[0]['status'] not in ('failed', 'bounced') or not rows[0]['payload']:
        raise ValueError('Só se repete uma mensagem falhada cujo conteúdo ainda não foi apagado.')
    payload = open_payload(rows[0]['payload'])
    payload['state'] = {a: s for a, s in payload.get('state', {}).items() if s.get('state') == 'sent'}
    execute("UPDATE mail_messages SET status='queued', attempts=0, next_attempt=?, payload=?, last_error='' WHERE id=?", (time.time(), seal_payload(payload), message_id))
    kick()


def cancel(message_id):
    execute("UPDATE mail_messages SET status='failed', last_error='cancelada no painel', next_attempt=NULL WHERE id=? AND status='queued'", (message_id,))


def panel_view(row):
    tags = json.loads(row['tags'] or '[]')
    return {'id': row['id'], 'status': row['status'], 'attempts': row['attempts'] or 0, 'last_error': row['last_error'] or '', 'created': row['created'], 'sent_at': row['sent_at'],
            'next_attempt': row['next_attempt'], 'from': row['from_addr'], 'to': row['rcpt'], 'subject': row['subject'], 'category': row['category'], 'tags': tags,
            'key': row['key_name'], 'size': row['size'], 'has_content': bool(row['payload'])}


def list_messages(q='', status='', category='', key_id='', limit=100, offset=0):
    where, args = [], []
    if q.strip():
        where.append('(subject LIKE ? OR rcpt LIKE ? OR id LIKE ? OR from_addr LIKE ? OR last_error LIKE ?)')
        args += [f'%{q.strip()}%'] * 5
    for column, value in (('status', status), ('category', category), ('key_id', key_id)):
        if value:
            where.append(f'{column}=?')
            args.append(value)
    clause = ' WHERE ' + ' AND '.join(where) if where else ''
    total = query(f'SELECT COUNT(*) n FROM mail_messages{clause}', tuple(args))[0]['n']
    rows = query(f'SELECT * FROM mail_messages{clause} ORDER BY created DESC LIMIT ? OFFSET ?', (*args, min(max(limit, 1), 500), max(offset, 0)))
    return {'total': total, 'messages': [panel_view(r) for r in rows]}


def counts(now=None):
    now = now or time.time()
    by_status = {r['status']: r['n'] for r in query('SELECT status, COUNT(*) n FROM mail_messages GROUP BY status')}
    today = day_start(now)
    sent14 = query("SELECT COUNT(*) n FROM mail_messages WHERE status='sent' AND sent_at>=?", (now - 14 * 86400,))[0]['n']
    first = query("SELECT MIN(sent_at) t FROM mail_messages WHERE status='sent'")[0]['t']
    series = {r['d']: r['n'] for r in query("SELECT strftime('%Y-%m-%d', sent_at, 'unixepoch', 'localtime') d, COUNT(*) n FROM mail_messages WHERE status='sent' AND sent_at>=? GROUP BY d", (today - 13 * 86400,))}
    days = [time.strftime('%Y-%m-%d', time.localtime(today - i * 86400 + 3600)) for i in range(13, -1, -1)]
    return {'by_status': by_status, 'queue_depth': by_status.get('queued', 0) + by_status.get('sending', 0),
            'sent_today': query("SELECT COUNT(*) n FROM mail_messages WHERE status='sent' AND sent_at>=?", (today,))[0]['n'],
            'failed_24h': query("SELECT COUNT(*) n FROM mail_messages WHERE status IN ('failed','bounced') AND created>=?", (now - 86400,))[0]['n'],
            'suppressed_total': query('SELECT COUNT(*) n FROM mail_suppressions')[0]['n'], 'sent_14d': sent14,
            'days_active': int((now - first) / 86400) if first else 0, 'series': [{'day': d, 'sent': series.get(d, 0)} for d in days]}


def health():
    cfg = config()
    return {'ok': bool(cfg['enabled'] and configured(cfg)), 'transport': cfg['transport'], 'queue_depth': counts()['queue_depth']}


def send_test(to, from_addr=None):
    """Envio imediato para o botão «Enviar teste»: devolve a linha e o resumo da conversa SMTP (sem credenciais nem corpo)."""
    cfg = config()
    if not configured(cfg):
        raise ValueError('Configura primeiro o servidor SMTP (ou a entrega direta).')
    try:
        req = mailcore.normalize_request({'to': [to], 'subject': 'Teste de envio do XDC Keel', 'category': 'transactional', 'tags': ['test'],
                                          'text': 'Este é um e-mail de teste enviado pelo XDC Keel.\nSe o estás a ler na caixa de entrada, o envio e a assinatura estão a funcionar.\n',
                                          'html': '<p>Este é um e-mail de teste enviado pelo <strong>XDC Keel</strong>.</p><p>Se o estás a ler na caixa de entrada, o envio e a assinatura estão a funcionar.</p>'}, 64 * 1024)
        sender = mailcore.normalize_address(from_addr, 'from') if from_addr else cfg['default_from']
        identity = next((i for i in cfg['identities'] if i['address'] == sender), None)
        if not identity:
            raise ValueError('Escolhe um remetente configurado.')
    except MailError as exc:
        raise ValueError(exc.message)
    if suppression_reason(req['to'][0]):
        raise ValueError('Este destinatário está na lista de supressão. Remove-o de lá para testar.')
    now = time.time()
    message_id = f'msg_{uuid.uuid4().hex[:24]}'
    payload = {'from': sender, 'from_name': identity['name'], 'to': req['to'], 'subject': req['subject'], 'html': req['html'], 'text': req['text'], 'reply_to': None, 'headers': {},
               'message_id': mailcore.make_message_id(mailcore.domain_of(sender)), 'date': mailcore.email.utils.formatdate(now), 'state': {}}
    _insert({'id': message_id, 'key_id': 'panel', 'key_name': 'Painel (teste)', 'idem': None, 'phash': '', 'from_addr': sender, 'rcpt': mailcore.mask(req['to'][0]), 'nrcpt': 1,
             'subject': req['subject'], 'category': 'transactional', 'tags': json.dumps(['test']), 'size': req['size'], 'status': 'queued', 'attempts': 0, 'next_attempt': now,
             'last_error': '', 'created': now, 'payload': seal_payload(payload)})
    transcript = mailcore.Transcript()
    row = attempt(message_id, transcript)
    return {'message': panel_view(row), 'transcript': transcript.lines}
