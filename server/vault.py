# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:3e15b618c964e3ef - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Cifra em repouso dos segredos guardados na base de dados (tokens GitHub e Cloudflare, palavras-passe SMTP,
tokens do Telegram, segredos 2FA, credenciais de cópia externa).

A chave AES (Fernet) vive fora da base de dados, em `secret.key` (0600, dentro da pasta de dados 0700), ou
na variável XDC_SECRET_KEY, para que um dump da base de dados sozinho nunca revele os segredos. Os valores
cifrados são guardados como `enc:v1:<token>`; valores antigos em claro são migrados no arranque."""
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

PREFIX = 'enc:v1:'
# Chaves de `settings` cujo valor é segredo. O prefixo cobre famílias como cf:token:<domínio>.
SECRET_KEYS = ('github:oauth_client_secret', 'cloudflare_token', 'alerts:smtp_password', 'alerts:telegram_token', 'alerts:webhook_url', 'alerts:webhook_secret','backup:remote_secret', 'backup:key', 'npm:password', 'heartbeat:key', 'heartbeat:url', 'turn:secret', 'mail:smtp_password', 'mail:dkim_private')
SECRET_PREFIXES = ('cf:token:', 'git:token:', 'hook:', 'alerts:hook:')

_fernet = None


def _key_file():
    from . import store
    return store.DATA / 'secret.key'


def fernet():
    global _fernet
    if _fernet is None:
        raw = os.environ.get('XDC_SECRET_KEY', '').strip().encode()
        if not raw:
            path: Path = _key_file()
            if path.exists():
                raw = path.read_bytes().strip()
            else:
                raw = Fernet.generate_key()
                path.write_bytes(raw)
                if os.name != 'nt':
                    path.chmod(0o600)
        _fernet = Fernet(raw)
    return _fernet


def reset():
    """Esquece a chave em memória (usado nos testes)."""
    global _fernet
    _fernet = None


def is_secret(key: str) -> bool:
    return key in SECRET_KEYS or key.startswith(SECRET_PREFIXES)


def seal(text: str) -> str:
    return PREFIX + fernet().encrypt(text.encode()).decode()


def unseal(value):
    """Devolve o texto em claro; valores sem prefixo (legado) passam tal e qual."""
    if isinstance(value, str) and value.startswith(PREFIX):
        try:
            return fernet().decrypt(value[len(PREFIX):].encode()).decode()
        except InvalidToken:
            raise RuntimeError('Não foi possível decifrar um segredo: a chave secret.key não corresponde à base de dados.')
    return value


def sealed(value) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)
