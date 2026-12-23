# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:6e1e62565a88b976 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
import asyncio
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import accounts, cfaccess, deploy, devaccess, envfile, mailqueue, privatenet, provenance, store, system, vigil

provenance.enforce()  # assinatura do autor em cada ficheiro: sem ela o painel não arranca (ver LICENSE, secção 2e)

WEB = Path(__file__).resolve().parents[1] / 'web'
VERSION = '0.9.4'
pool = ThreadPoolExecutor(max_workers=2)
operation_lock = threading.Lock()
latest = {}
attempts = {}
cached_processes = []
processes_updated = 0
history_cache = {}
telemetry_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='xdc-telemetry')
process_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='xdc-processes')


async def collector():
    global latest
    while True:
        try:
            latest = await asyncio.get_running_loop().run_in_executor(telemetry_pool, system.sample)
            m = latest
            store.execute('INSERT OR REPLACE INTO metric_points VALUES (?,?,?,?,?,?,?,?)',
                          (m['time'], m['cpu'], m['memory']['percent'], m['disk']['percent'], m['network']['rx'], m['network']['tx'], m['io']['read'], m['io']['write']))
            store.execute('DELETE FROM metric_points WHERE time<?', (time.time() - 7 * 86400,))
            from . import hardware
            await asyncio.get_running_loop().run_in_executor(telemetry_pool, hardware.record_temperatures)
        except Exception:
            import logging
            logging.exception('Falha na recolha de métricas')
        await asyncio.sleep(5)


async def git_watcher():
    from . import gitops
    await asyncio.sleep(5)
    while True:
        try:
            await asyncio.get_running_loop().run_in_executor(telemetry_pool, gitops.watch_once, enqueue)
        except Exception:
            import logging
            logging.exception('Falha na verificação de atualizações Git')
        await asyncio.sleep(30)


async def usage_flusher():
    from . import apis
    while True:
        await asyncio.sleep(5)
        try:
            await asyncio.to_thread(apis.flush_usage)
        except Exception:
            import logging
            logging.exception('Falha a gravar contadores do gateway')


async def maintenance():
    """Alertas por email/Telegram e backups agendados, avaliados uma vez por minuto."""
    from . import alerts, backups, backupsets, ops, restart, restoretest
    await asyncio.sleep(30)
    while True:
        for job in (alerts.evaluate_once, backups.tick, backupsets.tick, restoretest.tick, ops.tick, restart.tick):
            try:
                await asyncio.get_running_loop().run_in_executor(telemetry_pool, job)
            except Exception:
                import logging
                logging.exception('Falha na manutenção periódica (%s)', job.__name__)
        await asyncio.sleep(60)


async def process_collector():
    global cached_processes, processes_updated
    while True:
        try:
            cached_processes = await asyncio.get_running_loop().run_in_executor(process_pool, system.processes)
            processes_updated = time.time()
        except Exception:
            import logging
            logging.exception('Falha na recolha de processos')
        await asyncio.sleep(15)


warm_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='xdc-warm')
stopping = None            # evento: o painel recebeu o pedido para parar (reinício de uma atualização)


def watch_shutdown(loop):
    """O uvicorn só pára depois de todas as ligações abertas terminarem, e o fluxo em direto (/api/stream) nunca termina sozinho:
    cada reinício esperava até ao limite do systemd (45 s). Ao receber o pedido para parar, o fluxo fecha-se logo e o reinício leva um segundo."""
    import signal
    from . import deployhistory
    for name in ('SIGTERM', 'SIGINT'):
        number = getattr(signal, name, None)
        previous = signal.getsignal(number) if number else None
        if not callable(previous):
            continue

        def handler(signum, frame, previous=previous):
            deployhistory.shutting_down.set()
            loop.call_soon_threadsafe(stopping.set)
            previous(signum, frame)
        try:
            signal.signal(number, handler)
        except ValueError:      # fora do fio principal (testes): nada a fazer
            return


async def screen_autofix():
    """Depois de uma atualização do painel o monitor podia ficar na versão antiga (o script e os serviços do ecrã são do sistema,
    não de /opt/xdc-panel). Passado um minuto do arranque, repara-o sozinho, uma vez por versão."""
    from . import screen
    await asyncio.sleep(8)
    try:
        if await asyncio.to_thread(screen.autofix, VERSION):
            import logging
            logging.getLogger('uvicorn.error').warning('Ecrã do monitor desatualizado: a repará-lo em segundo plano (xdc-screen-upgrade).')
    except Exception:
        import logging
        logging.exception('Falha ao reparar o ecrã do monitor')


async def static_heal():
    """Depois de uma atualização: acerta os sites já publicados que precisam da configuração nova do Nginx."""
    import logging
    await asyncio.sleep(12)
    try:
        if system.LINUX and system.capabilities()['privileged']:
            await asyncio.to_thread(deploy.heal_static_sites, logging.getLogger('uvicorn.error').warning)
    except Exception:
        logging.exception('Falha ao acertar os sites publicados')


async def netquality_loop():
    """De minuto a minuto mede a latência até à internet e, de 6 em 6 horas, a velocidade (Visão geral, Rede e ecrã do monitor)."""
    from . import netquality
    await asyncio.sleep(20)
    while True:
        try:
            await asyncio.to_thread(netquality.tick)
        except Exception:
            pass
        await asyncio.sleep(60)


async def private_access_loop():
    """O IP de casa muda: de 5 em 5 minutos confirma-o e reescreve o Nginx dos sites com acesso privado que o aceitam."""
    from . import privateaccess
    await asyncio.sleep(30)
    while True:
        try:
            if system.LINUX and system.capabilities()['privileged'] and any(privateaccess.config(s)['enabled'] for s in store.sites()):
                await asyncio.to_thread(privateaccess.refresh, logging_warning)
        except Exception:
            import logging
            logging.exception('Falha ao atualizar o acesso privado')
        await asyncio.sleep(300)


def logging_warning(message):
    import logging
    logging.getLogger('uvicorn.error').warning(message)


async def heartbeat_loop():
    """Vigia externo: um sinal assinado de minuto a minuto, num ciclo próprio para não esperar pelas outras tarefas periódicas."""
    from . import heartbeat
    await asyncio.sleep(15)
    while True:
        try:
            await asyncio.to_thread(heartbeat.tick)
        except Exception:
            import logging
            logging.exception('Falha no sinal do vigia externo')
        await asyncio.sleep(60)


async def warmer():
    """Mantém quentes as leituras lentas que a Visão geral pede (serviços, alertas, firewall, atualizações):
    quando abres o painel já estão prontas, em vez de esperares pelos comandos do sistema."""
    from . import features
    await asyncio.sleep(2)
    while True:
        for job in (features.services_with_detail, features.notifications_list, features.firewall_view, features.updates):
            try:
                await asyncio.get_running_loop().run_in_executor(warm_pool, job)
            except Exception:
                pass
        await asyncio.sleep(25)


async def public_pages_refresh():
    """Ao arrancar: refaz as páginas «Site offline» e «Em preparação» com o modelo desta versão (e o `__xdc_brand.json` de que
    se atualizam sozinhas). Uma vez, alguns segundos depois do arranque, sem atrasar o painel."""
    if not system.LINUX or not system.capabilities()['privileged']:
        return
    await asyncio.sleep(8)
    try:
        from . import deploy, offline
        await asyncio.to_thread(deploy.ensure_nginx_base)    # o virtual host por omissão das versões anteriores é atualizado
        await asyncio.to_thread(offline.refresh_pages)
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app):
    global stopping
    stopping = asyncio.Event()
    watch_shutdown(asyncio.get_running_loop())
    store.init()
    from . import deployhistory
    deployhistory.shutting_down.clear()
    try:
        deployhistory.retry_interrupted()       # antes de fechar as operações: precisa de saber quais estavam em curso
    except Exception:
        import logging
        logging.exception('Falha a preparar a repetição das publicações interrompidas')
    store.execute("UPDATE jobs SET status='interrupted', finished=? WHERE status IN ('running','queued')", (time.time(),))
    deployhistory.recover()
    task = asyncio.create_task(collector())
    process_task = asyncio.create_task(process_collector())
    background = [asyncio.create_task(usage_flusher()), asyncio.create_task(maintenance()), asyncio.create_task(warmer()), asyncio.create_task(screen_autofix()), asyncio.create_task(static_heal()), asyncio.create_task(netquality_loop()), asyncio.create_task(heartbeat_loop()), asyncio.create_task(private_access_loop())]
    if os.environ.get('XDC_DISABLE_WATCHER') != '1':
        background.append(asyncio.create_task(git_watcher()))
    from . import appmetrics
    background.append(asyncio.create_task(appmetrics.loop()))      # métricas por projeto e execuções das tarefas agendadas, de minuto a minuto
    from . import staging
    background.append(asyncio.create_task(staging.loop()))         # pré-visualizações expiradas ou sem projeto: retiradas sozinhas
    background.append(asyncio.create_task(public_pages_refresh()))  # versão nova do painel: páginas offline/«Em preparação» atualizadas
    if os.environ.get('XDC_DISABLE_MAIL_WORKER') != '1':
        background.append(asyncio.create_task(mailqueue.loop()))       # 0.9.3: fila de e-mail automático (docs/mail.md)
    from . import visitstats
    background.append(asyncio.create_task(visitstats.loop()))      # 0.9.1: visitas de todos os sites guardadas para sempre
    from . import notify
    notify.start()                                                 # 0.9.4: entrega dos avisos por webhook, com novas tentativas
    await asyncio.to_thread(system.host)
    yield
    notify.stop()
    task.cancel()
    process_task.cancel()
    for t in background:
        t.cancel()
    from . import apis
    apis.flush_usage()


app = FastAPI(title='XDC Server API', docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


def is_loopback(host):
    import ipaddress
    try:
        ip = ipaddress.ip_address((host or '').split('%')[0])
    except ValueError:
        return False
    return ip.is_loopback or bool(getattr(ip, 'ipv4_mapped', None) and ip.ipv4_mapped.is_loopback)


def forwarded_peer(request):
    """O endereço real de quem pede quando o painel está atrás de um proxy nesta máquina (Nginx, Caddy, cloudflared), ou None.

    Um pedido que chega de 127.0.0.1 com cabeçalhos de reencaminhamento não veio pelo túnel SSH: veio de um proxy local, e quem pede
    está algures na rede. Sem isto, esses pedidos passavam por «túnel SSH» e partilhavam todos o mesmo limite de tentativas de login.
    Os cabeçalhos só contam quando a ligação vem desta máquina (de fora, qualquer um os podia inventar)."""
    peer = request.client.host if request.client else ''
    if not is_loopback(peer):
        return None
    for name in ('cf-connecting-ip', 'x-real-ip', 'x-forwarded-for'):
        value = request.headers.get(name, '')
        if not value:
            continue
        try:
            found = ipaddress.ip_address(value.split(',')[-1].strip().split('%')[0])
        except ValueError:
            return '0.0.0.0'      # cabeçalho presente mas ilegível: é um proxy, não o túnel
        # um pedido pelo túnel SSH nunca traz estes cabeçalhos; se trazem um endereço local, alguém os escreveu para se fazer passar
        # pelo túnel (o proxy deixou-os passar): conta como vindo da rede, nunca como túnel
        return '0.0.0.0' if found.is_loopback else str(found)
    return None


def client_address(request):
    """O endereço a usar no limite de tentativas e na auditoria: o real, mesmo atrás de um proxy local."""
    return forwarded_peer(request) or (request.client.host if request.client else 'local')


_access_cache = {'at': 0.0, 'value': True}


def tunnel_only():
    """True = o painel só responde por túnel SSH (loopback). Por omissão está ligado; o admin pode desligá-lo em Definições → Segurança."""
    if os.environ.get('XDC_ALLOW_REMOTE') == '1':
        return False
    if time.time() - _access_cache['at'] > 2:
        try:
            _access_cache['value'] = (store.setting('panel:access', None) or {}).get('tunnel_only', True) is not False
        except Exception:
            _access_cache['value'] = True
        _access_cache['at'] = time.time()
    return _access_cache['value']


TUNNEL_HELP = 'O painel só aceita ligações por túnel SSH (port forwarding). No teu computador corre: ssh -L 8095:127.0.0.1:8095 utilizador@IP-DO-SERVIDOR e abre http://127.0.0.1:8095'


class Compress:
    """Compressão para tudo menos o fluxo ao vivo, que tem de sair amostra a amostra."""
    def __init__(self, inner):
        self.inner, self.gzip = inner, GZipMiddleware(inner, minimum_size=800, compresslevel=5)

    async def __call__(self, scope, receive, send):
        live = scope['type'] != 'http' or scope['path'] == '/api/stream'
        await (self.inner if live else self.gzip)(scope, receive, send)


_build = {'at': 0.0, 'value': ''}


def asset_build():
    """Muda sempre que muda um ficheiro da interface; é o que permite guardar os ficheiros no navegador sem os rever."""
    if time.time() - _build['at'] > 2:
        stamp = max((int(p.stat().st_mtime_ns) for p in WEB.glob('*') if p.is_file()), default=0)
        _build.update(at=time.time(), value=f'{VERSION}-{stamp % 0xffffffffff:x}')
    return _build['value']


_reach = {'at': 0.0, 'value': ''}
SAFE_ORIGIN = re.compile(r'^https?://[A-Za-z0-9.\-\[\]:]{1,255}$')


def reach_origins():
    """Os endereços dos projetos, para a página os poder testar «a partir deste computador» (connect-src). Sem isto a política de
    segurança do próprio painel bloqueava o teste e todos os endereços apareciam como «não abre»."""
    if time.time() - _reach['at'] > 60:
        found = set()
        try:
            from . import tunnel
            for site in store.sites():
                for address in tunnel.site_addresses(site)['list']:
                    origin = '/'.join(str(address.get('url') or '').split('/')[:3])
                    if SAFE_ORIGIN.fullmatch(origin):
                        found.add(origin)
        except Exception:
            found = set()
        _reach.update(at=time.time(), value=' '.join(sorted(found)[:60]))
    return _reach['value']


@app.middleware('http')
async def security(request: Request, call_next):
    path = request.url.path
    peer = request.client.host if request.client else ''
    # atrás de um proxy local o pedido chega de 127.0.0.1 mas não veio pelo túnel SSH. Quem declarou o endereço público em XDC_ORIGIN
    # montou o proxy de propósito (continua a entrar, com login); sem isso, «só por túnel» vale também para o que o proxy traz.
    # o gateway das APIs e o acesso de desenvolvimento são chamados pelo Nginx desta máquina (com chave própria): nunca «da rede»
    proxied = forwarded_peer(request) if path != '/api/gateway/auth' and path not in devaccess.PUBLIC_PATHS else None
    if proxied and not is_loopback(proxied) and not os.environ.get('XDC_ORIGIN'):
        peer = proxied
    # o túnel temporário que a aplicação Vigil abriu (com prazo) também conta como acesso autorizado
    vigil_tunnel = vigil.request_uses_tunnel(request)
    # A Vigil só fala com o painel pela rede privada (Tailscale, NetBird, ZeroTier, rede local ou outra VPN): o endereço real de quem
    # pede (já sem o proxy local, p.ex. Tailscale Serve) tem de estar nos intervalos dessa rede. Da internet, nem assinado entra.
    real_peer = forwarded_peer(request) or (request.client.host if request.client else '')
    private_peer = privatenet.peer_allowed(real_peer) if not is_loopback(real_peer) else False
    if vigil.is_device_route(path) and (
            vigil_tunnel or not await asyncio.to_thread(privatenet.device_peer_allowed, real_peer)):
        return JSONResponse({'detail': 'A aplicação Vigil só funciona pela rede privada deste servidor (Tailscale ou a VPN escolhida).',
                             'private_network_required': True}, status_code=403)
    if vigil.is_tunnel_address(request) or vigil._session_from_vigil(request):
        if not (vigil_tunnel and path.startswith('/api/vigil/open/')) and not await asyncio.to_thread(vigil.session_allowed, request):
            return vigil.deny_tunnel_access(request)
    # O acesso direto ao painel depende da opção da rede privada. A API Vigil continua disponível nessa rede.
    if peer and not is_loopback(peer) and tunnel_only() and not path.startswith('/api/hooks/') and not vigil_tunnel \
            and not (path.startswith('/api/mail/v1/') and mailqueue.remote_api_allowed()) \
            and not (private_peer and (vigil.is_device_route(path) or privatenet.panel_allowed())) \
            and not (await asyncio.to_thread(cfaccess.username_for, request.headers, request.cookies))[0]:   # login Cloudflare Access válido também serve
        if path.startswith('/api/'):
            return JSONResponse({'detail': TUNNEL_HELP, 'tunnel_required': True}, status_code=403)
        from fastapi.responses import HTMLResponse
        return HTMLResponse(f'<!doctype html><meta charset="utf-8"><title>Keel</title><body style="font-family:system-ui;background:#0b0c0f;color:#f2f4f0;display:grid;place-items:center;min-height:100vh;margin:0"><main style="max-width:560px;padding:24px"><h1 style="font-size:22px">Acesso só por túnel SSH</h1><p style="color:#9aa0aa;line-height:1.6">Por segurança, o painel não aceita ligações diretas pela rede.</p><pre style="background:#16181e;padding:14px;border-radius:10px;overflow:auto">ssh -L 8095:127.0.0.1:8095 utilizador@IP-DO-SERVIDOR</pre><p style="color:#9aa0aa">Com o túnel aberto, abre <b>http://127.0.0.1:8095</b> no teu computador.</p></main>', status_code=403)
    public = path in {'/api/auth/status', '/api/auth/login', '/api/auth/setup', '/api/health', '/api/gateway/auth', '/api/branding', '/api/branding/logo', '/api/branding/logo2', '/api/git/oauth/callback'} or path in devaccess.PUBLIC_PATHS or path.startswith('/api/hooks/') or path.startswith('/api/mail/v1/') or vigil.is_public(path)
    if path.startswith('/api/') and not public:
        token = request.cookies.get('xdc_session', '')
        sessions = store.query('SELECT * FROM sessions WHERE token=? AND expires>?', (hashlib.sha256(token.encode()).hexdigest(), time.time()))
        if not sessions:
            return JSONResponse({'detail': 'Inicia sessão para continuar.'}, status_code=401)
        user = accounts.user_for_token_hash(hashlib.sha256(token.encode()).hexdigest())
        denied = accounts.forbidden_for((user or {}).get('role') or 'admin', request.method, path)
        if denied:
            return JSONResponse({'detail': denied}, status_code=403)
        if accounts.must_set_up_2fa(user) and not accounts.allowed_before_2fa(path):
            return JSONResponse({'detail': accounts.TWOFA_REQUIRED_HELP, 'twofa_required': True}, status_code=403)
        if request.method not in {'GET', 'HEAD', 'OPTIONS'}:
            if not hmac.compare_digest(request.headers.get('x-csrf-token', ''), sessions[0]['csrf']):
                return JSONResponse({'detail': 'Sessão inválida. Atualiza a página.'}, status_code=403)
    # o acesso de desenvolvimento confere a origem ele próprio (tem de ser o domínio do site, não o do painel)
    if path.startswith('/api/') and request.method not in {'GET', 'HEAD', 'OPTIONS'} and not path.startswith(('/api/hooks/', '/api/mail/v1/')) \
            and path not in devaccess.PUBLIC_PATHS:
        origin = request.headers.get('origin')
        configured = os.environ.get('XDC_ORIGIN')
        # XDC_ORIGIN pode ter vários endereços separados por vírgula (p.ex. o domínio público e o túnel SSH em http://127.0.0.1:8095)
        allowed = {o.strip().rstrip('/') for o in configured.split(',') if o.strip()} if configured else {str(request.base_url).rstrip('/')}
        if vigil_tunnel:
            allowed.add('https://' + request.headers.get('host', '').lower())
        if origin and origin not in allowed:
            return JSONResponse({'detail': 'Origem não autorizada.'}, status_code=403)
    response = await call_next(request)
    response.headers.update({'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY'})
    response.headers.setdefault('Referrer-Policy', 'same-origin')
    extra = await asyncio.to_thread(reach_origins) if path == '/' else ''
    response.headers.setdefault('Content-Security-Policy', f"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: https://avatars.githubusercontent.com; connect-src 'self'{' ' + extra if extra else ''}; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    if path.startswith('/api/') and 'cache-control' not in response.headers:
        response.headers['Cache-Control'] = 'no-store'
    elif path.startswith('/assets/') and response.status_code == 200 and request.query_params.get('v') == asset_build():
        # O endereço inclui a assinatura da compilação: o ficheiro nunca muda neste endereço.
        response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
    elif path == '/' or path.startswith('/assets/'):
        # Revalidate with the ETag so a panel update never runs new HTML against stale scripts.
        response.headers['Cache-Control'] = 'no-cache'
    if vigil_tunnel:
        response.headers['Cache-Control'] = 'no-store'
    return response


@app.exception_handler(ValueError)
async def value_error(request, exc):
    return JSONResponse({'detail': str(exc)}, status_code=400)


@app.exception_handler(RuntimeError)
async def runtime_error(request, exc):
    return JSONResponse({'detail': str(exc)}, status_code=409)


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=12, max_length=256)
    setup_token: str = ''
    otp: str = Field('', max_length=20)
    lang: str = Field('', max_length=5)


def session_response(request=None, user_id=None):
    token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    store.execute('DELETE FROM sessions WHERE expires<?', (time.time(),))
    ip = client_address(request) if request else 'local'
    agent = (request.headers.get('user-agent', '') if request else '')[:200]
    hours = int(store.setting('session_hours', 8) or 8)
    store.execute('INSERT INTO sessions(token,csrf,expires,created,ip,agent,user_id) VALUES (?,?,?,?,?,?,?)',
                  (hashlib.sha256(token.encode()).hexdigest(), csrf, time.time() + hours * 3600, time.time(), ip, agent, user_id))
    response = JSONResponse({'ok': True, 'csrf': csrf})
    # o cookie só viaja por HTTPS quando o pedido chegou por HTTPS (direto ou por um proxy desta máquina), mesmo sem XDC_SECURE_COOKIE=1
    https = bool(request) and (request.url.scheme == 'https' or (is_loopback(request.client.host if request.client else '') and request.headers.get('x-forwarded-proto', '').split(',')[0].strip() == 'https'))
    response.set_cookie('xdc_session', token, httponly=True, secure=os.environ.get('XDC_SECURE_COOKIE', '0') == '1' or https, samesite='strict', max_age=hours * 3600)
    return response


SESSION_MAX = 72 * 3600          # 0.9.1: uma sessão prolongada nunca passa de 72 h desde o login (depois, novo login)


def _session_row(request):
    token = hashlib.sha256(request.cookies.get('xdc_session', '').encode()).hexdigest()
    rows = store.query('SELECT token, expires, created FROM sessions WHERE token=? AND expires>?', (token, time.time()))
    return rows[0] if rows else None


@app.get('/api/auth/session')
def session_info(request: Request):
    """0.9.1 · Quando expira a sessão deste navegador (o painel avisa 5 minutos antes e deixa continuar)."""
    row = _session_row(request)
    if not row:
        raise HTTPException(401, 'Sessão terminada.')
    hours = int(store.setting('session_hours', 8) or 8)
    limit = (row['created'] or time.time()) + max(hours * 3600, min(SESSION_MAX, hours * 3 * 3600))
    return {'expires': row['expires'], 'now': time.time(), 'can_extend': row['expires'] < limit - 60, 'hours': hours}


@app.post('/api/auth/session/extend')
def session_extend(request: Request):
    """Prolonga a sessão atual por mais `session_hours`, até 3× esse tempo (máx. 72 h) desde o login. Depois disso pede-se novo login."""
    row = _session_row(request)
    if not row:
        raise HTTPException(401, 'Sessão terminada.')
    hours = int(store.setting('session_hours', 8) or 8)
    now = time.time()
    limit = (row['created'] or now) + max(hours * 3600, min(SESSION_MAX, hours * 3 * 3600))
    expires = min(now + hours * 3600, limit)
    if expires <= row['expires'] + 30:
        raise HTTPException(409, 'A sessão já chegou ao limite: entra outra vez para continuar.')
    store.execute('UPDATE sessions SET expires=? WHERE token=?', (expires, row['token']))
    response = JSONResponse({'ok': True, 'expires': expires})
    https = request.url.scheme == 'https' or (is_loopback(request.client.host if request.client else '') and request.headers.get('x-forwarded-proto', '').split(',')[0].strip() == 'https')
    response.set_cookie('xdc_session', request.cookies.get('xdc_session', ''), httponly=True, secure=os.environ.get('XDC_SECURE_COOKIE', '0') == '1' or https,
                        samesite='strict', max_age=int(expires - now))
    store.audit('auth.session.extend', time.strftime('%d/%m %H:%M', time.localtime(expires)))
    return response


def throttle(request):
    throttle_key(client_address(request))


def throttle_key(ip, limit=10):
    now = time.time()
    if len(attempts) > 10000:      # só se esquecem os endereços cujo prazo já passou: limpar tudo devolvia tentativas a quem estava bloqueado
        for key in [k for k, times in attempts.items() if not times or now - times[-1] >= 900]:
            del attempts[key]
        if len(attempts) > 50000:
            attempts.clear()
    attempts[ip] = [t for t in attempts.get(ip, []) if now - t < 900]
    if len(attempts[ip]) >= limit:
        raise HTTPException(429, 'Demasiadas tentativas. Aguarda 15 minutos.')
    attempts[ip].append(now)


@app.get('/api/health')
def health():
    # sem sessão: é o que o navegador e o ecrã do monitor perguntam, de segundo a segundo, enquanto o painel reinicia numa atualização
    return {'status': 'ok', 'version': VERSION, 'build': asset_build()}


LANGUAGES = ('pt', 'pt-br', 'en', 'es', 'fr', 'de')


def default_language():
    """Idioma por omissão do painel: o escolhido ao criar o administrador ou na instalação (XDC_LANG). None em instalações antigas."""
    value = store.setting('panel:lang', None) or os.environ.get('XDC_LANG')
    return value if value in LANGUAGES else None


@app.get('/api/auth/status')
def auth_status(request: Request):
    token = hashlib.sha256(request.cookies.get('xdc_session', '').encode()).hexdigest()
    sessions = store.query('SELECT csrf FROM sessions WHERE token=? AND expires>?', (token, time.time()))
    peer = request.client.host if request.client else ''
    status = {'setup_required': not bool(store.query('SELECT id FROM users')), 'authenticated': bool(sessions), 'csrf': sessions[0]['csrf'] if sessions else None,
              'via_tunnel': is_loopback(peer), 'secure': request.url.scheme == 'https' or is_loopback(peer), 'tunnel_only': tunnel_only(), 'lang': default_language()}
    if not sessions:
        # Cloudflare Access: quem já passou o login da Cloudflare entra sem a palavra-passe do painel
        username, email = cfaccess.username_for(request.headers, request.cookies)
        users = store.query('SELECT id, username FROM users WHERE username=?', (username,)) if username else []
        if users:
            store.execute('UPDATE users SET last_login=? WHERE id=?', (time.time(), users[0]['id']))
            store.audit('session.login', f'{peer} (Cloudflare Access: {email})', actor=users[0]['username'])
            issued = session_response(request, users[0]['id'])
            csrf = json.loads(issued.body)['csrf']
            response = JSONResponse({**status, 'authenticated': True, 'csrf': csrf, 'sso': 'cloudflare'})
            response.headers.append('set-cookie', issued.headers['set-cookie'])
            return response
    return status


@app.post('/api/auth/setup')
def setup(data: Credentials, request: Request):
    throttle(request)
    with operation_lock:
        if store.query('SELECT id FROM users'):
            raise HTTPException(409, 'O administrador já foi criado.')
        path = store.DATA / 'setup-token'
        if not path.exists() or not hmac.compare_digest(data.setup_token, path.read_text().strip()):
            raise HTTPException(403, 'Token de instalação inválido. Consulta o ficheiro setup-token no servidor.')
        salt = secrets.token_hex(16)
        store.execute('INSERT INTO users(username,salt,password,role,created) VALUES (?,?,?,?,?)', (data.username, salt, store.password_hash(data.password, salt), 'admin', time.time()))
        path.unlink(missing_ok=True)
        if data.lang in LANGUAGES:
            store.set_setting('panel:lang', data.lang)
    store.audit('admin.created', data.username)
    return session_response(request, store.query('SELECT id FROM users WHERE username=?', (data.username,))[0]['id'])


LOGIN_FAILED_KEEP = 300       # por dia: chega para ver um ataque, sem lhe deixar encher a auditoria


def login_failed(request, username, reason):
    """Regista a entrada falhada. O nome só se escreve se a conta existir: há quem escreva a palavra-passe no campo do utilizador."""
    recent = store.query("SELECT COUNT(*) AS n FROM audit WHERE action='session.login.failed' AND time>?", (time.time() - 86400,))[0]['n']
    if recent < LOGIN_FAILED_KEEP:
        store.audit('session.login.failed', f'{client_address(request)} · {reason}', actor=username or '—')


def forgive(request, username):
    """Uma entrada certa não gasta tentativas."""
    for key in (client_address(request), 'user:' + username.lower()):
        if attempts.get(key):
            attempts[key].pop()


@app.post('/api/auth/login')
def login(data: Credentials, request: Request):
    throttle(request)
    throttle_key('user:' + data.username.lower(), 20)
    users = store.query('SELECT * FROM users WHERE username=?', (data.username,))
    salt = users[0]['salt'] if users else '00' * 16
    calculated = store.password_hash(data.password, salt)
    if not users or not hmac.compare_digest(calculated, users[0]['password']):
        login_failed(request, users[0]['username'] if users else None, 'palavra-passe errada' if users else 'utilizador desconhecido')
        raise HTTPException(401, 'Utilizador ou palavra-passe incorretos.')
    if users[0].get('totp_enabled') and not data.otp.strip():
        forgive(request, data.username)          # a palavra-passe está certa: falta só o código, não é uma tentativa falhada
        return JSONResponse({'detail': 'Indica o código de 6 dígitos da tua aplicação de autenticação.', 'otp_required': True}, status_code=401)
    if not accounts.verify_second_factor(users[0], data.otp):
        login_failed(request, users[0]['username'], 'código de verificação errado')
        return JSONResponse({'detail': 'Código de verificação incorreto.', 'otp_required': True}, status_code=401)
    forgive(request, data.username)
    store.execute('UPDATE users SET last_login=? WHERE id=?', (time.time(), users[0]['id']))
    store.audit('session.login', client_address(request), actor=users[0]['username'])
    return session_response(request, users[0]['id'])


@app.post('/api/auth/logout')
def logout(request: Request):
    store.execute('DELETE FROM sessions WHERE token=?', (hashlib.sha256(request.cookies.get('xdc_session', '').encode()).hexdigest(),))
    response = JSONResponse({'ok': True})
    response.delete_cookie('xdc_session')
    return response


def running_job(kind, states=('queued', 'running')):
    rows = store.query(f"SELECT id FROM jobs WHERE kind=? AND status IN ({','.join('?' * len(states))}) ORDER BY created DESC LIMIT 1", (kind, *states))
    return rows[0]['id'] if rows else None


def enqueue(kind, callback, unique=False):
    """`unique`: se a mesma operação já está em fila ou a correr, devolve-a em vez de a repetir. Com `'queued'` só conta a que ainda não
    começou: um push que chega durante uma publicação tem direito à sua, porque a que corre já descarregou o commit anterior."""
    if unique:
        existing = running_job(kind, ('queued',) if unique == 'queued' else ('queued', 'running'))
        if existing:
            return {'job_id': existing, 'existing': True}
    pending = store.query("SELECT id FROM jobs WHERE status IN ('queued','running')")
    if len(pending) >= 8:
        raise HTTPException(429, 'A fila de operações está cheia.')
    job_id = secrets.token_hex(8)
    store.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?)', (job_id, kind, 'queued', time.time(), None, ''))
    store.audit(kind, job_id)

    def worker():
        def log(message):
            store.execute('UPDATE jobs SET log=substr(log || ?, -120000) WHERE id=?', (str(message) + '\n', job_id))
        from . import deployhistory
        with operation_lock:
            if deployhistory.shutting_down.is_set():        # o painel vai reiniciar: fica na fila e o arranque seguinte trata dela
                return
            store.execute("UPDATE jobs SET status='running' WHERE id=?", (job_id,))
            began, error, info = time.time(), '', None
            try:
                output = callback(log)
                if output:
                    log(output)
                status = 'success'
            except Exception as exc:
                log(str(exc))
                if deployhistory.shutting_down.is_set():    # o systemd também matou os comandos da operação: foi interrompida, não falhou
                    log('Operação interrompida pelo reinício do painel.')
                    return
                status, error = 'failed', str(exc)
                try:
                    from . import explain
                    tail = (store.query('SELECT log FROM jobs WHERE id=?', (job_id,)) or [{'log': ''}])[0]['log'][-6000:]
                    info = explain.explain(str(exc), tail)
                    log(explain.block(info) if info else '\n✗ A operação falhou.\nO erro técnico acima indica o motivo; se não for claro, copia o log e partilha-o.')
                except Exception:
                    pass
            store.execute('UPDATE jobs SET status=?,finished=? WHERE id=?', (status, time.time(), job_id))
            store.audit(kind + '.' + status, job_id)
            from . import notify
            notify.job_finished(kind, status == 'success', time.time() - began, error, info)      # só escreve na fila: quem entrega é outra linha de execução
            try:
                from . import features
                features.invalidate()      # a operação mudou o servidor: o que estava em cache pode já não ser verdade
            except Exception:
                pass
    pool.submit(worker)
    return {'job_id': job_id}


# As listas vão sem o registo (chegava a 6 MB por resposta, de 5 em 5 s): o registo pede-se ao abrir a operação.
JOB_COLUMNS = 'id, kind, status, created, finished, LENGTH(log) AS size'


@app.get('/api/overview')
def overview():
    metric = latest or system.sample()
    return {'metrics': metric, 'host': system.host(), 'recommendations': system.recommendations(metric),
            'sites_count': len(store.sites()), 'jobs': store.query(f'SELECT {JOB_COLUMNS} FROM jobs ORDER BY created DESC LIMIT 5')}


def revision():
    """Muda sempre que o estado do GitHub, do painel ou das operações muda; o navegador compara-a e atualiza-se sozinho."""
    rows = store.query("SELECT key, value FROM settings WHERE key LIKE 'git:status:%' OR key IN ('panel:status','panel:dismissed') ORDER BY key")
    seen = []
    for r in rows:
        try:
            v = json.loads(r['value']) or {}
        except ValueError:
            v = {}
        seen.append((r['key'], (v.get('remote') or v.get('latest') or {}).get('sha') if isinstance(v, dict) else None, bool(v.get('behind') or v.get('available')) if isinstance(v, dict) else None, v.get('current') if isinstance(v, dict) else None))
    job = store.query('SELECT COUNT(*) AS n, MAX(finished) AS f, SUM(status IN (\'running\',\'queued\')) AS r FROM jobs')[0]
    sites = [(s['id'], s.get('commit'), s.get('status')) for s in store.sites()]
    return hashlib.sha1(json.dumps([seen, job, sites], default=str).encode()).hexdigest()[:12]


@app.get('/api/live')
def live():
    data = overview()
    data.update(processes=cached_processes[:10], processes_updated=processes_updated, sites=store.sites(), version=VERSION, rev=revision(),
                consumers={k: system.CONSUMERS[k][:5] for k in ('memory', 'cpu', 'io')}, build=asset_build())
    return data


@app.get('/api/stream')
async def stream(request: Request):
    async def events():
        yield 'retry: 1000\n\n'          # depois de um corte, o navegador volta a ligar-se em 1 s (e não nos ~3 s habituais)
        while not await request.is_disconnected():
            if vigil._session_from_vigil(request) and not vigil.session_allowed(request):
                yield 'event: vigil-denied\ndata: {}\n\n'
                return
            # Revalidate during long lived connections, including logout and expiry.
            token = hashlib.sha256(request.cookies.get('xdc_session', '').encode()).hexdigest()
            if not store.query('SELECT token FROM sessions WHERE token=? AND expires>?', (token, time.time())):
                yield 'event: expired\ndata: {}\n\n'
                return
            snapshot = await asyncio.to_thread(live)
            yield 'event: metrics\ndata: ' + json.dumps(snapshot, separators=(',', ':')) + '\n\n'
            try:                       # dorme 5 s, mas acorda logo quando o painel vai parar (ver `watch_shutdown`)
                await asyncio.wait_for(stopping.wait(), 5)
                return
            except asyncio.TimeoutError:
                pass
    return StreamingResponse(events(), media_type='text/event-stream', headers={'X-Accel-Buffering': 'no', 'Cache-Control': 'no-cache'})


@app.get('/api/metrics')
def metrics(hours: int = 1):
    hours = max(1, min(hours, 168))
    cached = history_cache.get(hours)
    if cached and time.monotonic() - cached[0] < 20:
        return cached[1]
    start = time.time() - hours * 3600
    # Preserve CPU troughs/peaks, memory and traffic peaks plus bucket endpoints.
    # Unlike stride sampling, this retains brief spikes over long windows.
    rows = store.query('''WITH window AS (
        SELECT *, CAST((time-?)/? AS INTEGER) AS bucket FROM metric_points WHERE time>=?
    ), chosen AS (
        SELECT MIN(time) AS time FROM window GROUP BY bucket
        UNION SELECT MAX(time) FROM window GROUP BY bucket
        UNION SELECT time FROM (SELECT time, MAX(cpu) FROM window GROUP BY bucket)
        UNION SELECT time FROM (SELECT time, MIN(cpu) FROM window GROUP BY bucket)
        UNION SELECT time FROM (SELECT time, MAX(memory) FROM window GROUP BY bucket)
        UNION SELECT time FROM (SELECT time, MAX(rx+tx) FROM window GROUP BY bucket)
        UNION SELECT time FROM (SELECT time, MAX(read+write) FROM window GROUP BY bucket)
    ) SELECT time,cpu,memory,disk,rx,tx,read,write FROM metric_points WHERE time IN (SELECT time FROM chosen) ORDER BY time''',
        (start, max(hours * 3600 / 120, 5), start))
    result = [{'time': r['time'], 'cpu': r['cpu'], 'memory': {'percent': r['memory']}, 'disk': {'percent': r['disk']},
               'network': {'rx': r['rx'], 'tx': r['tx']}, 'io': {'read': r['read'], 'write': r['write']}} for r in rows]
    history_cache[hours] = (time.monotonic(), result)
    return result


@app.get('/api/processes')
def processes():
    return cached_processes


@app.get('/api/consumers')
def consumers():
    """O que mais pesa no servidor, por aplicação: memória, CPU e disco (somando os processos com o mesmo nome),
    mais os serviços do systemd (que somam os filhos), os containers e quem tem mais ligações de rede."""
    from . import features, netsec
    out = {'time': system.CONSUMERS['time'], 'memory': system.CONSUMERS['memory'], 'cpu': system.CONSUMERS['cpu'], 'io': system.CONSUMERS['io'],
           'services': [], 'containers': [], 'network': []}
    try:
        rows = [s for s in features.cached('services', 5, features.services_detail) if s.get('memory')]
        out['services'] = [{'name': s['name'].removesuffix('.service'), 'memory': s['memory'], 'active': s.get('active')} for s in sorted(rows, key=lambda s: s['memory'], reverse=True)[:8]]
    except Exception:
        pass
    try:
        stats = features.docker_stats()
        def pct(value):
            try:
                return float(str(value).rstrip('%'))
            except ValueError:
                return 0.0
        out['containers'] = [{'name': s.get('Name', '?'), 'cpu': pct(s.get('CPUPerc')), 'memory': s.get('MemUsage', '').split('/')[0].strip(), 'memory_percent': pct(s.get('MemPerc'))}
                             for s in sorted(stats, key=lambda s: pct(s.get('MemPerc')), reverse=True)[:8]]
    except Exception:
        pass
    try:
        conns = netsec.connections()
        counts = {}
        for c in conns['connections']:
            counts.setdefault(c['process'], [0, 0])
            counts[c['process']][0] += 1
            counts[c['process']][1] += 1 if c['external'] else 0
        out['network'] = [{'name': k, 'connections': v[0], 'external': v[1]} for k, v in sorted(counts.items(), key=lambda kv: kv[1][0], reverse=True)[:8]]
    except Exception:
        pass
    return out


@app.get('/api/processes/{pid}')
def process_detail(pid: int):
    return system.process_detail(pid)


@app.get('/api/system')
def system_details():
    data = system.details()
    if latest.get('per_cpu'):
        # Reuse the collector's 5 s window: a second percpu caller would measure a near-zero interval.
        data = {**data, 'cpu': {**data['cpu'], 'per_cpu': latest['per_cpu']}}
    return {**data, 'host': system.host(), 'version': VERSION}


@app.get('/api/services')
def services():
    return {'services': system.services(), 'catalog': list(system.PACKAGES), 'capabilities': system.capabilities()}


@app.get('/api/packages')
def packages():
    """Estado do catálogo: instalado, removível e operação em curso (para o cartão mostrar «A instalar…»)."""
    status = system.package_status()
    jobs = {}
    for row in store.query("SELECT id, kind, status, created FROM jobs WHERE kind LIKE 'package.%' AND status IN ('queued','running')"):
        parts = row['kind'].split('.')
        if len(parts) == 3:
            jobs[parts[2]] = {'id': row['id'], 'action': parts[1], 'status': row['status'], 'created': row['created']}
    for name, item in status.items():
        item['job'] = jobs.get(name)
    return {'packages': status, 'web_ports_taken': system.web_ports_taken() if system.LINUX else None}


@app.post('/api/services/{name}/{action}')
def service_action(name: str, action: str):
    return enqueue(f'service.{name}.{action}', lambda log: system.service_action(name, action))


@app.post('/api/packages/{name}')
def install(name: str, force: bool = False):
    if name not in system.PACKAGES:
        raise HTTPException(400, 'Pacote não suportado.')
    if name == 'nginx' and system.LINUX and not force:
        owner = system.web_ports_taken()
        if owner:
            raise HTTPException(409, f'As portas 80/443 já estão ocupadas por «{owner}» (por exemplo um proxy no Docker). Um Nginx do sistema não conseguiria arrancar nessas portas.')

    def perform(log):
        from . import features
        try:
            return system.install(name, log)
        finally:
            features._cache.pop('services', None)
    return enqueue(f'package.install.{name}', perform, unique=True)


@app.delete('/api/packages/{name}')
def remove_package(name: str):
    if name not in system.REMOVABLE:
        raise HTTPException(400, 'Este componente não pode ser removido pelo painel.')
    system.require_linux()

    def perform(log):
        from . import features
        try:
            return system.uninstall(name, log)
        finally:
            features._cache.pop('services', None)
    return enqueue(f'package.remove.{name}', perform, unique=True)


class SiteConfig(BaseModel):
    id: str
    name: str = Field(min_length=1, max_length=80)
    domain: str = ''
    repository: str = ''
    source: str = 'git'
    access: str = 'domain'
    ip_port: int | None = None
    branch: str = 'main'
    runtime: str = 'static'
    port: int = 3000
    public_dir: str = '.'
    build: str = 'none'
    php_socket: str = '/run/php/php8.3-fpm.sock'
    credential: str | None = None
    auto_deploy: bool = False
    start_command: str = ''
    compose_file: str = 'docker-compose.yml'
    components: list[dict] = Field(default_factory=list, max_length=4)


def ports_conflict(config, others):
    """Primeira porta pedida que já está reservada por outro site."""
    wanted = [*deploy.ports(config), *([config['ip_port']] if config.get('access') == 'ip' else [])]
    if len(wanted) != len(set(wanted)):
        return wanted[0]
    taken = set()
    for site in others:
        taken.update(deploy.ports(site))
        if site.get('ip_port'):
            taken.add(site['ip_port'])
    return next((p for p in wanted if p in taken), None)


@app.get('/api/sites')
def sites():
    from . import zones
    rows = [{**s, 'git': store.setting(f"git:status:site:{s['id']}"), 'linked': zones.linked_hosts(s['id'])} for s in store.sites()]
    found = discovery.snapshot()
    return {'sites': rows, 'nginx': system.nginx_inventory(), 'root': str(deploy.ROOT),
            'detected': [a for a in found['apps'] if not a['managed']], 'services': found['services'], 'proxies': found['proxies']}


@app.post('/api/sites')
def create_site(data: SiteConfig):
    config = deploy.validate(data.model_dump())
    with operation_lock:
        panel_port = int(os.environ.get('XDC_PORT', '8095'))
        if panel_port in [config.get('ip_port') if config['access'] == 'ip' else None, *deploy.ports(config)]:
            raise HTTPException(409, 'Essa porta é a do painel. Escolhe outra.')
        for site in store.sites():
            if site['id'] == config['id'] or (config['access'] == 'domain' and site.get('domain') == config['domain']):
                raise HTTPException(409, 'Já existe um site com esta pasta ou domínio.')
        busy = ports_conflict(config, store.sites())
        if busy:
            raise HTTPException(409, f'A porta {busy} já está reservada para outro site ou componente.')
        if system.LINUX:
            for port in [*deploy.ports(config), *([config['ip_port']] if config['access'] == 'ip' else [])]:
                owner = system.port_owner(port)
                if owner:
                    raise HTTPException(409, f'A porta {port} já está ocupada neste servidor por «{owner}». Escolhe outra.')
        config.update(status='pending', created_at=time.time())
        store.save_site(config)
    store.audit('site.created', config['id'])
    return config


@app.get('/api/sites/{site_id}')
def site_detail(site_id: str):
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    from . import fwaccess, zones
    from . import tunnel
    return {'site': {**site, 'linked': zones.linked_hosts(site_id)}, 'metrics': deploy.site_metrics(site), 'nginx': deploy.nginx_text(site), 'firewall': fwaccess.site_firewall(site), 'addresses': tunnel.site_addresses(site),
            'webhook_enabled': bool(store.setting('hook:' + site_id)), 'git': store.setting(f'git:status:site:{site_id}'),
            'jobs': store.query(f'SELECT {JOB_COLUMNS} FROM jobs WHERE kind LIKE ? ORDER BY created DESC LIMIT 15', ('site.' + site_id + '.%',))}


class AccessIn(BaseModel):
    access: str
    domain: str = ''
    ip_port: int | None = None


@app.post('/api/sites/{site_id}/access')
def change_access(site_id: str, data: AccessIn):
    """Muda a forma de aceder ao site (domínio ou IP:porta) sem perder ficheiros nem releases."""
    with operation_lock:
        site = store.site(site_id)
        if not site:
            raise HTTPException(404, 'Site não encontrado.')
        cfg = {**site, 'access': data.access, 'domain': data.domain.strip().lower() if data.access == 'domain' else '', 'ip_port': data.ip_port if data.access == 'ip' else None}
        deploy.validate(cfg)
        panel_port = int(os.environ.get('XDC_PORT', '8095'))
        if cfg['access'] == 'ip' and cfg['ip_port'] == panel_port:
            raise HTTPException(409, 'Essa porta é a do painel. Escolhe outra.')
        for other in store.sites():
            if other['id'] == site_id:
                continue
            if cfg['access'] == 'domain' and other.get('domain') == cfg['domain']:
                raise HTTPException(409, 'Esse domínio já está a ser usado por outro site.')
            if cfg['access'] == 'ip' and (other.get('ip_port') == cfg['ip_port'] or cfg['ip_port'] in deploy.ports(other)):
                raise HTTPException(409, 'Essa porta já está a ser usada por outro site.')
        store.save_site(cfg)
    store.audit('site.access', f"{site_id} · {cfg['access']} · {cfg['domain'] or cfg['ip_port']}")
    if not cfg.get('deployed_at'):
        return {'ok': True, 'site': cfg, 'applied': False}
    def apply(log):
        from . import fwaccess
        deploy.rewrite_nginx(cfg)
        # as regras que o painel abriu para o endereço antigo deixam de fazer sentido
        current = store.site(site_id) or cfg
        current['fw_opened'] = fwaccess.close_site_ports(current, log, keep=fwaccess.required_ports(current))
        store.save_site(current)
        log('Acesso atualizado.')
    job = enqueue(f'site.{site_id}.access', apply)
    return {'ok': True, 'site': cfg, 'applied': True, **job}


class RoutesIn(BaseModel):
    routes: list[dict] = Field(default_factory=list, max_length=10)


@app.post('/api/sites/{site_id}/routes')
def change_routes(site_id: str, data: RoutesIn):
    """Caminhos deste site servidos por outro projeto do servidor, p.ex. /api → a API (que fica só interna, sem endereço próprio)."""
    with operation_lock:
        site = store.site(site_id)
        if not site:
            raise HTTPException(404, 'Site não encontrado.')
        if site.get('access') == 'internal':
            raise HTTPException(409, 'Um projeto só interno não tem endereço: os caminhos configuram-se no site público.')
        routes = deploy.clean_routes(data.routes, site_id)
        for route in routes:
            target = store.site(route['site'])
            if not target:
                raise HTTPException(404, f"O projeto «{route['site']}» não existe.")
            if not deploy.ports(target):
                raise HTTPException(409, f"«{route['site']}» não tem processo próprio (é estático ou PHP): não pode servir um caminho.")
            if any(r.get('site') == site_id for r in target.get('routes') or []):
                raise HTTPException(409, f"«{route['site']}» já encaminha caminhos para este site: assim ficavam em ciclo.")
        site['routes'] = routes
        store.save_site(site)
    store.audit('site.routes', f"{site_id} · " + (', '.join(f"{r['path']}→{r['site']}" for r in routes) or 'nenhum'))
    if not site.get('deployed_at'):
        return {'ok': True, 'site': site, 'applied': False}

    def apply(log):
        deploy.rewrite_nginx(store.site(site_id) or site)
        log('Caminhos atualizados: ' + (', '.join(f"{r['path']} → {r['site']}" for r in routes) or 'nenhum') + '.')
    return {'ok': True, 'site': site, 'applied': True, **enqueue(f'site.{site_id}.routes', apply)}


def _actor(request):
    try:
        return (accounts.current_user(request) or {}).get('username') or ''
    except Exception:
        return ''


@app.post('/api/sites/{site_id}/deploy')
def deploy_site(site_id: str, request: Request):
    if not store.site(site_id):
        raise HTTPException(404, 'Site não encontrado.')
    from . import deployhistory
    return deployhistory.queue(enqueue, f'site.{site_id}.deploy', site_id, 'deploy', lambda log: deploy.deploy(site_id, log), _actor(request), unique=True)


@app.delete('/api/sites/{site_id}')
def delete_site(site_id: str, files: bool = False):
    """Remove o site: serviços, containers, virtual hosts e domínios ligados. Os ficheiros só são apagados se pedido."""
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    if running_job(f'site.{site_id}.deploy'):
        raise HTTPException(409, 'Há uma publicação em curso para este site. Espera que termine.')
    if site.get('deployed_at'):
        system.require_linux()
    linked = [r['name'] for r in store.query('SELECT name, config FROM domains') if json.loads(r['config']).get('site') == site_id and json.loads(r['config']).get('kind') == 'subdomain']
    if linked:
        raise HTTPException(409, 'Elimina primeiro os subdomínios que apontam para este site: ' + ', '.join(linked))
    routed = [o['id'] for o in store.sites() if o['id'] != site_id and any(r.get('site') == site_id for r in o.get('routes') or [])]
    if routed:
        raise HTTPException(409, 'Outros projetos encaminham caminhos para este (' + ', '.join(routed) + '): retira primeiro esses caminhos.')
    store.audit('site.delete', site_id + (' · ficheiros' if files else ''))

    def remove(log):
        deploy.remove(site_id, files, log)
        from . import devaccess, offline
        offline.cleanup(site_id)
        devaccess.disable(site_id)
        from . import deployhistory, favicons
        favicons.forget(site_id)
        deployhistory.forget(site_id)
    return enqueue(f'site.{site_id}.delete', remove, unique=True)


@app.post('/api/sites/{site_id}/rollback')
def rollback_site(site_id: str, request: Request):
    if not store.site(site_id):
        raise HTTPException(404, 'Site não encontrado.')
    from . import deployhistory
    return deployhistory.queue(enqueue, f'site.{site_id}.rollback', site_id, 'rollback', lambda log: deploy.rollback(site_id, log), _actor(request))


class TLSConfig(BaseModel):
    email: str


@app.post('/api/sites/{site_id}/tls')
def tls(site_id: str, data: TLSConfig):
    return enqueue(f'site.{site_id}.tls', lambda log: deploy.tls(site_id, data.email))


@app.post('/api/sites/{site_id}/webhook')
def webhook_setup(site_id: str):
    if not store.site(site_id):
        raise HTTPException(404, 'Site não encontrado.')
    secret = secrets.token_urlsafe(40)
    store.set_setting('hook:' + site_id, secret)
    store.audit('webhook.rotated', site_id)
    return {'secret': secret, 'path': '/api/hooks/' + site_id}


@app.post('/api/hooks/{site_id}')
async def webhook(site_id: str, request: Request):
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 1024 * 1024:
            raise HTTPException(413, 'Payload demasiado grande.')
    secret = store.setting('hook:' + site_id)
    expected = 'sha256=' + hmac.new((secret or '').encode(), bytes(body), hashlib.sha256).hexdigest()
    if not secret or not hmac.compare_digest(expected, request.headers.get('x-hub-signature-256', '')):
        raise HTTPException(403, 'Assinatura inválida.')
    if request.headers.get('x-github-event') == 'ping':
        return {'ok': True}
    if request.headers.get('x-github-event') != 'push':
        return {'ignored': True}
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(400, 'JSON inválido.')
    site = store.site(site_id)
    if not site or payload.get('ref') != 'refs/heads/' + site['branch'] or payload.get('deleted'):
        return {'ignored': True}
    delivery = request.headers.get('x-github-delivery', '')
    if not re.fullmatch(r'[A-Za-z0-9-]{1,100}', delivery):
        raise HTTPException(400, 'Delivery ID inválido.')
    with store.connect() as db:
        key = 'delivery:' + delivery
        try:
            db.execute('INSERT INTO settings VALUES (?,?)', (key, json.dumps(time.time())))
        except Exception:
            raise HTTPException(409, 'Evento já recebido.')
    from . import deployhistory
    pusher = (payload.get('pusher') or {}).get('name') or (payload.get('sender') or {}).get('login') or 'GitHub'
    return deployhistory.queue(enqueue, f'site.{site_id}.deploy', site_id, 'webhook', lambda log: deploy.deploy(site_id, log), str(pusher)[:60], unique='queued')


@app.get('/api/databases')
def databases():
    return {'databases': system.databases(), 'backups': backup_list()}


def backup_list():
    root = store.DATA / 'backups'
    return [{'name': p.name, 'size': p.stat().st_size, 'created': p.stat().st_mtime} for p in sorted(root.glob('*.sql'), reverse=True)] if root.exists() else []


class BackupRequest(BaseModel):
    engine: str
    name: str
    container: str | None = None


@app.post('/api/backups')
def backup(data: BackupRequest):
    system.require_linux()
    if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_-]{0,62}', data.name):
        raise HTTPException(400, 'Nome de base de dados não suportado para backup.')
    database = next((d for d in system.databases() if d.get('name') == data.name and d['engine'] == data.engine and d.get('container') == data.container), None)
    if not database:
        raise HTTPException(404, 'Base de dados não encontrada.')

    # a mesma cópia que a agenda faz: só essa se repõe por cima de uma base que já tem tabelas
    return enqueue('database.backup.' + data.name, lambda log: backups.dump(data.engine, data.name, data.container, database.get('user'), log=log))


@app.get('/api/backups/{name}')
def download_backup(name: str):
    if name not in {b['name'] for b in backup_list()}:
        raise HTTPException(404, 'Backup não encontrado.')
    return FileResponse(store.DATA / 'backups' / name, filename=name, media_type='application/sql')


@app.get('/api/network')
def network():
    firewall = None
    if system.LINUX and shutil.which('ufw'):
        firewall = system.run(['ufw', 'status', 'verbose'], check=False)
    elif system.LINUX and shutil.which('firewall-cmd'):
        firewall = system.run(['firewall-cmd', '--list-all'], check=False)
    return {'addresses': system.host()['addresses'], 'nginx': system.nginx_inventory(), 'firewall': firewall,
            'cloudflare_configured': bool(store.setting('cloudflare_token')), 'zone_id': store.setting('cloudflare_zone', '')}


class CloudflareConfig(BaseModel):
    token: str = Field(min_length=20, max_length=300)
    zone_id: str = Field(pattern=r'^[a-f0-9]{32}$')


@app.post('/api/cloudflare/config')
async def cloudflare_config(data: CloudflareConfig):
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(f'https://api.cloudflare.com/client/v4/zones/{data.zone_id}', headers={'Authorization': 'Bearer ' + data.token})
        payload = response.json()
        if not response.is_success or not payload.get('success'):
            raise HTTPException(400, 'Não foi possível validar o token e a zona Cloudflare.')
    store.set_setting('cloudflare_token', data.token)
    store.set_setting('cloudflare_zone', data.zone_id)
    store.audit('cloudflare.configured', data.zone_id)
    return {'ok': True}


class DNSRecord(BaseModel):
    name: str
    content: str
    type: str = 'A'
    proxied: bool = False


@app.api_route('/api/cloudflare/records', methods=['GET', 'POST'])
async def cloudflare_records(request: Request):
    token, zone = store.setting('cloudflare_token'), store.setting('cloudflare_zone')
    if not token or not zone:
        raise HTTPException(409, 'Configura primeiro a integração Cloudflare.')
    url = f'https://api.cloudflare.com/client/v4/zones/{zone}/dns_records'
    async with httpx.AsyncClient(timeout=20) as client:
        headers = {'Authorization': 'Bearer ' + token}
        if request.method == 'GET':
            response = await client.get(url, headers=headers, params={'per_page': 100})
        else:
            import ipaddress
            data = DNSRecord.model_validate(await request.json())
            if data.type not in {'A', 'AAAA', 'CNAME'} or not deploy.DOMAIN.fullmatch(data.name):
                raise HTTPException(400, 'Só são permitidos registos A, AAAA e CNAME com domínio válido.')
            if data.type in {'A', 'AAAA'}:
                ip = ipaddress.ip_address(data.content)
                if ip.version != (4 if data.type == 'A' else 6):
                    raise HTTPException(400, 'Endereço incompatível com o tipo de registo.')
            elif not deploy.DOMAIN.fullmatch(data.content):
                raise HTTPException(400, 'Destino CNAME inválido.')
            response = await client.post(url, headers=headers, json={**data.model_dump(), 'ttl': 1})
            store.audit('dns.created', data.name)
        payload = response.json()
        if not response.is_success or not payload.get('success'):
            raise HTTPException(400, 'A Cloudflare recusou a operação. Verifica a zona, os registos existentes e as permissões do token.')
        return payload['result']


@app.get('/api/containers')
def containers():
    return {'installed': bool(shutil.which('docker')), 'containers': system.containers()}


@app.get('/api/containers/{container_id}')
def container_detail(container_id: str):
    return system.container_detail(container_id)


@app.post('/api/containers/{container_id}/{action}')
def container_action(container_id: str, action: str):
    return enqueue(f'container.{container_id}.{action}', lambda log: system.container_action(container_id, action))


class SiteUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    repository: str
    branch: str
    build: str
    credential: str | None = None
    auto_deploy: bool | None = None
    runtime: str | None = Field(default=None, pattern=r'^(static|node)$')
    public_dir: str | None = Field(default=None, max_length=120)


@app.patch('/api/sites/{site_id}')
def update_site(site_id: str, data: SiteUpdate):
    with operation_lock:
        site = store.site(site_id)
        if not site:
            raise HTTPException(404, 'Site não encontrado.')
        previous = site.get('runtime')
        if data.runtime and data.runtime != previous and (previous not in ('static', 'node') or site.get('source') == 'manual'):
            raise HTTPException(400, 'Só é possível trocar entre «Site estático» e «Node.js» em projetos com repositório.')
        site.update({k: v for k, v in data.model_dump().items() if v is not None or k == 'credential'})
        if site.get('runtime') == 'node' and previous != 'node':
            site['public_dir'], site['port'] = '.', deploy.free_port(site)
        deploy.validate(site)
        store.save_site(site)
    store.audit('site.updated', site_id)
    return site


class ReleaseCommandIn(BaseModel):
    command: str = Field('', max_length=400)
    timeout: int = Field(300, ge=deploy.RELEASE_TIMEOUT[0], le=deploy.RELEASE_TIMEOUT[1])


@app.post('/api/sites/{site_id}/release-command')
def site_release_command(site_id: str, data: ReleaseCommandIn):
    """Comando de publicação: corre na versão nova antes de ela entrar no ar (migrações). Vazio desliga."""
    command = data.command.strip()
    if command and not deploy.START_COMMAND.fullmatch(command):
        raise HTTPException(400, 'Comando inválido: só programa e argumentos simples (letras, números e . / _ - : = $ @ ,), até 12 argumentos.')
    with operation_lock:
        site = store.site(site_id)
        if not site:
            raise HTTPException(404, 'Site não encontrado.')
        if site.get('runtime') == 'static':
            raise HTTPException(400, 'Sites estáticos não têm processo nem base de dados: não há nada para correr antes de publicar.')
        site['release_command'], site['release_timeout'] = command, data.timeout
        store.save_site(site)
    store.audit('site.release_command', f"{site_id} · {command or 'desligado'}")
    return {'ok': True, 'release_command': command, 'release_timeout': data.timeout}


class LimitsIn(BaseModel):
    memory_mb: int | None = Field(None, ge=64)       # vazio: volta ao limite automático
    cpu: int | None = Field(None, ge=10)             # 100 = um núcleo inteiro


@app.get('/api/sites/{site_id}/limits')
def site_limits_get(site_id: str):
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    memory, cores = deploy.machine_size()
    return {'limits': deploy.limits(site), 'chosen': site.get('limits') or {}, 'default': deploy.default_limits(), 'machine': {'memory_mb': memory, 'cores': cores},
            'applies': site.get('runtime') in deploy.LIMITED}


@app.post('/api/sites/{site_id}/limits')
def site_limits(site_id: str, data: LimitsIn):
    """Memória e CPU que este projeto pode usar. Entra já, com um reinício; antes da primeira publicação fica só guardado."""
    memory, cores = deploy.machine_size()
    if data.memory_mb and data.memory_mb > memory:
        raise HTTPException(400, f'Este servidor tem {memory} MB de memória. Escolhe um limite igual ou menor.')
    if data.cpu and data.cpu > cores * 100:
        raise HTTPException(400, f'Este servidor tem {cores} núcleos. Escolhe um limite igual ou menor.')
    with operation_lock:
        site = store.site(site_id)
        if not site:
            raise HTTPException(404, 'Site não encontrado.')
        if site.get('runtime') not in deploy.LIMITED:
            raise HTTPException(400, 'Este tipo de projeto não tem um processo próprio gerido pelo painel: não há limite para aplicar.')
        before = site.get('limits') or {}
        site['limits'] = {k: v for k, v in (('memory_mb', data.memory_mb), ('cpu', data.cpu)) if v}
        store.save_site(site)
    store.audit('site.limits', f"{site_id} · {data.memory_mb or 'auto'} MB · {data.cpu or 'auto'}%")

    def perform(log):
        try:
            deploy.restart(store.site(site_id) or site, log)
        except Exception:
            fresh = store.site(site_id)
            if fresh:                  # não arrancou com este limite: volta o anterior, para o site não ficar em baixo
                log('O projeto não arrancou com este limite. A repor o anterior…')
                fresh['limits'] = before
                store.save_site(fresh)
                deploy.restart(fresh, log)
            raise
    job = enqueue(f'site.{site_id}.limits', perform) if site.get('deployed_at') and system.LINUX else None
    return {'ok': True, 'limits': deploy.limits(site), 'job': job}


class SiteEnvironment(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)
    mode: str = Field(default='replace', pattern=r'^(replace|merge)$')
    remove: list[str] = Field(default_factory=list, max_length=200)
    dotenv: str = Field(default='', max_length=200_000)        # um .env colado ou lido de um ficheiro
    generate: dict[str, str] = Field(default_factory=dict)     # segredos criados no servidor: {NOME: hex32|password|base64}
    restart: bool = False


@app.get('/api/sites/{site_id}/environment')
def environment(site_id: str, request: Request):
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    role = (accounts.current_user(request) or {}).get('role') or 'admin'
    rows = deploy.environment_list(site)
    # só os nomes; os valores do ficheiro só saem por /reveal (pedido explícito, auditado, só administradores)
    return {'keys': [r['name'] for r in rows if r['in_file'] and not r['managed']], 'variables': rows, 'can_reveal': role == 'admin',
            'can_edit': role != 'viewer', 'runtime': site.get('runtime')}


@app.post('/api/sites/{site_id}/restart')
def site_restart(site_id: str):
    """Reinicia o projeto sem voltar a construir (para carregar variáveis guardadas com «Reiniciar depois»)."""
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    store.audit('site.restarted', site_id)
    return enqueue(f'site.{site_id}.restart', lambda log: deploy.restart(store.site(site_id) or site, log), unique=True)


class EnvironmentReveal(BaseModel):
    names: list[str] = Field(default_factory=list, max_length=envfile.LIMIT)
    all: bool = False


@app.post('/api/sites/{site_id}/environment/reveal')
def environment_reveal(site_id: str, data: EnvironmentReveal, request: Request):
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    user = accounts.current_user(request) or {}
    if (user.get('role') or 'admin') != 'admin':
        raise HTTPException(403, 'Só administradores podem ver os valores das variáveis.')
    values = deploy.environment(site)
    names = list(values) if data.all else [n for n in data.names if n in values]
    store.audit('site.environment.revealed', f"{site_id} · {'todas' if data.all else ', '.join(names)[:300]}", actor=user.get('username') or 'admin')
    return JSONResponse({'values': {n: values[n] for n in names}}, headers={'Cache-Control': 'no-store'})


@app.post('/api/sites/{site_id}/environment')
def environment_save(site_id: str, data: SiteEnvironment):
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    with operation_lock:
        saved = deploy.save_environment(site, data.values, data.mode, data.remove, data.dotenv, data.generate)
    store.audit('site.environment.updated', site_id)
    job = enqueue(f'site.{site_id}.restart', lambda log: deploy.restart(store.site(site_id) or site, log), unique=True) if data.restart else {}
    return {'ok': True, **saved, **job}


@app.get('/api/sites/{site_id}/environment/export')
def environment_export(site_id: str, request: Request):
    """O `.env` do projeto como ficheiro, com os valores. Só administradores; fica no registo de auditoria."""
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    user = accounts.current_user(request) or {}
    if (user.get('role') or 'admin') != 'admin':
        raise HTTPException(403, 'Só administradores podem exportar as variáveis com os valores.')
    values = deploy.environment(site)
    store.audit('site.environment.exported', f'{site_id} · {len(values)} variáveis', actor=user.get('username') or 'admin')
    text = f"# {site['name']} ({site_id}) · exportado do Keel em {time.strftime('%Y-%m-%d %H:%M')}\n# Contém segredos: guarda-o num local seguro e não o envies para o Git.\n"
    text += ''.join(envfile.line(k, v) + '\n' for k, v in values.items())
    return Response(text, media_type='text/plain; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{site_id}.env"', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})


class EnvironmentDiff(BaseModel):
    dotenv: str = Field(max_length=200_000)


@app.post('/api/sites/{site_id}/environment/diff')
def environment_diff(site_id: str, data: EnvironmentDiff):
    """O que um .env colado ou carregado vai mudar, antes de aplicar: novas, alteradas, iguais e ignoradas (geridas pelo painel).
    Só nomes: os valores atuais não saem do servidor."""
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    try:
        incoming = envfile.parse(data.dotenv)
        for name, value in incoming.items():
            if not envfile.managed(name):
                envfile.check(name, value)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    current = deploy.environment(site)
    out = {'add': [], 'change': [], 'same': [], 'skipped': [], 'empty': []}
    for name, value in incoming.items():
        if envfile.managed(name):
            out['skipped'].append(name)
            continue
        out['add' if name not in current else 'same' if current[name] == value else 'change'].append(name)
        if not value:
            out['empty'].append(name)
    out['kept'] = [k for k in current if k not in incoming and not envfile.managed(k)]
    return out


@app.get('/api/sites/{site_id}/files')
def site_files(site_id: str, path: str = ''):
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    return deploy.browse(site, path)


@app.get('/api/jobs')
def jobs(request: Request):
    # a página pergunta de 5 em 5 s: vai só a lista, sem os registos, e nem isso quando nada mudou (304)
    rows = store.query(f'SELECT {JOB_COLUMNS} FROM jobs ORDER BY created DESC LIMIT 100')
    etag = '"' + hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()[:24] + '"'
    if request.headers.get('if-none-match') == etag:
        return Response(status_code=304, headers={'ETag': etag})
    return JSONResponse(rows, headers={'ETag': etag})


@app.get('/api/jobs/{job_id}')
def job_detail(job_id: str):
    """Uma operação com o registo completo (o que se vê ao abri-la)."""
    rows = store.query('SELECT * FROM jobs WHERE id=?', (job_id,))
    if not rows:
        raise HTTPException(404, 'Operação não encontrada.')
    return rows[0]


@app.get('/api/audit')
def audit(request: Request):
    user = accounts.current_user(request) or {}
    rows = store.query('SELECT * FROM audit ORDER BY id DESC LIMIT 200')
    if user.get('role') != 'admin':
        for row in rows:
            if row['action'] == 'vigil.tunnel.denied':
                row['detail'] = ''
    return rows


def _csv_cell(value):
    """Células que começam por = + - @ seriam fórmulas no Excel/Calc (CSV injection): ficam como texto."""
    text = '' if value is None else str(value)
    return "'" + text if text[:1] in {'=', '+', '-', '@', '\t', '\r'} else text


@app.get('/api/audit/export')
def audit_export(format: str = 'csv'):
    """Exporta o registo de auditoria completo (até 100 000 linhas) para guardar fora do servidor. Só administradores."""
    import csv
    import io
    rows = store.query('SELECT time, actor, action, detail FROM audit ORDER BY id DESC LIMIT 100000')
    stamp = time.strftime('%Y%m%d')
    if format == 'json':
        return JSONResponse(rows, headers={'Content-Disposition': f'attachment; filename="xdc-audit-{stamp}.json"', 'Cache-Control': 'no-store'})
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(['time_utc', 'actor', 'action', 'detail'])
    for r in rows:
        writer.writerow([time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(r['time'] or 0)), _csv_cell(r['actor']), _csv_cell(r['action']), _csv_cell(r['detail'])])
    return Response('﻿' + buffer.getvalue(), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="xdc-audit-{stamp}.csv"', 'Cache-Control': 'no-store'})


@app.get('/api/logs')
def logs(service: str = 'nginx'):
    if not system.manageable(service):
        raise HTTPException(400, 'Serviço não permitido.')
    if not system.capabilities()['systemd']:
        return {'log': 'O journal fica disponível num servidor Linux com systemd.'}
    return {'log': system.run(['journalctl', '-u', service, '-n', '150', '--no-pager', '-o', 'short-iso'], check=False)}


from . import apis, features, panel, zones  # noqa: E402  (registers the feature routers)
from . import adopt, alerts, backupconnect, backups, backupsets, catalog, containers, dbexplorer, dbusers, files, fwaccess, githublink, hardware, netsec, ops, routing, snapshots, terminal  # noqa: E402
from . import cfmanage, cfsecurity, dbhub, discovery, links, netquality, previews, projectdb, siteanalytics, tunnel  # noqa: E402
from . import heartbeat, localdns, offline, readiness, restoretest  # noqa: E402
from . import dbproject, pgmigrate, pgserver  # noqa: E402  (PostgreSQL: servidor, bases de projetos, migração MariaDB → PostgreSQL)
app.include_router(devaccess.router)   # acesso de desenvolvimento aos sites «Em desenvolvimento» (senha por site)
for module in (pgserver, dbproject, pgmigrate):
    app.include_router(module.router)
for module in (offline, readiness, localdns, heartbeat, restoretest, netquality, siteanalytics, previews, dbhub, cfmanage, cfsecurity, links, projectdb, tunnel, features, apis, zones, panel, accounts, netsec, adopt, alerts, backups, backupsets, backupconnect, containers, dbexplorer, dbusers, files, fwaccess, hardware, githublink, terminal, ops, routing, snapshots, discovery, catalog):
    app.include_router(module.router)
from . import healthmonitor, siteaudit  # noqa: E402  (monitorização e segurança por projeto)
app.include_router(healthmonitor.router)
app.include_router(siteaudit.router)
from . import appmetrics, schedules  # noqa: E402  (métricas ao longo do tempo e tarefas agendadas por projeto)
app.include_router(appmetrics.router)
app.include_router(schedules.router)
from . import staging  # noqa: E402  (pré-visualizações: links temporários e publicações em staging)
app.include_router(staging.router)
from . import deployhistory, favicons  # noqa: E402  (favicon de cada projeto; histórico de publicações)
app.include_router(favicons.router)
app.include_router(deployhistory.router)
from . import privateaccess  # noqa: E402  (acesso privado: fora dos caminhos públicos, só pelo túnel)
app.include_router(privateaccess.router)
from . import notify, statusstrip  # noqa: E402  (0.9: faixa «Estado do servidor» da Visão geral)
app.include_router(statusstrip.router)
app.include_router(notify.router)       # webhooks: Discord, Slack, Teams, ntfy, Gotify e genérico
app.include_router(vigil.router)   # aplicação Vigil: emparelhamento por código QR e API assinada (docs/vigil-pairing.md)
app.include_router(privatenet.router)   # rede privada do servidor (Tailscale e outras): acesso ao painel e à Vigil
from . import visitstats, turn  # noqa: E402
app.include_router(visitstats.router)
from . import restart  # noqa: E402  (0.9.3: reinício seguro com backup, drenagem e verificação)
app.include_router(restart.router)
from . import mail  # noqa: E402  (e-mail automático: API pública /api/mail/v1 e páginas do painel; docs/mail.md)
app.include_router(mail.public)
app.include_router(mail.router)
app.include_router(turn.router)
from . import netfailover  # noqa: E402
app.include_router(netfailover.router)   # várias ligações com failover automático (cabo, Wi-Fi, modem 4G/5G)
netfailover.start()                      # monitor em segundo plano (só Linux; inativo enquanto estiver desligado nas definições)

app.mount('/assets', StaticFiles(directory=WEB), name='assets')


@app.get('/')
def index(request: Request):
    from fastapi.responses import HTMLResponse
    html = (WEB / 'index.html').read_text(encoding='utf-8')
    if vigil.request_uses_tunnel(request):
        html = html.replace('</head>', '<meta name="vigil-tunnel-session" content="1"></head>', 1)
    return HTMLResponse(html.replace(f'?v={VERSION}"', f'?v={asset_build()}"'))


app.add_middleware(Compress)


class TrustedProxy:
    """XDC_TRUSTED_PROXY=cloudflare: o painel está atrás de um Cloudflare Tunnel (cloudflared na própria máquina).
    Sem isto todos os pedidos da internet chegariam de 127.0.0.1: passariam por «túnel SSH», partilhariam o limite de
    tentativas de login e a auditoria registaria 127.0.0.1. Só se confia no cabeçalho quando a ligação vem desta máquina."""
    HEADER = b'cf-connecting-ip'

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope['type'] in ('http', 'websocket') and os.environ.get('XDC_TRUSTED_PROXY', '').lower() == 'cloudflare':
            client = scope.get('client')
            host = next((v.decode('latin-1') for k, v in scope.get('headers') or [] if k == b'host'), '')
            if client and is_loopback(client[0]) and not vigil.tunnel_host_allowed(host) and host.split(':')[0].lower() != store.setting('vigil:tunnel:bound'):
                real = next((v.decode('latin-1').strip() for k, v in scope.get('headers') or [] if k == self.HEADER), '')
                try:
                    real = str(ipaddress.ip_address(real))
                except ValueError:
                    real = ''
                if real:
                    scope = {**scope, 'client': (real, client[1])}
        await self.inner(scope, receive, send)


app.add_middleware(TrustedProxy)
