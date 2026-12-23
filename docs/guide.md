<p align="center"><img src="assets/v1/lang-en-on.svg" height="34" alt="English (current)"/>&nbsp;<a href="pt-PT/GUIA.md"><img src="assets/v1/lang-pt-off.svg" height="34" alt="Português"/></a>&nbsp;<a href="pt-BR/guide.md"><img src="assets/v1/lang-br-off.svg" height="34" alt="Português (Brasil)"/></a>&nbsp;<a href="es/guide.md"><img src="assets/v1/lang-es-off.svg" height="34" alt="Español"/></a>&nbsp;<a href="fr/guide.md"><img src="assets/v1/lang-fr-off.svg" height="34" alt="Français"/></a>&nbsp;<a href="de/guide.md"><img src="assets/v1/lang-de-off.svg" height="34" alt="Deutsch"/></a></p>

<img src="assets/v1/page-guide-en.svg" width="100%" alt="XDC Keel · Guide — the complete guide: every area of the panel, its configuration and its commands."/>

The [README](../README.md) is the short introduction: what XDC Keel is, the recordings, requirements, install, first steps and the security model. This guide is the reference for every area of the panel. The commands, service and folders keep their current names (`xdc-panel`, `/opt/xdc-panel`, `/etc/xdc-panel`).

## Read token (private repositories only)

If you use a private mirror or fork, create a read-only token:

1. GitHub → Settings → Developer settings → **Fine-grained tokens** → *Generate new token*.
2. **Resource owner:** the account or organisation that owns the repository. **Repository access:** *Only select repositories* → your repository.
3. **Permissions:** `Contents: Read-only`. Choose any expiry you like.

Give it to the installer with `XDC_GITHUB_TOKEN=github_pat_…` (see [Useful commands](#useful-commands)) or connect it later in **Settings → GitHub**. The token is stored **encrypted** on the server, is used for private repositories and panel updates, and never appears in the interface. Revoke it on GitHub if you ever paste it somewhere you should not.

## Useful commands

| Situation | Command |
|---|---|
| **Install or update** (data, sites and settings stay intact) | `curl -fsSL https://raw.githubusercontent.com/X-Delta-Core/xdc-keel.server/main/scripts/install.sh \| sudo bash` |
| Pin a commit | `curl -fsSL …/install.sh \| sudo env XDC_COMMIT=<sha> bash` |
| Private repository (mirror or fork) | `curl -fsSL …/install.sh \| sudo env XDC_GITHUB_TOKEN=github_pat_… bash` (the token is saved encrypted for future updates; see [Read token](#read-token-private-repositories-only)) |
| Choose the language | `curl -fsSL …/install.sh \| sudo env XDC_LANG=pt-br bash` (`en`, `pt`, `pt-br`, `es`, `fr` or `de`; on a first install without it the installer asks in the terminal, with English as the default) |
| Skip system optimisations | `curl -fsSL …/install.sh \| sudo env XDC_TUNE=0 bash` |
| Another port | `curl -fsSL …/install.sh \| sudo env XDC_PORT=9000 bash` (first install only; afterwards edit `/etc/xdc-panel/panel.env`) |
| Connect the server to Tailscale during install | `curl -fsSL …/install.sh \| sudo env XDC_TAILSCALE_AUTHKEY=tskey-auth-… bash` |
| Install without Tailscale | `curl -fsSL …/install.sh \| sudo env XDC_TAILSCALE=0 bash` |
| Show the setup key (before creating the administrator) | `sudo cat /var/lib/xdc-panel/setup-token` |
| Panel status | `systemctl status xdc-panel` · logs: `journalctl -u xdc-panel -n 100` |
| Remove the panel (keeps data and sites) | `curl -fsSL …/install.sh \| sudo bash -s -- --uninstall` |
| **Remove everything** (server returns to its previous state, without the panel) | `curl -fsSL …/install.sh \| sudo bash -s -- --uninstall --purge` |

`…/install.sh` is the full address from the first command. With the panel already installed you can also use the local file: `sudo bash /opt/xdc-panel/scripts/install.sh --uninstall --purge`.

`--purge` deletes the panel, its data, the sites and APIs it published (services, Nginx vhosts, `xdc-*` containers), the `xdc-*` and `xdcadmin` accounts, and the cron, sudo, SSH, Fail2ban and kernel settings it wrote. Packages (Nginx, Docker, PHP, Node…) and the firewall stay; to reset the firewall: `sudo ufw reset`.

## Reach your server from anywhere

A server at home or in an office usually has **no public IP** (it is behind a router or CGNAT), or you only reach it through Tailscale. A link like `http://192.168.1.20:8100` then works only on that network. XDC Keel shows every address of each project and who can open it, and gives you three ways out:

| Way | What you need | Address | Good for |
|---|---|---|---|
| **Tailscale** | Tailscale on the server and on your device | `http://100.x.y.z:8100` | Private access for you and your team |
| **Temporary public link** | Nothing: no account, no domain, no open ports | `https://random-words.trycloudflare.com` | Showing a project right now; the address changes after a restart |
| **Cloudflare Tunnel** | A domain on Cloudflare | `https://shop.yourdomain.com` | Production: fixed addresses, HTTPS, any new subdomain online at once |

![How to access a project](screenshots/13-how-to-access.jpg)

### Cloudflare Tunnel in four steps

1. In Cloudflare create an API token for your zone with **Zone · DNS · Edit**, **Zone · Zone · Read** and **Account · Cloudflare Tunnel · Edit**.
2. In the panel: **Domains and SSL → Connect main domain → Cloudflare** and paste the token (stored encrypted on the server). Already connected? Use **Update token**.
3. On the domain card press **Turn on tunnel**. The panel installs `cloudflared`, creates the tunnel, adds a proxied `*.yourdomain.com` CNAME and rewrites the Nginx hosts. Existing subdomains start working.
4. To serve the **main domain and `www`** too, deploy that site here first, then press **Include main domain**. The panel lists the records it will replace before doing anything.

Email records (MX, SPF) are never touched. Turning the tunnel off puts the replaced records back. HTTPS is handled by Cloudflare, so no certificate is issued on the server. Prefer to create the tunnel yourself in Cloudflare Zero Trust? Use **Paste tunnel token** and point `*.yourdomain.com` to `http://localhost:80`.

> A private address (`192.168.x.x`, `10.x.x.x`, or a Tailscale `100.64.0.0/10` address) can never be used in public DNS: Cloudflare refuses it behind the proxy, and without the proxy nobody outside your network can open it.

![Domains and Cloudflare Tunnel](screenshots/14-domains-tunnel.jpg)

### Managing Cloudflare from the panel

On the domain card, **Manage on Cloudflare** opens:

| Tab | What you do there |
|---|---|
| **Overview** | A protection score, each weak point with a **Fix** button, and one-click profiles (recommended, everyday, under attack, developing) |
| **Security** | HTTPS, TLS and performance settings, each explained and marked when it differs from the recommended value |
| **Protection** | Firewall rules (block probes, protect an area, allow only some countries), a rate limit, IP and country blocks, and the latest security events with a **Block** button |
| **Cache** | Purge, automatic purge after every deploy, and cache rules |
| **DNS** | Create, edit and delete records |
| **Certificates** | Edge certificates, DNSSEC and HSTS |
| **Statistics** | 24 hours, 7 or 30 days: requests, visitors, traffic, threats, countries and response codes |
| **Domain** | Zone status, name servers, tunnel health, registration expiry and a malicious content scan |
| **Email login** | Cloudflare Access on private addresses |
| **Token** | What the stored token can do and what is missing |

**Domains and SSL → Create token** opens Cloudflare with the name and most permissions already selected, and lists what to add by hand. Account permissions go in a separate policy (**Add new policy → Account**).

| Scope | Permission | Used for | Needed |
|---|---|---|---|
| Zone | Zone · Read | Finding the domain | Yes |
| Zone | DNS · Edit | Subdomains, records, DNSSEC | Yes |
| Account | Cloudflare Tunnel · Edit | Going online without a public IP | Yes |
| Zone | Zone Settings · Edit | HTTPS, TLS, performance, HSTS | Optional |
| Zone | Cache Purge · Purge | Purging the cache after a deploy | Optional |
| Zone | Cache Rules · Edit | Cache rules | Optional |
| Zone | Firewall Services · Edit | Blocking IPs and countries | Optional |
| Zone | Zone WAF · Edit | Firewall rules and rate limit | Optional |
| Zone | Analytics · Read | Statistics and security events | Optional |
| Zone | SSL and Certificates · Edit | Certificates | Optional |
| Account | Access: Apps and Policies · Edit | Email login on private areas | Optional |
| Account | Registrar: Domains · Read | Domain expiry | Optional |
| Account | URL Scanner · Edit | Scanning an address | Optional |

Give the token nothing else: avoid Registrar **Admin** and Zone **Edit**, which can transfer or delete your domain. Limit it to your account and zone, give it an expiry date (the panel warns 15 days before) and paste it only in the panel. Limits of the free Cloudflare plan apply (for example 5 firewall rules and 1 rate limit).

## What it does

| Area | Features |
|---|---|
| **Overview** | CPU, memory, disk, network and load in smooth animated charts, alerts and recent activity. |
| **Monitoring** | **Visits** to every site (from the Nginx logs, no scripts on the sites), **Uptime** monitors, **Alerts and channels** (email and Telegram, maintenance window), **System logs** and **Operations and tasks** (what the panel did). |
| **Server ready** | A resumable step-by-step assistant that checks what is still missing for the server to be ready. |
| **Server** | Summary, CPU, memory, storage, network, temperature, hardware, processes, system and performance **Tuning**. Plus **Maintenance** (including restart or shutdown of the server), **Scheduled tasks** and **SSH access**. |
| **Sites and apps** | Static, Node.js, PHP, Python, ASP.NET, Docker Compose and **full applications** (frontend + ASP.NET, Node or Python) from GitHub (or uploaded files). Shows what already runs on the server and can link an existing Docker Compose application to Git. Detects the stack (including Dockerfile-only repositories, monorepo subfolders, SPA routing and the Node version the project asks for), opens the firewall port when you ask, installs what is missing (Node.js, Nginx, PHP, Docker), releases with rollback, automatic deploys, environment variables, logs. Reach them by domain, subdomain or IP + port. |
| **Protected APIs** | Gateway with keys, scopes, rate limits and per-user isolation. |
| **Databases** | PostgreSQL and MariaDB (on the host or in Docker): a page per database with tables, editable data, structure, table designer, SQL console and users, plus manual dumps (the automatic copies are in **Backups**). |
| **Containers and services** | Docker, Compose stacks, a **catalog of 16 ready-to-install containers**, deletion and cleanup; systemd services, catalog and system updates. |
| **Domains and SSL** | Main domain (Cloudflare or wildcard), **Cloudflare Tunnel** for servers without a public IP, temporary public links, subdomains in one step, Let's Encrypt and wildcard. Shows and routes the domains of proxies already installed (Nginx, Nginx Proxy Manager, Traefik, Apache, Caddy, Cloudflare Tunnel). |
| **Network and firewall** | UFW and firewalld, exposed ports, Fail2ban and a **recommended setup** that analyses the server. |
| **Console** | A real terminal and an SFTP-style file browser. |
| **Backups** | Encrypted, incremental copies to the cloud, another disk or another server, with recovery key, restore and restore test (see [Backups](#backups)). |
| **Settings** | General (including the **interface language**: Português from Portugal and Brazil, English, Español, Français, Deutsch), appearance and brand, server screen, **Panel updates**, **Panel backups**, **Private network**, **Vigil app** (install and pairing), Users and 2FA, Security and sessions, GitHub, audit log and installation. |

### Interface

Design inspired by Apple's guidelines (liquid glass on navigation, easy-to-read content). The sidebar collapses to icons, expands on hover or keyboard focus and can be pinned.

### Languages

The interface comes in **English (default), Portuguese (Portugal and Brazil), Spanish, French and German**. The installer asks for the language and each person can change it on the sign-in screen or in **Settings → General**; the choice stays in the browser, where the translation happens. English and Portuguese cover the whole panel; in the other languages, whatever is missing shows in English.

### Live charts

Curves are smooth, with gradient, grid and axes. When a new sample arrives the curve **slides** left and the tip grows, like a real-time monitor, without reloading or flicker.

### Performance and security tuning

Ready-made profiles (Balanced, Sites and APIs, Databases, Maximum security), search, filters and **values editable with a slider**. Each setting shows the current and recommended value, applies without a reboot and can be reverted individually.

![Earlier version: the server Tuning tab with the optimisation score, the four profiles and the settings with sliders](screenshots/02-ajustes.jpg)

### Firewall with recommended setup

A grade from A to D, the state of each layer (firewall, policy, SSH, panel, Fail2ban, ports and kernel) and recommendations by category. SSH is always guaranteed before blocking is enabled, and the panel refuses rules that would lock you out.

![Earlier version: the recommended firewall setup dialog with its grade, the state of each layer and the recommended rules](screenshots/04-firewall-recomendada.jpg)

### Console: terminal and SFTP

A full terminal in the browser (colours, `vim`, `htop`, history) with **copy and paste on right-click**. It asks for your password, opens as root or another user, is audited and closes by itself after 20 minutes without keystrokes. The **Files** tab browses every folder, creates folders, uploads, downloads, renames and deletes.

![Earlier version: the server console with a terminal open on a test virtual machine](screenshots/10-consola.jpg)

![Earlier version: the server file browser listing the root folders](screenshots/11-ficheiros.jpg)

### Maintenance, scheduled tasks, SSH access and uptime

| | |
|---|---|
| ![Earlier version: the Maintenance tab](screenshots/05-manutencao.jpg) **Maintenance:** space per folder and safe cleanup of caches, logs and Docker images. | ![Earlier version: the Scheduled tasks tab](screenshots/06-tarefas.jpg) **Scheduled tasks:** cron with plain-language schedules and a log of every run. |
| ![Earlier version: the SSH access tab](screenshots/07-acessos.jpg) **SSH access:** key-only users and turning off password login with anti-lockout safeguards. | ![Earlier version: the Uptime tab](screenshots/08-disponibilidade.jpg) **Uptime:** site and port monitor with email or Telegram alerts (it now lives in **Monitoring → Uptime**; the other three are tabs of **Server**). |

### Connections and automatic failover

*Network → Connections and failover* shows the cable, Wi-Fi, 4G/5G dongle and phone in order of priority, and which one is in use. Automatic switching is off until you turn it on.

- **Change the order** decides which one comes first. The **⋯** menu of each connection sets its name, its type and when to use it: in order, last resort only, or never.
- **Speed** is fast, balanced or relaxed. **Advanced options** has the exact values: seconds between tests, failures before switching, good tests before returning, maximum response time and the addresses to test.
- **Use** picks a connection by hand, for a time or until you change it. If it fails, the server still moves to the next one.
- **Simulate a failure** treats the connection in use as dead for about a minute, without disconnecting anything.
- **Find Wi-Fi** lists nearby networks. Saved networks have a priority and reconnect on their own.

**4G/5G dongle.** Dongles with their own web page (for example, Huawei HiLink) work as soon as they are plugged in. The others need `modemmanager` and `usb-modeswitch` on the server, and the operator's APN: *Mobile data → Configure* has the usual ones for Portugal and Brazil, and takes any other. The PIN stays in a file only root can read. If something fails, the page shows which step stopped: dongle, SIM, network, data or internet. **Limit** sets a monthly allowance, and whether to alert or stop using mobile data at the end.

**Phone.** Turn on USB internet sharing on the phone and connect it by cable: it shows up on its own. Over Bluetooth, pair it with the server first.

Every switch is logged and, if you want, sent as an alert. Changes ask for your password and, if they could cut the connection you are using, are undone automatically after 60 s unless the panel confirms it is still reachable.

### Panel access security

In **Settings → Security and sessions** (card *Panel access*) you choose how the panel is reached: **SSH tunnel only** (maximum security, the panel port, 8095 by default, does not answer the network) or **Direct access allowed**. A private network set up in **Settings → Private network** also opens the panel over that network, unless you switch it off there. Sign-in is always required, sessions are listed and can be ended, and two-factor authentication is available for every user.

![Earlier version: Settings, Security and sessions, with the SSH tunnel only and direct access options](screenshots/09-acesso-painel.jpg)

### Guided tour

The compass button at the top opens a **complete tour**: the whole panel, every page and sub-page, and every dialog (wizards, forms, firewall, console, operation log), with an animated highlight and an explanation of each button, icon and colour. Inside any dialog a **?** button explains what you are looking at.

![Earlier version: a step of the guided tour highlighting the live CPU indicator on the overview](screenshots/12-tour.jpg)

## Project configuration, databases and ASP.NET

**Project overview.** The *Summary* tab of a project starts with an *Operation* card: the last deployment, the certificate result from the latest audit on the project's *Security* tab (without running a new check) and how long ago the last general backup that includes sites finished (a link to **Backups**).

**Variables (.env).** Every project has an **Environment** tab: add a variable, paste or upload a `.env`, generate a secret on the server, delete or replace. You can also fill it in the creation wizard, before the first deploy. The file stays on the server (`shared/.env`, mode 600, owned by the project's isolated user) and values are never sent back to the browser. Builds only receive public frontend prefixes (`VITE_`, `REACT_APP_`, `NEXT_PUBLIC_`, `NUXT_PUBLIC_`, `PUBLIC_`); anything with those prefixes is visible to visitors. `PORT`, `HOST`, `NODE_ENV`, `ASPNETCORE_URLS`, `PATH`, `HOME`, `LD_PRELOAD` and `LD_LIBRARY_PATH` are managed by the panel.

**Database.** In the same tab, **Create database** sets up MariaDB or PostgreSQL with a dedicated account and writes `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DATABASE_URL` and `ConnectionStrings__Default`. Use a prefix (`TIM_`) for a second database: its variables carry the prefix (`TIM_DB_HOST`, …), the connection string becomes `ConnectionStrings__Tim` and `DATABASE_URL` is only written for the database without a prefix. **Import .sql** accepts a `.sql` or `.sql.gz` export, or a SQL file from the repository.

**ASP.NET.** A repository with a `.csproj` is published with `dotnet publish` and runs as a service behind Nginx, alone or next to a frontend (`frontend/` + `backend/`). The application listens on `ASPNETCORE_URLS`, reads secrets from the environment (`ConnectionStrings__Default`) and the SDK version the project targets is installed when missing.

**Projects on the same server.** **Link to another project** writes another project's address into `.env`: use the public address for anything the browser runs, and the internal `http://127.0.0.1:port` one only for requests made server-side. **Test links** checks every address and database from the server. **Server → Maintenance → Check ASP.NET** builds and runs a trial app to prove the server is ready.

**Moving a live domain here.** 1. Create the project and fill in its `.env`. 2. Create the database and import the data. 3. Deploy and check it. 4. Turn on the Cloudflare Tunnel, then **Domains and SSL → Records outside the tunnel → Move to this server** for that name (**Include main domain** for the main site). The previous record is saved and can be restored. No public IP and no open ports are needed: visitors reach the server only through Cloudflare.

## Restart and maintenance

**Settings → Restart and maintenance** explains why the server asks for a restart (package by package: kernel, libc, systemd, OpenSSL…), whether a full restart is really needed or restarting the affected services is enough, and how many days the server has been up. The same dialog opens from the power button.

- **Safe restart:** before rebooting, Keel makes a full backup (if it fails, nothing restarts), shows how many visitors are connected and how many people are logging in, buying or paying, and waits for in-flight requests. With people mid-action it asks for an extra confirmation.
- **Schedule:** off, weekly, every two weeks or monthly, with day, time and a low-traffic window. It only restarts when there is a reason (pending restart, or uptime above the limit) and postpones while critical actions are running, up to the maximum wait.
- **After the restart:** Keel checks services and monitors, restarts what failed and keeps a report of what went well and what failed (also sent as an alert).
- **Fewer restarts:** enable Ubuntu Livepatch (`pro attach`) and keep `Unattended-Upgrade::Automatic-Reboot "false"`.

## Backups

On the **Backups** page (main menu, under *System*) you connect one or more destinations, all from the panel:

- **Cloud:** for **Google Drive, Dropbox, OneDrive and Box** you sign in on the provider's official page and pick the folder. **MEGA, Amazon S3 and compatibles, Backblaze B2, Nextcloud/WebDAV** and any rclone service are there too.
- **Another disk:** the panel lists the server's disks, mounts the one you choose (again on every boot) and lets you pick the folder. It never formats disks.
- **Another server:** over **SFTP**.

Choose what goes in (databases, volumes, sites, Nginx configuration, panel data and folders), the schedule and retention, or back up on the spot. Only changes are sent, compressed and encrypted (restic). **Export the backup key and keep it off the server:** without it nothing can be restored. The panel has no access to `/home` or `/root`.

Each destination card shows its space: the size of this server's copies, how much of the account is used in total and how much is free. It is read with `rclone about` and `rclone size`, kept for an hour and measured again after every successful copy, and the card warns when the account is over 90% full. A slow cloud does not fail a copy: the first check of the destination retries, and restic waits up to 5 minutes for rclone (Google Drive can take that long to list a large folder).

## Private network

In **Settings → Private network** (group *Access and security*) you connect the server to a private network between your devices: Tailscale (recommended), NetBird, ZeroTier, the local network, or another VPN (WireGuard, Headscale and so on) with its address ranges. Nothing is opened to the internet.

**Tailscale in four steps.**

1. Optionally type a name for this server in the tailnet, then press **Sign in to Tailscale**. It does what `tailscale up` does in a terminal: the panel installs Tailscale with the official script if it is missing and shows the `login.tailscale.com/a/…` sign-in link with a QR code.
2. Open the link on any device and sign in with your Tailscale account (Google, Microsoft, GitHub or email). The page refreshes by itself once the server is on the tailnet.
3. For HTTPS, turn on **MagicDNS** and **HTTPS Certificates** on the **DNS** page of the Tailscale admin console, then switch on **HTTPS in the tailnet** (Tailscale Serve). **Open the panel** then shows `https://<host>.<tailnet>.ts.net`, reachable only inside the tailnet.
4. Install Tailscale on your phone and computer and sign in to the same tailnet.

Without a browser, use an auth key instead: create it in `login.tailscale.com` → **Settings → Keys** and paste it under *Use an auth key*; the key goes through a file only the panel can read, never on the command line. The installer offers the same (`XDC_TAILSCALE_AUTHKEY`; `XDC_TAILSCALE=0` skips it), and a server installed without it can join later from this page.

**What goes over the private network.** The panel: once a network is set up, it opens over it, with sign-in and two-step verification; switch it off to keep SSH tunnel only. The Vigil app: it works only over this network (see [Vigil app](#vigil-app)).

## Vigil app

In **Settings → Vigil app** you pair this server with [Vigil](https://github.com/X-Delta-Core/xdc-vigil.server), the companion app for the desktop and the phone (a prototype, in development). Only administrators can pair devices, and only with two-step verification turned on for their account.

1. **Install the app.** Pairing starts by asking whether the phone already has Vigil. If not, the install dialog shows a QR code that downloads the Android APK straight from the latest Vigil release on GitHub (the file never goes through the panel), and download buttons for Windows (`Vigil-Setup-x64.exe`) and macOS (`Vigil-macOS.dmg`). These are unsigned prototypes: on Windows choose *More info → Run anyway*; on macOS drag Vigil to Applications and open it the first time with right-click → *Open*. iPhone comes in a later phase. If no release is published yet, the panel says so instead of showing broken links.
2. **Pair a phone.** Type your password and the 6-digit two-step code, choose the device's access (operator, or administrator, which can also open temporary tunnels and authorise computers), then scan the QR code with Vigil. You do not type an address: the code carries this server's private-network address (see below). The code is single-use and valid for 120 seconds. Both screens then show the same 6-digit code, and you approve it in the panel. Only the administrator who made the code can approve it, and a session opened from Vigil cannot pair more devices.
3. **Pair a computer without a phone.** Choose the computer option: after the same checks the panel shows the pairing code as text to copy and paste into the Vigil desktop app, valid for 5 minutes, followed by the same 6-digit approval.

**Private network.** Vigil reaches this panel only over the server's [private network](#private-network), and the phone and the computer must be on it too. The address in the code is this server's address on that network (with Tailscale, `https://<host>.<tailnet>.ts.net` when HTTPS is on, otherwise `http://<100.x>:8095`), and pairing is refused until the network is ready. Vigil requests from anywhere else, the public internet included, are refused even when signed. The Vigil app page shows the network's state and links to the *Private network* tab.

Paired devices are listed on the same page and can be revoked at once; revoking a phone also revokes the computers it authorised. **Machine type** sets the picture Vigil shows for this server (Mac mini, iMac, laptop, mini PC, Raspberry Pi, NAS, VPS, cloud and more): the panel detects it from what the system already exposes, nothing leaves the machine, and you can correct it. Every Vigil action is in the audit log. The full protocol is in [vigil-pairing.md](vigil-pairing.md).

**Access diagnostics.** The *Access diagnostics* card shows the private address of this server, the published domain, whether the Cloudflare connector is running, whether the access window is open, the latest authenticated contact and the latest refused access. *Vigil tunnel address* sets the Cloudflare domain and the address (by default `vigil.<your domain>`) used by the temporary tunnel that an administrator device can open from the app (5 to 120 minutes; **Close now** shuts it earlier), and whether the app asks for a 4 or 6 digit code or leaves it optional. The summary the app shows includes, for each project, the last deployment and the status of the last restart, and each project's **Summary** tab has a *Vigil diagnostics* shortcut to this page.

## Domains, proxies and firewall

**Domains and SSL → On this server** lists the domains the server already serves through Nginx, Nginx Proxy Manager, Traefik, Apache, Caddy or a Cloudflare tunnel, with the target, the folder on the server, the certificate and the DNS state. **Route a domain** connects a domain to a container, a port, a folder or another address, through the system Nginx or Nginx Proxy Manager (with its account connected; the password is stored encrypted). Apache, Caddy and tunnels created outside the panel are read-only.

In **Network and firewall → Firewall**, “Who can reach each service” shows every port in use and lets you open it to anyone, to the local network, to your address only, or close it. SSH and your own way into the panel are never cut. Ports published by Docker bypass the firewall and are flagged.

## Fitting your server

**Server → Hardware** shows what the panel recognised (distribution, virtual or physical machine, Docker, proxy, firewall, sensors, monitor) and what is missing. On Intel Macs with the T2 chip (such as the 2018 Mac mini) you need to allow external boot and relax Secure Boot from macOS Recovery; Wi-Fi, Bluetooth, sound and fans may need the [t2linux](https://t2linux.org) project. The installer blocks sleep on computers without a battery.

If the server has no public IPv4 on a network card (behind a router), the panel asks `https://1.1.1.1/cdn-cgi/trace` for its public address. Set `XDC_NO_PUBLIC_LOOKUP=1` or `XDC_PUBLIC_IPS` to avoid it.

## Status screen on the server's monitor

With a monitor plugged straight into the server, a full-screen graphical page appears on every boot, with no sign-in, in the same look as the panel: **the logo and name you set in the panel**, clock, CPU, memory, disk and network with graphs, system health, disks, processes, sites and monitors, services, warnings, backups and how to reach the panel. It is a read-only page that follows the live data every 2 seconds and scales to any resolution (1366×768 to 4K). By default it rotates through three pages (overview, charts and detail, and visits with sensors and storage); **Settings → Server screen** chooses the pages, theme, language and rotation. It runs in a kiosk-mode Chromium (the `cage` compositor), both installed by the installer; if the distribution has no Chromium it falls back to the text console. The page is served on `127.0.0.1:8096` only, never on the network. Without a desktop it takes tty1 (`Alt+F2` opens a login prompt); with a desktop it uses tty11 (`Ctrl+Alt+F1` or `F2` returns to the desktop). `sudo xdc-screen enable [auto|browser|text|window]`, `disable` or `status`; `enable window` opens a window after sign-in instead; `enable text` forces the text console; install without it using `XDC_SCREEN=0`. `sudo xdc-screen fit` fits the connected monitor (it runs by itself when you plug in or swap a monitor). Options in `/etc/xdc-panel/panel.env`: `XDC_SCREEN_THEME` (azul, indigo, esmeralda, ambar, rubi, claro), `XDC_KIOSK_SCALE` and `XDC_KIOSK_FLAGS`.

## Panel backups

In **Settings → Panel backups** you create, download and restore copies of the panel database (accounts, settings, projects, domains), the encryption key, the brand and, optionally, the sites' shared files (files over 200 MB are left out). They can be password-protected (encrypted, minimum 8 characters). A copy is made automatically before every panel update and the 8 most recent are kept. These are separate from the copies of the panel's own code described below.

## Panel updates

The panel checks the public repository in the background: every 5 minutes without an account, every 30 seconds with a linked GitHub account (it uses ETag to save the GitHub rate limit). If you turn off *Check automatically and notify*, the interval you choose in *Check every* applies instead. When there is something new, **Panel update available** appears with the list of changes, and nothing is installed without your approval unless you turn on automatic installation (below). When you accept:

1. it checks that at least 128 MiB are free in the data folder and in the panel folder;
2. it downloads the exact commit and **refuses it if the author's signatures are missing**, touching nothing that is running;
3. it takes a snapshot of the panel data (the **Panel backups** above); **if the snapshot cannot be made the update is cancelled**;
4. it backs up the code, keeping the 3 most recent code copies, and replaces only `server/`, `web/`, `scripts/`, `requirements.txt` and the licence and documentation files;
5. it installs new dependencies, tests startup, restarts, and **if anything fails it restores the code backup by itself**.

**Data, sites, domains, databases and settings are never touched.** In *Settings → Panel updates* you can roll back to a previous version with one click or, on the server, run the install command again, which does the same. The same page sets the update source:

- **Branch commits** (default): follows the branch you name, `main` by default; each accepted commit is a new version.
- **Stable GitHub releases**: follows the latest published GitHub release (not a draft or pre-release) whose tag has the form `vX.Y.Z`, and installs the commit of that tag.

*Install automatically* is optional and off by default: when on, an update that is ahead of the installed version is installed by the panel itself (only on a Linux server with the panel running as a systemd service), once per version and skipping versions you declined. The version number shows in the footer and in *Settings → Panel updates*. Updating from the panel does not change the systemd unit or `panel.env`; if a version changes them, the [CHANGELOG](../CHANGELOG.md) says so and you only need to run the install command again.

## Configuration

File `/etc/xdc-panel/panel.env` (then: `sudo systemctl restart xdc-panel`):

| Variable | Default | Description |
|---|---|---|
| `XDC_PORT` | `8095` | Panel port. |
| `XDC_BIND` | `0.0.0.0` | Listen address. Real access is controlled in Settings → Security and sessions (SSH tunnel only by default). |
| `XDC_LANG` | `en` | Default language of the panel and of the server screen (`en`, `pt`, `pt-br`, `es`, `fr`, `de`); set by the installer. |
| `XDC_CONSOLE_USER` | `xdcadmin` | Linux account used by the panel's terminal (no password, no SSH key). |
| `XDC_BROWSE_ROOTS` | — | Folders offered by the panel's folder browser, separated by `:`. |
| `XDC_ORIGIN` / `XDC_SECURE_COOKIE` | — / `0` | To publish behind HTTPS (`scripts/nginx-panel.conf.example`). |
| `XDC_DATA` | `/var/lib/xdc-panel` | Panel data (0700). |
| `XDC_SITES`, `XDC_APIS`, `XDC_WWW`, `XDC_STACKS` | `/srv/xdc/…` | Managed folders. |
| `XDC_PUBLIC_IPS` | detected | Public IP (comma-separated list), if behind NAT. |
| `XDC_TRUSTED_PROXY` | — | `cloudflare` when the panel sits behind a Cloudflare Tunnel on this machine: uses `CF-Connecting-IP` as the visitor's address (only for requests that come from this machine). |
| `XDC_CF_ACCESS_TEAM` / `XDC_CF_ACCESS_AUD` / `XDC_CF_ACCESS_USERS` | — | Sign in through **Cloudflare Access**: the panel verifies Cloudflare's signed token (signature, issuer, application and expiry) and opens the session of the panel user mapped to the e-mail (`email=user,*=user`). Off unless all three are set. |
| `XDC_ORIGIN` | — | May list several origins separated by commas (for example the public address and `http://127.0.0.1:8095`). |
| `XDC_SCREEN_SERVICES` | default list | Services on the monitor screen, grouped: `E-mail=postfix+dovecot,Tunnel=cloudflared`. Failed units always show. |
| `XDC_SCREEN_DISK_LABELS` / `XDC_SCREEN_MAX_SITES` | — / 30 | Display names for mount points (`/srv/nas=NAS`) and how many domains the screen checks. |
| `XDC_SCREEN_BACKUPS` / `XDC_SCREEN_TRAFFIC` | — | JSON files written by your own scripts: backups made outside the panel, and visits, security events, mail queue and disk health. The monitor's third page (visits, sensors, storage) reads the Nginx logs unless `XDC_SCREEN_TRAFFIC` is set. |

## Security

- By default it only answers over an **SSH tunnel**; direct access is optional and requires your password, and a private network (Tailscale and others) can open it too.
- HttpOnly cookie, CSRF, rate-limited attempts, 2FA and roles (admin, operator, read-only). Console, server files and restart are admin-only.
- Commands are always argument lists (never a shell) and operations go through an audited queue. In *Settings → Audit log* you can export the full record (CSV) to keep off the server.
- Per-version list of changes in [CHANGELOG.md](../CHANGELOG.md).
- Sites and APIs run as isolated system users; builds never run as root.
- Tokens, SMTP passwords and 2FA secrets are encrypted at rest; the key lives outside the database.
- Operation errors are explained with the real cause and what to do.

<br/>

<img src="assets/v1/footer-en.svg" width="100%" alt="XDC Keel by X Delta Core. Faro, Portugal. XDC Source-Available License 1.0."/>

<p align="center"><sub><a href="../README.md">Back to the README</a> · © 2026 X Delta Core</sub></p>
