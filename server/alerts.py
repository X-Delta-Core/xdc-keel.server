# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:6f418a2ab561ce09 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Alertas por email (SMTP) e Telegram, e o interruptor geral de todos os avisos. Os webhooks (Discord, Slack, Teams…) estão em `notify.py`.

Um ciclo em segundo plano avalia a lista de notificações do servidor (CPU, disco, certificados, serviços falhados,
operações falhadas, reinício pendente…) e envia só o que é novo: cada alerta tem um intervalo mínimo entre repetições
(por omissão 6 h). As palavras-passe SMTP e o token do bot ficam cifrados em repouso e nunca voltam ao navegador."""
import smtplib
import ssl
import time
from email.message import EmailMessage

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import notify, store

router = APIRouter(prefix='/api')
DEFAULT = {'enabled': False, 'levels': ['warning', 'danger'], 'cooldown_hours': 6,
           'email': {'enabled': False, 'host': '', 'port': 587, 'security': 'starttls', 'username': '', 'sender': '', 'to': ''},
           'telegram': {'enabled': False, 'chat_id': ''},
           'webhook': {'enabled': False, 'kind': 'generic', 'host': ''}}
CHANNELS = ('email', 'telegram', 'webhook')


def config():
    saved = store.setting('alerts:config', {}) or {}
    cfg = {**DEFAULT, **saved, **{c: {**DEFAULT[c], **saved.get(c, {})} for c in ('email', 'telegram')}}
    found = notify.hooks()                   # «webhook» é o resumo de todos: ligado se algum estiver
    first = next((h for h in found if h['enabled']), found[0] if found else DEFAULT['webhook'])
    cfg['webhook'] = {'enabled': any(h['enabled'] for h in found), 'kind': first['kind'], 'host': first['host']}
    return cfg


def any_channel(cfg):
    return any(cfg[c]['enabled'] for c in CHANNELS)


def configured(cfg):
    """Canais com tudo o que precisam para enviar, estejam ligados ou não."""
    ready = {'email': cfg['email']['host'] and cfg['email']['sender'] and cfg['email']['to'],
             'telegram': cfg['telegram']['chat_id'] and store.setting('alerts:telegram_token'),
             'webhook': notify.hooks()}
    return [c for c in CHANNELS if ready[c]]


def idle(cfg):
    """Canais prontos que não avisam ninguém, porque os alertas (ou todos os canais) estão desligados."""
    return [] if cfg['enabled'] and any_channel(cfg) else configured(cfg)


def public_config():
    cfg = config()
    return {**cfg, 'idle': idle(cfg), 'smtp_password_set': bool(store.setting('alerts:smtp_password')), 'telegram_token_set': bool(store.setting('alerts:telegram_token')),
            'hooks': notify.public_hooks(), 'events': [{'id': i, 'group': g, 'label': n, 'help': h} for i, g, n, h in notify.EVENTS]}


class EmailIn(BaseModel):
    enabled: bool = False
    host: str = Field('', max_length=200)
    port: int = Field(587, ge=1, le=65535)
    security: str = 'starttls'
    username: str = Field('', max_length=200)
    sender: str = Field('', max_length=200)
    to: str = Field('', max_length=500)
    password: str | None = Field(None, max_length=500)


class TelegramIn(BaseModel):
    enabled: bool = False
    chat_id: str = Field('', max_length=40)
    token: str | None = Field(None, max_length=200)


class AlertsIn(BaseModel):
    enabled: bool = False
    levels: list[str] = ['warning', 'danger']
    cooldown_hours: int = Field(6, ge=1, le=168)
    email: EmailIn = EmailIn()
    telegram: TelegramIn = TelegramIn()


def _brand():
    from . import panel
    return panel.brand_name()


def send_email(subject, body, cfg=None):
    cfg = cfg or config()
    e = cfg['email']
    recipients = [x.strip() for x in e['to'].split(',') if x.strip()]
    if not (e['host'] and e['sender'] and recipients):
        raise ValueError('Preenche servidor SMTP, remetente e destinatários.')
    msg = EmailMessage()
    msg['Subject'], msg['From'], msg['To'] = subject, e['sender'], ', '.join(recipients)
    msg.set_content(body)
    password = store.setting('alerts:smtp_password', '')
    context = ssl.create_default_context()
    try:
        if e['security'] == 'ssl':
            server = smtplib.SMTP_SSL(e['host'], e['port'], timeout=20, context=context)
        else:
            server = smtplib.SMTP(e['host'], e['port'], timeout=20)
            if e['security'] == 'starttls':
                server.starttls(context=context)
        with server:
            if e['username']:
                server.login(e['username'], password)
            server.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        raise ValueError(f'Falha no envio de email: {exc.__class__.__name__}: {exc}') from exc


def send_telegram(text, cfg=None):
    cfg = cfg or config()
    token, chat = store.setting('alerts:telegram_token', ''), cfg['telegram']['chat_id']
    if not token or not chat:
        raise ValueError('Indica o token do bot e o ID do chat.')
    try:
        r = httpx.post(f'https://api.telegram.org/bot{token}/sendMessage', json={'chat_id': chat, 'text': text[:3900], 'disable_web_page_preview': True}, timeout=15)
    except httpx.HTTPError as exc:
        raise ValueError('Sem ligação ao Telegram: ' + exc.__class__.__name__) from exc
    if not r.is_success or not r.json().get('ok'):
        raise ValueError('O Telegram recusou a mensagem: ' + (r.json().get('description', f'HTTP {r.status_code}') if r.headers.get('content-type', '').startswith('application/json') else f'HTTP {r.status_code}'))


def maintenance(now=None):
    """0.9.1 · Janela de manutenção ativa ({until, reason, by, started}) ou None. Durante ela não sai nenhum alerta."""
    m = store.setting('alerts:maintenance') or None
    return m if m and m.get('until', 0) > (now or time.time()) else None


def dispatch(subject, body, cfg=None, level='warning', event=None):
    """Envia por email e Telegram (os que estiverem ligados) e, com `event` (de `notify.event`), põe o mesmo aviso na fila dos webhooks que
    o querem. Devolve {canal: None|erro}. Numa janela de manutenção não envia nada."""
    cfg = cfg or config()
    results = {}
    if maintenance():
        return {'maintenance': 'Em manutenção: alerta não enviado.'}
    if event and notify.emit(event):          # primeiro: um servidor de email lento não atrasa o Discord
        results['webhook'] = None
    for channel, name, send in (('email', 'Email', lambda: send_email(subject, body, cfg)), ('telegram', 'Telegram', lambda: send_telegram(f'{subject}\n\n{body}', cfg))):
        if cfg[channel]['enabled']:
            try:
                send()
                results[channel] = None
            except ValueError as exc:
                results[channel] = str(exc)
            notify.record(channel, name, subject, level, results[channel])
    return results


def pending_alerts(items, cfg, sent, now=None):
    """Seleciona as notificações que devem ser enviadas agora (nível escolhido e fora do intervalo de repetição)."""
    now = now or time.time()
    gap = cfg['cooldown_hours'] * 3600
    return [i for i in items if i.get('level') in cfg['levels'] and now - sent.get(i['id'], 0) >= gap]


def evaluate_once():
    cfg = config()
    if not cfg['enabled'] or not any_channel(cfg) or maintenance():
        return 0                          # em manutenção: o que continuar por resolver sai quando a janela acabar
    from . import features
    sent = store.setting('alerts:sent', {}) or {}
    items, now = features.notifications(), time.time()
    queued = notify.from_notices(items, cfg, sent, now)       # cada webhook tem a sua escolha de acontecimentos
    keep = lambda: store.set_setting('alerts:sent', {k: v for k, v in sent.items() if now - v < 45 * 86400})
    if queued:
        keep()
    due = pending_alerts(items, cfg, sent, now) if cfg['email']['enabled'] or cfg['telegram']['enabled'] else []
    if not due:
        return queued
    host = __import__('socket').gethostname()
    body = '\n\n'.join(f"[{i['level'].upper()}] {i['title']}\n{i['detail']}" for i in due)
    results = dispatch(f"{_brand()} · {host}: {len(due)} {'alerta' if len(due) == 1 else 'alertas'}", body, cfg,
                       'danger' if any(i['level'] == 'danger' for i in due) else 'warning')
    if any(err is None for err in results.values()):
        sent.update({i['id']: now for i in due})
        keep()
    history = store.setting('alerts:history', []) or []
    history.insert(0, {'time': now, 'count': len(due), 'titles': [i['title'] for i in due][:5], 'results': results})
    store.set_setting('alerts:history', history[:30])
    return len(due) + queued


@router.get('/alerts')
def alerts_get():
    return {**public_config(), 'deliveries': notify.deliveries(), 'maintenance': maintenance()}


class MaintenanceIn(BaseModel):
    minutes: int = Field(..., ge=5, le=7 * 24 * 60)
    reason: str = Field('', max_length=140)


@router.post('/alerts/maintenance')
def maintenance_start(data: MaintenanceIn, request: Request):
    """Silencia os alertas durante um trabalho planeado (atualizações, migrações). Acaba sozinha."""
    from . import accounts
    user = (accounts.current_user(request) or {}).get('username') or 'admin'
    now = time.time()
    m = {'started': now, 'until': now + data.minutes * 60, 'reason': data.reason.strip(), 'by': user}
    store.set_setting('alerts:maintenance', m)
    store.audit('alerts.maintenance.start', f"{data.minutes} min · {m['reason']}"[:300], actor=user)
    return {'ok': True, 'maintenance': m}


@router.delete('/alerts/maintenance')
def maintenance_end(request: Request):
    from . import accounts
    store.set_setting('alerts:maintenance', None)
    store.audit('alerts.maintenance.end', '', actor=(accounts.current_user(request) or {}).get('username') or 'admin')
    return {'ok': True, 'maintenance': None}


@router.post('/alerts')
def alerts_set(data: AlertsIn):
    if any(level not in {'info', 'update', 'warning', 'danger'} for level in data.levels):
        raise HTTPException(400, 'Nível inválido.')
    if data.email.security not in {'starttls', 'ssl', 'none'}:
        raise HTTPException(400, 'Segurança SMTP inválida.')
    email = data.email.model_dump(exclude={'password'})
    telegram = data.telegram.model_dump(exclude={'token'})
    if notify.hooks():
        notify.save_hooks(notify.hooks())      # um webhook da versão antiga vive dentro de «alerts:config»: muda de sítio antes de o reescrever
    store.set_setting('alerts:config', {'enabled': data.enabled, 'levels': data.levels, 'cooldown_hours': data.cooldown_hours, 'email': email, 'telegram': telegram})
    if data.email.password:
        store.set_setting('alerts:smtp_password', data.email.password)
    if data.telegram.token:
        store.set_setting('alerts:telegram_token', data.telegram.token)
    store.audit('alerts.updated', ' '.join(f"{c}={'on' if v['enabled'] else 'off'}" for c, v in (('alerts', {'enabled': data.enabled}), ('email', email), ('telegram', telegram))))
    return alerts_get()


@router.post('/alerts/enable')
def alerts_enable(request: Request):
    """Liga os alertas com o que já está configurado, sem ter de voltar a preencher o formulário."""
    from . import accounts
    cfg = config()
    ready = configured(cfg)
    if not ready:
        raise HTTPException(409, 'Ainda não há nenhum canal configurado. Preenche primeiro o email, o Telegram ou o webhook.')
    saved = store.setting('alerts:config', {}) or {}
    saved['enabled'] = True
    if not any(cfg[c]['enabled'] for c in ready):
        for c in ready:
            if c == 'webhook':
                notify.save_hooks([{**h, 'enabled': True} for h in notify.hooks()])
            else:
                saved[c] = {**cfg[c], 'enabled': True}
    store.set_setting('alerts:config', saved)
    store.audit('alerts.enabled', ' '.join(ready), actor=(accounts.current_user(request) or {}).get('username') or 'admin')
    return alerts_get()


class SwitchIn(BaseModel):
    enabled: bool


@router.post('/alerts/switch')
def alerts_switch(data: SwitchIn, request: Request):
    """O interruptor geral, sozinho: aplica-se logo, sem depender de guardar o resto do formulário."""
    from . import accounts
    store.set_setting('alerts:config', {**(store.setting('alerts:config') or {}), 'enabled': data.enabled})
    store.audit('alerts.' + ('enabled' if data.enabled else 'disabled'), '', actor=(accounts.current_user(request) or {}).get('username') or 'admin')
    return alerts_get()


class TestIn(BaseModel):
    channel: str


@router.post('/alerts/test')
def alerts_test(data: TestIn):
    cfg = config()
    try:
        if data.channel == 'email':
            send_email(f'{_brand()} · teste de alerta', 'Este é um email de teste. Os alertas do servidor chegam a este endereço.', cfg)
        elif data.channel == 'telegram':
            send_telegram(f'{_brand()} · teste de alerta\n\nOs alertas do servidor chegam a este chat.', cfg)
        else:
            raise HTTPException(400, 'Canal inválido.')
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    store.set_setting('alerts:tested', {**(store.setting('alerts:tested') or {}), data.channel: time.time()})   # o assistente «Servidor pronto» confirma o canal
    store.audit('alerts.test', data.channel)
    return {'ok': True}
