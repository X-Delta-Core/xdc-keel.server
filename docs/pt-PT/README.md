<p align="center"><a href="../../README.md"><img src="../assets/v1/lang-en-off.svg" height="34" alt="English"/></a>&nbsp;<img src="../assets/v1/lang-pt-on.svg" height="34" alt="Português (current)"/>&nbsp;<a href="../pt-BR/README.md"><img src="../assets/v1/lang-br-off.svg" height="34" alt="Português (Brasil)"/></a>&nbsp;<a href="../es/README.md"><img src="../assets/v1/lang-es-off.svg" height="34" alt="Español"/></a>&nbsp;<a href="../fr/README.md"><img src="../assets/v1/lang-fr-off.svg" height="34" alt="Français"/></a>&nbsp;<a href="../de/README.md"><img src="../assets/v1/lang-de-off.svg" height="34" alt="Deutsch"/></a></p>

<div align="center">

<img src="../assets/v1/header-pt.svg" width="100%" alt="XDC Keel — painel de gestão para servidores Linux, instalado na própria máquina. Nunca altera nada sem a tua confirmação."/>

<br/><br/>

<a href="#instalar"><img src="../assets/v1/btn-install-pt.svg" height="46" alt="Instalar"/></a>&nbsp;
<a href="#funcionalidades-em-movimento"><img src="../assets/v1/btn-features-pt.svg" height="46" alt="Funcionalidades"/></a>&nbsp;
<a href="#modelo-de-seguranca"><img src="../assets/v1/btn-security-pt.svg" height="46" alt="Segurança"/></a>

</div>

> **Estado: versão 0.9.4 (fase 0.x).** Já funciona e é usado, mas ainda evolui depressa e pode mudar entre versões. A 1.0 chega quando o instalador e as atualizações estiverem validados em várias distribuições. O que mudou em cada versão está no [CHANGELOG](CHANGELOG.md).
>
> **Nome novo.** XDC Keel é o novo nome do XDC Control, e o repositório chama-se agora [`X-Delta-Core/xdc-keel.server`](https://github.com/X-Delta-Core/xdc-keel.server); o endereço antigo `xdc-dash.server` reencaminha para aqui. O serviço (`xdc-panel`), as pastas (`/opt/xdc-panel`, `/var/lib/xdc-panel`, `/etc/xdc-panel`) e todos os comandos abaixo mantêm os nomes. As instalações existentes não precisam de nada: passam sozinhas para o endereço novo na próxima atualização.

<a name="o-que-e"></a>
<img src="../assets/v1/sec-01-pt.svg" width="100%" alt="01 — O que é"/>

**O XDC Keel é um painel de gestão para um servidor Linux, instalado nesse mesmo servidor.** Mostra a máquina em tempo real, publica sites e aplicações diretamente a partir do GitHub, gere domínios e HTTPS, bases de dados, containers e a firewall, faz cópias de segurança de tudo e abre um terminal e um navegador de ficheiros no browser. Corre como um único serviço leve na máquina que gere, por omissão só abre por túnel SSH e nunca altera nada sem a tua confirmação.

É para quem tem o seu próprio servidor Linux, seja um VPS alugado ou uma máquina em casa ou no escritório atrás de um router, e quer um só sítio para o acompanhar, publicar nele e mantê-lo seguro, sem o entregar a um serviço externo.

<a name="funcionalidades-em-movimento"></a>
<img src="../assets/v1/sec-02-pt.svg" width="100%" alt="02 — Funcionalidades em movimento"/>

<sub>Gravado numa instância local de desenvolvimento, só com dados de demonstração: o nome da máquina, os endereços e as contas são trocados por valores de demonstração, e o nome da marca está definido como XDC Keel nas Definições. Essa instância corre em Windows, por isso as funções que precisam de Linux (motor de firewall, Docker, terminal) mostram o estado vazio. A interface gravada está em inglês.</sub>

<img src="../assets/v1/flow-install-pt.svg" width="100%" alt="01 — Instalação e primeiro acesso. O instalador corre no servidor; a primeira visita cria o administrador com a chave de instalação. Instalador reproduzido, acesso gravado."/>

<img src="../assets/v1/flows/installer.gif" width="100%" alt="Reprodução do instalador: o comando curl corre o install.sh, escolhe-se o idioma e aparecem as etapas: preparar o sistema, obter o repositório, instalar as dependências Python, criar a conta da consola, aplicar as otimizações seguras, iniciar o serviço e preparar o ecrã de estado, acabando com ALL SET — DASHBOARD RUNNING, o comando do túnel SSH, o endereço a abrir e a chave de instalação."/>
<sub>O instalador corre num servidor Linux, por isso esta parte é uma reprodução e não uma gravação do ecrã: o <code>docs/brand/tools/record_installer.py</code> desenha um terminal com as mensagens que o <code>scripts/install.sh</code> escreve numa primeira instalação (em inglês, o idioma por omissão) e recusa gerar o GIF se o script deixar de as escrever. A saída dos gestores de pacotes entre etapas fica de fora; utilizador, endereço e chave de instalação são valores de demonstração.</sub>

<img src="../assets/v1/flows/first-login.gif" width="100%" alt="Primeiro acesso: o ecrã de instalação pede um nome de utilizador, a palavra-passe duas vezes e a chave de instalação, cria o administrador e abre a visão geral."/>

<img src="../assets/v1/flow-overview-pt.svg" width="100%" alt="02 — Visão geral e monitorização. Gráficos de CPU, memória, disco e rede ao vivo, que deslizam a cada nova amostra."/>

<img src="../assets/v1/flows/overview-monitoring.gif" width="100%" alt="Visão geral: cartões de CPU, memória, disco, rede, swap e sites com gráficos ao vivo, o intervalo mudado para uma hora e, mais abaixo, os painéis de processador, memória, tráfego de rede, disco e servidor pronto."/>

<img src="../assets/v1/flow-deploy-pt.svg" width="100%" alt="03 — Deploy a partir do GitHub. Cola um repositório, confirma o acesso, o painel deteta a stack e escolhes como se acede."/>

<img src="../assets/v1/flows/deploy-github.gif" width="100%" alt="Assistente de novo projeto: um repositório público do GitHub é colado e verificado, o painel deteta um site HTML estático, o projeto recebe um nome, escolhe-se o acesso por IP e porta do servidor e mostram-se os passos de execução e revisão. A gravação para antes de criar o projeto."/>

<img src="../assets/v1/flow-domains-pt.svg" width="100%" alt="04 — Domínios e HTTPS. Domínios principais, certificados, os domínios já servidos no servidor e o guia do token Cloudflare."/>

<img src="../assets/v1/flows/domains-https.gif" width="100%" alt="Domínios e SSL: os separadores Neste servidor, Certificados e Domínios principais, a janela Ligar domínio principal com Cloudflare ou outro fornecedor de DNS, e o guia que explica como criar o token da Cloudflare."/>

<img src="../assets/v1/flow-firewall-pt.svg" width="100%" alt="05 — Firewall e Docker. Nota de proteção, superfície exposta e ações recomendadas; o Docker instala-se pelo painel."/>

<img src="../assets/v1/flows/firewall-docker.gif" width="100%" alt="Rede e firewall: nota de proteção, estado da firewall, portas públicas e ligações, depois as ações recomendadas, a superfície exposta, as origens mais ativas e os bloqueios; a página Containers propõe instalar o Docker."/>

<img src="../assets/v1/flow-console-pt.svg" width="100%" alt="06 — Terminal web e ficheiros. Um terminal real e um navegador de ficheiros no browser, só para administradores, auditados. Capturas da 0.9."/>

<table><tr>
<td width="50%"><img src="../screenshots/10-consola.jpg" width="100%" alt="Versão anterior: a consola do servidor com um terminal aberto numa máquina virtual de teste"/></td>
<td width="50%"><img src="../screenshots/11-ficheiros.jpg" width="100%" alt="Versão anterior: o navegador de ficheiros do servidor com as pastas da raiz"/></td>
</tr></table>
<sub>O terminal e o navegador de ficheiros precisam de Linux, por isso aparecem em capturas tiradas numa máquina virtual de teste.</sub>

<img src="../assets/v1/flow-backups-pt.svg" width="100%" alt="07 — Backups. Motor de cópias, tarefas automáticas e destinos: um disco local, outro servidor ou a nuvem."/>

<img src="../assets/v1/flows/backups.gif" width="100%" alt="Backups: estado da proteção, o motor restic e rclone, tarefas automáticas, destinos, recuperação com uma chave existente, dumps de bases de dados e o teste de restauro automático, e por fim a janela para escolher um destino local, outro servidor ou a nuvem."/>

<a name="tudo-o-que-gere"></a>
<img src="../assets/v1/sec-03-pt.svg" width="100%" alt="03 — Tudo o que gere"/>

<p>
<img src="../assets/v1/feat-overview-pt.svg" width="49%" alt="Visão geral e monitorização: CPU, memória, disco, rede e carga em gráficos ao vivo, alertas e visitas."/>
<img src="../assets/v1/feat-server-pt.svg" width="49%" alt="Servidor: processos, hardware, perfis de ajuste, manutenção, tarefas agendadas, acessos SSH e disponibilidade."/>
</p>
<p>
<img src="../assets/v1/feat-sites-pt.svg" width="49%" alt="Sites e aplicações: estáticos, Node.js, PHP, Python, Docker e ASP.NET a partir do GitHub, com rollback."/>
<img src="../assets/v1/feat-apis-pt.svg" width="49%" alt="APIs protegidas: gateway com chaves, âmbitos, limites de pedidos e isolamento por utilizador."/>
</p>
<p>
<img src="../assets/v1/feat-db-pt.svg" width="49%" alt="Bases de dados: PostgreSQL e MariaDB com tabelas, consola SQL, utilizadores e backups agendados."/>
<img src="../assets/v1/feat-containers-pt.svg" width="49%" alt="Containers e serviços: Docker, stacks Compose, um catálogo de containers prontos e serviços systemd."/>
</p>
<p>
<img src="../assets/v1/feat-domains-pt.svg" width="49%" alt="Domínios e SSL: Cloudflare ou wildcard, Cloudflare Tunnel, subdomínios num passo e Let's Encrypt."/>
<img src="../assets/v1/feat-network-pt.svg" width="49%" alt="Rede e firewall: UFW e firewalld, portas expostas, Fail2ban e uma configuração recomendada."/>
</p>
<p>
<img src="../assets/v1/feat-console-pt.svg" width="49%" alt="Consola: um terminal real e um navegador de ficheiros tipo SFTP, auditado, só para administradores."/>
<img src="../assets/v1/feat-backups-pt.svg" width="49%" alt="Backups: cópias cifradas e incrementais com restic para a nuvem, outro disco ou outro servidor."/>
</p>

Cada área, com as opções, limites e capturas, está no **[guia completo](GUIA.md)**: chegar a um servidor sem IP público, Cloudflare Tunnel e as permissões do token, variáveis e bases de dados dos projetos, ASP.NET, o ecrã de estado no monitor do servidor, as cópias do painel e as definições do `panel.env`.

| Documento | O que tem |
|---|---|
| **[Guia](GUIA.md)** | Cada área do painel, a configuração e os comandos |
| **[Arquitetura](arquitetura.md)** | Componentes, fluxo de pedidos, dados, segurança e assinaturas, atualizações do painel, túneis e o protocolo de emparelhamento do [Vigil](https://github.com/X-Delta-Core/xdc-vigil.server), com diagramas |
| **[E-mail automático](mail.md)** | Envio de e-mail dos teus sites a partir do painel: API com chaves por site, fila com repetições, assistente de envio gratuito (Brevo, Mailjet, Resend, Gmail ou o teu SMTP), DKIM, verificador de entregabilidade e lista de supressão |
| **[Design system](design-system.md)** | Cor, tipografia, forma, componentes, ícones, estados e movimento, tirados do código da interface |
| **[Requisitos de produto](prd.md)** | Problema, utilizadores, objetivos, funcionalidades por área, requisitos não funcionais, métricas e roadmap |
| **[Protocolo de emparelhamento do Vigil](../vigil-pairing.md)** | O contrato entre o painel e a app [Vigil](https://github.com/X-Delta-Core/xdc-vigil.server), em inglês: oferta por QR, reclamação, confirmação de 6 dígitos, pedidos assinados e a API dos dispositivos |
| **[Changelog](CHANGELOG.md)** · **[Contribuir](CONTRIBUTING.md)** | Todas as versões desde a 0.1.0 · como propor uma melhoria |
| **[Política de segurança](SECURITY.md)** | Como comunicar uma vulnerabilidade em privado, o que acontece a seguir e o que está abrangido |

<a name="requisitos"></a>
<img src="../assets/v1/sec-04-pt.svg" width="100%" alt="04 — Requisitos"/>

| Requisito | Detalhe |
|---|---|
| **Sistema** | Um servidor Linux com **systemd** |
| **Python** | **3.11 ou superior** |
| **Acesso** | Um utilizador com `sudo`, e SSH do teu computador para o servidor |
| **Validado em** | **Ubuntu Server 24.04**, numa máquina virtual e nos testes automáticos do GitHub |
| **Preparado, ainda não validado** | Debian, Fedora, RHEL, Rocky, Alma, Arch e Alpine. Se tentares, diz-nos como correu |
| **Contas** | Nenhuma. O repositório é público; um token de leitura só é preciso num espelho ou fork privado ([guia](GUIA.md#criar-o-token-de-leitura-só-para-repositórios-privados)) |

<a name="instalar"></a>
<img src="../assets/v1/sec-05-pt.svg" width="100%" alt="05 — Instalar"/>

Corre no servidor:

```bash
curl -fsSL https://raw.githubusercontent.com/X-Delta-Core/xdc-keel.server/main/scripts/install.sh | sudo bash
```

O instalador instala as dependências, cria o ambiente Python, regista o serviço `xdc-panel`, cria a **conta Linux da consola** (`xdcadmin`, com sudo, sem palavra-passe e sem login por SSH), aplica as otimizações seguras do sistema e confirma que o painel responde. Também propõe ligar o servidor ao Tailscale, a sua rede privada: pede uma chave de autenticação, ou lê `XDC_TAILSCALE_AUTHKEY`, e `XDC_TAILSCALE=0` salta este passo. O servidor também se pode juntar mais tarde a partir do painel, iniciando sessão no Tailscale no browser. Se algo falhar numa atualização, **repõe sozinho a versão anterior**. No fim aparece **«TUDO PRONTO — DASHBOARD ATIVO»** (em inglês, «ALL SET — DASHBOARD RUNNING») com a versão instalada, o comando de Port Forwarding já preenchido (utilizador e IP do servidor), o endereço a abrir e a **chave de instalação**.

Opções como fixar um commit, dispensar as otimizações do sistema ou escolher outra porta estão nos [comandos úteis](GUIA.md#comandos-úteis).

<a name="primeiros-passos"></a>
<img src="../assets/v1/sec-06-pt.svg" width="100%" alt="06 — Primeiros passos"/>

1. **Abre o túnel.** No teu computador, num terminal que deixas aberto:

   ```bash
   ssh -L 8095:127.0.0.1:8095 UTILIZADOR@IP-DO-SERVIDOR
   ```

2. **Cria o administrador.** Abre **http://127.0.0.1:8095**, cola a chave de instalação e escolhe o nome de utilizador e a palavra-passe. A chave deixa de existir e esse ecrã não volta a aparecer. Para a ver antes de criares o administrador: `sudo cat /var/lib/xdc-panel/setup-token`.
3. **Faz o tour.** O botão da bússola no topo explica cada página e janela; dentro de qualquer janela, o botão **?** explica o que estás a ver.
4. **Completa a lista.** **Servidor pronto** mostra o que ainda falta, como a verificação em dois passos no painel, um canal de alertas testado e a chave de recuperação das cópias guardada.
5. **Publica um primeiro projeto.** **Sites e aplicações → Novo projeto**, cola um repositório do GitHub e segue o assistente (vê a gravação acima).
6. **Chega lá de qualquer sítio.** Sem IP público, usa Tailscale, um link público temporário ou o Cloudflare Tunnel ([guia](GUIA.md#aceder-ao-servidor-de-qualquer-lugar)).

Preferes abrir o painel sem túnel? Em **Definições → Segurança → Acesso ao painel** escolhe *Acesso direto* (pede a tua palavra-passe). O login é sempre pedido; recomenda-se HTTPS e restringir o teu IP na firewall. Ou configura uma rede privada em **Definições → Rede privada** (recomenda-se o Tailscale): o painel passa a abrir também por ela, com login e verificação em dois passos.

<a name="modelo-de-seguranca"></a>
<img src="../assets/v1/sec-07-pt.svg" width="100%" alt="07 — Modelo de segurança"/>

**Vive no teu servidor.** O XDC Keel corre como um serviço na máquina que gere. Não há serviço externo nem conta para criar: o painel, os dados (`/var/lib/xdc-panel`, permissões 0700) e as definições (`/etc/xdc-panel/panel.env`) ficam no servidor.

**Por omissão só abre por túnel SSH.** A porta 8095 não responde na rede até escolheres *Acesso direto* em **Definições → Segurança**, que pede a tua palavra-passe. Com uma rede privada configurada em **Definições → Rede privada**, o painel também abre por essa rede, com login e verificação em dois passos, a não ser que desligues essa opção.

**Nunca altera nada sem a tua confirmação.** Cada operação passa por uma fila auditada, qualquer ação perigosa pede confirmação e os comandos correm sempre como lista de argumentos, nunca através de uma shell. O registo de auditoria exporta-se (CSV) para guardar fora do servidor.

| Camada | O que a protege |
|---|---|
| Entrada | Cookie HttpOnly, proteção CSRF, tentativas limitadas, verificação em dois passos e funções (admin, operador, só leitura); as sessões aparecem numa lista e podem ser terminadas |
| Consola | Só administradores; pede a tua palavra-passe, fica na auditoria e fecha sozinha após 20 minutos sem teclas |
| Sites e APIs | Cada um corre com um utilizador de sistema isolado; os builds nunca correm como root |
| Segredos | Tokens, palavras-passe SMTP e segredos 2FA cifrados em repouso, com a chave fora da base de dados; os valores do `.env` nunca voltam ao navegador |
| Firewall | O SSH é garantido antes de ativar o bloqueio, e o painel recusa regras que te deixariam sem acesso |
| Atualizações | O commit exato é recusado se faltarem as assinaturas do autor; se algo falhar depois de instalar, a versão anterior é reposta sozinha |

Encontraste uma vulnerabilidade? Não abras uma issue pública: escreve ao autor por mensagem privada no GitHub ([@Leonwardo](https://github.com/Leonwardo)) ou segue a [política de segurança](SECURITY.md).

<a name="atualizar-e-desinstalar"></a>
<img src="../assets/v1/sec-08-pt.svg" width="100%" alt="08 — Atualizar e desinstalar"/>

**Pelo painel.** O painel verifica o repositório público em segundo plano, a cada 5 minutos sem conta ou a cada 30 segundos com uma conta GitHub ligada. Quando há commits novos aparece **Atualização do painel disponível**, com a lista do que mudou. Ao aceitares, descarrega o commit exato e confere as assinaturas, faz cópia dos dados e do código do painel, substitui só `server/`, `web/`, `scripts/` e os ficheiros de licença e documentação, testa o arranque e reinicia. **Dados, sites, domínios, bases de dados e definições não são tocados.** Em **Definições → Atualizações do painel** escolhes o canal, podes exigir assinaturas verificadas pelo GitHub e repor uma versão anterior com um clique. Antes de cada atualização é feita uma cópia do painel, e ficam as 8 mais recentes.

**No servidor.** Correr outra vez o comando de instalação faz o mesmo e mantém tudo intacto.

| Situação | Comando |
|---|---|
| Instalar ou atualizar | `curl -fsSL https://raw.githubusercontent.com/X-Delta-Core/xdc-keel.server/main/scripts/install.sh \| sudo bash` |
| Remover o painel, manter dados e sites | `curl -fsSL …/install.sh \| sudo bash -s -- --uninstall` |
| **Remover tudo** (o servidor volta ao estado anterior) | `curl -fsSL …/install.sh \| sudo bash -s -- --uninstall --purge` |

`…/install.sh` é o endereço completo do primeiro comando. Com o painel instalado também podes usar o ficheiro local: `sudo bash /opt/xdc-panel/scripts/install.sh --uninstall --purge`.

O `--purge` apaga o painel, os dados, os sites e APIs que ele publicou (serviços, vhosts do Nginx, containers `xdc-*`), as contas `xdc-*` e `xdcadmin`, e as regras de cron, sudo, SSH, Fail2ban e os ajustes de kernel que escreveu. Ficam os pacotes (Nginx, Docker, PHP, Node…) e a firewall; para repor a firewall: `sudo ufw reset`.

<a name="perguntas-frequentes"></a>
<img src="../assets/v1/sec-09-pt.svg" width="100%" alt="09 — Perguntas frequentes"/>

<details>
<summary><b>O servidor precisa de IP público?</b></summary>

Não. Um servidor atrás de um router ou de CGNAT fica acessível por Tailscale, por um link público temporário (sem conta, domínio nem portas abertas) ou pelo Cloudflare Tunnel com o teu domínio. O painel mostra todos os endereços de cada projeto e quem os consegue abrir. Vê [Aceder ao servidor de qualquer lugar](GUIA.md#aceder-ao-servidor-de-qualquer-lugar).
</details>

<details>
<summary><b>Mexe nos sites e containers que já tenho no servidor?</b></summary>

Mostra o que já corre: aplicações Docker e os domínios servidos por Nginx, Nginx Proxy Manager, Traefik, Apache, Caddy ou um túnel Cloudflare. Pode ligar uma aplicação Docker Compose existente ao Git e encaminhar domínios pelo Nginx do sistema ou pelo Nginx Proxy Manager; Apache, Caddy e túneis criados fora do painel são só lidos. As atualizações do painel nunca tocam em dados, sites, domínios, bases de dados nem definições.
</details>

<details>
<summary><b>E se uma atualização correr mal?</b></summary>

A atualização testa o arranque depois de instalar; se algo falhar, a versão anterior é reposta sozinha. Também podes voltar atrás com um clique em **Definições → Atualizações do painel**, ou restaurar uma das cópias do painel feitas antes de cada atualização.
</details>

<details>
<summary><b>Que distribuições são suportadas?</b></summary>

Está validado em Ubuntu Server 24.04. O instalador também prepara Debian, Fedora, RHEL, Rocky, Alma, Arch e Alpine, que ainda não foram validadas.
</details>

<details>
<summary><b>Em que idiomas está a interface?</b></summary>

Inglês (por omissão), português de Portugal e do Brasil, espanhol, francês e alemão. Inglês e português cobrem o painel todo; nos outros idiomas, o que faltar aparece em inglês. Cada pessoa escolhe no ecrã de entrada ou em **Definições → Geral**.
</details>

<details>
<summary><b>Posso corrê-lo em Windows ou macOS?</b></summary>

Só para desenvolvimento. No Windows o painel mostra dados reais do computador, e as operações de Linux (consola, firewall, cron…) ficam indisponíveis. Vê [Contribuir](CONTRIBUTING.md#desenvolvimento).
</details>

<details>
<summary><b>Porque é que os comandos ainda dizem <code>xdc-panel</code>?</b></summary>

XDC Keel é o novo nome do XDC Control. O repositório passou a chamar-se `xdc-keel.server` (o endereço antigo reencaminha), mas o serviço, as pastas e os comandos mantêm os nomes para que as instalações e scripts existentes continuem a funcionar.
</details>

<details>
<summary><b>É open source?</b></summary>

Não. O código é público para ler e grátis para usar, incluindo dentro de uma empresa, sob a XDC Source-Available License 1.0; não pode ser modificado, revendido, redistribuído nem oferecido como serviço. Vê [Licença](#licenca).
</details>

<a name="vigil"></a>
<img src="../assets/v1/sec-10-pt.svg" width="100%" alt="10 — Vigil, em desenvolvimento"/>

<a href="https://github.com/X-Delta-Core/xdc-vigil.server"><img src="../assets/v1/vigil-pt.svg" width="100%" alt="Vigil — app desktop e mobile, em desenvolvimento. A app companheira do XDC Keel: os servidores sempre à vista no macOS, Windows e Android, com iOS mais tarde, por um canal cifrado."/></a>

**[Vigil](https://github.com/X-Delta-Core/xdc-vigil.server) (em desenvolvimento)** é a app companheira do XDC Keel: uma vista discreta de todos os servidores no computador e uma app no telemóvel com estado, alertas e ações rápidas. Em *Definições → Aplicação Vigil* o painel começa por propor a instalação: um código QR descarrega a app para Android a partir da versão mais recente da Vigil no GitHub, com as transferências para Windows e macOS ao lado; o iPhone chega numa fase posterior. Depois, um servidor só se adiciona lendo o código QR mostrado no seu próprio XDC Keel ou, num computador sem telemóvel, colando um código válido durante 5 minutos. Os dois pedem um administrador com verificação em dois passos, que escreve a palavra-passe e o código de 6 dígitos e depois aprova o dispositivo, e cada pedido a partir daí é assinado pelo dispositivo. A Vigil só funciona pela rede privada do servidor (*Definições → Rede privada*), à qual o telemóvel e o computador também se juntam: Tailscale (recomendado), NetBird, ZeroTier, a rede local ou outra VPN. Os pedidos da Vigil vindos da internet pública são recusados, mesmo assinados. O painel também diz à Vigil que tipo de máquina é o servidor, para a app o mostrar. O lado do painel já existe; a app é um protótipo, ainda em desenvolvimento, e o código dela é público em [X-Delta-Core/xdc-vigil.server](https://github.com/X-Delta-Core/xdc-vigil.server). Passo a passo: [Guia → Aplicação Vigil](GUIA.md#aplicação-vigil); como funciona o emparelhamento: [Arquitetura → Emparelhamento com o Vigil](arquitetura.md#emparelhamento-com-o-vigil); o protocolo completo, partilhado pelo painel e pela app: [docs/vigil-pairing.md](../vigil-pairing.md) (em inglês).

<a name="licenca"></a>
<img src="../assets/v1/sec-11-pt.svg" width="100%" alt="11 — Licença"/>

O código é **público para qualquer pessoa o ler e usar de graça**, incluindo dentro de uma empresa, sob a [XDC Source-Available License 1.0](../../LICENSE). Não é open source: **não se pode modificar, revender, redistribuir nem oferecer como serviço**, e as assinaturas do autor não podem ser removidas.

- Cada ficheiro de código leva uma assinatura `XDC-SIG` e o painel confere-as ao arrancar; sem elas **não arranca**.
- Queres propor uma melhoria? Abre um pull request: assina o [CLA](CLA.md) uma só vez (um bot pede-o no próprio PR), os testes correm sozinhos e o PR fica pendente até o autor o rever e aceitar. Vê [Contribuir](CONTRIBUTING.md).
- «X Delta Core», «XDC», «XDC Keel» (antes «XDC Control») e o logótipo identificam este produto e não podem ser usados noutro.

<br/>

<img src="../assets/v1/footer-pt.svg" width="100%" alt="XDC Keel, da X Delta Core. Faro, Portugal. XDC Source-Available License 1.0."/>

<p align="center"><sub>© 2026 X Delta Core · autor <a href="https://github.com/Leonwardo">@Leonwardo</a> · visuais gerados por <code>build_docs_assets.py</code> e <code>build_docs_pages.py</code>, gravações por <code>record_flows.py</code> e <code>record_installer.py</code> em <code>docs/brand/tools/</code></sub></p>
