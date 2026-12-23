<p align="center"><a href="../architecture.md"><img src="../assets/v1/lang-en-off.svg" height="34" alt="English"/></a>&nbsp;<img src="../assets/v1/lang-pt-on.svg" height="34" alt="Português (current)"/>&nbsp;<a href="../pt-BR/architecture.md"><img src="../assets/v1/lang-br-off.svg" height="34" alt="Português (Brasil)"/></a>&nbsp;<a href="../es/architecture.md"><img src="../assets/v1/lang-es-off.svg" height="34" alt="Español"/></a>&nbsp;<a href="../fr/architecture.md"><img src="../assets/v1/lang-fr-off.svg" height="34" alt="Français"/></a>&nbsp;<a href="../de/architecture.md"><img src="../assets/v1/lang-de-off.svg" height="34" alt="Deutsch"/></a></p>

<img src="../assets/v1/page-arch-pt.svg" width="100%" alt="XDC Keel · Arquitetura — como está construído. Componentes, fluxo de pedidos, dados, segurança, atualizações e emparelhamento."/>

Como o XDC Keel está montado, tal como o código em `server/` e `web/` o faz hoje. Os caminhos e números de linha apontam para o código, para cada afirmação poder ser confirmada. Para que serve o produto, vê os [requisitos de produto](prd.md); para o aspeto, o [design system](design-system.md).

<a name="visao-geral"></a>
<img src="../assets/v1/arch-pt-01.svg" width="100%" alt="01 — Visão geral"/>

<img src="../assets/v1/arch-overview-pt.svg" width="100%" alt="Visão geral: o browser do teu computador chega ao serviço xdc-panel no servidor Linux por túnel SSH (por omissão), por acesso direto quando ligado, ou pelo Cloudflare Access. Lá dentro, middleware, routers, uma fila de operações auditada e o system.run comandam Nginx, Docker, systemd, firewall, bases de dados, backups e cloudflared. Os dados ficam em /var/lib/xdc-panel e /etc/xdc-panel; o GitHub fornece código, deploys e atualizações; o xdc-screen mostra o estado no monitor do servidor."/>

O XDC Keel é **um processo Python no servidor que gere**: o serviço systemd `xdc-panel` corre `uvicorn server.app:app` (FastAPI) a partir de `/opt/xdc-panel`, com `--no-proxy-headers` e `--limit-concurrency 128`. Não há serviço externo, nem agente noutras máquinas, nem conta para criar.

| Peça | Onde | O que é |
|---|---|---|
| Serviço | `/etc/systemd/system/xdc-panel.service` (de `scripts/xdc-panel.service`) | Corre como root, com `CPUQuota=60%`, `MemoryMax=768M`, `PrivateTmp` e `ProtectHome` |
| Código | `/opt/xdc-panel` | `server/`, `web/`, `scripts/`, um ambiente virtual em `.venv` e `.xdc-commit` com o commit instalado |
| Dados | `/var/lib/xdc-panel` (modo 0700) | Bases de dados, chave de cifra, cópias do próprio painel |
| Definições | `/etc/xdc-panel/panel.env` | Porta, endereço, origem, idioma, conta da consola |
| Interface | `web/`, servida pelo mesmo processo | HTML, CSS e JavaScript sem passo de build |
| Ecrã do monitor | `scripts/xdc-screen`, `server/screen.py` | Um browser em modo quiosque no monitor do próprio servidor, alimentado por `127.0.0.1:8096` |

Python 3.11 ou mais recente; cinco dependências (`requirements.txt`): `fastapi`, `uvicorn`, `psutil`, `httpx` e `cryptography`. Versão `0.9.2` (`server/app.py:29`), exposta em `/api/health`.

<a name="componentes"></a>
<img src="../assets/v1/arch-pt-02.svg" width="100%" alt="02 — Componentes"/>

**`server/`**, um módulo por área:

| Área | Módulos |
|---|---|
| Aplicação e rotas | `app.py` (app, middleware, entrada, fila de operações, stream, auditoria, registo dos routers), `features.py`, `panel.py` (definições do painel, marca, modo de acesso, atualizações), `explain.py` (erros em linguagem simples), `readiness.py` (lista «Servidor pronto»), `statusstrip.py`, `compat.py`, `discovery.py` (deteção, só de leitura, do que já corre), `bootstrap.py`, `reset.py` |
| Contas | `accounts.py` (funções `admin`, `operator`, `viewer`; TOTP segundo o RFC 6238; códigos de recuperação guardados como hash), `cfaccess.py` (entrada pelo Cloudflare Access), `githublink.py` (device flow do GitHub) |
| Armazenamento | `store.py` (SQLite em modo WAL), `vault.py` (cifra de segredos), `snapshots.py` (snapshots dos dados do painel) |
| Operações | `ops.py` (manutenção e limpeza), `schedules.py` (tarefas agendadas por projeto) |
| E-mail | `mailcore.py` (validação, MIME, DKIM, SMTP), `mailcheck.py` (DNS), `mailqueue.py` (fila, chaves, supressões, trabalhador, serviços de envio), `mail.py` (API pública `/api/mail/v1` e rotas do painel); ver [mail.md](mail.md) |
| Monitorização | `system.py` (leituras da máquina e `run()`), `appmetrics.py`, `hardware.py` (hardware, temperaturas, ajustes), `netquality.py`, `healthmonitor.py`, `visitstats.py`, `siteanalytics.py`, `alerts.py` (email, Telegram, interruptor geral), `notify.py` (webhooks: Discord, Slack, Teams, ntfy, Gotify, JSON assinado, com fila de repetição), `heartbeat.py` |
| Sites e aplicações | `deploy.py` (publicações por release com rollback), `gitops.py` (GitHub, deteção de atualizações, atualização do próprio painel), `stack.py`, `staging.py`, `deployhistory.py`, `envfile.py`, `adopt.py`, `runtimes.py`, `links.py`, `favicons.py`, `previews.py`, `offline.py`, `siteaudit.py`, `htaccess.py`, `apis.py` (gateway de APIs com chaves) |
| Domínios e rede | `zones.py`, `nginx.py`, `routing.py`, `proxyscan.py`, `cfmanage.py`, `cfsecurity.py`, `tunnel.py`, `privateaccess.py`, `localdns.py`, `fwaccess.py` (UFW), `firewalld.py`, `netsec.py` (ligações, Fail2ban), `turn.py` (servidor TURN para videochamadas) |
| Containers | `containers.py`, `catalog.py` |
| Bases de dados | `dbexplorer.py`, `dbhub.py`, `dbusers.py`, `projectdb.py`, `dbproject.py`, `pgserver.py`, `pgmigrate.py` (MariaDB → PostgreSQL) |
| Backups | `backups.py` (dumps de bases de dados), `backupsets.py` (restic), `backupconnect.py` (destinos rclone), `restoretest.py` (teste de restauro mensal) |
| Consola | `terminal.py` (um PTY real; entrada e redimensionamento por HTTP), `files.py` |
| Vigil | `vigil.py` (emparelhamento por QR, a API assinada dos dispositivos e as transferências da app, abaixo), `machine.py` (tipo de máquina mostrado na Vigil) |
| Rede privada | `privatenet.py` (Tailscale, NetBird, ZeroTier, a rede local ou outra VPN; `/api/privatenet`) |
| Ecrã e outros | `screen.py`, `qr.py` (gerador de QR sem dependências), `provenance.py` (verificação das assinaturas) |

**`web/`**: `index.html`, `app.js` e `core.js` (router, ícones, utilitários), um `pages*.js` por área, `adopt.js`, `detected.js`, `github.js`, `staging.js`, `console.js`, `files.js`, `site-wizard.js`, `tour.js`, `guides.js`, `select.js`, `theme.js`, `oauth-done.js`, `vigil.js` (*Definições → Aplicação Vigil*) e `privatenet.js` (*Definições → Rede privada*); idiomas em `i18n.js`, `i18n-br.js`, `lang-en.js`, `lang-br.js` (`pt`, `pt-br`, `en`, `es`, `fr`, `de`); estilos em `style.css`, `xdc.css`, `glass.css`, `apple.css`, `metrics.css`, `sitesec.css`; `brand/` (logótipos), `offline/` (páginas públicas de site offline) e `screen/` (a página do monitor).

<a name="fluxo-de-pedidos"></a>
<img src="../assets/v1/arch-pt-03.svg" width="100%" alt="03 — Fluxo de pedidos"/>

<img src="../assets/v1/arch-request-pt.svg" width="100%" alt="Fluxo de um pedido: TrustedProxy, Compress, deteção de proxy local, verificação só por túnel, caminhos públicos, cookie de sessão, função, 2FA obrigatório, token CSRF, verificação da origem e depois o router; as operações longas vão para a fila auditada."/>

Cada pedido passa por três middlewares, do mais exterior para o mais interior (`server/app.py`):

1. **TrustedProxy** (`app.py:1486-1507`). Só com `XDC_TRUSTED_PROXY=cloudflare` e um pedido vindo do loopback (e não para o endereço de acesso da Vigil): o endereço do cliente passa a ser o `CF-Connecting-IP`.
2. **Compress**. Gzip de nível 5 para respostas com 800 bytes ou mais, nunca para `/api/stream`.
3. **security** (`app.py:360`), por esta ordem:
   - um pedido do loopback com `CF-Connecting-IP`, `X-Real-IP` ou `X-Forwarded-For` veio por um proxy local e é tratado como vindo da rede, não do túnel SSH (`app.py:270-290`), a não ser que `XDC_ORIGIN` esteja definido, o que indica que o proxy foi montado de propósito;
   - **só por túnel**: enquanto estiver ligado, qualquer pedido de fora do loopback recebe 403 (uma página de ajuda no browser, `tunnel_required` na API), exceto webhooks, uma entrada válida pelo Cloudflare Access, um túnel temporário aberto pelo Vigil enquanto durar, e os pedidos vindos da rede privada do servidor (as rotas dos dispositivos da Vigil, e o próprio painel só quando *Definições → Rede privada* o permite; por omissão não o permite com o Tailscale);
   - os caminhos públicos (entrada, instalação, saúde, marca, webhooks, retorno do OAuth do GitHub, e os caminhos do Vigil que fazem a sua própria verificação de assinatura) passam;
   - tudo o resto em `/api/` precisa do cookie `xdc_session` (procurado pelo seu SHA-256), de uma função com acesso a esse caminho (`accounts.forbidden_for`), do 2FA configurado quando a regra o exige e, em cada alteração, de um `x-csrf-token` que coincida (comparação em tempo constante) e de uma `Origin` igual a `XDC_ORIGIN` ou ao endereço do próprio painel;
   - todas as respostas levam `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, uma Content Security Policy estrita e `no-store` na API.

**Sessões.** HttpOnly, `SameSite=Strict`, `Secure` sobre HTTPS; 8 horas por omissão, prolongáveis até 3× e nunca para lá de 72 horas depois da entrada. As tentativas de entrada estão limitadas a 10 por 15 minutos por endereço.

**Operações longas** passam por `enqueue(kind, callback)` (`app.py:609-650`): uma linha em `jobs`, uma entrada na auditoria, no máximo 8 em fila ou a correr (429 a partir daí), duas threads servidas uma de cada vez por um único cadeado de operações, o registo limitado a 120 000 caracteres, e `kind.success` ou `kind.failed` auditado no fim. As operações que ainda corriam quando o serviço parou ficam marcadas como *interrompidas* no arranque seguinte.

**Comandos.** `system.run` e `run_stream` (`system.py:51-101`) passam sempre listas de argumentos ao `subprocess`, nunca uma linha de shell.

**Dados ao vivo.** `/api/stream` é Server-Sent Events: `retry: 1000`, um evento `metrics` a cada 5 segundos, um evento `expired` quando a sessão acaba, e fecha logo quando o serviço para. Os ciclos de fundo leem métricas a cada 5 s (guardadas 7 dias), processos a cada 15 s, o observador do Git a cada 30 s e a manutenção a cada 60 s.

<a name="dados"></a>
<img src="../assets/v1/arch-pt-04.svg" width="100%" alt="04 — Dados"/>

| Item | Onde | Notas |
|---|---|---|
| Base de dados principal | `/var/lib/xdc-panel/panel.sqlite` | SQLite em modo WAL: definições, utilizadores, sessões, sites, métricas, pontos de métricas, operações, auditoria, APIs e chaves, domínios, zonas, uso das APIs (`store.py:18-50`); as tabelas da Vigil (`vigil_offers`, `vigil_requests`, `vigil_devices`, `vigil_nonces`, `vigil_links`) são criadas na primeira utilização (`vigil.py:83-102`) |
| Visitas | `/var/lib/xdc-panel/visits.sqlite` | Contagens lidas dos logs do Nginx (`visitstats.py:52`) |
| Chave de cifra | `/var/lib/xdc-panel/secret.key` (0600) ou `XDC_SECRET_KEY` | Usada pelo `vault.py` |
| Chave de instalação | `/var/lib/xdc-panel/setup-token` (0600) | 32 bytes aleatórios, só enquanto não há utilizadores; apagada quando o administrador é criado |
| Cópias do código do painel | `/var/lib/xdc-panel/panel-backups/` | Uma antes de cada atualização; ficam as 3 mais recentes |
| Snapshots dos dados do painel | `/var/lib/xdc-panel/panel-snapshots/` | Base de dados, chave de cifra e marca, mais os ficheiros partilhados dos sites se for pedido; um antes de cada atualização; ficam os 8 mais recentes (`snapshots.py`) |
| Token do túnel | `/var/lib/xdc-panel/tunnel.env` | Lido pela unidade `xdc-tunnel` |
| Token do túnel da Vigil | `/var/lib/xdc-panel/vigil-tunnel.env` | Lido pela unidade `xdc-vigil-tunnel` |
| Definições | `/etc/xdc-panel/panel.env` | `XDC_DATA`, `XDC_BIND`, `XDC_PORT` (8095), `XDC_ORIGIN`, `XDC_SECURE_COOKIE`, `XDC_ALLOW_REMOTE`, `XDC_TRUSTED_PROXY`, `XDC_LANG` |
| Sites e stacks | `/srv/xdc/sites`, `/srv/xdc/apis`, `/srv/xdc/www`, `/srv/xdc/stacks` | Criadas pelo instalador |

As **palavras-passe** são guardadas com scrypt (`n=16384, r=8, p=1`, `store.py:116`). Os **segredos** (tokens da Cloudflare e do GitHub, segredos de webhooks, palavras-passe SMTP, segredos do 2FA) são cifrados com Fernet e guardados como `enc:v1:…`; os valores em claro de versões antigas são migrados no arranque (`vault.py`, `store.py:97`). Os valores dos `.env` nunca voltam ao browser.

<a name="seguranca"></a>
<img src="../assets/v1/arch-pt-05.svg" width="100%" alt="05 — Segurança"/>

| Camada | Como |
|---|---|
| Alcance | Só por túnel SSH por omissão; o *Acesso direto* pede a palavra-passe do administrador e fica auditado (`panel.py:437-452`) |
| Entrada | Cookie de sessão, token CSRF, verificação da origem, limite de tentativas, dois passos TOTP com códigos de recuperação, funções, sessões que se podem listar e terminar |
| Operações | Fila auditada, listas de argumentos em vez de shells, confirmação nas ações destrutivas |
| Segredos | Fernet em repouso, chave fora da base de dados |
| Auditoria | A tabela `audit`; as últimas 200 entradas no painel, exportação de até 100 000 em CSV (protegido contra fórmulas de folha de cálculo) ou JSON (`app.py:1397-1429`) |
| Autoria do código | Linhas `XDC-SIG`, verificadas no arranque e antes de cada atualização (abaixo) |

**XDC-SIG.** Cada ficheiro de `server/`, `web/` e `scripts/` com extensão de código (`.py .js .css .html .sh .ps1 .service .example`) tem, nas primeiras quatro linhas, um comentário com `sha256("XDC|X Delta Core|<caminho relativo>")[:16]` (`provenance.py:21-27`, `provenance.py:50-59`). O `server/app.py:26` chama `provenance.enforce()` ao ser importado: se faltar alguma marca ou estiver errada, o painel escreve o aviso da licença e sai com o código 78. `python scripts/sign.py` escreve ou corrige a linha, mantendo primeiro a linha de shebang, doctype ou codificação; `--check` só verifica. A marca é um sinal de autoria e de licença, não criptografia: depende só do caminho, por isso mostra de onde vem um ficheiro, não que não foi alterado.

<a name="atualizacoes-do-painel"></a>
<img src="../assets/v1/arch-pt-06.svg" width="100%" alt="06 — Atualizações do painel"/>

<img src="../assets/v1/arch-update-pt.svg" width="100%" alt="Atualização do painel: verificar no GitHub, confirmar, reler a ponta, descarregar o commit exato, extrair com segurança, verificar assinaturas, snapshot dos dados, cópia do código, substituir ficheiros, dependências se preciso, teste de arranque (repõe em caso de falha), reiniciar."/>

`server/gitops.py:448-695` e `server/panel.py:398-503`:

1. **Verificar.** Há dois canais de atualização (a definição `channel`, `branch` ou `stable`). No canal `branch`, o predefinido, o painel pergunta ao GitHub pela ponta do seu ramo (`main` por omissão) com o ETag guardado, para que «nada de novo» não gaste quota. No canal `stable` usa a última release do GitHub, ignorando rascunhos e pré-releases e exigindo uma tag como `v0.9.2`, e atualiza para o commit dessa tag (`panel_target`). Com a verificação automática ligada (o predefinido) pergunta a cada 30 segundos com uma conta GitHub ligada, a cada 5 minutos sem ela; desligada, a cada `interval` minutos (5 por omissão). O repositório é `X-Delta-Core/xdc-keel.server` (`gitops.py:28`); as instalações que ainda apontam para o nome antigo `xdc-dash.server` passam para o novo (`gitops.py:32`).
2. **Confirmar.** *Atualização do painel disponível* mostra os commits; por omissão nada acontece até um administrador aceitar um commit concreto. Com a *instalação automática* ligada (desligada por omissão), o observador do Git aplica, em Linux, um commit à frente do instalado, uma vez por commit, a não ser que tenha sido recusado ou que a regra dos commits assinados o recuse (`watch_once`); a tentativa fica auditada como `panel.update.automatic`.
3. **Aplicar** (`panel_apply`): relê o alvo e para se ele mudou; opcionalmente recusa commits sem assinatura verificada pelo GitHub; para se não houver pelo menos 128 MiB livres, tanto na pasta de dados como em `/opt/xdc-panel`; descarrega esse commit exato (até 80 MB); extrai-o em `panel-staging`, ignorando caminhos absolutos, `..`, ligações e dispositivos; exige `server/app.py` e `web/index.html`; verifica todas as marcas `XDC-SIG`; tira um snapshot dos dados do painel (se não o conseguir fazer, a atualização é cancelada); guarda uma cópia do código; substitui `server/`, `web/`, `scripts/`, `requirements.txt` e os ficheiros de licença e documentação com mudanças de nome `.next`/`.old`; corre `pip install` se o `requirements.txt` mudou; e testa se o `server.app` importa. Se o teste falhar, repõe a cópia e a versão em uso mantém-se.
4. **Reiniciar** um segundo depois, através do `systemd-run` (primeiro o serviço de dados do ecrã do monitor, depois o `xdc-panel`). Voltar a qualquer cópia guardada é um clique (`POST /panel/rollback`).

Uma atualização nunca toca em dados, sites, domínios, bases de dados nem definições. Voltar a correr o instalador (`scripts/install.sh`) também substitui o código a partir do servidor (guarda as 3 cópias de código mais recentes, corre `pip install` e verifica se o `server.app` importa) e repõe sozinho a versão anterior se a nova falhar a verificação; não faz snapshot dos dados nem verificação de espaço em disco.

<a name="acesso-remoto-e-tuneis"></a>
<img src="../assets/v1/arch-pt-07.svg" width="100%" alt="07 — Acesso remoto e túneis"/>

| Entrada | Como funciona |
|---|---|
| **Túnel SSH** (por omissão) | `ssh -L 8095:127.0.0.1:8095 utilizador@servidor`. A definição `panel:access.tunnel_only` está ligada por omissão (`app.py:301-311`); `XDC_ALLOW_REMOTE=1` desliga-a à força |
| **Acesso direto** | Liga-se em *Definições → Segurança → Acesso ao painel* com a palavra-passe do administrador; a entrada continua a ser pedida |
| **Cloudflare Access** | Com `XDC_CF_ACCESS_*`, um token válido do Cloudflare Access de um utilizador mapeado abre uma sessão (`cfaccess.py`) |
| **Cloudflare Tunnel** para os sites | O `tunnel.py` instala o `cloudflared` em `/usr/local/bin`, corre-o como unidade `xdc-tunnel` com o `tunnel.env` e cria o túnel pela API da Cloudflare (com CNAMEs, `*.domínio`, raiz e `www` opcionais) ou a partir de um token colado. O Nginx só confia no `CF-Connecting-IP` vindo de 127.0.0.1 e ::1 |
| **Link público temporário** | As unidades `xdc-quick-<site>` correm um túnel `trycloudflare.com` para um projeto, sem conta nem domínio (`tunnel.py:595-668`) |

<a name="emparelhamento-com-o-vigil"></a>
<img src="../assets/v1/arch-pt-08.svg" width="100%" alt="08 — Emparelhamento com o Vigil"/>

<img src="../assets/v1/arch-pairing-pt.svg" width="100%" alt="Emparelhamento Vigil, protocolo v1, lado do Keel em server/vigil.py e app em desenvolvimento: oferta com palavra-passe e 2FA, QR com o endereço, um token de uso único e a chave pública do Keel, reclamação com a chave do dispositivo e um nonce, resposta com o id do pedido, um SAS de 6 dígitos e uma assinatura Ed25519, aprovação pelo administrador, consulta de estado assinada e depois pedidos assinados, limitados no tempo e de uso único."/>

> **Estado.** O lado do Keel está no `server/vigil.py` (a API, com o router registado no `app.py`) e no `web/vigil.js` (*Definições → Aplicação Vigil*); a app Vigil está em desenvolvimento em `X-Delta-Core/xdc-vigil.server`. O contrato que os dois seguem é o [docs/vigil-pairing.md](../vigil-pairing.md) (protocolo v1, em inglês); os seus vetores de teste são verificados em `tests/test_vigil.py`.

| Passo | Pedido | O que acontece |
|---|---|---|
| Oferta | `POST /api/vigil/pair/offer` `{password, otp, role, target}` | Só um administrador com a verificação em dois passos ligada, que volta a introduzir a palavra-passe e o código 2FA; uma sessão aberta pela Vigil é recusada. O Keel põe em `u` o seu endereço na rede privada (secção 1.2 do contrato) e devolve `vigil://pair?v=1&u=…&t=…&k=…`, como QR para um telemóvel (`target: phone`) ou como texto para colar na app do computador (`target: desktop`, secção 1.1 do contrato): o seu endereço, um token de 16 bytes válido 120 s (300 s no código para o computador) e de uso único (guardado como SHA-256) e a chave de identidade Ed25519 do Keel, guardada cifrada no cofre. O URI fica abaixo de 213 bytes para o código caber num QR versão 10; o nome do servidor chega depois, na resposta de aprovação. No máximo 3 ofertas abertas. O ecrã do QR acompanha a oferta por `GET /api/vigil/pair/offer/{id}` |
| Reclamação | `POST /api/vigil/pair/claim` (sem sessão) | O telemóvel envia a sua chave pública Ed25519, um nome, a plataforma e um nonce de 16 bytes. O Keel inutiliza o token, calcula `SHA-256("XDC-VIGIL-PAIR-v1" ‖ t ‖ keel_key ‖ device_key ‖ nonce)` e devolve o id do pedido, um SAS de 6 dígitos tirado dessa transcrição e uma assinatura Ed25519 sobre ela. O telemóvel confirma a assinatura com a chave do QR e para se falhar |
| Confirmação | `GET /api/vigil/pair/pending`, `POST /api/vigil/pair/pending/{request}` | O administrador vê os mesmos 6 dígitos que o telemóvel e aprova; só o administrador que gerou a oferta a pode aprovar, e os pedidos pendentes expiram ao fim de 5 minutos |
| Estado | `POST /api/vigil/pair/status` assinado | O telemóvel pergunta a cada 2 s durante até 5 minutos: pendente, rejeitado, expirado ou aprovado |
| Depois | cabeçalhos `X-Vigil-Device`, `X-Vigil-Time`, `X-Vigil-Nonce`, `X-Vigil-Signature` | Cada pedido é assinado sobre o método, o caminho, a hora, o nonce e o SHA-256 do corpo; é recusado se o relógio estiver desviado mais de 60 s, o nonce já tiver sido visto nos últimos 10 minutos, o dispositivo estiver revogado ou a assinatura falhar. Sem tokens de portador |

A API dos dispositivos v1 é pequena: resumo e alertas (operador; para cada projeto o resumo traz `deployed_at`, a sua última publicação, e `restart_status`, o estado da sua última operação de reinício), um link de entrada no painel de uso único válido 60 s, que abre por `GET /api/vigil/open/{token}` (operador), consultar o estado do túnel de acesso (operador), reiniciar um projeto publicado com runtime gerido (administrador), abrir o túnel de acesso por 5 a 120 minutos e fechá-lo (administrador), delegar a chave de um computador a partir de um telemóvel emparelhado (administrador; no máximo 5 computadores por telemóvel) e desemparelhar-se.

O túnel de acesso é um túnel Cloudflare nomeado e dedicado, num nome de domínio que o administrador escolhe numa zona Cloudflare ligada (`vigil.<zona>` por omissão; `PUT /api/vigil/tunnel/config`). O Keel cria o túnel e um CNAME com proxy na primeira abertura e corre-o como a unidade `xdc-vigil-tunnel`, apontada à porta local do painel. O painel aceita esse nome mesmo no modo só por túnel, e só até a janela expirar (`vigil.tunnel_host_allowed`, verificado no middleware de segurança). Depois da primeira abertura o conector continua ligado e responde com uma página 403 quando a janela está fechada. A sessão de browser aberta por um link do painel depende também de uma prova de rede privada que a app renova e que caduca ao fim de 25 s (`PRIVATE_LEASE_TTL`); quando caduca, ou a janela fecha, a sessão é recusada. O comprimento do PIN da app móvel (4 ou 6 dígitos, ou opcional) define-se com `PUT /api/vigil/tunnel/pin-policy`.

Os dispositivos aparecem em *Definições → Aplicação Vigil* (`GET /api/vigil/devices`) e podem ser revogados (`DELETE /api/vigil/devices/{id}`); revogar um telemóvel revoga também os computadores que ele delegou, e cada ação do Vigil fica na auditoria. A mesma página mostra o diagnóstico de acesso (`diagnostics` nessa resposta): o nome publicado, se a janela de acesso está aberta e o conector em execução, o último contacto autenticado e o último acesso recusado. Uma visita recusada ao nome do túnel fica auditada como `vigil.tunnel.denied` (endereço, país ou cidade quando a Cloudflare os envia, e browser; no máximo uma entrada por endereço a cada 5 minutos) e gera uma notificação no painel. Um relay e notificações push estão previstos para a v2.

**Rede privada.** A Vigil só fala com o Keel pela rede privada do servidor (`server/privatenet.py`, *Definições → Rede privada*, rotas em `/api/privatenet`): Tailscale (recomendado), NetBird, ZeroTier, a rede local ou outra VPN com as suas próprias gamas. O `u` é sempre o endereço deste servidor nessa rede: com Tailscale, `https://<host>.<tailnet>.ts.net` quando o Tailscale Serve está ligado, senão `http://<100.x>:8095`; nas outras, o IP privado ou o endereço definido pelo administrador. O Keel recusa uma oferta com 409 enquanto a rede não estiver pronta, e qualquer `u` fora das gamas privadas (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `100.64.0.0/10`, `fc00::/7`). No middleware de segurança, cada rota de dispositivo da Vigil (`/api/vigil/pair/claim`, `/pair/status`, `/v1/*`, `/open/*`) responde 403 com `private_network_required` a menos que o endereço real do cliente, depois de um proxy local como o Tailscale Serve, esteja dentro das gamas da rede, por isso os pedidos assinados vindos da internet pública também são recusados. Com o Tailscale, o endereço de origem tem de ser também um nó da tailnet em execução (verificado com `tailscale status`). O próprio painel só abre pela rede privada se *Definições → Rede privada* o permitir (por omissão não com o Tailscale; com a entrada e o 2FA de sempre). Para o Tailscale, `POST /api/privatenet/tailscale/login` faz o mesmo que `tailscale up` (instalando o Tailscale com o script oficial se faltar) e devolve o link de início de sessão, mostrado com um código QR; `POST /api/privatenet/tailscale/key` junta-se com uma chave de autenticação passada por um ficheiro 0600, nunca pela linha de comandos; e `POST /api/privatenet/tailscale/serve` liga o HTTPS dentro da tailnet. O instalador faz o mesmo com `XDC_TAILSCALE_AUTHKEY`.

Antes do emparelhamento, `GET /api/vigil/app` (administrador) lê a versão mais recente da Vigil no GitHub (guardada 30 minutos) e devolve os links de `vigil-android.apk`, `Vigil-Setup-x64.exe` e `Vigil-macOS.dmg`, mais um código QR para o APK; os ficheiros descarregam-se diretamente do GitHub, nunca passam pelo painel. A resposta de aprovação do emparelhamento e o resumo levam `hardware`, o tipo de máquina detetado pelo `server/machine.py` a partir do que o sistema já expõe (DMI, device tree, `systemd-detect-virt`, `hostnamectl`), que o administrador pode corrigir com `POST /api/vigil/hardware`.

<br/>

<img src="../assets/v1/footer-pt.svg" width="100%" alt="XDC Keel, da X Delta Core. Faro, Portugal. XDC Source-Available License 1.0."/>
