<p align="center"><a href="../../CHANGELOG.md"><img src="../assets/v1/lang-en-off.svg" height="34" alt="English"/></a>&nbsp;<img src="../assets/v1/lang-pt-on.svg" height="34" alt="Português (current)"/></p>

<img src="../assets/v1/page-changelog2-pt.svg" width="100%" alt="XDC Keel · Changelog — o que mudou, versão a versão. Vinte e seis versões na fase 0.x, a mais recente primeiro."/>

O XDC Keel (antes XDC Control) está na fase **0.x**: já funciona e é usado, mas ainda evolui depressa e pode mudar entre versões. A versão instalada aparece no rodapé do painel e em **Definições → Atualizações do painel**. Os números seguem o [SemVer](https://semver.org/lang/pt-BR/).

| Parte | Significado |
|---|---|
| **MINOR** | `0.MINOR.0` · funcionalidades novas ou mudanças que merecem atenção |
| **PATCH** | `0.MINOR.PATCH` · correções e melhorias menores |
| **1.0** | quando o instalador e as atualizações estiverem validados em várias distribuições |

<img src="../assets/v1/cl-timeline-pt.svg" width="100%" alt="Linha de versões: séries 0.1 a 0.9 com o número de versões de cada uma, e a 1.0 depois de validada em várias distribuições."/>

<details>
<summary><b>Todas as versões</b></summary>

| Versão | Data | Destaque |
|---|---|---|
| [0.9.4](#v0-9-4) | 2026-12-23 | Paredes mais fortes entre um site e o servidor, um «Voltar atrás» que se confirma e números que dizem a verdade |
| [0.9.3](#unreleased) | 2026-12-12 | Nome novo no repositório e nos cabeçalhos do código, e emparelhamento com a app Vigil |
| [0.9.1](#v0-9-1) | 2026-12-06 | Visitas de todos os sites, videochamadas que funcionam em qualquer rede e cada estado do site com as suas palavras |
| [0.9.0](#v0-9-0) | 2026-12-06 | Ver o estado e agir sem procurar |
| [0.8.18](#v0-8-18) | 2026-12-06 | Páginas offline e «Em preparação» que se atualizam sozinhas, o novo logótipo DELTA CORE e um explorador de bases de dados melhor |
| [0.8.17](#v0-8-17) | 2026-12-06 | Acesso privado: um domínio que só abre para ti, fora dos caminhos que as apps usam; nova página offline |
| [0.8.16](#v0-8-16) | 2026-12-05 | Histórico de publicações de cada projeto, o favicon do próprio site, o botão «Desligar site» a funcionar e uma página Sites mais arrumada |
| [0.8.15](#v0-8-15) | 2026-12-05 | QR do 2FA, auditoria de segurança, testes de saúde, métricas e tarefas agendadas por projeto, PostgreSQL de primeira linha, links de pré-visualização e páginas «Site offline» e «Em breve» com a marca |
| [0.8.14](#v0-8-14) | 2026-12-05 | Ecrã do monitor ao vivo e sem piscar, alojamento de sites PHP vindos de alojamento partilhado, afinação para muito tráfego e marca X Delta Core nova |
| [0.8.13](#v0-8-13) | 2026-12-04 | APIs escondidas atrás do site, ferramentas de alojamento como na Hostinger, marca X Delta Core e um monitor mais robusto |
| [0.8.10](#v0-8-10) | 2026-12-04 | Monitor com três páginas e visitas incluídas, mais seguro atrás de um proxy, conselhos de boas práticas e menos pedidos |
| [0.8.9](#v0-8-9) | 2026-12-03 | Ciclo de reinícios do monitor corrigido, qualidade real da internet e ecrã do monitor redesenhado |
| [0.8.8](#v0-8-8) | 2026-12-03 | Um ecrã do monitor que não bloqueia, e verificações de acesso honestas |
| [0.8.7](#v0-8-7) | 2026-12-03 | Um subdomínio ligado passa a ser o endereço do projeto, e menos falsos alarmes |
| [0.8.6](#v0-8-6) | 2026-12-03 | Cloudflare gerida a partir do painel, um .env e uma base de dados para cada projeto, e projetos que falam entre si |
| [0.8.5](#v0-8-5) | 2026-12-03 | Acesso de qualquer lado: Cloudflare Tunnel, links públicos temporários e «Como aceder» em cada projeto |
| [0.8.4](#v0-8-4) | 2026-12-03 | Portas da firewall que abrem mesmo, deteção de stack mais esperta e publicações mais robustas |
| [0.8.3](#v0-8-3) | 2026-12-03 | Atualizações rápidas e ecrã do monitor mais leve |
| [0.8.2](#v0-8-2) | 2026-12-03 | Ecrã do monitor: aparece sempre |
| [0.8.1](#v0-8-1) | 2026-12-02 | Ecrã do monitor gráfico e completo, backups refeitos e um painel mais rápido |
| [0.8.0](#v0-8-0) | 2026-12-02 | Sites e aplicações redesenhados, backups cifrados para a nuvem, ecrã de estado no monitor do servidor e inglês por omissão |
| [0.7.0](#v0-7-0) | 2026-12-02 | Desenho novo, segundo as orientações da Apple |
| [0.6.0](#v0-6-0) | 2026-12-02 | Adapta-se a um servidor que já está a funcionar |
| [0.5.0](#v0-5-0) | 2026-12-01 | Cinco idiomas, uma visita guiada por todas as subpáginas e uma auditoria às 38 páginas |
| [0.4.0](#v0-4-0) | 2026-12-01 | Licença própria e assinaturas, contribuições com CLA, desenho em vidro e instalador num só comando |
| [0.3.0](#v0-3-0) | 2026-12-01 | Um terminal real e um navegador de ficheiros no browser, manutenção, tarefas agendadas, acesso SSH e disponibilidade |
| [0.2.0](#v0-2-0) | 2026-11-30 | Utilizadores, funções e 2FA, segredos cifrados, ligação ao GitHub, bases de dados, containers e firewall |
| [0.1.0](#v0-1-0) | 2026-11-30 | Primeira versão: visão geral ao vivo, sites e APIs a partir do GitHub, domínios e SSL, e atualizações do próprio painel |

</details>

<a name="v0-9-4"></a>

## 0.9.4 · 2026-12-23

**Corrigido: as publicações já não aquecem demais os servidores pequenos.** Uma compilação usava todos os núcleos ao máximo e levava um Mac mini de 47 para 100 °C em segundos. Agora usa metade dos núcleos: demora um pouco mais e os sites ficam com o resto.

**Segurança**
- **Um site já não consegue influenciar o servidor através da sua própria pasta.** O painel deixa de seguir ligações quando muda donos, permissões ou ficheiros lá dentro (`server/safefs.py`). Os nomes que vêm de um repositório são verificados antes de chegarem ao systemd ou ao Nginx.
- **Os ficheiros Docker Compose são lidos contra uma lista fechada.** Uma opção que o painel não conhece é recusada, tal como builds, segredos e montagens fora do projeto. O Compose já não vê o ambiente do próprio painel.
- **A tua palavra-passe (e o código 2FA) volta a ser pedida** para criar um administrador, promover alguém, mudar uma palavra-passe ou repor o 2FA. Uma sessão esquecida aberta já não chega.
- **As entradas falhadas ficam registadas** na Auditoria, e várias na mesma hora geram um alerta.
- **Cada projeto Node.js, Python e .NET tem um limite de memória e de processador.** Automático por omissão, editável na página do projeto. Se o projeto não arrancar com um limite novo, volta o anterior. Cada projeto recebe os limites na próxima publicação ou reinício.
- **Os ficheiros `.env` e as chaves privadas são só para administradores**, também no gestor de ficheiros. A pasta do painel já não se pode publicar nem gerir como projeto.

**Publicações e cópias**
- **«Voltar atrás» só termina quando a versão anterior responde.** Também repõe a forma como essa versão arrancava. Se não responder, fica a atual. A publicação automática já não o desfaz: espera por um commit mais novo.
- **Um push durante uma publicação já não se perde**, e um commit que a fila recusou volta a ser tentado.
- **A limpeza nunca apaga a última versão boa**, e um build falhado não deixa nada no disco.
- **Uma cópia parcial conta como falhada** e gera alerta. As cópias manuais e a que se faz antes de esvaziar uma base já se repõem por cima de uma base com tabelas.

**Números honestos**
- As visitas contam pessoas a abrir páginas. Pedidos a APIs, aplicações e os testes do próprio painel ficam de fora, desta versão em diante. Um site desligado de propósito já não mostra erros do servidor.
- «Com HTTPS» e «Subdomínios» incluem os projetos atrás do Cloudflare Tunnel. Há uma só contagem de portas abertas: as que a firewall deixa mesmo passar.
- «Em dia» passa a contar o painel e o sistema operativo. O que o painel não consegue ler diz isso, em vez de parecer bem. Inclui as chaves SSH, que agora se leem corretamente com o isolamento do systemd.

**Interface**
- «Servidor pronto» separa os passos obrigatórios dos recomendados. Os alertas configurados mas desligados mostram um aviso e um botão para os ligar.
- Os cartões dos projetos mostram o endereço inteiro, com as ações por baixo. O menu lateral não repete ícones e pode ficar aberto com nomes (*Definições → Aparência*).
- Corrigido: «Novo utilizador» em *Definições → Utilizadores* abria o formulário das contas Linux, por isso não se criavam ali contas do painel.
- No telemóvel, os interruptores mantêm a forma e a pesquisa é um botão ao lado das outras ações.
- A lista de operações carrega sem os registos completos, que vêm quando se abre uma.
- Todas as páginas foram verificadas em claro e escuro, no computador e à largura de um telemóvel: contraste, tamanho do texto e áreas de toque. O aviso de versão nova ficou mais curto no telemóvel e já não usa um nome que os bloqueadores de anúncios escondem.

- Um só desenho para todos os controlos: listas, caixas, interruptores, datas, ficheiros, barras e cartões de escolha são iguais em todas as páginas e diálogos. Os do navegador desapareceram.

**Ligações**
- **Cabo, Wi-Fi, pen 4G/5G e telemóvel numa só página** (*Rede → Ligações e failover*), pela ordem que escolheres. Quando a que está em uso perde a internet, o servidor passa à seguinte e volta quando ela recuperar.
- **As pens 4G/5G que precisam de APN passam a configurar-se no painel**: operadora, PIN, tipo de rede e roaming (`server/modem.py`). Uma verificação passo a passo diz onde parou, e a última tentativa do PIN nunca é usada, para o SIM não bloquear.
- **As tuas regras**: troca rápida, equilibrada ou calma, um papel para cada ligação (pela ordem, último caso, fora das trocas), uma escolha manual com hora de fim, e um teste de falha que não desliga nada.
- **Um limite mensal de dados móveis**, com avisos aos 80% e no fim, e a opção de deixar de os usar. As reservas em dados móveis são testadas poucas vezes, por isso quase não gastam.
- Corrigido: um cabo que o NetworkManager não gere passa a contar nas trocas, o IPv6 segue a mesma ordem, e a página de entrada de um Wi-Fi já não conta como internet. O servidor só muda para uma ligação que respondeu.

**Webhooks**
- **Discord, Slack, Microsoft Teams, ntfy, Gotify ou qualquer serviço que receba JSON**, até 12 ao mesmo tempo. Cada um escolhe o que recebe entre 15 acontecimentos: publicações, sites que caem e recuperam, atualizações do painel, operações com erro, saúde do servidor, certificados, cópias e tentativas de entrada.
- **As mensagens do Discord usam o novo formato por componentes**, com uma cor por estado, o projeto, o commit e a duração, e ligações. Não é preciso criar uma aplicação no Discord, só o endereço do webhook do canal.
- **O que falha volta a ser tentado.** Os avisos esperam numa fila em disco, respeitam o limite de cada serviço e sobrevivem a um reinício. *Últimos envios* mostra o resultado de cada um, e o motivo quando falha.
- Juntar um webhook passa a ligar os avisos. Antes, podia estar configurado e testado com o interruptor geral desligado, e nada era enviado. As publicações e as atualizações do painel nunca eram enviadas.

<a name="unreleased"></a>
<img src="../assets/v1/cl-unreleased-pt.svg" width="100%" alt="Nome novo no repositório e nos cabeçalhos do código, e emparelhamento com a app Vigil"/>

## 0.9.3 · 2026-12-12

**De volta: a assinatura «Engineering by X Delta Core»**, pequena e discreta, nas páginas «Offline», «Em preparação» e «Acesso negado», no ecrã de início de sessão e no rodapé do painel. É o mesmo componente dos outros sites X Delta Core (`web/brand/xdc-signature.js`).

**Novo: um site pode declarar a sua política web** (`keel.json` ao lado do `package.json` do site; `server/webpolicy.py`). A parte estática de uma aplicação completa não levava cabeçalhos de segurança, e qualquer endereço desconhecido respondia 200 com a página inicial. Um site pode agora pedir uma Content-Security-Policy (com nonce por pedido, para os scripts injetados pela Cloudflare continuarem a funcionar), HSTS, áreas privadas com `noindex` servidas de uma página vazia, e 404 a sério. Os valores vêm de uma lista fechada, porque o ficheiro acaba na configuração do Nginx: um valor errado trava o deploy antes de a versão nova entrar no ar. Sem o ficheiro nada muda, uma API no mesmo domínio mantém os seus cabeçalhos, e os rollbacks e as pré-visualizações usam a política da sua própria versão.

**Corrigido: um deploy cortado por um reinício do painel nunca era repetido.** O commit já estava marcado como tratado e o site ficava na versão antiga até alguém carregar em Publicar. Os deploys automáticos esperam agora que o painel acabe de se atualizar, e um que ainda assim seja interrompido volta a ser publicado quando o painel arranca (uma vez por commit, para um deploy que derrube o painel não ficar em ciclo). Um comando morto pelo reinício fica registado como interrompido, não como falhado. Vale para sites, APIs e projetos ligados com deploy automático.

**Corrigido: páginas antigas depois de um deploy.** O HTML servido pelo Nginx (sites estáticos e a parte estática das aplicações completas) ia sem `Cache-Control`: os browsers guardavam-no por palpite e podiam abrir a versão anterior depois de um deploy. Agora vai com `no-cache` (confirmado a cada visita, 304 se não mudou); os ficheiros com hash em `/assets/` mantêm a cache de um ano. Cada site recebe-o no próximo deploy.

**O nome passa a XDC Keel**
- **O repositório chama-se agora [`X-Delta-Core/xdc-keel.server`](https://github.com/X-Delta-Core/xdc-keel.server).** O GitHub reencaminha o nome antigo `xdc-dash.server`, e as instalações passam sozinhas o endereço de atualização guardado para o novo (`PANEL_REPOSITORY` e `official_repository` em `server/gitops.py`); forks e outros repositórios ficam como estão.
- **Os cabeçalhos `XDC-SIG` dizem «XDC Keel».** A assinatura em si não muda, por isso as instalações existentes continuam a verificar todos os ficheiros.
- **O `LICENSE` e o `NOTICE` têm o nome novo**, com a nota de que antes se chamava XDC Control.

**Novo: ligações de rede com failover automático** (*Servidor → Ligações*; `server/netfailover.py`, `web/pages-netfo.js`)
- **Cabo, Wi-Fi e modem 4G/5G USB:** detetados pelo NetworkManager (com `/sys/class/net` e `ip` como alternativa), com estado, IP, gateway, sinal, métrica de rota e tráfego. Prioridade configurável (por exemplo cabo > Wi-Fi > 4G/5G) aplicada com métricas de rota, sem derrubar as ligações existentes.
- **Failover em segundos:** um monitor testa a internet real em cada interface (ping por interface, vários alvos) e só troca após N falhas seguidas; volta à principal após M sucessos seguidos (histerese). O 4G/5G pode ser só reserva (sondado de minuto a minuto), com contador mensal de dados e aviso de limite.
- **Wi-Fi fácil:** lista as redes, liga com palavra-passe (enviada ao `nmcli` por stdin, nunca em argumentos, registos nem auditoria), guarda várias com prioridade e esquece; serve de reserva mesmo com o cabo como ligação principal.
- **Histórico e alertas:** cada troca (de, para, motivo, duração do corte) fica registada e segue pelos canais de alertas.
- **Alterações seguras:** só administradores, palavra-passe + 2FA e auditoria como no reinício; se a alteração puder cortar a ligação que estás a usar, o painel avisa antes e desfaz em 60 s se deixar de responder.

**Novo: emparelhamento com a app Vigil** (*Definições → Aplicação Vigil*; `server/vigil.py`, `web/vigil.js`)
- **Um servidor só entra na Vigil por um código QR** mostrado depois de o administrador confirmar a palavra-passe e o código de dois passos. O código é de uso único e vale 120 segundos.
- **Os dois ecrãs mostram o mesmo código de 6 dígitos**, que o administrador confirma no painel antes de o telemóvel ser aceite.
- **Uma chave Ed25519 por dispositivo**, guardada no próprio dispositivo; o painel só guarda chaves públicas. Cada pedido depois do emparelhamento é assinado e leva a hora e um nonce de uso único; não há tokens ao portador.
- **O que a app pode fazer:** ver o resumo e os alertas do servidor, abrir o painel por um link de uso único e, para administradores, abrir um túnel de acesso temporário.
- **Revogação em cascata:** revogar um telemóvel revoga também os computadores que ele autorizou. Cada ação da Vigil fica na auditoria.
- O contrato partilhado pelo painel e pela app está em [docs/vigil-pairing.md](../vigil-pairing.md) (em inglês).
- **Os computadores autorizados pelo telemóvel** recebem o servidor pela rede local numa entrega selada, e o painel assina cada autorização para o computador a poder verificar (secção 6.1 do contrato).
- **Código QR mais exigente.** Só um administrador com a verificação em dois passos ligada o pode mostrar, depois de escrever a palavra-passe e o código de 6 dígitos. Uma sessão aberta pela app não pode emparelhar mais dispositivos, e só o administrador que gerou o código pode aprovar o telemóvel.
- **O código de 6 dígitos já não aparece na barra de endereço.** Escrever o último dígito enviava o formulário pelo navegador em vez de pelo painel. A palavra-passe e o código iam parar ao URL e nada acontecia. Afetava todos os formulários com um código de 6 dígitos, incluindo ligar a verificação em dois passos. Os formulários passam sempre pelo painel, e o painel bloqueia qualquer formulário que o navegador enviasse sozinho.
- **Uma rede privada para o servidor.** *Definições → Rede privada* (em *Acesso e segurança*; `server/privatenet.py`, `web/privatenet.js`) liga o servidor ao Tailscale (recomendado), NetBird, ZeroTier, à rede local ou a outra VPN. No Tailscale, «Iniciar sessão no Tailscale» faz o mesmo que o `tailscale up`: o painel instala o Tailscale se faltar, mostra o link de entrada com um código QR e atualiza-se quando o servidor entra na tailnet; também funciona com uma chave de autenticação, e o HTTPS dentro da tailnet liga-se num interruptor. Depois de configurada uma rede, o painel abre por ela, com entrada e verificação em dois passos (desliga-se para ficar só pelo túnel SSH), e a app Vigil só funciona por ela: os pedidos da Vigil vindos da internet pública são recusados, mesmo assinados (secção 1.2 do contrato). O instalador do servidor oferece o mesmo com `XDC_TAILSCALE_AUTHKEY`, e um servidor pode entrar mais tarde a partir do painel.
- **Emparelhar um computador sem telemóvel.** O painel pode mostrar o código de emparelhamento em texto, para copiar e colar na app Vigil do computador ("Adicionar com código"), válido durante 5 minutos, com as mesmas verificações do código QR e a mesma aprovação de 6 dígitos (secção 1.1 do contrato).
- **Instalar a Vigil a partir do painel.** Antes do código QR, o painel pergunta se o telemóvel já tem a app. Se não tiver, mostra um código QR que descarrega o APK de Android diretamente da versão mais recente da Vigil no GitHub, e as transferências para Windows e macOS com os passos para o protótipo sem assinatura. O iPhone chega numa fase posterior.
- **A app mostra uma fotografia da máquina.** O painel diz à Vigil o que é este servidor (Mac mini, iMac, portátil, mini PC, Raspberry Pi, VPS, nuvem e mais, `server/machine.py`), e o administrador pode corrigi-lo em *Definições → Aplicação Vigil*.

**Backups**
- **As cópias para o Google Drive já não falham quando o Drive demora a responder.** A primeira verificação do destino volta a tentar, e o restic espera até 5 minutos pelo rclone em vez de 1 minuto. Antes, uma única listagem lenta fazia falhar a tarefa toda com «Client.Timeout exceeded while awaiting headers».
- **Cada destino mostra o seu espaço:** o tamanho das cópias deste servidor, quanto da conta está usado no total e quanto está livre. É lido com `rclone about` e `rclone size`, guardado durante uma hora e medido outra vez depois de cada cópia bem-sucedida. Avisa quando a conta passa dos 90% de ocupação.

<a name="v0-9-1"></a>

## 0.9.2 · 2026-12-10

- Diagnóstico de acesso da Vigil com endereço privado, domínio publicado, estado da janela de acesso e último contacto autenticado.
- Canal de versões estáveis do GitHub e instalação automática opcional, com verificação de espaço e cópia dos dados antes de atualizar.
- Última publicação e estado do reinício de cada projeto no resumo da Vigil.
- Resumo de cada projeto com a última publicação, auditoria do certificado e cópia geral de sites.

## 0.9.1 · 2026-12-06

<img src="../assets/v1/cl-0.9.1-pt.svg" width="100%" alt="0.9.1 · 2026-12-06 — Visitas de todos os sites, videochamadas que funcionam em qualquer rede e cada estado do site com as suas palavras"/>

- **Monitorização → Visitas.** Um separador novo, o primeiro, com as visitas a todos os sites do servidor juntos, ou a um só: 24 horas, 7, 30 e 90 dias ou **todo o tempo**. Visitantes, visitantes novos, páginas vistas, pedidos, largura de banda e erros do servidor (com a variação face ao período anterior), um gráfico para qualquer um deles e o top de países, páginas, origens (Google, redes sociais, direto), endereços IP e domínios, mais dispositivos, navegadores, sistemas e códigos de resposta. Uma tabela compara os sites; um clique filtra um deles. Sem cookies nem scripts nos sites: tudo vem dos registos do Nginx, lidos de 5 em 5 minutos desde onde ficou a última leitura e guardados como contagens em `data/visits.sqlite`, por isso o histórico sobrevive à rotação dos registos (a primeira leitura conta também o que os registos rodados ainda têm). Um visitante é a rede /24 + o navegador, cifrado com um sal deste painel; os IPs ficam 30 dias e só os administradores os veem completos.
- **Contadores das aplicações.** No mesmo separador, conta linhas novas em qualquer tabela das tuas bases PostgreSQL ou MariaDB (contas criadas, encomendas, mensagens): escolhes a base, a tabela e a coluna da data, e o painel só conta, em modo só de leitura, com nomes entre aspas e sem SQL livre.
- **Servidor TURN para videochamadas.** *Rede e firewall → Videochamadas* instala o coturn e fecha-o: só UDP na 3478 e numa gama pequena de reencaminhamento (40 portas por omissão), sem STUN público, sem TCP, sem consola; só credenciais temporárias assinadas com um segredo partilhado (a aplicação dá-as a quem está numa reunião); redes internas, loopback e os IPs do próprio servidor vedados como destino, por isso nunca serve para chegar ao servidor; limites por credencial, no total e de largura de banda; o serviço corre isolado com no máximo 256 MB e 60% de um núcleo. «Dar a um projeto» escreve `XDC_TURN_URLS` e `XDC_TURN_SECRET` no `.env` do projeto sem os mostrar; «Trocar segredo» invalida todas as credenciais já dadas.
- **Cada estado do site diz a sua coisa.** Mudar um site que já estava fora do ar entre Offline, Em desenvolvimento e Desligado recarrega agora o Nginx (antes o domínio ficava no estado anterior: «Offline» em vez de «Em preparação»). Uma página já aberta troca o texto no sítio, sem recarregar. Operações, histórico, monitorização e a faixa de estado dizem «Offline», «Em desenvolvimento» ou «Desligado» em vez de «desligado» para os três. «Em desenvolvimento» também pode levar uma mensagem (ex.: «Lançamento em janeiro»).
- **Janela de manutenção.** *Monitorização → Alertas*: silencia todos os alertas de 30 minutos a 12 horas enquanto atualizas ou migras; acaba sozinha, a faixa de estado mostra-a, e o que continuar mal é enviado quando acabar.
- **O logótipo XDC a dourado.** Com a marca X Delta Core, a barra lateral aberta, o ecrã do monitor do servidor e o ecrã de entrada mostram o logótipo XDC (o X, o D e o C ligados) no dourado da marca, à medida certa; a barra fechada continua com o X. O nome já não passa por baixo do botão «fixar a barra lateral».
- **Visão geral mais limpa.** A faixa de seis cartões «Estado do servidor» da 0.9.0 saiu; a frase do cabeçalho continua a dizer quantos pontos há para ver, e cada um continua nas notificações e nos contadores da barra lateral.
- **Aviso antes de a sessão terminar.** Cinco minutos antes, um aviso oferece «Continuar sessão» (até 3× o tempo da sessão, no máximo 72 h depois do login); a partir daí pede para guardares o trabalho e voltares a entrar.

<a name="v0-9-0"></a>

## 0.9.0 · 2026-12-06

<img src="../assets/v1/cl-0.9.0-pt.svg" width="100%" alt="0.9.0 · 2026-12-06 — Ver o estado e agir sem procurar"/>

- **Menu novo: Monitorização e Backups com entrada própria.** *Monitorização* junta os monitores de disponibilidade, os alertas e canais, os logs do sistema e as operações do painel; *Backups* é a página que estava em Definições. Definições fica só com preferências e o Servidor só com recursos e sistema. Os endereços antigos (`#settings/backups`, `#settings/alertas`, `#settings/logs`, `#settings/tarefas`, `#server/uptime`) continuam a funcionar e redirecionam.
- **Faixa «Estado do servidor» na Visão geral.** Seis cartões respondem a «preciso de fazer alguma coisa?» em cinco segundos: backups, sites, certificados, atualizações, segurança e alertas, cada um com cor e link para onde se resolve. Um cartão que falha a ler nunca esconde os outros.
- **Ações destrutivas fora de destaque.** «Rollback» do projeto e «Reiniciar» do Servidor passam para um menu «Mais» (⋯), usável com o teclado (setas, Esc), e a ação principal fica sozinha.
- **Chave de recuperação dos backups.** Enquanto não estiver guardada fora do servidor, aparece um aviso nas notificações, na barra lateral e na faixa de estado.
- **Portas de projetos que contornam o Nginx.** Quando um projeto servido pelo Nginx ou pelo túnel também escuta na porta interna a partir da rede, a firewall propõe fechá-la, e isso passa a contar para a nota de proteção (o site continua igual: o Nginx e o túnel ligam por 127.0.0.1).
- **Números que batem certo.** Domínios mostra os domínios em uso, quantos têm HTTPS e os subdomínios (acabaram os «0» repetidos); Bases de dados chama «Dumps manuais» aos dumps manuais e liga às cópias automáticas; sem Docker, Containers deixa de mostrar dez contadores a zero.
- **Interface (Apple HIG).** Alvos de toque de 44 px em ecrãs táteis, separadores numa só faixa que desliza no telemóvel, três alturas de botão (28 · 36 · 44), o mesmo anel de foco nos campos de texto, a pesquisa da barra de topo encolhe em larguras médias, legendas de gráficos e tabelas com pelo menos 11 px.
- **Três maneiras de tirar um site do ar.** Em *Sites e aplicações → Tirar do ar* escolhes: **Offline** (a página «Offline» com a tua mensagem, HTTP 503), **Em desenvolvimento** (a página «Em preparação · Projeto em desenvolvimento», HTTP 503) ou **Desligado** (sem página nenhuma: o domínio não responde, a ligação fecha). A monitorização mostra um site desligado como «Desligado de propósito» e não como em baixo. Podes passar de um para outro sem arrancar o projeto. Os sites desligados antes da 0.9 ficam com a página «Offline».
- **As páginas públicas nunca se recarregam sozinhas.** As páginas «Offline» e «Em preparação» verificam em silêncio de 30 em 30 segundos, sem recarregar (o globo e o logótipo continuam a rodar), e só abrem o site quando ele responde de verdade, duas vezes seguidas. A página dos domínios sem projeto recarregava de 30 em 30 segundos porque o Nginx não mandava `X-XDC-Soon` em `/`; o painel corrige essa regra sozinho depois da atualização.
- **Alertas no Discord, Slack, Microsoft Teams, ntfy, Gotify ou qualquer webhook.** Novo canal em *Definições → Alertas*, com «Enviar teste». O webhook genérico envia JSON e, com um segredo, assina-o (`X-XDC-Signature: sha256=…`). O endereço e o token ficam cifrados e nunca voltam ao navegador.
- **Exigir verificação em dois passos.** *Definições → Utilizadores e 2FA*: não exigir (por omissão, como antes), administradores ou todas as contas. Uma conta abrangida sem 2FA entra, mas só pode ativá-lo (ou sair) até o fazer. Só um administrador que já tem 2FA liga a regra, para ninguém ficar fora do painel por engano.
- **Aparência separada da cor.** *Definições → Aparência*: Claro, Escuro ou Automático (segue o sistema) para todas as cores, não só para a personalizada. As instalações novas abrem em Automático; as existentes ficam como estavam.
- **Contadores na barra lateral que querem dizer alguma coisa.** *Sites* conta os sites com falha, e não o número de sites; cada página mostra quantos avisos apontam para ela (backups, domínios, serviços…).
- **Estados e textos mais claros.** Um site desligado deixa de aparecer como «Publicado» na Visão geral, e a linha da Visão geral passa a dizer «4 online · 1 desligado». «OK há 0 dias» passa a «hoje» e acabam os «tarefa(s)» e «destino(s)».
- **Um só número para as cópias do código do painel.** As cópias guardadas antes de cada atualização do painel passam a ser 3 em todo o lado (a atualização, a Manutenção, o instalador e a interface diziam 5 ou 3).
- **Formulários mais seguros.** Os erros ficam ligados ao campo (`aria-invalid`, `aria-describedby`) para os leitores de ecrã, e numa confirmação destrutiva o foco começa em «Cancelar», para um Enter por engano não confirmar.

<a name="v0-8-18"></a>

## 0.8.18 · 2026-12-06

<img src="../assets/v1/cl-0.8.18-pt.svg" width="100%" alt="0.8.18 · 2026-12-06 — Páginas offline e «Em preparação» que se atualizam sozinhas, o novo logótipo DELTA CORE e um explorador de bases de dados melhor"/>

<details>
<summary>Ler as 8 alterações da 0.8.18</summary>

- **As páginas públicas atualizam-se sozinhas.** Ao lado de cada página offline (e da página dos domínios sem projeto) há agora um pequeno `__xdc_brand.json`. A página aberta lê-o de 15 em 15 segundos e, quando mudas o logótipo, a cor ou a marca pronta no painel, troca tudo no sítio, sem recarregar. As páginas são escritas de forma atómica: quem abre uma enquanto o painel a reescreve recebe a página anterior inteira e nunca meio ficheiro (era a página preta só com «Em breve»). Depois da atualização, o painel refaz sozinho todas as páginas e a regra do Nginx.
- **«Em preparação» em vez de «Em breve».** Os domínios apontados para o servidor sem projeto mostram a mesma página dos sites offline, com «Site em preparação» e «Projeto em desenvolvimento», e abrem o site sozinhos assim que um projeto for publicado lá.
- **Logótipo DELTA CORE redesenhado como o X.** Letras cheias, cortes a 45 graus, o A como um delta aberto, a perna do R como peça separada (o mesmo corte que divide o X) e o dourado do X, nas versões escura e clara da marca X Delta Core.
- **Página «Acesso negado» com a marca do painel.** Os projetos com acesso privado passam a responder a quem está fora do túnel com a mesma página dos sites offline (globo em pontos, logótipo, cor e créditos), com «Acesso negado», «Área privada» e HTTP 403, também atualizada em tempo real. É um ficheiro servido pelo Nginx em vez de HTML dentro da configuração.
- **Código de dois passos em seis cartões.** Onde se pede um código de 6 dígitos (entrada, ativar o 2FA), o campo passa a seis cartões de vidro: escrever avança para o seguinte, apagar volta atrás, as setas mudam de cartão, colar ou o preenchimento automático do telemóvel preenche tudo, e o sexto dígito envia o formulário sozinho. Na entrada, uma ligação troca para um código de recuperação. Respeita «reduzir movimento» e «reduzir transparência».
- **DELTA CORE à altura do X.** Na barra lateral, na entrada, nas pré-visualizações e no ecrã do monitor do servidor o logótipo por extenso passa a ter a altura do X. O ecrã do monitor pede as imagens da marca com a versão, por isso uma atualização do painel mostra o desenho novo logo, e não só passado um dia de cache.
- **Repor uma base de dados.** Um botão «Repor» em cada base de dados esvazia todas as tabelas e repõe os contadores, mantendo tabelas, colunas, índices, relações e utilizadores. Antes é guardado um dump completo em Bases de dados → Backups, e é preciso escrever o nome da base para confirmar.
- **Tabelas de dados que se deixam mover.** Número da linha numa primeira coluna fixa, barra de deslocamento visível, arrastar com o rato para mover em qualquer direção, a roda do rato anda para o lado quando não há mais para baixo, e uma sombra mostra o lado com mais colunas. Também nos resultados de SQL.

</details>

<a name="v0-8-17"></a>

## 0.8.17 · 2026-12-06

<img src="../assets/v1/cl-0.8.17-pt.svg" width="100%" alt="0.8.17 · 2026-12-06 — Acesso privado: um domínio que só abre para ti, fora dos caminhos que as apps usam; nova página offline"/>

<details>
<summary>Ler as 7 alterações da 0.8.17</summary>

- **Nova página offline e «Em breve».** O mapa plano passa a um globo 3D em pontos que roda sozinho e se pode arrastar 360° nos dois sentidos (também por cima dos polos, com a Antártida e as ilhas), ou rodar com as setas do teclado, com cidades de todos os continentes ligadas por arcos, pings com coordenadas presos ao globo, atmosfera e estrelas. O domínio aparece por baixo da mensagem, como antes; a barra de cima só tem HTTP 503 e a hora local, e a verificação corre em silêncio de 30 em 30 segundos (e quando a ligação ou o separador voltam), recarregando quando o site volta.
- **Qualquer logótipo passa a pontos.** A imagem é lida a 480 px e cada célula da rede hexagonal olha para a área toda, por isso traços finos e logótipos em contorno (o TECH LAB por extenso) continuam visíveis, com pontos mais pequenos onde a forma é mais fina. Logótipos com transparência usam o canal alfa (também os meio transparentes); com fundo (o ícone TechLab, JPEG), a diferença para a cor dos cantos, ou para a luminosidade média quando o fundo é irregular. Logótipos largos usam as margens dos lados; formas pequenas e a inicial do nome crescem até ocupar o quadro. As partes coloridas mantêm a cor (a barra verde-lima da TechLab, o dourado da X Delta Core) quando têm contraste com o fundo; branco, preto e cinzentos seguem o tema. Os pontos entram em espiral, inclinam-se em 3D para o rato, fogem do cursor, apanham uma faixa de luz e ondas, e explodem e voltam a juntar-se com um clique. Testado com todos os logótipos das duas marcas prontas, tema claro e escuro, telemóvel e movimento reduzido.
- **Cor e créditos nas páginas públicas.** Em Definições → Aparência há uma nova «Cor das páginas públicas»: uma bola com a cor atual que abre a mesma janela de cor do cabeçalho (paleta em hexágonos, espectro, recentes e código hex) e guarda enquanto escolhes, mais «Usar a cor da marca» e pré-visualização da página. Pinta o título, o globo e os efeitos das páginas «Site offline» e «Em breve», e fica ao mudar de marca. O rodapé dessas páginas passa a ter «Desenvolvido por X Delta Core», na língua de quem visita.
- **Menos disco ocupado pelos sites.** Cada site passa a guardar as últimas 3 versões publicadas em vez de 5 (cada uma leva as dependências instaladas). Em Servidor → Manutenção há uma nova limpeza «Versões antigas dos sites», que mostra cada versão antiga com o tamanho e as apaga a pedido, nunca a que está em uso. O instalador guarda as últimas 3 cópias do painel, como a Manutenção. Saiu o `index.html` vazio da raiz do repositório.
- **As pré-visualizações dos sites já não ficam em branco.** Uma captura tirada enquanto a aplicação ainda arranca (o cartão de um projeto .NET mostrava só branco) repete-se passados 20 e 60 segundos e nunca substitui uma imagem boa; as capturas pedem movimento reduzido, por isso páginas com ecrãs de entrada e fades aparecem já no estado final.
- **Disponibilidade dos projetos internos.** Um projeto sem endereço público (como a API .NET atrás da API principal) passa a ser vigiado no próprio servidor: no caminho de saúde (`http://127.0.0.1:5080/health`) ou, sem ele, na porta. Os mesmos alertas e histórico dos outros; aparece também no separador Resumo.
- **Acesso privado por projeto** (separador Domínios). Escolhes os caminhos públicos (por exemplo `/api`); o resto do domínio (páginas de administração e de estado, a interface, a raiz) só responde a este servidor, ao Tailscale e, se quiseres, à rede deste servidor: com o Tailscale ligado e este servidor como «exit node» sais com o IP dele e entras de qualquer lado. Todos os outros recebem «Acesso negado» do Nginx antes de o pedido chegar à aplicação, e o login e o 2FA da própria aplicação continuam a ser pedidos depois disso. Os caminhos servidos por outro projeto dentro de um caminho público ficam públicos; fora dele ficam privados. O IP de casa é confirmado de 5 em 5 minutos e o Nginx é reescrito quando muda.

</details>

<a name="v0-8-16"></a>

## 0.8.16 · 2026-12-05

<img src="../assets/v1/cl-0.8.16-pt.svg" width="100%" alt="0.8.16 · 2026-12-05 — Histórico de publicações de cada projeto, o favicon do próprio site, o botão «Desligar site» a funcionar e uma página Sites mais arrumada"/>

<details>
<summary>Ler as 5 alterações da 0.8.16</summary>

- **Histórico de publicações.** Git e deploys guarda agora um registo permanente de cada publicação, atualização automática, push no GitHub, rollback, pré-visualização promovida e de cada vez que o site foi desligado ou ligado: commit antes e depois, mensagem, autor, quem a pediu, quanto demorou, o resultado e o erro quando falhou, com o log a um clique. Filtros, totais e «Carregar mais»; até 1000 entradas por projeto. As publicações anteriores são importadas da lista de operações, com o commit lido do log.
- **Cada projeto mostra o seu favicon** ao lado do nome (e na vista em lista), lido do site publicado e atualizado depois de cada publicação. Só se vão buscar ícones do próprio site, com limites de tamanho e de tempo, e um SVG é servido isolado (sandbox).
- **«Desligar site» volta a funcionar.** O formulário fechava sem fazer nada; agora desliga o site e abre a operação.
- **Sites e aplicações mostra primeiro os teus projetos.** O consumo dos projetos passou para baixo deles, por cima de «Descobertos no Nginx», e as duas secções são recolhíveis (o painel lembra-se de qual deixaste aberta).
- **Correções:** a verificação de dependências da auditoria de segurança falhava em projetos .NET e Composer; os pedidos de long polling (`?wait=`) já não inflacionam o tempo de resposta nas métricas; os botões dos links de pré-visualização passam para a linha de baixo em ecrãs estreitos; uma tarefa em pausa executada com «Executar agora» fica no histórico com o resultado real (o systemd esquece uma unidade sem temporizador ativo logo que termina, por isso o resultado é lido do journal) em vez de ficar «a correr» ou de nem aparecer; os pedidos a um caminho servido por outro projeto («Caminhos», por exemplo `/api/tim` → uma API só interna) contam agora no consumo desse projeto e não no do site público, por isso uma API interna deixa de aparecer com zero pedidos.

</details>

<a name="v0-8-15"></a>

## 0.8.15 · 2026-12-05

<img src="../assets/v1/cl-0.8.15-pt.svg" width="100%" alt="0.8.15 · 2026-12-05 — QR do 2FA, auditoria de segurança, testes de saúde, métricas e tarefas agendadas por projeto, PostgreSQL de primeira linha, links de pré-visualização e páginas «Site offline» e «Em breve» com a marca"/>

<details>
<summary>Ler as 11 alterações da 0.8.15</summary>

- **Entrada em dois passos com código QR.** Ativar o 2FA mostra um código QR para ler no Google Authenticator, Microsoft Authenticator ou Authy, gerado pelo próprio painel; a chave secreta continua como alternativa.
- **Separador «Segurança» em cada projeto.** Pontuação (A–F) e lista de verificações: HTTPS e redirecionamento, cabeçalhos de segurança, validade do certificado, ficheiros expostos (.env, .git…), cookies, dependências vulneráveis (npm, .NET, Composer), permissões do `.env` e monitorização, cada uma com a forma de corrigir, e um resumo de todos os projetos.
- **Testes de saúde por projeto.** Os projetos com endereço público ficam com monitorização de disponibilidade (e do caminho /health) na primeira publicação, visível no Resumo com latência e histórico, e retirada com o projeto.
- **Métricas de cada projeto ao longo do tempo.** CPU, memória, processos, pedidos por minuto, erros 5xx e tempo de resposta (média e p95), de minuto a minuto, guardadas 48 h ao minuto, 30 dias de 15 em 15 minutos e um ano à hora: separador «Métricas», a última hora no Resumo e os projetos que mais consomem na página Sites. Os registos do Nginx passam a gravar o tempo de resposta (os servidores existentes são atualizados sozinhos).
- **Tarefas agendadas por projeto.** «Tarefas» corre um comando de N em N minutos, de hora a hora, por dia, semana, mês ou com uma expressão cron, como o utilizador isolado do projeto, na versão publicada e com o .env dele, através de temporizadores systemd com tempo máximo, sem execuções sobrepostas, com histórico, registos e «Executar agora».
- **PostgreSQL de primeira linha.** Instalação e configuração pelo painel (só 127.0.0.1/::1, scram-sha-256, memória pela RAM), bases de projetos com rotação da palavra-passe e eliminação segura, importação/exportação .dump e um assistente de migração MariaDB → PostgreSQL que copia estrutura e dados e confirma as linhas de cada tabela. O explorador SQL em modo só de leitura deixou de aceitar instruções que saem desse modo.
- **Links de pré-visualização e publicação em pré-visualização.** Projetos sem domínio ganham endereços temporários e não indexados (`p-xxxxxxxx.<domínio>` pelo Cloudflare Tunnel, ou trycloudflare), protegidos por link secreto ou palavra-passe e com prazo; «Publicar como pré-visualização» constrói uma versão nova sem tocar na produção, verifica-a e deixa promovê-la ou descartá-la.
- **Desligar um site sem o apagar.** «Desligar site» em cada projeto mostra aos visitantes uma página com a tua marca (HTTP 503) e para os processos do projeto; «Ligar site» arranca-os primeiro. Publicar com o site desligado mantém-no desligado. A monitorização de uptime trata um site desligado de propósito como ativo, e os caminhos encaminhados para ele respondem 503.
- **Páginas «Em breve» e «Site offline» novas.** Mapa-mundo em pontos com coordenadas a aparecer e o teu logótipo convertido em pontos animados automaticamente (onda na cor da marca, pontos que fogem do cursor). Tema claro e escuro, telemóvel, cinco línguas e movimento reduzido. Domínios apontados ao servidor sem projeto, e sites novos sem ficheiros, mostram «Em breve»; pedidos pelo IP continuam sem resposta.
- **Logótipo secundário.** Definições → Aparência e marca aceita um segundo logótipo para as páginas públicas; sem ele usa-se o símbolo da marca.
- **As cópias e o restauro de teste ignoram `information_schema` e `performance_schema`.** São vistas do motor da base de dados, não se conseguiam repor e faziam o restauro de teste falhar, embora todas as bases reais estivessem bem.

</details>

<a name="v0-8-14"></a>

## 0.8.14 · 2026-12-05

<img src="../assets/v1/cl-0.8.14-pt.svg" width="100%" alt="0.8.14 · 2026-12-05 — Ecrã do monitor ao vivo e sem piscar, alojamento de sites PHP vindos de alojamento partilhado, afinação para muito tráfego e marca X Delta Core nova"/>

<details>
<summary>Ler as 7 alterações da 0.8.14</summary>

- **Ecrã do monitor que nunca fica em branco nem entra em ciclo.** As três páginas rodam com um esbatimento simples; a página deixou de se recarregar a meio da rotação (de hora a hora, ou depois de cinco erros): renova-se de seis em seis horas, só quando a rotação volta à página 1 e levando os últimos dados, por isso o ecrã «À espera…» não volta a aparecer. O botão «Consola» deixou de aparecer sozinho: o Chromium envia um movimento de rato falso quando a página muda por baixo do cursor parado, e agora só conta um movimento real. O logótipo deixou de ser pedido de novo a cada leitura.
- **Tudo no ecrã é ao vivo.** Leituras de 2 em 2 s; processos, visitas e atividade de 5 em 5 s. As visitas seguem os registos do Nginx linha a linha (lê-se só o que é novo, com a rotação dos registos incluída) em vez de reler o dia inteiro de cinco em cinco minutos, e a página mostra o que aconteceu nos últimos cinco minutos ao lado do total das 24 horas.
- **Processos em vez de containers.** A página Detalhes mostra quantos processos há, em execução, em espera e zombie, threads, ligações TCP, ficheiros abertos e os que mais trabalham; o cartão Máquina junta a data de arranque, os utilizadores do sistema e os processos criados desde o arranque; a Visão geral mostra o total.
- **Sites dentro de `public_html/` (ou `www/`, `htdocs/`…) são reconhecidos.** Um repositório com o site numa subpasta é proposto primeiro como PHP ou estático, e já não só como ASP.NET. As regras de bloqueio do `.htaccess` (que o Nginx não lê) são traduzidas para Nginx, por isso pastas como `app/` continuam fechadas.
- **Pronto para muito tráfego.** O Nginx mantém ligações abertas a cada aplicação (upstreams com keepalive), 16 384 ligações por worker, cache de ficheiros abertos e buffers afinados; o PHP-FPM passa de 5 para até 128 processos conforme a memória, com curl, mbstring e opcache instalados; os serviços das aplicações ficam com 65 536 ficheiros abertos.
- **As pré-visualizações dos projetos aparecem logo.** A lista de sites desenha cada captura de imediato a partir da cache do navegador (o endereço leva a data da captura e fica em cache um ano) e uma captura nova só substitui a antiga depois de carregada; os cartões deixaram de ficar vazios cada vez que a página se redesenha.
- **Marca X Delta Core nova.** O X dourado, sem caixa à volta, é a primeira letra do nome escrito por extenso («X DELTA CORE»), no painel, na página de entrada e no monitor. O favicon é só o X, já não um quadrado, também na marca padrão XDC Control.

</details>

<a name="v0-8-13"></a>

## 0.8.13 · 2026-12-04

<img src="../assets/v1/cl-0.8.13-pt.svg" width="100%" alt="0.8.13 · 2026-12-04 — APIs escondidas atrás do site, ferramentas de alojamento como na Hostinger, marca X Delta Core e um monitor mais robusto"/>

<details>
<summary>Ler as 10 alterações da 0.8.13</summary>

- **Projetos «Só interno» e caminhos.** Um projeto pode correr sem domínio nenhum e ser alcançado por um caminho de outro site (`/api` → a tua API). A API nunca tem endereço público próprio.
- **Sites como na Hostinger:** capturas reais em cada cartão (também dos projetos internos, pela porta interna), análises por site, editor de variáveis com importação e exportação de `.env` e tamanho de página em todas as tabelas (10, 25, 50, 100 ou todas), com navegação «Página X de Y».
- **Centro de bases de dados:** ligar uma base a um projeto, importar exportações do phpMyAdmin, e as bases MariaDB novas (ainda vazias) já aparecem na lista.
- **Marca X Delta Core** ao lado do XDC Control e do TechLab: logótipos, paleta dourada e platina e um visual próprio no ecrã do monitor (grafite quente, filetes dourados, títulos em versaletes).
- **Ecrã do monitor:** os rótulos já não ficam cortados a uma letra (é o valor que encolhe) e as filas aproveitam melhor a altura.
- **Corrigido: capturas dos sites falhavam com o código 133** (o gestor de falhas do Chromium não tinha onde escrever). Os erros mostram agora uma frase útil.
- **Corrigido: `root` duplicado no Nginx** em aplicações completas com frontend estático, que fazia o Nginx recusar o site.
- **Corrigido: builds .NET no Debian** paravam com «Couldn't find a valid ICU package»: o painel instala o ICU antes. Um projeto ASP.NET que compila o frontend é detetado como o site e não como uma API em `/api`.
- **Página de sites:** em «Aplicações fora do painel (systemd)» só aparecem aplicações; os serviços do sistema ficam em Serviços.
- **Assistente «Servidor pronto», vigia externo, teste mensal de restauro e DNS local**, e Nginx mais seguro por omissão (`server_tokens off`, ficheiros escondidos bloqueados, vhost por omissão a responder 444).

</details>

<a name="v0-8-10"></a>

## 0.8.10 · 2026-12-04

<img src="../assets/v1/cl-0.8.10-pt.svg" width="100%" alt="0.8.10 · 2026-12-04 — Monitor com três páginas e visitas incluídas, mais seguro atrás de um proxy, conselhos de boas práticas e menos pedidos"/>

<details>
<summary>Ler as 11 alterações da 0.8.10</summary>

- **Ecrã do monitor: três páginas por omissão, visitas sem configuração extra.** A página 3 (visitas, sensores, armazenamento) já não precisa de `XDC_SCREEN_TRAFFIC`: o painel lê os registos de acesso do Nginx dos teus sites (`xdc-*.access.log` e `access.log`) e mostra visitantes, páginas vistas e pedidos das últimas 24 horas, os sites mais visitados e os bloqueios do Fail2ban e da firewall. Com `XDC_SCREEN_TRAFFIC` definido, esse ficheiro continua a mandar. Os ecrãs guardados com as páginas 1 e 2 recebem a página 3 sozinhos; uma escolha feita a partir de agora em *Definições → Ecrã do servidor* fica tal e qual.
- **«Só por túnel SSH» vale também atrás de um proxy local.** Um pedido que chega ao painel desta máquina com cabeçalhos de reencaminhamento (`X-Real-IP`, `X-Forwarded-For`, `CF-Connecting-IP`) veio por um proxy local, não pelo túnel SSH, e passa a ser tratado como vindo da rede. Se puseste o Nginx ou o Caddy à frente do painel de propósito, mantém `XDC_ORIGIN` com o endereço público (como diz o ficheiro de exemplo) ou escolhe *Acesso direto* em *Definições → Segurança*; ambos continuam a funcionar, sempre com início de sessão.
- **Limite de tentativas de login por visitante real:** atrás de um proxy local todos os visitantes partilhavam o mesmo limite, e dez palavras-passe erradas de qualquer pessoa bloqueavam toda a gente durante 15 minutos. O limite usa agora o endereço real e, quando a tabela enche, só se esquecem as entradas já vencidas.
- **Cookie de sessão marcado `Secure` sempre que o pedido chegou por HTTPS** (direto ou por um proxy desta máquina), mesmo sem `XDC_SECURE_COOKIE=1`. O `http://127.0.0.1` pelo túnel SSH funciona como antes.
- **Corrigido: «Abre neste computador» dizia sempre que não.** A política de segurança do próprio painel bloqueava o teste. A página pode agora testar os endereços dos teus projetos (e nada mais); um endereço criado depois de a página abrir pede para a atualizar em vez de mostrar um falso «não abre».
- **Conselhos de boas práticas no centro de notificações:** administradores sem verificação em dois passos, alertas sem nenhum canal ligado e sites sem monitor de disponibilidade. Os conselhos são informativos: não acendem o contador, não vão por email nem Telegram e não aparecem no monitor.
- **Centro de notificações agrupado por gravidade:** problemas, avisos, atualizações e conselhos, cada grupo com o seu título.
- **Menos pedidos pesados:** a lista de operações (pedida de 5 em 5 segundos) responde «não modificado» quando nada mudou, em vez de enviar de cada vez os registos completos das últimas 100 operações.
- **Visão geral: ping no cartão Rede, um gráfico da Internet e um gráfico de visitas.** O cartão *Rede* mostra agora o ping medido, com a cor da nota da ligação. As medições da internet saíram do topo da página e passaram a um gráfico de latência mais abaixo (com descarga, envio, variação, perda e ligação por baixo), ao lado de um novo gráfico **Visitas aos sites**: páginas vistas e pedidos das últimas 24 horas em todos os sites, com os visitantes e o site mais visitado.
- **Corrigido: as estatísticas de um site não contavam as visitas feitas por um subdomínio.** Um projeto aberto por um subdomínio ligado (por exemplo pelo Cloudflare Tunnel) escreve no seu próprio registo de acessos, que o *Analytics* não lia: o site aparecia quase sem visitas. O Analytics, a Visão geral e o monitor somam agora o registo do site e os dos seus subdomínios.
- **Os separadores já não escondem páginas.** Numa janela estreita as subpáginas de *Servidor* (e de qualquer outra página com separadores) saíam de vista sem barra de deslocamento para lá chegar; os separadores passam agora para a linha seguinte e estão sempre todos visíveis.

</details>

<a name="v0-8-9"></a>

## 0.8.9 · 2026-12-03

<img src="../assets/v1/cl-0.8.9-pt.svg" width="100%" alt="0.8.9 · 2026-12-03 — Ciclo de reinícios do monitor corrigido, qualidade real da internet e ecrã do monitor redesenhado"/>

<details>
<summary>Ler as 13 alterações da 0.8.9</summary>

- **Ecrã do monitor: ciclo de reinícios corrigido.** O serviço do ecrã corria com `set -euo pipefail` e o vigia de memória lia o `/proc/*/smaps_rollup` de todos os processos; ler os ficheiros de outros utilizadores falha, por isso no primeiro controlo (90 s depois de arrancar) o serviço inteiro saía e o systemd reiniciava-o, sem parar. Era isto que fazia o monitor cair para a consola. O vigia lê agora só os seus processos e nunca pode parar o ecrã.
- **A página de definições diz a verdade:** *Ecrã do servidor* mostra agora quando o serviço não pára de reiniciar (número de reinícios e tempo desde o último arranque) em vez de só «Em funcionamento».
- **Qualidade real da internet, no dashboard e no monitor.** O painel mede agora o que o servidor recebe mesmo da internet: **velocidade de descarga e de envio** (servidor de testes da Cloudflare, de 6 em 6 horas ou quando carregas em *Testar agora*), **latência, variação e perda de pacotes** a cada minuto, e a **ligação física** (velocidade do cabo, ou sinal e débito do Wi-Fi). Com isto dá uma nota (de excelente a fraca, com os motivos) e estima **quantos visitantes por minuto o servidor consegue servir** a partir da linha de envio. Aparece na Visão geral, em *Servidor → Rede* (histórico da latência e dos testes, e tempo de resposta dos teus sites) e nas duas páginas do monitor. As medições ficam desligadas com `XDC_NO_PUBLIC_LOOKUP=1`; cada teste de velocidade move cerca de 40 MB.
- **Ecrã do monitor redesenhado.** A página 1 tem agora um cartão *Internet* (latência, velocidade, nota) ao lado de CPU, memória, disco e rede ao vivo, e um painel *Qualidade da internet* com descarga, envio, latência, perda, ligação e capacidade. A página 2 deixa de estar vazia: histórico de CPU e memória, tráfego de rede, gráficos de latência e de testes de velocidade, discos com E/S, containers, sites com tempo de resposta, certificados, sessões, atividade e um cartão *Máquina* (sistema, kernel, processador, temperatura, tempo ligado). Verificado sem deslocação de 1024×768 a 4K e na vertical.
- **Corrigido: a página Aparência travava o dashboard** quando o nome da marca ainda tinha «XDC» (por exemplo «XDC SERVER»): cada troca de texto voltava a produzir «XDC» e o observador repetia-a sem parar. Nomes com «XDC» deixam de ser substituídos.
- **A página 3 do monitor é opcional e nunca é a predefinida:** o ecrã tem duas páginas, a não ser que definas `XDC_SCREEN_TRAFFIC` e marques a terceira em Definições (a opção fica escondida sem isso).
- **Marca que defines (Definições → Aparência e marca).** Nome, **subtítulo (pode ficar vazio)**, logótipo próprio e uma **marca TechLab** com um clique, que aplica o ícone TechLab, o logótipo completo (branco nos temas escuros, preto no claro), o nome e sem subtítulo. A marca aparece na barra lateral, no ecrã de entrada, no tour, no título da página, no favicon, nos alertas, no nome do autenticador de 2FA e no ecrã do monitor, e substitui «XDC Control» nos textos do painel. Só o rodapé mantém «© 2026 X DELTA CORE».
- **O monitor nunca mostra a consola:** o login de texto do terminal fica mascarado enquanto o ecrã gráfico está ligado (o gestor de sessões arrancava-o ao mudar de terminal virtual, o que parava o ecrã), o terminal fica preto entre arranques e o botão *Consola* é a única entrada.
- Os exemplos do painel usam agora `exemplo.pt` em vez do domínio do autor.
- **Entrada pelo Cloudflare Access e suporte a Cloudflare Tunnel** (da adaptação TechLab): com `XDC_CF_ACCESS_*` o painel confia no login que o Cloudflare Access já fez (token RS256 verificado com as chaves da equipa, emissor, aplicação e validade) e abre a sessão do utilizador associado; com `XDC_TRUSTED_PROXY=cloudflare` usa o endereço real do visitante atrás de um túnel na mesma máquina; o `XDC_ORIGIN` aceita várias origens.
- **Ecrã do monitor para servidores que já existiam:** serviços agrupados (`XDC_SCREEN_SERVICES`), nomes dos discos, cópias feitas fora do painel, limite de sites com verificação em paralelo, CPU e **Sensores** lado a lado na página 1 (todos os sensores com nomes legíveis, ventoinhas com rpm) e uma **página 3** opcional com visitas, eventos de segurança e armazenamento (só com `XDC_SCREEN_TRAFFIC`, por isso as instalações normais continuam com duas páginas).
- **Português do Brasil:** «consola» passa a «terminal», pronomes antes do verbo, gerúndios («Carregando»), «criptografado», «ventilador».
- Texto da página de definições atualizado (o ecrã só reage ao rato ou ao teclado para mostrar o botão *Consola*).

</details>

<a name="v0-8-8"></a>

## 0.8.8 · 2026-12-03

<img src="../assets/v1/cl-0.8.8-pt.svg" width="100%" alt="0.8.8 · 2026-12-03 — Um ecrã do monitor que não bloqueia, e verificações de acesso honestas"/>

<details>
<summary>Ler as 8 alterações da 0.8.8</summary>

- **O monitor deixa de cair para a consola.** O navegador corre num ciclo dentro do compositor `cage`: reiniciar o navegador deixa um fundo preto em vez da consola de texto, e a unidade do ecrã reinicia em 2 s em vez de 5 s. O vigia de memória (que reiniciava o navegador de ~100 em ~100 s com o limite antigo de 700 MB) passa a 1200 MB (`XDC_KIOSK_MAX_MB`, `0` desliga) e só atua depois de duas leituras seguidas acima do limite.
- **Sem rato e sem balão de tradução.** Um tema de cursor transparente esconde o ponteiro do compositor, a página esconde o seu, e as funções de tradução e deteção de idioma do Chromium ficam desligadas (a página está marcada `translate="no"`).
- **Botão «Consola» para um teclado local.** Mexer no rato ou carregar numa tecla mostra durante 5 segundos um ponteiro e o botão *Consola*; carregar duas vezes abre a consola de texto no monitor, que volta sozinha ao ecrã de estado ao fim de 15 minutos (`XDC_CONSOLE_MINUTES`) ou com `sudo xdc-screen return`. Sem lhe tocar, o ecrã nunca sai da interface.
- **A página do projeto mostra o endereço real:** o subdomínio ligado passa a ser também o endereço no topo da página do projeto, não só na lista.
- **Acesso a partir do teu computador:** *Como aceder* testa cada endereço a partir do navegador que estás a usar e explica quando o servidor está bem mas a cache de DNS da tua rede ainda tem os nameservers antigos (até 48 h depois de mudar um domínio para a Cloudflare).
- **Verificações de domínio mais robustas:** o DNS do próprio servidor é testado à parte, um resolvedor público que não responde deixa de contar como «por propagar» e as verificações HTTP seguem o redireccionamento para HTTPS da Cloudflare.
- **Alojamento automático nas zonas ligadas:** um projeto cujo domínio é escrito à mão mas pertence a uma zona ligada também tem o DNS tratado.
- **Cartão do domínio mais claro:** uma zona com túnel deixa de mostrar o aviso antigo «cada subdomínio recebe o seu registo A».

</details>

<a name="v0-8-7"></a>

## 0.8.7 · 2026-12-03

<img src="../assets/v1/cl-0.8.7-pt.svg" width="100%" alt="0.8.7 · 2026-12-03 — Um subdomínio ligado passa a ser o endereço do projeto, e menos falsos alarmes"/>

<details>
<summary>Ler as 6 alterações da 0.8.7</summary>

- **Subdomínio como endereço do projeto:** um subdomínio criado para um projeto aparece agora no cartão do projeto, no topo e em *Como aceder*, em vez do IP e da porta. Um novo botão **Usar como endereço principal** desliga o acesso por IP (o site no Nginx, as estatísticas e a limpeza de cache seguem o subdomínio). O assistente *Criar subdomínio* também o propõe.
- **Firewall:** as portas abertas pelo `cloudflared` (túnel de saída) e pelo `tailscaled` (rede privada) deixam de contar como públicas ou de ser recomendadas para abrir.
- **Alertas:** uma operação falhada deixa de alertar quando a mesma operação voltou a correr bem depois ou o domínio foi removido.
- **Firewall:** uma regra por interface, como `Anywhere on tailscale0`, deixa de ser apontada como «permite todo o tráfego de entrada».
- **Cloudflare Access** mostra **Por ativar** quando a conta nunca ativou o Zero Trust, em vez de uma permissão do token em falta.
- **Verificações de proteção mais claras:** um ponto que falha diz agora o que falta (HTTPS, TLS, DNSSEC, bloqueio de sondagens, modo de desenvolvimento) e um domínio deixa de pedir para ativar um túnel que já está ativo.

</details>

<a name="v0-8-6"></a>

## 0.8.6 · 2026-12-03

<img src="../assets/v1/cl-0.8.6-pt.svg" width="100%" alt="0.8.6 · 2026-12-03 — Cloudflare gerida a partir do painel, um .env e uma base de dados para cada projeto, e projetos que falam entre si"/>

<details>
<summary>Ler as 21 alterações da 0.8.6</summary>

**Gestão na Cloudflare** (Domínios e SSL → **Gerir na Cloudflare**)
- **Resumo:** pontuação da proteção com correções e perfis de um clique (recomendado, dia a dia, sob ataque, a programar).
- **Segurança:** definições de HTTPS, TLS e desempenho, explicadas e comparadas com o recomendado.
- **Proteção:** regras WAF (bloquear sondagens, proteger uma área, só alguns países, avançada), limite de pedidos, bloqueios de IP, país e ASN, e eventos de segurança com bloqueio de IP num clique.
- **Cache:** limpar tudo ou endereços soltos, limpeza automática depois de publicar, regras de cache.
- **DNS:** criar, editar e apagar registos; endereços privados com proxy são recusados e o registo do túnel fica protegido.
- **Certificados:** certificados na Cloudflare, DNSSEC (com o registo DS para copiar) e HSTS.
- **Estatísticas:** 24 horas, 7 ou 30 dias, com países, códigos de resposta e tipos de conteúdo.
- **Domínio:** estado da zona, nameservers, saúde do túnel, validade do registo e análise de endereços.
- **Login por email:** Cloudflare Access em endereços privados.
- **Token:** **Criar token** abre a Cloudflare com a maior parte das permissões marcadas; o separador Token mostra o que falta e o que podes desmarcar com segurança.

**Projetos a falar uns com os outros**
- **Ambiente → Ligar a outro projeto** escreve no `.env` o endereço interno ou público de outro projeto.
- **Testar ligações** pede, a partir do servidor, cada endereço do `.env` e entra em cada base ligada, sem mostrar valores.

**Servidor → Manutenção → Verificar ASP.NET** instala o SDK se faltar, publica uma aplicação de ensaio, arranca-a e faz-lhe um pedido.

> **Depois de atualizar:** um frontend com servidor Node próprio (script `start` que corre `node`) publicado antes como site estático muda-se no projeto: **Definições → Editar → Tipo → Node.js** e depois **Publicar**.

**Variáveis de ambiente (.env) em todos os projetos**
- Adicionar ou alterar uma variável, colar ou carregar um `.env`, gerar um segredo no servidor, apagar ou substituir tudo, em sites e APIs, **também antes da primeira publicação** e no assistente de criação.
- O ficheiro fica no servidor (`shared/.env`, permissões 600, do utilizador isolado do projeto). O painel só devolve os nomes ao navegador.
- Os builds de frontend recebem apenas os prefixos públicos (`VITE_`, `REACT_APP_`, `NEXT_PUBLIC_`, `NUXT_PUBLIC_`, `PUBLIC_`).

**Uma base de dados por projeto**
- **Criar base de dados** instala MariaDB ou PostgreSQL se faltar, cria a base com uma conta que só a ela chega e escreve `DB_*`, `DATABASE_URL` e `ConnectionStrings__Default` no `.env`. Um prefixo como `TIM_` liga uma segunda base.
- **Importar** um `.sql` ou `.sql.gz` (por exemplo uma exportação do phpMyAdmin) ou um ficheiro SQL do repositório. As linhas que mudam de base são ignoradas e a importação corre com a conta limitada do projeto.

**Aplicações e runtimes**
- Frontends com servidor Node próprio são detetados como Node.js; projetos existentes podem alternar entre estático e Node.js.
- **ASP.NET em Debian:** quando a distribuição não tem o pacote do SDK .NET, é instalado o SDK oficial da Microsoft com a soma SHA-512 verificada.

**Cloudflare Tunnel**
- As aplicações veem o IP real do visitante e o `www` chega ao site principal.
- **Registos fora do túnel:** passa para este servidor um nome que ainda aponte para outro lado (como `api`) quando o projeto já estiver publicado aqui, e repõe o registo anterior quando quiseres.

</details>

<a name="v0-8-5"></a>

## 0.8.5 · 2026-12-03

<img src="../assets/v1/cl-0.8.5-pt.svg" width="100%" alt="0.8.5 · 2026-12-03 — Acesso de qualquer lado: Cloudflare Tunnel, links públicos temporários e «Como aceder» em cada projeto"/>

<details>
<summary>Ler as 8 alterações da 0.8.5</summary>

> **Servidores sem IP público:** abre **Domínios e SSL**, atualiza o token da Cloudflare com **Conta · Cloudflare Tunnel · Editar** e carrega em **Ativar túnel**.

**Acesso de qualquer lugar**
- **Cloudflare Tunnel:** o painel instala o `cloudflared`, cria o túnel, os registos CNAME com proxy e as regras, reescreve os virtual hosts sem ciclos de redirecionamento HTTPS e corrige os subdomínios que tinham falhado. O domínio principal só muda se pedires; o email nunca é tocado e desativar o túnel repõe o que foi substituído.
- **Link público temporário** para qualquer projeto publicado (`trycloudflare.com`), sem conta nem domínio.
- **«Como aceder» em cada projeto:** endereços de Internet, rede local, Tailscale, domínio e link temporário, cada um com quem o consegue abrir.
- Os endereços do Tailscale e de CGNAT (`100.64.0.0/10`) deixaram de contar como públicos: o painel já não cria registos que a Cloudflare recusa e descobre o IPv4 público atrás do router.

**Correções**
- Os sites estáticos publicados antes da 0.8.4 recebem sozinhos o encaminhamento de página única depois da atualização.
- Um subdomínio cuja criação falha passa a mostrar «Falhou» em vez de ficar «A configurar».
- Textos que ainda apareciam em português com o painel em inglês passam a estar traduzidos.

**Documentação**
- O inglês passa a ser o idioma por omissão do README, guia de contribuição, changelog e CLA; as traduções vivem em `docs/`, com guias novos em português do Brasil, espanhol, francês e alemão, e imagens novas.

</details>

<a name="v0-8-4"></a>

## 0.8.4 · 2026-12-03

<img src="../assets/v1/cl-0.8.4-pt.svg" width="100%" alt="0.8.4 · 2026-12-03 — Portas da firewall que abrem mesmo, deteção de stack mais esperta e publicações mais robustas"/>

<details>
<summary>Ler as 8 alterações da 0.8.4</summary>

> **Depois de atualizar, volta a publicar os sites estáticos com rotas internas (React, Vue, Angular…)** para o Nginx passar a devolver o `index.html` nesses endereços.

**Criação de aplicações e portas na firewall**
- **Abrir portas funciona:** o painel enviava a porta sem número. Agora abre a porta do projeto (ou 80 e 443 num domínio), confirma que ficou aberta, avisa na página do projeto quando está bloqueada e retira as regras que abriu quando o acesso muda ou o projeto é removido.
- **Deteção do stack:** repositórios só com Dockerfile (o Compose é criado pelo painel), Next.js com exportação estática, pasta de saída do Vite, projetos numa subpasta, backends Python em subpastas e comando de arranque Python deduzido do código.
- **Publicação:** rotas internas de aplicações de página única, pasta do build encontrada automaticamente, Node sem script «start», versão de Node pedida pelo projeto (instalada ao lado, sem trocar a dos outros), dependências Python por `requirements.txt` ou `pyproject.toml`, socket PHP existente no servidor e verificação da resposta no fim.
- A configuração Nginx de um projeto passa a ser atualizada nas publicações seguintes.

**Painel**
- A visão geral deixou de ter as listas de processos; estão nas páginas de detalhe de cada métrica (CPU, memória, disco, rede).
- Botão «Instalar Docker» quando o Docker não existe.
- Sem conta GitHub ligada, as atualizações são verificadas de 5 em 5 minutos (os 30 s esgotavam o limite da API); com conta continuam de 30 em 30 s.
- Sensores sem leitura (-127 °C) deixam de aparecer e as percentagens do apt deixam de encher os registos.

</details>

<a name="v0-8-3"></a>

## 0.8.3 · 2026-12-03

<img src="../assets/v1/cl-0.8.3-pt.svg" width="100%" alt="0.8.3 · 2026-12-03 — Atualizações rápidas e ecrã do monitor mais leve"/>

<details>
<summary>Ler as 5 alterações da 0.8.3</summary>

- **Atualizações detetadas em segundos:** o painel pergunta ao GitHub de 30 em 30 s (com ETag, as respostas «sem novidades» não gastam quota) em vez de de 5 em 5 minutos.
- **Reinício em 1 segundo (antes até 45 s):** o fluxo em direto prendia o reinício até ao limite do systemd; agora fecha-se ao receber o pedido para parar. O painel já aberto recarrega-se sozinho quando vê a versão nova, e volta a ligar-se de segundo a segundo.
- O serviço de dados do ecrã reinicia com o painel e a página do monitor recarrega-se sozinha; a instalação do ecrã gráfico deixou de apagar o monitor enquanto instala o Chromium (o ecrã antigo mantém-se até o novo estar pronto).
- **Ecrã do monitor em no máximo duas páginas:** a primeira com tudo o que importa de relance (CPU, memória, disco, rede, sites, serviços, o que mais pesa, backups, avisos, segurança e sistema) e a segunda com o detalhe (núcleos, discos, rede, containers, aplicações, certificados, sessões, atividade). Alterna de 10 em 10 s.
- **Menos memória:** o Chromium do monitor corre com o GPU e a rede no processo principal e em modo de pouca memória; um vigia mede a memória real (PSS) e reinicia o navegador se passar de 700 MB; a página recarrega-se de hora a hora. Sem placa gráfica o ecrã passa a «leve» (sem desfoque).

</details>

<a name="v0-8-2"></a>

## 0.8.2 · 2026-12-03

<img src="../assets/v1/cl-0.8.2-pt.svg" width="100%" alt="0.8.2 · 2026-12-03 — Ecrã do monitor: aparece sempre"/>

<details>
<summary>Ler as 4 alterações da 0.8.2</summary>

- **Causa do monitor não mostrar o ecrã novo:** uma atualização do painel só muda `/opt/xdc-panel`; o script `/usr/local/bin/xdc-screen`, os serviços do ecrã e os pacotes (cage, Chromium) são do sistema e ficavam na versão antiga, por isso o monitor continuava na consola de texto.
- O painel repara-o sozinho: ao arrancar depois de uma atualização, se o ecrã ficou para trás, atualiza o script e instala o ecrã gráfico em segundo plano (uma vez por versão). Quem escolheu `xdc-screen enable text` fica com texto.
- **Definições → Ecrã do servidor** mostra o modo do monitor, o monitor ligado e os componentes, com o botão «Instalar ou reparar o ecrã gráfico» (sem precisar de sudo no servidor).
- A instalação passa a incluir letras (fontes) e os controladores gráficos Mesa, que o Chromium precisa para desenhar, e instala menos pacotes (sem os «recomendados»).

</details>

<a name="v0-8-1"></a>

## 0.8.1 · 2026-12-02

<img src="../assets/v1/cl-0.8.1-pt.svg" width="100%" alt="0.8.1 · 2026-12-02 — Ecrã do monitor gráfico e completo, backups refeitos e um painel mais rápido"/>

<details>
<summary>Ler as 20 alterações da 0.8.1</summary>

> **Depois de atualizar corre outra vez o comando de instalação:** instala o Chromium e o `cage`, atualiza os serviços do ecrã do monitor e o vigia que reinicia o navegador.

**Ecrã do monitor, agora gráfico e completo**
- O monitor ligado ao servidor mostra uma página gráfica em ecrã inteiro, no mesmo visual do painel, com o **logótipo e o nome** que definiste nele. Corre num Chromium em modo quiosque; sem Chromium usa a consola de texto de antes.
- **4 vistas que rodam sozinhas** (sem teclado nem rato): visão geral, aplicações e containers, segurança (fail2ban, sessões SSH, ligações externas, certificados, portas abertas) e sistema (CPU por núcleo, rede, disco, relógio, inodes, manutenção).
- **Sem barras de deslocação em nenhum formato:** as listas compridas passam de página a página e o desenho adapta-se a 4:3, 16:9, ultra-wide e ecrã vertical, de 1024×768 a 4K.
- Faixa vermelha em todas as vistas quando algo falha (site em baixo, certificado a expirar, disco quase cheio, temperatura crítica, sem internet).
- Proteção do ecrã: desloca o desenho para não marcar OLED/plasma, escurece à noite, margem de segurança para televisores e IPs parcialmente escondidos.
- Robustez: cada leitura corre no seu fio (um site que não responde já não atrasa o resto), os blocos desatualizados ficam apagados, a página recarrega-se quando o painel é atualizado e um vigia reinicia o navegador se ele deixar de responder.
- **Definições → Ecrã do servidor:** tema, idioma, vistas, tempos, margem, escurecer à noite e pré-visualização com dados reais.
- **Mesma identidade do painel** (Liquid Glass): cabeçalho em vidro, cartões em material calmo, fundo ambiente, cápsulas e o mesmo tema de cores.
- **Enquadra o monitor sozinho:** `sudo xdc-screen fit` lê o modo do monitor, reinicia o ecrã para o ocupar todo e corre sozinho (regra udev) quando ligas ou trocas um monitor.
- Navegador leve para caber no 1 GB: um só processo de página, sem extensões nem cache em disco e limites de memória nos serviços.
- Corrigido: o logótipo personalizado não chegava ao ecrã do monitor.

**Cópias de segurança, refeitas**
- **Várias tarefas automáticas**, cada uma com o seu horário (de X em X horas, todos os dias, todas as semanas ou todos os meses), o que copiar e os destinos: por exemplo as bases de dados todos os dias e os sites uma vez por semana. Modelos prontos e execução manual de cada tarefa.
- **Dois ou mais destinos ao mesmo tempo** (disco e nuvem) com envio em paralelo: o disco já não espera pela nuvem. Destinos por categoria: Local, Servidor remoto e Nuvem.
- **Muito mais rápido:** o `restic` corre fora do limite de memória do painel (era o que o travava), a limpeza (a parte lenta) passa a semanal, os dumps das bases de dados correm em paralelo e há opções de envio mais eficientes.
- **Menos erros:** a pasta do destino é criada e testada antes de copiar (escrita, espaço livre, disco montado), as falhas de rede repetem-se e os erros vêm explicados em português. Progresso no registo durante o envio e verificação de integridade por destino.
- Quem vem da versão anterior fica com a tarefa «Cópia completa», com o mesmo histórico.

**Desempenho do painel**
- **«O que mais pesa»:** a Visão geral e as páginas de CPU, Memória, Disco e Rede listam as aplicações que mais usam cada recurso (somando os processos com o mesmo nome), os serviços do sistema, os containers e quem tem mais ligações.
- A Visão geral desenha-se logo com as métricas; alertas, serviços e aplicações preenchem-se a seguir. Os pedidos de arranque saem em paralelo com a verificação da sessão.
- Leituras lentas (serviços, alertas, firewall, fail2ban, atualizações) servem o último valor e renovam-se em segundo plano, e um aquecimento mantém-nas prontas: a página Rede deixou de demorar vários segundos.
- O CPU por processo passa a ser medido em todos os processos, não só nos 50 com mais memória.

</details>

<a name="v0-8-0"></a>

## 0.8.0 · 2026-12-02

<img src="../assets/v1/cl-0.8.0-pt.svg" width="100%" alt="0.8.0 · 2026-12-02 — Sites e aplicações redesenhados, backups cifrados para a nuvem, ecrã de estado no monitor do servidor e inglês por omissão"/>

<details>
<summary>Ler as 26 alterações da 0.8.0</summary>

> **Depois de atualizar corre outra vez o comando de instalação:** instala o restic e o rclone, ativa o ecrã do monitor e aplica os novos limites do serviço, coisas que a atualização pelo painel não altera.

**Sites e aplicações, redesenhados**
- Cartões novos: nome, endereço, estado, repositório, versão publicada e aviso de atualização; os teus projetos aparecem primeiro e o que já estava no servidor depois.
- Página de cada aplicação refeita, com cabeçalho, resumo, tráfego, verificações, atividade do projeto e atalhos. As aplicações detetadas no Docker ganham página própria, com containers, portas, domínios e pastas.
- A atividade recente da Visão geral passa a lista, sem barras de deslocamento.
- Corrigidas as bolas de aviso do menu das definições e a janela da cor personalizada, que agora abre junto ao respetivo cartão.

**Cópias de segurança, de raiz**
- Cópias automáticas (diárias, semanais ou a cada poucas horas) ou quando quiseres, para vários destinos ao mesmo tempo: outro disco, outro servidor por SFTP, Google Drive, Dropbox, OneDrive, S3 e compatíveis, Backblaze B2 ou qualquer serviço do rclone.
- Entras na conta Google, Dropbox, OneDrive ou Box a partir do painel e escolhes a pasta; MEGA por email e palavra-passe. Escolha do disco com montagem segura (nunca formata).
- Só vai o que mudou, comprimido e cifrado (restic). Inclui bases de dados, volumes, sites, dados do painel e as pastas que escolheres; retenção automática, teste de ligação por destino e reposição por ficheiros ou bases de dados.
- A chave das cópias pode ser exportada e importada. `/home` e `/root` ficam de fora: o serviço do painel não lhes tem acesso.

**Ecrã de estado no monitor do servidor**
- Com um monitor ligado diretamente, o servidor mostra um ecrã fixo com gráficos de CPU, memória, disco e rede, sites e monitores online ou offline, avisos e estado das cópias. Aparece em cada arranque em ecrã inteiro (tty1; com ambiente gráfico, tty11), com saúde do sistema, discos e processos, e letra grande em monitores grandes. Corrige os serviços que não apareciam. `sudo xdc-screen enable|disable|status`.

**Domínios, proxies e firewall**
- Os domínios de Nginx, Nginx Proxy Manager, Traefik, Apache, Caddy e Cloudflare Tunnel aparecem com destino, pasta, certificado e estado do DNS.
- «Encaminhar domínio» para um container, porta, pasta ou outro endereço, pelo Nginx ou pelo Nginx Proxy Manager.
- A firewall mostra quem chega a cada serviço e muda-o num clique; com o UFW desligado as regras guardadas continuam visíveis.

**Adaptação ao servidor**
- Painel de compatibilidade em *Servidor → Hardware*, com orientações para o Mac mini 2018 e outros Mac com chip T2.
- Novo ajuste que impede o servidor de suspender (o instalador aplica-o em computadores sem bateria); instala sensores e ferramentas de discos em máquinas físicas.
- Para verificar o DNS atrás de um router, o painel pergunta o IP público a `1.1.1.1` (desliga-se com `XDC_NO_PUBLIC_LOOKUP=1`).

**Desempenho e definições**
- Barra lateral imediata, páginas guardadas em cache, respostas comprimidas, gráficos mais leves e modo de efeitos «Leve».
- Definições reorganizadas por grupos, com pesquisa.

**Idiomas**
- O inglês passa a ser o idioma por omissão e cobre o painel todo; o instalador pergunta o idioma. Espanhol, francês e alemão usam o inglês no que ainda não têm.
- Português do Brasil muito melhor: ordens na forma «você», vocabulário e gerúndio.
- Seletores de idioma e país com bandeiras.

**Interface**
- A barra lateral, ao abrir, empurra o conteúdo em vez de o tapar, e os textos revelam-se sem se deslocarem.
- Entrada e criação de conta redesenhadas; página do código do GitHub nova, sem o código a partir em duas linhas.
- Cor personalizada com escolha de tema escuro, claro ou automático.
- Gráficos, janelas e separadores afinados; correções em telemóvel e tablet.

**Correções**
- Tabelas com células muito grandes já abrem e exportam para CSV.
- Totais de rede sem interfaces virtuais, avisos de firewall e de exposição mais certos e notificações de cópias em falta.

</details>

<a name="v0-7-0"></a>

## 0.7.0 · 2026-12-02

<img src="../assets/v1/cl-0.7.0-pt.svg" width="100%" alt="0.7.0 · 2026-12-02 — Desenho novo, segundo as orientações da Apple"/>

<details>
<summary>Ler as 12 alterações da 0.7.0</summary>

- Vidro líquido só na navegação (barra lateral, barra do topo, janelas, menus e avisos); o conteúdo usa materiais normais, com cantos concêntricos, botões em cápsula e tipografia do sistema. Respeita «reduzir transparência», «reduzir movimento» e «aumentar contraste».
- A barra lateral recolhe-se aos ícones e abre por cima do conteúdo ao passar o rato ou com o teclado; um botão fixa-a aberta. No tema claro passa a ser clara.

**Bases de dados com página própria**
- Cada base tem a sua página: tabelas, dados (pesquisa, ordenação, paginação), estrutura, índices e relações, consola SQL com exportação CSV, ligações e utilizadores.
- Criar, editar e apagar linhas; desenhar tabelas e acrescentar colunas, com pré-visualização do SQL. Eliminar uma tabela faz primeiro uma cópia.
- Funciona com PostgreSQL e MariaDB instalados no sistema **ou dentro do Docker**, incluindo backups e utilizadores.

**Aplicações Docker ligadas ao Git**
- Uma aplicação Compose que já existia no servidor pode ser ligada a um repositório: o painel constrói a imagem, recria só esse serviço, confirma que fica de pé e repõe a versão anterior se falhar. Guarda as versões para reverter e pode publicar automaticamente.
- Desligar do Git não remove nada do servidor.

**Idioma e seletores**
- Novo idioma: **Português (Brasil)**, escolhido sozinho em navegadores `pt-BR`. Adapta vocabulário, tratamento por «você», datas e números; nomes de tabelas, ficheiros e containers não são alterados.
- Listas de seleção novas em todo o painel, com marca no escolhido, grupos, pesquisa nas listas longas e teclado; em telemóveis mantém-se o seletor do sistema. Caixas de verificação e opções redesenhadas.

**Limpeza**
- *Manutenção → Limpeza do servidor* mostra quanto cada item liberta e a lista do que vai ser apagado; as versões antigas de imagens com nome também são removidas (antes só saíam imagens sem nome), escolhendo quantas manter.

**Correções vistas num servidor real**
- O mesmo disco deixa de aparecer duas vezes (o `/var/tmp` privado do serviço), o tipo de chassis perde o símbolo estranho, o inventário já não diz «há há», «1 ligação» fica no singular e a Visão geral e *Sites e aplicações* contam as aplicações da mesma forma.

**Marca**
- «X DELTA CORE» no ecrã de entrada, na barra lateral e no rodapé liga a [xdeltacore.com](https://xdeltacore.com).

</details>

<a name="v0-6-0"></a>

## 0.6.0 · 2026-12-02

<img src="../assets/v1/cl-0.6.0-pt.svg" width="100%" alt="0.6.0 · 2026-12-02 — Adapta-se a um servidor que já está a funcionar"/>

<details>
<summary>Ler as 11 alterações da 0.6.0</summary>

- Deteta, só em leitura, o que já corre no servidor: aplicações no Docker (projetos Compose e containers), serviços systemd criados pelo administrador, proxies Nginx (no sistema ou dentro do Docker, incluindo o Nginx Proxy Manager) e etiquetas do Traefik.
- *Sites e aplicações* mostra essas aplicações, com estado, tecnologia, domínios e ações. *Domínios e SSL* ganha o separador **Neste servidor** e lista os certificados geridos por outros proxies.
- O painel já não instala o Nginx por cima de um proxy que ocupa as portas 80/443, nem substitui programas instalados por outra via (por exemplo o `docker-ce`).

**Aplicações completas**
- Novo tipo de projeto: frontend (React, Vite…) e backend (ASP.NET, Node.js ou Python) no mesmo endereço. O assistente analisa o repositório todo, verifica os ficheiros de arranque e cria um serviço por componente.
- A verificação de saúde espera pelo arranque, aceita APIs sem página inicial e mostra o registo do serviço quando falha. Variáveis como `ConnectionStrings__Default` já são aceites.

**Eliminar e limpar**
- Eliminar sites (com ou sem ficheiros), aplicações, containers, imagens, volumes, redes e stacks, sempre com confirmação. Limpeza de imagens antigas, mantendo as versões recentes.
- Remover pacotes instalados pelo painel (mantém configurações e dados).

**Catálogos e operações**
- *Containers → Catálogo*: 16 aplicações prontas a instalar, com palavras-passe geradas no servidor e, por omissão, publicadas só em `127.0.0.1`.
- O cartão de cada instalação mostra o progresso, com registo ao vivo; clicar outra vez já não a repete.

**Correções**
- A saída longa de comandos já não é cortada (faltavam serviços como o Docker na lista).
- Projetos Node sem `package-lock.json` já podem ser compilados.

</details>

<a name="v0-5-0"></a>

## 0.5.0 · 2026-12-01

<img src="../assets/v1/cl-0.5.0-pt.svg" width="100%" alt="0.5.0 · 2026-12-01 — Cinco idiomas, uma visita guiada por todas as subpáginas e uma auditoria às 38 páginas"/>

<details>
<summary>Ler as 8 alterações da 0.5.0</summary>

**Idiomas**
- A interface passa a existir em **português, inglês, espanhol, francês e alemão** (*Definições → Geral*). A tradução é feita no navegador a partir de uma tabela pequena (`web/i18n.js`): sem pedidos extra, sem bibliotecas e sem peso no servidor. O que ainda não estiver traduzido fica em português.

**Tour guiado**
- O tour já aparece **por cima de tudo**, também dentro de janelas (antes ficava cortado e desformatado).
- O tour de cada página percorre agora **todas as subpáginas**: Servidor (CPU, memória, armazenamento, rede, processos, sistema, ajustes, manutenção, tarefas, acessos, disponibilidade), Rede e firewall, Containers, Serviços e Definições.

**Interface**
- *Manutenção*: o cartão de reiniciar o servidor foi redesenhado (antes aparecia desformatado) e explica o que acontece.
- Janelas do tour com o mesmo material de vidro do resto do painel.
- Aviso de nova versão em vidro e bem arrumado no telemóvel (antes o título partia-se uma palavra por linha).
- Auditoria das 38 páginas e subpáginas em escuro, claro, 1280 px e 390 px: sem transbordos, sem erros na consola e com áreas de toque de 24 px ou mais.

**Documentação**
- `README`, `CONTRIBUTING` e `CHANGELOG` em português e inglês, com seletor de idioma no topo de cada um, e escritos para quem visita o repositório.

</details>

<a name="v0-4-0"></a>

## 0.4.0 · 2026-12-01

<img src="../assets/v1/cl-0.4.0-pt.svg" width="100%" alt="0.4.0 · 2026-12-01 — Licença própria e assinaturas, contribuições com CLA, desenho em vidro e instalador num só comando"/>

<details>
<summary>Ler as 16 alterações da 0.4.0</summary>

**Licença, autoria e contribuições**
- Licença própria, a [XDC Source-Available License 1.0](../../LICENSE): uso gratuito (também em empresas), sem modificar, revender, redistribuir nem oferecer como serviço. [NOTICE](../../NOTICE) com as marcas.
- Assinatura `XDC-SIG` em cada ficheiro de código; o painel confere-as ao arrancar e não arranca se faltarem. `scripts/sign.py` assina ficheiros novos e `--check` verifica.
- Acordo de contribuição ([CLA](CLA.md)) com bot no GitHub, [CONTRIBUTING](CONTRIBUTING.md), `CODEOWNERS` e testes automáticos em cada pull request.

**Interface**
- Desenho «glass»: fundo com luz ambiente, cartões, barras, janelas e menus translúcidos, separadores em cápsula, botões com relevo e entrada suave das páginas. Respeita «reduzir transparência» e «reduzir movimento».
- Ecrã de instalação e de login redesenhados: logótipo no topo com «X DELTA CORE» ao lado, cartão ao centro, sem deslizar em portátil ou telemóvel.
- Auditoria de todas as páginas (escuro, claro, 1024 px e telemóvel): contraste dos botões e textos, áreas de toque de 24 px, cartões de interfaces de rede sem transbordar, caminho do topo com o nome do separador e reticências, editor da marca no telemóvel.
- Rodapé e *Definições → Atualizações* mostram a versão (`v0.4.0`) além do commit.

**Cópias e auditoria**
- Cópias do painel (*snapshots*) cifradas e restauráveis, e uma cópia automática antes de cada atualização.
- *Exportar tudo (CSV)* na auditoria: registo completo (até 100 000 linhas), só administradores, com proteção contra fórmulas em folhas de cálculo.

**Instalador e atualizações**
- Comando único e público, sem token: `curl -fsSL …/install.sh | sudo bash`. No fim mostra «TUDO PRONTO — DASHBOARD ATIVO» com o comando de Port Forwarding já preenchido, o endereço a abrir e a chave de instalação.
- `--uninstall` remove o painel; `--uninstall --purge` remove também dados, sites e APIs publicados, contas `xdc-*` e `xdcadmin`, regras de cron, sudo, SSH, Fail2ban e kernel. Pode repetir-se sem erro e funciona por `curl | bash`.
- As atualizações recusam versões sem as assinaturas do autor antes de tocarem em qualquer ficheiro e levam também `LICENSE`, `NOTICE`, `CLA.md`, `CONTRIBUTING.md` e `CHANGELOG.md`.
- A extração das atualizações usa o filtro seguro do Python (compatível com 3.14).

**Correções**
- A página *Manutenção* já não falha em discos grandes (o `du` demorava e a página devolvia erro).
- Ficheiro de ambiente sem comentários na mesma linha (o systemd tratava-os como parte do valor e o painel não arrancava).
- Instalador corrigido para `curl | bash` e para servidores sem painel instalado.

</details>

<a name="v0-3-0"></a>

## 0.3.0 · 2026-12-01

<img src="../assets/v1/cl-0.3.0-pt.svg" width="100%" alt="0.3.0 · 2026-12-01 — Um terminal real e um navegador de ficheiros no browser, manutenção, tarefas agendadas, acesso SSH e disponibilidade"/>

<details>
<summary>Ler as 12 alterações da 0.3.0</summary>

**Consola e administração**
- **Consola** no navegador: terminal real (cores, `vim`, `htop`) com copiar e colar pelo botão direito, e navegador de ficheiros estilo SFTP. Só administradores, com palavra-passe, fica na auditoria e fecha após 20 minutos sem teclas.
- **Manutenção:** espaço por pasta e limpeza segura de caches, logs e imagens Docker.
- **Tarefas agendadas** (cron) com horários em linguagem simples e log de cada execução.
- **Acessos SSH:** utilizadores só com chave e desligar a palavra-passe com travões anti-bloqueio.
- **Disponibilidade:** monitor de sites e portas com aviso por email ou Telegram.

**Segurança e guias**
- O painel só abre por túnel SSH por defeito (acesso direto opcional, com palavra-passe).
- Conta Linux própria da consola (`xdcadmin`), sem palavra-passe e sem login por SSH.
- Instalação automática de Node.js, Nginx, PHP e Docker conforme o tipo de projeto.
- Ajustes de desempenho e segurança com perfis, valores editáveis e recomendado ao lado do atual; firewall com **configuração recomendada** e nota de A a D.
- Erros de operações explicados em português, com a causa real e o que fazer.
- **Tour guiado** completo do painel e botão «?» nas janelas.
- Escolha do repositório GitHub numa lista; instalação por um único comando com chave de setup.

**Correções:** serviços sem `MainPID`, endereços de loopback classificados como locais, regressões de permissões e caminhos em Linux, script da VM de testes retoma VMs existentes.

</details>

<a name="v0-2-0"></a>

## 0.2.0 · 2026-11-30

<img src="../assets/v1/cl-0.2.0-pt.svg" width="100%" alt="0.2.0 · 2026-11-30 — Utilizadores, funções e 2FA, segredos cifrados, ligação ao GitHub, bases de dados, containers e firewall"/>

<details>
<summary>Ler as 8 alterações da 0.2.0</summary>

- **Utilizadores e funções** (administrador, operador, só leitura) e **2FA** por código.
- Segredos cifrados em repouso (tokens, palavras-passe SMTP, segredos 2FA); a chave fica fora da base de dados.
- **GitHub:** ligar a conta por OAuth, contas guardadas cifradas e escolha de repositórios.
- **Projetos:** Python e Docker Compose, envio manual de ficheiros e acesso por IP e porta (com pergunta sobre a firewall) além de domínio.
- **Bases de dados:** explorador, SQL, utilizadores, backups agendados com retenção e restauro (PostgreSQL e MariaDB).
- **Containers** e stacks Compose com modelos prontos; firewall UFW e firewalld, Fail2ban e IPs bloqueados.
- Monitorização de hardware e temperatura, alertas por email e Telegram, gestor de ficheiros, assistente de criação de projetos.
- Script `dev-vm.ps1` para criar uma VM Ubuntu no Hyper-V de testes.

</details>

<a name="v0-1-0"></a>

## 0.1.0 · 2026-11-30

<img src="../assets/v1/cl-0.1.0-pt.svg" width="100%" alt="0.1.0 · 2026-11-30 — Primeira versão: visão geral ao vivo, sites e APIs a partir do GitHub, domínios e SSL, e atualizações do próprio painel"/>

<details>
<summary>Ler as 6 alterações da 0.1.0</summary>

Primeira versão do painel.
- Visão geral em tempo real (CPU, memória, disco, rede), gráficos suaves e página do servidor com processos, serviços e logs.
- **Sites e aplicações** a partir do GitHub (estáticos, Node.js e PHP): releases com rollback atómico, deploy automático por webhook assinado, variáveis de ambiente, utilizadores de sistema isolados e builds sem root.
- **APIs protegidas** com chaves, âmbitos, limites e isolamento.
- **Domínios e SSL:** domínio principal, subdomínios, Cloudflare e Let's Encrypt.
- **Atualizações do painel** a partir do repositório, com cópia de segurança, teste de arranque e reversão automática.
- Instalador `install.sh` idempotente (serviço systemd, ambiente Python, dados em `/var/lib/xdc-panel`), interface em português sem build, cookie HttpOnly, CSRF, tentativas limitadas e fila de operações auditada.

</details>

<br/>

<img src="../assets/v1/footer-pt.svg" width="100%" alt="XDC Keel, da X Delta Core. Faro, Portugal. XDC Source-Available License 1.0."/>
