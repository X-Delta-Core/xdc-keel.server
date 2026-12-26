# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:c24fd74da9849197 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Release based deployments. Repository code always runs as an isolated site user."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import envfile, runtimes, safefs, stack, store, system

ROOT = Path(os.environ.get('XDC_SITES', '/srv/xdc/sites'))
SLUG = re.compile(r'[a-z][a-z0-9-]{1,30}')
RUNTIMES = {'static', 'node', 'php', 'python', 'docker', 'app'}   # app: vários componentes (ver stack.py)
PROXIED = {'node', 'python', 'docker'}   # servidos por proxy para 127.0.0.1:<porta>
SERVICED = {'node', 'python'}            # processo gerido por uma unidade systemd
LIMITED = SERVICED | {'app'}             # têm processos próprios: aceitam limites de memória e CPU
START_COMMAND = re.compile(r'[A-Za-z0-9_./-]+(?: [A-Za-z0-9_./:=$@,-]+){0,12}')
DOMAIN = re.compile(r'(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}')


def validate(config):
    if not SLUG.fullmatch(config.get('id', '')):
        raise ValueError('A pasta deve ter 2–31 caracteres: letras minúsculas, números e hífen; começa por uma letra.')
    config['source'] = config.get('source') or 'git'
    config['access'] = config.get('access') or 'domain'
    if config['source'] not in {'git', 'manual'}:
        raise ValueError('Origem inválida.')
    if config['access'] not in {'domain', 'ip', 'internal', 'preview'}:
        raise ValueError('Modo de acesso inválido.')
    if config['access'] == 'preview':
        # ainda sem domínio: sem virtual host próprio, abre-se só pelos links temporários de pré-visualização (staging.py)
        config['domain'], config['ip_port'] = '', None
    elif config['access'] == 'internal':
        # sem endereço público: só responde em 127.0.0.1 e só lá chega quem passa por outro projeto (p.ex. /api do site)
        if config.get('runtime') not in PROXIED and config.get('runtime') != 'app':
            raise ValueError('Só projetos com processo próprio (Node, Python, Docker, aplicação) podem ser apenas internos.')
        config['domain'], config['ip_port'] = '', None
    elif config['access'] == 'domain':
        if not DOMAIN.fullmatch(config.get('domain', '')):
            raise ValueError('Indica um domínio válido, sem protocolo ou caminho.')
        config['ip_port'] = None
    else:
        config['domain'] = ''
        if not 1024 <= int(config.get('ip_port') or 0) <= 65535:
            raise ValueError('Escolhe uma porta de acesso entre 1024 e 65535.')
        config['ip_port'] = int(config['ip_port'])
    if config['source'] == 'git':
        if not re.fullmatch(r'https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?', config.get('repository', '')):
            raise ValueError('Usa um URL HTTPS de repositório GitHub, sem credenciais.')
    else:
        if config.get('runtime') not in {'static', 'php'}:
            raise ValueError('Sem repositório só são suportados sites estáticos e PHP (envia os ficheiros pelo gestor de ficheiros).')
        config['repository'], config['credential'], config['auto_deploy'] = '', None, False
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,100}', config.get('branch', 'main')) or '..' in config.get('branch', ''):
        raise ValueError('Branch inválida.')
    if config.get('runtime') not in RUNTIMES:
        raise ValueError('Runtime não suportado.')
    if config.get('runtime') == 'python' and not START_COMMAND.fullmatch(config.get('start_command') or ''):
        raise ValueError('Indica o comando de arranque Python, ex.: .venv/bin/gunicorn app:app --bind 127.0.0.1:$PORT (sem ; | & ou aspas).')
    if config.get('runtime') == 'docker' and (not re.fullmatch(r'[A-Za-z0-9_./-]{1,80}\.ya?ml', config.get('compose_file') or 'docker-compose.yml') or '..' in Path(config.get('compose_file') or '').parts or str(config.get('compose_file') or '').startswith('/')):
        raise ValueError('Ficheiro Compose inválido (ex.: docker-compose.yml).')
    if not 1024 <= int(config.get('port', 3000)) <= 65535:
        raise ValueError('A porta tem de estar entre 1024 e 65535.')
    if not re.fullmatch(r'[A-Za-z0-9_./-]{1,120}', config.get('public_dir', '.')) or '..' in Path(config.get('public_dir', '.')).parts or config.get('public_dir', '').startswith('/'):
        raise ValueError('Diretório público inválido.')
    if config.get('build', 'none') not in {'none', 'npm'}:
        raise ValueError('Build inválida.')
    if config.get('runtime') == 'php' and not re.fullmatch(r'/run/php/[a-zA-Z0-9.-]+\.sock', config.get('php_socket', '')):
        raise ValueError('Indica o socket PHP-FPM em /run/php/*.sock.')
    if config.get('runtime') == 'app':
        config['components'] = stack.validate(config.get('components'), START_COMMAND)
    else:
        config.pop('components', None)
    if config.get('credential') and not re.fullmatch(r'[0-9a-f]{12}', str(config['credential'])):
        raise ValueError('Credencial GitHub inválida.')
    config['auto_deploy'] = bool(config.get('auto_deploy', False))
    config['routes'] = clean_routes(config.get('routes'), config['id'])
    return config


ROUTE_PATH = re.compile(r'/[a-z0-9][a-z0-9_-]{0,40}(?:/[a-z0-9][a-z0-9_-]{0,40}){0,3}')


def clean_routes(routes, own_id):
    """Caminhos deste site servidos por outro projeto deste servidor (ex.: /api → a API, que fica só interna)."""
    out, seen = [], set()
    for r in routes or []:
        path, target = str((r or {}).get('path', '')).strip().rstrip('/'), str((r or {}).get('site', '')).strip()
        if not ROUTE_PATH.fullmatch(path):
            raise ValueError(f'Caminho inválido: «{path}». Usa por exemplo /api (letras minúsculas, números, hífen).')
        if not SLUG.fullmatch(target) or target == own_id:
            raise ValueError('Escolhe outro projeto deste servidor para servir o caminho.')
        if path in seen:
            raise ValueError(f'O caminho {path} aparece duas vezes.')
        seen.add(path)
        out.append({'path': path, 'site': target})
    if len(out) > 10:
        raise ValueError('No máximo 10 caminhos encaminhados por site.')
    return out


HOMES = ROOT.parent / 'homes'


def user_home(user):
    """Pasta pessoal dos utilizadores criados pelo painel: sempre /srv/xdc/homes/<utilizador> (o serviço do painel não escreve em /home)."""
    if user.startswith('xdc-'):
        return str(HOMES / user)
    try:
        import pwd
        return pwd.getpwnam(user).pw_dir
    except (ImportError, KeyError):
        return None


_scope = {'ok': None}


def build_quota(cores=None):
    """Processador que uma compilação pode gastar: metade dos núcleos, nunca menos de um. Com todos ao máximo, uma máquina pequena (um Mac mini)
    passava de 47 para 100 °C em segundos a cada publicação."""
    return max(100, (cores or os.cpu_count() or 1) * 50)


def unthrottled(args):
    """Compilações (npm, pip, composer, dotnet) correm fora do serviço do painel: sem isto herdavam o limite de 60 % de um núcleo e os
    768 MB do painel e demoravam muito mais do que o servidor permite. Ficam com prioridade abaixo dos sites em produção e com metade dos núcleos (calor)."""
    if _scope['ok'] is None:
        _scope['ok'] = False
        if system.LINUX and shutil.which('systemd-run') and hasattr(os, 'geteuid') and os.geteuid() == 0:
            try:
                _scope['ok'] = subprocess.run(['systemd-run', '--scope', '--quiet', '--collect', '--', 'true'], capture_output=True, timeout=15).returncode == 0
            except (OSError, subprocess.SubprocessError):
                pass
    if _scope['ok']:
        return ['systemd-run', '--scope', '--quiet', '--collect', '-p', 'CPUWeight=60', '-p', f'CPUQuota={build_quota()}%', '-p', 'IOWeight=60', '--', *args]
    return list(args)


SAFE_ENV = ('PATH', 'LANG', 'LC_ALL', 'TZ', 'http_proxy', 'https_proxy', 'no_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY')


def clean_env(user_env=None):
    """Ambiente de quem compila código do repositório: só o essencial. Herdar o do painel passava aos scripts de
    instalação (npm postinstall, setup.py) variáveis do painel, entre elas a chave que cifra os segredos."""
    base = {k: os.environ[k] for k in SAFE_ENV if os.environ.get(k)}
    base.setdefault('PATH', '/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin')
    base.setdefault('LANG', 'C.UTF-8')
    merged = {**base, **{k: str(v) for k, v in (user_env or {}).items()}}
    return ['env', '-i', *[f'{k}={v}' for k, v in sorted(merged.items())]]


def as_user(user, args, cwd=None, timeout=600, env=None):
    """Corre um comando como o utilizador isolado, com HOME, caches e configurações numa pasta onde ele pode escrever."""
    env = dict(env or {})
    home = user_home(user)
    if home and 'HOME' not in env:
        env.update({'HOME': home, 'XDG_CONFIG_HOME': f'{home}/.config', 'XDG_CACHE_HOME': f'{home}/.cache', 'npm_config_cache': f'{home}/.npm', 'PIP_CACHE_DIR': f'{home}/.cache/pip',
                    'COMPOSER_HOME': f'{home}/.composer', 'npm_config_update_notifier': 'false', 'npm_config_fund': 'false', 'npm_config_audit': 'false'})
    # Sem a «primeira execução» do SDK, o dotnet não corre as migrações do NuGet (o mutex «NuGet-Migrations» que falhava entre utilizadores).
    env.setdefault('DOTNET_SKIP_FIRST_TIME_EXPERIENCE', '1')
    if env.get('HOME') and 'TMPDIR' not in env:
        # O .NET (NuGet) cria mutex nomeados em $TMPDIR/.dotnet: no /tmp partilhado pertencem ao 1.º utilizador que os criou e os outros
        # recebem «IOException … 'NuGet-Migrations'». Cada utilizador usa a sua pasta temporária.
        # A pasta pessoal é do site: criar e acertar a pasta como root deixava-o trocá-la por uma ligação e ficar dono de /etc. É o próprio
        # utilizador que a cria, por isso uma ligação plantada não lhe dá nada que ele já não tivesse.
        scratch = (Path(env['HOME']) / '.tmp').as_posix()
        try:
            system.run(['runuser', '-u', user, '--', 'mkdir', '-p', '-m', '700', '--', scratch], cwd='/')
            env['TMPDIR'] = scratch
        except RuntimeError:
            pass
    return system.run(unthrottled([*clean_env(env), 'runuser', '-u', user, '--', *args]), cwd=cwd, timeout=timeout)


def _repair_home(user, home):
    """Cria a pasta pessoal e corrige donos errados (por exemplo caches criadas por uma execução antiga como root)."""
    home.mkdir(parents=True, exist_ok=True)
    safefs.chown(user, home, check=False)
    safefs.chmod_dir(home, 0o700)
    if system.run(['find', str(home), '!', '-user', user, '-print', '-quit'], check=False).strip():
        system.run(['chown', '-R', f'{user}:{user}', str(home)], check=False)


def ensure_user(user, home=None):
    """Utilizador de sistema isolado. Se já existir com a pasta pessoal em /home (criado por uma versão antiga), muda-a para /srv/xdc/homes
    e repara as permissões: é isto que evita erros de «Permission denied» no git e na cache do npm."""
    target = Path(home) if home else HOMES / user
    try:
        system.run(['id', '-u', user])
        exists = True
    except RuntimeError:
        exists = False
    if not exists:
        target.parent.mkdir(parents=True, exist_ok=True)
        system.run(['useradd', '--system', '--user-group', '--no-create-home', '--home-dir', str(target), '--shell', '/usr/sbin/nologin', user])
    else:
        try:
            import pwd
            if pwd.getpwnam(user).pw_dir != str(target):
                target.parent.mkdir(parents=True, exist_ok=True)
                system.run(['usermod', '--home', str(target), user])
        except (ImportError, KeyError):
            pass
    _repair_home(user, target)


def prepare_release(cfg, base, user, log, private=False):
    """Uma versão que não chega ao fim do build é apagada: não pode ocupar o lugar de uma versão boa na limpeza."""
    release = base / 'releases' / str(time.time_ns())
    try:
        return _prepare_release(cfg, base, release, user, log, private)
    except Exception:
        shutil.rmtree(release, ignore_errors=True)
        raise


def _prepare_release(cfg, base, release, user, log, private):
    """Clone cfg['repository'] at cfg['branch'] into base/releases/<ns> as `user` and build it.
    Returns (release_path, commit_info). Tokens are passed through GIT_CONFIG_* env only."""
    from . import gitops
    env = gitops.git_env(gitops.token_for(cfg.get('credential')))
    (base / 'releases').mkdir(parents=True, exist_ok=True)
    (base / 'shared').mkdir(exist_ok=True)
    mode = 0o750 if private else 0o755
    for directory in [base, base / 'releases']:
        directory.chmod(mode)
    (base / 'shared').chmod(0o700)
    system.run(['chown', '-R', f'{user}:{user}', str(base / 'shared')])
    if private:
        system.run(['chown', f'root:{user}', str(base), str(base / 'releases')])
    release.mkdir()
    release.chmod(mode)
    system.run(['chown', f'{user}:{user}', str(release)])
    log(f"A obter {cfg['repository'].replace('https://github.com/', '')}@{cfg['branch']} como utilizador isolado {user}…")
    log(as_user(user, ['git', 'clone', '--depth', '1', '--branch', cfg['branch'], '--', cfg['repository'], str(release)], env=env))
    raw = as_user(user, ['git', 'log', '-1', '--format=%H%n%an%n%ct%n%s'], cwd=release).strip().split('\n')
    info = {'sha': raw[0], 'author': raw[1] if len(raw) > 1 else '', 'date': int(raw[2]) if len(raw) > 2 and raw[2].isdigit() else None,
            'message': raw[3][:200] if len(raw) > 3 else ''}
    shutil.rmtree(release / '.git', ignore_errors=True)
    safefs.write_new(release / CHECKOUT_STAMP, str(time.time()))     # o que já vinha no repositório é anterior a esta marca
    runtime, build = cfg.get('runtime'), cfg.get('build', 'none')
    env_file = base / 'shared' / '.env'
    if runtime == 'docker':
        generate_compose(cfg, release, env_file, log)
    # pré-visualização (staging.py): as variáveis de frontend de shared/.env.preview sobrepõem-se às de produção no build
    public = envfile.public({**envfile.read(env_file), **(envfile.read(base / 'shared' / '.env.preview') if cfg.get('_staging') else {})})

    def build_as(account, args, cwd=None, timeout=600, env=None):
        return as_user(account, args, cwd=cwd, timeout=timeout, env={**public, **(env or {})})
    if public:
        log('Variáveis de frontend passadas ao build: ' + ', '.join(sorted(public)))
    if runtime == 'app':
        stack.build(cfg, release, user, log, build_as)
        if env_file.exists() and not (release / '.env').exists():
            (release / '.env').symlink_to(env_file)
        return release, info
    if runtime == 'php' and (release / 'composer.json').exists():
        runtimes.ensure_php(log, composer=True)
    if build == 'npm' or (runtime == 'node' and (release / 'package.json').exists()):
        stack.build_node(release, user, log, build_as, build == 'npm', needs_start=runtime == 'node')
    if runtime == 'python':
        stack.install_python(release, user, log, as_user, cfg.get('start_command'))
    if runtime == 'php' and (release / 'composer.json').exists() and shutil.which('composer'):
        log(as_user(user, ['composer', 'install', '--no-dev', '--no-interaction', '--optimize-autoloader'], cwd=release, timeout=1200))
    if env_file.exists() and not (release / '.env').exists():
        (release / '.env').symlink_to(env_file)
    return release, info


def generate_compose(cfg, release, env_file, log):
    """Repositório com Dockerfile mas sem Compose: escreve um na release e passa a usá-lo."""
    wanted = cfg.get('compose_file') or 'docker-compose.yml'
    if wanted != stack.GENERATED_COMPOSE and any((release / name).is_file() for name in (wanted, *stack.COMPOSE_FILES)):
        return
    dockerfile = release / 'Dockerfile'
    if not dockerfile.is_file() or dockerfile.is_symlink():
        return
    inner = stack.docker_expose(dockerfile.read_text(errors='replace')) or int(cfg.get('port') or 3000)
    target = release / stack.GENERATED_COMPOSE
    # nunca escrever através de uma ligação que venha do repositório
    safefs.write_new(target, stack.compose_for_dockerfile(inner, env_file.as_posix() if env_file.is_file() else None))
    cfg['compose_file'] = stack.GENERATED_COMPOSE
    log(f'Sem ficheiro Compose: criei um a partir do Dockerfile (porta {inner} do container, publicada só em 127.0.0.1).')


CHECKOUT_STAMP = '.xdc-checkout'


def find_build_output(release, wanted):
    """Pasta onde o build deixou o index.html quando não é a configurada (Angular, Next exportado, SvelteKit estático…).
    Uma pasta que já vinha no repositório (index.html com a data do checkout, anterior ao build) não conta: publicá-la
    punha no ar uma versão antiga, às vezes a apontar para ficheiros que já não existem."""
    stamp = release / CHECKOUT_STAMP
    checkout = stamp.stat().st_mtime if stamp.is_file() else 0
    patterns = [wanted, f'{wanted}/browser', f'{wanted}/*/browser', f'{wanted}/*', 'dist', 'dist/browser', 'dist/*/browser', 'build', 'build/client', 'out', '.output/public']
    for pattern in patterns:
        for folder in ([release / pattern] if '*' not in pattern else sorted(release.glob(pattern))):
            if (folder / 'index.html').is_file() and folder.resolve().is_relative_to(release.resolve()) \
                    and (folder / 'index.html').stat().st_mtime > checkout:
                relative = folder.relative_to(release).as_posix()
                if re.fullmatch(r'[A-Za-z0-9_./-]{1,120}', relative):
                    return relative
    return None


def adapt_static(site, release, log):
    """Depois do build: confirma a pasta publicada e se é uma aplicação de página única."""
    if site.get('build') == 'npm':
        wanted = site.get('public_dir') or '.'
        if wanted != '.' and not (release / wanted / 'index.html').is_file():
            found = find_build_output(release, wanted)
            if found and found != wanted:
                log(f'O build não deixou um index.html em «{wanted}»; está em «{found}», que passa a ser a pasta pública.')
                site['public_dir'] = found
    package = stack.package_json(release) or {}
    site['spa_detected'] = site.get('build') == 'npm' and stack.is_spa({**(package.get('dependencies') or {}), **(package.get('devDependencies') or {})})
    if site['spa_detected']:
        log('Aplicação de página única detetada: os endereços internos devolvem o index.html.')


def heal_static_sites(log):
    """Sites publicados antes de o painel detetar aplicações de página única: acerta o Nginx sem exigir nova publicação."""
    for site in store.sites():
        if site.get('runtime') != 'static' or site.get('build') != 'npm' or not site.get('deployed_at') or 'spa_detected' in site:
            continue
        release = site_path(site) / 'current'
        if not (release / 'package.json').is_file():
            continue
        try:
            adapt_static(site, release, log)
            if site['spa_detected']:
                publish_nginx(site)
            store.save_site(site)
        except (OSError, RuntimeError, ValueError) as exc:
            log(f"{site['id']}: não foi possível acertar o Nginx ({exc}).")


def static_fallback(site):
    """O que o Nginx devolve quando o ficheiro pedido não existe num site estático."""
    return '/index.html' if site.get('spa_detected') else '=404'


def adapt_php(site, log):
    """A versão do PHP depende da distribuição: usa o socket que existe mesmo."""
    if site.get('runtime') != 'php' or Path(site.get('php_socket') or '').exists():
        return
    found = runtimes.php_sockets()
    if found:
        log(f"O socket {site.get('php_socket')} não existe neste servidor: uso {found[-1]}.")
        site['php_socket'] = found[-1]


def verify_published(site, log):
    """Pede a página ao próprio Nginx e diz o que respondeu; avisa se a firewall ainda bloquear o acesso de fora.
    Devolve o código HTTP (599 se não respondeu, None se o projeto não tem endereço público)."""
    import http.client
    status = 599
    if site.get('access') == 'internal':
        log(f"Projeto só interno: responde em 127.0.0.1:{(ports(site) or ['?'])[0]} e não tem endereço público.")
        return
    if site.get('access') == 'preview':
        log('Projeto em pré-visualização: ainda sem domínio. Cria um link temporário na página do projeto para o abrir.')
        return
    port = int(site['ip_port']) if site.get('access') == 'ip' else 80
    try:
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=8)
        try:
            connection.request('GET', '/', headers={'Host': site.get('domain') or 'localhost'})
            status = connection.getresponse().status
        finally:
            connection.close()
        hint = {403: 'a pasta publicada não tem index.html ou não tem permissões de leitura', 404: 'a pasta publicada não tem a página inicial', 500: 'a aplicação devolveu um erro; vê os Logs', 502: 'a aplicação não está a responder'}.get(status)
        if status < 400:
            log(f'✓ Verificado: o projeto responde HTTP {status} na porta {port}.')
        else:
            log(f'Aviso: o projeto responde HTTP {status} na porta {port}' + (f' ({hint}).' if hint else '.'))
    except (OSError, http.client.HTTPException) as exc:
        log(f'Aviso: não consegui confirmar a resposta na porta {port} ({exc}).')
    try:
        from . import features, fwaccess
        blocked = [p['port'] for p in fwaccess.site_firewall(site, features.firewall())['ports'] if p['blocked']]
        if blocked:
            log(f"Aviso: a firewall bloqueia {', '.join(blocked)}. Na página do projeto usa «Abrir na firewall» para aceder de fora.")
    except (OSError, RuntimeError, KeyError, ValueError) as exc:
        log(f'Aviso: não consegui ler a firewall ({exc}).')
    return status


def units(site):
    """Serviços systemd de um site (nenhum para estáticos, PHP e Docker)."""
    if site.get('runtime') in SERVICED:
        return [f"xdc-site-{site['id']}"]
    if site.get('runtime') == 'app':
        return [stack.unit_name(site, c) for c in stack.processes(site)]
    return []


def free_port(site):
    """Porta interna livre para um processo Node (a atual, se ninguém a usar)."""
    from . import apis
    used = apis.used_ports()
    for other in store.sites():
        if other['id'] != site['id']:
            used |= {*ports(other), other.get('ip_port')}
    wanted = int(site.get('port') or 3000)
    return wanted if wanted not in used else next(p for p in range(3000, 6000) if p not in used)


def drop_old_service(site, log):
    """Um projeto que deixou de ser Node/Python não pode ficar com o serviço antigo a correr."""
    name = f"xdc-site-{site['id']}"
    unit = Path('/etc/systemd/system') / f'{name}.service'
    if site.get('runtime') not in SERVICED and unit.exists():
        system.run(['systemctl', 'disable', '--now', name], check=False)
        unit.unlink(missing_ok=True)
        system.run(['systemctl', 'daemon-reload'], check=False)
        log('Serviço antigo do projeto retirado.')


def ports(site):
    """Portas internas reservadas por um site."""
    if site.get('runtime') == 'app':
        return stack.ports(site)
    return [int(site['port'])] if site.get('runtime') in PROXIED and site.get('port') else []


def start_app(site, log):
    """Cria os serviços de cada componente, arranca-os e espera que respondam."""
    base, user = site_path(site), user_for(site)
    from .apis import _systemd_quote
    wanted = set()
    for component in stack.processes(site):
        unit = stack.unit_name(site, component)
        wanted.add(unit)
        Path(f'/etc/systemd/system/{unit}.service').write_text(stack.unit_text(site, component, base, user, user_home(user) or str(base), _systemd_quote))
    system.run(['systemctl', 'daemon-reload'])
    for component in stack.processes(site):
        unit = stack.unit_name(site, component)
        log(f"A arrancar {unit} na porta {component['port']}…")
        system.run(['systemctl', 'enable', unit])
        system.run(['systemctl', 'restart', unit])
        stack.wait_healthy(component['port'], component['health'], unit=unit)
        log(f"Componente «{component['id']}» pronto.")


def prune_releases(base, keep=3, protect=()):
    """Guarda as versões mais novas, a que está no ar e as de `protect` (a anterior, para onde se volta atrás, e as pré-visualizações)."""
    releases = base / 'releases'
    if not releases.is_dir():
        return
    kept = {Path(p).resolve() for p in protect if p}
    if (base / 'current').exists():
        kept.add((base / 'current').resolve())
    for old in sorted([p for p in releases.iterdir() if p.is_dir() and not p.is_symlink()], key=lambda p: p.name)[:-keep]:
        if old.resolve() not in kept:
            shutil.rmtree(old, ignore_errors=True)


def protected_releases(site):
    """Versões que a limpeza nunca apaga: a última boa antes da atual e as que estão em pré-visualização."""
    from . import staging
    return [site.get('previous'), *[r.get('release') for r in staging.records() if r.get('site') == site['id']]]


# ---------------------------------------------------------------- limites de cada site
def machine_size():
    """(memória em MB, núcleos) deste servidor."""
    import psutil
    return psutil.virtual_memory().total // 1048576, os.cpu_count() or 1


def default_limits(size=None):
    """Sem escolha feita: metade da memória e todos os núcleos menos um. Um site descontrolado deixa de poder parar o servidor."""
    memory, cores = size or machine_size()
    return {'memory_mb': max(512, memory // 2), 'cpu': max(100, (cores - 1) * 100) if cores > 1 else 90}


def limits(site, size=None):
    chosen, base = site.get('limits') or {}, default_limits(size)
    return {k: int(chosen.get(k) or base[k]) for k in base}


def limit_lines(site):
    """Linhas do serviço systemd: acima da memória o processo é terminado e volta a arrancar; acima do CPU abranda."""
    found = limits(site)
    return f"MemoryMax={found['memory_mb']}M\nCPUQuota={found['cpu']}%\n"


def site_path(site):
    if not SLUG.fullmatch(site['id']):
        raise ValueError('Site inválido.')
    path = ROOT / site['id']
    if path.is_symlink() or path.resolve().parent != ROOT.resolve():
        raise RuntimeError('Caminho do site inválido.')
    return path


def user_for(site):
    return 'xdc-' + site['id'][:20] + '-' + hashlib.sha256(site['id'].encode()).hexdigest()[:6]


def as_site(site, args, cwd=None, timeout=600):
    return system.run([*clean_env(), 'runuser', '-u', user_for(site), '--', *args], cwd=cwd, timeout=timeout)


def provision_user(site):
    ensure_user(user_for(site))


def _listen(site):
    """Por domínio (porta 80, HTTPS depois) ou por IP do servidor numa porta própria."""
    if site.get('access') == 'ip':
        port = int(site['ip_port'])
        return f'listen {port};\n    listen [::]:{port};\n    server_name _;'
    return f"listen 80;\n    server_name {site['domain']};"


UPGRADE_MAP = Path('/etc/nginx/conf.d/xdc-00-maps.conf')
UPGRADE_MAP_TEXT = ('# Managed by XDC Control: WebSocket só quando o cliente o pede (Connection: upgrade sempre prendia ligações).\n'
                    '# Sem upgrade vai vazio: as ligações às aplicações ficam abertas no upstream (keepalive) e servem o pedido seguinte.\n'
                    "map $http_upgrade $xdc_connection_upgrade {\n    default upgrade;\n    '' '';\n}\n"
                    '# Páginas HTML servidas pelo Nginx: o browser confirma sempre se há versão nova (304 se não mudou). Sem isto guardava-as por\n'
                    '# palpite e, depois de um deploy, continuava a abrir a versão antiga do site. O resto (imagens, tipos de letra) fica como estava.\n'
                    "map $sent_http_content_type $xdc_html_expires {\n    default off;\n    '~*^text/html' epoch;\n}\n")
PERFORMANCE = Path('/etc/nginx/conf.d/xdc-00-performance.conf')
PERFORMANCE_TEXT = ('# Managed by XDC Control: afinação para picos de tráfego (milhares de visitantes ao mesmo tempo).\n'
                    'keepalive_requests 10000;\n'
                    'reset_timedout_connection on;\n'
                    'client_body_timeout 30s;\n'
                    'send_timeout 30s;\n'
                    'open_file_cache max=20000 inactive=60s;\n'
                    'open_file_cache_valid 60s;\n'
                    'open_file_cache_min_uses 2;\n'
                    'open_file_cache_errors on;\n'
                    'proxy_buffer_size 16k;\n'
                    'proxy_buffers 32 16k;\n'
                    'proxy_busy_buffers_size 64k;\n'
                    'proxy_next_upstream error timeout http_502 http_503;\n'
                    'proxy_next_upstream_tries 2;\n'
                    'fastcgi_buffer_size 32k;\n'
                    'fastcgi_buffers 16 32k;\n'
                    'gzip_comp_level 5;\n'
                    'gzip_min_length 1024;\n'
                    'gzip_proxied any;\n')
NGINX_MAIN = Path('/etc/nginx/nginx.conf')
WORKER_CONNECTIONS = 16384
WORKER_NOFILE = 65536


def tune_nginx_main(text):
    """nginx.conf de origem (Ubuntu): 768 ligações por worker, ~2 300 visitantes em simultâneo com proxy. Sobe para 16 384 e
    o limite de ficheiros abertos para 65 536. Só aumenta; devolve None se já está bem."""
    out = text
    m = re.search(r'(?m)^(\s*)worker_connections\s+(\d+)\s*;', out)
    if m and int(m[2]) < WORKER_CONNECTIONS:
        out = out[:m.start()] + f'{m[1]}worker_connections {WORKER_CONNECTIONS};' + out[m.end():]
    elif not m:
        events = re.search(r'(?m)^events\s*\{', out)
        if events:
            out = out[:events.end()] + f'\n\tworker_connections {WORKER_CONNECTIONS};' + out[events.end():]
    if not re.search(r'(?m)^\s*worker_rlimit_nofile\s', out):
        anchor = re.search(r'(?m)^\s*worker_processes[^;]*;\s*$', out)
        line = f'worker_rlimit_nofile {WORKER_NOFILE};'
        out = (out[:anchor.end()] + '\n' + line + out[anchor.end():]) if anchor else line + '\n' + out
    if not re.search(r'(?m)^\s*multi_accept\s', out):
        events = re.search(r'(?m)^events\s*\{', out)
        if events:
            out = out[:events.end()] + '\n\tmulti_accept on;' + out[events.end():]
    return out if out != text else None


def _write_checked(path, text, previous=None):
    """Escreve, valida com nginx -t e volta ao que estava (ou apaga) se o Nginx recusar."""
    path.write_text(text)
    try:
        system.run(['nginx', '-t'])
        return True
    except Exception:
        if previous is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(previous)
        return False


def ensure_nginx_performance():
    """Capacidade para picos: ligações por worker, ficheiros abertos, cache de ficheiros e buffers. Validado com nginx -t."""
    if not system.LINUX or not Path('/etc/nginx/conf.d').is_dir():
        return False
    changed = False
    if NGINX_MAIN.is_file():
        current = NGINX_MAIN.read_text()
        tuned = tune_nginx_main(current)
        if tuned and _write_checked(NGINX_MAIN, tuned, current):
            changed = True
    if not PERFORMANCE.exists() or PERFORMANCE.read_text() != PERFORMANCE_TEXT:
        previous = PERFORMANCE.read_text() if PERFORMANCE.exists() else None
        # uma diretiva que o nginx.conf já define dá «duplicate»: tira-se essa linha e tenta-se de novo
        text = PERFORMANCE_TEXT
        main = NGINX_MAIN.read_text() if NGINX_MAIN.is_file() else ''
        text = ''.join(line for line in text.splitlines(True)
                       if line.startswith('#') or not re.search(rf'(?m)^\s*{re.escape(line.split()[0])}\s', main))
        if _write_checked(PERFORMANCE, text, previous):
            changed = True
    return changed
DEFAULT_VHOST = Path('/etc/nginx/conf.d/xdc-00-default.conf')
OLD_DEFAULT_VHOST_TEXT = ('# Managed by XDC Control: nomes que nenhum projeto serve não recebem resposta (antes mostravam «Welcome to nginx!»).\n'
                          'server {\n    listen 80 default_server;\n    listen [::]:80 default_server;\n    server_name _;\n    server_tokens off;\n'
                          '    access_log off;\n    return 444;\n}\n')
# Um domínio apontado para o servidor que nenhum projeto serve mostra a página «Em breve» com a marca do painel; pedidos pelo IP
# ou sem nome continuam sem resposta (444), para quem varre endereços não saber o que corre aqui.
PREVIOUS_DEFAULT_VHOST_TEXT = ('# Managed by XDC Control: domínios sem projeto mostram «Em breve»; IPs e pedidos sem nome não recebem resposta.\n'
                               'server {\n    listen 80 default_server;\n    listen [::]:80 default_server;\n    server_name _;\n    server_tokens off;\n'
                               '    access_log off;\n    root /var/lib/xdc-offline/_soon;\n'
                               '    if ($host ~ "^$|^[0-9.]+$|^\\[|:") { return 444; }\n'
                               '    location = /index.html { add_header Cache-Control "no-store" always; add_header X-Robots-Tag "noindex" always; '
                               'add_header X-Content-Type-Options nosniff always; }\n'
                               '    location / { try_files /index.html =444; }\n}\n')
# 0.8.18: o `location /` servia a página sem o cabeçalho X-XDC-Soon, e a página aberta em `/` recarregava de 30 em 30 s.
SOON_0818_DEFAULT_VHOST_TEXT = ('# Managed by XDC Control: domínios sem projeto mostram «Em preparação»; IPs e pedidos sem nome não recebem resposta.\n'
                                'server {\n    listen 80 default_server;\n    listen [::]:80 default_server;\n    server_name _;\n    server_tokens off;\n'
                                '    access_log off;\n    root /var/lib/xdc-offline/_soon;\n'
                                '    if ($host ~ "^$|^[0-9.]+$|^\\[|:") { return 444; }\n'
                                '    location = /index.html { add_header Cache-Control "no-store" always; add_header X-Robots-Tag "noindex" always; '
                                'add_header X-Content-Type-Options nosniff always; add_header X-XDC-Soon 1 always; }\n'
                                '    location = /__xdc_brand.json { default_type application/json; add_header Cache-Control "no-store" always; '
                                'add_header X-Robots-Tag "noindex" always; add_header X-Content-Type-Options nosniff always; add_header X-XDC-Soon 1 always; }\n'
                                '    location / { try_files /index.html =444; }\n}\n')
# `__xdc_brand.json`: a página aberta atualiza-se sozinha quando a marca muda; `X-XDC-Soon` em todas as respostas: ela sabe que o
# domínio continua sem projeto e só abre o site quando um projeto passa a servi-lo (sem recarregar entretanto).
_SOON_HEADERS = ('add_header Cache-Control "no-store" always; add_header X-Robots-Tag "noindex" always; '
                 'add_header X-Content-Type-Options nosniff always; add_header X-XDC-Soon 1 always;')
DEFAULT_VHOST_TEXT = ('# Managed by XDC Control: domínios sem projeto mostram «Em preparação»; IPs e pedidos sem nome não recebem resposta.\n'
                      'server {\n    listen 80 default_server;\n    listen [::]:80 default_server;\n    server_name _;\n    server_tokens off;\n'
                      '    access_log off;\n    root /var/lib/xdc-offline/_soon;\n'
                      '    if ($host ~ "^$|^[0-9.]+$|^\\[|:") { return 444; }\n'
                      f'    location = /index.html {{ {_SOON_HEADERS} }}\n'
                      f'    location = /__xdc_brand.json {{ default_type application/json; {_SOON_HEADERS} }}\n'
                      f'    location / {{ {_SOON_HEADERS} try_files /index.html =444; }}\n}}\n')
STOCK_DEFAULT = Path('/etc/nginx/sites-enabled/default')
LOG_FORMAT = Path('/etc/nginx/conf.d/xdc-00-logformat.conf')
# o formato combined de sempre (o que os outros leitores esperam) + o nome pedido e o país que a Cloudflare indica, para as Análises,
# + no fim o tempo de resposta (Métricas de cada projeto). Os leitores só olham para o início da linha: as linhas antigas e novas servem.
# O texto anterior está em appmetrics.OLD_LOG_FORMAT_TEXT, que atualiza os servidores que ainda o têm.
LOG_FORMAT_TEXT = ('# Managed by XDC Control: registo de acesso com o domínio e o país (CF-IPCountry) para as Análises de cada site.\n'
                   "log_format xdc_combined '$remote_addr - $remote_user [$time_local] \"$request\" $status $body_bytes_sent "
                   "\"$http_referer\" \"$http_user_agent\" \"$host\" \"$http_cf_ipcountry\" $request_time \"$upstream_response_time\"';\n")


def log_format():
    """` xdc_combined` depois do caminho do access_log quando o formato já existe no servidor; senão o combined por omissão."""
    return ' xdc_combined' if LOG_FORMAT.is_file() else ''


def html_expires():
    """`expires $xdc_html_expires; ` para a location dos ficheiros estáticos quando o mapa já existe no servidor; senão nada (uma
    variável desconhecida faria o Nginx recusar o virtual host e o deploy falhar)."""
    try:
        return 'expires $xdc_html_expires; ' if '$xdc_html_expires {' in UPGRADE_MAP.read_text() else ''
    except OSError:
        return ''


def ensure_nginx_base():
    """Peças comuns aos virtual hosts do painel. Só se escrevem uma vez e são validadas com nginx -t."""
    if not system.LINUX or not Path('/etc/nginx/conf.d').is_dir():
        return
    if not UPGRADE_MAP.exists():
        UPGRADE_MAP.write_text(UPGRADE_MAP_TEXT)
        try:
            system.run(['nginx', '-t'])
        except Exception:
            UPGRADE_MAP.unlink(missing_ok=True)
            raise
    elif UPGRADE_MAP.read_text() != UPGRADE_MAP_TEXT and 'Managed by XDC Control' in UPGRADE_MAP.read_text():
        _write_checked(UPGRADE_MAP, UPGRADE_MAP_TEXT, UPGRADE_MAP.read_text())     # versões antigas: sem keepalive ou sem o mapa das páginas
    try:
        ensure_nginx_performance()
    except OSError:
        pass
    if not LOG_FORMAT.exists():
        LOG_FORMAT.write_text(LOG_FORMAT_TEXT)
        try:
            system.run(['nginx', '-t'])
        except Exception:
            LOG_FORMAT.unlink(missing_ok=True)      # outro log_format com o mesmo nome, por exemplo: fica o combined
    try:
        from . import offline
        offline.write_soon()
    except OSError:
        pass
    if DEFAULT_VHOST.exists() and DEFAULT_VHOST.read_text() in (OLD_DEFAULT_VHOST_TEXT, PREVIOUS_DEFAULT_VHOST_TEXT, SOON_0818_DEFAULT_VHOST_TEXT):
        try:
            _replace_vhost(DEFAULT_VHOST, DEFAULT_VHOST_TEXT)     # versões anteriores (só 444; sem atualização em tempo real)
        except Exception:
            pass
    if not DEFAULT_VHOST.exists():
        stock = STOCK_DEFAULT.is_symlink() and '/var/www/html' in system._read(str(STOCK_DEFAULT))
        target = STOCK_DEFAULT.resolve() if stock else None
        if STOCK_DEFAULT.exists() and not stock:
            return          # um default_server escrito à mão: não se mexe
        if stock:
            STOCK_DEFAULT.unlink()
        DEFAULT_VHOST.write_text(DEFAULT_VHOST_TEXT)
        try:
            system.run(['nginx', '-t'])
        except Exception:
            DEFAULT_VHOST.unlink(missing_ok=True)
            if target:
                STOCK_DEFAULT.symlink_to(target)
            raise


def route_port(target):
    """Porta interna de um projeto para onde outro encaminha um caminho."""
    if not target or not target.get('deployed_at') or target.get('offline'):
        return None         # desligado: o caminho responde 503 em vez de tentar um processo parado
    found = ports(target)
    if target.get('runtime') == 'app':
        main = [c for c in stack.processes(target) if c.get('path') == '/']
        found = [main[0]['port']] if main else found
    return found[0] if found else None


def route_locations(site, proto):
    """location por cada caminho servido por outro projeto. O caminho segue inteiro (/api/x chega como /api/x)."""
    from . import privateaccess
    private = privateaccess.config(site)
    out = []
    for route in site.get('routes') or []:
        port = route_port(store.site(route['site']))
        path = route['path']
        if not port:
            out.append(privateaccess.open_route(f'location ^~ {path}/ {{ return 503; }}\n    location = {path} {{ return 503; }}', path, private))
            continue
        proxy = (f'        proxy_pass http://127.0.0.1:{port};\n        proxy_http_version 1.1;\n        proxy_set_header Host $host;\n'
                 '        proxy_set_header X-Real-IP $remote_addr;\n'
                 '        # um só salto: quem está do outro lado lê o visitante real (já resolvido do CF-Connecting-IP) sem poder ser enganado\n'
                 '        proxy_set_header X-Forwarded-For $remote_addr;\n'
                 f'        proxy_set_header X-Forwarded-Proto {proto};\n        proxy_set_header Upgrade $http_upgrade;\n'
                 '        proxy_set_header Connection $xdc_connection_upgrade;\n        proxy_read_timeout 120s;\n')
        out.append(privateaccess.open_route(f'location = {path} {{\n{proxy}    }}\n    location ^~ {path}/ {{\n{proxy}    }}', path, private))
    return '\n    '.join(out)


def nginx_text(site):
    root = f"{site_path(site).as_posix()}/current/{site['public_dir']}"
    if site['runtime'] == 'app':
        location = stack.locations(site, site_path(site))
        root = stack.static_root(site, site_path(site)) or root
    elif site['runtime'] in PROXIED:
        location = f'''location / {{
        proxy_pass http://127.0.0.1:{site['port']};
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $xdc_connection_upgrade;
    }}'''
    elif site['runtime'] == 'php':
        location = f'''location / {{ try_files $uri $uri/ /index.php?$query_string; }}
    location ~ \\.php$ {{
        try_files $uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME $realpath_root$fastcgi_script_name;
        fastcgi_pass unix:{site['php_socket']};
    }}'''
    else:
        location = f'location / {{ {html_expires()}try_files $uri $uri/ {static_fallback(site)}; }}'
    if site['runtime'] in {'static', 'php'}:
        # pastas internas que o .htaccess escondia (config, dados): antes das outras locations, para ganharem à do PHP
        from . import htaccess
        try:
            blocked = htaccess.nginx(htaccess.collect(Path(root)))
        except OSError:
            blocked = ''
        if blocked:
            location = blocked + '\n    ' + location
    from . import tunnel
    listen = _listen(site)
    tunnelled = site.get('access') != 'ip' and tunnel.covers(site.get('domain'))
    if tunnelled:
        location = location.replace('X-Forwarded-Proto $scheme', 'X-Forwarded-Proto https')
        listen = tunnel.with_www(listen, site['domain']) + '\n' + tunnel.REAL_IP.rstrip()
    routes = route_locations(site, 'https' if tunnelled else '$scheme')
    from . import privateaccess
    private, private_rules = privateaccess.config(site), ''
    if private['enabled'] and site['runtime'] in privateaccess.SUPPORTED and site.get('access') not in ('ip', 'internal', 'preview'):
        # só o servidor, o Tailscale e a rede de casa passam; os caminhos públicos (p.ex. /api) abrem-se a todos
        public = privateaccess.public_locations(private, location, [r['path'] for r in site.get('routes') or []])
        location = (public + '\n    ' if public else '') + location
        private_rules = '\n' + privateaccess.rules(private).rstrip('\n')
    # cabeçalhos básicos só onde é o Nginx a responder (estático e PHP); uma aplicação Node/.NET define os seus e não se duplicam
    headers = ''
    if site['runtime'] in {'static', 'php'}:
        headers = ('\n    add_header X-Content-Type-Options nosniff always;\n    add_header Referrer-Policy strict-origin-when-cross-origin always;'
                   '\n    add_header X-Frame-Options SAMEORIGIN always;')
    assets = ''
    if (site['runtime'] == 'static' and site.get('build') == 'npm') or (site['runtime'] == 'app' and stack.static_root(site, site_path(site))):
        # Vite, Angular, CRA…: /assets/ tem o hash no nome, nunca muda nesse endereço
        assets = ('\n    location ^~ /assets/ {\n        try_files $uri =404;\n        expires 1y;\n        add_header Cache-Control "public, immutable" always;'
                  '\n        add_header X-Content-Type-Options nosniff always;\n    }')
    # o site declarou a sua política (keel.json): cabeçalhos, áreas privadas e 404 a sério, em vez do que é igual para todos
    from . import webpolicy
    policy, tail = webpolicy.current(site), ''
    if policy:
        fallback = '/index.html' if site['runtime'] == 'app' else static_fallback(site)
        plain = f'location / {{ {html_expires()}try_files $uri $uri/ {fallback}; }}'
        if plain in location:
            headers, main, tail = webpolicy.nginx(policy, html_expires(), https=tunnelled, fallback=fallback)
            location = location.replace(plain, main)
    from . import offline
    return offline.apply(with_upstreams(site, f'''# Managed by XDC Server. Site: {site['id']}
server {{
    {listen}
    root {root};
    index index.html index.php;
    access_log /var/log/nginx/xdc-{site['id']}.access.log{log_format()};
    error_log /var/log/nginx/xdc-{site['id']}.error.log;
    client_max_body_size 32m;
    server_tokens off;
    gzip on;
    gzip_vary on;
    gzip_types text/plain text/css application/javascript application/json application/xml image/svg+xml application/manifest+json;{headers}{private_rules}
    {routes + chr(10) + '    ' if routes else ''}{location}{assets}
    # ficheiros escondidos (.env, .git…) nunca saem; /.well-known/ é público (certificados, security.txt, cartões MCP)
    location ~ /\\.(?!well-known/) {{ deny all; }}{tail}
}}
'''), site)


PROXY_TARGET = re.compile(r'proxy_pass http://127\.0\.0\.1:(\d{2,5})')


def with_upstreams(site, text):
    """Cada `proxy_pass http://127.0.0.1:porta` passa por um upstream com ligações persistentes. Sem isto o Nginx abria
    e fechava uma ligação TCP à aplicação por pedido: num pico de milhares de visitantes esgota portas (TIME_WAIT) e CPU.
    O nome leva o id do site, para dois virtual hosts que apontam à mesma porta não declararem o mesmo upstream."""
    ports = sorted(set(PROXY_TARGET.findall(text)), key=int)
    if not ports:
        return text
    tag = re.sub(r'[^A-Za-z0-9_]', '_', site['id'])
    blocks = ''.join(f'upstream xdc_{tag}_{p} {{\n    server 127.0.0.1:{p} max_fails=0;\n    keepalive 64;\n    keepalive_requests 10000;\n    keepalive_timeout 60s;\n}}\n'
                     for p in ports)
    body = PROXY_TARGET.sub(lambda m: f'proxy_pass http://xdc_{tag}_{m[1]}', text)
    head, _, rest = body.partition('\n')
    return f'{head}\n{blocks}{rest}'


def drop_vhost(site):
    """Projeto só interno: não tem virtual host (nenhum nome nem porta pública chega a ele)."""
    path = Path('/etc/nginx/conf.d') / f"xdc-{site['id']}.conf"
    if path.exists():
        previous = path.read_text()
        path.unlink()
        try:
            system.run(['nginx', '-t'])
            system.run(['systemctl', 'reload', 'nginx'])
        except Exception:
            path.write_text(previous)
            raise


def refresh_routes_to(site_id, log=print):
    """Os sites que encaminham um caminho para este projeto voltam a ler a porta dele (pode ter mudado neste deploy)."""
    for other in store.sites():
        if other['id'] != site_id and other.get('deployed_at') and any(r.get('site') == site_id for r in other.get('routes') or []):
            try:
                rewrite_nginx(other)
                log(f"Caminhos de «{other['id']}» atualizados.")
            except Exception as exc:
                log(f"Aviso: não consegui atualizar os caminhos de «{other['id']}» ({exc}).")


def publish_nginx(site):
    if site.get('access') in ('internal', 'preview'):
        drop_vhost(site)
        return
    ensure_nginx_base()
    from . import offline
    snippet_changed = offline.prepare(site)     # página do site fora do ar + ficheiro incluído pelo Nginx
    path = Path('/etc/nginx/conf.d') / f"xdc-{site['id']}.conf"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        current = path.read_text()
        # A configuração com TLS do Certbot é preservada: só se acerta o fallback das aplicações de página única.
        from . import tunnel
        if 'managed by Certbot' not in current or (site.get('access') != 'ip' and tunnel.covers(site.get('domain'))):
            updated = nginx_text(site)
        elif site.get('runtime') == 'static':
            updated = current.replace('try_files $uri $uri/ =404;', f'try_files $uri $uri/ {static_fallback(site)};')
        else:
            updated = current
        updated = offline.apply(updated, site)      # site desligado: também nos ficheiros do Certbot
        if updated == current:
            system.run(['nginx', '-t'])
            if snippet_changed:                 # o virtual host é o mesmo mas o ficheiro incluído mudou (outro estado do site)
                system.run(['systemctl', 'reload', 'nginx'])
        else:
            _replace_vhost(path, updated)
        return
    path.write_text(nginx_text(site))
    try:
        system.run(['nginx', '-t'])
        system.run(['systemctl', 'reload', 'nginx'])
    except Exception:
        path.unlink(missing_ok=True)
        raise


def _exec_start(site):
    if site['runtime'] == 'python':
        from .apis import _systemd_quote
        return '/bin/sh -c ' + _systemd_quote('exec ' + site['start_command'])
    return stack.node_launch(site_path(site) / 'current')[0]


def rewrite_nginx(site):
    """Reescreve o vhost (usado ao mudar o modo de acesso). Repõe o ficheiro anterior se o Nginx recusar."""
    if site.get('access') in ('internal', 'preview'):
        drop_vhost(site)
        return
    ensure_nginx_base()
    from . import offline
    offline.prepare(site)
    _replace_vhost(Path('/etc/nginx/conf.d') / f"xdc-{site['id']}.conf", nginx_text(site))


def _replace_vhost(path, text):
    previous = path.read_text() if path.exists() else None
    path.write_text(text)
    try:
        system.run(['nginx', '-t'])
        system.run(['systemctl', 'reload', 'nginx'])
    except Exception:
        if previous is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(previous)
        raise


def deploy_manual(site, log):
    """Site sem repositório: a pasta pública é shared/www, onde os ficheiros são enviados pelo gestor de ficheiros."""
    base, user = site_path(site), user_for(site)
    www = base / 'shared' / 'www'
    www.mkdir(parents=True, exist_ok=True)
    for directory in (base, base / 'shared', www):
        safefs.chmod_dir(directory, 0o755)
    if not any(www.iterdir()):
        from . import offline
        safefs.write_new(www / 'index.html', offline.page(site, mode='soon'))    # «Em breve» até enviares os ficheiros
    system.run(['chown', '-R', f'{user}:{user}', str(base / 'shared')])
    switch(base / 'current', www)
    adapt_php(site, log)
    publish_nginx(site)
    socket = site.get('php_socket')
    site = store.site(site['id']) or site
    site.update(status='deployed', deployed_at=time.time(), commit=None, commit_info=None, php_socket=socket)
    store.save_site(site)
    verify_published(site, log)
    from . import cfmanage
    cfmanage.purge_after_deploy(site, log)
    from . import previews
    previews.schedule(site['id'], delay=3)     # a captura da lista de sites, em segundo plano
    from . import healthmonitor
    healthmonitor.after_deploy(site, log)      # na primeira publicação: monitor de disponibilidade do endereço público
    log(f'Pasta pública pronta: {www}. Envia os ficheiros em Sites → Ficheiros.')


def node_service(site):
    user = user_for(site)
    launch_path = stack.node_launch(site_path(site) / 'current')[1] if site['runtime'] == 'node' else None
    extra = f'Environment=PATH={launch_path}\n' if launch_path else ''
    text = f'''[Unit]
Description=XDC site {site['id']}
After=network-online.target postgresql.service mariadb.service redis-server.service docker.service
Wants=network-online.target
[Service]
Type=simple
User={user}
Group={user}
WorkingDirectory={site_path(site)}/current
Environment=NODE_ENV=production
Environment=PORT={site['port']}
Environment=HOST=127.0.0.1
Environment=HOME={user_home(user) or '/nonexistent'}
{extra}EnvironmentFile=-{site_path(site)}/shared/.env
ExecStart={_exec_start(site)}
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths={site_path(site)} {user_home(user) or site_path(site)}
CPUAccounting=true
MemoryAccounting=true
{limit_lines(site)}# milhares de ligações em simultâneo (e um processo por núcleo, se a app usar cluster): o limite de origem é 1024 ficheiros
LimitNOFILE=65536
TasksMax=1024
[Install]
WantedBy=multi-user.target
'''
    Path(f"/etc/systemd/system/xdc-site-{site['id']}.service").write_text(text)  # node e python
    system.run(['systemctl', 'daemon-reload'])
    system.run(['systemctl', 'enable', f"xdc-site-{site['id']}"])
    system.run(['systemctl', 'restart', f"xdc-site-{site['id']}"])


def docker_compose(site, release, *args, timeout=1800):
    """Corre `docker compose` na release. O ficheiro vem do repositório, por isso é validado antes (containers.lint). O ambiente é limpo:
    com o do painel, um `${XDC_SECRET_KEY}` no Compose do repositório entregava ao container a chave que cifra os segredos."""
    env = {'PORT': str(site['port']), 'COMPOSE_PROJECT_NAME': 'xdc-' + site['id'], **{k: os.environ[k] for k in ('HOME', 'DOCKER_HOST', 'DOCKER_CONFIG') if os.environ.get(k)}}
    extra = ['--env-file', str(site_path(site) / 'shared' / '.env')] if (site_path(site) / 'shared' / '.env').exists() else []
    return system.run([*clean_env(env), 'docker', 'compose', '-p', 'xdc-' + site['id'], '-f', str(release / site.get('compose_file', 'docker-compose.yml')), *extra, *args], cwd=str(release), timeout=timeout)


def docker_up(site, release, log):
    import json as _json
    from . import containers
    if not shutil.which('docker'):
        raise RuntimeError('Instala o Docker antes de publicar sites Docker.')
    config = _json.loads(docker_compose(site, release, 'config', '--format', 'json', timeout=60))
    errors, warnings = containers.lint(config, release)
    if errors:
        raise RuntimeError('Compose do repositório recusado: ' + ' '.join(errors))
    for w in warnings:
        log('Aviso: ' + w)
    log(docker_compose(site, release, 'up', '-d', '--build', '--remove-orphans'))


RELEASE_TIMEOUT = (30, 3600)


def release_command_args(site, release, timeout):
    """Comando de publicação como uma unidade systemd temporária: o mesmo isolamento das tarefas agendadas (utilizador do projeto,
    shared/.env por EnvironmentFile — os segredos nunca aparecem na linha de comando —, ProtectSystem, PrivateTmp), mas na pasta da
    versão NOVA. `--wait --pipe` devolve o código de saída e a saída do comando."""
    base, user = site_path(site).as_posix(), user_for(site)
    release = Path(release).as_posix()
    home = Path(user_home(user) or base).as_posix()
    path = ':'.join([f'{release}/.venv/bin', f'{release}/node_modules/.bin', f'{release}/vendor/bin',
                     '/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'])
    props = [f'User={user}', f'Group={user}', f'WorkingDirectory={release}', f'Environment=HOME={home}', f'Environment=PATH={path}',
             'Environment=DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1', 'Environment=XDC_RELEASE=1', f'EnvironmentFile=-{base}/shared/.env',
             'NoNewPrivileges=true', 'PrivateTmp=true', 'ProtectSystem=strict', 'ProtectHome=true', f'ReadWritePaths={base} {home}',
             f'RuntimeMaxSec={timeout}', 'Nice=5']
    return ['systemd-run', '--quiet', '--collect', '--wait', '--pipe', '--service-type=exec',
            f"--unit=xdc-release-{site['id']}-{time.time_ns() // 1_000_000}", *[x for p in props for x in ('-p', p)],
            '--', '/bin/sh', '-c', 'exec ' + site['release_command'].strip()]


def run_release_command(site, release, log):
    """Comando de publicação (p.ex. as migrações da base de dados): corre na versão nova DEPOIS do build e ANTES de ela entrar no ar.
    Sem isto, uma versão que precisa de colunas novas arrancava com o esquema antigo e respondia 500 até a migração correr.
    Se falhar, a publicação pára aqui e a versão anterior continua no ar, sem tocar em nada."""
    command = (site.get('release_command') or '').strip()
    if not command:
        return
    if not START_COMMAND.fullmatch(command):
        raise RuntimeError('Comando de publicação inválido: só programa e argumentos simples. Corrige-o em Git e deploys → Antes de pôr no ar.')
    timeout = max(RELEASE_TIMEOUT[0], min(RELEASE_TIMEOUT[1], int(site.get('release_timeout') or 300)))
    log(f'A correr o comando de publicação na versão nova (antes de a pôr no ar): {command}')
    started = time.time()
    try:
        output = system.run(release_command_args(site, release, timeout), timeout=timeout + 30)
    except Exception as exc:
        raise RuntimeError('O comando de publicação falhou: a versão nova NÃO entrou no ar e a anterior continua a funcionar.\n'
                           + str(exc)[-4000:]) from None
    if output.strip():
        log(output.strip()[-4000:])
    log(f'✓ Comando de publicação concluído em {time.time() - started:.1f} s.')


def switch(link, release):
    temporary = link.parent / '.current-next'
    temporary.unlink(missing_ok=True)
    temporary.symlink_to(release, target_is_directory=True)
    temporary.replace(link)


def deploy(site_id, log):
    system.require_linux()
    site = validate(store.site(site_id) or {})
    if not system.capabilities()['systemd']:
        raise RuntimeError('Esta operação requer instalação como serviço privilegiado numa máquina Linux com systemd.')
    runtimes.ensure_nginx(log, site)
    if site.get('runtime') == 'php':
        runtimes.ensure_php(log)
    if site.get('runtime') == 'docker':
        runtimes.ensure_docker(log)
    base = site_path(site)
    provision_user(site)
    ROOT.mkdir(parents=True, exist_ok=True)
    ROOT.chmod(0o755)
    if site.get('source') == 'manual':
        return deploy_manual(site, log)
    release, info = prepare_release(site, base, user_for(site), log)
    try:
        previous, before = _put_live(site, base, release, log)
    except Exception:
        # uma versão que não entrou no ar não fica no disco a empurrar para fora, na limpeza, a última que funcionou
        if not (base / 'current').exists() or (base / 'current').resolve() != release.resolve():
            shutil.rmtree(release, ignore_errors=True)
        raise
    commit = info['sha']
    learned = {k: site[k] for k in ('public_dir', 'compose_file', 'php_socket', 'spa_detected') if k in site}
    active = run_config(site)
    site = store.site(site_id) or site
    site.update(learned)
    site.update(commit=commit, commit_info=info, previous_commit=site.get('commit'), previous_commit_info=site.get('commit_info'), deployed_at=time.time(),
                previous=str(previous) if previous else None, status='deployed', active_config=active, previous_config=before if previous else None)
    site.pop('rejected_sha', None)
    store.save_site(site)
    store.execute('DELETE FROM settings WHERE key=?', (f'git:status:site:{site_id}',))
    prune_releases(base, protect=protected_releases(site))
    from . import offline
    if site.get('offline') and offline.keeps_running(site):
        # «Em desenvolvimento» com acesso de desenvolvimento: a versão nova já corre, só quem tem a senha a vê
        log('Site em desenvolvimento: a versão nova já está a correr e só quem tem a senha de desenvolvimento a vê.')
    elif site.get('offline'):
        # publicado enquanto está desligado: a release nova fica pronta, mas o site continua desligado até o voltares a ligar
        offline.stop_processes(site, log)
        log('O site continua desligado: a versão nova entra quando o voltares a ligar.')
    else:
        verify_published(site, log)
    from . import cfmanage
    cfmanage.purge_after_deploy(site, log)
    from . import previews
    previews.schedule(site['id'], delay=3)     # a captura da lista de sites, em segundo plano
    from . import healthmonitor
    healthmonitor.after_deploy(site, log)      # na primeira publicação: monitor de disponibilidade do endereço público
    try:
        from . import schedules
        if schedules.refresh_site(site):
            log('Tarefas agendadas atualizadas para a versão nova.')
    except Exception as exc:
        log(f'Aviso: não consegui atualizar as tarefas agendadas ({exc}).')
    log(f"Release publicada: {commit[:12]} · {info.get('message', '')}")


# O que faz uma versão arrancar. Fica guardado com a versão que está no ar e com a anterior: voltar atrás repõe as duas coisas.
RUN_CONFIG = ('runtime', 'build', 'public_dir', 'compose_file', 'php_socket', 'spa_detected', 'start_command', 'components')


def run_config(site):
    return json.loads(json.dumps({k: site[k] for k in RUN_CONFIG if k in site}))


def activate(site, release, log, before=None):
    """Põe uma versão no ar e confirma que responde: troca a ligação, escreve e arranca os serviços, espera por eles e publica o Nginx.
    É a mesma rotina para publicar e para voltar atrás. `before`: como o site corria, para retirar serviços que deixam de existir."""
    switch(site_path(site) / 'current', release)
    if site['runtime'] == 'docker':
        docker_up(site, release, log)
    if site['runtime'] in SERVICED:
        node_service(site)
    if site['runtime'] in PROXIED:
        stack.wait_healthy(site['port'], unit=f"xdc-site-{site['id']}" if site['runtime'] in SERVICED else None)
    if site['runtime'] == 'app':
        start_app(site, log)
    publish_nginx(site)
    drop_old_service(site, log)
    extra = sorted(set(units(before or {})) - set(units(site)))
    for unit in extra:
        system.run(['systemctl', 'disable', '--now', unit], check=False)
        (Path('/etc/systemd/system') / f'{unit}.service').unlink(missing_ok=True)
        log(f'Serviço {unit} retirado: esta versão não o usa.')
    if extra:
        system.run(['systemctl', 'daemon-reload'], check=False)
    refresh_routes_to(site['id'], log)


def reactivate(site, release, log, before=None):
    """Depois de uma falha, volta a pôr no ar a versão que lá estava. Devolve se ela respondeu."""
    try:
        activate(site, release, log, before=before)
        return True
    except Exception as exc:
        log(f'ATENÇÃO: a versão que estava no ar foi reposta, mas também não respondeu ({str(exc)[:600]}).')
        return False


def _put_live(site, base, release, log):
    """Verifica a versão já construída, corre o comando de publicação e põe-na no ar. Devolve (versão anterior, como ela arrancava)."""
    before = site.get('active_config') or run_config(store.site(site['id']) or site)
    if site['runtime'] == 'static':
        adapt_static(site, release, log)
    adapt_php(site, log)
    public = release / site['public_dir']
    if not public.is_dir() or not public.resolve().is_relative_to(release.resolve()):
        raise RuntimeError(f"O diretório público «{site['public_dir']}» não existe ou sai da release. Confirma a pasta gerada pelo build.")
    from . import webpolicy
    try:
        if webpolicy.load(site, release):
            log(f'Política do site ({webpolicy.FILE}): cabeçalhos de segurança, áreas privadas e página 404 aplicados no Nginx.')
    except ValueError as exc:
        raise RuntimeError(f'{exc} A versão nova NÃO entrou no ar e a anterior continua a funcionar.') from None
    previous = (base / 'current').resolve() if (base / 'current').exists() else None
    run_release_command(site, release, log)        # migrações e afins: antes de a versão nova entrar no ar (falha = nada muda)
    running = {**site, **before}
    try:
        activate(site, release, log, before=running if previous else None)
    except Exception:
        if previous:
            log('A versão nova não ficou de pé: a repor a que estava no ar…')
            reactivate(running, previous, log, before=site)
        else:
            (base / 'current').unlink(missing_ok=True)
            if units(site):
                for unit in units(site):
                    system.run(['systemctl', 'disable', '--now', unit], check=False)
            elif site['runtime'] == 'docker':
                system.run(['docker', 'compose', '-p', 'xdc-' + site['id'], 'down'], check=False)
        raise
    return previous, before


def rollback(site_id, log):
    """Volta à versão anterior com o arranque que ela tinha e só a dá por reposta depois de responder. Se não responder, fica a atual."""
    system.require_linux()
    site = store.site(site_id)
    if not site or not site.get('previous'):
        raise RuntimeError('Não existe uma release anterior.')
    base = site_path(site)
    previous = Path(site['previous'])
    if not previous.resolve().is_relative_to((base / 'releases').resolve()) or not previous.is_dir():
        raise RuntimeError('Release anterior inválida.')
    current = (base / 'current').resolve()
    active = site.get('active_config') or run_config(site)
    target = {**site, **(site.get('previous_config') or {})}
    from . import offline
    stopped = site.get('offline') and not offline.keeps_running(site)
    if stopped:
        switch(base / 'current', previous)
        try:
            publish_nginx(target)
        except Exception:
            switch(base / 'current', current)
            raise
        log('O site está desligado: a versão anterior fica ativa quando o voltares a ligar.')
    else:
        try:
            activate(target, previous, log, before=site)
        except Exception as exc:
            log('A versão anterior não ficou de pé: a repor a que estava no ar…')
            back = reactivate({**site, **active}, current, log, before=target)
            raise RuntimeError(('Não voltei atrás: a versão anterior não respondeu e a que estava no ar continua a funcionar.\n' if back else
                                'Não consegui voltar atrás e a versão que estava no ar também não respondeu. Vê os logs do projeto.\n') + str(exc)) from exc
    if target.get('start_command') != site.get('start_command'):
        log(f"Comando de arranque reposto com a versão: {target.get('start_command') or 'o do projeto'}")
    rejected = site.get('commit')
    site = {**(store.site(site_id) or site), **(site.get('previous_config') or {})}
    site.update(previous=str(current), commit=site.get('previous_commit') or rejected, previous_commit=rejected, deployed_at=time.time(),
                commit_info=site.get('previous_commit_info') or {}, previous_commit_info=site.get('commit_info'),
                active_config=run_config(target), previous_config=active, rejected_sha=rejected)
    store.save_site(site)
    if site.get('auto_deploy'):
        log(f"A publicação automática não volta a pôr {str(rejected or '')[:12]} no ar: espera pelo próximo commit.")
    if stopped:
        return
    status = verify_published(site, log)
    from . import cfmanage
    cfmanage.purge_after_deploy(site, log)
    if status is None or status < 400:
        log('✓ Versão anterior reposta' + (' e a responder.' if status else '.'))
    else:
        log(f'Versão anterior reposta, mas o endereço responde HTTP {status}: confirma o site.')


def site_metrics(site):
    base = site_path(site)
    result = {'cpu_ns': None, 'memory': None, 'tasks': None, 'active': None, 'size': None, 'files': [], 'components': []}
    if base.exists():
        result['files'] = [{'name': p.name, 'directory': p.is_dir(), 'symlink': p.is_symlink()} for p in base.iterdir()]
    if system.capabilities()['systemd']:
        states = []
        for unit in units(site):
            raw = system.run(['systemctl', 'show', unit, '-p', 'CPUUsageNSec', '-p', 'MemoryCurrent', '-p', 'TasksCurrent', '-p', 'ActiveState'], check=False)
            values = dict(line.split('=', 1) for line in raw.splitlines() if '=' in line)
            for source, target in [('CPUUsageNSec', 'cpu_ns'), ('MemoryCurrent', 'memory'), ('TasksCurrent', 'tasks')]:
                value = values.get(source, '')
                if value.isdigit() and int(value) < 2**63:
                    result[target] = (result[target] or 0) + int(value)
            states.append(values.get('ActiveState'))
            result['components'].append({'unit': unit, 'active': values.get('ActiveState')})
        if states:
            result['active'] = 'active' if all(x == 'active' for x in states) else next((x for x in states if x != 'active'), None)
    return result


def remove(site_id, files, log):
    """Retira o site do servidor. Sem `files`, a pasta com releases, ficheiros enviados e ambiente fica no disco."""
    site = store.site(site_id)
    if not site:
        raise RuntimeError('Site não encontrado.')
    base = site_path(site)
    if system.LINUX:
        from . import tunnel
        tunnel.stop_quick(site_id)
        found = Path('/etc/systemd/system')
        owned = {*units(site), f'xdc-site-{site_id}', *(f'xdc-site-{site_id}-{c["id"]}' for c in site.get('components') or [])}
        removed_units = False
        for unit in sorted(owned):
            path = found / f'{unit}.service'
            if path.exists():
                system.run(['systemctl', 'disable', '--now', unit], check=False)
                path.unlink()
                removed_units = True
                log(f'Serviço {unit} removido.')
        if removed_units:
            system.run(['systemctl', 'daemon-reload'])
        if site.get('fw_opened'):
            from . import fwaccess
            fwaccess.close_site_ports(site, log)
        if site.get('runtime') == 'docker' and shutil.which('docker'):
            log(system.run(['docker', 'compose', '-p', 'xdc-' + site_id, 'down', '--remove-orphans', *(['--volumes'] if files else [])], check=False, timeout=300))
        configs = Path('/etc/nginx/conf.d')
        vhosts = [p for p in [configs / f'xdc-{site_id}.conf', *configs.glob(f'xdc-{site_id}--*.conf')] if p.exists()]
        for path in vhosts:
            path.unlink()
            log(f'Virtual host {path.name} removido.')
        if vhosts and shutil.which('nginx'):
            system.run(['nginx', '-t'])
            system.run(['systemctl', 'reload', 'nginx'], check=False)
        if files:
            if base.exists():
                shutil.rmtree(base)
                log(f'Ficheiros apagados: {base}')
            user = user_for(site)
            system.run(['userdel', user], check=False)
            shutil.rmtree(HOMES / user, ignore_errors=True)
        elif base.exists():
            log(f'Os ficheiros ficaram em {base}.')
    for row in store.query('SELECT name, config FROM domains'):
        if json.loads(row['config']).get('site') == site_id:
            store.execute('DELETE FROM domains WHERE name=?', (row['name'],))
    for key in (f'hook:{site_id}', f'git:status:site:{site_id}'):
        store.execute('DELETE FROM settings WHERE key=?', (key,))
    store.execute('DELETE FROM sites WHERE id=?', (site_id,))
    from . import previews
    previews.forget(site_id)
    from . import healthmonitor
    if healthmonitor.forget(site_id):
        log('Monitorização de disponibilidade do projeto removida.')
    store.execute('DELETE FROM settings WHERE key=?', (f'siteaudit:{site_id}',))
    from . import appmetrics, schedules
    schedules.purge(site_id, log)          # temporizadores e serviços das tarefas agendadas do projeto
    appmetrics.forget(site_id)
    log('Site eliminado do painel.')


def env_path(site):
    return site_path(site) / 'shared' / '.env'


def environment(site):
    """Valores do `.env` do projeto, só para uso no próprio servidor (a API devolve apenas os nomes)."""
    return envfile.read(env_path(site))


def environment_keys(site):
    return list(environment(site))


def save_environment(site, values, mode='replace', remove=(), dotenv='', generate=None):
    """Grava o `.env` do projeto. `replace` troca o conjunto; `merge` acrescenta e altera sem apagar o resto.
    Funciona antes do primeiro deploy, para a aplicação arrancar já com a configuração."""
    system.require_linux()
    base = site_path(site)
    shared = base / 'shared'
    if base.is_symlink() or shared.is_symlink():
        raise RuntimeError('A pasta partilhada do projeto não é segura (ligação simbólica).')
    existing = environment(site)
    # NODE_ENV, HOST… escritas à mão no servidor: ficam no ficheiro (só se apagam de propósito) e já não impedem gravar as outras
    kept = {k: v for k, v in existing.items() if envfile.managed(k) and k not in (remove or ())}
    current = {k: v for k, v in existing.items() if not envfile.managed(k)} if mode == 'merge' else {}
    result, skipped = envfile.merged(current, values, remove, dotenv, generate)
    for name, value in result.items():
        envfile.check(name, value)
    if not shared.is_dir():
        shared.mkdir(parents=True, mode=0o700)
    envfile.write(shared / '.env', result, keep=kept if mode == 'merge' else {})
    own_environment(site)
    return {'keys': list(result), 'skipped': skipped}


def managed_environment(site):
    """O que o painel define no serviço (valores conhecidos e sem segredo), para a página mostrar como só leitura."""
    if site.get('runtime') not in SERVICED:
        return []
    return [{'name': 'NODE_ENV', 'value': 'production'}, {'name': 'PORT', 'value': str(site.get('port') or '')},
            {'name': 'HOST', 'value': '127.0.0.1'}]


def environment_list(site):
    """Todas as variáveis do `.env` (sem valores), com o que o painel gere marcado como só leitura."""
    values = environment(site)
    rows = [{'name': k, 'managed': envfile.managed(k), 'public': k.startswith(envfile.PUBLIC_PREFIXES), 'empty': not v, 'in_file': True}
            for k, v in values.items()]
    rows += [{'name': m['name'], 'managed': True, 'public': False, 'empty': False, 'in_file': False, 'value': m['value']}
             for m in managed_environment(site) if m['name'] not in values]
    return rows


def own_environment(site):
    """O utilizador isolado do projeto é o dono: o serviço (e o PHP) lê o ficheiro, os outros projetos não."""
    shared = site_path(site) / 'shared'
    try:
        user = user_for(site)
        system.run(['id', '-u', user])
        safefs.chown(user, shared, shared / '.env')
    except (OSError, RuntimeError, KeyError):
        pass   # antes do primeiro deploy o utilizador ainda não existe: o deploy acerta o dono


def remember_config(site):
    """A versão no ar respondeu com este arranque: é a ele que uma publicação falhada tem de regressar."""
    fresh = store.site(site['id'])
    if fresh:
        fresh['active_config'] = run_config(site)
        store.save_site(fresh)


def restart(site, log):
    """Reinicia o projeto sem voltar a construir, para carregar variáveis novas."""
    current = site_path(site) / 'current'
    if not current.exists():
        log('O projeto ainda não foi publicado: as variáveis entram na primeira publicação.')
        return
    if site['runtime'] == 'docker':
        docker_up(site, current.resolve(), log)
    elif site['runtime'] in SERVICED:
        node_service(site)
        stack.wait_healthy(site['port'], unit=f"xdc-site-{site['id']}")
        remember_config(site)
    elif site['runtime'] == 'app':
        start_app(site, log)
        remember_config(site)
    else:
        if site['runtime'] == 'php':
            link = current / '.env'
            if not link.exists():
                link.symlink_to(env_path(site))
            log('Sites PHP leem o .env a cada pedido: não há nada para reiniciar.')
        else:
            log('Site estático: as variáveis VITE_/REACT_APP_ entram no próximo «Publicar».')
        return
    log('✓ Reiniciado com as variáveis novas.')


def browse(site, relative=''):
    base = site_path(site)
    if not base.exists():
        return {'path': relative, 'entries': []}
    if '\\' in relative or any(part == '..' for part in Path(relative).parts) or Path(relative).is_absolute():
        raise ValueError('Caminho inválido.')
    target = (base / relative).resolve()
    if not target.is_relative_to(base.resolve()) or not target.is_dir():
        raise ValueError('Diretório fora do site ou inexistente.')
    entries = []
    for path in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        try:
            info = path.lstat()
            inside = path.resolve().is_relative_to(base.resolve())
            entries.append({'name': path.name, 'directory': path.is_dir() and inside, 'symlink': path.is_symlink(),
                            'size': info.st_size if not path.is_dir() else None, 'modified': info.st_mtime})
        except OSError:
            pass
        if len(entries) >= 500:
            break
    return {'path': relative, 'entries': entries}


def tls(site_id, email):
    system.require_linux()
    site = store.site(site_id)
    if site and site.get('access') == 'ip':
        raise ValueError('O HTTPS exige um domínio. Muda o acesso para domínio primeiro.')
    if not site or not site.get('deployed_at'):
        raise RuntimeError('Publica o site antes de emitir o certificado.')
    if not re.fullmatch(r'[A-Za-z0-9._+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', email):
        raise ValueError('Email inválido.')
    from . import tunnel
    if tunnel.covers(site['domain']):
        return 'O HTTPS deste domínio já é feito pela Cloudflare (túnel): não é preciso certificado no servidor.'
    return system.run(['certbot', '--nginx', '--non-interactive', '--agree-tos', '--redirect', '-m', email, '-d', site['domain']], timeout=300)
