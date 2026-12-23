/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:146aae547b50f995 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
'use strict';
/* Tour guiado: explica o painel passo a passo, página a página e janela a janela (modais, assistentes, formulários).
   Cada passo destaca um elemento com um foco animado e um cartão de texto. Os passos podem navegar para outra página (`go`).
   O progresso fica no navegador (localStorage); nada é enviado ao servidor. */

const TOUR_GLOSSARY = () => {
  const badges = [['ok', 'Ativo · Online · Concluído', 'tudo bem'], ['info', 'Informação', 'só para saberes'], ['warn', 'Atenção · Recomendado', 'merece a tua atenção'], ['bad', 'Erro · Crítico · Em baixo', 'precisa de ação'], ['mute', 'Inativo · Pausado', 'sem atividade']];
  const icons = [['play', 'Iniciar'], ['stop', 'Parar'], ['refresh', 'Reiniciar ou atualizar'], ['edit', 'Editar'], ['trash', 'Apagar (pede confirmação)'], ['terminal', 'Ver logs ou saída'], ['download', 'Instalar ou descarregar'], ['upload', 'Enviar ficheiros'], ['lock', 'HTTPS e segurança'], ['key', 'Chaves SSH e de API'], ['shield', 'Firewall'], ['globe', 'Sites e domínios'], ['folder', 'Ficheiros'], ['copy', 'Copiar'], ['external', 'Abrir noutro separador'], ['search', 'Verificar'], ['clock', 'Tarefas agendadas'], ['activity', 'Monitor ao vivo'], ['power', 'Reiniciar o servidor'], ['bell', 'Notificações'], ['compass', 'Tour guiado']];
  return `<div class="tour-gloss"><h4>Estados (etiquetas coloridas)</h4><div class="tg-badges">${badges.map(([t, l, d]) => `<span>${badge(t, l)}<small>${d}</small></span>`).join('')}</div><h4>Ícones</h4><div class="tg-icons">${icons.map(([i, l]) => `<span>${H.tile(i, '', 'sm')}<small>${l}</small></span>`).join('')}</div><p class="muted">Vermelho = ação destrutiva · azul = principal · verde = bom · amarelo = atenção. Qualquer ação perigosa pede sempre confirmação.</p></div>`;
};

const TOURS = {
  /* ---------- geral ---------- */
  global: {
    title: 'Conhece o painel', steps: [
      { welcome: true, title: 'Bem-vindo ao XDC Control', text: 'Este painel gere o teu servidor Linux: sites e aplicações, bases de dados, containers, domínios, firewall e até um terminal. Em 2 minutos mostramos onde está cada coisa. Podes sair quando quiseres e voltar ao tour na bússola do topo.' },
      { sel: '#main-nav', side: 'right', title: 'Menu principal', text: 'Aqui navegas por tudo: <strong>Monitorização</strong> (visão geral e servidor), <strong>Aplicações</strong> (sites, APIs, bases de dados, containers, serviços), <strong>Rede</strong> (domínios e firewall) e <strong>Sistema</strong> (consola e definições).' },
      { sel: '.server-row', side: 'right', title: 'O teu servidor', text: 'O nome e o uso de CPU, memória e disco ao vivo. Clica para abrir os detalhes do servidor: temperatura, hardware, ajustes, tarefas agendadas, acessos SSH e muito mais.' },
      { sel: '#command-search', side: 'bottom', title: 'Pesquisa rápida (Ctrl K)', text: 'Procura páginas, sites e ações sem tirar as mãos do teclado. Escreve “firewall”, “novo site” ou o nome de um projeto e carrega em Enter.' },
      { sel: '#connection', side: 'bottom', title: 'Ligação ao vivo', text: 'Verde e “Em direto”: os gráficos recebem dados do servidor a cada poucos segundos. Se mudar para “A restabelecer”, o painel volta a ligar sozinho.' },
      { sel: '#activity', side: 'bottom', title: 'Notificações e operações', text: 'Alertas (disco cheio, certificados a expirar, serviços falhados) e o estado das operações em curso, como deploys e instalações. Um ponto a piscar significa que há algo a decorrer.' },
      { sel: '#theme-dots', side: 'bottom', title: 'Tema de cor', text: 'Escolhe a cor de destaque do painel. A escolha fica guardada neste navegador.' },
      { sel: '[data-action="guide-index"]', side: 'bottom', title: 'Guias e tutoriais', text: 'Tutoriais passo a passo para serviços externos, como ligar um domínio na Cloudflare ou criar um token do GitHub.' },
      { sel: '.account', side: 'top', title: 'A tua conta', text: 'Definições (engrenagem) e terminar sessão. A sessão expira sozinha por segurança e o painel pede sempre o login.' },
      { title: 'Ícones e cores', html: TOUR_GLOSSARY, wide: true, text: 'Esta legenda aplica-se ao painel inteiro.' },
      { title: 'Pronto!', text: 'Cada página tem o seu tour próprio (botão da bússola → “Tour desta página”) e cada janela tem um botão <strong>?</strong> no canto com a explicação do que está a ver.' },
    ],
  },
  glossary: { title: 'Ícones e estados', steps: [{ title: 'O que significa cada ícone e cor', html: TOUR_GLOSSARY, wide: true, text: '' }] },

  /* ---------- páginas ---------- */
  overview: {
    title: 'Visão geral', steps: [
      { sel: '.page-head', title: 'Visão geral do servidor', text: 'O resumo de tudo: estado de saúde, consumo de recursos e projetos. Mostra alertas que precisam da tua atenção logo no topo.' },
      { sel: '#content .kpi', side: 'bottom', title: 'Indicadores ao vivo', text: 'CPU, memória, disco, rede, swap e projetos publicados. Clica num cartão para abrir a página de detalhe, com as aplicações e processos que mais consomem.' },
      { sel: '[data-action="period"]', side: 'bottom', title: 'Período dos gráficos', text: 'Escolhe 1 hora, 6 horas, 24 horas ou 7 dias. O histórico fica guardado no próprio servidor.' },
      { sel: '[data-action="pause-live"]', side: 'bottom', title: 'Pausar o direto', text: 'Congela os gráficos para analisares com calma. Volta a clicar para retomar.' },
      { sel: '#content svg.chart', side: 'top', title: 'Gráficos suaves', text: 'Curvas com grelha e eixos. Passa o rato por cima para ver o valor e a hora de cada ponto. A linha tracejada amarela indica o limite recomendado.' },
      { sel: '[data-action="new-site"]', side: 'left', title: 'Novo projeto', text: 'O assistente cria um site ou aplicação em 5 passos: escolhes o repositório do GitHub ou ficheiros, o painel deteta o tipo, define o endereço e publica.' },
    ],
  },
  server: {
    title: 'Servidor', steps: [
      { sel: '.page-head', title: 'O servidor em detalhe', text: 'Nome, sistema operativo, kernel, IPs e há quanto tempo está ligado. Um aviso “Reinício pendente” aparece quando há atualizações que o exigem.' },
      { sel: '[data-action="power-open"]', side: 'bottom', title: 'Reiniciar o servidor', text: 'Reinicia ou desliga o servidor com a tua palavra-passe. Podes cancelar nos 5 segundos antes de arrancar. O painel espera e volta sozinho.' },
      { sel: '.tabs', side: 'bottom', title: 'Separadores', text: 'Resumo, CPU, memória, armazenamento, rede, processos, temperatura, hardware e ajustes, mais Manutenção, Tarefas agendadas, Acessos SSH e Disponibilidade.' },
      { go: 'server/cpu', sel: '#content .panel', side: 'top', title: 'CPU', text: 'Uso total e por núcleo, carga média e os processos que mais consomem. Útil para perceber se o servidor está a ficar curto.' },
      { go: 'server/memoria', sel: '#content .panel', side: 'top', title: 'Memória', text: 'RAM usada, em cache e livre, mais o swap. Cache alta é normal: o Linux usa a memória livre para acelerar o disco.' },
      { go: 'server/armazenamento', sel: '#content .panel', side: 'top', title: 'Armazenamento', text: 'Discos e partições, espaço livre e velocidade de leitura e escrita.' },
      { go: 'server/rede', sel: '#content .panel', side: 'top', title: 'Rede', text: 'Tráfego de entrada e saída por interface, em tempo real.' },
      { go: 'server/processos', sel: '#content .panel', side: 'top', title: 'Processos', text: 'Lista dos processos a correr, ordenável por CPU ou memória. Útil para encontrar o que está a abrandar o servidor.' },
      { go: 'server/sistema', sel: '#content .panel', side: 'top', title: 'Sistema', text: 'Versão do Linux, kernel, hardware, temperaturas e há quanto tempo o servidor está ligado.' },
      { go: 'server/ajustes', sel: '.tune-page .profiles', side: 'bottom', title: 'Ajustes de desempenho', text: 'Escolhe um perfil (Sites e APIs, Bases de dados, Segurança máxima…) e o painel seleciona os ajustes certos. Podes alterar valores com o slider antes de aplicar e reverter cada um depois.' },
      { sel: '.tune-score', side: 'right', title: 'Pontuação', text: 'Quantos ajustes recomendados já estão ativos. Quanto mais perto de 100, melhor afinado está o servidor.' },
      { go: 'server/manutencao', sel: '[data-action="ops-clean"]', side: 'left', title: 'Manutenção', text: 'Mostra o espaço por pasta e limpa caches, logs antigos e imagens Docker sem apagar dados dos teus sites.' },
      { go: 'server/cron', sel: '[data-action="cron-new"]', side: 'left', title: 'Tarefas agendadas', text: 'Corre comandos sozinho, por exemplo uma cópia de segurança às 03:00. Escolhes o horário numa lista, e cada execução fica registada.' },
      { go: 'server/acessos', sel: '[data-action="linuxuser-new"]', side: 'left', title: 'Acessos SSH', text: 'Cria utilizadores só com chave SSH e autoriza ou remove chaves. Depois podes desligar a palavra-passe no SSH, que é a proteção mais forte contra ataques.' },
      { go: 'monitoring/disponibilidade', sel: '[data-action="uptime-new"]', side: 'left', title: 'Disponibilidade', text: 'Vigia sites e portas de minuto a minuto e avisa por email ou Telegram quando caem e quando voltam.' },
    ],
  },
  sites: {
    title: 'Sites e aplicações', steps: [
      { sel: '.page-head', title: 'Os teus projetos', text: 'Cada site ou aplicação tem o seu próprio utilizador isolado, domínio, certificado e histórico de publicações com rollback.' },
      { sel: '[data-action="new-site"]', side: 'left', title: 'Criar um projeto', text: 'Liga o GitHub ou envia ficheiros. O painel instala sozinho o que faltar (Node.js, Nginx, PHP, Docker…) e mostra tudo no log.' },
      { sel: '.statusbar', side: 'bottom', title: 'Resumo', text: 'Quantos projetos estão publicados, com problemas ou à espera de deploy.' },
      { sel: '#content .panel', side: 'top', title: 'Lista de projetos', text: 'Abre um projeto para ver deploys, logs, variáveis de ambiente, ficheiros, domínio e definições.' },
    ],
  },
  apis: { title: 'APIs protegidas', steps: [
    { sel: '.page-head', title: 'APIs com chave', text: 'Publica uma API interna atrás de um gateway que verifica chaves, limites de pedidos e IPs antes de deixar passar.' },
    { sel: '[data-action="api-new"]', side: 'left', title: 'Nova API', text: 'Indicas o endereço interno e o painel cria o domínio, o Nginx e a primeira chave.' },
    { sel: '.statusbar', side: 'bottom', title: 'Uso', text: 'Pedidos, recusas e chaves ativas de hoje.' },
  ] },
  databases: { title: 'Bases de dados', steps: [
    { sel: '.page-head', title: 'Bases de dados', text: 'PostgreSQL, MariaDB/MySQL e containers são detetados automaticamente. As consultas são só de leitura até ativares a escrita.' },
    { sel: '[data-action="db-create"]', side: 'left', title: 'Criar uma base de dados', text: 'Cria a base e um utilizador próprio com palavra-passe gerada, que só vês uma vez.' },
    { sel: '.statusbar', side: 'bottom', title: 'Resumo', text: 'Motores, bases e espaço ocupado.' },
  ] },
  containers: { title: 'Containers', steps: [
    { sel: '.page-head', title: 'Docker', text: 'Containers, stacks Compose, imagens, volumes e redes. Um container corre isolado com a sua própria versão do software e é fácil de apagar.' },
    { sel: '[data-action="stack-new"]', side: 'left', title: 'Publicar stack', text: 'Escolhe um modelo pronto (PostgreSQL, MariaDB, Redis, Uptime Kuma) ou cola o teu docker-compose.yml. O painel valida e gera as palavras-passe.' },
    { sel: '#content .tabs', side: 'bottom', title: 'Separadores', text: 'Navega entre containers, stacks, imagens, volumes e redes.' },
    { sel: '[data-action="page-refresh"]', side: 'left', title: 'Atualizar', text: 'A página atualiza sozinha, mas podes forçar com este botão.' },
    { go: 'containers/stacks', sel: '#content .panel', side: 'top', title: 'Stacks', text: 'Grupos de containers definidos num ficheiro Compose. Podes iniciar, parar e atualizar o grupo todo de uma vez.' },
    { go: 'containers/imagens', sel: '#content .panel', side: 'top', title: 'Imagens', text: 'Os modelos descarregados que dão origem aos containers. As que não usas podem ser apagadas para libertar espaço.' },
    { go: 'containers/volumes', sel: '#content .panel', side: 'top', title: 'Volumes', text: 'Onde os containers guardam dados permanentes. Apagar um volume apaga os dados, por isso o painel pede confirmação.' },
    { go: 'containers/redes', sel: '#content .panel', side: 'top', title: 'Redes', text: 'As redes virtuais que ligam containers entre si.' },
  ] },
  services: { title: 'Serviços', steps: [
    { sel: '.page-head', title: 'Serviços do sistema', text: 'Programas instalados no próprio servidor e geridos pelo systemd: Nginx, PostgreSQL, Redis, Fail2ban…' },
    { sel: '#content .notice', side: 'bottom', title: 'Serviço ou container?', text: 'Um serviço é mais leve e arranca com o servidor. Um container é isolado e fácil de remover. Para produção usa serviços; para experimentar usa containers.' },
    { sel: '#content .tabs', side: 'bottom', title: 'Instalados, catálogo e atualizações', text: 'Vê o que está a correr, instala novos componentes pelo catálogo e atualiza os pacotes do sistema. A lista atualiza sozinha quando termina.' },
    { go: 'services/catalogo', sel: '#content .panel', side: 'top', title: 'Catálogo', text: 'Componentes prontos a instalar com um clique. O painel trata da instalação e mostra o progresso no log.' },
  ] },
  domains: { title: 'Domínios e SSL', steps: [
    { sel: '.page-head', title: 'Domínios e HTTPS', text: 'Liga o teu domínio uma vez e cria subdomínios num só passo: DNS, Nginx e certificado tratados pelo painel.' },
    { sel: '[data-action="zone-new"]', side: 'top', title: 'Ligar o domínio principal', text: 'Com a Cloudflare o painel cria os registos DNS sozinho. Noutro fornecedor, crias um registo wildcard uma só vez.' },
    { sel: '[data-action="sub-new"]', side: 'left', title: 'Criar subdomínio', text: 'Escolhes o nome e o destino (pasta, projeto, aplicação local ou redirecionamento).' },
    { sel: '[data-action="guide"]', side: 'bottom', title: 'Tutorial da Cloudflare', text: 'Passo a passo para criar o token certo, sem permissões a mais.' },
  ] },
  network: { title: 'Rede e firewall', steps: [
    { sel: '.page-head', title: 'Rede e firewall', text: 'Regras e política da firewall, portas expostas, bloqueios automáticos e ligações em curso.' },
    { sel: '.statusbar', side: 'bottom', title: 'Pontuação de proteção', text: 'Quanto mais perto de 100, mais protegido. Cada recomendação pendente tira pontos.' },
    { sel: '[data-action="fw-rec-open"]', side: 'bottom', title: 'Configuração recomendada', text: 'O painel analisa portas, regras, SSH, painel, Fail2ban e kernel e propõe uma configuração segura. Escolhes o que aplicar; o SSH é sempre garantido primeiro.' },
    { sel: '#content .tabs', side: 'bottom', title: 'Separadores', text: 'Firewall, portas, Fail2ban, ligações e interfaces.' },
    { go: 'network/fw', sel: '#content .panel', side: 'top', title: 'Firewall', text: 'As regras ativas e a política por omissão. Cada regra permite ou bloqueia uma porta, e o SSH fica sempre protegido.' },
    { go: 'network/ports', sel: '#content .panel', side: 'top', title: 'Portas', text: 'O que está à escuta no servidor e se está exposto à internet ou só a este computador.' },
    { go: 'network/f2b', sel: '#content .panel', side: 'top', title: 'Fail2ban', text: 'Bloqueia sozinho os IPs que falham o login várias vezes. Vês aqui os bloqueados e podes desbloquear.' },
    { go: 'network/conn', sel: '#content .panel', side: 'top', title: 'Ligações', text: 'As ligações abertas neste momento, com origem, destino e estado.' },
    { go: 'network/if', sel: '#content .panel', side: 'top', title: 'Interfaces', text: 'As placas de rede, os seus endereços IP e o tráfego de cada uma.' },
  ] },
  console: { title: 'Consola', steps: [
    { sel: '.page-head', title: 'Consola do servidor', text: 'Um terminal real no navegador e um navegador de ficheiros estilo SFTP. Só administradores, e tudo fica na auditoria.' },
    { sel: '[data-console-view="terminal"]', side: 'bottom', title: 'Terminal', text: 'Pede a tua palavra-passe, abre como root ou outro utilizador e funciona como SSH: cores, vim, htop, histórico (Shift+PgUp).' },
    { sel: '#console-stage', side: 'top', title: 'Copiar e colar', text: 'Clica com o botão direito para copiar ou colar. Também funcionam Ctrl+Shift+C e Ctrl+V. Fecha sozinho após 20 minutos sem teclas.' },
    { sel: '[data-console-view="files"]', side: 'bottom', title: 'Ficheiros (SFTP)', text: 'Navega por todas as pastas, cria pastas, envia, descarrega, renomeia e apaga. As pastas essenciais do sistema estão protegidas.' },
    { sel: '[data-action="power-open"]', side: 'left', title: 'Reiniciar', text: 'Reinicia ou desliga o servidor com a palavra-passe.' },
  ] },
  settings: { title: 'Definições', steps: [
    { sel: '.page-head', title: 'Definições', text: 'Preferências, marca, atualizações do painel, GitHub, segurança, logs, auditoria, tarefas e instalação.' },
    { sel: '#content .tabs, #content .settings-nav, #content nav', side: 'bottom', title: 'Secções', text: '<strong>Atualizações do painel</strong>: o painel avisa quando há versão nova e atualiza sem perder dados. <strong>Segurança</strong>: acesso só por túnel SSH, palavra-passe, 2FA e sessões. <strong>Auditoria</strong>: quem fez o quê.' },
    { go: 'settings/geral', sel: '#content .panel', side: 'top', title: 'Geral e idioma', text: 'Nome do servidor, fuso horário e o <strong>idioma do painel</strong>. A alteração é imediata e fica guardada neste navegador.' },
    { go: 'settings/aparencia', sel: '#content .panel', side: 'top', title: 'Aparência e marca', text: 'Tema claro ou escuro, cor de destaque e o nome que aparece no topo.' },
    { go: 'settings/atualizacoes', sel: '#content .panel', side: 'top', title: 'Atualizações do painel', text: 'Mostra a versão instalada e quando há uma nova. Atualiza sem perder dados e volta atrás sozinho se algo falhar.' },
    { go: 'settings/copias', sel: '#content .panel', side: 'top', title: 'Cópias do painel', text: 'Cópias de segurança dos dados do próprio painel, para restaurar se for preciso.' },
    { go: 'settings/github', sel: '#content .panel', side: 'top', title: 'GitHub', text: 'Liga a tua conta para publicar repositórios privados e receber atualizações automáticas.' },
    { go: 'settings/seguranca', sel: '.access-card', side: 'bottom', title: 'Acesso ao painel', text: 'Por omissão o painel só abre por túnel SSH (port forwarding). Podes permitir acesso direto, mas o login é sempre pedido.' },
    { go: 'monitoring/logs', sel: '#content .panel', side: 'top', title: 'Logs do sistema', text: 'As mensagens do sistema e dos serviços, para perceber o que correu mal.' },
    { go: 'settings/auditoria', sel: '#content .panel', side: 'top', title: 'Auditoria', text: 'Registo de quem fez o quê e quando. Podes exportar tudo em CSV.' },
    { go: 'monitoring/operacoes', sel: '#content .panel', side: 'top', title: 'Tarefas e operações', text: 'Histórico das operações do painel: deploys, instalações e atualizações.' },
    { go: 'settings/instalacao', sel: '#content .panel', side: 'top', title: 'Instalação', text: 'Como o painel está instalado, comandos úteis e a opção de o remover.' },
  ] },

  /* ---------- janelas ---------- */
  'modal:wizard': { title: 'Assistente', modal: true, steps: [
    { sel: '.wsteps', side: 'bottom', title: 'Passos do assistente', text: 'Os passos estão no topo. Os concluídos ficam com visto e podes voltar atrás clicando neles sem perder o que escreveste.' },
    { sel: '.wbody', side: 'top', title: 'Preenche o passo', text: 'Cada passo explica o que pede. Os campos com erro ficam marcados e o assistente não avança até estarem certos.' },
    { sel: '[data-wn]', side: 'top', title: 'Continuar', text: 'Avança para o passo seguinte. No último passo este botão cria o projeto.' },
    { sel: '[data-wb]', side: 'top', title: 'Anterior ou Cancelar', text: 'Volta ao passo anterior. No primeiro passo cancela o assistente sem criar nada.' },
  ] },
  'modal:firewall': { title: 'Configuração recomendada', modal: true, steps: [
    { sel: '.posture', side: 'bottom', title: 'Nota e estado', text: 'A letra (A a D) resume a segurança. À direita, cada camada: firewall, política, SSH, painel, Fail2ban, portas e kernel, com verde, amarelo ou vermelho.' },
    { sel: '.rec-quick', side: 'bottom', title: 'Seleção rápida', text: '“Só críticas” marca o essencial; “Todas” marca tudo o que é automático.' },
    { sel: '.rec-cat', side: 'bottom', title: 'Recomendações por categoria', text: 'Cada linha explica o risco e mostra a regra exata que será aplicada. Etiquetas: Crítico (corrigir já), Recomendado e Opcional.' },
    { sel: '[data-action="fw-rec-apply"]', side: 'top', title: 'Aplicar', text: 'Aplica por ordem segura: instalações, SSH, regras, política de bloqueio e só no fim ativa a firewall. Nunca ficas sem acesso ao servidor.' },
  ] },
  'modal:console': { title: 'Abrir consola', modal: true, steps: [
    { sel: '[data-field="user"]', side: 'bottom', title: 'Com que utilizador', text: 'Root tem todos os poderes; outro utilizador entra no seu ambiente normal.' },
    { sel: '[data-field="password"]', side: 'bottom', title: 'Confirma a palavra-passe', text: 'Pedimos a palavra-passe do painel sempre que abres uma consola, por segurança.' },
    { sel: '[data-field="otp"]', side: 'bottom', title: 'Código 2FA', text: 'Só se tiveres a autenticação em dois passos ativa.' },
  ] },
  'modal:power': { title: 'Reiniciar', modal: true, steps: [
    { sel: '.choice-grid', side: 'bottom', title: 'Reiniciar ou desligar', text: 'Reiniciar volta a ligar sozinho em 1 a 3 minutos. Desligar só volta a ligar no fornecedor ou fisicamente.' },
    { sel: '[data-field="password"]', side: 'bottom', title: 'Confirmação', text: 'A palavra-passe evita reinícios acidentais. O comando só corre 5 segundos depois, e o painel espera e volta sozinho.' },
  ] },
  'modal:job': { title: 'Operação', modal: true, steps: [
    { sel: '.job-meta', side: 'bottom', title: 'Estado da operação', text: 'Em execução, concluída ou falhada, e há quanto tempo começou.' },
    { sel: '[data-j="log"]', side: 'top', title: 'Log em direto', text: 'Mostra cada passo. Se algo falhar, aparece um bloco “✗ … Porquê … O que fazer” com a causa real e a solução, seguido do erro técnico.' },
    { sel: '[data-copy-log]', side: 'top', title: 'Copiar ou descarregar', text: 'Guarda o log para partilhar com quem te ajuda.' },
  ] },
  'modal:form': { title: 'Formulário', modal: true, steps: [
    { sel: '.modal-body', side: 'bottom', title: 'Preenche os campos', text: 'Os campos obrigatórios estão marcados. A ajuda por baixo de cada campo explica o formato esperado, e os erros aparecem ao tentares guardar.' },
    { sel: '.modal-foot .button.primary', side: 'top', title: 'Confirmar', text: 'Aplica a alteração. Se for destrutiva, pede mais uma confirmação antes.' },
    { sel: '[data-close]', side: 'left', title: 'Fechar sem guardar', text: 'Fecha a janela sem alterar nada (ou usa Esc).' },
  ] },
  'modal:files': { title: 'Ficheiros', modal: true, steps: [
    { sel: '.fm-crumbs', side: 'bottom', title: 'Onde estás', text: 'O caminho atual. Clica numa pasta anterior para voltar.' },
    { sel: '.fm-bar .button.primary', side: 'bottom', title: 'Enviar ficheiros', text: 'Escolhe ficheiros ou arrasta-os para a zona tracejada. O envio mostra o progresso.' },
    { sel: '[data-fm-mkdir]', side: 'bottom', title: 'Nova pasta', text: 'Cria uma pasta dentro da atual.' },
    { sel: '.fm-list', side: 'top', title: 'Lista', text: 'Descarregar (seta), renomear (lápis) e apagar (lixo, pede confirmação).' },
  ] },
};

const Tour = {
  steps: [], i: 0, key: null, layer: null, hole: null, card: null, host: null, active: false,
  done() { try { return JSON.parse(localStorage.getItem('xdc-tour-done') || '{}'); } catch { return {}; } },
  mark(key) { try { const d = Tour.done(); d[key] = Date.now(); localStorage.setItem('xdc-tour-done', JSON.stringify(d)); } catch { } Tour.dot(); },
  off() { try { return localStorage.getItem('xdc-tour-off') === '1'; } catch { return false; } },
  disable(on = true) { try { on ? localStorage.setItem('xdc-tour-off', '1') : localStorage.removeItem('xdc-tour-off'); } catch { } Tour.dot(); },
  reset() { try { localStorage.removeItem('xdc-tour-done'); localStorage.removeItem('xdc-tour-off'); } catch { } Tour.dot(); },
  dot() { const b = $('#tour-btn'); if (b) b.classList.toggle('tour-new', !Tour.done().global && !Tour.off()); },
  /** Abre sozinho o tour de `key` se ainda não foi visto e o utilizador não pediu para não mostrar mais. */
  auto(key, delay = 700) {
    Tour.autoRun = true;
    if (Tour.off() || Tour.active || !TOURS[key] || Tour.done()[key]) return;
    clearTimeout(Tour._auto); Tour._auto = setTimeout(() => { if (!Tour.active && !Tour.done()[key] && !Tour.off() && (key.startsWith('modal:') ? UI.stack.length : !UI.stack.length)) Tour.start(key, { auto: true }); }, delay);
  },
  pageKey() { return TOURS[App.page] ? App.page : null; },

  /** Inicia um tour. `key` é uma chave de TOURS. */
  async start(key, opts = {}) {
    const t = TOURS[key]; if (!t) return;
    Tour.autoRun = !!opts.auto; Tour.stop(true); Tour.steps = t.steps; Tour.key = key; Tour.i = 0; Tour.active = true; Tour.home = location.hash.slice(1).split('?')[0];
    document.addEventListener('keydown', Tour.keys, true); window.addEventListener('resize', Tour.place); document.addEventListener('scroll', Tour.place, true);
    await Tour.show(0);
  },
  stop(silent) {
    if (!Tour.active) return;
    Tour.active = false; document.removeEventListener('keydown', Tour.keys, true); window.removeEventListener('resize', Tour.place); document.removeEventListener('scroll', Tour.place, true);
    Tour.host?.classList.remove('tour-on'); Tour.host = null;
    Tour.layer?.remove(); Tour.layer = Tour.hole = Tour.card = null;
    if (!silent) Tour.mark(Tour.key);
  },
  keys(e) {
    if (!Tour.active) return;
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); Tour.stop(); }
    else if (e.key === 'ArrowRight' || e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); Tour.next(); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); e.stopPropagation(); Tour.prev(); }
  },
  find(step) { if (!step.sel) return null; for (const s of step.sel.split(',')) { const el = Tour.scope().querySelector(s.trim()) || document.querySelector(s.trim()); if (el && el.getClientRects().length) return el; } return null; },
  scope() { return UI.stack.at(-1)?.el || document; },
  async waitFor(step, ms = 3500) { const end = Date.now() + ms; while (Date.now() < end) { if (!step.sel || Tour.find(step)) return; await new Promise(r => setTimeout(r, 120)); } },
  async show(i) {
    const step = Tour.steps[i]; if (!step) { Tour.stop(); return; }
    Tour.i = i;
    if (!UI.stack.length) {
      /* a rota deste passo: a do último `go` até aqui ou, antes de qualquer `go`, a página onde o tour começou */
      let route = Tour.home; for (let k = i; k >= 0; k--) if (Tour.steps[k].go) { route = Tour.steps[k].go; break; }
      const here = location.hash.slice(1).split('?')[0];
      if (route && here !== route) { App.go(route); await new Promise(r => setTimeout(r, 450)); }
    }
    await Tour.waitFor(step);
    if (!Tour.active) return;
    const host = UI.stack.at(-1)?.el || document.body;
    if (!Tour.layer || Tour.host !== host) {
      Tour.host?.classList.remove('tour-on'); Tour.layer?.remove(); Tour.host = host;
      host.classList.add('tour-on');   /* a janela deixa de ser “contentor” do fixed (sem blur/transform) para o tour ficar por cima de tudo */
      Tour.layer = document.createElement('div'); Tour.layer.className = 'tour-layer'; Tour.layer.setAttribute('role', 'dialog'); Tour.layer.setAttribute('aria-label', 'Tour guiado');
      Tour.layer.innerHTML = '<div class="tour-hole"></div><div class="tour-card" tabindex="-1"></div>';
      host.append(Tour.layer); Tour.hole = $('.tour-hole', Tour.layer); Tour.card = $('.tour-card', Tour.layer);
      Tour.card.addEventListener('click', e => { const b = e.target.closest('[data-tour]')?.dataset.tour; if (b === 'next') Tour.next(); else if (b === 'prev') Tour.prev(); else if (b === 'close') Tour.stop(); else if (b === 'never') { Tour.disable(true); Tour.stop(); UI.toast('Os tours automáticos foram desligados. Continuas a encontrá-los na bússola do topo.', { type: 'info', duration: 4200 }); } });
    }
    const n = Tour.steps.length, last = i === n - 1, welcome = !!step.welcome, auto = Tour.autoRun;
    Tour.card.classList.toggle('wide', !!step.wide); Tour.card.classList.toggle('welcome', welcome);
    const bar = n > 1 ? `<div class="tour-bar" role="progressbar" aria-valuemin="1" aria-valuemax="${n}" aria-valuenow="${i + 1}"><i data-w="${Math.round((i + 1) / n * 100)}"></i></div>` : '';
    const head = welcome
      ? `<div class="tour-hero"><span class="tour-logo">${Brand.mark()}</span><h3>${esc(step.title)}</h3></div>`
      : `<div class="tour-head">${H.tile(step.icon || (step.sel ? 'info' : 'compass'), 'info')}<div class="tour-titles"><h3>${esc(step.title)}</h3></div><button type="button" class="icon-button" data-tour="close" aria-label="Fechar o tour">${icon('close')}</button></div>`;
    const feats = welcome ? `<ul class="tour-feats"><li>${icon('activity')}Monitorização ao vivo</li><li>${icon('globe')}Sites e domínios</li><li>${icon('shield-check')}Firewall e segurança</li><li>${icon('terminal')}Consola e ficheiros</li></ul>` : '';
    const foot = welcome
      ? `<div class="tour-actions"><button type="button" class="button primary" data-tour="next">Começar o tour · 2 min</button><button type="button" class="button ghost" data-tour="close">Agora não</button></div><button type="button" class="tour-never" data-tour="never">Não mostrar mais nenhum tour</button>`
      : `<div class="tour-nav"><button type="button" class="button ghost sm" data-tour="close">${last ? 'Fechar' : 'Saltar tour'}</button><span class="spacer"></span>${n > 1 ? `<span class="tour-step">${i + 1} de ${n}</span>` : ''}${i ? '<button type="button" class="button sm" data-tour="prev">Anterior</button>' : ''}<button type="button" class="button primary sm" data-tour="next">${last ? 'Terminar' : 'Seguinte'}${last ? '' : icon('arrow-right')}</button></div><div class="tour-meta"><span><kbd>←</kbd><kbd>→</kbd> navegar · <kbd>Esc</kbd> sair</span>${auto ? '<button type="button" class="tour-never" data-tour="never">Não mostrar mais</button>' : ''}</div>`;
    Tour.card.innerHTML = `${bar}<div class="tour-body">${head}${step.text ? `<p>${step.text}</p>` : ''}${step.html ? step.html() : ''}${feats}${foot}</div>`;
    hydrate(Tour.card);
    Tour.place(true); Tour.card.querySelector('[data-tour="next"]')?.focus({ preventScroll: true });
  },
  next() { if (Tour.i >= Tour.steps.length - 1) { Tour.stop(); UI.toast('Tour concluído. Podes repeti-lo quando quiseres na bússola.', { type: 'success', duration: 2800 }); } else Tour.show(Tour.i + 1); },
  prev() { if (Tour.i > 0) Tour.show(Tour.i - 1); },
  place(scroll) {
    if (!Tour.active || !Tour.layer) return;
    if (!Tour.layer.isConnected) { Tour.stop(true); return; }
    const step = Tour.steps[Tour.i], el = Tour.find(step), card = Tour.card, vw = innerWidth, vh = innerHeight, pad = 8, margin = 12;
    if (el && scroll === true) el.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'instant' });
    const w = Math.min(step.wide ? 560 : 380, vw - margin * 2); card.style.setProperty('width', w + 'px');
    const h = card.offsetHeight;
    if (!el) {
      Tour.layer.classList.add('nohole'); Tour.hole.classList.add('none'); ['left', 'top'].forEach(p => Tour.hole.style.setProperty(p, (p === 'left' ? vw : vh) / 2 + 'px')); Tour.hole.style.setProperty('width', '0px'); Tour.hole.style.setProperty('height', '0px');
      card.style.setProperty('left', Math.max(margin, (vw - w) / 2) + 'px'); card.style.setProperty('top', Math.max(margin, (vh - h) / 2) + 'px'); return;
    }
    const r = el.getBoundingClientRect(), x0 = Math.max(0, r.left - pad), y0 = Math.max(0, r.top - pad), x1 = Math.min(vw, r.right + pad), y1 = Math.min(vh, r.bottom + pad);
    Tour.layer.classList.remove('nohole'); Tour.hole.classList.remove('none');
    Tour.hole.style.setProperty('left', x0 + 'px'); Tour.hole.style.setProperty('top', y0 + 'px'); Tour.hole.style.setProperty('width', Math.max(0, x1 - x0) + 'px'); Tour.hole.style.setProperty('height', Math.max(0, y1 - y0) + 'px');
    const fits = { bottom: vh - y1 - margin >= h, top: y0 - margin >= h, right: vw - x1 - margin >= w, left: x0 - margin >= w };
    const side = [step.side, 'bottom', 'top', 'right', 'left'].find(s => s && fits[s]);
    let x, y;
    if (side === 'bottom') { x = x0; y = y1 + margin; } else if (side === 'top') { x = x0; y = y0 - margin - h; }
    else if (side === 'right') { x = x1 + margin; y = y0; } else if (side === 'left') { x = x0 - margin - w; y = y0; }
    else { x = (vw - w) / 2; y = vh - h - margin; }  // o alvo ocupa quase o ecrã: o cartão fica em baixo, por cima
    card.style.setProperty('left', Math.min(Math.max(margin, x), vw - w - margin) + 'px'); card.style.setProperty('top', Math.min(Math.max(margin, y), vh - h - margin) + 'px');
  },

  /* ---------- janelas (modais) ---------- */
  modalKey(dialog) {
    const title = (dialog.querySelector('.modal-head h2')?.textContent || '').trim();
    if (dialog.classList.contains('wizard')) return 'modal:wizard';
    if (/Configuração recomendada/i.test(title)) return 'modal:firewall';
    if (/Abrir consola/i.test(title)) return 'modal:console';
    if (/Reiniciar ou desligar/i.test(title)) return 'modal:power';
    if (/^Operação|Detalhes da operação/i.test(title + (dialog.querySelector('.eyebrow')?.textContent || ''))) return 'modal:job';
    if (dialog.querySelector('.fm')) return 'modal:files';
    return 'modal:form';
  },
  /** Mostra o botão “?” no cabeçalho de cada janela aberta. */
  decorate(dialog) {
    if (dialog.classList.contains('palette') || dialog.querySelector('.tour-chip')) return;
    const head = dialog.querySelector('.modal-head'); if (!head) return;
    const b = document.createElement('button'); b.type = 'button'; b.className = 'icon-button tour-chip'; b.title = 'Explica esta janela'; b.setAttribute('aria-label', 'Explica esta janela'); b.innerHTML = icon('help');
    b.onclick = () => Tour.start(Tour.modalKey(dialog));
    head.querySelector('[data-close]')?.before(b);
    Tour.auto(Tour.modalKey(dialog), 600);
  },

  /** Menu com todos os tours. */
  menu() {
    const done = Tour.done(), tick = k => done[k] ? `<span class="badge ok">Visto</span>` : '';
    const page = Tour.pageKey(), rows = [
      ['global', 'Tour completo do painel', 'Menu, pesquisa, notificações, temas e legenda de ícones', 'compass'],
      ...(page ? [[page, 'Tour desta página', TOURS[page].title, 'info']] : []),
      ['glossary', 'Ícones e estados', 'O que significa cada ícone e cor', 'sparkles'],
    ];
    const pages = Object.entries(TOURS).filter(([k]) => !k.startsWith('modal:') && !['global', 'glossary'].includes(k)).map(([k, t]) => [k, t.title]);
    const modals = [['modal:wizard', 'Assistentes (criar site, API, subdomínio…)'], ['modal:form', 'Formulários'], ['modal:firewall', 'Configuração recomendada da firewall'], ['modal:console', 'Abrir consola'], ['modal:job', 'Log de uma operação'], ['modal:files', 'Gestor de ficheiros']];
    const h = UI.dialog({ title: 'Tour guiado', eyebrow: 'Aprende o painel', icon: 'compass', size: 'md', body: `<div class="tour-menu"><div class="tm-main">${rows.map(([k, t, d, i]) => `<button type="button" class="tm-item" data-tm="${k}">${H.tile(i, 'info', 'sm')}<span><strong>${esc(t)}</strong><small>${esc(d)}</small></span>${tick(k)}</button>`).join('')}</div><h4>Por página</h4><div class="tm-grid">${pages.map(([k, t]) => `<button type="button" class="tm-chip" data-tm="${k}">${esc(t)}${done[k] ? ' ✓' : ''}</button>`).join('')}</div><h4>Preferências</h4><div class="tm-prefs"><label class="check"><span class="switch"><input type="checkbox" data-tm-auto ${Tour.off() ? '' : 'checked'}><span></span></span><span>Abrir os tours sozinho na primeira vez</span></label><button type="button" class="button sm" data-tm-reset>Ver todos outra vez</button></div><h4>Janelas e assistentes</h4><p class="muted">Dentro de qualquer janela há um botão <strong>?</strong> no canto superior. Aqui podes ver as explicações sem abrir a janela:</p><div class="tm-grid">${modals.map(([k, t]) => `<button type="button" class="tm-chip" data-tm="${k}">${esc(t)}${done[k] ? ' ✓' : ''}</button>`).join('')}</div></div>` });
    h.el.addEventListener('change', e => { if (e.target.matches('[data-tm-auto]')) Tour.disable(!e.target.checked); });
    h.el.addEventListener('click', async e => {
      if (e.target.closest('[data-tm-reset]')) { Tour.reset(); UI.toast('Os tours voltam a abrir sozinhos na primeira vez.', { type: 'success', duration: 2500 }); return; }
      const b = e.target.closest('[data-tm]'); if (!b) return; const key = b.dataset.tm;
      UI.closeAll(); await new Promise(r => setTimeout(r, 200));
      if (key.startsWith('modal:')) Tour.demoModal(key); else if (!['global', 'glossary'].includes(key) && App.page !== key) { App.go(key); await new Promise(r => setTimeout(r, 900)); Tour.start(key); } else Tour.start(key);
    });
  },
  /** Abre um exemplo da janela e explica-a (para as janelas que existem sem contexto). */
  async demoModal(key) {
    const open = { 'modal:wizard': () => SiteWizard.open(), 'modal:form': () => ACTIONS['cron-new']?.(), 'modal:firewall': async () => { App.go('network'); await new Promise(r => setTimeout(r, 1200)); FwRec.open(); }, 'modal:console': () => Consola.newDialog(), 'modal:job': async () => { const j = (await api('/jobs')).at(0); if (j) Jobs.open(j.id); else UI.toast('Ainda não há operações para mostrar. Corre uma e usa o botão ? na janela do log.', { type: 'info' }); }, 'modal:files': () => FileManager.open('server', 'root', 'Ficheiros do servidor') }[key];
    try { await open?.(); } catch { }
    await new Promise(r => setTimeout(r, 700));
    if (UI.stack.length) Tour.start(key);
  },

  /** Primeira entrada no painel: o tour abre logo, sem pedir licença. Cada página e cada janela abrem o seu uma única vez. */
  offer() {
    Tour.dot();
    if (Tour.off()) return;
    if (!Tour.done().global) setTimeout(() => { if (!Tour.active && !Tour.done().global && !Tour.off()) Tour.start('global', { auto: true }); }, 600);
  },
  /** Chamado depois de cada navegação: abre o tour da página na primeira visita. */
  page() {
    const key = Tour.pageKey(); if (!key || key === 'global') return;
    if (!Tour.done().global) return;                    // primeiro o tour geral
    Tour.autoRun = true; Tour.auto(key, 900);
  },
};

Object.assign(ACTIONS, { 'tour-menu': () => Tour.menu(), 'tour-page': () => Tour.start(Tour.pageKey() || 'global') });
new MutationObserver(list => { for (const m of list) for (const n of m.addedNodes) if (n.nodeName === 'DIALOG') setTimeout(() => Tour.decorate(n), 0); }).observe(document.body, { childList: true });
