#!/usr/bin/env bash
# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:887927d693ecc110 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
# XDC Control — instalador e atualizador (idempotente).
#
#   Instalar / atualizar:  curl -fsSL https://raw.githubusercontent.com/X-Delta-Core/xdc-keel.server/main/scripts/install.sh | sudo bash
#   A partir de um clone:  sudo bash scripts/install.sh
#   Repositório privado:   curl -fsSL … | sudo XDC_GITHUB_TOKEN=github_pat_… bash
#   Remover o painel:      sudo bash scripts/install.sh --uninstall [--purge]
#
# Variáveis: XDC_TAILSCALE_AUTHKEY=tskey-auth-… (liga o Tailscale para a aplicação Vigil), XDC_TAILSCALE=0 (sem Tailscale), XDC_SCREEN=0 (sem ecrã de estado no monitor),XDC_LANG (en|pt|pt-br|es|fr|de; por omissão en, perguntado na primeira instalação), XDC_REPO, XDC_BRANCH, XDC_COMMIT (fixa um commit), XDC_GITHUB_TOKEN, XDC_PORT, XDC_TUNE=0 (sem otimizações do sistema).
# Não instala nem substitui servidores web; os dados ficam em /var/lib/xdc-panel e nunca são tocados numa atualização.
set -euo pipefail

TARGET=/opt/xdc-panel
DATA=/var/lib/xdc-panel
ENV_FILE=/etc/xdc-panel/panel.env
REPO=${XDC_REPO:-https://github.com/X-Delta-Core/xdc-keel.server.git}
BRANCH=${XDC_BRANCH:-main}

say()  { printf '\033[1;34m▸\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m✓\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }
# m 'texto em inglês' 'texto em português': as mensagens do instalador seguem o idioma escolhido.
m()    { if [[ ${UI_LANG:-en} == pt* ]]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }

# Primeira instalação: pergunta o idioma (inglês por omissão). Numa atualização mantém o que estava.
choose_language() {
    local answer='' wanted=${XDC_LANG:-}
    if [[ -f $ENV_FILE ]]; then
        UI_LANG=$(grep -s '^XDC_LANG=' "$ENV_FILE" | cut -d= -f2 || true); UI_LANG=${UI_LANG:-pt}  # instalações anteriores à escolha eram em português
        return 0
    fi
    # com «curl | sudo bash» a entrada normal é o próprio script: a pergunta lê do terminal
    if [[ -z $wanted ]] && (: </dev/tty) 2>/dev/null; then
        {
            printf '\n  Choose the panel language:\n\n'
            printf '    1) English (default)\n    2) Português (Portugal)\n    3) Português (Brasil)\n'
            printf '    4) Español\n    5) Français\n    6) Deutsch\n\n  Language [1]: '
        } >/dev/tty
        read -r -t 60 answer </dev/tty || { answer=''; printf '\n' >/dev/tty; }
    fi
    case ${wanted:-$answer} in
        2|pt) UI_LANG=pt ;; 3|pt-br|pt_BR) UI_LANG=pt-br ;; 4|es) UI_LANG=es ;; 5|fr) UI_LANG=fr ;; 6|de) UI_LANG=de ;;
        *) UI_LANG=en ;;
    esac
}

[[ $(id -u) -eq 0 ]] || die 'Run with sudo. / Executa com sudo.'
[[ -d /run/systemd/system ]] || die 'XDC Control needs Linux with systemd. / Precisa de Linux com systemd.'

if [[ ${1:-} == --uninstall ]]; then
    # corre a partir de uma cópia: o próprio script vive em /opt/xdc-panel, que vai ser apagado
    if [[ ${XDC_UNINSTALL_COPY:-} != 1 && -f ${BASH_SOURCE[0]:-} ]]; then
        COPY=$(mktemp /tmp/xdc-uninstall.XXXXXX); cp "${BASH_SOURCE[0]}" "$COPY"; XDC_UNINSTALL_COPY=1 exec bash "$COPY" "$@"
    fi
    PURGE=0; [[ ${2:-} == --purge ]] && PURGE=1
    CONSOLE=$(grep -s '^XDC_CONSOLE_USER=' "$ENV_FILE" | cut -d= -f2 || true); CONSOLE=${CONSOLE:-xdcadmin}  # sem painel instalado o grep falha: não pode parar o script
    say 'A parar e a remover o painel…'
    if [[ -x /usr/local/bin/xdc-screen ]]; then /usr/local/bin/xdc-screen disable >/dev/null 2>&1 || true; fi
    rm -f /usr/local/bin/xdc-screen
    systemctl disable --now xdc-panel 2>/dev/null || true
    rm -f /etc/systemd/system/xdc-panel.service
    rm -rf "$TARGET"
    if [[ $PURGE == 1 ]]; then
        say 'A remover tudo o que o painel criou (sites, contas, regras e dados)…'
        # sites e APIs publicados pelo painel: serviços, vhosts do Nginx e pools PHP marcados como geridos
        for u in /etc/systemd/system/xdc-site-*.service /etc/systemd/system/xdc-api-*.service /etc/systemd/system/xdc-tunnel.service /etc/systemd/system/xdc-quick-*.service; do
            [[ -f $u ]] || continue; n=$(basename "$u"); systemctl disable --now "$n" >/dev/null 2>&1 || true; rm -f "$u"
        done
        if [[ -d /etc/nginx/conf.d ]]; then
            for c in /etc/nginx/conf.d/*.conf; do [[ -f $c ]] && head -n 3 "$c" | grep -q 'Managed by XDC' && rm -f "$c"; done
            command -v nginx >/dev/null && nginx -t >/dev/null 2>&1 && systemctl reload nginx >/dev/null 2>&1 || true
        fi
        for p in /etc/php/*/fpm/pool.d/xdc-api-*.conf; do [[ -f $p ]] && rm -f "$p"; done
        if command -v docker >/dev/null 2>&1; then
            docker ps -a --format '{{.ID}} {{.Label "com.docker.compose.project"}}' 2>/dev/null | awk '$2 ~ /^xdc-/ {print $1}' | xargs -r docker rm -f >/dev/null 2>&1 || true
        fi
        # regras e ajustes escritos pelo painel
        rm -f /etc/cron.d/xdc-panel /etc/sudoers.d/xdc-console /etc/sysctl.d/99-xdc-tuning.conf /etc/systemd/journald.conf.d/99-xdc.conf /etc/fail2ban/jail.d/xdc.local
        if [[ -f /etc/ssh/sshd_config.d/99-xdc.conf ]]; then
            rm -f /etc/ssh/sshd_config.d/99-xdc.conf
            if command -v sshd >/dev/null 2>&1 && sshd -t 2>/dev/null; then systemctl reload ssh >/dev/null 2>&1 || systemctl reload sshd >/dev/null 2>&1 || true; fi
        fi
        systemctl is-active --quiet fail2ban 2>/dev/null && systemctl reload fail2ban >/dev/null 2>&1 || true
        # contas: só as que o painel criou (utilizadores dos sites e a conta da consola)
        for u in $(getent passwd | awk -F: '$1 ~ /^xdc-/ {print $1}'); do userdel "$u" >/dev/null 2>&1 || true; done
        if getent passwd "$CONSOLE" | cut -d: -f5 | grep -q 'XDC Control consola'; then pkill -u "$CONSOLE" >/dev/null 2>&1 || true; userdel -r "$CONSOLE" >/dev/null 2>&1 || true; fi
        rm -rf "$DATA" /etc/xdc-panel /srv/xdc /var/www/xdc-acme
        systemctl daemon-reload; sysctl --system >/dev/null 2>&1 || true
        [[ ${XDC_UNINSTALL_COPY:-} == 1 ]] && rm -f "${BASH_SOURCE[0]:-}" || true  # só apaga a cópia temporária (em modo curl | bash não há ficheiro)
        echo
        ok 'Tudo removido: o servidor ficou sem o painel, sem os sites que ele geria e sem as contas que ele criou.'
        echo '  Ficam os pacotes do sistema (Nginx, Docker, PHP, Node…) e as regras da firewall. Se quiseres voltar ao estado de fábrica da firewall: sudo ufw reset'
        echo '  Os ajustes de kernel voltam ao predefinido no próximo reinício (sudo reboot).'
    else
        systemctl daemon-reload
        ok "Painel removido. Dados mantidos em $DATA e $ENV_FILE (usa --uninstall --purge para apagar tudo)."
    fi
    exit 0
fi

# ---------------------------------------------------------------- idioma
choose_language

# ---------------------------------------------------------------- dependências
say "$(m 'Preparing the system…' 'A preparar o sistema…')"
export DEBIAN_FRONTEND=noninteractive PIP_DISABLE_PIP_VERSION_CHECK=1
if command -v apt-get >/dev/null;   then apt-get update -qq && apt-get install -y -qq python3 python3-venv python3-pip git curl ca-certificates cron >/dev/null
elif command -v dnf >/dev/null;     then dnf install -y -q python3 python3-pip git curl ca-certificates shadow-utils cronie
elif command -v pacman >/dev/null;  then pacman -S --needed --noconfirm python python-pip git curl ca-certificates
elif command -v apk >/dev/null;     then apk add --no-cache python3 py3-pip git curl ca-certificates shadow
else die 'Distribuição não suportada. Instala Python 3.11+, venv, pip, git e curl e volta a executar.'; fi
# motor das cópias de segurança: opcional, o painel também os instala em Definições → Backups
for tool in restic rclone; do
    command -v "$tool" >/dev/null 2>&1 && continue
    if command -v apt-get >/dev/null; then apt-get install -y -qq "$tool" >/dev/null 2>&1 || true
    elif command -v dnf >/dev/null;   then dnf install -y -q "$tool" >/dev/null 2>&1 || true
    elif command -v pacman >/dev/null; then pacman -S --needed --noconfirm "$tool" >/dev/null 2>&1 || true
    elif command -v apk >/dev/null;   then apk add --no-cache "$tool" >/dev/null 2>&1 || true; fi
done
# sensores de temperatura e saúde dos discos: opcionais; numa máquina virtual não há nada para ler
if ! systemd-detect-virt --quiet 2>/dev/null; then
    for tool in sensors smartctl; do
        command -v "$tool" >/dev/null 2>&1 && continue
        if [[ $tool == smartctl ]]; then pkg=smartmontools; else pkg=lm-sensors; fi
        if command -v apt-get >/dev/null; then apt-get install -y -qq --no-install-recommends "$pkg" >/dev/null 2>&1 || true
        elif command -v dnf >/dev/null;   then dnf install -y -q "${pkg/lm-sensors/lm_sensors}" >/dev/null 2>&1 || true
        elif command -v pacman >/dev/null; then pacman -S --needed --noconfirm "${pkg/lm-sensors/lm_sensors}" >/dev/null 2>&1 || true
        elif command -v apk >/dev/null;   then apk add --no-cache "${pkg/lm-sensors/lm_sensors}" >/dev/null 2>&1 || true; fi
    done
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || die "Python 3.11 ou superior é necessário (encontrado: $(python3 -V 2>&1))."

# ---------------------------------------------------------------- código
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || echo /nonexistent)
if [[ -f "$SCRIPT_DIR/../server/app.py" ]]; then
    SOURCE=$(cd -- "$SCRIPT_DIR/.." && pwd)
else
    SOURCE=$(mktemp -d /tmp/xdc-src.XXXXXX); trap 'rm -rf "$SOURCE"' EXIT
    say "$(m 'Fetching' 'A obter') ${REPO#https://github.com/} (${BRANCH})…"
    GIT=(git clone --quiet --depth 1 --branch "$BRANCH" -- "$REPO" "$SOURCE")
    if [[ -n ${XDC_GITHUB_TOKEN:-} ]]; then
        AUTH=$(printf 'x-access-token:%s' "$XDC_GITHUB_TOKEN" | base64 -w0)
        GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=http.https://github.com/.extraheader GIT_CONFIG_VALUE_0="AUTHORIZATION: basic $AUTH" "${GIT[@]}" \
            || die 'Não foi possível obter o repositório. Confirma o token (permissão Contents: Read-only).'
    else
        "${GIT[@]}" || die 'Não foi possível obter o repositório. Se for privado, usa XDC_GITHUB_TOKEN=github_pat_… antes de bash.'
    fi
    if [[ -n ${XDC_COMMIT:-} ]]; then git -C "$SOURCE" fetch --quiet --depth 1 origin "$XDC_COMMIT" && git -C "$SOURCE" checkout --quiet "$XDC_COMMIT"; fi
fi
[[ "$SOURCE" != "$TARGET" ]] || die 'Executa o instalador a partir de outro checkout.'
[[ -f "$SOURCE/server/app.py" && -f "$SOURCE/web/index.html" ]] || die 'O código obtido não parece ser o XDC Control.'
COMMIT=$(git -C "$SOURCE" rev-parse HEAD 2>/dev/null || true)

# ---------------------------------------------------------------- pastas e cópia de segurança
install -d -m 755 "$TARGET" /srv/xdc /srv/xdc/sites /srv/xdc/www /srv/xdc/stacks /var/www/xdc-acme
install -d -m 711 /srv/xdc/apis
install -d -m 700 "$DATA" /etc/xdc-panel
BACKUP_FILE=''
if [[ -f "$TARGET/server/app.py" ]]; then
    install -d -m 700 "$DATA/panel-backups"
    BACKUP_FILE="$DATA/panel-backups/$(date +%Y%m%d-%H%M%S)-$(cut -c1-12 "$TARGET/.xdc-commit" 2>/dev/null || echo manual).tar.gz"
    tar -czf "$BACKUP_FILE" \
        -C "$TARGET" $(cd "$TARGET" && ls -d server web scripts requirements.txt README.md LICENSE NOTICE CLA.md CONTRIBUTING.md CHANGELOG.md .xdc-commit 2>/dev/null) 2>/dev/null || true
    ls -1t "$DATA"/panel-backups/*.tar.gz 2>/dev/null | tail -n +4 | xargs -r rm -f   # as 3 mais recentes (como Manutenção)
fi
for item in server web scripts; do
    [[ -d "$SOURCE/$item" ]] || continue
    rm -rf "$TARGET/.$item.next" && cp -r "$SOURCE/$item" "$TARGET/.$item.next"
    rm -rf "$TARGET/$item" && mv "$TARGET/.$item.next" "$TARGET/$item"
done
cp "$SOURCE/requirements.txt" "$TARGET/requirements.txt"
for doc in README.md LICENSE NOTICE CLA.md CONTRIBUTING.md CHANGELOG.md; do [[ -f "$SOURCE/$doc" ]] && cp "$SOURCE/$doc" "$TARGET/$doc"; done || true
rm -f "$TARGET/README.en.md" "$TARGET/CONTRIBUTING.en.md" "$TARGET/CHANGELOG.en.md"  # o inglês passou a ser o documento principal
if [[ -n "$COMMIT" ]]; then echo "$COMMIT" > "$TARGET/.xdc-commit"; else rm -f "$TARGET/.xdc-commit"; fi  # sem git não há commit: o marcador antigo ficaria a mentir
find "$TARGET" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true

# ---------------------------------------------------------------- Python
say "$(m 'Installing Python dependencies (about 30 MB)…' 'A instalar dependências Python (cerca de 30 MB)…')"
[[ -x "$TARGET/.venv/bin/python" ]] || python3 -m venv "$TARGET/.venv"
"$TARGET/.venv/bin/python" -m pip install -q --no-cache-dir -r "$TARGET/requirements.txt"
if ! (cd "$TARGET" && XDC_DATA="$DATA" "$TARGET/.venv/bin/python" -c 'import server.app'); then
    if [[ -n $BACKUP_FILE && -s $BACKUP_FILE ]]; then  # atualização: repõe a versão que já funcionava e não mexe no serviço em execução
        rm -rf "$TARGET/server" "$TARGET/web" "$TARGET/scripts"
        tar -xzf "$BACKUP_FILE" -C "$TARGET" && die "A nova versão não passou na verificação. Repus a versão anterior ($(basename "$BACKUP_FILE")); o painel continua como estava."
    fi
    die 'A verificação do código falhou. Nada foi iniciado; volta a correr o instalador ou abre uma issue com a mensagem acima.'
fi

# ---------------------------------------------------------------- conta da consola
# Conta Linux própria para o terminal do painel: administrador (sudo), sem palavra-passe e sem chave SSH, por isso só serve para a consola.
CONSOLE_USER=${XDC_CONSOLE_USER:-xdcadmin}
if ! id "$CONSOLE_USER" >/dev/null 2>&1; then
    say "$(m 'Creating the console account' 'A criar a conta da consola') ($CONSOLE_USER)…"
    useradd --create-home --shell /bin/bash --comment 'XDC Control consola' "$CONSOLE_USER"
fi
passwd -l "$CONSOLE_USER" >/dev/null 2>&1 || true
for g in sudo wheel docker adm systemd-journal www-data; do getent group "$g" >/dev/null 2>&1 && usermod -aG "$g" "$CONSOLE_USER" || true; done
echo "$CONSOLE_USER ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/xdc-console && chmod 440 /etc/sudoers.d/xdc-console
if command -v visudo >/dev/null && ! visudo -cf /etc/sudoers.d/xdc-console >/dev/null 2>&1; then rm -f /etc/sudoers.d/xdc-console; echo '  (sudoers inválido: a conta da consola ficou sem sudo)'; fi

# ---------------------------------------------------------------- configuração
if [[ ! -f $ENV_FILE ]]; then
    cat > $ENV_FILE <<ENV
XDC_DATA=$DATA
XDC_SITES=/srv/xdc/sites
XDC_APIS=/srv/xdc/apis
XDC_WWW=/srv/xdc/www
XDC_STACKS=/srv/xdc/stacks
# O painel só responde por túnel SSH enquanto «Acesso só por túnel» estiver ligado (Definições → Segurança).
XDC_BIND=${XDC_BIND:-0.0.0.0}
XDC_PORT=${XDC_PORT:-8095}
XDC_SECURE_COOKIE=0
PYTHONOPTIMIZE=1
PYTHONDONTWRITEBYTECODE=0
MALLOC_ARENA_MAX=2
XDC_CONSOLE_USER=$CONSOLE_USER
# Idioma por omissão do painel e do ecrã do servidor (en, pt, pt-br, es, fr, de)
XDC_LANG=$UI_LANG
# XDC_PUBLIC_IPS=203.0.113.10             (se o IP público não for detetado, p.ex. atrás de NAT)
# XDC_BROWSE_ROOTS=/srv:/var/www:/opt      (pastas visíveis no explorador do painel)
# Atrás de HTTPS: XDC_ORIGIN=https://painel.exemplo.pt e XDC_SECURE_COOKIE=1
ENV
    chmod 600 $ENV_FILE
fi
sed -i -E 's/^(XDC_[A-Z_]+=[^[:space:]#]*)[[:space:]]+#.*$/\1/' $ENV_FILE   # o systemd não aceita comentários no fim da linha
grep -q '^XDC_CONSOLE_USER=' $ENV_FILE || echo "XDC_CONSOLE_USER=$CONSOLE_USER" >> $ENV_FILE
cp "$TARGET/scripts/xdc-panel.service" /etc/systemd/system/xdc-panel.service
systemctl daemon-reload
systemctl enable xdc-panel >/dev/null 2>&1

# ---------------------------------------------------------------- otimizações do sistema (revertíveis no painel: Servidor → Ajustes)
if [[ ${XDC_TUNE:-1} != 0 ]]; then
    say "$(m 'Applying the safe server optimisations…' 'A aplicar as otimizações seguras do servidor…')"
    (set -a; . $ENV_FILE; set +a; cd "$TARGET" && "$TARGET/.venv/bin/python" -m server.hardware --apply-safe) || echo '  (otimizações ignoradas; aplica-as depois em Servidor → Ajustes)'
fi

# ---------------------------------------------------------------- arranque e verificação
say "$(m 'Starting the service…' 'A iniciar o serviço…')"
systemctl restart xdc-panel
PORT=$(grep -E '^XDC_PORT=' $ENV_FILE | cut -d= -f2); PORT=${PORT:-8095}
for _ in $(seq 1 30); do
    curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1 && READY=1 && break
    sleep 1
done
if [[ -z ${READY:-} ]]; then
    journalctl -u xdc-panel -n 25 --no-pager || true
    die 'O painel não respondeu em 30 s. Consulta: journalctl -u xdc-panel'
fi
# ---------------------------------------------------------------- rede privada (Tailscale) para a aplicação Vigil
# A Vigil só fala com o painel por uma rede privada. Recomendado: Tailscale. XDC_TAILSCALE=0 salta este passo;
# XDC_TAILSCALE_AUTHKEY=tskey-auth-… liga o servidor sem perguntas. Também se faz depois em Definições → Aplicação Vigil.
setup_tailscale() {
    local key=${XDC_TAILSCALE_AUTHKEY:-} answer=''
    if command -v tailscale >/dev/null 2>&1 && tailscale status >/dev/null 2>&1; then
        ok "$(m 'Tailscale already connected.' 'Tailscale já ligado.')"; return 0
    fi
    if [[ -z $key ]] && (: </dev/tty) 2>/dev/null; then
        {
            printf '\n  %s\n' "$(m 'The Vigil app reaches this server only through a private network. Tailscale is recommended.' 'A aplicação Vigil só chega a este servidor por uma rede privada. Recomendado: Tailscale.')"
            printf '  %s\n' "$(m 'Paste a Tailscale auth key (login.tailscale.com → Settings → Keys), or press Enter to skip:' 'Cola uma chave de autenticação do Tailscale (login.tailscale.com → Settings → Keys) ou carrega em Enter para saltar:')"
            printf '  > '
        } >/dev/tty
        read -r -s -t 120 answer </dev/tty || answer=''; printf '\n' >/dev/tty
        key=$answer
    fi
    [[ -n $key ]] || { echo "  $(m '(Tailscale skipped: set it up later in Settings → Vigil app)' '(Tailscale saltado: liga-o depois em Definições → Aplicação Vigil)')"; return 0; }
    [[ $key =~ ^tskey-(auth|client)-[A-Za-z0-9_-]{10,}$ ]] || { echo "  $(m '(invalid Tailscale key: skipped)' '(chave do Tailscale inválida: passo saltado)')"; return 0; }
    if ! command -v tailscale >/dev/null 2>&1; then
        say "$(m 'Installing Tailscale (official script)…' 'A instalar o Tailscale (script oficial)…')"
        curl -fsSL https://tailscale.com/install.sh | sh >/dev/null || { echo "  $(m '(Tailscale install failed)' '(a instalação do Tailscale falhou)')"; return 0; }
        systemctl enable --now tailscaled >/dev/null 2>&1 || true
    fi
    local keyfile; keyfile=$(mktemp "$DATA/tailscale-key.XXXXXX"); chmod 600 "$keyfile"; printf '%s' "$key" > "$keyfile"
    if tailscale up --auth-key="file:$keyfile" --accept-dns=false >/dev/null 2>&1; then
        ok "$(m 'Tailscale connected:' 'Tailscale ligado:') $(tailscale ip -4 2>/dev/null | head -n 1)"
        # HTTPS só dentro da tailnet (precisa de MagicDNS e HTTPS Certificates ativos na consola do Tailscale)
        tailscale serve --bg --https=443 "http://127.0.0.1:$PORT" >/dev/null 2>&1 \
            && ok "$(m 'Panel available over HTTPS inside the tailnet.' 'Painel disponível por HTTPS dentro da tailnet.')" \
            || echo "  $(m '(HTTPS inside the tailnet not enabled: turn on MagicDNS and HTTPS Certificates in the Tailscale console, then Settings → Vigil app)' '(HTTPS na tailnet por ativar: liga MagicDNS e HTTPS Certificates na consola do Tailscale e depois Definições → Aplicação Vigil)')"
    else
        echo "  $(m '(Tailscale could not connect with that key)' '(o Tailscale não ligou com essa chave)')"
    fi
    rm -f "$keyfile"
}
[[ ${XDC_TAILSCALE:-1} == 0 ]] || setup_tailscale

# ---------------------------------------------------------------- ecrã de estado no monitor do servidor
install -m 755 "$TARGET/scripts/xdc-screen" /usr/local/bin/xdc-screen
    # letras grandes para a consola em monitores grandes (opcional)
    if command -v apt-get >/dev/null 2>&1; then DEBIAN_FRONTEND=noninteractive apt-get install -y -qq console-setup-linux fonts-terminus >/dev/null 2>&1 || true
    elif command -v dnf >/dev/null 2>&1; then dnf install -y -q terminus-fonts-console >/dev/null 2>&1 || true
    elif command -v pacman >/dev/null 2>&1; then pacman -S --needed --noconfirm terminus-font >/dev/null 2>&1 || true; fi
if [[ ${XDC_SCREEN:-1} != 0 ]]; then
    say "$(m 'Setting up the status screen for the server monitor…' 'A preparar o ecrã de estado do monitor do servidor…')"
    /usr/local/bin/xdc-screen enable || echo "  $(m '(screen not enabled; try later: sudo xdc-screen enable)' '(ecrã não ativado; tenta depois: sudo xdc-screen enable)')"
fi
if [[ -n ${XDC_GITHUB_TOKEN:-} ]]; then
    say "$(m 'Saving the token for future updates (encrypted on the server)…' 'A guardar o token para as atualizações futuras (cifrado no servidor)…')"
    (set -a; . $ENV_FILE; set +a; cd "$TARGET" && XDC_GITHUB_TOKEN="$XDC_GITHUB_TOKEN" XDC_REPO="$REPO" XDC_BRANCH="$BRANCH" "$TARGET/.venv/bin/python" -m server.bootstrap) \
        || echo '  (token não guardado; liga a conta em Definições → GitHub e escolhe-a em Atualizações do painel)'
fi

# ---------------------------------------------------------------- mensagem final
SERVER_IP=$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for (i = 1; i < NF; i++) if ($i == "src") {print $(i + 1); exit}}' || true)
[[ -n $SERVER_IP ]] || SERVER_IP=$(hostname -I 2>/dev/null | awk '{print $1}' || true)
[[ -n $SERVER_IP ]] || SERVER_IP='IP-DESTE-SERVIDOR'
SSH_USER=${SUDO_USER:-$(logname 2>/dev/null || true)}
[[ -n $SSH_USER && $SSH_USER != root ]] || SSH_USER='UTILIZADOR'
SSH_PORT=$( (sshd -T 2>/dev/null || /usr/sbin/sshd -T 2>/dev/null) | awk '$1 == "port" {print $2; exit}' || true); SSH_PORT=${SSH_PORT:-22}
SSH_OPT=''; if [[ $SSH_PORT != 22 ]]; then SSH_OPT=" -p $SSH_PORT"; fi
G='\033[1;32m'; B='\033[1;34m'; D='\033[2m'; W='\033[1m'; N='\033[0m'
line() { printf '  %b\n' "$*"; }

if [[ $UI_LANG != pt* ]]; then
    echo
    printf '%b\n' "${G}  ╔══════════════════════════════════════════════════════════════════╗${N}"
    printf '%b\n' "${G}  ║   ✓  ALL SET — DASHBOARD RUNNING                                 ║${N}"
    printf '%b\n' "${G}  ╚══════════════════════════════════════════════════════════════════╝${N}"
    PANEL_VERSION=$(sed -n "s/^VERSION = '\(.*\)'.*/\1/p" "$TARGET/server/app.py" | head -n 1 || true)
    line "XDC Keel${PANEL_VERSION:+ v$PANEL_VERSION}${COMMIT:+ (${COMMIT:0:7})} is running on this server."
    echo
    line "${W}How to open the dashboard${N} ${D}(port forwarding — the panel only opens through an SSH tunnel)${N}"
    echo
    line "${B}1.${N} On ${W}your computer${N} (not on this server) open a terminal and run:"
    line "     ${W}ssh -L $PORT:127.0.0.1:$PORT${SSH_OPT} $SSH_USER@$SERVER_IP${N}"
    line "   ${D}Keep that window open while you use the panel.${N}"
    echo
    line "${B}2.${N} Open in your computer's browser:"
    line "     ${W}http://127.0.0.1:$PORT${N}"
    echo
    if [[ -f $DATA/setup-token ]]; then
        line "${B}3.${N} On the setup screen paste this installation key and create the administrator:"
        line "     ${W}$(cat $DATA/setup-token)${N}"
        line "   ${D}The key disappears after you create the administrator.${N}"
    else
        line "${B}3.${N} Sign in with your user and password. ${D}Data, sites and settings were kept.${N}"
    fi
    echo
    line "${D}Termius / PuTTY: create a local port forward, port $PORT, destination 127.0.0.1:$PORT.${N}"
    line "${D}Direct access without tunnel: Settings → Security → Panel access (asks for your password).${N}"
    line "${D}Server monitor: full-screen graphical status page with your logo and name (to log in: Alt+F2; with a desktop: Ctrl+Alt+F1 or F2). Control: sudo xdc-screen enable|disable${N}"
    line "${D}Status: systemctl status xdc-panel   ·   Remove everything: sudo bash $TARGET/scripts/install.sh --uninstall --purge${N}"
    echo
    exit 0
fi

echo
printf '%b\n' "${G}  ╔══════════════════════════════════════════════════════════════════╗${N}"
printf '%b\n' "${G}  ║   ✓  TUDO PRONTO — DASHBOARD ATIVO                               ║${N}"
printf '%b\n' "${G}  ╚══════════════════════════════════════════════════════════════════╝${N}"
PANEL_VERSION=$(sed -n "s/^VERSION = '\(.*\)'.*/\1/p" "$TARGET/server/app.py" | head -n 1 || true)
line "XDC Keel${PANEL_VERSION:+ v$PANEL_VERSION}${COMMIT:+ (${COMMIT:0:7})} está a funcionar neste servidor."
echo
line "${W}Como abrir o dashboard${N} ${D}(Port Forwarding — o painel só abre por túnel SSH)${N}"
echo
line "${B}1.${N} No ${W}teu computador${N} (não neste servidor) abre um terminal e corre:"
line "     ${W}ssh -L $PORT:127.0.0.1:$PORT${SSH_OPT} $SSH_USER@$SERVER_IP${N}"
line "   ${D}Deixa essa janela aberta enquanto usas o painel.${N}"
echo
line "${B}2.${N} Abre no navegador do teu computador:"
line "     ${W}http://127.0.0.1:$PORT${N}"
echo
if [[ -f $DATA/setup-token ]]; then
    line "${B}3.${N} No ecrã «Vamos preparar o servidor» cola esta chave de instalação e cria o administrador:"
    line "     ${W}$(cat $DATA/setup-token)${N}"
    line "   ${D}A chave deixa de existir depois de criares o administrador.${N}"
else
    line "${B}3.${N} Entra com o teu utilizador e a tua palavra-passe. ${D}Dados, sites e definições foram mantidos.${N}"
fi
echo
line "${D}Termius / PuTTY: cria um Port Forwarding local, porta $PORT, destino 127.0.0.1:$PORT.${N}"
line "${D}Acesso direto sem túnel: Definições → Segurança → Acesso ao painel (pede a tua palavra-passe).${N}"
line "${D}Monitor do servidor: página gráfica de estado em ecrã inteiro, com o teu logótipo e nome (entrar: Alt+F2; com ambiente gráfico: Ctrl+Alt+F1 ou F2). Controlo: sudo xdc-screen enable|disable${N}"
line "${D}Ver o estado: systemctl status xdc-panel   ·   Remover tudo: sudo bash $TARGET/scripts/install.sh --uninstall --purge${N}"
echo
