# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:babebcf863d56f02 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""0.9 · faixa «Estado do servidor» da Visão geral: seis cartões que respondem a «preciso de fazer alguma coisa?».

Backups, sites, certificados, atualizações, segurança e alertas, cada um com um tom (ok, warn, bad, mute), um valor curto, um
detalhe e o link para onde se resolve. Tudo vem de leituras que o painel já faz (sem chamadas novas ao sistema) e cada cartão
falha sozinho: um erro a ler os backups nunca apaga os outros cinco."""
import time

from fastapi import APIRouter

from . import store, system

router = APIRouter(prefix='/api')


def _card(cid, title, tone, value, detail, href):
    return {'id': cid, 'title': title, 'tone': tone, 'value': value, 'detail': detail, 'href': href}


def _ago(t, now):
    days = int((now - t) // 86400)
    hours = int((now - t) // 3600)
    return 'hoje' if days == 0 and hours < 24 else 'ontem' if days == 1 else f'há {days} dias'


def backups_card(now):
    if not system.LINUX:
        return _card('backups', 'Backups', 'mute', 'Só em Linux', 'As cópias automáticas correm num servidor Linux.', '#backups')
    from . import backupsets
    s = backupsets.status(now)
    if s['failed']:
        return _card('backups', 'Backups', 'bad', 'Falhou', 'A última cópia falhou: abre o registo para ver o motivo.', '#backups')
    if not s['enabled']:
        return _card('backups', 'Backups', 'bad', 'Desligados', 'Sem cópias automáticas: se o disco avariar, perdes os dados.', '#backups')
    if s['overdue']:
        return _card('backups', 'Backups', 'warn', 'Em atraso', 'A cópia agendada não correu a tempo.', '#backups')
    if not store.setting('backup:key_saved'):
        key_note = ' · chave de recuperação por guardar'
    else:
        key_note = ''
    tone = 'warn' if s['local_only'] or key_note else 'ok'
    last = f"Última {_ago(s['last'], now)}" if s['last'] else 'Ainda sem cópias'
    return _card('backups', 'Backups', tone, 'Em dia' if s['last'] else 'Agendados', last + (' · só no mesmo disco' if s['local_only'] else '') + key_note, '#backups')


def sites_card():
    from . import ops
    sites = store.sites()
    live = [s for s in sites if s.get('deployed_at') and not s.get('offline')]
    off = [s for s in sites if s.get('offline')]
    failed = [s for s in sites if s.get('status') == 'failed' and not s.get('offline')]
    state = ops._state()
    down = [m for m in ops.monitors() if m.get('enabled') and state.get(m['id'], {}).get('up') is False]
    if not sites:
        return _card('sites', 'Sites', 'mute', 'Nenhum', 'Ainda sem projetos publicados.', '#sites')
    tone = 'bad' if down or failed else 'ok'
    from . import offline
    by_mode = {m: sum(offline.mode_of(s) == m for s in off) for m in offline.MODES}
    words = {'offline': 'offline', 'soon': 'em desenvolvimento', 'off': 'desligado' if by_mode['off'] == 1 else 'desligados'}
    parts = [f'{len(live)} online'] + [f'{n} {words[m]}' for m, n in by_mode.items() if n] +([f'{len(down)} em baixo'] if down else []) + ([f'{len(failed)} com falha'] if failed else [])
    value = f'{len(down)} em baixo' if down else f'{len(failed)} com falha' if failed else 'Tudo a responder'
    return _card('sites', 'Sites', tone, value, ' · '.join(parts), '#monitoring/disponibilidade' if down else '#sites')


def certificates_card():
    from . import features
    certs = [c for c in features.certificates() if c.get('days') is not None]
    if not certs:
        return _card('certs', 'Certificados', 'mute', 'Sem locais', 'Sem certificados Let\'s Encrypt neste servidor (com Cloudflare o HTTPS é da Cloudflare).', '#domains')
    soonest = min(certs, key=lambda c: c['days'])
    tone = 'bad' if soonest['days'] < 7 else 'warn' if soonest['days'] < 21 else 'ok'
    return _card('certs', 'Certificados', tone, f"{soonest['days']} dias", f"O próximo a expirar é {soonest['name']} ({len(certs)} no total).", '#domains')


def updates_card():
    panel = store.setting('panel:status') or {}
    reboot = system.LINUX and bool(system.host_extra().get('reboot_required'))
    panel_new = bool(panel.get('available') and panel.get('latest'))
    if reboot:
        return _card('updates', 'Atualizações', 'warn', 'Reinício pendente', 'Há atualizações do sistema que só entram depois de reiniciar o servidor.', '#server/sistema')
    if panel_new:
        return _card('updates', 'Atualizações', 'warn', 'Painel novo', 'Há uma versão nova do painel para instalar.', '#settings/atualizacoes')
    # «Em dia» só quando o painel e o sistema operativo o estão
    from . import features
    pending = features.updates()['updates'] if system.LINUX else None
    if pending:
        security = sum(1 for u in pending if u.get('security'))
        text = f"{len(pending)} {'pacote' if len(pending) == 1 else 'pacotes'} do sistema por atualizar" + (f', {security} de segurança.' if security else '.')
        return _card('updates', 'Atualizações', 'warn' if security else 'mute',f"{len(pending)} {'disponível' if len(pending) == 1 else 'disponíveis'}", text, '#services')
    if pending is None:
        return _card('updates', 'Atualizações', 'mute', 'Painel em dia', 'O painel está na última versão. Não consigo ver as atualizações do sistema.', '#settings/atualizacoes')
    return _card('updates', 'Atualizações', 'ok', 'Em dia', 'Painel e sistema operativo atualizados, sem reinício pendente.', '#settings/atualizacoes')


def security_card():
    from . import accounts
    admins = store.query("SELECT username, totp_enabled FROM users WHERE COALESCE(role,'admin')='admin'")
    missing = [a['username'] for a in admins if not a.get('totp_enabled')]
    policy = accounts.twofa_policy()
    if missing:
        return _card('security', 'Segurança', 'warn', '2FA em falta', f"{len(missing)} {'administrador' if len(missing) == 1 else 'administradores'} sem verificação em dois passos.", '#settings/utilizadores')
    return _card('security', 'Segurança', 'ok', '2FA ativo', 'Todos os administradores têm 2FA' + (' (obrigatório).' if policy != 'off' else '.'), '#settings/utilizadores')


def alerts_card():
    from . import alerts
    cfg = alerts.config()
    channels = [c for c in alerts.CHANNELS if cfg[c].get('enabled')]
    tested = store.setting('alerts:tested') or {}
    m = alerts.maintenance()
    if m:
        until = time.strftime('%H:%M', time.localtime(m['until']))
        return _card('alerts', 'Alertas', 'warn', 'Em manutenção', f"Alertas em silêncio até às {until}" + (f" · {m['reason']}" if m.get('reason') else '') + '.', '#monitoring/alertas')
    if alerts.idle(cfg):
        return _card('alerts', 'Alertas', 'warn', 'Desligados', 'O canal está configurado, mas os alertas estão desligados: ninguém é avisado.', '#monitoring/alertas')
    if not cfg.get('enabled') or not channels:
        return _card('alerts', 'Alertas', 'warn', 'Sem canal', 'Se algo falhar, ninguém é avisado. Liga email, Telegram, Discord, Slack ou ntfy.', '#monitoring/alertas')
    names = {'email': 'email', 'telegram': 'Telegram', 'webhook': 'webhook'}
    if not any(tested.get(c) for c in channels):
        return _card('alerts', 'Alertas', 'warn', 'Por testar', 'Canal ligado (' + ', '.join(names[c] for c in channels) + '), ainda sem envio de teste.', '#monitoring/alertas')
    return _card('alerts', 'Alertas', 'ok', 'Ligados', 'Por ' + ', '.join(names[c] for c in channels) + '.', '#monitoring/alertas')


CARDS = (('backups', backups_card), ('sites', sites_card), ('certs', certificates_card), ('updates', updates_card), ('security', security_card), ('alerts', alerts_card))


def strip(now=None):
    now = now or time.time()
    out = []
    for cid, fn in CARDS:
        try:
            out.append(fn(now) if cid == 'backups' else fn())
        except Exception:               # um cartão que falha a ler não pode esconder os outros
            out.append(_card(cid, dict((('backups', 'Backups'), ('sites', 'Sites'), ('certs', 'Certificados'), ('updates', 'Atualizações'), ('security', 'Segurança'), ('alerts', 'Alertas')))[cid], 'mute', 'Sem leitura', 'Não foi possível ler este estado agora.', ''))
    return {'cards': out, 'attention': sum(c['tone'] in ('warn', 'bad') for c in out), 'time': int(now)}


@router.get('/overview/status')
def overview_status():
    return strip()
