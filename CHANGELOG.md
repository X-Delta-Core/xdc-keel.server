<p align="center"><img src="docs/assets/v1/lang-en-on.svg" height="34" alt="English (current)"/>&nbsp;<a href="docs/pt-PT/CHANGELOG.md"><img src="docs/assets/v1/lang-pt-off.svg" height="34" alt="Português"/></a></p>

<img src="docs/assets/v1/page-changelog2-en.svg" width="100%" alt="XDC Keel · Changelog — what changed, version by version. Twenty-six releases in the 0.x phase, latest first."/>

XDC Keel (formerly XDC Control) is in the **0.x** phase: it works and is in use, but it still evolves quickly and may change between versions. The installed version shows in the panel footer and in **Settings → Panel updates**. Numbers follow [SemVer](https://semver.org/).

| Part | Meaning |
|---|---|
| **MINOR** | `0.MINOR.0` · new features or changes worth your attention |
| **PATCH** | `0.MINOR.PATCH` · fixes and smaller improvements |
| **1.0** | once the installer and updates are validated on several distributions |

<img src="docs/assets/v1/cl-timeline-en.svg" width="100%" alt="Release line: series 0.1 to 0.9 with the number of releases in each, and 1.0 after validation on several distributions."/>

<details>
<summary><b>All versions</b></summary>

| Version | Date | Highlight |
|---|---|---|
| [0.9.4](#v0-9-4) | 2026-12-23 | Stronger walls between a site and the server, a «Go back» that checks itself, and numbers that say what is true |
| [0.9.3](#unreleased) | 2026-12-12 | Safe restart with backup, network failover (cable, Wi-Fi, 4G/5G), automatic e-mail, new name and pairing with the Vigil app |
| [0.9.1](#v0-9-1) | 2026-12-06 | Visits for every site, video calls that work on any network, and each site state with its own words |
| [0.9.0](#v0-9-0) | 2026-12-06 | See the state and act without searching |
| [0.8.18](#v0-8-18) | 2026-12-06 | Offline and «In preparation» pages that update live, the new DELTA CORE wordmark, and a better database explorer |
| [0.8.17](#v0-8-17) | 2026-12-06 | Private access: a domain that only opens to you, outside the paths the apps use; a new offline page |
| [0.8.16](#v0-8-16) | 2026-12-05 | Deploy history for every project, the site's own favicon, a working «Switch site off» button and a tidier Sites page |
| [0.8.15](#v0-8-15) | 2026-12-05 | Two-factor QR codes, per-project security audit, health checks, metrics and scheduled tasks, first-class PostgreSQL, preview links, and branded offline and «Coming soon» pages |
| [0.8.14](#v0-8-14) | 2026-12-05 | A live, flicker-free monitor screen, hosting for PHP sites that came from shared hosting, tuning for heavy traffic and a new X Delta Core mark |
| [0.8.13](#v0-8-13) | 2026-12-04 | Hide APIs behind the site, Hostinger-style hosting tools, X Delta Core brand and a sturdier monitor |
| [0.8.10](#v0-8-10) | 2026-12-04 | Monitor with three pages and built-in visits, safer behind a proxy, good-practice advice and lighter polling |
| [0.8.9](#v0-8-9) | 2026-12-03 | Monitor restart loop fixed, real internet quality and a redesigned monitor screen |
| [0.8.8](#v0-8-8) | 2026-12-03 | A monitor screen that never glitches, and honest reachability checks |
| [0.8.7](#v0-8-7) | 2026-12-03 | A linked subdomain becomes the project's address, and fewer false alarms |
| [0.8.6](#v0-8-6) | 2026-12-03 | Cloudflare managed from the panel, a .env and a database for every project, and projects that talk to each other |
| [0.8.5](#v0-8-5) | 2026-12-03 | Access from anywhere: Cloudflare Tunnel, temporary public links and «How to access» on each project |
| [0.8.4](#v0-8-4) | 2026-12-03 | Firewall ports that really open, smarter stack detection and sturdier deploys |
| [0.8.3](#v0-8-3) | 2026-12-03 | Fast updates and a lighter monitor screen |
| [0.8.2](#v0-8-2) | 2026-12-03 | Monitor screen: always shows up |
| [0.8.1](#v0-8-1) | 2026-12-02 | A graphical, complete monitor screen, rebuilt backups and a faster panel |
| [0.8.0](#v0-8-0) | 2026-12-02 | Sites and apps redesigned, encrypted backups to the cloud, a status screen on the server's monitor and English by default |
| [0.7.0](#v0-7-0) | 2026-12-02 | New design, following Apple's guidelines |
| [0.6.0](#v0-6-0) | 2026-12-02 | Adapts to a server that is already running |
| [0.5.0](#v0-5-0) | 2026-12-01 | Five languages, a guided tour through every sub-page, and an audit of all 38 pages |
| [0.4.0](#v0-4-0) | 2026-12-01 | Own licence and signatures, contributions with a CLA, a glass design and a one-command installer |
| [0.3.0](#v0-3-0) | 2026-12-01 | A real terminal and file browser in the browser, maintenance, scheduled tasks, SSH access and uptime |
| [0.2.0](#v0-2-0) | 2026-11-30 | Users, roles and 2FA, encrypted secrets, GitHub sign-in, databases, containers and the firewall |
| [0.1.0](#v0-1-0) | 2026-11-30 | First version: live overview, sites and APIs from GitHub, domains and SSL, and self-updates |

</details>

<a name="v0-9-4"></a>

## 0.9.4 · 2026-12-23

**Fixed: deploys no longer overheat small servers.** A build used every core at full speed and took a Mac mini from 47 to 100 °C in seconds. Builds now use half of the cores: they take a little longer and the sites keep the rest.

**Security**
- **A site can no longer influence the server through its own folder.** The panel stops following links when it changes owners, permissions or files there (`server/safefs.py`). Names that come from a repository are checked before they reach systemd or Nginx.
- **Docker Compose files are read against a closed list.** An option the panel does not know is refused, and so are builds, secrets and mounts outside the project. Compose no longer sees the panel's own environment.
- **Your password (and 2FA code) is asked again** to create an administrator, promote someone, change a password or reset 2FA. A forgotten open session is no longer enough.
- **Failed sign-ins are recorded** in the Audit log, and several in one hour raise an alert.
- **Every Node.js, Python and .NET project has a memory and processor limit.** Automatic by default, editable on the project page. If the project does not start with a new limit, the previous one comes back. Limits reach each project on its next deploy or restart.
- **`.env` files and private keys are for administrators only**, also in the file manager. The panel's own folder can no longer be published or managed as a project.

**Deploys and backups**
- **«Go back» only finishes when the previous version answers.** It also restores how that version started. If it does not answer, the current one stays live. Automatic deploys no longer undo it: they wait for a newer commit.
- **A push during a deploy is no longer lost**, and a commit the queue refused is tried again.
- **Cleaning up never removes the last good version**, and a failed build leaves nothing on disk.
- **A partial backup counts as failed** and raises an alert. Manual backups and the copy made before emptying a database can now be restored over a database that already has tables.

**Honest numbers**
- Visits count people opening pages. API calls, apps and the panel's own checks are left out, from this version on. A site switched off on purpose no longer shows server errors.
- «With HTTPS» and «Subdomains» include projects behind Cloudflare Tunnel. There is one count of open ports: the ones the firewall really lets through.
- «Up to date» now covers the panel and the operating system. What the panel cannot read says so, instead of looking fine. This includes SSH keys, which are now read correctly under systemd isolation.

**Interface**
- «Server ready» separates required from recommended steps. Alerts that are set up but switched off show a warning and one button to turn them on.
- Project cards show the full address, with the actions below it. The side menu has no repeated icons and can stay open with names (*Settings → Appearance*).
- Fixed: «New user» in *Settings → Users* opened the form for Linux accounts, so panel accounts could not be created there.
- On a phone, switches keep their shape and search is a button beside the other actions.
- The operations list loads without the full logs, which come when you open one.
- Every page was checked in light and dark, on a computer and at phone width: text contrast, text size and touch areas. The «new version» notice is shorter on a phone and no longer uses a name that ad blockers hide.

- One design for every control: lists, checkboxes, switches, dates, files, sliders and choice cards look the same on every page and in every dialog. The browser's own ones are gone.

**Connections**
- **Cable, Wi-Fi, 4G/5G dongle and phone on one page** (*Network → Connections and failover*), in the order you choose. When the one in use loses the internet, the server moves to the next and returns when it recovers.
- **4G/5G dongles that need an APN are now set up in the panel**: operator, PIN, network type and roaming (`server/modem.py`). A step-by-step check says where it stopped, and the last PIN attempt is never used, so the SIM does not lock.
- **Your own rules**: fast, balanced or relaxed switching, a role for each connection (in order, last resort, left out), a manual choice with an end time, and a failure test that disconnects nothing.
- **A monthly mobile data limit**, with alerts at 80% and at the end, and the option to stop using it. Backups on mobile data are tested rarely, so they use almost nothing.
- Fixed: a cable that NetworkManager does not manage is now part of the switching, IPv6 follows the same order, and a Wi-Fi sign-in page no longer counts as internet. The server only moves to a connection that answered.

**Webhooks**
- **Discord, Slack, Microsoft Teams, ntfy, Gotify or any service that takes JSON**, up to 12 at once. Each one chooses what it receives from 15 events: deployments, sites that go down and recover, panel updates, failed operations, server health, certificates, backups and sign-in attempts.
- **Discord messages use the new component layout**, with a colour for each state, the project, commit and duration, and links. No Discord application is needed, only the channel's webhook address.
- **What fails is tried again.** Alerts wait in a queue on disk, respect the service's rate limit and survive a restart. *Latest deliveries* shows the result of each one, and the reason when it fails.
- Adding a webhook now turns alerts on. Before, a webhook could be set up and tested while the main switch stayed off, and nothing was ever sent. Deployments and panel updates were never sent at all.

<a name="unreleased"></a>
<img src="docs/assets/v1/cl-unreleased-en.svg" width="100%" alt="Unreleased — New name in the repository and code headers, and pairing with the Vigil app"/>

## 0.9.3 · 2026-12-12

**Back: the «Engineering by X Delta Core» signature**, small and discreet, on the «Offline», «In preparation» and «Access denied» pages, on the sign-in screen and in the panel footer. It is the same component the other X Delta Core sites use (`web/brand/xdc-signature.js`).

**New: a site can declare its own web policy** (`keel.json` next to the site's `package.json`; `server/webpolicy.py`). The static part of a full application had no security headers at all, and every unknown address answered 200 with the home page. A site can now ask for a Content-Security-Policy (with a per-request nonce, so scripts injected by Cloudflare keep working), HSTS, `noindex` private areas served from an empty page, and real 404s. Values come from a closed list, because the file ends up in the Nginx configuration: a wrong one stops the deploy before the new version goes live. Without the file nothing changes, an API on the same domain keeps its own headers, and rollbacks and previews use the policy of their own release.

**Fixed: a deploy cut short by a panel restart was never tried again.** The commit was already marked as handled, so the site stayed on the old version until someone pressed Deploy. Automatic deploys now wait while the panel updates itself, and one that a restart still interrupts is published again when the panel comes back (once per commit, so a deploy that brings the panel down cannot loop). A command killed by the restart is recorded as interrupted, not failed. Applies to sites, APIs and linked projects with automatic deploys on.

**Fixed: old pages after a deploy.** HTML served by Nginx (static sites and the static part of full applications) had no `Cache-Control`, so browsers kept it by guesswork and could open the previous version after a deploy. It is now sent with `no-cache` (revalidated, 304 when unchanged); hashed files in `/assets/` keep their one-year cache. Each site gets it on its next deploy.

**Fixed: ASP.NET check and deploys as an isolated user.** `dotnet publish` failed with `IOException … 'NuGet-Migrations'` when run by a user other than the one that first used the SDK (shared named mutex in `/tmp`). Each build user now gets its own `TMPDIR` and the SDK first-run step is skipped.

**New (0.9.3): safe server restart** (*Settings → Restart and maintenance*; `server/restart.py`, `web/pages-restart.js`)
- **Why a restart is pending:** reads `/var/run/reboot-required.pkgs`, classifies each package (kernel, libc, systemd, OpenSSL, firmware, other) with a plain-language reason, compares the running kernel with the newest installed one and shows uptime in days. When the kernel is not the reason it suggests restarting only the affected services (`needrestart`) instead of the whole server.
- **Backup first, always:** manual and scheduled restarts run a full backup (restic tasks and database dumps); if it fails the server is **not** restarted and an alert is sent.
- **Active users:** counts visitors in the last 5 minutes from the Nginx logs and the people logging in, buying, paying or uploading per site. The restart dialog shows the numbers and asks for an extra confirmation when someone is mid-action; scheduled restarts wait for a free moment up to a configurable limit.
- **Optional schedule** (weekly, every two weeks, monthly; day, time, low-traffic window), only when there is a reason (pending flag or uptime above a limit), run by the existing maintenance loop.
- **No cut for clients:** in-flight connections are drained before rebooting, site units now start after `network-online.target` and the databases, and Nginx keeps serving the maintenance page while the server comes back.
- **After boot:** the panel waits for the system to settle, checks services and uptime monitors, restarts what failed and stores and sends a "what went well / what failed" report.
- Suggests Livepatch and `Automatic-Reboot "false"` to avoid needless restarts.

**New: automatic e-mail** (*Network → E-mail*; `server/mail*.py`, `web/pages-mail.js`, [docs/mail.md](docs/mail.md))
- **A mail API for your sites:** `POST /api/mail/v1/send` with a per-site key (hashed, shown once, scoped by From address, rate limit and IP, revocable) queues verification, password-reset and notification e-mail; `GET /messages/{id}` and `/health` report the result. Stable error codes, idempotency keys, at most 5 recipients, header-injection safe, always text + HTML.
- **Persistent queue with retries:** backoff for transient failures, final on 5xx, suppression only for non-existent mailboxes, per-key, global and daily limits, content deleted after 7 days and a masked-recipient log.
- **Two transports:** SMTP relay (recommended; password sealed in the vault) and direct MX delivery with MTA-STS awareness. DKIM signing (RSA 2048, relaxed/relaxed) with the key generated in the panel.
- **Deliverability toolkit:** SPF, DKIM, DMARC, MX, PTR, MTA-STS and TLS-RPT checks in plain language with the exact records, a score and anti-spam checklist, one-click record creation on Cloudflare zones (preview and confirmation; SPF is extended, never replaced) and a test send with a credential-free SMTP transcript.
- **Free route first:** provider presets (Brevo 300/day, Mailjet, Resend, Gmail/Workspace SMTP, your own SMTP; Amazon SES, Mailgun and Microsoft 365 also listed) fill in host, port, TLS, SPF include and the plan's daily ceiling, and a five-step **free-setup wizard** (*E-mail → Envio gratuito*) takes you from choosing the service to the deliverability score. Provider DKIM/verification CNAME/TXT records can be pasted once; Keel checks them and creates them on Cloudflare (DNS-only). Any SMTP can be swapped in later without code changes. The docs say plainly that a residential IP cannot be made clean by software and describe the optional static-exit VPS over Tailscale/WireGuard.
- Tests need `dkimpy` (`requirements-dev.txt`); the runtime dependencies do not change.

**New: network connections with automatic failover** (*Server → Connections*; `server/netfailover.py`, `web/pages-netfo.js`)
- **Cable, Wi-Fi and 4G/5G USB modem:** detected through NetworkManager (with `/sys/class/net` and `ip` as fallback), showing state, IP, gateway, signal, route metric and traffic. Configurable priority (for example cable > Wi-Fi > 4G/5G) applied with route metrics, without dropping existing connections.
- **Failover in seconds:** a monitor tests real internet on each interface (ping per interface, several targets) and only switches after N consecutive failures; it goes back to the main one after M consecutive successes (hysteresis). The 4G/5G can be backup-only (probed once a minute) with a monthly data counter and a limit warning.
- **Easy Wi-Fi:** list networks, connect with a password (sent to `nmcli` by stdin, never in arguments, logs or audit), save several with priority, forget; works as a backup while the cable is the main link.
- **History and alerts:** each switch (from, to, reason, outage length) is logged and sent through the alert channels.
- **Safe changes:** admin only, password + 2FA and audit like the restart; if a change may cut the connection you are using, the panel warns first and undoes it in 60 s if it stops responding.

**Renamed to XDC Keel**
- **The repository is now [`X-Delta-Core/xdc-keel.server`](https://github.com/X-Delta-Core/xdc-keel.server).** GitHub redirects the old `xdc-dash.server` name, and installations move their saved update address to the new one by themselves (`PANEL_REPOSITORY` and `official_repository` in `server/gitops.py`); forks and other repositories are left alone.
- **`XDC-SIG` headers say «XDC Keel».** The signature itself does not change, so existing installations keep verifying every file.
- **`LICENSE` and `NOTICE` carry the new name**, noting that it was formerly XDC Control.

**New: pairing with the Vigil app** (*Settings → Vigil app*; `server/vigil.py`, `web/vigil.js`)
- **A server joins Vigil only through a QR code** shown after the administrator confirms the password and two-step code. The code is single-use and valid for 120 seconds.
- **Both screens show the same 6-digit code**, which the administrator confirms in the panel before the phone is accepted.
- **One Ed25519 key per device**, kept on the device; the panel stores only public keys. Every request after pairing is signed, carries the time and a single-use nonce; there are no bearer tokens.
- **What the app can do:** see the server summary and alerts, open the panel through a single-use link, and, for administrators, open a temporary access tunnel.
- **Revocation cascades:** revoking a phone also revokes the computers it authorised. Every Vigil action is in the audit log.
- The contract shared by the panel and the app is [docs/vigil-pairing.md](docs/vigil-pairing.md).
- **Computers authorised by the phone** receive the server over the local network in a sealed hand-off, and the panel signs each authorisation so the computer can check it (contract section 6.1).
- **Stricter QR code.** Only an administrator with two-step verification on can show it, after typing both the password and the 6-digit code. A session opened from the app cannot pair more devices, and only the administrator who made the code can approve the phone.
- **The 6-digit code no longer leaks into the address bar.** Typing the last digit sent the form through the browser instead of the panel. The password and code ended up in the URL and nothing happened. This affected every form with a 6-digit code, including turning on two-step verification. Forms now always go through the panel, and the panel blocks any form the browser would submit on its own.
- **A private network for the server.** *Settings → Private network* (in *Access and security*; `server/privatenet.py`, `web/privatenet.js`) connects the server to Tailscale (recommended), NetBird, ZeroTier, the local network or another VPN. For Tailscale, «Sign in to Tailscale» does what `tailscale up` does: the panel installs Tailscale if it is missing, shows the sign-in link with a QR code and refreshes once the server is on the tailnet; an auth key works too, and HTTPS inside the tailnet is one switch. Once a network is set up, the panel opens over it with sign-in and two-step verification (switch it off to keep SSH tunnel only), and the Vigil app works only over it: Vigil requests from the public internet are refused even when signed (contract section 1.2). The server installer offers the same with `XDC_TAILSCALE_AUTHKEY`, and a server can join later from the panel.
- **Pair a computer without a phone.** The panel can show the pairing code as text to copy and paste into the Vigil desktop app ("Adicionar com código"), valid for 5 minutes, with the same checks as the QR code and the same 6-digit approval (contract section 1.1).
- **Install Vigil from the panel.** Before the QR code, the panel asks whether the phone already has the app. If not, it shows a QR code that downloads the Android APK straight from the latest Vigil release on GitHub, plus Windows and macOS downloads with the steps for the unsigned prototype. iPhone comes in a later phase.
- **The app shows a photo of the machine.** The panel tells Vigil what this server is (Mac mini, iMac, laptop, mini PC, Raspberry Pi, VPS, cloud and more, `server/machine.py`), and the administrator can correct it in *Settings → Vigil app*.

**Backups**
- **Copies to Google Drive no longer fail when the Drive is slow to answer.** The first check of the destination now retries, and restic waits up to 5 minutes for rclone instead of 1 minute. Before, a single slow listing failed the whole task with «Client.Timeout exceeded while awaiting headers».
- **Each destination shows its space:** the size of this server's copies, how much of the account is used in total, and how much is free. It is read with `rclone about` and `rclone size`, kept for an hour and measured again after every successful copy. It warns when the account is over 90% full.

<a name="v0-9-1"></a>

## 0.9.2 · 2026-12-10

- Added Vigil access diagnostics with the configured private route, published domain, access window and latest authenticated contact.
- Added a stable GitHub release channel and optional automatic installation. Updates check available disk space and require a data snapshot before replacing panel files.
- The Vigil summary now includes the last deployment and restart status for each project.
- Project overviews show the last deployment, cached certificate check and latest general site backup.

## 0.9.1 · 2026-12-06

<img src="docs/assets/v1/cl-0.9.1-en.svg" width="100%" alt="0.9.1 · 2026-12-06 — Visits for every site, video calls that work on any network, and each site state with its own words"/>

- **Monitoring → Visits.** A new first tab with the visits to every site on the server together, or one site at a time: 24 hours, 7, 30 and 90 days or **all time**. Visitors, new visitors, page views, requests, bandwidth and server errors (with the change against the previous period), a chart for any of them, and the top countries, pages, sources (Google, social networks, direct), IP addresses and domains, plus devices, browsers, systems and response codes. A table compares the sites; a click filters one. No cookies or scripts on the sites: everything comes from the Nginx logs, read every 5 minutes from where the last read stopped and kept as counts in `data/visits.sqlite`, so the history survives log rotation (the first read also counts what the rotated logs still have). A visitor is the /24 network + the browser, hashed with a salt of this panel; IPs are kept for 30 days and only administrators see them in full.
- **App counters.** In the same tab, count new rows in any table of your PostgreSQL or MariaDB databases (accounts created, orders, messages): you pick the database, the table and the date column, and the panel only counts, read-only, with quoted names and no free SQL.
- **TURN server for video calls.** *Network and firewall → Video calls* installs coturn and locks it down: UDP only on 3478 and a small relay range (40 ports by default), no public STUN, no TCP, no console; only temporary credentials signed with a shared secret (the app gives them to meeting participants); internal networks, loopback and the server's own IPs are denied as destinations, so it can never be used to reach the server; per-credential, total and bandwidth limits; the service runs isolated with at most 256 MB and 60% of a core. «Give to a project» writes `XDC_TURN_URLS` and `XDC_TURN_SECRET` to the project's `.env` without showing them; «Rotate secret» invalidates every credential already handed out.
- **Each site state says its own thing.** Moving a site that was already down between Offline, In development and Switched off now reloads Nginx (before, the domain kept the previous state: «Offline» instead of «In preparation»). A page already open switches its text in place, without reloading. Jobs, history, monitoring and the status strip say «Offline», «In development» or «Switched off» instead of «switched off» for all three. «In development» can also carry a message (e.g. «Launching in January»).
- **Maintenance window.** *Monitoring → Alerts*: silence every alert for 30 minutes up to 12 hours while you update or migrate; it ends by itself, the status strip shows it, and whatever is still wrong is sent once it ends.
- **The XDC logo in gold.** With the X Delta Core brand, the open sidebar, the server monitor screen and the sign-in screen show the XDC logo (the X, the D and the C joined) in the brand gold, sized to fit; the closed sidebar keeps the X. The name no longer runs under the «pin sidebar» button.
- **Cleaner Overview.** The six-card «Server status» strip from 0.9.0 is gone; the header sentence still says how many points need a look, and each one stays in the notifications and the sidebar counters.
- **Warning before the session ends.** Five minutes before, a notice offers «Continue session» (up to 3× the session time, at most 72 h after signing in); after that it asks you to save your work and sign in again.

<a name="v0-9-0"></a>

## 0.9.0 · 2026-12-06

<img src="docs/assets/v1/cl-0.9.0-en.svg" width="100%" alt="0.9.0 · 2026-12-06 — See the state and act without searching"/>

- **New menu: Monitoring and Backups have their own entry.** *Monitoring* brings together uptime monitors, alerts and channels, system logs and panel operations; *Backups* is the page that used to be under Settings. Settings keeps only preferences, and the Server page only resources and the system. Old links (`#settings/backups`, `#settings/alertas`, `#settings/logs`, `#settings/tarefas`, `#server/uptime`) still work and redirect.
- **«Server status» strip on the Overview.** Six cards answer «do I need to do anything?» in five seconds: backups, sites, certificates, updates, security and alerts, each with a colour and a link to where it is solved. A card that fails to read never hides the others.
- **Destructive actions out of the way.** «Rollback» on a project and «Restart» on the Server move into a «More» (⋯) menu, keyboard friendly (arrows, Esc), and the main action stays alone.
- **Backup recovery key.** While it is not saved outside the server, a warning appears in the notifications, the sidebar and the status strip.
- **Project ports that skip Nginx.** When a project served by Nginx or the tunnel also listens on its internal port from the network, the firewall suggests closing it, and it now counts towards the protection score (the site keeps working: Nginx and the tunnel connect through 127.0.0.1).
- **Numbers that add up.** Domains shows domains in use, how many have HTTPS and subdomains (no more «0» repeated); Databases names manual dumps «Manual dumps» and links to the automatic copies; without Docker, Containers no longer shows ten counters at zero.
- **Interface (Apple HIG).** 44 px touch targets on touch screens, tabs that slide in a single row on the phone, three button heights (28 · 36 · 44), the same focus ring on text fields, the top bar search shrinks at medium widths, chart and table labels no smaller than 11 px.
- **Three ways to take a site down.** In *Sites and apps → Take offline* you now choose: **Offline** (the «Offline» page with your message, HTTP 503), **In development** (the «In preparation · Project in development» page, HTTP 503) or **Switched off** (no page at all: the domain does not answer, the connection closes). Uptime monitoring shows a switched-off site as «Switched off on purpose», not as down. You can move between the three without starting the project. Sites switched off before 0.9 keep the «Offline» page.
- **Public pages never reload themselves.** The «Offline» and «In preparation» pages check quietly every 30 seconds without reloading (the globe and the logo keep turning) and only open the site once it really answers, twice in a row. The page of domains without a project used to reload every 30 seconds because Nginx did not send `X-XDC-Soon` on `/`; the panel fixes that rule by itself after the update.
- **Alerts to Discord, Slack, Microsoft Teams, ntfy, Gotify or any webhook.** New channel in *Settings → Alerts*, with «Send test». The generic webhook sends JSON and, with a secret, signs it (`X-XDC-Signature: sha256=…`). The address and the token are encrypted at rest and never go back to the browser.
- **Require two-step verification.** *Settings → Users and 2FA*: don't require (default, as before), administrators or all accounts. An account it covers without 2FA signs in but can only turn it on (or sign out) until it does. Only an administrator who already has 2FA can switch the rule on, so nobody is locked out by mistake.
- **Appearance separate from colour.** *Settings → Appearance*: Light, Dark or Automatic (follows the system) for every colour, not only the custom one. New installations open in Automatic; existing ones stay as they were.
- **Sidebar counters that mean something.** *Sites* counts sites that failed, not the number of sites; every page shows how many warnings point to it (backups, domains, services…).
- **Clearer states and texts.** A switched-off site no longer shows as «Published» on the Overview, and the Overview line reads «4 online · 1 switched off». «OK 0 days ago» becomes «today», and no more «task(s)» or «destination(s)».
- **One number for panel code backups.** The copies kept before each panel update are now 3 everywhere (update, Maintenance, installer and the interface said 5 or 3).
- **Safer forms.** Field errors are linked to their field (`aria-invalid`, `aria-describedby`) for screen readers, and in a destructive confirmation the focus starts on «Cancel», so a stray Enter does not confirm.

<a name="v0-8-18"></a>

## 0.8.18 · 2026-12-06

<img src="docs/assets/v1/cl-0.8.18-en.svg" width="100%" alt="0.8.18 · 2026-12-06 — Offline and «In preparation» pages that update live, the new DELTA CORE wordmark, and a better database explorer"/>

<details>
<summary>Read the 8 changes in 0.8.18</summary>

- **Public pages update by themselves.** Next to every offline page (and the page of domains without a project) there is now a small `__xdc_brand.json`. An open page reads it every 15 seconds and, when you change the logo, the colour or the preset brand in the panel, swaps everything in place without reloading. Pages are written atomically, so a visitor who loads one while the panel rewrites it gets the previous complete page and never half a file (that was the black page with only «Em breve»). After the update, the panel rewrites every page and its Nginx rule by itself.
- **«In preparation» instead of «Coming soon».** Domains pointing to the server without a project show the same page as an offline site, with «Site in preparation» and «Project in development», and open the site by themselves as soon as a project is published there.
- **DELTA CORE wordmark redrawn like the X.** Solid letters, 45° cuts, the A as an open delta, the R leg as a separate piece (the same cut that splits the X) and the X gold gradient, in the dark and light versions of the X Delta Core preset.
- **«Access denied» page with the panel brand.** Projects with private access now answer visitors outside the tunnel with the same page as offline sites (dotted globe, logo, colour and credits), with «Access denied», «Private area» and HTTP 403, also updating live. It is a file served by Nginx instead of HTML inside the configuration.
- **Two-factor code in six boxes.** Wherever a 6-digit code is asked (sign-in, turning on 2FA), the field becomes six glass cards: typing moves to the next one, backspace goes back, the arrows move, pasting or phone auto-fill fills them all, and the sixth digit sends the form by itself. On sign-in a link switches to a recovery code. Respects reduced motion and reduced transparency.
- **DELTA CORE at the height of the X.** In the sidebar, sign-in, previews and the server monitor screen the wordmark now has the X height. The monitor screen asks for the brand images with their version, so a panel update shows the new drawing at once instead of after a day of cache.
- **Reset a database.** A «Reset» button on each database empties every table and restarts the counters, keeping tables, columns, indexes, relations and users. A complete dump is saved in Databases → Backups first, and the database name must be typed to confirm.
- **Data tables you can move around.** Row numbers in a fixed first column, a visible scroll bar, drag with the mouse to move in any direction, the mouse wheel moves sideways when there is nothing more below, and a shadow shows the side with more columns. Also in SQL results.

</details>

<a name="v0-8-17"></a>

## 0.8.17 · 2026-12-06

<img src="docs/assets/v1/cl-0.8.17-en.svg" width="100%" alt="0.8.17 · 2026-12-06 — Private access: a domain that only opens to you, outside the paths the apps use; a new offline page"/>

<details>
<summary>Read the 7 changes in 0.8.17</summary>

- **New offline and «Coming soon» page.** The flat map is now a dotted 3D globe that turns by itself and can be dragged 360° in both directions (over the poles too, Antarctica and the islands included), or turned with the arrow keys, with cities on every continent linked by arcs, coordinate pings that move with the globe, an atmosphere and stars. The domain shows under the message as before, the top bar only has HTTP 503 and the local time, and the check runs silently every 30 seconds (and when the connection or the tab comes back), reloading when the site is back.
- **Any logo becomes dots.** The image is read at 480 px and every cell of the hexagonal grid looks at its whole area, so thin strokes and outline logos (the full TECH LAB wordmark) stay visible, with smaller dots where the shape is thinner. Logos with transparency use the alpha channel (half-transparent ones too); logos with a background (the TechLab icon, JPEG) use the difference to the corner colour, or to the average brightness when the background is uneven. Wide wordmarks use the side margins; small shapes and the name initial grow to fill the frame. Coloured parts keep their colour (the lime bar of TechLab, the gold of X Delta Core) when they contrast with the background; white, black and greys follow the theme. The dots spiral in, tilt in 3D towards the pointer, run from the cursor, catch a sweeping light and waves, and burst and come back on a click. Checked with every logo of both preset brands, light and dark themes, phones and reduced motion.
- **Colour and credits on the public pages.** Settings → Appearance has a new «Public pages colour»: a round swatch that opens the same colour window as the header (hexagon palette, spectrum, recent colours and hex code) and saves as you pick, plus «Use the brand colour» and a preview of the page. It colours the title, the globe and the effects of the «Site offline» and «Coming soon» pages, and stays when you switch brand. The footer of those pages now credits «Built by X Delta Core», in the visitor's language.
- **Less disk used by sites.** Each site now keeps its last 3 published versions instead of 5 (each one carries its installed dependencies). Server → Maintenance has a new «Old site versions» clean-up that shows every old version with its size and removes them on request, never the one in use. The installer keeps the last 3 panel copies, like Maintenance. The empty `index.html` at the root of the repository was removed.
- **Site previews no longer stay blank.** A capture taken while an app is still starting (the card of a .NET project showed only white) is retried after 20 and 60 seconds and never replaces a good image; captures ask for reduced motion, so pages with intro screens and fades show their final state.
- **Availability for internal projects.** A project without a public address (such as the .NET API behind the main API) is now watched on the server itself: on its health path (`http://127.0.0.1:5080/health`) or, without one, on its port. Same alerts and history as the others; the Overview tab shows it too.
- **Private access per project** (Domains tab). Choose the public paths (for example `/api`); the rest of the domain (admin and status pages, the interface, the root) only answers to this server, Tailscale and, if you want, this server's own network: with Tailscale on and this server as the exit node you leave with its IP and get in from anywhere. Everyone else gets «Access denied» from Nginx before the request reaches the application, and the application's own login and 2FA are still asked for after that. Paths served by another project inside a public path stay public; outside it they stay private. The home IP is checked every 5 minutes and Nginx is rewritten when it changes.

</details>

<a name="v0-8-16"></a>

## 0.8.16 · 2026-12-05

<img src="docs/assets/v1/cl-0.8.16-en.svg" width="100%" alt="0.8.16 · 2026-12-05 — Deploy history for every project, the site's own favicon, a working «Switch site off» button and a tidier Sites page"/>

<details>
<summary>Read the 5 changes in 0.8.16</summary>

- **Deploy history.** Git and deploys now keeps a permanent record of every publish, automatic update, GitHub push, rollback, promoted preview and each time the site was switched off or on: commit before and after, message, author, who asked for it, how long it took, the result and the error when it failed, with the log one click away. Filters, totals and «Load more»; up to 1000 entries per project. Earlier deploys are imported from the operations list with the commit read from their logs.
- **Each project shows its own favicon** next to its name (and in the list view), read from the published site and refreshed after every deploy. Only icons from the site itself are fetched, with size and time limits, and an SVG is served sandboxed.
- **«Switch site off» works again.** The form closed without doing anything; it now switches the site off and opens the operation.
- **Sites and applications shows your projects first.** Project usage moved below them, above «Discovered in Nginx», and both are collapsible (the panel remembers whether each one is open).
- **Fixes:** the dependency check of the security audit failed for .NET and Composer projects; long-poll requests (`?wait=`) no longer inflate the response time in the metrics; the preview-link buttons wrap on narrow screens; a task run with «Run now» while paused is now kept in its history with the real result (systemd forgets a unit with no active timer as soon as it ends, so the result is read from the journal) instead of staying «running» or not appearing at all; requests to a path served by another project («Paths», for example `/api/tim` → an internal-only API) now count in that project's usage instead of the public site's, so an internal API no longer shows zero requests.

</details>

<a name="v0-8-15"></a>

## 0.8.15 · 2026-12-05

<img src="docs/assets/v1/cl-0.8.15-en.svg" width="100%" alt="0.8.15 · 2026-12-05 — Two-factor QR codes, per-project security audit, health checks, metrics and scheduled tasks, first-class PostgreSQL, preview links, and branded offline and «Coming soon» pages"/>

<details>
<summary>Read the 11 changes in 0.8.15</summary>

- **Two-factor sign-in with a QR code.** Enabling 2FA shows a QR code to scan with Google Authenticator, Microsoft Authenticator or Authy, generated by the panel itself; the secret key stays as a fallback.
- **Security tab per project.** A score (A–F) and checklist for HTTPS and the HTTP→HTTPS redirect, security headers, certificate expiry, exposed files (.env, .git…), cookies, vulnerable dependencies (npm, .NET, Composer), `.env` permissions and monitoring, each with how to fix it, plus a summary of all projects.
- **Health checks per project.** Projects with a public address get an uptime monitor (and one for their /health path) on first publish, shown on the Summary tab with latency and history, and removed with the project.
- **Metrics per project over time.** CPU, memory, processes, requests/min, 5xx errors and response time (average and p95), every minute, kept 48 h by the minute, 30 days by 15 minutes and a year by the hour: «Metrics» tab, last-hour strip on the Summary and top consumers on the Sites page. Nginx access logs now record the response time (existing servers are upgraded automatically).
- **Scheduled tasks per project.** «Tasks» runs a command every N minutes, hourly, daily, weekly, monthly or on a cron expression, as the project's isolated user in its published release with its .env, through systemd timers with a time limit, no overlapping runs, history, logs and «Run now».
- **PostgreSQL as a first-class engine.** Install and configure it from the panel (loopback only, scram-sha-256, memory from RAM), project databases with password rotation and safe deletion, .dump import/export, and a MariaDB → PostgreSQL migration assistant that copies structure and data and checks every table's rows. The read-only SQL explorer no longer accepts statements that leave read-only mode.
- **Preview links and staging publishes.** Projects without a domain get temporary, non-indexed addresses (`p-xxxxxxxx.<domain>` through the Cloudflare Tunnel, or trycloudflare) protected by a secret link or a password and with an expiry; «Publish as preview» builds a new release without touching production, checks it and lets you promote it or discard it.
- **Switch a site off without deleting it.** «Switch site off» on each project shows visitors a page with your brand (HTTP 503) and stops the project's processes; «Switch site on» starts them again first. Publishing while a site is off keeps it off. Uptime monitoring treats a site switched off on purpose as up, and paths routed to it answer 503.
- **New «Coming soon» and «Site offline» pages.** A world map drawn in dots with live coordinates, and your logo turned into animated dots automatically (a wave in the brand colour, dots that move away from the cursor). Light and dark themes, phones, five languages and reduced motion. Domains pointed at the server with no project, and new sites without files, show «Coming soon»; requests by IP still get no answer.
- **Secondary logo.** Settings → Appearance and brand takes a second logo for the public pages; without one, the brand mark is used.
- **Backups and the restore test skip `information_schema` and `performance_schema`.** They are views of the database engine, could not be restored, and made the restore test fail although every real database was fine.

</details>

<a name="v0-8-14"></a>

## 0.8.14 · 2026-12-05

<img src="docs/assets/v1/cl-0.8.14-en.svg" width="100%" alt="0.8.14 · 2026-12-05 — A live, flicker-free monitor screen, hosting for PHP sites that came from shared hosting, tuning for heavy traffic and a new X Delta Core mark"/>

<details>
<summary>Read the 7 changes in 0.8.14</summary>

- **Monitor screen that never blanks or loops.** The three pages rotate with a plain fade; the page no longer reloads in the middle of a rotation (hourly, or after five errors), it renews itself every six hours only when the rotation returns to page 1 and keeps the last data, so the «waiting» screen never shows again. The «Console» button no longer appears by itself: Chromium sends a fake mouse move when the page changes under a still cursor, and only a real move counts now. The logo is no longer fetched again on every reading.
- **Everything on the screen is live.** Readings every 2 s; processes, visits and activity every 5 s. Visits are followed from the Nginx logs line by line (only what is new is read, log rotation included) instead of re-reading the whole day every five minutes, and the page shows what happened in the last five minutes next to the 24-hour total.
- **Processes instead of containers.** The Details page shows how many processes there are, running, waiting and zombie, threads, TCP connections, open files and the ones working the most; the Machine card adds boot date, system users and processes started since boot; the Overview shows the total.
- **Sites inside `public_html/` (or `www/`, `htdocs/`…) are recognised.** A repository whose site is in a subfolder is offered as PHP or static first, no longer only as ASP.NET. Blocking rules in `.htaccess` (which Nginx does not read) are translated to Nginx, so folders such as `app/` stay closed.
- **Ready for heavy traffic.** Nginx keeps connections open to every app (keepalive upstreams), 16 384 connections per worker, open-file cache and tuned buffers; PHP-FPM goes from 5 to up to 128 workers by available memory, with curl, mbstring and opcache installed; app services get 65 536 open files.
- **Project previews appear at once.** The list of sites draws each screenshot immediately from the browser cache (the address carries the capture date and is cached for a year) and a new capture replaces the old one only after it has loaded; cards no longer go empty every time the page redraws.
- **New X Delta Core mark.** The gold X, with no box around it, is the first letter of the name written out in full («X DELTA CORE»), in the panel, the sign-in page and the monitor. The favicon is the X alone, no longer a square, for the default XDC Control brand too.

</details>

<a name="v0-8-13"></a>

## 0.8.13 · 2026-12-04

<img src="docs/assets/v1/cl-0.8.13-en.svg" width="100%" alt="0.8.13 · 2026-12-04 — Hide APIs behind the site, Hostinger-style hosting tools, X Delta Core brand and a sturdier monitor"/>

<details>
<summary>Read the 10 changes in 0.8.13</summary>

- **Internal-only projects and path routes.** A project can run with no domain at all («Internal only») and be reached through a path of another site (`/api` → your API). The API never gets a public address of its own.
- **Sites like Hostinger:** live screenshots on every card (internal projects too, taken through their internal port), per-site analytics, an environment editor with `.env` import/export and page size on every table (10, 25, 50, 100 or all), with «Page X of Y» navigation.
- **Database hub:** link a database to a project, import phpMyAdmin dumps, and new empty MariaDB databases now show up in the list.
- **X Delta Core brand** next to XDC Control and TechLab: logos, gold and platinum palette and its own look on the monitor screen (warm graphite, gold hairlines, small-caps titles).
- **Monitor screen:** labels are no longer cut to one letter (the value shrinks instead) and the rows use the height better.
- **Fixed: site screenshots failed with code 133** (the Chromium crash reporter had nowhere to write). Errors now show one useful sentence.
- **Fixed: duplicate `root` in Nginx** for full-stack apps with a static frontend, which made Nginx refuse the site.
- **Fixed: .NET builds on Debian** stop with «Couldn't find a valid ICU package»: the panel installs ICU first. An ASP.NET project that builds the frontend is detected as the site, not as an API under `/api`.
- **Sites page:** only real apps appear under «Apps outside the panel (systemd)»; system services stay in Services.
- **Server readiness wizard, external heartbeat, monthly restore test and local DNS resolver**, plus hardened Nginx defaults (`server_tokens off`, hidden dotfiles, default vhost answering 444).

</details>

<a name="v0-8-10"></a>

## 0.8.10 · 2026-12-04

<img src="docs/assets/v1/cl-0.8.10-en.svg" width="100%" alt="0.8.10 · 2026-12-04 — Monitor with three pages and built-in visits, safer behind a proxy, good-practice advice and lighter polling"/>

<details>
<summary>Read the 11 changes in 0.8.10</summary>

- **Monitor screen: three pages by default, visits without extra setup.** Page 3 (visits, sensors, storage) no longer needs `XDC_SCREEN_TRAFFIC`: the panel reads the Nginx access logs of your sites (`xdc-*.access.log` and `access.log`) and shows visitors, page views and requests of the last 24 hours, the most visited sites and the Fail2ban and firewall blocks. With `XDC_SCREEN_TRAFFIC` set, that file still wins. Screens saved with pages 1 and 2 get page 3 automatically; a choice made from now on in *Settings → Server screen* is kept as it is.
- **«SSH tunnel only» also holds behind a local proxy.** A request that reaches the panel from this machine with forwarding headers (`X-Real-IP`, `X-Forwarded-For`, `CF-Connecting-IP`) came through a local proxy, not through the SSH tunnel, and is now treated as coming from the network. If you put Nginx or Caddy in front of the panel on purpose, keep `XDC_ORIGIN` set to the public address (as the example file says) or choose *Direct access* in *Settings → Security*; both keep working, sign-in is always required.
- **Sign-in attempt limit per real visitor:** behind a local proxy every visitor shared the same limit, so ten wrong passwords from anyone locked everybody out for 15 minutes. The limit now uses the real address, and when the table fills up only expired entries are forgotten.
- **Session cookie marked `Secure` whenever the request arrived over HTTPS** (directly or through a proxy on this machine), even without `XDC_SECURE_COOKIE=1`. Plain `http://127.0.0.1` through the SSH tunnel works as before.
- **Fixed: «Opens on this computer» always said no.** The panel's own security policy blocked the test. The page may now test the addresses of your projects (and nothing else); an address created after the page loaded asks for a reload instead of showing a false «does not open».
- **Good-practice advice in the notification centre:** administrators without two-step verification, alerts with no channel turned on, and sites without an uptime monitor. Advice is informative: it does not light the counter, is not sent by email or Telegram and does not show on the monitor.
- **Notification centre grouped by severity:** problems, warnings, updates and advice, each under its own heading.
- **Lighter polling:** the operations list (asked every 5 seconds) answers «not modified» when nothing changed, instead of sending the full logs of the last 100 operations each time.
- **Overview: ping on the Network card, an Internet chart and a visits chart.** The *Network* card now shows the measured ping, coloured by the connection grade. The internet measurements left the top of the page and became a latency chart further down (with download, upload, jitter, loss and link under it), next to a new **Website visits** chart: page views and requests of the last 24 hours across every site, with visitors and the most visited site.
- **Fixed: site statistics missed the visits made through a subdomain.** A project reached through a linked subdomain (for example over the Cloudflare Tunnel) writes to its own access log, which *Analytics* did not read: the site showed almost no visits. Analytics, the Overview and the monitor now add up the site's log and the logs of its subdomains.
- **Tabs never hide pages any more.** With a narrow window the sub-pages of *Server* (and of any other tabbed page) slid out of view with no scrollbar to reach them; tabs now wrap onto the next line, so every page is always visible.

</details>

<a name="v0-8-9"></a>

## 0.8.9 · 2026-12-03

<img src="docs/assets/v1/cl-0.8.9-en.svg" width="100%" alt="0.8.9 · 2026-12-03 — Monitor restart loop fixed, real internet quality and a redesigned monitor screen"/>

<details>
<summary>Read the 13 changes in 0.8.9</summary>

- **Monitor screen: restart loop fixed.** The screen service ran with `set -euo pipefail` and its memory watchdog read `/proc/*/smaps_rollup` of every process; reading other users' files fails, so at the first check (90 s after start) the whole service exited and systemd restarted it, over and over. That is what made the monitor fall back to the console. The watchdog now only reads its own processes and can never stop the screen.
- **The settings page tells the truth about it:** *Server screen* now shows when the service keeps restarting (restart count and time since the last start) instead of just «Running».
- **Real internet quality, in the dashboard and on the monitor.** The panel now measures what the server really gets from the internet: **download and upload speed** (Cloudflare's speed endpoint, every 6 hours or on demand with *Test now*), **latency, jitter and packet loss** every minute, and the **physical link** (cable speed, or Wi-Fi signal and rate). From these it gives a grade (excellent to poor, with the reasons) and estimates **how many visitors per minute the server can serve** from its upload line. It shows on the Overview, in *Server → Network* (history of latency and tests, and the response time of your sites) and on both monitor pages. Measurements stay off with `XDC_NO_PUBLIC_LOOKUP=1`; each speed test moves about 40 MB.
- **Redesigned monitor screen.** Page 1 now has an *Internet* card (latency, speed, grade) next to CPU, memory, disk and live network, plus an *Internet quality* panel with download, upload, latency, loss, link and capacity. Page 2 is no longer empty: CPU and memory history, network traffic, latency and speed-test charts, disks with I/O, containers, sites with response times, certificates, sessions, activity and a *Machine* card (system, kernel, processor, temperature, uptime). Verified without scrolling from 1024×768 to 4K and in portrait.
- **Fixed: the Appearance page froze the dashboard** when the brand name still contained «XDC» (for example «XDC SERVER»): each text replacement produced «XDC» again and the observer repeated it forever. Names containing «XDC» are no longer substituted.
- **Monitor page 3 is optional, never the default:** the screen has two pages unless you set `XDC_SCREEN_TRAFFIC` and tick the third page in Settings (the option is hidden otherwise).
- **Brand you can set yourself (Settings → Appearance and brand).** Name, **subtitle (can be empty)**, your own logo, and a one-click **TechLab brand** that applies the TechLab icon, the full TechLab logo (white on dark themes, black on the light theme), name and no subtitle. The brand shows on the sidebar, sign-in screen, tour, page title, favicon, alerts, the 2FA authenticator name and the monitor screen, and replaces «XDC Control» in the panel texts. Only the footer keeps «© 2026 X DELTA CORE».
- **The monitor never shows the console:** the text-console login is masked while the graphical screen is on (the login manager used to start it when switching virtual terminals, which stopped the screen), the terminal goes black between restarts, and the *Console* button is the only way in.
- Examples in the panel now use `exemplo.pt` instead of the author's own domain.
- **Cloudflare Access sign-in and Cloudflare Tunnel awareness** (from the TechLab adaptation): with `XDC_CF_ACCESS_*` the panel trusts the login Cloudflare Access already did (RS256 token verified against the team's keys, issuer, application and expiry) and opens the mapped user's session; with `XDC_TRUSTED_PROXY=cloudflare` it uses the visitor's real address behind a tunnel on the same machine; `XDC_ORIGIN` accepts several origins.
- **Monitor screen for servers that already existed:** grouped services (`XDC_SCREEN_SERVICES`), disk names, backups made outside the panel, a site limit with parallel checks, CPU and **Sensors** side by side on page 1 (every sensor with readable names, fans with rpm), and an optional **page 3** with visits, security events and storage (only with `XDC_SCREEN_TRAFFIC`, so normal installs keep two pages).
- **Brazilian Portuguese:** «consola» is now «terminal», pronouns before the verb, gerunds («Carregando»), «criptografado», «ventilador».
- Text on the settings page updated (the screen reacts to mouse or keyboard only to show the *Console* button).

</details>

<a name="v0-8-8"></a>

## 0.8.8 · 2026-12-03

<img src="docs/assets/v1/cl-0.8.8-en.svg" width="100%" alt="0.8.8 · 2026-12-03 — A monitor screen that never glitches, and honest reachability checks"/>

<details>
<summary>Read the 8 changes in 0.8.8</summary>

- **The monitor no longer falls back to the console.** The browser now runs in a loop inside the `cage` compositor, so restarting the browser leaves a black background instead of the text console, and the screen unit restarts in 2 s instead of 5 s. The memory watchdog (which restarted the browser about every 100 s with the old 700 MB limit) is now 1200 MB (`XDC_KIOSK_MAX_MB`, `0` turns it off) and only acts after two consecutive readings over the limit.
- **No mouse pointer and no translate bubble.** A transparent cursor theme hides the compositor's pointer, the page hides its own cursor, and Chromium's translation and language-detection features are off (the page is marked `translate="no"`).
- **«Console» button for a local keyboard.** Moving the mouse or pressing a key shows a pointer and a *Console* button for 5 seconds; pressing it twice opens the text console on the monitor, which returns to the status screen by itself after 15 minutes (`XDC_CONSOLE_MINUTES`) or with `sudo xdc-screen return`. Without touching it, the screen never leaves the interface.
- **Project page shows the real address:** a linked subdomain is now also the address at the top of the project page, not only on the list.
- **Reachability from your own computer:** *How to access* tests each address from the browser you are using and explains when the server is fine but your network's DNS cache still has the old nameservers (up to 48 h after moving a domain to Cloudflare).
- **Domain checks are more robust:** the server's own DNS is tested separately, a public resolver that does not answer no longer counts as «not propagated», and HTTP checks follow Cloudflare's HTTPS redirect.
- **Hosting is automatic for connected zones:** a project whose domain is typed by hand but belongs to a connected zone also gets its DNS handled.
- **Clearer domain card:** a tunnel zone no longer shows the leftover «each subdomain gets an A record» warning.

</details>

<a name="v0-8-7"></a>

## 0.8.7 · 2026-12-03

<img src="docs/assets/v1/cl-0.8.7-en.svg" width="100%" alt="0.8.7 · 2026-12-03 — A linked subdomain becomes the project's address, and fewer false alarms"/>

<details>
<summary>Read the 6 changes in 0.8.7</summary>

- **Subdomain as the project address:** a subdomain created for a project now shows on the project card, at the top of the project and under *How to access*, instead of the IP and port. A new **Use as main address** button turns IP access off (the Nginx site, statistics and cache purge follow the subdomain). The *Create subdomain* wizard offers it too.
- **Firewall:** ports opened by `cloudflared` (outbound tunnel) and by `tailscaled` (private network) are no longer counted as public or recommended for opening.
- **Alerts:** a failed operation stops alerting once the same operation has run successfully afterwards, or its domain was removed.
- **Firewall:** an interface rule such as `Anywhere on tailscale0` is no longer reported as «allows all incoming traffic».
- **Cloudflare Access** shows **To enable** when the account never turned on Zero Trust, instead of a missing token permission.
- **Clearer protection checks:** a failing check now says what is missing (HTTPS, TLS, DNSSEC, probe blocking, development mode), and a domain no longer asks to enable a tunnel that is already running.

</details>

<a name="v0-8-6"></a>

## 0.8.6 · 2026-12-03

<img src="docs/assets/v1/cl-0.8.6-en.svg" width="100%" alt="0.8.6 · 2026-12-03 — Cloudflare managed from the panel, a .env and a database for every project, and projects that talk to each other"/>

<details>
<summary>Read the 21 changes in 0.8.6</summary>

**Cloudflare management** (Domains and SSL → **Manage on Cloudflare**)
- **Overview:** protection score with one-click fixes and profiles (recommended, everyday, under attack, developing).
- **Security:** HTTPS, TLS and performance settings, explained and marked against the recommended value.
- **Protection:** WAF rules (block probes, protect an area, allow only some countries, advanced), rate limit, IP, country and ASN blocks, and security events with one-click IP blocking.
- **Cache:** purge everything or single URLs, automatic purge after every deploy, cache rules.
- **DNS:** create, edit and delete records; private addresses behind the proxy are refused and the tunnel record is protected.
- **Certificates:** edge certificates, DNSSEC (with the DS record to copy) and HSTS.
- **Statistics:** 24 hours, 7 or 30 days, with countries, response codes and content types.
- **Domain:** zone status, name servers, tunnel health, registration expiry and URL scan.
- **Email login:** Cloudflare Access on private addresses.
- **Token:** **Create token** opens Cloudflare with most permissions pre-selected; the Token tab shows what is missing and what you can safely untick.

**Projects talking to each other**
- **Environment → Link to another project** writes the internal or public address of another project into `.env`.
- **Test links** requests, from the server, every address in `.env` and signs in to every linked database, without showing values.

**Server → Maintenance → Check ASP.NET** installs the SDK if needed, publishes a trial app, runs it and requests it.

> **After updating:** a frontend with its own Node server (a `start` script that runs `node`) published earlier as a static site can be switched in the project: **Settings → Edit → Type → Node.js**, then **Deploy**.

**Environment variables (.env) on every project**
- Add or change one variable, paste or upload a `.env`, generate a secret on the server, delete, or replace the whole set, for sites and APIs, **also before the first deploy** and in the creation wizard.
- The file stays on the server (`shared/.env`, mode 600, owned by the project's isolated user). The panel only ever sends the names back to the browser.
- Frontend builds receive only the public prefixes (`VITE_`, `REACT_APP_`, `NEXT_PUBLIC_`, `NUXT_PUBLIC_`, `PUBLIC_`).

**A database for each project**
- **Create database** installs MariaDB or PostgreSQL if missing, creates the database with an account that only reaches it, and writes `DB_*`, `DATABASE_URL` and `ConnectionStrings__Default` into the project's `.env`. A prefix such as `TIM_` links a second database.
- **Import** a `.sql` or `.sql.gz` (for example a phpMyAdmin export) or a SQL file from the repository. Lines that switch database are ignored and the import runs with the project's limited account.

**Apps and runtimes**
- Frontends with their own Node server are detected as Node.js; existing projects can switch between static and Node.js.
- **ASP.NET on Debian:** when the distribution has no .NET SDK package, the official Microsoft SDK is installed with its SHA-512 verified.

**Cloudflare Tunnel**
- Applications see the visitor's real IP address, and `www` reaches the main site.
- **Records outside the tunnel:** move a name that still points elsewhere (such as `api`) to this server once its project is deployed here, and put the previous record back at any time.

</details>

<a name="v0-8-5"></a>

## 0.8.5 · 2026-12-03

<img src="docs/assets/v1/cl-0.8.5-en.svg" width="100%" alt="0.8.5 · 2026-12-03 — Access from anywhere: Cloudflare Tunnel, temporary public links and «How to access» on each project"/>

<details>
<summary>Read the 8 changes in 0.8.5</summary>

> **Servers without a public IP:** open **Domains and SSL**, update the Cloudflare token with **Account · Cloudflare Tunnel · Edit** and press **Turn on tunnel**.

**Access from anywhere**
- **Cloudflare Tunnel:** the panel installs `cloudflared`, creates the tunnel, the proxied CNAME records and the rules, rewrites the Nginx hosts without HTTPS redirect loops, and fixes subdomains that had failed. The main domain is only changed when you ask; email records are never touched, and turning the tunnel off restores what was replaced.
- **Temporary public link** for any deployed project (`trycloudflare.com`), with no account or domain.
- **“How to access” on each project:** public, local network, Tailscale, domain and temporary link addresses, each with who can open it.
- Tailscale and CGNAT addresses (`100.64.0.0/10`) are no longer treated as public: the panel stops creating DNS records that Cloudflare refuses, and finds the public IPv4 behind a router.

**Fixes**
- Static sites published before 0.8.4 get single-page routing applied automatically after the update.
- A subdomain whose creation fails now shows “Failed” instead of staying “Configuring”.
- Texts that still appeared in Portuguese with the panel in English are now translated.

**Documentation**
- English is now the default for the README, contributing guide, changelog and CLA; translations live in `docs/`, with new Brazilian Portuguese, Spanish, French and German guides and new screenshots.

</details>

<a name="v0-8-4"></a>

## 0.8.4 · 2026-12-03

<img src="docs/assets/v1/cl-0.8.4-en.svg" width="100%" alt="0.8.4 · 2026-12-03 — Firewall ports that really open, smarter stack detection and sturdier deploys"/>

<details>
<summary>Read the 8 changes in 0.8.4</summary>

> **After updating, redeploy static sites with internal routes (React, Vue, Angular…)** so that Nginx starts returning `index.html` for those addresses.

**App creation and firewall ports**
- **Opening ports works:** the panel was sending the port without its number. It now opens the project's port (or 80 and 443 for a domain), confirms it is open, warns on the project page when it is blocked and removes the rules it opened when access changes or the project is removed.
- **Stack detection:** repositories with only a Dockerfile (the panel creates the Compose file), Next.js static export, Vite output folder, projects inside a subfolder, Python backends in subfolders and the Python start command read from the code.
- **Deploys:** internal routes of single-page apps, build folder found automatically, Node without a «start» script, the Node version the project asks for (installed side by side, without changing the others), Python dependencies from `requirements.txt` or `pyproject.toml`, the PHP socket that exists on the server and a response check at the end.
- A project's Nginx configuration is now updated on later deploys.

**Panel**
- The overview no longer has process lists; they are on each metric's detail page (CPU, memory, disk, network).
- «Install Docker» button when Docker is missing.
- Without a linked GitHub account, updates are checked every 5 minutes (30 s exhausted the API limit); with an account they stay at 30 s.
- Sensors with no reading (-127 °C) are hidden and apt percentages no longer fill the logs.

</details>

<a name="v0-8-3"></a>

## 0.8.3 · 2026-12-03

<img src="docs/assets/v1/cl-0.8.3-en.svg" width="100%" alt="0.8.3 · 2026-12-03 — Fast updates and a lighter monitor screen"/>

<details>
<summary>Read the 5 changes in 0.8.3</summary>

- **Updates detected in seconds:** the panel asks GitHub every 30 s (with ETag, «nothing new» replies cost no quota) instead of every 5 minutes.
- **Restart in 1 second (was up to 45 s):** the live stream held the restart up to systemd's limit; it now closes when asked to stop. An open panel reloads itself when it sees the new version and reconnects every second.
- The screen's data service restarts with the panel and the monitor page reloads by itself; installing the graphical screen no longer blanks the monitor while Chromium installs (the old screen stays until the new one is ready).
- **Monitor screen in at most two pages:** the first with everything that matters at a glance (CPU, memory, disk, network, sites, services, what weighs the most, backups, warnings, security and system) and the second with detail (cores, disks, network, containers, apps, certificates, sessions, activity). Alternates every 10 s.
- **Less memory:** the monitor's Chromium runs with the GPU and network in the main process and in low-memory mode; a watchdog measures real memory (PSS) and restarts the browser above 700 MB; the page reloads hourly. Without a graphics card the screen goes «lite» (no blur).

</details>

<a name="v0-8-2"></a>

## 0.8.2 · 2026-12-03

<img src="docs/assets/v1/cl-0.8.2-en.svg" width="100%" alt="0.8.2 · 2026-12-03 — Monitor screen: always shows up"/>

<details>
<summary>Read the 4 changes in 0.8.2</summary>

- **Why the monitor did not show the new screen:** a panel update only changes `/opt/xdc-panel`; the `/usr/local/bin/xdc-screen` script, the screen services and the packages (cage, Chromium) belong to the system and stayed on the old version, so the monitor kept the text console.
- The panel now fixes it by itself: on start-up after an update, if the screen was left behind, it updates the script and installs the graphical screen in the background (once per version). Anyone who chose `xdc-screen enable text` keeps text.
- **Settings → Server screen** shows the monitor mode, the connected monitor and the components, with an «Install or repair the graphical screen» button (no sudo needed on the server).
- The install now includes fonts and the Mesa graphics drivers Chromium needs to draw, and installs fewer packages (no «recommends»).

</details>

<a name="v0-8-1"></a>

## 0.8.1 · 2026-12-02

<img src="docs/assets/v1/cl-0.8.1-en.svg" width="100%" alt="0.8.1 · 2026-12-02 — A graphical, complete monitor screen, rebuilt backups and a faster panel"/>

<details>
<summary>Read the 20 changes in 0.8.1</summary>

> **After updating, run the install command again:** it installs Chromium and `cage`, updates the monitor-screen services and the watchdog that restarts the browser.

**Monitor screen, now graphical and complete**
- The monitor plugged into the server shows a full-screen graphical page in the same look as the panel, with **the logo and name** you set in it. It runs in a kiosk-mode Chromium; without Chromium it falls back to the previous text console.
- **4 views that rotate by themselves** (no keyboard or mouse): overview, apps & containers, security (fail2ban, SSH sessions, external connections, certificates, open ports) and system (per-core CPU, network, disk, clock, inodes, maintenance).
- **No scroll bars in any format:** long lists turn page by page and the layout adapts to 4:3, 16:9, ultra-wide and portrait screens, from 1024×768 to 4K.
- A red banner on every view when something fails (site down, expiring certificate, nearly full disk, critical temperature, no internet).
- Screen protection: the picture shifts to avoid marking OLED/plasma, dims at night, safe margin for TVs and partly hidden IPs.
- Robustness: each reading runs on its own thread (an unresponsive site no longer delays the rest), outdated blocks are dimmed, the page reloads itself when the panel is updated and a watchdog restarts the browser if it stops responding.
- **Settings → Server screen:** theme, language, views, timings, margin, night dimming and a live preview.
- **Same identity as the panel** (Liquid Glass): glass header, calm-material cards, ambient background, capsules and the same colour themes.
- **Fits the monitor by itself:** `sudo xdc-screen fit` reads the monitor's mode, restarts the screen so it fills it and runs on its own (udev rule) when you plug in or swap a monitor.
- Light browser to stay within 1 GB: a single page process, no extensions or disk cache and memory limits on the services.
- Fixed: a custom logo never reached the monitor screen.

**Backups, rebuilt**
- **Several automatic tasks**, each with its own schedule (every X hours, daily, weekly or monthly), what to copy and where to: for example databases every day and sites once a week. Ready-made templates and manual run of each task.
- **Two or more destinations at the same time** (disk and cloud) with parallel upload: the disk no longer waits for the cloud. Destinations by category: Local, Remote server and Cloud.
- **Much faster:** `restic` runs outside the panel's memory limit (which was throttling it), the slow clean-up becomes weekly, database dumps run in parallel and there are more efficient upload options.
- **Fewer errors:** the destination folder is created and tested before copying (write, free space, mounted disk), network failures are retried and errors come explained. Progress in the log while uploading and an integrity check per destination.
- Anyone coming from the previous version keeps a «Full backup» task with the same history.

**Panel performance**
- **What weighs the most:** the Overview and the CPU, Memory, Disk and Network pages list the applications using each resource the most (summing processes with the same name), system services, containers and who has the most connections.
- The Overview draws right away with the metrics; alerts, services and apps fill in next. Start-up requests leave in parallel with the session check.
- Slow reads (services, alerts, firewall, fail2ban, updates) serve the last value and refresh in the background, and a warm-up keeps them ready: the Network page no longer takes several seconds.
- Per-process CPU is now measured for every process, not only the 50 with the most memory.

</details>

<a name="v0-8-0"></a>

## 0.8.0 · 2026-12-02

<img src="docs/assets/v1/cl-0.8.0-en.svg" width="100%" alt="0.8.0 · 2026-12-02 — Sites and apps redesigned, encrypted backups to the cloud, a status screen on the server's monitor and English by default"/>

<details>
<summary>Read the 26 changes in 0.8.0</summary>

> **After updating, run the install command again:** it installs restic and rclone, enables the monitor screen and applies the new service limits, which the panel update does not change.

**Sites and apps, redesigned**
- New cards: name, address, status, repository, published version and update notice; your projects come first, then what was already on the server.
- Each app page was rebuilt, with a header, summary, traffic, checks, project activity and shortcuts. Apps detected in Docker now have their own page with containers, ports, domains and folders.
- Recent activity on the Overview is now a list, with no scrollbars.
- Fixed the notice bubbles in the settings menu and the custom colour window, which now opens next to its card.

**Backups, rebuilt**
- Automatic (daily, weekly or every few hours) or on demand, to several destinations at once: another disk, another server over SFTP, Google Drive, Dropbox, OneDrive, S3 and compatibles, Backblaze B2 or any rclone service.
- Sign in to Google, Dropbox, OneDrive or Box from the panel and pick the folder; MEGA with email and password. Disk picker with safe mounting (never formats).
- Only changes are sent, compressed and encrypted (restic). Covers databases, volumes, sites, panel data and the folders you choose; automatic retention, a connection test per destination and restore of files or databases.
- The backup key can be exported and imported. `/home` and `/root` are left out: the panel service has no access to them.

**Status screen on the server's own monitor**
- With a monitor plugged in, the server shows a fixed screen with CPU, memory, disk and network graphs, sites and monitors online or offline, warnings and backup status. It appears full screen on every boot (tty1; tty11 with a desktop), with system health, disks and processes, and large text on large monitors. Fixes services not showing. `sudo xdc-screen enable|disable|status`.

**Domains, proxies and firewall**
- Domains from Nginx, Nginx Proxy Manager, Traefik, Apache, Caddy and Cloudflare Tunnel show their target, folder, certificate and DNS state.
- “Route a domain” to a container, port, folder or another address, through Nginx or Nginx Proxy Manager.
- The firewall shows who can reach each service and changes it in one click; saved rules stay visible while UFW is off.

**Fitting your server**
- Compatibility panel in *Server → Hardware*, with guidance for the 2018 Mac mini and other T2 Macs.
- New tuning item that stops the server from sleeping (the installer applies it on computers without a battery); installs sensor and disk tools on physical machines.
- To check DNS behind a router, the panel asks `1.1.1.1` for the public IP (turn off with `XDC_NO_PUBLIC_LOOKUP=1`).

**Speed and settings**
- Instant sidebar, cached pages, compressed responses, lighter charts and a “Light” effects mode.
- Settings reorganised into groups, with search.

**Languages**
- English is now the default and covers the whole panel; the installer asks for the language. Spanish, French and German fall back to English where needed.
- Much better Brazilian Portuguese: «você» forms, vocabulary and gerunds.
- Language and country selectors with flags.

**Interface**
- The expanding sidebar now pushes the content instead of covering it, and labels are revealed without moving.
- Redesigned sign-in and account creation; new GitHub device-code page where the code never wraps.
- Custom colour with a dark, light or automatic theme choice.
- Polished charts, dialogs and tabs; fixes on phones and tablets.

**Fixes**
- Tables with very large cells now open and export to CSV.
- Network totals ignore virtual interfaces, more accurate firewall and exposure advice, and notifications for missing backups.

</details>

<a name="v0-7-0"></a>

## 0.7.0 · 2026-12-02

<img src="docs/assets/v1/cl-0.7.0-en.svg" width="100%" alt="0.7.0 · 2026-12-02 — New design, following Apple's guidelines"/>

<details>
<summary>Read the 12 changes in 0.7.0</summary>

- Liquid glass only on navigation (sidebar, toolbar, dialogs, menus and notices); content uses standard materials, with concentric corners, capsule buttons and system fonts. Honours reduced transparency, reduced motion and increased contrast.
- The sidebar collapses to icons and expands over the content on hover or keyboard focus; a button keeps it open. In the light theme it is now light.

**A page for every database**
- Each database has its own page: tables, data (search, sorting, paging), structure, indexes and relations, SQL console with CSV export, connections and users.
- Create, edit and delete rows; design tables and add columns, with a SQL preview. Dropping a table backs it up first.
- Works with PostgreSQL and MariaDB installed on the host **or running in Docker**, including backups and users.

**Docker applications linked to Git**
- A Compose application that already existed on the server can be linked to a repository: the panel builds the image, recreates only that service, confirms it stays up and restores the previous version if it does not. Releases are kept for rollback and deploys can be automatic.
- Unlinking removes nothing from the server.

**Language and selects**
- New language: **Brazilian Portuguese**, picked automatically in `pt-BR` browsers. Vocabulary, form of address, dates and numbers are adapted; table, file and container names are left alone.
- New selection lists across the panel, with a check on the chosen item, groups, search on long lists and keyboard support; phones keep the system picker. Redesigned checkboxes and radios.

**Cleanup**
- *Maintenance → Server cleanup* shows how much each item frees and lists what will be deleted; old versions of tagged images are now removed too (only untagged ones were before), with a choice of how many to keep.

**Fixes seen on a real server**
- The same disk no longer shows twice (the service's private `/var/tmp`), the chassis type loses its odd symbol, the inventory no longer repeats a word, a single connection is singular, and the Overview and *Sites and applications* count applications the same way.

**Brand**
- “X DELTA CORE” on the sign-in screen, sidebar and footer links to [xdeltacore.com](https://xdeltacore.com).

</details>

<a name="v0-6-0"></a>

## 0.6.0 · 2026-12-02

<img src="docs/assets/v1/cl-0.6.0-en.svg" width="100%" alt="0.6.0 · 2026-12-02 — Adapts to a server that is already running"/>

<details>
<summary>Read the 11 changes in 0.6.0</summary>

- Detects, read-only, what already runs on the server: Docker applications (Compose projects and containers), systemd services written by the administrator, Nginx proxies (on the host or inside Docker, including Nginx Proxy Manager) and Traefik labels.
- *Sites and applications* shows them with state, technology, domains and actions. *Domains and SSL* gains an **On this server** tab and lists certificates managed by other proxies.
- The panel no longer installs Nginx on top of a proxy holding ports 80/443, nor replaces software installed some other way (for example `docker-ce`).

**Full applications**
- New project type: frontend (React, Vite…) plus backend (ASP.NET, Node.js or Python) on the same address. The wizard analyses the whole repository, checks the startup files and creates one service per component.
- The health check waits for startup, accepts APIs without a home page and shows the service log on failure. Variables such as `ConnectionStrings__Default` are now accepted.

**Delete and clean up**
- Delete sites (with or without files), applications, containers, images, volumes, networks and stacks, always with confirmation. Old image cleanup that keeps recent versions.
- Remove packages installed by the panel (configuration and data are kept).

**Catalogs and operations**
- *Containers → Catalog*: 16 ready-to-install applications, with passwords generated on the server and published on `127.0.0.1` by default.
- Each installation card shows progress with a live log; clicking again no longer repeats it.

**Fixes**
- Long command output is no longer truncated (services such as Docker were missing from the list).
- Node projects without `package-lock.json` can now be built.

</details>

<a name="v0-5-0"></a>

## 0.5.0 · 2026-12-01

<img src="docs/assets/v1/cl-0.5.0-en.svg" width="100%" alt="0.5.0 · 2026-12-01 — Five languages, a guided tour through every sub-page, and an audit of all 38 pages"/>

<details>
<summary>Read the 8 changes in 0.5.0</summary>

**Languages**
- The interface is now available in **Portuguese, English, Spanish, French and German** (*Settings → General*). Translation happens in the browser from a small table (`web/i18n.js`): no extra requests, no libraries and no load on the server. Text not yet translated stays in Portuguese.

**Guided tour**
- The tour now appears **above everything**, including inside dialogs (it used to be clipped and misformatted).
- Each page's tour now walks through **all of its sub-pages**: Server (CPU, memory, storage, network, processes, system, tuning, maintenance, tasks, access, uptime), Network and firewall, Containers, Services and Settings.

**Interface**
- *Maintenance*: the restart-server card was redesigned (it used to render misformatted) and explains what happens.
- Tour cards use the same glass material as the rest of the panel.
- The new-version notice uses glass and lays out properly on phones (the title used to break one word per line).
- Audit of all 38 pages and sub-pages in dark, light, 1280 px and 390 px: no overflow, no console errors and touch targets of 24 px or more.

**Documentation**
- `README`, `CONTRIBUTING` and `CHANGELOG` in Portuguese and English, with a language switch at the top of each, written for people visiting the repository.

</details>

<a name="v0-4-0"></a>

## 0.4.0 · 2026-12-01

<img src="docs/assets/v1/cl-0.4.0-en.svg" width="100%" alt="0.4.0 · 2026-12-01 — Own licence and signatures, contributions with a CLA, a glass design and a one-command installer"/>

<details>
<summary>Read the 16 changes in 0.4.0</summary>

**Licence, authorship and contributions**
- Own licence, the [XDC Source-Available License 1.0](LICENSE): free to use (also in companies), no modifying, reselling, redistributing or offering as a service. [NOTICE](NOTICE) with the trademarks.
- `XDC-SIG` signature in every code file; the panel checks them at startup and does not start if they are missing. `scripts/sign.py` signs new files and `--check` verifies.
- Contribution agreement ([CLA](CLA.md)) with a GitHub bot, [CONTRIBUTING](CONTRIBUTING.md), `CODEOWNERS` and automatic tests on every pull request.

**Interface**
- “Glass” design: ambient-light background, translucent cards, bars, dialogs and menus, capsule tabs, raised buttons and smooth page entry. Respects “reduce transparency” and “reduce motion”.
- Setup and login screens redesigned: logo at the top with “X DELTA CORE” beside it, card in the centre, no scrolling on laptop or phone.
- Audit of every page (dark, light, 1024 px and phone): button and text contrast, 24 px touch targets, network-interface cards no longer overflow, top breadcrumb with the tab name and ellipsis, brand editor on phone.
- Footer and *Settings → Updates* show the version (`v0.4.0`) as well as the commit.

**Backups and audit**
- Encrypted, restorable panel backups (*snapshots*) and an automatic copy before every update.
- *Export all (CSV)* in the audit log: full record (up to 100,000 rows), admins only, protected against spreadsheet formulas.

**Installer and updates**
- A single public command, no token: `curl -fsSL …/install.sh | sudo bash`. At the end it shows “TUDO PRONTO — DASHBOARD ATIVO” with the port-forwarding command filled in, the address to open and the setup key.
- `--uninstall` removes the panel; `--uninstall --purge` also removes data, published sites and APIs, `xdc-*` and `xdcadmin` accounts, and cron, sudo, SSH, Fail2ban and kernel rules. It can be repeated without error and works via `curl | bash`.
- Updates refuse versions without the author's signatures before touching any file, and also carry `LICENSE`, `NOTICE`, `CLA.md`, `CONTRIBUTING.md` and `CHANGELOG.md`.
- Update extraction uses Python's safe filter (Python 3.14 compatible).

**Fixes**
- The *Maintenance* page no longer fails on large disks (`du` was slow and the page returned an error).
- Environment file without same-line comments (systemd treated them as part of the value and the panel did not start).
- Installer fixed for `curl | bash` and for servers without the panel installed.

</details>

<a name="v0-3-0"></a>

## 0.3.0 · 2026-12-01

<img src="docs/assets/v1/cl-0.3.0-en.svg" width="100%" alt="0.3.0 · 2026-12-01 — A real terminal and file browser in the browser, maintenance, scheduled tasks, SSH access and uptime"/>

<details>
<summary>Read the 12 changes in 0.3.0</summary>

**Console and administration**
- Browser **Console**: a real terminal (colours, `vim`, `htop`) with right-click copy and paste, and an SFTP-style file browser. Admins only, password required, audited, closes after 20 minutes without keystrokes.
- **Maintenance:** space per folder and safe cleanup of caches, logs and Docker images.
- **Scheduled tasks** (cron) with plain-language schedules and a log of every run.
- **SSH access:** key-only users and turning off password login with anti-lockout safeguards.
- **Uptime:** site and port monitor with email or Telegram alerts.

**Security and guides**
- The panel only opens through an SSH tunnel by default (direct access optional, with password).
- Dedicated Linux console account (`xdcadmin`), no password and no SSH login.
- Automatic installation of Node.js, Nginx, PHP and Docker according to the project type.
- Performance and security tuning with profiles, editable values and the recommended value next to the current one; firewall with a **recommended setup** and an A–D grade.
- Operation errors explained with the real cause and what to do.
- Complete **guided tour** of the panel and a “?” button in dialogs.
- GitHub repository picked from a list; one-command install with a setup key.

**Fixes:** services without `MainPID`, loopback addresses classified as local, permission and path regressions on Linux, test-VM script resumes existing VMs.

</details>

<a name="v0-2-0"></a>

## 0.2.0 · 2026-11-30

<img src="docs/assets/v1/cl-0.2.0-en.svg" width="100%" alt="0.2.0 · 2026-11-30 — Users, roles and 2FA, encrypted secrets, GitHub sign-in, databases, containers and the firewall"/>

<details>
<summary>Read the 8 changes in 0.2.0</summary>

- **Users and roles** (admin, operator, read-only) and code-based **2FA**.
- Secrets encrypted at rest (tokens, SMTP passwords, 2FA secrets); the key lives outside the database.
- **GitHub:** connect your account via OAuth, encrypted stored accounts and repository picking.
- **Projects:** Python and Docker Compose, manual file upload and access by IP and port (asking about the firewall) as well as by domain.
- **Databases:** explorer, SQL, users, scheduled backups with retention and restore (PostgreSQL and MariaDB).
- **Containers** and Compose stacks with ready-made templates; UFW and firewalld firewall, Fail2ban and blocked IPs.
- Hardware and temperature monitoring, email and Telegram alerts, file manager, project-creation wizard.
- `dev-vm.ps1` script to create an Ubuntu test VM on Hyper-V.

</details>

<a name="v0-1-0"></a>

## 0.1.0 · 2026-11-30

<img src="docs/assets/v1/cl-0.1.0-en.svg" width="100%" alt="0.1.0 · 2026-11-30 — First version: live overview, sites and APIs from GitHub, domains and SSL, and self-updates"/>

<details>
<summary>Read the 6 changes in 0.1.0</summary>

First version of the panel.
- Real-time overview (CPU, memory, disk, network), smooth charts and a server page with processes, services and logs.
- **Sites and apps** from GitHub (static, Node.js and PHP): atomic-rollback releases, automatic deploy via signed webhook, environment variables, isolated system users and root-free builds.
- **Protected APIs** with keys, scopes, limits and isolation.
- **Domains and SSL:** main domain, subdomains, Cloudflare and Let's Encrypt.
- **Panel updates** from the repository, with backup, startup test and automatic rollback.
- Idempotent `install.sh` installer (systemd service, Python environment, data in `/var/lib/xdc-panel`), build-free interface, HttpOnly cookie, CSRF, rate-limited attempts and an audited operation queue.

</details>

<br/>

<img src="docs/assets/v1/footer-en.svg" width="100%" alt="XDC Keel by X Delta Core. Faro, Portugal. XDC Source-Available License 1.0."/>
