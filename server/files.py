# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:f47c8c90335e1d6c - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Gestor de ficheiros: listar, enviar, criar pastas, renomear e apagar nas pastas dos subdomínios (e na pasta `shared`
dos sites). Sem SFTP: o envio é feito pelo navegador, em streaming, para um ficheiro temporário que só substitui o
destino quando está completo.

Tudo é resolvido dentro da raiz permitida: caminhos relativos, sem `..`, sem seguir ligações simbólicas para fora."""
import os
import re
import secrets
import shutil
import time
from pathlib import Path
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import deploy, store, system

router = APIRouter(prefix='/api/files')
MAX_UPLOAD = 200 * 1024 * 1024
NAME = re.compile(r'[^/\\\x00-\x1f]{1,200}')


def _core():
    from . import app
    return app


def root_for(kind, ident):
    """Devolve (raiz, descrição, proprietário|None). Levanta HTTPException se não existir ou não for permitido."""
    if kind == 'domain':
        row = store.query('SELECT config FROM domains WHERE name=?', (ident,))
        import json
        d = json.loads(row[0]['config']) if row else None
        if not d or d.get('target') != 'folder' or not d.get('path'):
            raise HTTPException(404, 'Só os subdomínios com destino «pasta» têm gestor de ficheiros.')
        from .apis import usable_folder
        try:
            return usable_folder(d['path']), d['name'], None
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    if kind == 'server':
        # Navegador de ficheiros do servidor inteiro (como o SFTP): só administradores (ver accounts.ADMIN_READ).
        return Path(os.path.abspath(os.sep)), 'Servidor', None
    if kind == 'site':
        site = store.site(ident)
        if not site:
            raise HTTPException(404, 'Site não encontrado.')
        base = deploy.site_path(site) / 'shared'
        if site.get('source') == 'manual':
            base = base / 'www'
        return base, site['name'], deploy.user_for(site)
    raise HTTPException(400, 'Tipo inválido.')


def resolve(base: Path, relative: str, must_exist=True):
    """Resolve `relative` dentro de `base`, recusando fugas (.., absolutos, symlinks para fora)."""
    if relative.startswith('/'):
        raise HTTPException(400, 'Caminho inválido.')
    relative = relative.strip('/')
    if '\\' in relative or '\x00' in relative or Path(relative).is_absolute() or any(p == '..' for p in Path(relative).parts):
        raise HTTPException(400, 'Caminho inválido.')
    target = (base / relative)
    resolved = target.resolve()
    if not resolved.is_relative_to(base.resolve()):
        raise HTTPException(400, 'O caminho sai da pasta permitida.')
    if must_exist and not target.exists():
        raise HTTPException(404, 'Não encontrado.')
    return target


def guard_secrets(request: Request, base: Path, target: Path, *names):
    """O .env, as chaves e os certificados privados são só para administradores: o painel já recusa mostrar esses valores a um
    operador, e descarregar, renomear ou substituir o ficheiro dava a volta a isso. Devolve se o caminho é um segredo."""
    from . import accounts
    from .apis import SENSITIVE
    parts = set(names) | set(target.relative_to(base).parts)
    try:
        parts |= set(target.resolve().relative_to(base.resolve()).parts)
    except ValueError:
        pass
    if not any(SENSITIVE.fullmatch(p) for p in parts):
        return False
    if (accounts.current_user(request).get('role') or 'admin') != 'admin':
        raise HTTPException(403, 'Este ficheiro guarda segredos do projeto: só um administrador lhe pode mexer.')
    return True


SYSTEM_DIRS = {'bin', 'boot', 'dev', 'etc', 'lib', 'lib32', 'lib64', 'libx32', 'proc', 'root', 'run', 'sbin', 'sys', 'usr', 'var', 'home', 'opt', 'srv', 'mnt', 'media', 'tmp', 'snap', 'lost+found'}


def _protect(kind, target: Path):
    """No navegador do servidor, as pastas de topo do sistema (/etc, /usr, /var…) não se apagam nem renomeiam daqui."""
    if kind != 'server':
        return
    parts = target.resolve().parts
    if len(parts) <= 2 and (len(parts) < 2 or parts[1] in SYSTEM_DIRS):
        raise HTTPException(400, 'Recusado: esta é uma pasta essencial do sistema. Usa o terminal se tiveres mesmo a certeza.')


def _entry(p: Path, base: Path):
    try:
        st = p.lstat()
    except OSError:
        return None
    inside = p.resolve().is_relative_to(base.resolve())
    return {'name': p.name, 'directory': p.is_dir() and inside, 'symlink': p.is_symlink(), 'size': None if p.is_dir() else st.st_size, 'modified': st.st_mtime}


@router.get('/{kind}/{ident}')
def listing(kind: str, ident: str, path: str = ''):
    base, label, _ = root_for(kind, ident)
    if not base.exists():
        return {'path': path, 'label': label, 'root': str(base), 'entries': [], 'exists': False}
    target = resolve(base, path)
    if not target.is_dir():
        raise HTTPException(400, 'Isto não é uma pasta.')
    entries = [e for e in (_entry(p, base) for p in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:1000]) if e]
    used = sum(f.stat().st_size for f in target.rglob('*') if f.is_file() and not f.is_symlink()) if len(entries) < 500 and kind != 'server' else None
    return {'path': path.strip('/'), 'label': label, 'root': str(base), 'entries': entries, 'exists': True, 'used': used, 'max_upload': MAX_UPLOAD}


def _chown(path, owner):
    if owner and system.LINUX and hasattr(os, 'chown'):
        system.run(['chown', '-R', f'{owner}:{owner}', str(path)], check=False)


@router.put('/{kind}/{ident}/upload')
async def upload(kind: str, ident: str, request: Request, path: str = '', name: str = ''):
    """Corpo do pedido = bytes do ficheiro. `name` é o nome final; `path` a pasta de destino."""
    base, _, owner = root_for(kind, ident)
    name = unquote(name)
    if not NAME.fullmatch(name) or name in {'.', '..'}:
        raise HTTPException(400, 'Nome de ficheiro inválido.')
    base.mkdir(parents=True, exist_ok=True)
    folder = resolve(base, path)
    if not folder.is_dir():
        raise HTTPException(400, 'A pasta de destino não existe.')
    declared = int(request.headers.get('content-length') or 0)
    if declared > MAX_UPLOAD:
        raise HTTPException(413, f'O ficheiro excede o limite de {MAX_UPLOAD // 1048576} MB.')
    destination = folder / name
    guard_secrets(request, base, folder, name)
    if destination.is_symlink() or (destination.exists() and destination.is_dir()):
        raise HTTPException(409, 'Já existe uma pasta ou ligação com esse nome.')
    temporary = folder / f'.upload-{secrets.token_hex(6)}.part'
    size = 0
    try:
        with temporary.open('wb') as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, f'O ficheiro excede o limite de {MAX_UPLOAD // 1048576} MB.')
                out.write(chunk)
            if hasattr(os, 'fchmod'):         # pelo ficheiro aberto: pelo nome seguiria uma ligação posta entretanto pelo site
                os.fchmod(out.fileno(), 0o644)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    _chown(destination, owner)
    store.audit('files.upload', f'{kind}/{ident}: {(path.strip("/") + "/" if path.strip("/") else "")}{name} · {size} B')
    return {'ok': True, 'name': name, 'size': size}


class MkdirIn(BaseModel):
    path: str = ''
    name: str = Field(max_length=200)


@router.post('/{kind}/{ident}/mkdir')
def mkdir(kind: str, ident: str, data: MkdirIn):
    base, _, owner = root_for(kind, ident)
    if not NAME.fullmatch(data.name) or data.name in {'.', '..'}:
        raise HTTPException(400, 'Nome de pasta inválido.')
    base.mkdir(parents=True, exist_ok=True)
    folder = resolve(base, data.path)
    target = folder / data.name
    if target.exists():
        raise HTTPException(409, 'Já existe uma pasta ou ficheiro com esse nome.')
    target.mkdir(mode=0o755)
    _chown(target, owner)
    store.audit('files.mkdir', f'{kind}/{ident}: {data.path}/{data.name}')
    return {'ok': True}


class RenameIn(BaseModel):
    path: str
    name: str = Field(max_length=200)


@router.post('/{kind}/{ident}/rename')
def rename(kind: str, ident: str, data: RenameIn, request: Request):
    base, _, _ = root_for(kind, ident)
    if not NAME.fullmatch(data.name) or data.name in {'.', '..'}:
        raise HTTPException(400, 'Nome inválido.')
    source = resolve(base, data.path)
    if source == base:
        raise HTTPException(400, 'A raiz não pode ser renomeada.')
    guard_secrets(request, base, source, data.name)
    _protect(kind, source)
    target = source.parent / data.name
    if target.exists():
        raise HTTPException(409, 'Já existe um item com esse nome.')
    source.rename(target)
    store.audit('files.rename', f'{kind}/{ident}: {data.path} → {data.name}')
    return {'ok': True}


@router.delete('/{kind}/{ident}')
def delete(kind: str, ident: str, path: str, request: Request):
    base, _, _ = root_for(kind, ident)
    target = resolve(base, path)
    if target.resolve() == base.resolve():
        raise HTTPException(400, 'A raiz não pode ser apagada.')
    guard_secrets(request, base, target)
    _protect(kind, target)
    if target.is_symlink() or target.is_file():
        target.unlink()
    else:
        shutil.rmtree(target)
    store.audit('files.delete', f'{kind}/{ident}: {path}')
    return {'ok': True}


@router.get('/{kind}/{ident}/download')
def download(kind: str, ident: str, path: str, request: Request):
    from fastapi.responses import FileResponse
    base, _, _ = root_for(kind, ident)
    target = resolve(base, path)
    if not target.is_file() or target.is_symlink():
        raise HTTPException(404, 'Ficheiro não encontrado.')
    if guard_secrets(request, base, target):
        from . import accounts
        store.audit('files.secret.download', f'{kind}/{ident}: {path}', actor=accounts.current_user(request)['username'])
    return FileResponse(target, filename=target.name)
