<p align="center"><img src="docs/assets/v1/lang-en-on.svg" height="34" alt="English (current)"/>&nbsp;<a href="docs/pt-PT/README.md"><img src="docs/assets/v1/lang-pt-off.svg" height="34" alt="Português"/></a>&nbsp;<a href="docs/pt-BR/README.md"><img src="docs/assets/v1/lang-br-off.svg" height="34" alt="Português (Brasil)"/></a>&nbsp;<a href="docs/es/README.md"><img src="docs/assets/v1/lang-es-off.svg" height="34" alt="Español"/></a>&nbsp;<a href="docs/fr/README.md"><img src="docs/assets/v1/lang-fr-off.svg" height="34" alt="Français"/></a>&nbsp;<a href="docs/de/README.md"><img src="docs/assets/v1/lang-de-off.svg" height="34" alt="Deutsch"/></a></p>

<div align="center">

<img src="docs/assets/v1/header-en.svg" width="100%" alt="XDC Keel — management panel for Linux servers, installed on the machine itself. It never changes anything without your confirmation."/>

<br/><br/>

<a href="#install"><img src="docs/assets/v1/btn-install-en.svg" height="46" alt="Install"/></a>&nbsp;
<a href="#features-in-motion"><img src="docs/assets/v1/btn-features-en.svg" height="46" alt="Features"/></a>&nbsp;
<a href="#security-model"><img src="docs/assets/v1/btn-security-en.svg" height="46" alt="Security"/></a>

</div>

> **Status: version 0.9.4 (0.x phase).** It works and is in use, but it is still evolving quickly and may change between versions. Version 1.0 arrives once the installer and updates are validated on several distributions. What changed in each version is in the [CHANGELOG](CHANGELOG.md).
>
> **New name.** XDC Keel is the new name of XDC Control, and the repository is now [`X-Delta-Core/xdc-keel.server`](https://github.com/X-Delta-Core/xdc-keel.server); the old `xdc-dash.server` address redirects here. The service (`xdc-panel`), the folders (`/opt/xdc-panel`, `/var/lib/xdc-panel`, `/etc/xdc-panel`) and every command below keep their names. Existing installations need nothing: they move to the new address by themselves on their next update.

<a name="what-it-is"></a>
<img src="docs/assets/v1/sec-01-en.svg" width="100%" alt="01 — What it is"/>

**XDC Keel is a management panel for a Linux server, installed on that server.** It shows the machine in real time, deploys sites and applications straight from GitHub, manages domains and HTTPS, databases, containers and the firewall, backs everything up, and opens a terminal and a file browser in your browser. It runs as one lightweight service on the machine it manages, opens only through an SSH tunnel by default, and never changes anything without your confirmation.

It is meant for people who run their own Linux server, whether a rented VPS or a machine at home or in an office behind a router, and want one place to watch it, publish to it and keep it safe, without handing it to an outside service.

<a name="features-in-motion"></a>
<img src="docs/assets/v1/sec-02-en.svg" width="100%" alt="02 — Features in motion"/>

<sub>Recorded from a local development instance with demo data only: the machine name, addresses and accounts are replaced by demo values, and the brand name is set to XDC Keel in Settings. That instance runs on Windows, so features that need Linux (the firewall engine, Docker, the terminal) show their empty states.</sub>

<img src="docs/assets/v1/flow-install-en.svg" width="100%" alt="01 — Install and first login. The installer runs on the server; the first visit creates the administrator with the setup key. Installer replay, login recorded."/>

<img src="docs/assets/v1/flows/installer.gif" width="100%" alt="Installer replay: the curl command runs install.sh, the language is chosen, then the steps appear: preparing the system, fetching the repository, installing Python dependencies, creating the console account, applying the safe optimisations, starting the service and setting up the status screen, ending with ALL SET — DASHBOARD RUNNING, the SSH tunnel command, the address to open and the setup key."/>
<sub>The installer runs on a Linux server, so this part is a replay rather than a screen recording: <code>docs/brand/tools/record_installer.py</code> draws a terminal with the messages <code>scripts/install.sh</code> prints on a first installation, and refuses to build if the script no longer prints them. Output from package managers between steps is left out; user, address and setup key are demo values.</sub>

<img src="docs/assets/v1/flows/first-login.gif" width="100%" alt="First login: the setup screen asks for a user name, a password twice and the setup key, then creates the administrator and opens the overview."/>

<img src="docs/assets/v1/flow-overview-en.svg" width="100%" alt="02 — Overview and monitoring. Live CPU, memory, disk and network charts that slide as each new sample arrives."/>

<img src="docs/assets/v1/flows/overview-monitoring.gif" width="100%" alt="Overview: CPU, memory, disk, network, swap and sites cards with live charts, the time range switched to one hour, then the processor, memory, network traffic, disk and server-ready panels further down."/>

<img src="docs/assets/v1/flow-deploy-en.svg" width="100%" alt="03 — Deploy from GitHub. Paste a repository, check access, let the panel detect the stack and choose how it is reached."/>

<img src="docs/assets/v1/flows/deploy-github.gif" width="100%" alt="New project wizard: a public GitHub repository is pasted and checked, the panel detects a static HTML site, the project is named, access by server IP and port is chosen, and the execution and review steps are shown. The recording stops before the project is created."/>

<img src="docs/assets/v1/flow-domains-en.svg" width="100%" alt="04 — Domains and HTTPS. Main domains, certificates, the domains already served on the server and the Cloudflare token guide."/>

<img src="docs/assets/v1/flows/domains-https.gif" width="100%" alt="Domains and SSL: the On this server, Certificates and Main domains tabs, the Connect main domain dialog with Cloudflare or another DNS provider, and the guide that explains how to create the Cloudflare token."/>

<img src="docs/assets/v1/flow-firewall-en.svg" width="100%" alt="05 — Firewall and Docker. Protection score, exposed surface and recommended actions; Docker is installed from the panel."/>

<img src="docs/assets/v1/flows/firewall-docker.gif" width="100%" alt="Network and firewall: protection score, firewall state, public ports and connections, then the recommended actions, exposed surface, most active sources and bans; the Containers page then offers to install Docker."/>

<img src="docs/assets/v1/flow-console-en.svg" width="100%" alt="06 — Web terminal and files. A real terminal and a file browser in the browser, for administrators, recorded in the audit log. Screenshots from 0.9."/>

<table><tr>
<td width="50%"><img src="docs/screenshots/10-consola.jpg" width="100%" alt="Earlier version: the server console with a terminal open on a test virtual machine"/></td>
<td width="50%"><img src="docs/screenshots/11-ficheiros.jpg" width="100%" alt="Earlier version: the server file browser listing the root folders"/></td>
</tr></table>
<sub>The terminal and file browser need Linux, so they are shown as screenshots taken on a test virtual machine.</sub>

<img src="docs/assets/v1/flow-backups-en.svg" width="100%" alt="07 — Backups. Backup engine, automatic tasks and destinations: a local disk, another server or the cloud."/>

<img src="docs/assets/v1/flows/backups.gif" width="100%" alt="Backups: protection status, the restic and rclone engine, automatic tasks, destinations, recovery with an existing key, database dumps and the automatic restore test, then the dialog to choose a local, remote server or cloud destination."/>

<a name="everything-it-manages"></a>
<img src="docs/assets/v1/sec-03-en.svg" width="100%" alt="03 — Everything it manages"/>

<p>
<img src="docs/assets/v1/feat-overview-en.svg" width="49%" alt="Overview and monitoring: CPU, memory, disk, network and load in live charts, alerts and site visits."/>
<img src="docs/assets/v1/feat-server-en.svg" width="49%" alt="Server: processes, hardware, tuning profiles, maintenance, scheduled tasks, SSH access and uptime."/>
</p>
<p>
<img src="docs/assets/v1/feat-sites-en.svg" width="49%" alt="Sites and apps: static, Node.js, PHP, Python, Docker and ASP.NET from GitHub, with rollback."/>
<img src="docs/assets/v1/feat-apis-en.svg" width="49%" alt="Protected APIs: gateway with keys, scopes, rate limits and per-user isolation."/>
</p>
<p>
<img src="docs/assets/v1/feat-db-en.svg" width="49%" alt="Databases: PostgreSQL and MariaDB with tables, SQL console, users and scheduled backups."/>
<img src="docs/assets/v1/feat-containers-en.svg" width="49%" alt="Containers and services: Docker, Compose stacks, a catalog of ready containers and systemd services."/>
</p>
<p>
<img src="docs/assets/v1/feat-domains-en.svg" width="49%" alt="Domains and SSL: Cloudflare or wildcard, Cloudflare Tunnel, subdomains in one step and Let's Encrypt."/>
<img src="docs/assets/v1/feat-network-en.svg" width="49%" alt="Network and firewall: UFW and firewalld, exposed ports, Fail2ban and a recommended setup."/>
</p>
<p>
<img src="docs/assets/v1/feat-console-en.svg" width="49%" alt="Console: a real terminal and an SFTP-style file browser, audited, for administrators only."/>
<img src="docs/assets/v1/feat-backups-en.svg" width="49%" alt="Backups: encrypted, incremental copies with restic to the cloud, another disk or another server."/>
</p>

Every area, with its options, limits and screenshots, is described in the **[complete guide](docs/guide.md)**: reaching a server without a public IP, Cloudflare Tunnel and the token permissions, project variables and databases, ASP.NET, the status screen on the server's monitor, panel backups and the `panel.env` settings.

| Document | What is in it |
|---|---|
| **[Guide](docs/guide.md)** | Every area of the panel, its configuration and its commands |
| **[Architecture](docs/architecture.md)** | Components, request flow, data, security and signatures, panel updates, tunnels and the [Vigil](https://github.com/X-Delta-Core/xdc-vigil.server) pairing protocol, with diagrams |
| **[Design system](docs/design-system.md)** | Colour, type, shape, components, icons, states and motion, taken from the interface code |
| **[Product requirements](docs/prd.md)** | Problem, users, goals, features by area, non-functional requirements, metrics and roadmap |
| **[Automatic e-mail](docs/mail.md)** | Send your sites' transactional e-mail from the panel: API with per-site keys, retrying queue, free-relay setup wizard (Brevo, Mailjet, Resend, Gmail or your own SMTP) or direct delivery, DKIM, deliverability checker, suppression list |
| **[Vigil pairing protocol](docs/vigil-pairing.md)** | The contract between the panel and the [Vigil](https://github.com/X-Delta-Core/xdc-vigil.server) app: QR offer, claim, 6-digit confirmation, signed requests and the device API |
| **[Changelog](CHANGELOG.md)** · **[Contributing](CONTRIBUTING.md)** | Every version since 0.1.0 · how to propose an improvement |
| **[Security policy](SECURITY.md)** | How to report a vulnerability privately, what happens next and what is in scope |

<a name="requirements"></a>
<img src="docs/assets/v1/sec-04-en.svg" width="100%" alt="04 — Requirements"/>

| Requirement | Detail |
|---|---|
| **System** | A Linux server with **systemd** |
| **Python** | **3.11 or newer** |
| **Access** | A user with `sudo`, and SSH from your computer to the server |
| **Validated on** | **Ubuntu Server 24.04**, in a virtual machine and in the automated GitHub tests |
| **Prepared, not yet validated** | Debian, Fedora, RHEL, Rocky, Alma, Arch and Alpine. If you try one, please tell us how it went |
| **Accounts** | None. The repository is public; a read token is only needed for a private mirror or fork ([guide](docs/guide.md#read-token-private-repositories-only)) |

<a name="install"></a>
<img src="docs/assets/v1/sec-05-en.svg" width="100%" alt="05 — Install"/>

Run on the server:

```bash
curl -fsSL https://raw.githubusercontent.com/X-Delta-Core/xdc-keel.server/main/scripts/install.sh | sudo bash
```

The installer installs the dependencies, creates the Python environment, registers the `xdc-panel` service, creates the **console Linux account** (`xdcadmin`, with sudo, no password and no SSH login), applies safe system optimisations and checks that the panel responds. It also offers to connect the server to Tailscale, its private network: it asks for an auth key, or reads `XDC_TAILSCALE_AUTHKEY`, and `XDC_TAILSCALE=0` skips it. The server can also join later from the panel, by signing in to Tailscale in the browser. If an update fails, it **restores the previous version by itself**. At the end it prints **ALL SET — DASHBOARD RUNNING** (in Portuguese, «TUDO PRONTO — DASHBOARD ATIVO») with the installed version, the port-forwarding command already filled in (user and server IP), the address to open and the **setup key**.

Options such as pinning a commit, skipping the system optimisations or choosing another port are in the [useful commands](docs/guide.md#useful-commands).

<a name="first-steps"></a>
<img src="docs/assets/v1/sec-06-en.svg" width="100%" alt="06 — First steps"/>

1. **Open the tunnel.** On your computer, in a terminal you leave open:

   ```bash
   ssh -L 8095:127.0.0.1:8095 USER@SERVER-IP
   ```

2. **Create the administrator.** Open **http://127.0.0.1:8095**, paste the setup key and choose a user name and password. The key is then deleted and the setup screen never appears again. To see the key before creating the administrator: `sudo cat /var/lib/xdc-panel/setup-token`.
3. **Take the tour.** The compass button at the top explains every page and dialog; inside any dialog, the **?** button explains what you are looking at.
4. **Finish the checklist.** **Server ready** lists what is still missing, such as two-factor authentication on the panel, a tested alert channel and a saved backup recovery key.
5. **Publish a first project.** **Sites and apps → New project**, paste a GitHub repository and follow the wizard (see the recording above).
6. **Reach it from anywhere.** Without a public IP, use Tailscale, a temporary public link or Cloudflare Tunnel ([guide](docs/guide.md#reach-your-server-from-anywhere)).

Prefer to open the panel without the tunnel? In **Settings → Security → Panel access** choose *Direct access* (it asks for your password). Sign-in is always required; HTTPS and restricting your IP in the firewall are recommended. Or set up a private network in **Settings → Private network** (Tailscale recommended): the panel then opens over it too, with sign-in and two-step verification.

<a name="security-model"></a>
<img src="docs/assets/v1/sec-07-en.svg" width="100%" alt="07 — Security model"/>

**It lives on your server.** XDC Keel runs as a service on the machine it manages. There is no outside service and no account to create: the panel, its data (`/var/lib/xdc-panel`, mode 0700) and its settings (`/etc/xdc-panel/panel.env`) stay on the server.

**It opens only through an SSH tunnel by default.** Port 8095 does not answer the network until you choose *Direct access* in **Settings → Security**, which asks for your password. With a private network set up in **Settings → Private network**, the panel also opens over that network, with sign-in and two-step verification, unless you switch that off.

**It never changes anything without your confirmation.** Every operation goes through an audited queue, any dangerous action asks for confirmation, and commands are always run as argument lists, never through a shell. The audit log can be exported (CSV) to keep off the server.

| Layer | What protects it |
|---|---|
| Sign-in | HttpOnly cookie, CSRF protection, rate-limited attempts, two-factor authentication and roles (admin, operator, read-only); sessions are listed and can be ended |
| Console | Administrators only; it asks for your password, is audited and closes by itself after 20 minutes without keystrokes |
| Sites and APIs | Each runs as an isolated system user; builds never run as root |
| Secrets | Tokens, SMTP passwords and 2FA secrets are encrypted at rest, with the key outside the database; `.env` values never return to the browser |
| Firewall | SSH is guaranteed before blocking is enabled, and the panel refuses rules that would lock you out |
| Updates | The exact commit is refused if the author's signatures are missing; if anything fails after installing, the previous version is restored by itself |

Found a vulnerability? Do not open a public issue: send a private message to the author on GitHub ([@Leonwardo](https://github.com/Leonwardo)) or follow the [security policy](SECURITY.md).

<a name="update-and-uninstall"></a>
<img src="docs/assets/v1/sec-08-en.svg" width="100%" alt="08 — Update and uninstall"/>

**From the panel.** The panel checks the public repository in the background, every 5 minutes without an account or every 30 seconds with a linked GitHub account. When there are new commits, **Panel update available** shows the list of changes. Accepting it downloads the exact commit and checks its signatures, backs up the panel data and code, replaces only `server/`, `web/`, `scripts/` and the licence and documentation files, tests startup and restarts. **Data, sites, domains, databases and settings are never touched.** In **Settings → Panel updates** you can choose the channel, require GitHub-verified signatures and roll back to a previous version with one click. A copy of the panel is made before every update, and the 8 most recent are kept.

**From the server.** Running the install command again does the same and keeps everything intact.

| Situation | Command |
|---|---|
| Install or update | `curl -fsSL https://raw.githubusercontent.com/X-Delta-Core/xdc-keel.server/main/scripts/install.sh \| sudo bash` |
| Remove the panel, keep data and sites | `curl -fsSL …/install.sh \| sudo bash -s -- --uninstall` |
| **Remove everything** (the server returns to its previous state) | `curl -fsSL …/install.sh \| sudo bash -s -- --uninstall --purge` |

`…/install.sh` is the full address from the first command. With the panel installed you can also use the local file: `sudo bash /opt/xdc-panel/scripts/install.sh --uninstall --purge`.

`--purge` deletes the panel, its data, the sites and APIs it published (services, Nginx vhosts, `xdc-*` containers), the `xdc-*` and `xdcadmin` accounts, and the cron, sudo, SSH, Fail2ban and kernel settings it wrote. Packages (Nginx, Docker, PHP, Node…) and the firewall stay; to reset the firewall: `sudo ufw reset`.

<a name="faq"></a>
<img src="docs/assets/v1/sec-09-en.svg" width="100%" alt="09 — FAQ"/>

<details>
<summary><b>Does my server need a public IP?</b></summary>

No. A server behind a router or CGNAT can be reached through Tailscale, a temporary public link (no account, domain or open ports) or Cloudflare Tunnel with your own domain. The panel shows every address of each project and who can open it. See [Reach your server from anywhere](docs/guide.md#reach-your-server-from-anywhere).
</details>

<details>
<summary><b>Will it touch the sites and containers already on my server?</b></summary>

It lists what already runs: Docker applications and the domains served by Nginx, Nginx Proxy Manager, Traefik, Apache, Caddy or a Cloudflare tunnel. It can link an existing Docker Compose application to Git and route domains through the system Nginx or Nginx Proxy Manager; Apache, Caddy and tunnels created outside the panel are read-only. Panel updates never touch data, sites, domains, databases or settings.
</details>

<details>
<summary><b>What happens if an update goes wrong?</b></summary>

The update tests startup after installing; if anything fails, the previous version is restored by itself. You can also roll back with one click in **Settings → Panel updates**, or restore one of the panel copies made before each update.
</details>

<details>
<summary><b>Which distributions are supported?</b></summary>

It is validated on Ubuntu Server 24.04. The installer also prepares Debian, Fedora, RHEL, Rocky, Alma, Arch and Alpine, which are not validated yet.
</details>

<details>
<summary><b>Which languages does the interface speak?</b></summary>

English (default), Portuguese from Portugal and Brazil, Spanish, French and German. English and Portuguese cover the whole panel; in the other languages, whatever is missing shows in English. Each person chooses on the sign-in screen or in **Settings → General**.
</details>

<details>
<summary><b>Can I run it on Windows or macOS?</b></summary>

Only for development. On Windows the panel shows real data from the computer, and Linux operations (console, firewall, cron…) are unavailable. See [CONTRIBUTING](CONTRIBUTING.md#development).
</details>

<details>
<summary><b>Why do the commands still say <code>xdc-panel</code>?</b></summary>

XDC Keel is the new name of XDC Control. The repository is now `xdc-keel.server` (the old address redirects), but the service, folders and commands keep their names so that existing installations and scripts keep working.
</details>

<details>
<summary><b>Is it open source?</b></summary>

No. The code is public to read and free to use, including inside a company, under the XDC Source-Available License 1.0; it may not be modified, resold, redistributed or offered as a service. See [Licence](#licence).
</details>

<a name="vigil"></a>
<img src="docs/assets/v1/sec-10-en.svg" width="100%" alt="10 — Vigil, in development"/>

<a href="https://github.com/X-Delta-Core/xdc-vigil.server"><img src="docs/assets/v1/vigil-en.svg" width="100%" alt="Vigil — desktop and mobile app, in development. The companion app for XDC Keel: servers always in view on macOS, Windows and Android, with iOS later, over an encrypted channel."/></a>

**[Vigil](https://github.com/X-Delta-Core/xdc-vigil.server) (in development)** is the companion app of XDC Keel: a small view of every server on the desktop and a phone app with status, alerts and quick actions. In *Settings → Vigil app* the panel first offers to install it: a QR code downloads the Android app from the latest Vigil release on GitHub, with Windows and macOS downloads next to it; iPhone comes in a later phase. A server is then added only by scanning the QR code shown in its own XDC Keel or, for a computer without a phone, by pasting a code valid for 5 minutes. Both need an administrator with two-step verification, who types the password and the 6-digit code and then approves the device, and every request after that is signed by the device. Vigil works only over the server's private network (*Settings → Private network*), which the phone and computer join too: Tailscale (recommended), NetBird, ZeroTier, the local network or another VPN. Vigil requests from the public internet are refused, even when signed. The panel also tells Vigil what kind of machine the server is, so the app can show it. The panel side is in place; the app is a prototype, still in development, and its code is public at [X-Delta-Core/xdc-vigil.server](https://github.com/X-Delta-Core/xdc-vigil.server). Step by step: [Guide → Vigil app](docs/guide.md#vigil-app); how the pairing works: [Architecture → Pairing with Vigil](docs/architecture.md#pairing-with-vigil); the full protocol shared by the panel and the app: [docs/vigil-pairing.md](docs/vigil-pairing.md).

<a name="licence"></a>
<img src="docs/assets/v1/sec-11-en.svg" width="100%" alt="11 — Licence"/>

The code is **public for anyone to read and use for free**, including inside a company, under the [XDC Source-Available License 1.0](LICENSE). It is not open source: it **may not be modified, resold, redistributed or offered as a service**, and the author's signatures may not be removed.

- Every code file carries an `XDC-SIG` signature and the panel checks them at startup; without them it **does not start**.
- Want to propose an improvement? Open a pull request: sign the [CLA](CLA.md) once (a bot asks for it in the PR itself), the tests run automatically and the PR stays pending until the author reviews and accepts it. See [CONTRIBUTING](CONTRIBUTING.md).
- «X Delta Core», «XDC», «XDC Keel» (formerly «XDC Control») and the logo identify this product and may not be used for another.

<br/>

<img src="docs/assets/v1/footer-en.svg" width="100%" alt="XDC Keel by X Delta Core. Faro, Portugal. XDC Source-Available License 1.0."/>

<p align="center"><sub>© 2026 X Delta Core · author <a href="https://github.com/Leonwardo">@Leonwardo</a> · visuals generated by <code>build_docs_assets.py</code> and <code>build_docs_pages.py</code>, recordings by <code>record_flows.py</code> and <code>record_installer.py</code> in <code>docs/brand/tools/</code></sub></p>
