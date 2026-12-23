<p align="center"><a href="../guide.md"><img src="../assets/v1/lang-en-off.svg" height="34" alt="English"/></a>&nbsp;<img src="../assets/v1/lang-pt-on.svg" height="34" alt="Português (current)"/>&nbsp;<a href="../pt-BR/guide.md"><img src="../assets/v1/lang-br-off.svg" height="34" alt="Português (Brasil)"/></a>&nbsp;<a href="../es/guide.md"><img src="../assets/v1/lang-es-off.svg" height="34" alt="Español"/></a>&nbsp;<a href="../fr/guide.md"><img src="../assets/v1/lang-fr-off.svg" height="34" alt="Français"/></a>&nbsp;<a href="../de/guide.md"><img src="../assets/v1/lang-de-off.svg" height="34" alt="Deutsch"/></a></p>

<img src="../assets/v1/page-guide-pt.svg" width="100%" alt="XDC Keel · Guia — o guia completo: cada área do painel, a configuração e os comandos."/>

O [README](README.md) é a introdução curta: o que é o XDC Keel, as gravações, requisitos, instalação, primeiros passos e o modelo de segurança. Este guia é a referência de cada área do painel. Os comandos, o serviço e as pastas mantêm os nomes atuais (`xdc-panel`, `/opt/xdc-panel`, `/etc/xdc-panel`).

## Criar o token de leitura (só para repositórios privados)

Se usas um espelho ou fork privado, cria um token só de leitura:

1. GitHub → Settings → Developer settings → **Fine-grained tokens** → *Generate new token*.
2. **Resource owner:** a conta ou organização dona do repositório. **Repository access:** *Only select repositories* → o teu repositório.
3. **Permissions:** `Contents: Read-only`. Validade à tua escolha.

Dá-o ao instalador com `XDC_GITHUB_TOKEN=github_pat_…` (vê [Comandos úteis](#comandos-úteis)) ou liga-o depois em **Definições → GitHub**. O token é guardado **cifrado** no servidor, serve para repositórios privados e para as atualizações do painel e nunca aparece na interface. Revoga-o no GitHub se alguma vez o colares num sítio onde não devias.

## Comandos úteis

| Situação | Comando |
|---|---|
| **Instalar ou atualizar** (dados, sites e definições ficam intactos) | `curl -fsSL https://raw.githubusercontent.com/X-Delta-Core/xdc-keel.server/main/scripts/install.sh \| sudo bash` |
| Fixar um commit | `curl -fsSL …/install.sh \| sudo env XDC_COMMIT=<sha> bash` |
| Repositório privado (espelho ou fork) | `curl -fsSL …/install.sh \| sudo env XDC_GITHUB_TOKEN=github_pat_… bash` (o token fica guardado cifrado para as atualizações futuras; vê [Criar o token de leitura](#criar-o-token-de-leitura-só-para-repositórios-privados)) |
| Escolher o idioma | `curl -fsSL …/install.sh \| sudo env XDC_LANG=pt bash` (`en`, `pt`, `pt-br`, `es`, `fr` ou `de`; numa primeira instalação sem isto o instalador pergunta no terminal, com inglês por omissão) |
| Sem otimizações do sistema | `curl -fsSL …/install.sh \| sudo env XDC_TUNE=0 bash` |
| Outra porta | `curl -fsSL …/install.sh \| sudo env XDC_PORT=9000 bash` (só na primeira instalação; depois edita `/etc/xdc-panel/panel.env`) |
| Ligar o servidor ao Tailscale durante a instalação | `curl -fsSL …/install.sh \| sudo env XDC_TAILSCALE_AUTHKEY=tskey-auth-… bash` |
| Instalar sem Tailscale | `curl -fsSL …/install.sh \| sudo env XDC_TAILSCALE=0 bash` |
| Ver a chave de instalação (antes de criares o administrador) | `sudo cat /var/lib/xdc-panel/setup-token` |
| Estado do painel | `systemctl status xdc-panel` · logs: `journalctl -u xdc-panel -n 100` |
| Remover o painel (mantém dados e sites) | `curl -fsSL …/install.sh \| sudo bash -s -- --uninstall` |
| **Remover tudo** (o servidor volta ao estado anterior, sem painel) | `curl -fsSL …/install.sh \| sudo bash -s -- --uninstall --purge` |

`…/install.sh` é o endereço completo do primeiro comando. Com o painel já instalado também podes usar o ficheiro local: `sudo bash /opt/xdc-panel/scripts/install.sh --uninstall --purge`.

O `--purge` apaga o painel, os dados, os sites e APIs que ele publicou (serviços, vhosts do Nginx, containers `xdc-*`), as contas `xdc-*` e `xdcadmin`, e as regras de cron, sudo, SSH, Fail2ban e os ajustes de kernel que escreveu. Ficam os pacotes (Nginx, Docker, PHP, Node…) e a firewall; para repor a firewall: `sudo ufw reset`.

## Aceder ao servidor de qualquer lugar

Um servidor em casa ou no escritório normalmente **não tem IP público** (está atrás de um router ou de CGNAT), ou só lhe chegas por Tailscale. Um endereço como `http://192.168.1.20:8100` só funciona nessa rede. O XDC Keel mostra todos os endereços de cada projeto e quem os consegue abrir, e dá-te três saídas:

| Forma | O que precisas | Endereço | Para quê |
|---|---|---|---|
| **Tailscale** | Tailscale no servidor e no teu aparelho | `http://100.x.y.z:8100` | Acesso privado, teu e da tua equipa |
| **Link público temporário** | Nada: sem conta, domínio nem portas abertas | `https://palavras-ao-acaso.trycloudflare.com` | Mostrar um projeto já; o endereço muda depois de reiniciar |
| **Cloudflare Tunnel** | Um domínio na Cloudflare | `https://loja.oteudominio.pt` | Produção: endereços fixos, HTTPS, subdomínios novos online na hora |

![Como aceder a um projeto](../screenshots/13-how-to-access.jpg)

### Cloudflare Tunnel em quatro passos

1. Na Cloudflare cria um API Token para a zona com **Zona · DNS · Editar**, **Zona · Zona · Ler** e **Conta · Cloudflare Tunnel · Editar**.
2. No painel: **Domínios e SSL → Ligar domínio principal → Cloudflare** e cola o token (fica cifrado no servidor). Já estava ligado? Usa **Atualizar token**.
3. No cartão do domínio carrega em **Ativar túnel**. O painel instala o `cloudflared`, cria o túnel, acrescenta o CNAME `*.oteudominio.pt` com proxy e reescreve os virtual hosts do Nginx. Os subdomínios que já existiam passam a funcionar.
4. Para servir também o **domínio principal e o `www`**, publica primeiro esse site aqui e depois carrega em **Incluir domínio principal**. O painel mostra os registos que vai substituir antes de mexer.

Os registos de email (MX, SPF) nunca são alterados. Desativar o túnel repõe os registos substituídos. O HTTPS é feito pela Cloudflare, por isso não é emitido certificado no servidor. Preferes criar tu o túnel no Cloudflare Zero Trust? Usa **Colar token de túnel** e aponta `*.oteudominio.pt` para `http://localhost:80`.

> Um endereço privado (`192.168.x.x`, `10.x.x.x` ou o `100.64.0.0/10` do Tailscale) nunca serve em DNS público: com proxy a Cloudflare recusa-o, sem proxy ninguém fora da tua rede o abre.

![Domínios e Cloudflare Tunnel](../screenshots/14-domains-tunnel.jpg)

### Gerir a Cloudflare pelo painel

No cartão do domínio, **Gerir na Cloudflare** abre:

| Separador | O que fazes lá |
|---|---|
| **Resumo** | Pontuação da proteção, cada ponto fraco com um botão **Corrigir**, e perfis de um clique (recomendado, dia a dia, sob ataque, a programar) |
| **Segurança** | Definições de HTTPS, TLS e desempenho, cada uma explicada e assinalada quando foge do valor recomendado |
| **Proteção** | Regras de firewall (bloquear sondagens, proteger uma área, permitir só alguns países), um limite de pedidos, bloqueios de IP e país, e os últimos eventos de segurança com botão **Bloquear** |
| **Cache** | Limpar, limpeza automática depois de cada publicação e regras de cache |
| **DNS** | Criar, editar e apagar registos |
| **Certificados** | Certificados na Cloudflare, DNSSEC e HSTS |
| **Estatísticas** | 24 horas, 7 ou 30 dias: pedidos, visitantes, tráfego, ameaças, países e códigos de resposta |
| **Domínio** | Estado da zona, nameservers, saúde do túnel, validade do registo e análise de conteúdo malicioso |
| **Login por email** | Cloudflare Access em endereços privados |
| **Token** | O que o token guardado consegue fazer e o que falta |

**Domínios e SSL → Criar token** abre a Cloudflare com o nome e a maior parte das permissões já marcadas e lista o que juntar à mão. As permissões de conta ficam numa política à parte (**Adicionar nova política → Conta**).

| Âmbito | Permissão | Para quê | Necessária |
|---|---|---|---|
| Zona | Zona · Ler | Encontrar o domínio | Sim |
| Zona | DNS · Editar | Subdomínios, registos, DNSSEC | Sim |
| Conta | Cloudflare Tunnel · Editar | Ficar online sem IP público | Sim |
| Zona | Configurações da zona · Editar | HTTPS, TLS, desempenho, HSTS | Opcional |
| Zona | Limpeza do cache · Limpar | Limpar o cache depois de publicar | Opcional |
| Zona | Cache Rules · Editar | Regras de cache | Opcional |
| Zona | Serviços de firewall · Editar | Bloquear IPs e países | Opcional |
| Zona | WAF da zona · Editar | Regras de firewall e limite de pedidos | Opcional |
| Zona | Análise · Ler | Estatísticas e eventos de segurança | Opcional |
| Zona | SSL e certificados · Editar | Certificados | Opcional |
| Conta | Access: Apps and Policies · Editar | Login por email em áreas privadas | Opcional |
| Conta | Registrar: Domains · Ler | Validade do domínio | Opcional |
| Conta | URL Scanner · Editar | Analisar um endereço | Opcional |

Não dês mais nada ao token: evita Registrar **Administrador** e Zona **Editar**, que permitem transferir ou apagar o domínio. Limita-o à tua conta e ao domínio, dá-lhe data de fim (o painel avisa 15 dias antes) e cola-o apenas no painel. Aplicam-se os limites do plano gratuito da Cloudflare (por exemplo 5 regras de firewall e 1 limite de pedidos).

## O que faz

| Área | Funcionalidades |
|---|---|
| **Visão geral** | CPU, memória, disco, rede e carga em gráficos suaves e animados, alertas e atividade recente. |
| **Monitorização** | **Visitas** a todos os sites (a partir dos logs do Nginx, sem scripts nos sites), monitores de **Disponibilidade**, **Alertas e canais** (email e Telegram, janela de manutenção), **Logs do sistema** e **Operações e tarefas** (o que o painel fez). |
| **Servidor pronto** | Um assistente por passos, que se pode retomar, e verifica o que ainda falta para o servidor estar pronto. |
| **Servidor** | Resumo, CPU, memória, armazenamento, rede, temperatura, hardware, processos, sistema e **Ajustes** de desempenho. Mais **Manutenção** (incluindo reiniciar ou desligar o servidor), **Tarefas agendadas** e **Acessos SSH**. |
| **Sites e aplicações** | Estáticos, Node.js, PHP, Python, ASP.NET, Docker Compose e **aplicações completas** (frontend + ASP.NET, Node ou Python) a partir do GitHub (ou ficheiros enviados). Mostra o que já corre no servidor e permite ligar uma aplicação Docker Compose existente ao Git. Deteta o tipo (incluindo repositórios só com Dockerfile, subpastas de monorepo, encaminhamento de SPA e a versão do Node que o projeto pede), abre a porta na firewall quando pedes, instala o que falta (Node.js, Nginx, PHP, Docker), releases com rollback, deploy automático, variáveis de ambiente, logs. Acesso por domínio, subdomínio ou IP + porta. |
| **APIs protegidas** | Gateway com chaves, âmbitos, limites de pedidos e isolamento por utilizador. |
| **Bases de dados** | PostgreSQL e MariaDB (no sistema ou no Docker): uma página por base com tabelas, dados editáveis, estrutura, desenho de tabelas, consola SQL e utilizadores, mais dumps manuais (as cópias automáticas estão em **Backups**). |
| **Containers e serviços** | Docker, stacks Compose, **catálogo de 16 containers** prontos a instalar, eliminação e limpeza; serviços systemd, catálogo e atualizações do sistema. |
| **Domínios e SSL** | Domínio principal (Cloudflare ou wildcard), **Cloudflare Tunnel** para servidores sem IP público, links públicos temporários, subdomínios num passo, Let's Encrypt e wildcard. Mostra e encaminha os domínios dos proxies já instalados (Nginx, Nginx Proxy Manager, Traefik, Apache, Caddy, Cloudflare Tunnel). |
| **Rede e firewall** | UFW e firewalld, portas expostas, Fail2ban e uma **configuração recomendada** que analisa o servidor. |
| **Consola** | Terminal real e navegador de ficheiros estilo SFTP. |
| **Backups** | Cópias cifradas e incrementais para a nuvem, outro disco ou outro servidor, com chave de recuperação, restauro e teste de restauro (vê [Cópias de segurança](#cópias-de-segurança)). |
| **Definições** | Geral (incluindo o **idioma da interface**: Português de Portugal e do Brasil, English, Español, Français, Deutsch), aparência e marca, ecrã do servidor, **Atualizações do painel**, **Cópias do painel**, **Rede privada**, **Aplicação Vigil** (instalação e emparelhamento), Utilizadores e 2FA, Segurança e sessões, GitHub, auditoria e instalação. |

### Interface

Desenho inspirado nas orientações da Apple (vidro líquido na navegação, conteúdo claro de ler). A barra lateral recolhe-se aos ícones, abre ao passar o rato ou com o foco do teclado e pode ficar fixa.

### Idiomas

A interface existe em **inglês (por omissão), português (Portugal e Brasil), espanhol, francês e alemão**. O instalador pergunta o idioma e cada pessoa pode mudar no ecrã de entrada ou em **Definições → Geral**; a escolha fica guardada no navegador, onde é feita a tradução. Inglês e português cobrem o painel todo; nos outros idiomas, o que faltar aparece em inglês.

### Gráficos ao vivo

As curvas são suaves, com gradiente, grelha e eixos. Quando chega uma amostra nova a curva **desliza** para a esquerda e a ponta cresce, como num monitor em tempo real, sem recarregar nem piscar.

### Ajustes de desempenho e segurança

Perfis prontos (Equilibrado, Sites e APIs, Bases de dados, Segurança máxima), pesquisa, filtros e **valores editáveis com slider**. Cada ajuste mostra o valor atual e o recomendado, aplica-se sem reiniciar e reverte-se individualmente.

![Versão anterior: o separador Ajustes do servidor com a pontuação de otimização, os quatro perfis e os ajustes com sliders](../screenshots/02-ajustes.jpg)

### Firewall com configuração recomendada

Uma nota de A a D, o estado de cada camada (firewall, política, SSH, painel, Fail2ban, portas e kernel) e recomendações por categoria. O SSH é sempre garantido antes de ativar o bloqueio, e o painel recusa regras que te deixariam sem acesso.

![Versão anterior: a janela da configuração recomendada da firewall com a nota, o estado de cada camada e as regras recomendadas](../screenshots/04-firewall-recomendada.jpg)

### Consola: terminal e SFTP

Um terminal completo no navegador (cores, `vim`, `htop`, histórico), com **copiar e colar pelo botão direito**. Pede a tua palavra-passe, abre como root ou outro utilizador, fica na auditoria e fecha sozinho após 20 minutos sem teclas. O separador **Ficheiros** navega por todas as pastas, cria pastas, envia, descarrega, renomeia e apaga.

![Versão anterior: a consola do servidor com um terminal aberto numa máquina virtual de teste](../screenshots/10-consola.jpg)

![Versão anterior: o navegador de ficheiros do servidor com as pastas da raiz](../screenshots/11-ficheiros.jpg)

### Manutenção, tarefas agendadas, acessos SSH e disponibilidade

| | |
|---|---|
| ![Versão anterior: o separador Manutenção](../screenshots/05-manutencao.jpg) **Manutenção:** espaço por pasta e limpeza segura de caches, logs e imagens Docker. | ![Versão anterior: o separador Tarefas agendadas](../screenshots/06-tarefas.jpg) **Tarefas agendadas:** cron com horários em linguagem simples e log de cada execução. |
| ![Versão anterior: o separador Acessos SSH](../screenshots/07-acessos.jpg) **Acessos SSH:** utilizadores só com chave e desligar a entrada por palavra-passe com travões anti-bloqueio. | ![Versão anterior: o separador Disponibilidade](../screenshots/08-disponibilidade.jpg) **Disponibilidade:** monitor de sites e portas, com aviso por email ou Telegram (agora está em **Monitorização → Disponibilidade**; os outros três são separadores do **Servidor**). |

### Ligações e failover automático

*Rede → Ligações e failover* mostra o cabo, o Wi-Fi, a pen 4G/5G e o telemóvel por ordem de prioridade, e qual está em uso. A troca automática está desligada até a ligares.

- **Mudar a ordem** decide qual vem primeiro. O menu **⋯** de cada ligação define o nome, o tipo e quando a usar: pela ordem, só em último caso ou nunca.
- **Rapidez** pode ser rápida, equilibrada ou calma. **Opções avançadas** tem os valores exatos: segundos entre testes, falhas até trocar, testes certos até voltar, tempo máximo de resposta e endereços a testar.
- **Usar** escolhe uma ligação à mão, durante um tempo ou até mudares. Se ela falhar, o servidor passa na mesma à seguinte.
- **Simular uma falha** trata a ligação em uso como morta durante cerca de um minuto, sem desligar nada.
- **Procurar Wi-Fi** lista as redes à volta. As redes guardadas têm uma prioridade e voltam a ligar sozinhas.

**Pen 4G/5G.** As pens com página própria (por exemplo, Huawei HiLink) funcionam assim que são encaixadas. As outras precisam de `modemmanager` e `usb-modeswitch` no servidor, e do APN da operadora: *Dados móveis → Configurar* tem os habituais de Portugal e do Brasil, e aceita qualquer outro. O PIN fica num ficheiro que só o root lê. Se algo falhar, a página mostra em que passo parou: pen, SIM, rede, dados ou internet. **Limite** define um valor mensal e se, no fim, o painel avisa ou deixa de usar os dados móveis.

**Telemóvel.** Ativa a partilha de internet por USB no telemóvel e liga-o por cabo: aparece sozinho. Por Bluetooth, emparelha-o primeiro com o servidor.

Cada troca fica registada e, se quiseres, gera um alerta. As alterações pedem a palavra-passe e, se puderem cortar a ligação que estás a usar, são desfeitas sozinhas em 60 s se o painel não confirmar que continua acessível.

### Segurança do acesso ao painel

Em **Definições → Segurança e sessões** (cartão *Acesso ao painel*) escolhes como se chega ao painel: **Só por túnel SSH** (segurança máxima, a porta do painel, 8095 por omissão, não responde na rede) ou **Acesso direto permitido**. Uma rede privada configurada em **Definições → Rede privada** também abre o painel por essa rede, a não ser que desligues essa opção lá. A entrada é sempre pedida, as sessões aparecem listadas e podem ser terminadas, e a verificação em dois passos está disponível para todos os utilizadores.

![Versão anterior: Definições, Segurança e sessões, com as opções só por túnel SSH e acesso direto](../screenshots/09-acesso-painel.jpg)

### Tour guiado

O botão da bússola no topo abre um **tour completo**: o painel inteiro, cada página e subpágina e cada janela (assistentes, formulários, firewall, consola, log de operações), com destaque animado e explicação de cada botão, ícone e cor. Dentro de qualquer janela há um botão **?** que explica o que estás a ver.

![Versão anterior: um passo do tour guiado a destacar o indicador de CPU ao vivo na visão geral](../screenshots/12-tour.jpg)

## Configuração do projeto, bases de dados e ASP.NET

**Visão geral do projeto.** O separador *Resumo* de um projeto começa com um cartão *Operação do projeto*: a última publicação, o resultado do certificado na última auditoria do separador *Segurança* do projeto (sem fazer uma verificação nova) e há quanto tempo terminou a última cópia geral que inclui sites (com link para **Backups**).

**Variáveis (.env).** Cada projeto tem o separador **Ambiente**: adicionar uma variável, colar ou carregar um `.env`, gerar um segredo no servidor, apagar ou substituir. Também podes preenchê-lo no assistente de criação, antes da primeira publicação. O ficheiro fica no servidor (`shared/.env`, permissões 600, do utilizador isolado do projeto) e os valores nunca voltam ao navegador. Os builds só recebem os prefixos públicos de frontend (`VITE_`, `REACT_APP_`, `NEXT_PUBLIC_`, `NUXT_PUBLIC_`, `PUBLIC_`); tudo o que tenha esses prefixos é visível aos visitantes. `PORT`, `HOST`, `NODE_ENV`, `ASPNETCORE_URLS`, `PATH`, `HOME`, `LD_PRELOAD` e `LD_LIBRARY_PATH` são geridas pelo painel.

**Base de dados.** No mesmo separador, **Criar base de dados** prepara MariaDB ou PostgreSQL com uma conta própria e escreve `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DATABASE_URL` e `ConnectionStrings__Default`. Usa um prefixo (`TIM_`) para uma segunda base: as variáveis levam o prefixo (`TIM_DB_HOST`, …), a connection string passa a `ConnectionStrings__Tim` e o `DATABASE_URL` só é escrito para a base sem prefixo. **Importar .sql** aceita uma exportação `.sql` ou `.sql.gz`, ou um ficheiro SQL do repositório.

**ASP.NET.** Um repositório com um `.csproj` é publicado com `dotnet publish` e corre como serviço atrás do Nginx, sozinho ou ao lado de um frontend (`frontend/` + `backend/`). A aplicação escuta em `ASPNETCORE_URLS`, lê os segredos do ambiente (`ConnectionStrings__Default`) e a versão do SDK que o projeto pede é instalada se faltar.

**Projetos no mesmo servidor.** **Ligar a outro projeto** escreve no `.env` o endereço de outro projeto: usa o público para tudo o que corre no navegador e o interno `http://127.0.0.1:porta` só para pedidos feitos no servidor. **Testar ligações** verifica cada endereço e base a partir do servidor. **Servidor → Manutenção → Verificar ASP.NET** compila e arranca uma aplicação de ensaio para provar que o servidor está pronto.

**Passar um domínio que já está online para aqui.** 1. Cria o projeto e preenche o `.env`. 2. Cria a base de dados e importa os dados. 3. Publica e confirma. 4. Ativa o Cloudflare Tunnel e depois **Domínios e SSL → Registos fora do túnel → Passar para este servidor** nesse nome (**Incluir domínio principal** para o site principal). O registo anterior fica guardado e pode ser reposto. Não é preciso IP público nem portas abertas: os visitantes só chegam ao servidor através da Cloudflare.

## Cópias de segurança

Na página **Backups** (menu principal, em *Sistema*) ligas um ou vários destinos, tudo a partir do painel:

- **Nuvem:** em **Google Drive, Dropbox, OneDrive e Box** entras na página oficial do fornecedor e escolhes a pasta. Também há **MEGA, Amazon S3 e compatíveis, Backblaze B2, Nextcloud/WebDAV** e qualquer serviço do rclone.
- **Outro disco:** o painel mostra os discos do servidor, monta o que escolheres (volta a montar em cada arranque) e deixa escolher a pasta. Nunca formata discos.
- **Outro servidor:** por **SFTP**.

Escolhes o que entra (bases de dados, volumes, sites, configuração do Nginx, dados do painel e pastas), o horário e a retenção, ou fazes uma cópia na hora. Só vai o que mudou, comprimido e cifrado (restic). **Exporta a chave das cópias e guarda-a fora do servidor:** sem ela não há reposição. O painel não tem acesso a `/home` nem a `/root`.

O cartão de cada destino mostra o espaço: o tamanho das cópias deste servidor, quanto da conta está ocupado no total e quanto está livre. É lido com `rclone about` e `rclone size`, guardado durante uma hora e medido outra vez depois de cada cópia bem-sucedida, e o cartão avisa quando a conta passa dos 90% de ocupação. Uma nuvem lenta não faz falhar uma cópia: a primeira verificação do destino volta a tentar, e o restic espera até 5 minutos pelo rclone (o Google Drive pode demorar isso a listar uma pasta grande).

## Rede privada

Em **Definições → Rede privada** (grupo *Acesso e segurança*) ligas o servidor a uma rede privada entre os teus dispositivos: Tailscale (recomendado), NetBird, ZeroTier, a rede local, ou outra VPN (WireGuard, Headscale e assim por diante) com as suas gamas de endereços. Nada fica aberto à internet.

**Tailscale em quatro passos.**

1. Se quiseres, escreve um nome para este servidor na tailnet e carrega em **Iniciar sessão no Tailscale**. Faz o mesmo que `tailscale up` num terminal: o painel instala o Tailscale com o script oficial se faltar e mostra o link de início de sessão `login.tailscale.com/a/…` com um código QR.
2. Abre o link em qualquer dispositivo e inicia sessão com a tua conta Tailscale (Google, Microsoft, GitHub ou email). A página atualiza-se sozinha quando o servidor entra na tailnet.
3. Para HTTPS, liga **MagicDNS** e **HTTPS Certificates** na página **DNS** da consola de administração do Tailscale e depois liga **HTTPS na tailnet** (Tailscale Serve). **Abrir o painel** passa a mostrar `https://<host>.<tailnet>.ts.net`, acessível só dentro da tailnet.
4. Instala o Tailscale no telemóvel e no computador e entra na mesma tailnet.

Sem browser, usa antes uma chave de autenticação: cria-a em `login.tailscale.com` → **Settings → Keys** e cola-a em *Usar uma chave de autenticação (sem browser)*; a chave passa por um ficheiro que só o painel consegue ler, nunca pela linha de comandos. O instalador propõe o mesmo (`XDC_TAILSCALE_AUTHKEY`; `XDC_TAILSCALE=0` salta este passo), e um servidor instalado sem isso pode juntar-se mais tarde a partir desta página.

**O que passa pela rede privada.** O painel: depois de configurada uma rede, abre por ela, com login e verificação em dois passos; desliga essa opção para ficar só por túnel SSH. A app Vigil: só funciona por esta rede (vê [Aplicação Vigil](#aplicação-vigil)).

## Aplicação Vigil

Em **Definições → Aplicação Vigil** emparelhas este servidor com o [Vigil](https://github.com/X-Delta-Core/xdc-vigil.server), a app companheira para o computador e o telemóvel (um protótipo, em desenvolvimento). Só os administradores podem emparelhar dispositivos, e só com a verificação em dois passos ligada na sua conta.

1. **Instalar a app.** O emparelhamento começa por perguntar se o telemóvel já tem o Vigil. Se não tiver, a janela de instalação mostra um código QR que descarrega o APK de Android diretamente da versão mais recente do Vigil no GitHub (o ficheiro nunca passa pelo painel), e botões de transferência para Windows (`Vigil-Setup-x64.exe`) e macOS (`Vigil-macOS.dmg`). São protótipos sem assinatura: no Windows escolhe *Mais informações → Executar mesmo assim*; no macOS arrasta o Vigil para Aplicações e abre-o da primeira vez com o botão direito → *Abrir*. O iPhone chega numa fase posterior. Se ainda não houver nenhuma versão publicada, o painel di-lo em vez de mostrar links que não funcionam.
2. **Emparelhar um telemóvel.** Escreve a tua palavra-passe e o código de 6 dígitos da verificação em dois passos, escolhe o acesso do dispositivo (operador, ou administrador, que também pode abrir túneis temporários e autorizar computadores) e lê o código QR com o Vigil. Não escreves nenhum endereço: o código leva o endereço deste servidor na rede privada (vê abaixo). O código é de uso único e vale 120 segundos. Os dois ecrãs mostram depois o mesmo código de 6 dígitos, e aprovas no painel. Só o administrador que gerou o código o pode aprovar, e uma sessão aberta pelo Vigil não pode emparelhar mais dispositivos.
3. **Emparelhar um computador sem telemóvel.** Escolhe a opção do computador: depois das mesmas verificações, o painel mostra o código de emparelhamento em texto para copiar e colar na app Vigil do computador, válido durante 5 minutos, seguido da mesma aprovação de 6 dígitos.

**Rede privada.** O Vigil só chega a este painel pela [rede privada](#rede-privada) do servidor, e o telemóvel e o computador também têm de estar nela. O endereço que vai no código é o endereço deste servidor nessa rede (com Tailscale, `https://<host>.<tailnet>.ts.net` quando o HTTPS está ligado, senão `http://<100.x>:8095`), e o emparelhamento é recusado até a rede estar pronta. Os pedidos do Vigil vindos de qualquer outro sítio, incluindo a internet pública, são recusados mesmo assinados. A página da Aplicação Vigil mostra o estado da rede e tem um link para o separador *Rede privada*.

Os dispositivos emparelhados aparecem na mesma página e podem ser revogados de imediato; revogar um telemóvel revoga também os computadores que ele autorizou. **Tipo de máquina** define a imagem que o Vigil mostra para este servidor (Mac mini, iMac, portátil, mini PC, Raspberry Pi, NAS, VPS, nuvem e mais): o painel deteta-o a partir do que o sistema já expõe, nada sai da máquina, e podes corrigi-lo. Cada ação do Vigil fica na auditoria. O protocolo completo está em [vigil-pairing.md](../vigil-pairing.md) (em inglês).

**Diagnóstico de acesso.** O cartão *Diagnóstico de acesso* mostra o endereço privado deste servidor, o domínio publicado, se o conector da Cloudflare está a correr, se a janela de acesso está aberta, o último contacto autenticado e o último acesso recusado. *Endereço do túnel Vigil* define o domínio Cloudflare e o endereço (por omissão `vigil.<o teu domínio>`) do túnel temporário que um dispositivo de administrador pode abrir a partir da app (5 a 120 minutos; **Fechar agora** fecha-o antes), e se a app pede um código de 4 ou 6 dígitos ou o deixa opcional. O resumo que a app mostra inclui, por projeto, a última publicação e o estado do último reinício, e o separador *Resumo* de cada projeto tem um atalho *Diagnóstico Vigil* para esta página.

## Domínios, proxies e firewall

Em **Domínios e SSL → Neste servidor** aparecem os domínios que o servidor já serve através de Nginx, Nginx Proxy Manager, Traefik, Apache, Caddy ou túnel Cloudflare, com o destino, a pasta no servidor, o certificado e o estado do DNS. **Encaminhar domínio** liga um domínio a um container, a uma porta, a uma pasta ou a outro endereço, pelo Nginx do sistema ou pelo Nginx Proxy Manager (com a conta dele ligada; a palavra-passe fica cifrada). Apache, Caddy e túneis criados fora do painel são só de leitura.

Em **Rede e firewall → Firewall**, «Quem pode aceder a cada serviço» mostra cada porta em uso e deixa abri-la a todos, só à rede local, só ao teu endereço ou fechá-la. O SSH e o teu acesso ao painel nunca são cortados. Portas publicadas pelo Docker passam por cima da firewall e são assinaladas.

## Adaptação ao servidor

Em **Servidor → Hardware** o painel mostra o que reconheceu (distribuição, máquina virtual ou física, Docker, proxy, firewall, sensores, monitor) e o que falta. Em Mac Intel com chip T2 (por exemplo o Mac mini 2018) é preciso, no macOS Recuperação, permitir o arranque externo e reduzir o Arranque seguro; o Wi-Fi, o Bluetooth, o som e as ventoinhas podem precisar do projeto [t2linux](https://t2linux.org). O instalador bloqueia a suspensão em computadores sem bateria.

Se o servidor não tiver IPv4 público numa placa de rede (atrás de um router), o painel pergunta a `https://1.1.1.1/cdn-cgi/trace` qual é o seu endereço público. Define `XDC_NO_PUBLIC_LOOKUP=1` ou `XDC_PUBLIC_IPS` para o evitar.

## Ecrã de estado no monitor do servidor

Com um monitor ligado diretamente ao servidor aparece, em cada arranque e sem iniciar sessão, uma página gráfica em ecrã inteiro com o mesmo visual do painel: **o logótipo e o nome que definiste no painel**, relógio, CPU, memória, disco e rede com gráficos, saúde do sistema, discos, processos, sites e monitores, serviços, avisos, cópias e como aceder ao painel. É uma página só de leitura que acompanha os dados ao vivo de 2 em 2 segundos e se ajusta a qualquer resolução (de 1366×768 a 4K). Por omissão roda por três páginas (visão geral, gráficos e detalhe, e visitas com sensores e armazenamento); em **Definições → Ecrã do servidor** escolhes as páginas, o tema, o idioma e a rotação. Corre num Chromium em modo quiosque (compositor `cage`), ambos instalados pelo instalador; se a distribuição não tiver Chromium, usa a consola de texto. A página é servida só em `127.0.0.1:8096`, nunca na rede. Sem ambiente gráfico ocupa o tty1 (`Alt+F2` abre o início de sessão); com ambiente gráfico usa o tty11 (`Ctrl+Alt+F1` ou `F2` volta ao ambiente gráfico). `sudo xdc-screen enable [auto|browser|text|window]`, `disable` ou `status`; `enable window` abre antes uma janela depois de iniciar sessão; `enable text` força a consola de texto; para instalar sem ele, `XDC_SCREEN=0`. `sudo xdc-screen fit` enquadra o monitor ligado (corre sozinho quando ligas ou trocas um monitor). Opções em `/etc/xdc-panel/panel.env`: `XDC_SCREEN_THEME` (azul, indigo, esmeralda, ambar, rubi, claro), `XDC_KIOSK_SCALE` e `XDC_KIOSK_FLAGS`.

## Cópias do painel

Em **Definições → Cópias do painel** crias, descarregas e restauras cópias da base de dados do painel (contas, definições, projetos, domínios), da chave de cifra, da marca e, se quiseres, dos ficheiros partilhados dos sites (ficheiros com mais de 200 MB ficam de fora). Podes protegê-las com palavra-passe (cifradas, mínimo 8 caracteres). É criada uma cópia automática antes de cada atualização do painel e ficam as 8 mais recentes. Não são as cópias do código do painel descritas abaixo.

## Atualizações do painel

O painel verifica o repositório público em segundo plano: a cada 5 minutos sem conta, a cada 30 segundos com uma conta GitHub ligada (usa ETag para poupar o limite do GitHub). Se desligares *Verificar automaticamente e notificar*, passa a valer o intervalo escolhido em *Verificar a cada*. Quando há novidades aparece **Atualização do painel disponível**, com a lista do que mudou, e nada é instalado sem a tua aprovação, a não ser que ligues a instalação automática (abaixo). Ao aceitares:

1. confirma que há pelo menos 128 MiB livres na pasta de dados e na pasta do painel;
2. descarrega o commit exato e **recusa-o se faltarem as assinaturas do autor**, sem tocar em nada do que está a correr;
3. faz uma cópia dos dados do painel (as **Cópias do painel** acima); **se não conseguir fazê-la, a atualização é cancelada**;
4. faz uma cópia de segurança do código, mantendo as 3 cópias de código mais recentes, e substitui só `server/`, `web/`, `scripts/`, `requirements.txt` e os ficheiros de licença e documentação;
5. instala dependências novas, testa o arranque, reinicia, e **se algo falhar repõe a cópia do código sozinho**.

**Dados, sites, domínios, bases de dados e definições nunca são tocados.** Em *Definições → Atualizações do painel* podes repor uma versão anterior com um clique ou, no servidor, correr outra vez o comando de instalação, que faz o mesmo. A mesma página define a origem das atualizações:

- **Commits da branch** (por omissão): acompanha a branch que indicares, `main` por omissão; cada commit aceite é uma versão nova.
- **Versões estáveis do GitHub**: acompanha a versão publicada mais recente do GitHub (nem rascunho nem pré-lançamento) cuja tag tem a forma `vX.Y.Z` e instala o commit dessa tag.

*Instalar automaticamente* é opcional e vem desligado: quando ligado, uma atualização à frente da versão instalada é instalada pelo próprio painel (só num servidor Linux com o painel como serviço systemd), uma vez por versão e sem as versões que recusaste. O número da versão aparece no rodapé e em *Definições → Atualizações do painel*. A atualização pelo painel não altera o serviço systemd nem o `panel.env`; se uma versão mudar isso, o [CHANGELOG](CHANGELOG.md) avisa e basta correr o comando de instalação outra vez.

## Configuração

Ficheiro `/etc/xdc-panel/panel.env` (depois: `sudo systemctl restart xdc-panel`):

| Variável | Predefinição | Descrição |
|---|---|---|
| `XDC_PORT` | `8095` | Porta do painel. |
| `XDC_BIND` | `0.0.0.0` | Endereço de escuta. O acesso real é controlado em Definições → Segurança e sessões (por omissão, só túnel SSH). |
| `XDC_LANG` | `en` | Idioma por omissão do painel e do ecrã do servidor (`en`, `pt`, `pt-br`, `es`, `fr`, `de`); definido pelo instalador. |
| `XDC_CONSOLE_USER` | `xdcadmin` | Conta Linux usada pelo terminal do painel (sem palavra-passe nem chave SSH). |
| `XDC_BROWSE_ROOTS` | — | Pastas oferecidas pelo navegador de pastas do painel, separadas por `:`. |
| `XDC_ORIGIN` / `XDC_SECURE_COOKIE` | — / `0` | Para publicar atrás de HTTPS (`scripts/nginx-panel.conf.example`). |
| `XDC_DATA` | `/var/lib/xdc-panel` | Dados do painel (0700). |
| `XDC_SITES`, `XDC_APIS`, `XDC_WWW`, `XDC_STACKS` | `/srv/xdc/…` | Pastas geridas. |
| `XDC_PUBLIC_IPS` | detetado | IP público (lista separada por vírgulas), se estiver atrás de NAT. |
| `XDC_TRUSTED_PROXY` | — | `cloudflare` quando o painel está atrás de um Cloudflare Tunnel nesta máquina: usa o `CF-Connecting-IP` como endereço do visitante (só nos pedidos que vêm desta máquina). |
| `XDC_CF_ACCESS_TEAM` / `XDC_CF_ACCESS_AUD` / `XDC_CF_ACCESS_USERS` | — | Entrar pelo **Cloudflare Access**: o painel verifica o token assinado pela Cloudflare (assinatura, emissor, aplicação e validade) e abre a sessão do utilizador do painel associado ao email (`email=utilizador,*=utilizador`). Desligado se faltar alguma das três. |
| `XDC_ORIGIN` | — | Pode ter várias origens separadas por vírgula (por exemplo o endereço público e `http://127.0.0.1:8095`). |
| `XDC_SCREEN_SERVICES` | lista por omissão | Serviços do ecrã do monitor, agrupados: `E-mail=postfix+dovecot,Tunnel=cloudflared`. As unidades com falha aparecem sempre. |
| `XDC_SCREEN_DISK_LABELS` / `XDC_SCREEN_MAX_SITES` | — / 30 | Nomes dos pontos de montagem (`/srv/nas=NAS`) e quantos domínios o ecrã verifica. |
| `XDC_SCREEN_BACKUPS` / `XDC_SCREEN_TRAFFIC` | — | Ficheiros JSON escritos pelos teus scripts: cópias feitas fora do painel, e visitas, eventos de segurança, fila de e-mail e saúde dos discos. A terceira página do monitor (visitas, sensores, armazenamento) lê os logs do Nginx, a não ser que `XDC_SCREEN_TRAFFIC` esteja definido. |

## Segurança

- Por omissão só responde por **túnel SSH**; o acesso direto é opcional e exige a tua palavra-passe, e uma rede privada (Tailscale e outras) também o pode abrir.
- Cookie HttpOnly, CSRF, tentativas limitadas, 2FA e funções (admin, operador, só leitura). Consola, ficheiros do servidor e reinício só para administradores.
- Comandos sempre com lista de argumentos (nunca shell) e operações por uma fila auditada. Em *Definições → Auditoria* exportas o registo completo (CSV) para guardar fora do servidor.
- Lista de alterações por versão em [CHANGELOG.md](CHANGELOG.md).
- Sites e APIs correm com utilizadores de sistema isolados; builds nunca correm como root.
- Tokens, palavras-passe SMTP e segredos 2FA cifrados em repouso; a chave fica fora da base de dados.
- Erros de operações explicados com a causa real e o que fazer.

<br/>

<img src="../assets/v1/footer-pt.svg" width="100%" alt="XDC Keel, da X Delta Core. Faro, Portugal. XDC Source-Available License 1.0."/>

<p align="center"><sub><a href="README.md">Voltar ao README</a> · © 2026 X Delta Core</sub></p>
