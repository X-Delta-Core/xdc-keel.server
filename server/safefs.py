# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:45acf7818831956b - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Operações do painel (root) em pastas que um site controla.

O código de um site corre com o utilizador dele e pode trocar qualquer ficheiro da sua pasta por uma ligação para /etc. Aqui nada
segue a última ligação: mudar o dono, as permissões ou o conteúdo atua sempre no próprio caminho, nunca no destino dela."""
import os
import stat
from pathlib import Path

from . import system


def chown(user, *paths, check=True):
    """Muda o dono sem seguir ligações (`-h`): uma ligação para /etc muda de dono, /etc não."""
    return system.run(['chown', '-h', f'{user}:{user}', '--', *[str(p) for p in paths]], check=check)


def chmod_dir(path, mode):
    """Permissões de uma pasta; recusa se no lugar dela estiver uma ligação."""
    if not hasattr(os, 'O_NOFOLLOW'):
        if Path(path).is_symlink():
            raise RuntimeError(f'Recusado: {path} é uma ligação simbólica.')
        os.chmod(path, mode)
        return
    try:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as exc:
        raise RuntimeError(f'Recusado: {path} não é uma pasta verdadeira ({exc.strerror}).') from None
    try:
        os.fchmod(fd, mode)
    finally:
        os.close(fd)


def write_new(path, text, mode=0o644):
    """Escreve um ficheiro novo no lugar do que lá estiver. Se for uma ligação, sai a ligação e fica o ficheiro."""
    path = Path(path)
    if path.is_dir() and not path.is_symlink():
        raise RuntimeError(f'Recusado: {path} é uma pasta.')
    path.unlink(missing_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), mode)
    with os.fdopen(fd, 'w', encoding='utf-8', newline='') as file:
        if hasattr(os, 'fchmod'):
            os.fchmod(file.fileno(), mode)
        file.write(text)


def is_real_dir(path):
    try:
        return stat.S_ISDIR(os.lstat(path).st_mode)
    except OSError:
        return False
