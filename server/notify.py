# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:901d5b42d30a5011 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Webhooks: vários destinos (Discord, Slack, Microsoft Teams, ntfy, Gotify, genérico assinado), cada um com os acontecimentos que quer
receber: publicações, sites em baixo, atualizações, erros, cópias de segurança e segurança.

Um acontecimento é um dicionário simples (`event()`); cada serviço tem uma função que o transforma na mensagem mais rica que sabe mostrar.
No Discord é o formato novo («Components V2»), que os webhooks normais de um canal aceitam com `with_components=true`, sem criar uma
aplicação. Se o Discord recusar o formato, a mesma mensagem segue como embed clássico.

Nada é enviado dentro da operação que o provocou: fica numa fila em disco (`notify_outbox`) e uma linha de execução própria entrega-a, com
novas tentativas. Assim uma publicação não espera pelo Discord e o aviso «painel atualizado» sobrevive ao reinício do próprio painel. O
endereço de cada webhook leva a chave no próprio URL: fica cifrado em repouso e nunca volta ao navegador nem aparece em erros."""
import hashlib
import hmac
import json
import re
import secrets
import socket
import threading
import time
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import store

router = APIRouter(prefix='/api')
KINDS = {'discord': 'Discord', 'slack': 'Slack', 'teams': 'Microsoft Teams', 'ntfy': 'ntfy', 'gotify': 'Gotify', 'generic': 'Webhook'}
# (acontecimento, grupo, nome, explicação)
EVENTS = (
    ('deploy.success', 'Publicações', 'Publicação concluída', 'Um projeto ficou no ar, com o commit, quem pediu e quanto demorou.'),
    ('deploy.failed', 'Publicações', 'Publicação falhada', 'O erro e o que fazer a seguir.'),
    ('deploy.rollback', 'Publicações', 'Voltou à versão anterior', 'Alguém repôs uma versão antiga.'),
    ('project.update', 'Publicações', 'Commits por publicar', 'Há commits novos num projeto sem publicação automática.'),
    ('uptime.down', 'Sites', 'Site em baixo', 'Um monitor deixou de receber resposta.'),
    ('uptime.up', 'Sites', 'Site recuperado', 'O site voltou, com o tempo que esteve em baixo.'),
    ('site.state', 'Sites', 'Site desligado ou ligado', 'Alguém pôs um site offline ou voltou a ligá-lo.'),
    ('update.available', 'Atualizações', 'Atualização do painel disponível', 'Há uma versão nova do painel para instalar.'),
    ('update.installed', 'Atualizações', 'Painel atualizado', 'A versão nova ficou instalada.'),
    ('update.failed', 'Atualizações', 'Atualização falhada', 'O painel ficou na versão que tinha.'),
    ('job.failed', 'Servidor', 'Operação com erro', 'Qualquer outra operação do painel que falhe.'),
    ('server', 'Servidor', 'Saúde do servidor', 'Processador, memória, disco, serviços parados, rede e reinícios.'),
    ('cert', 'Servidor', 'Certificados a expirar', 'Um certificado perto do fim.'),
    ('backup', 'Servidor', 'Cópias de segurança', 'Cópias falhadas, em atraso ou que não se restauram.'),
    ('security', 'Segurança', 'Tentativas de entrada', 'Várias palavras-passe erradas ou acessos bloqueados.'),
)
EVENT_IDS = tuple(e[0] for e in EVENTS)
# de que acontecimento é cada notificação do painel (`features.notifications`); o que não está aqui não sai por webhook
FROM_NOTICE = {'panel-update': 'update.available', 'project-update': 'project.update', 'metrics': 'server', 'disk': 'server', 'service': 'server',
               'reboot': 'server', 'heartbeat': 'server', 'cert': 'cert', 'vigil-access': 'security', 'login-failed': 'security',
               'backup': 'backup', 'backup-key': 'backup', 'restore-test': 'backup'}
COLORS = {'success': 0x3FA66B, 'info': 0xC9A45C, 'update': 0xC9A45C, 'warning': 0xE0932F, 'danger': 0xD64545}
LEVEL_NAME = {'success': 'Concluído', 'info': 'Informação', 'update': 'Atualização', 'warning': 'Aviso', 'danger': 'Crítico'}
MAX_HOOKS = 12
KEEP = 300
MAX_ATTEMPTS = 8
_ready = threading.Event()
_lock = threading.Lock()
_write = threading.RLock()
_pumping = threading.Lock()
_wake = threading.Event()
_stop = threading.Event()


class SendError(ValueError):
    """`final`: não vale a pena repetir. `retry_after`: segundos que o serviço pediu para esperar."""
    def __init__(self, message, final=False, retry_after=0, status=0, code=0):
        super().__init__(message)
        self.final, self.retry_after, self.status, self.code = final, retry_after, status, code


# ---------------------------------------------------------------- acontecimentos
SECRETS = ((re.compile(r'(https?://)[^\s/@:]+:[^\s/@]+@'), r'\1***@'),
           (re.compile(r'https?://[^\s"\']*(?:/api/webhooks/|hooks\.slack\.com/)[^\s"\']+'), '***'),
           (re.compile(r'\b(?:gh[pousr]_|github_pat_|sk-|xox[abprs]-)[A-Za-z0-9_-]{8,}'), '***'),
           (re.compile(r'(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{8,}'), r'\1***'),
           (re.compile(r'(?i)((?:password|passwd|pwd|secret|token|api_?key|private_?key)[\w-]{0,40}["\']?\s{0,3}[=:]\s{0,3})["\']?[^\s"\',;&]+'), r'\1***'))


def clean(text):
    """Um erro de compilação pode trazer uma palavra-passe no meio: nunca sai do servidor."""
    text = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', str(text or '')[-20000:])
    for pattern, repl in SECRETS:
        text = pattern.sub(repl, text)
    return text.strip()


def clip(text, size):
    text = str(text or '')
    return text if len(text) <= size else text[:size - 1].rstrip() + '…'


def event(kind, title, summary='', level='info', project='', fields=(), items=(), links=(), error='', action=''):
    """fields: [(nome, valor, endereço opcional)]; items: [(título, detalhe, nível)]; links: [(texto, endereço)]."""
    return {'event': kind, 'title': clip(clean(title), 180), 'summary': clip(clean(summary), 900), 'level': level if level in COLORS else 'info', 'project': project,
            'fields': [[clip(f[0], 40), clip(clean(f[1]), 240), f[2] if len(f) > 2 and web_link(f[2]) else ''] for f in fields if f[1]][:8],
            'items': [[clip(clean(i[0]), 160), clip(clean(i[1]), 260), i[2]] for i in items][:10],
            'links': [[clip(label, 60), url] for label, url in links if web_link(url)][:4],
            'error': clean(error)[-900:], 'action': clip(clean(action), 300),
            'host': socket.gethostname(), 'time': int(time.time())}


def web_link(url):
    parts = urlsplit(url or '')
    return parts.scheme in ('http', 'https') and bool(parts.hostname) and not parts.username and len(url) <= 500


def as_text(e):
    """A mesma mensagem em texto simples: (assunto, corpo)."""
    lines = [e['summary']] if e['summary'] else []
    lines += [f'{title}\n{detail}'.strip() for title, detail, _ in e['items']]
    if e['fields']:
        lines.append('\n'.join(f'{name}: {value}' for name, value, _ in e['fields']))
    if e['error']:
        lines.append(e['error'])
    if e['action']:
        lines.append('O que fazer: ' + e['action'])
    if e['links']:
        lines.append('\n'.join(f'{label}: {url}' for label, url in e['links']))
    return e['title'], '\n\n'.join(lines)


# ---------------------------------------------------------------- Discord
def md(text):
    """O texto vem de commits e de erros: aparece tal como é, sem formatação, menções nem ligações escondidas."""
    text = re.sub(r'(https?://[^\s<>()\[\]]+)|([\\*_~`|>#\[\]()<@])', lambda m: m[1] or '\\' + m[2], str(text or '').replace('\r', ''))
    return re.sub(r'(?m)^(\s*)([-+] )', r'\1\\\2', text)


def code_block(text):
    return '```\n' + text.replace('```', "'''") + '\n```'


def discord_v2(e, buttons=True):
    text = lambda content: {'type': 10, 'content': content}
    line = {'type': 14, 'divider': True, 'spacing': 1}
    head = f"## {md(e['title'])}"
    if e['summary']:
        head += '\n' + md(e['summary'])
    body = [text(head)]
    if e['items']:
        body += [line, text('\n'.join(f'**{md(title)}**' + (f'\n{md(detail)}' if detail else '') for title, detail, _ in e['items'])[:2000])]
    if e['fields']:
        body += [line, text('\n'.join(f'**{md(name)}**  ' + (f'[{md(value)}]({url})' if url else md(value)) for name, value, url in e['fields'])[:1600])]
    if e['error']:
        body.append(text(code_block(clip(e['error'], 700))))
    if e['action']:
        body.append(text(f"**O que fazer**  {md(e['action'])}"))
    if e['links'] and buttons:
        body.append({'type': 1, 'components': [{'type': 2, 'style': 5, 'label': label, 'url': url} for label, url in e['links']]})
    elif e['links']:
        body.append(text('  ·  '.join(f'[{md(label)}]({url})' for label, url in e['links'])))
    body += [line, text(f"-# {LEVEL_NAME[e['level']]}  ·  {md(e['host'])}  ·  <t:{e['time']}:f>")]
    room = 3900                                             # o Discord conta 4000 caracteres no total da mensagem
    for part in body:
        if part['type'] == 10:
            part['content'] = clip(part['content'], max(room, 1))
            room -= len(part['content'])
    return {'flags': 32768, 'allowed_mentions': {'parse': []}, 'components': [{'type': 17, 'accent_color': COLORS[e['level']], 'components': body}]}


def discord_embed(e):
    """O formato clássico, para quando o novo é recusado."""
    parts = [md(e['summary'])] if e['summary'] else []
    parts += [f'**{md(title)}**\n{md(detail)}' for title, detail, _ in e['items']]
    if e['error']:
        parts.append(code_block(clip(e['error'], 700)))
    if e['action']:
        parts.append(f"**O que fazer**  {md(e['action'])}")
    if e['links']:
        parts.append('  ·  '.join(f'[{md(label)}]({url})' for label, url in e['links']))
    return {'allowed_mentions': {'parse': []}, 'embeds': [{
        'title': clip(md(e['title']), 256), 'description': clip('\n\n'.join(parts), 3500), 'color': COLORS[e['level']],
        'fields': [{'name': md(name), 'value': clip(f'[{md(value)}]({url})' if url else md(value), 1000), 'inline': len(value) < 30} for name, value, url in e['fields']],
        'footer': {'text': e['host']}, 'timestamp': datetime.fromtimestamp(e['time'], timezone.utc).isoformat()}]}


# ---------------------------------------------------------------- outros serviços
def slack(e):
    esc = lambda t: str(t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    section = lambda t: {'type': 'section', 'text': {'type': 'mrkdwn', 'text': clip(t, 2900)}}
    blocks = [{'type': 'header', 'text': {'type': 'plain_text', 'text': clip(e['title'], 150)}}]
    if e['summary']:
        blocks.append(section(esc(e['summary'])))
    if e['items']:
        blocks.append(section('\n'.join(f'*{esc(t)}*\n{esc(d)}' for t, d, _ in e['items'])))
    if e['fields']:
        blocks.append({'type': 'section', 'fields': [{'type': 'mrkdwn', 'text': f'*{esc(n)}*\n' + (f'<{u}|{esc(v)}>' if u else esc(v))} for n, v, u in e['fields']]})
    if e['error']:
        blocks.append(section(code_block(esc(clip(e['error'], 700)))))
    if e['action']:
        blocks.append(section('*O que fazer*  ' + esc(e['action'])))
    if e['links']:
        blocks.append({'type': 'actions', 'elements': [{'type': 'button', 'text': {'type': 'plain_text', 'text': label}, 'url': url} for label, url in e['links']]})
    blocks.append({'type': 'context', 'elements': [{'type': 'mrkdwn', 'text': f"{LEVEL_NAME[e['level']]}  ·  {esc(e['host'])}"}]})
    return {'text': esc(e['title']), 'attachments': [{'color': f"#{COLORS[e['level']]:06x}", 'blocks': blocks}]}


def teams(e):
    """Cartão adaptável: é o que o «Fluxos de trabalho» do Teams sabe publicar (os conectores antigos, que liam `text`, acabaram)."""
    plain = lambda t: re.sub(r'([\\*_\[\]`#])', r'\\\1', str(t))
    tone = {'success': 'good', 'warning': 'warning', 'danger': 'attention'}.get(e['level'], 'accent')
    block = lambda t, **extra: {'type': 'TextBlock', 'text': t, 'wrap': True, **extra}
    body = [block(LEVEL_NAME[e['level']], color=tone, weight='bolder', size='small'), block(plain(e['title']), weight='bolder', size='large', spacing='none')]
    if e['summary']:
        body.append(block(plain(e['summary'])))
    for title, detail, _ in e['items']:
        body += [block(plain(title), weight='bolder'), block(plain(detail), spacing='none', isSubtle=True)]
    if e['fields']:
        body.append({'type': 'FactSet', 'facts': [{'title': plain(n), 'value': f'[{plain(v)}]({u})' if u else plain(v)} for n, v, u in e['fields']]})
    if e['error']:
        body.append(block(plain(clip(e['error'], 700)), fontType='monospace'))
    if e['action']:
        body.append(block('**O que fazer**  ' + plain(e['action'])))
    body.append(block(plain(e['host']), size='small', isSubtle=True))
    card = {'$schema': 'http://adaptivecards.io/schemas/adaptive-card.json', 'type': 'AdaptiveCard', 'version': '1.4', 'msteams': {'width': 'Full'}, 'body': body,
            'actions': [{'type': 'Action.OpenUrl', 'title': label, 'url': url} for label, url in e['links']]}
    return {'type': 'message', 'attachments': [{'contentType': 'application/vnd.microsoft.card.adaptive', 'content': card}]}


def signature(secret, data):
    return 'sha256=' + hmac.new(secret.encode(), data, hashlib.sha256).hexdigest()


def with_query(url, **values):
    parts = urlsplit(url)
    return urlunsplit(parts._replace(query=urlencode({**dict(parse_qsl(parts.query)), **values})))


def agent():
    from . import app
    # o Discord exige este formato e bloqueia pedidos com o nome de uma biblioteca
    return f'DiscordBot (https://github.com/X-Delta-Core/xdc-keel.server, {app.VERSION})'


def request_for(kind, url, e, secret='', name='', style='v2'):
    """(endereço, cabeçalhos, corpo em bytes) para cada serviço. Puro: testável sem rede."""
    headers = {'Content-Type': 'application/json'}
    title, body = as_text(e)
    if kind == 'discord':
        payload = discord_embed(e) if style == 'embed' else discord_v2(e, buttons=style == 'v2')
        if name and not re.search('discord|clyde', name, re.I):           # nomes que o Discord recusa
            payload['username'] = name[:80]
        url = with_query(url, wait='true', **({} if style == 'embed' else {'with_components': 'true'}))
    elif kind == 'slack':
        payload = slack(e)
    elif kind == 'teams':
        payload = teams(e)
    elif kind == 'ntfy':
        # em JSON e não em cabeçalhos: um título com acentos não cabe num cabeçalho HTTP
        parts = urlsplit(url)
        base, _, topic = parts.path.rstrip('/').rpartition('/')
        url = urlunsplit(parts._replace(path=base + '/'))
        payload = {'topic': topic, 'title': title, 'message': body[:3500] or title, 'priority': {'danger': 5, 'warning': 4}.get(e['level'], 3),
                   'tags': [{'success': 'white_check_mark', 'danger': 'rotating_light', 'warning': 'warning'}.get(e['level'], 'information_source')],
                   'actions': [{'action': 'view', 'label': label, 'url': link} for label, link in e['links'][:3]]}
        if secret:
            headers['Authorization'] = f'Bearer {secret}'
    elif kind == 'gotify':
        payload = {'title': title, 'message': body[:8000] or title, 'priority': {'danger': 8, 'warning': 5}.get(e['level'], 3)}
        if e['links']:
            payload['extras'] = {'client::notification': {'click': {'url': e['links'][0][1]}}}
        url = url.rstrip('/') + ('' if url.rstrip('/').endswith('/message') else '/message')
        headers['X-Gotify-Key'] = secret
    else:
        payload = {'event': e['event'], 'subject': title, 'body': body, 'level': e['level'], 'time': e['time'], 'source': name, 'host': e['host'], 'project': e['project'],
                   'summary': e['summary'], 'fields': [{'name': n, 'value': v, 'url': u or None} for n, v, u in e['fields']],
                   'items': [{'title': t, 'detail': d, 'level': lv} for t, d, lv in e['items']], 'links': [{'label': label, 'url': link} for label, link in e['links']],
                   'error': e['error'] or None}
    data = json.dumps(payload, ensure_ascii=False).encode()
    if kind == 'generic':
        headers['X-XDC-Event'] = e['event']
        if secret:       # quem recebe confirma que veio deste painel: HMAC-SHA256 do corpo com o segredo partilhado
            headers['X-XDC-Signature'] = signature(secret, data)
    return url, headers, data


# ---------------------------------------------------------------- envio
DISCORD_URL = re.compile(r'^/api(?:/v\d+)?/webhooks/\d+/[\w-]+/?$')


def check_url(url, kind='generic'):
    """Só http(s) (ntfy e Gotify próprios podem estar na rede local em HTTP). Nada de credenciais no endereço."""
    parts = urlsplit((url or '').strip())
    if parts.scheme not in ('https', 'http') or not parts.hostname or parts.username or parts.password:
        raise ValueError('Indica um endereço https:// válido para o webhook.')
    if kind == 'discord':
        host = parts.hostname.lower()
        if host not in ('discord.com', 'discordapp.com', 'ptb.discord.com', 'canary.discord.com') or not DISCORD_URL.match(parts.path):
            raise ValueError('Este não é o endereço de um webhook do Discord. Copia-o em Definições do canal → Integrações → Webhooks → Copiar URL; começa por https://discord.com/api/webhooks/.')
        if parts.scheme != 'https':
            raise ValueError('O endereço do Discord tem de começar por https://.')
    if kind == 'ntfy' and not parts.path.strip('/'):
        raise ValueError('Falta o tópico no endereço do ntfy (por exemplo https://ntfy.sh/o-meu-servidor).')
    return (url or '').strip()


def explain_status(kind, r):
    """Resposta de erro → SendError com o que a pessoa pode fazer."""
    name, code, detail, wait = KINDS.get(kind, 'webhook'), 0, '', 0
    try:
        data = r.json()
        code, detail, wait = data.get('code') or 0, str(data.get('message') or ''), float(data.get('retry_after') or 0)
    except (ValueError, AttributeError, TypeError):
        pass
    if r.status_code == 429:
        try:
            wait = wait or float(r.headers.get('retry-after') or 0)
        except ValueError:
            pass
        return SendError(f'{name} pediu para esperar (demasiadas mensagens). O envio repete-se sozinho.', retry_after=max(1, min(wait or 5, 3600)), status=429)
    if kind == 'discord' and (r.status_code in (401, 404) or code in (10015, 50027)):
        return SendError('Este webhook já não existe no Discord. Cria outro no canal e cola aqui o endereço novo.', final=True, status=r.status_code, code=code)
    if kind == 'discord' and code in (220001, 220003):
        return SendError('O webhook é de um canal de fórum, que só aceita publicações novas. Cria-o num canal de texto.', final=True, status=r.status_code, code=code)
    if r.status_code in (401, 403):
        return SendError(f'{name} recusou o acesso (HTTP {r.status_code}). Confirma o token e o endereço.', final=True, status=r.status_code, code=code)
    if r.status_code in (404, 410):
        return SendError(f'{name} não encontrou este endereço (HTTP {r.status_code}). Confirma se o webhook ainda existe.', final=True, status=r.status_code, code=code)
    return SendError(f'{name} respondeu HTTP {r.status_code}' + (f': {clip(clean(detail), 160)}' if detail else '.'), final=400 <= r.status_code < 500 and r.status_code != 408,
                     status=r.status_code, code=code)


def post(kind, url, headers, data):
    try:
        r = httpx.post(url, content=data, headers={'User-Agent': agent(), **headers}, timeout=15, follow_redirects=False)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise SendError(f"Sem ligação a {KINDS.get(kind, 'webhook')}: {exc.__class__.__name__}") from exc
    if not r.is_success:
        raise explain_status(kind, r)


def deliver(hook, e):
    """Entrega já. No Discord tenta o formato novo, depois sem botões e por fim o embed clássico."""
    url, secret = secret_of(hook['id'], 'url'), secret_of(hook['id'], 'secret') or ''
    if not url:
        raise SendError('Este webhook não tem endereço.', final=True)
    from . import alerts
    name, kind = hook.get('sender') or alerts._brand(), hook['kind']
    check_url(url, kind)
    styles = ('v2', 'v2-plain', 'embed') if kind == 'discord' else ('v2',)
    for style in styles:
        try:
            return post(kind, *request_for(kind, url, e, secret, name, style))
        except SendError as exc:
            if exc.status != 400 or exc.code in (220001, 220003) or style == styles[-1]:
                raise


# ---------------------------------------------------------------- destinos guardados
def secret_of(hook_id, what):
    value = store.setting(f'alerts:hook:{hook_id}:{what}')
    if value is None and hook_id == 'principal' and store.setting('alerts:hooks') is None:
        value = store.setting('alerts:webhook_' + what)
    return value


def hooks():
    saved = store.setting('alerts:hooks')
    if saved is not None:
        return saved
    # até à 0.9.3 havia um só webhook, dentro de «alerts:config»: continua a valer até à primeira alteração
    if not store.setting('alerts:webhook_url'):
        return []
    old = (store.setting('alerts:config') or {}).get('webhook') or {}
    kind = old.get('kind') if old.get('kind') in KINDS else 'generic'
    return [{'id': 'principal', 'name': KINDS[kind], 'kind': kind, 'host': old.get('host', ''), 'enabled': bool(old.get('enabled')), 'events': list(EVENT_IDS), 'sender': ''}]


def save_hooks(items):
    with _write:
        if store.setting('alerts:hooks') is None:           # passa a chave do webhook antigo para o sítio novo
            for what in ('url', 'secret'):
                old = store.setting('alerts:webhook_' + what)
                if old:
                    store.set_setting(f'alerts:hook:principal:{what}', old)
                    store.set_setting('alerts:webhook_' + what, None)
        store.set_setting('alerts:hooks', items)


def hook_of(hook_id):
    found = next((h for h in hooks() if h['id'] == hook_id), None)
    if not found:
        raise HTTPException(404, 'Webhook não encontrado.')
    return found


def patch_hook(hook_id, **changes):
    with _write:
        save_hooks([{**h, **changes} if h['id'] == hook_id else h for h in hooks()])


def public_hooks():
    ensure()
    last = {r['hook']: r for r in store.query('SELECT hook, status, error, finished FROM notify_outbox WHERE id IN (SELECT MAX(id) FROM notify_outbox WHERE finished IS NOT NULL GROUP BY hook)')}
    out = []
    for h in hooks():
        r = last.get(h['id'])
        out.append({**{k: h.get(k) for k in ('id', 'name', 'kind', 'host', 'enabled', 'events', 'sender')}, 'secret_set': bool(secret_of(h['id'], 'secret')),
                    'last': {'ok': r['status'] == 'sent', 'error': r['error'] or '', 'time': r['finished']} if r else None})
    return out


# ---------------------------------------------------------------- fila de envio
def ensure():
    if _ready.is_set():
        return
    with _lock:
        if not _ready.is_set():
            with store.connect() as db:
                db.execute('''CREATE TABLE IF NOT EXISTS notify_outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, hook TEXT NOT NULL, label TEXT, event TEXT, title TEXT, level TEXT,
                    payload TEXT, status TEXT NOT NULL, attempts INTEGER DEFAULT 0, created REAL NOT NULL, next REAL, finished REAL, error TEXT)''')
                db.execute('CREATE INDEX IF NOT EXISTS notify_outbox_next ON notify_outbox(status, next)')
            _ready.set()


def record(channel, label, title, level, error=None):
    """Um envio feito fora da fila (email, Telegram, teste) também aparece em «Últimos envios»."""
    ensure()
    now = time.time()
    store.execute('INSERT INTO notify_outbox(hook, label, event, title, level, status, attempts, created, finished, error) VALUES (?,?,?,?,?,?,1,?,?,?)',
                  (channel, label, '', title[:200], level, 'failed' if error else 'sent', now, now, (error or '')[:300]))
    prune()


def prune():
    store.execute("DELETE FROM notify_outbox WHERE status IN ('sent','failed') AND id NOT IN (SELECT id FROM notify_outbox ORDER BY id DESC LIMIT ?)", (KEEP,))


def targets(kind):
    """Webhooks ligados que querem este acontecimento; nenhum com os alertas desligados ou numa janela de manutenção."""
    from . import alerts
    if not (store.setting('alerts:config') or {}).get('enabled') or alerts.maintenance():
        return []
    return [h for h in hooks() if h['enabled'] and kind in h['events']]


def queue(hook, e):
    ensure()
    now = time.time()
    store.execute('INSERT INTO notify_outbox(hook, label, event, title, level, payload, status, created, next) VALUES (?,?,?,?,?,?,?,?,?)',
                  (hook['id'], hook['name'], e['event'], e['title'], e['level'], json.dumps(e, ensure_ascii=False), 'queued', now, now))
    _wake.set()


def emit(e):
    """Põe na fila para cada webhook que o quer. Devolve quantos. Nunca levanta: um aviso não pode estragar a operação que o provocou."""
    try:
        chosen = targets(e['event'])
        for hook in chosen:
            queue(hook, e)
        return len(chosen)
    except Exception:
        import logging
        logging.exception('Falha a preparar um aviso (%s)', e.get('event'))
        return 0


def recently(kind, seconds, hook_id=None):
    ensure()
    sql, args = 'SELECT 1 FROM notify_outbox WHERE event=? AND created>?', [kind, time.time() - seconds]
    if hook_id:
        sql, args = sql + ' AND hook=?', [*args, hook_id]
    return bool(store.query(sql + ' LIMIT 1', args))


def pump(now=None):
    """Entrega o que está na fila e na hora. Uma falha passageira repete-se cada vez mais tarde; uma definitiva fica no registo."""
    ensure()
    with _pumping:
        known, waiting, sent = {h['id']: h for h in hooks()}, set(), 0
        for row in store.query("SELECT * FROM notify_outbox WHERE status='queued' AND next<=? ORDER BY id LIMIT 40", (now or time.time(),)):
            if row['hook'] in waiting:              # pediu para esperar: os seguintes deste destino esperam também, pela ordem
                continue
            hook, attempts = known.get(row['hook']), row['attempts'] + 1
            try:
                if not hook or not hook['enabled']:
                    raise SendError('O webhook foi desligado ou apagado antes do envio.', final=True)
                deliver(hook, json.loads(row['payload']))
                status, error, later = 'sent', '', None
                sent += 1
            except ValueError as exc:
                error = str(exc)[:300]
                if getattr(exc, 'final', True) or attempts >= MAX_ATTEMPTS:
                    status, later = 'failed', None
                else:
                    status, later = 'queued', time.time() + (exc.retry_after or min(3600, 15 * 2 ** attempts))
                    waiting.add(row['hook'])
            store.execute('UPDATE notify_outbox SET status=?, attempts=?, error=?, next=?, finished=?, payload=CASE WHEN ?=\'queued\' THEN payload END WHERE id=?',
                          (status, attempts, error, later, None if status == 'queued' else time.time(), status, row['id']))
            if later:
                store.execute("UPDATE notify_outbox SET next=MAX(next, ?) WHERE hook=? AND status='queued'", (later, row['hook']))
        prune()
        return sent


def _loop():
    while not _stop.is_set():
        try:
            pump()
        except Exception:
            import logging
            logging.exception('Falha a entregar avisos')
        _wake.wait(10)
        _wake.clear()


def start():
    _stop.clear()
    threading.Thread(target=_loop, name='xdc-notify', daemon=True).start()


def stop():
    _stop.set()
    _wake.set()


# ---------------------------------------------------------------- de onde vêm os acontecimentos
def duration(seconds):
    seconds = int(round(seconds or 0))
    if seconds < 60:
        return f'{seconds} s'
    if seconds < 3600:
        return f'{seconds // 60} min {seconds % 60:02d} s'
    if seconds < 86400:
        return f'{seconds // 3600} h {seconds % 3600 // 60:02d} min'
    return f'{seconds // 86400} d {seconds % 86400 // 3600} h'


def commit_url(repository, sha):
    from . import gitops
    try:
        owner, repo = gitops.parse(repository)
        return f'https://github.com/{owner}/{repo}/commit/{sha}' if re.fullmatch('[0-9a-f]{7,40}', sha or '') else ''
    except Exception:
        return ''


PROJECT_JOB = re.compile(r'(site|api|adopted)\.([^.]+)\.(deploy|rollback|promote|offline)$')
ORIGIN = {'auto': 'Automática (commit novo)', 'webhook': 'Push no GitHub', 'promote': 'Pré-visualização promovida'}
STATES = {'offline': 'ficou offline', 'soon': 'está «em desenvolvimento»', 'off': 'foi desligado por completo', 'online': 'voltou a estar ligado'}


def project_event(kind, ident, action, ok, seconds, error, info):
    from . import adopt, apis
    if kind == 'site':
        p = store.site(ident) or {}
        url = f"https://{p['domain']}" if p.get('domain') else ''
    elif kind == 'api':
        p = next((a for a in apis.all_apis() if a['id'] == ident), {})
        url = apis.public_url(p) if p else ''
    else:
        p = adopt.all_linked().get(ident) or {}
        url = ''
    name, row = p.get('name') or ident, {}
    if kind == 'site':
        row = (store.query('SELECT kind, actor FROM site_deploys WHERE site=? AND finished IS NOT NULL ORDER BY finished DESC LIMIT 1', (ident,)) or [{}])[0]
    who = (row.get('actor') or '').strip()
    sha, commit = p.get('commit') or '', p.get('commit_info') or {}
    links = [('Abrir', url)] if url else []
    if action == 'offline':
        if not ok:
            return event('job.failed', f'{name}: não foi possível mudar o estado do site', level='danger', project=name, error=error, action=(info or {}).get('action', ''), links=links)
        state = row.get('kind')
        return event('site.state', f"{name} {STATES.get(state, 'mudou de estado')}", level='success' if state == 'online' else 'warning', project=name, fields=[('Por', who)], links=links)
    fields = []
    if ok and sha:
        fields.append(('Commit', f"{sha[:7]} · {str(commit.get('message') or '').splitlines()[0] if commit.get('message') else 'sem mensagem'}", commit_url(p.get('repository'), sha)))
        fields.append(('Autor', commit.get('author') or ''))
    fields += [('Ramo', p.get('branch') or ''), ('Origem', ORIGIN.get(row.get('kind'), '')), ('Pedida por', '' if who == 'automático' else who), ('Demorou', duration(seconds))]
    if not ok:
        title = f"{name}: não foi possível voltar atrás" if action == 'rollback' else f'{name}: a publicação falhou'
        return event('deploy.failed', title, (info or {}).get('cause', ''), 'danger', name, fields, error=error, action=(info or {}).get('action', ''), links=links)
    if action == 'rollback':
        return event('deploy.rollback', f'{name} voltou à versão anterior', level='warning', project=name, fields=fields, links=links)
    return event('deploy.success', f'{name} publicado', level='success', project=name, fields=fields, links=links)


def job_finished(kind, ok, seconds, error='', info=None):
    """Chamado pela fila de operações no fim de cada uma. Só fala do que interessa: publicações, estados e o que falhou."""
    try:
        m = PROJECT_JOB.match(kind)
        if m:
            return emit(project_event(m[1], m[2], m[3], ok, seconds, error, info))
        if ok:
            return 0                    # a atualização do painel que correu bem é anunciada por `gitops`, que sabe a versão
        if kind in ('panel.update', 'panel.rollback'):
            return emit(event('update.failed', 'A atualização do painel falhou', (info or {}).get('cause', ''), 'danger', error=error, action=(info or {}).get('action', '')))
        if kind.startswith('backup.') and recently('backup', 300):
            return 0                    # a tarefa de cópias já explicou o que falhou
        topic = 'backup' if kind.startswith(('backup.', 'database.backup.')) else 'job.failed'
        return emit(event(topic, f'Operação falhada: {kind}', (info or {}).get('cause', ''), 'danger', fields=[('Demorou', duration(seconds))], error=error, action=(info or {}).get('action', '')))
    except Exception:
        import logging
        logging.exception('Falha a preparar o aviso da operação %s', kind)
        return 0


def from_notices(items, cfg, sent, now=None):
    """Notificações do painel → avisos por webhook. Problemas repetem-se no intervalo escolhido; atualizações dizem-se uma só vez por versão."""
    now, count = now or time.time(), 0
    for hook in hooks():
        if not hook['enabled']:
            continue
        due = {}
        for i in items:
            topic = FROM_NOTICE.get(i.get('kind'))
            if topic not in hook['events'] or i.get('level') == 'info' or i.get('auto'):
                continue
            once = i['level'] == 'update'
            key = f"w:{hook['id']}:{i['id']}" + (':' + hashlib.sha1(str(i.get('sha') or i['detail']).encode()).hexdigest()[:10] if once else '')
            if (once and key in sent) or now - sent.get(key, 0) < cfg['cooldown_hours'] * 3600:
                continue
            if topic == 'backup' and i['level'] == 'danger' and recently('backup', cfg['cooldown_hours'] * 3600, hook['id']):
                continue                # avisado no momento da falha, com mais pormenor
            due.setdefault(topic, []).append(i)
            sent[key] = now
        for topic, found in due.items():
            worst = next((lv for lv in ('danger', 'warning') if any(i['level'] == lv for i in found)), 'update')
            if len(found) == 1:
                e = event(topic, found[0]['title'], found[0]['detail'], worst)
            else:
                label = next(x[2] for x in EVENTS if x[0] == topic)
                e = event(topic, f'{label}: {len(found)} avisos', level=worst, items=[(i['title'], i['detail'], i['level']) for i in found])
            queue(hook, e)
            count += len(found)
    return count


# ---------------------------------------------------------------- exemplos para o teste
def sample(kind):
    gh = 'https://github.com/X-Delta-Core/xdc-keel.server'
    note = 'Mensagem de teste: nada aconteceu no servidor.'
    return {
        'deploy.success': event('deploy.success', 'loja publicado', note, 'success', 'loja', [('Commit', '4f2a91c · Corrige o carrinho no telemóvel', gh), ('Autor', 'Ana'), ('Ramo', 'main'),
                                ('Origem', ORIGIN['webhook']), ('Demorou', '48 s')], links=[('Abrir', 'https://example.com')]),
        'deploy.failed': event('deploy.failed', 'loja: a publicação falhou', note, 'danger', 'loja', [('Ramo', 'main'), ('Demorou', '1 min 12 s')],
                               error='npm ERR! Missing script: "build"', action='Junta o comando «build» ao package.json ou escolhe «sem compilação».', links=[('Abrir', 'https://example.com')]),
        'uptime.down': event('uptime.down', 'loja está em baixo', note, 'danger', 'loja', [('Endereço', 'https://example.com'), ('Resposta', 'HTTP 502')], links=[('Abrir', 'https://example.com')]),
        'update.available': event('update.available', 'Atualização do painel disponível', note, 'update'),
        'server': event('server', 'Saúde do servidor: 2 avisos', note, 'warning', items=[('O disco chega a 90% em ~12 dias', 'Cresce 0,8 pontos percentuais por dia.', 'warning'),
                                                                                       ('Reinício do servidor pendente', 'Foram instaladas atualizações que exigem reiniciar o sistema.', 'warning')]),
    }.get(kind)


# ---------------------------------------------------------------- API
class HookIn(BaseModel):
    name: str = Field('', max_length=60)
    kind: str = Field('discord', pattern='^(generic|discord|slack|teams|ntfy|gotify)$')
    url: str | None = Field(None, max_length=1000)          # vazio ao editar: mantém o guardado
    secret: str | None = Field(None, max_length=300)        # genérico: chave HMAC; Gotify: token da aplicação; ntfy: token de acesso
    sender: str = Field('', max_length=60)
    events: list[str] = Field(default_factory=lambda: list(EVENT_IDS), max_length=40)
    enabled: bool = True


def actor(request):
    from . import accounts
    return (accounts.current_user(request) or {}).get('username') or 'admin'


def look_up(url):
    """Pergunta ao Discord se o webhook existe (não publica nada). Devolve o nome que lá tem; sem rede, segue sem confirmar."""
    parts = urlsplit(url)
    try:
        r = httpx.get(urlunsplit(parts._replace(query='')), headers={'User-Agent': agent()}, timeout=8, follow_redirects=False)
    except httpx.HTTPError:
        return ''
    if r.status_code in (401, 404):
        raise ValueError(str(explain_status('discord', r)))
    try:
        return str(r.json().get('name') or '')[:60] if r.is_success else ''
    except ValueError:
        return ''


def _checked(data, url):
    if any(x not in EVENT_IDS for x in data.events):
        raise HTTPException(400, 'Acontecimento desconhecido.')
    if not data.events:
        raise HTTPException(400, 'Escolhe pelo menos um acontecimento.')
    try:
        check_url(url, data.kind)
        return look_up(url) if data.kind == 'discord' and (data.url or '').strip() else ''
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _keep(hook_id, data, url):
    if (data.url or '').strip():
        store.set_setting(f'alerts:hook:{hook_id}:url', url)
    if (data.secret or '').strip():
        store.set_setting(f'alerts:hook:{hook_id}:secret', data.secret.strip())


def switch_on():
    """Quem liga um webhook quer receber avisos: o interruptor geral desligado calava-o sem dizer nada (era o que acontecia com o Discord)."""
    cfg = store.setting('alerts:config') or {}
    if cfg.get('enabled'):
        return False
    store.set_setting('alerts:config', {**cfg, 'enabled': True})
    return True


@router.post('/alerts/hooks')
def hook_create(data: HookIn, request: Request):
    from . import alerts
    if len(hooks()) >= MAX_HOOKS:
        raise HTTPException(409, f'Já tens {MAX_HOOKS} webhooks. Apaga um antes de criar outro.')
    url = (data.url or '').strip()
    found = _checked(data, url)
    hook_id = secrets.token_hex(4)
    with _write:
        items = hooks()
        item = {'id': hook_id, 'name': data.name.strip() or found or KINDS[data.kind], 'kind': data.kind, 'host': urlsplit(url).hostname, 'enabled': data.enabled,
                'events': [x for x in EVENT_IDS if x in data.events], 'sender': data.sender.strip()}
        save_hooks(items + [item])
        _keep(hook_id, data, url)
    turned = data.enabled and switch_on()
    store.audit('alerts.hook.created', f"{data.kind} · {item['name']}", actor=actor(request))
    return {**alerts.alerts_get(), 'id': hook_id, 'switched_on': turned}


@router.patch('/alerts/hooks/{hook_id}')
def hook_update(hook_id: str, data: HookIn, request: Request):
    from . import alerts
    old = hook_of(hook_id)
    url = (data.url or '').strip() or secret_of(hook_id, 'url') or ''
    if data.kind != old['kind'] and not (data.url or '').strip():
        raise HTTPException(400, 'Mudaste de serviço: cola o endereço do novo.')
    found = _checked(data, url)
    with _write:
        patch_hook(hook_id, name=data.name.strip() or found or KINDS[data.kind], kind=data.kind, host=urlsplit(url).hostname, enabled=data.enabled,
                   events=[x for x in EVENT_IDS if x in data.events], sender=data.sender.strip())
        if data.kind != old['kind']:
            store.set_setting(f'alerts:hook:{hook_id}:secret', None)
        _keep(hook_id, data, url)
    turned = data.enabled and not old['enabled'] and switch_on()
    store.audit('alerts.hook.updated', f"{data.kind} · {data.name.strip()}", actor=actor(request))
    return {**alerts.alerts_get(), 'id': hook_id, 'switched_on': turned}


class SwitchIn(BaseModel):
    enabled: bool


@router.post('/alerts/hooks/{hook_id}/enabled')
def hook_enabled(hook_id: str, data: SwitchIn, request: Request):
    from . import alerts
    name = hook_of(hook_id)['name']
    patch_hook(hook_id, enabled=data.enabled)
    turned = data.enabled and switch_on()
    store.audit('alerts.hook.' + ('on' if data.enabled else 'off'), name, actor=actor(request))
    return {**alerts.alerts_get(), 'switched_on': turned}


@router.delete('/alerts/hooks/{hook_id}')
def hook_delete(hook_id: str, request: Request):
    from . import alerts
    name = hook_of(hook_id)['name']
    with _write:
        save_hooks([h for h in hooks() if h['id'] != hook_id])
        store.execute('DELETE FROM settings WHERE key IN (?,?)', (f'alerts:hook:{hook_id}:url', f'alerts:hook:{hook_id}:secret'))
    store.audit('alerts.hook.deleted', name, actor=actor(request))
    return alerts.alerts_get()


class SampleIn(BaseModel):
    event: str = 'deploy.success'


@router.post('/alerts/hooks/{hook_id}/test')
def hook_test(hook_id: str, request: Request, data: SampleIn = SampleIn()):
    """Envia já uma mensagem de exemplo, mesmo com os alertas desligados, e diz a verdade sobre o resultado."""
    hook, e = hook_of(hook_id), sample(data.event)
    if not e:
        raise HTTPException(400, 'Exemplo desconhecido.')
    try:
        deliver(hook, e)
    except ValueError as exc:
        record(hook_id, hook['name'], 'Teste: ' + e['title'], e['level'], str(exc))
        raise HTTPException(400, str(exc)) from exc
    record(hook_id, hook['name'], 'Teste: ' + e['title'], e['level'])
    store.set_setting('alerts:tested', {**(store.setting('alerts:tested') or {}), 'webhook': time.time()})
    store.audit('alerts.test', hook['name'], actor=actor(request))
    return {'ok': True, 'alerts_on': bool((store.setting('alerts:config') or {}).get('enabled'))}


@router.post('/alerts/hooks/{hook_id}/retry')
def hook_retry(hook_id: str):
    """Tenta agora o que está à espera de uma nova tentativa."""
    hook_of(hook_id)
    ensure()
    store.execute("UPDATE notify_outbox SET next=? WHERE hook=? AND status='queued'", (time.time(), hook_id))
    _wake.set()
    return {'ok': True}


def deliveries(limit=40):
    ensure()
    return store.query('SELECT id, hook, label, event, title, level, status, attempts, created, finished, next, error FROM notify_outbox ORDER BY id DESC LIMIT ?', (limit,))
