/* XDC Keel - (c) 2026 X Delta Core - XDC-SIG:cbb346019a14313d - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server */
// XDC Control - ecrã do monitor do servidor.
// No máximo duas páginas, sem teclado nem rato e sem barras de deslocação: a primeira tem tudo o que importa de relance, a segunda o
// que também importa, com mais detalhe. Pergunta /status.json de 3 em 3 segundos; as listas compridas passam de página a página.
// Só mostra dados; o único comando é o botão «Consola», que só aparece quando se mexe no rato ou no teclado. Todo o texto vindo do servidor entra por textContent, nunca como HTML.
(() => {
  'use strict';
  // ---------------------------------------------------------------- textos: [en, pt, es, fr, de] (pt-br parte do pt)
  const TEXT = {
    cpu: ['CPU', 'CPU', 'CPU', 'CPU', 'CPU'], mem: ['Memory', 'Memória', 'Memoria', 'Mémoire', 'Speicher'], disk: ['Disk', 'Disco', 'Disco', 'Disque', 'Festplatte'],
    swap: ['Swap', 'Swap', 'Swap', 'Swap', 'Swap'], net: ['Network', 'Rede', 'Red', 'Réseau', 'Netzwerk'], cores: ['cores', 'núcleos', 'núcleos', 'cœurs', 'Kerne'],
    load: ['load', 'carga', 'carga', 'charge', 'Last'], up: ['up', 'ligado há', 'activo desde hace', 'actif depuis', 'läuft seit'], free: ['free', 'livres', 'libres', 'libres', 'frei'],
    used: ['used', 'usados', 'usados', 'utilisés', 'belegt'],
    sites: ['Sites & monitors', 'Sites e monitores', 'Sitios y monitores', 'Sites et moniteurs', 'Sites & Monitore'], services: ['Services', 'Serviços', 'Servicios', 'Services', 'Dienste'],
    containers: ['Containers', 'Containers', 'Contenedores', 'Conteneurs', 'Container'], running: ['running', 'a correr', 'en marcha', 'actifs', 'laufen'], stopped: ['stopped', 'parados', 'detenidos', 'arrêtés', 'gestoppt'],
    heavy: ['What weighs the most', 'O que mais pesa', 'Qué pesa más', 'Ce qui pèse le plus', 'Was am meisten belastet'],
    backups: ['Backups', 'Backups', 'Copias', 'Sauvegardes', 'Backups'], alerts: ['Alerts', 'Avisos', 'Avisos', 'Alertes', 'Warnungen'],
    security_t: ['Security', 'Segurança', 'Seguridad', 'Sécurité', 'Sicherheit'], system_t: ['System', 'Sistema', 'Sistema', 'Système', 'System'],
    apps: ['Sites & APIs', 'Sites e APIs', 'Sitios y APIs', 'Sites et API', 'Sites & APIs'], certs: ['HTTPS certificates', 'Certificados HTTPS', 'Certificados HTTPS', 'Certificats HTTPS', 'HTTPS-Zertifikate'],
    logins: ['Signed-in users', 'Utilizadores com sessão', 'Usuarios con sesión', 'Utilisateurs connectés', 'Angemeldete Benutzer'], jails: ['Fail2ban jails', 'Proteções fail2ban', 'Protecciones fail2ban', 'Jails fail2ban', 'Fail2ban-Jails'],
    activity: ['Recent activity', 'Atividade recente', 'Actividad reciente', 'Activité récente', 'Letzte Aktivität'], percore: ['CPU per core', 'CPU por núcleo', 'CPU por núcleo', 'CPU par cœur', 'CPU pro Kern'],
    disks: ['Disks', 'Discos', 'Discos', 'Disques', 'Laufwerke'], diskio: ['Disk activity', 'Atividade do disco', 'Actividad del disco', 'Activité du disque', 'Festplattenaktivität'],
    ok: ['OK', 'OK', 'OK', 'OK', 'OK'], down: ['DOWN', 'FALHA', 'FALLO', 'PANNE', 'AUSFALL'], warn: ['WARN', 'AVISO', 'AVISO', 'ALERTE', 'WARNUNG'], wait: ['..', '..', '..', '..', '..'], run: ['RUN', 'A CORRER', 'EN CURSO', 'EN COURS', 'LÄUFT'],
    no_sites: ['No sites or monitors yet.', 'Ainda não há sites nem monitores.', 'Aún no hay sitios ni monitores.', 'Aucun site ni moniteur.', 'Noch keine Sites oder Monitore.'],
    all_good: ['Everything within limits.', 'Tudo dentro dos limites.', 'Todo dentro de los límites.', 'Tout est dans les limites.', 'Alles im grünen Bereich.'],
    nothing: ['Nothing to show.', 'Nada a mostrar.', 'Nada que mostrar.', 'Rien à afficher.', 'Nichts anzuzeigen.'], more: ['more', 'mais', 'más', 'de plus', 'weitere'],
    bk_off: ['Auto backups are OFF', 'Backup automático OFF', 'Copia automática OFF', 'Sauvegarde auto OFF', 'Auto-Backup AUS'], bk_never: ['No backup made yet', 'Sem backups feitos', 'Aún sin copias', 'Aucune sauvegarde', 'Noch kein Backup'],
    bk_last: ['Last backup', 'Último backup', 'Última copia', 'Dernière sauvegarde', 'Letztes Backup'], bk_next: ['Next backup', 'Próximo backup', 'Próxima copia', 'Prochaine sauvegarde', 'Nächstes Backup'],
    bk_failed: ['Last backup FAILED', 'O último backup FALHOU', 'La última copia FALLÓ', 'La dernière sauvegarde a ÉCHOUÉ', 'Letztes Backup FEHLGESCHLAGEN'],
    bk_absent: ['not connected', 'não ligado', 'no conectado', 'non connecté', 'nicht verbunden'],
    bk_old: ['Backups are overdue', 'Há backups em atraso', 'Copias atrasadas', 'Sauvegardes en retard', 'Backups überfällig'],
    bk_local: ['Copy only on this server: add another disk or cloud.', 'Só há cópia neste servidor: junta outro disco ou a nuvem.', 'Solo hay copia en este servidor: añade otro disco o la nube.', 'Copie uniquement sur ce serveur : ajoutez un disque ou le cloud.', 'Kopie nur auf diesem Server: weitere Platte oder Cloud hinzufügen.'],
    ago: ['{} ago', 'há {}', 'hace {}', 'il y a {}', 'vor {}'],
    panel_on: ['Panel online', 'Painel online', 'Panel en línea', 'Panneau en ligne', 'Panel online'], panel_off: ['Panel offline', 'Painel offline', 'Panel sin conexión', 'Panneau hors ligne', 'Panel offline'],
    panel_down: ['The panel service is not responding.', 'O serviço do painel não responde.', 'El servicio del panel no responde.', 'Le service du panneau ne répond pas.', 'Der Panel-Dienst antwortet nicht.'],
    panel_update: ['Panel update available', 'Atualização do painel disponível', 'Actualización del panel disponible', 'Mise à jour du panneau disponible', 'Panel-Update verfügbar'],
    stale: ['Data is out of date', 'Dados desatualizados', 'Datos desactualizados', 'Données périmées', 'Daten veraltet'],
    lost: ['Lost contact with the status service.', 'Sem contacto com o serviço do ecrã.', 'Sin contacto con el servicio de pantalla.', "Contact perdu avec le service d'écran.", 'Kein Kontakt zum Bildschirmdienst.'],
    live: ['Live', 'Ao vivo', 'En vivo', 'En direct', 'Live'], updated: ['updated', 'atualizado', 'actualizado', 'mis à jour', 'aktualisiert'],
    waiting: ['Waiting for the first reading…', 'À espera da primeira leitura…', 'Esperando la primera lectura…', 'En attente de la première mesure…', 'Warte auf die erste Messung…'],
    v_main: ['Overview', 'Visão geral', 'Resumen', "Vue d'ensemble", 'Übersicht'], v_details: ['Details', 'Detalhes', 'Detalles', 'Détails', 'Details'],
    s_banned: ['IPs banned', 'IPs banidos', 'IP bloqueadas', 'IP bannies', 'Gesperrte IPs'], s_failed: ['Failed attempts', 'Tentativas falhadas', 'Intentos fallidos', 'Tentatives échouées', 'Fehlversuche'],
    s_ssh: ['Open sessions', 'Sessões abertas', 'Sesiones abiertas', 'Sessions ouvertes', 'Offene Sitzungen'], s_ext: ['External connections', 'Ligações externas', 'Conexiones externas', 'Connexions externes', 'Externe Verbindungen'],
    s_exposed: ['Ports open to the network', 'Portas abertas à rede', 'Puertos abiertos a la red', 'Ports ouverts au réseau', 'Offene Ports'], s_certs: ['Certificates', 'Certificados', 'Certificados', 'Certificats', 'Zertifikate'],
    none_f: ['none', 'nenhuma', 'ninguno', 'aucun', 'keine'], nof2b: ['fail2ban not installed', 'fail2ban não instalado', 'fail2ban no instalado', 'fail2ban non installé', 'fail2ban nicht installiert'],
    certs_ok: ['all valid', 'todos em dia', 'todos al día', 'tous valides', 'alle gültig'], days: ['d', 'd', 'd', 'j', 'T'], expired: ['EXPIRED', 'EXPIRADO', 'CADUCADO', 'EXPIRÉ', 'ABGELAUFEN'],
    y_uptime: ['Uptime · load', 'Ligado · carga', 'Activo · carga', 'Actif · charge', 'Laufzeit · Last'], y_updates: ['Updates', 'Atualizações', 'Actualizaciones', 'Mises à jour', 'Updates'],
    y_reboot: ['Restart pending', 'Reinício pendente', 'Reinicio pendiente', 'Redémarrage en attente', 'Neustart ausstehend'], y_fw: ['Firewall', 'Firewall', 'Cortafuegos', 'Pare-feu', 'Firewall'],
    y_temp: ['Temperature', 'Temperatura', 'Temperatura', 'Température', 'Temperatur'], y_clock: ['Clock', 'Relógio', 'Reloj', 'Horloge', 'Uhr'], y_inet: ['Internet', 'Internet', 'Internet', 'Internet', 'Internet'],
    y_display: ['Monitor', 'Monitor', 'Monitor', 'Moniteur', 'Monitor'], uptodate: ['up to date', 'atualizado', 'actualizado', 'à jour', 'aktuell'], sec: ['security', 'segurança', 'seguridad', 'sécurité', 'Sicherheit'],
    yes: ['yes', 'sim', 'sí', 'oui', 'ja'], no: ['no', 'não', 'no', 'non', 'nein'], on: ['on', 'ativa', 'activo', 'actif', 'aktiv'], off: ['off', 'desligada', 'apagado', 'coupé', 'aus'],
    clock_ok: ['synchronised', 'sincronizado', 'sincronizado', 'synchronisée', 'synchronisiert'], clock_bad: ['NOT synchronised', 'SEM sincronização', 'SIN sincronizar', 'NON synchronisée', 'NICHT synchronisiert'],
    offline: ['offline', 'sem ligação', 'sin conexión', 'hors ligne', 'offline'], read: ['Read', 'Leitura', 'Lectura', 'Lecture', 'Lesen'], write: ['Write', 'Escrita', 'Escritura', 'Écriture', 'Schreiben'],
    no_apps: ['No sites or APIs published yet.', 'Ainda não há sites nem APIs publicados.', 'Aún no hay sitios ni APIs publicados.', 'Aucun site ni API publié.', 'Noch keine Sites oder APIs.'],
    no_docker: ['Docker is not installed.', 'O Docker não está instalado.', 'Docker no está instalado.', "Docker n'est pas installé.", 'Docker ist nicht installiert.'],
    no_logins: ['Nobody signed in.', 'Ninguém com sessão aberta.', 'Nadie con sesión abierta.', 'Personne de connecté.', 'Niemand angemeldet.'],
    no_certs: ['No certificates found.', 'Sem certificados.', 'Sin certificados.', 'Aucun certificat.', 'Keine Zertifikate.'], no_activity: ['No activity yet.', 'Ainda sem atividade.', 'Aún sin actividad.', 'Aucune activité.', 'Noch keine Aktivität.'],
    banned: ['banned', 'banidos', 'bloqueadas', 'bannies', 'gesperrt'], failing: ['failing', 'a falhar', 'fallando', 'en échec', 'fehlschlagend'],
    inc_site: ['is down', 'está em baixo', 'está caído', 'est en panne', 'ist ausgefallen'], inc_cert: ['certificate expires in', 'certificado expira em', 'el certificado caduca en', 'le certificat expire dans', 'Zertifikat läuft ab in'],
    inc_disk: ['disk almost full', 'disco quase cheio', 'disco casi lleno', 'disque presque plein', 'Festplatte fast voll'], inc_temp: ['overheating', 'temperatura crítica', 'temperatura crítica', 'surchauffe', 'Überhitzung'],
    inc_svc: ['service failed', 'serviço com falha', 'servicio con fallo', 'service en échec', 'Dienst ausgefallen'], inc_net: ['No internet connection', 'Sem ligação à internet', 'Sin conexión a internet', 'Pas de connexion internet', 'Keine Internetverbindung'],
    console: ['Console', 'Consola', 'Consola', 'Console', 'Konsole'], console_ask: ['Press again to open the console', 'Carrega outra vez para abrir a consola', 'Pulsa otra vez para abrir la consola', 'Appuyez encore pour ouvrir la console', 'Nochmal drücken, um die Konsole zu öffnen'],
    console_wait: ['Opening the console…', 'A abrir a consola…', 'Abriendo la consola…', 'Ouverture de la console…', 'Konsole wird geöffnet…'],
    net_live: ['Network now', 'Rede agora', 'Red ahora', 'Réseau', 'Netzwerk jetzt'], inet: ['Internet', 'Internet', 'Internet', 'Internet', 'Internet'],
    link_t: ['Internet quality', 'Qualidade da internet', 'Calidad de internet', 'Qualité internet', 'Internetqualität'],
    g_excellent: ['Excellent', 'Excelente', 'Excelente', 'Excellente', 'Ausgezeichnet'], g_good: ['Good', 'Boa', 'Buena', 'Bonne', 'Gut'],
    g_fair: ['Fair', 'Razoável', 'Regular', 'Moyenne', 'Mäßig'], g_poor: ['Poor', 'Fraca', 'Débil', 'Faible', 'Schwach'], g_offline: ['Offline', 'Sem ligação', 'Sin conexión', 'Hors ligne', 'Offline'],
    dl: ['Download', 'Descarga', 'Descarga', 'Téléchargement', 'Download'], ul: ['Upload', 'Envio', 'Envío', 'Envoi', 'Upload'], latency: ['Latency', 'Latência', 'Latencia', 'Latence', 'Latenz'],
    jitter: ['jitter', 'variação', 'variación', 'gigue', 'Jitter'], loss: ['Packet loss', 'Perda de pacotes', 'Pérdida de paquetes', 'Perte de paquets', 'Paketverlust'],
    conn: ['Connection', 'Ligação', 'Conexión', 'Connexion', 'Verbindung'], wifi: ['Wi-Fi', 'Wi-Fi', 'Wi-Fi', 'Wi-Fi', 'WLAN'], cable: ['Cable', 'Cabo', 'Cable', 'Câble', 'Kabel'],
    capacity: ['Capacity', 'Capacidade', 'Capacidad', 'Capacité', 'Kapazität'], visitors_min: ['visitors/min', 'visitantes/min', 'visitantes/min', 'visiteurs/min', 'Besucher/Min.'],
    no_speed: ['Speed test pending…', 'Teste de velocidade por fazer…', 'Prueba de velocidad pendiente…', 'Test de débit à venir…', 'Geschwindigkeitstest steht aus…'],
    tested: ['tested', 'testado', 'probado', 'testé', 'getestet'], testing: ['testing…', 'a testar…', 'probando…', 'test en cours…', 'Test läuft…'],
    hist_t: ['CPU and memory', 'CPU e memória', 'CPU y memoria', 'CPU et mémoire', 'CPU und Speicher'], last_min: ['last minutes', 'últimos minutos', 'últimos minutos', 'dernières minutes', 'letzte Minuten'],
    traffic_t: ['Network traffic', 'Tráfego de rede', 'Tráfico de red', 'Trafic réseau', 'Netzwerkverkehr'], inet_t: ['Latency to the internet', 'Latência até à internet', 'Latencia a internet', 'Latence vers internet', 'Latenz zum Internet'],
    speed_t: ['Speed tests (Mb/s)', 'Testes de velocidade (Mb/s)', 'Pruebas de velocidad (Mb/s)', 'Tests de débit (Mb/s)', 'Geschwindigkeitstests (Mb/s)'],
    hw_t: ['Machine', 'Máquina', 'Máquina', 'Machine', 'Maschine'], kernel: ['Kernel', 'Kernel', 'Kernel', 'Noyau', 'Kernel'], cpu_model: ['Processor', 'Processador', 'Procesador', 'Processeur', 'Prozessor'],
    memory_t: ['Memory', 'Memória', 'Memoria', 'Mémoire', 'Speicher'], address: ['Address', 'Endereço', 'Dirección', 'Adresse', 'Adresse'], resp: ['response', 'resposta', 'respuesta', 'réponse', 'Antwort'],
    sensors: ['Sensors', 'Sensores', 'Sensores', 'Capteurs', 'Sensoren'], visits_t: ['Website visits', 'Visitas aos sites', 'Visitas a los sitios', 'Visites des sites', 'Website-Besuche'],
    visitors: ['Visitors', 'Visitantes', 'Visitantes', 'Visiteurs', 'Besucher'], pages: ['Page views', 'Páginas vistas', 'Páginas vistas', 'Pages vues', 'Seitenaufrufe'],
    requests: ['Requests', 'Pedidos', 'Peticiones', 'Requêtes', 'Anfragen'], topsites: ['Most visited sites', 'Sites mais visitados', 'Sitios más visitados', 'Sites les plus visités', 'Meistbesuchte Websites'],
    security24: ['Security · 24 h', 'Segurança · 24 h', 'Seguridad · 24 h', 'Sécurité · 24 h', 'Sicherheit · 24 h'], storage: ['Storage', 'Armazenamento', 'Almacenamiento', 'Stockage', 'Speicher'],
    v_traffic: ['Visits', 'Visitas', 'Visitas', 'Visites', 'Besuche'], fw_events: ['Firewall blocks', 'Bloqueios da firewall', 'Bloqueos del cortafuegos', 'Blocages du pare-feu', 'Firewall-Blockaden'],
    bans24: ['IPs banned (24 h)', 'IPs banidos (24 h)', 'IP bloqueadas (24 h)', 'IP bannies (24 h)', 'Gesperrte IPs (24 h)'], banned_now: ['Banned now', 'Banidos agora', 'Bloqueadas ahora', 'Bannies maintenant', 'Jetzt gesperrt'],
    mail_queue: ['Mail queue', 'Fila de e-mail', 'Cola de correo', 'File de courriels', 'Mail-Warteschlange'], nas: ['NAS', 'NAS', 'NAS', 'NAS', 'NAS'],
    not_mounted: ['not connected', 'não ligado', 'no conectado', 'non connecté', 'nicht verbunden'], smart: ['Disk health (SMART)', 'Saúde do disco (SMART)', 'Salud del disco (SMART)', 'Santé du disque (SMART)', 'Festplattenzustand (SMART)'],
    smart_ok: ['OK', 'OK', 'OK', 'OK', 'OK'], smart_bad: ['FAILING', 'COM FALHA', 'CON FALLOS', 'DÉFAILLANT', 'FEHLERHAFT'], pending: ['Pending sectors', 'Setores pendentes', 'Sectores pendientes', 'Secteurs en attente', 'Ausstehende Sektoren'],
    reallocated: ['Reallocated sectors', 'Setores realocados', 'Sectores reasignados', 'Secteurs réalloués', 'Neu zugewiesene Sektoren'], fan: ['Fan', 'Ventoinha', 'Ventilador', 'Ventilateur', 'Lüfter'],
    no_sensors: ['No sensors available', 'Sem sensores disponíveis', 'Sin sensores disponibles', 'Aucun capteur disponible', 'Keine Sensoren verfügbar'],
    no_traffic: ['No visit data yet', 'Ainda sem dados de visitas', 'Aún sin datos de visitas', 'Pas encore de données de visites', 'Noch keine Besuchsdaten'], last24: ['last 24 h', 'últimas 24 h', 'últimas 24 h', 'dernières 24 h', 'letzte 24 h'],
    inc_more: ['more incidents', 'incidentes a mais', 'incidentes más', 'incidents de plus', 'weitere Vorfälle'],
    now5: ['last 5 min', 'últimos 5 min', 'últimos 5 min', '5 dernières min', 'letzte 5 Min.'],
    procs_t: ['Processes', 'Processos', 'Procesos', 'Processus', 'Prozesse'], procs_top: ['Working the most', 'Os que mais trabalham', 'Los que más trabajan', 'Les plus actifs', 'Am aktivsten'],
    p_running: ['Running', 'Em execução', 'En ejecución', 'En cours', 'Laufend'], p_sleeping: ['Waiting', 'Em espera', 'En espera', 'En attente', 'Wartend'],
    p_zombie: ['Zombie', 'Zombie', 'Zombi', 'Zombie', 'Zombie'], p_stopped: ['Stopped', 'Parados', 'Detenidos', 'Arrêtés', 'Gestoppt'],
    p_threads: ['Threads', 'Threads', 'Hilos', 'Threads', 'Threads'], p_fds: ['Open files', 'Ficheiros abertos', 'Archivos abiertos', 'Fichiers ouverts', 'Offene Dateien'],
    p_tcp: ['TCP connections', 'Ligações TCP', 'Conexiones TCP', 'Connexions TCP', 'TCP-Verbindungen'], p_forks: ['Started since boot', 'Criados desde o arranque', 'Creados desde el arranque', 'Lancés depuis le démarrage', 'Seit Start gestartet'],
    p_boot: ['Booted', 'Ligado desde', 'Encendido desde', 'Démarré le', 'Gestartet am'], p_users: ['System users', 'Utilizadores do sistema', 'Usuarios del sistema', 'Utilisateurs système', 'Systembenutzer'],
    p_total: ['Processes', 'Processos', 'Procesos', 'Processus', 'Prozesse'], p_waiting_tcp: ['closing', 'a fechar', 'cerrando', 'en fermeture', 'schließend'],
  };
  const LANG_INDEX = { en: 0, pt: 1, 'pt-br': 1, es: 2, fr: 3, de: 4 };
  const BR = { fan: 'Ventilador', console: 'Terminal', console_ask: 'Pressione de novo para abrir o terminal', console_wait: 'Abrindo o terminal…', nas: 'NAS', not_mounted: 'não conectado', pending: 'Setores pendentes', reallocated: 'Setores realocados', running: 'rodando', p_fds: 'Arquivos abertos', p_tcp: 'Conexões TCP', p_boot: 'Ligado desde', p_users: 'Usuários do sistema', p_sleeping: 'Aguardando', p_waiting_tcp: 'fechando', y_reboot: 'Reinicialização pendente', bk_local: 'Só há cópia neste servidor: adicione outro disco ou a nuvem.', waiting: 'Aguardando a primeira leitura…', no_logins: 'Ninguém logado.', logins: 'Usuários logados' };
  const THEMES = ['azul', 'indigo', 'esmeralda', 'ambar', 'rubi', 'claro'];
  const VIEW_IDS = ['main', 'details', 'traffic'];
  const $ = id => document.getElementById(id);
  const query = new URLSearchParams(location.search);
  // Pré-visualização dentro do painel: o mesmo desenho, lendo os dados pela API autenticada do painel.
  const SOURCE = /^\/api\/screen\/status\.json$/.test(query.get('src') || '') ? query.get('src') : '/status.json';
  const PREVIEW = SOURCE !== '/status.json';
  const state = { lang: 'en', lastOk: 0, data: null, config: null, view: 0, viewSince: Date.now(), tick: 0, skew: 0, build: null, logo: '', defaultLogo: null, shift: 0, raw: '' };
  const t = (key, extra) => {
    const row = TEXT[key];
    if (!row) return key;
    const text = state.lang === 'pt-br' && BR[key] ? BR[key] : row[LANG_INDEX[state.lang] ?? 0];
    return extra === undefined ? text : text.replace('{}', extra);
  };

  // ---------------------------------------------------------------- formatação
  const size = n => {
    n = Number(n) || 0;
    for (const unit of ['B', 'KB', 'MB', 'GB', 'TB']) {
      if (n < 1024 || unit === 'TB') return unit === 'B' || unit === 'KB' || n >= 100 ? `${Math.round(n)} ${unit}` : `${n.toFixed(1)} ${unit}`;
      n /= 1024;
    }
  };
  const span = s => {
    s = Math.max(0, Math.floor(s));
    const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
    return d ? `${d}d ${h}h` : h ? `${h}h ${m}min` : m ? `${m}min` : `${s}s`;
  };
  const tone = (p, warn = 75, crit = 90) => p >= crit ? 'bad' : p >= warn ? 'warn' : 'ok';
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const locale = () => ({ 'pt-br': 'pt-BR', pt: 'pt-PT' }[state.lang] || state.lang);
  const when = ts => ts ? t('ago', span(Date.now() / 1000 - state.skew - ts)) : '';
  /** Um dado estranho num cartão nunca derruba o ecrã: o erro fica na consola do navegador e o resto continua a desenhar. */
  const safely = (where, fn) => { try { fn(); } catch (error) { state.errors = (state.errors || 0) + 1; console.error(`xdc-screen: ${where}:`, error); } };
  const num = n => n == null ? '—' : Number(n).toLocaleString(locale());
  const stamp = ts => new Date(ts * 1000).toLocaleString(locale(), { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  const mask = ip => !state.config?.mask_ips ? String(ip) : String(ip).includes(':') ? String(ip).replace(/(:[^:]*){2}$/, ':…') : String(ip).replace(/\.\d+$/, '.•');

  // ---------------------------------------------------------------- peças
  const tag = (kind, label) => el('span', `tag ${kind}`, label);
  const badge = up => up === true ? tag('ok', t('ok')) : up === false ? tag('bad', t('down')) : up === 'warn' ? tag('warn', t('warn')) : tag('', t('wait'));
  const row = (lead, name, detail) => { const li = el('li'); li.append(lead instanceof Node ? lead : badge(lead), el('span', 'n', name)); if (detail) li.append(el('span', 'd', detail)); return li; };
  /** Linha de rótulo e valor com ponto de estado (segurança e sistema). */
  const kv = (level, label, value) => {
    const li = el('li'), dot = el('i', `dot ${level === 'ok' ? '' : level || 'mute'}`);
    li.append(dot, el('span', 'n', label), el('span', `d ${level === 'ok' || level === 'warn' || level === 'bad' ? level : ''}`, value));
    return li;
  };
  const meter = (percent, level) => { const bar = el('div', `bar ${level}`), f = el('i'); bar.append(f); f.style.width = `${Math.max(0, Math.min(100, percent))}%`; return bar; };

  /** Preenche uma lista. Se não cabe, mostra-a por páginas que rodam sozinhas (nada fica escondido para sempre). */
  function fill(list, rows, empty) {
    if (!rows.length) { list.replaceChildren(el(list.tagName === 'UL' ? 'li' : 'div', 'empty', empty || t('nothing'))); return; }
    list.replaceChildren(...rows);
    if (list.scrollHeight <= list.clientHeight + 1) return;
    const tagName = rows[0].tagName.toLowerCase(), reserve = parseFloat(getComputedStyle(document.documentElement).fontSize) * 2.2;
    let per = rows.findIndex(r => r.offsetTop + r.offsetHeight > list.clientHeight - reserve);
    per = Math.max(1, per < 0 ? rows.length : per);
    const pages = Math.ceil(rows.length / per), page = state.tick % pages;
    const info = el(tagName, 'more'), dots = el('span', 'pg');
    for (let i = 0; i < pages; i++) dots.append(el('i', i === page ? 'on' : ''));
    info.append(el('span', '', `${page * per + 1}–${Math.min(rows.length, (page + 1) * per)} / ${rows.length}`), dots);
    list.replaceChildren(...rows.slice(page * per, (page + 1) * per), info);
    // caixa minúscula (ecrã vertical, letra grande): nem uma linha com o indicador cabe, por isso fica só a linha, ou nada
    if (list.scrollHeight > list.clientHeight + 1) list.replaceChildren(rows[page % rows.length]);
    if (list.scrollHeight > list.clientHeight + 1) list.replaceChildren();
  }

  function spark(svg, series) {
    const NS = 'http://www.w3.org/2000/svg', top = Math.max(1, ...series.flatMap(s => s.values));
    svg.replaceChildren();
    for (const { values, cls, max } of series) {
      const ceiling = max || top, pts = values.length ? values : [0], step = 100 / Math.max(pts.length - 1, 1);
      const xy = pts.map((v, i) => [(i * step).toFixed(2), (38 - Math.min(1, Math.max(0, v / ceiling)) * 34).toFixed(2)]);
      const line = xy.map((p, i) => `${i ? 'L' : 'M'}${p[0]} ${p[1]}`).join(' ');
      const area = document.createElementNS(NS, 'path'), stroke = document.createElementNS(NS, 'path');
      area.setAttribute('d', `${line} L100 40 L0 40 Z`); area.setAttribute('class', `ar ${cls}`);
      stroke.setAttribute('d', line); stroke.setAttribute('class', `ln ${cls}`);
      svg.append(area, stroke);
    }
  }
  function kpi(id, { value, unit, top, sub, level }) {
    const card = $(id);
    card.className = `card kpi${card.classList.contains('half') ? ' half' : ''} ${level || 'ok'}`;
    const v = card.querySelector('.k-val');
    v.textContent = value;
    if (unit) v.append(el('small', '', unit));
    card.querySelector('.k-top small').textContent = top || '';
    card.querySelector('.k-sub').textContent = sub || '';
    return card;
  }
  const setBar = (bar, percent, level) => { bar.className = `bar ${level}`; bar.firstElementChild.style.width = `${Math.max(0, Math.min(100, percent))}%`; };

  // ---------------------------------------------------------------- cabeçalho e incidentes
  const favicon = document.querySelector('link[rel="icon"]');
  const defaultFavicon = favicon?.getAttribute('href');
  function renderBrand(brand) {
    // 0.9.1: com logótipo único (X + nome num só desenho) o ícone à parte esconde-se e fica um só logótipo
    const lockup = brand && brand.lockup;
    const name = (brand && brand.name) || 'XDC Control', sub = brand ? (brand.subtitle || '') : '', wm = lockup || (brand && brand.wordmark);
    $('brand-logo').hidden = !!lockup; document.documentElement.classList.toggle('brand-lockup', !!lockup);
    document.documentElement.dataset.brand = (brand && brand.preset) || '';   // paleta da marca pronta (screen.css)
    $('brand-name').textContent = name; $('brand-sub').textContent = sub; $('brand-sub').hidden = !sub || !!wm; $('f-brand').textContent = name;
    if (document.title !== name) document.title = name;
    // marca com logótipo completo (claro e escuro): substitui o texto do nome
    const shop = p => PREVIEW ? String(p).replace(/^\/brand\//, '/assets/brand/') : p;
    const faviconHref = brand?.preset === 'keel' && brand.icon ? shop(brand.icon) : defaultFavicon;
    if (favicon && faviconHref && favicon.getAttribute('href') !== faviconHref) favicon.href = faviconHref;
    $('wm-dark').hidden = $('wm-light').hidden = !wm; $('brand-name').hidden = !!wm;
    // só se troca a imagem quando muda: voltar a pôr o mesmo src recarrega-a (sem cache no monitor) e o logótipo piscava a cada leitura
    const setSrc = (img, src) => { if (img.getAttribute('src') !== src) img.src = src; };
    if (wm) { setSrc($('wm-dark'), shop(wm.dark)); setSrc($('wm-light'), shop(wm.light)); $('wm-dark').alt = $('wm-light').alt = name; }
    const slot = $('brand-logo');
    let wanted = brand && (brand.logo || brand.icon) ? (brand.logo || shop(brand.icon)) : '';
    if (PREVIEW && wanted) wanted = wanted.replace(/^\/logo/, '/api/branding/logo');
    if (wanted === state.logo) return;
    state.logo = wanted;
    if (!state.defaultLogo) state.defaultLogo = [...slot.childNodes];
    if (!wanted) { slot.classList.remove('custom', 'preset'); slot.replaceChildren(...state.defaultLogo); return; }
    const img = new Image();
    img.alt = ''; img.src = wanted;
    img.onerror = () => { state.logo = ''; slot.classList.remove('custom', 'preset'); slot.replaceChildren(...state.defaultLogo); };
    slot.classList.add('custom'); slot.classList.toggle('preset', !brand.logo); slot.replaceChildren(img);
  }

  /** O que merece atenção já: falhas a vermelho, em qualquer página. */
  function incidents(data) {
    const out = [], m = data.metric || {}, h = data.health || {}, seen = new Set();
    const add = (text, level = 'bad') => { if (!seen.has(text)) { seen.add(text); out.push({ text, level }); } };
    if (state.lastOk && Date.now() - state.lastOk > 10000) add(t('lost'));
    else if (data.time && Date.now() / 1000 - state.skew - data.time > 20) add(t('stale'));
    if (data.panel === false) add(t('panel_down'));
    for (const s of data.sites || []) if (s.up === false) add(`${s.name} ${t('inc_site')}`);
    for (const s of data.services || []) if (s.up === false) add(`${s.name}: ${t('inc_svc')}`);
    for (const a of data.alerts || []) if (a.level === 'danger') add(a.title);
    for (const d of data.backup?.external || []) if (!d.ok && d.present !== false) add(`${t('backups')}: ${d.name}`);
    for (const c of data.certs || []) if (c.days < 0) add(`${c.name}: ${t('expired')}`); else if (c.days < 7) add(`${c.name}: ${t('inc_cert')} ${c.days}${t('days')}`);
    if ((m.disk?.percent ?? 0) >= 92) add(`${t('disk')}: ${t('inc_disk')} (${Math.round(m.disk.percent)}%)`);
    if ((h.temp ?? 0) >= 85) add(`${t('y_temp')} ${Math.round(h.temp)}°C: ${t('inc_temp')}`);
    if (data.network?.internet === false) add(t('inc_net'));
    return out;
  }
  function renderIncidents(list) {
    const box = $('incident');
    $('screen').classList.toggle('has-incident', list.length > 0);
    if (!list.length) { box.hidden = true; return; }
    box.hidden = false;
    const shown = list.slice(0, 2), more = list.length - shown.length;
    box.replaceChildren(el('i', 'dot bad'), ...shown.map(i => el('b', '', i.text)), ...(more > 0 ? [el('em', '', `+${more} ${t('inc_more')}`)] : []));
  }

  // ---------------------------------------------------------------- página 1: tudo o que importa
  function top5(rows, make) { return (rows || []).slice(0, 5).map(make); }
  const mbps = v => v == null ? '—' : `${v >= 100 ? Math.round(v) : v.toFixed(1)} Mb/s`;
  const linkText = link => {
    if (!link || !link.iface) return '—';
    const parts = [link.kind === 'wifi' ? t('wifi') : t('cable')];
    if (link.kind === 'wifi' && link.signal != null) parts.push(`${link.signal} dBm`);
    if (link.speed) parts.push(link.speed >= 1000 ? `${link.speed / 1000} Gb/s` : `${Math.round(link.speed)} Mb/s`);
    return parts.join(' · ');
  };
  const linkLevel = link => link && link.kind === 'wifi' && (link.quality === 'poor' ? 'bad' : link.quality === 'fair' ? 'warn' : 'ok') || 'ok';
  /** Cartão «Qualidade da internet» da página 1: velocidade medida, latência, ligação e quantos visitantes consegue servir. */
  function renderInternet(q, data) {
    const lat = q.latency, speed = q.speed, cap = q.capacity, g = q.grade || {}, now = data.time || Date.now() / 1000;
    $('inet-grade').textContent = g.level ? t('g_' + g.level) : '';
    $('inet-grade').className = `grade ${{ excellent: 'ok', good: 'ok', fair: 'warn', poor: 'bad', offline: 'bad' }[g.level] || ''}`;
    const rows = [
      speed ? kv('ok', t('dl'), `${mbps(speed.down)}`) : kv('mute', t('dl'), q.running ? t('testing') : '—'),
      speed ? kv(speed.up < 10 ? 'warn' : 'ok', t('ul'), `${mbps(speed.up)}`) : kv('mute', t('ul'), '—'),
      lat ? kv(lat.avg > 80 ? 'warn' : 'ok', t('latency'), lat.avg != null ? `${Math.round(lat.avg)} ms · ${t('jitter')} ${Math.round(lat.jitter || 0)} ms` : t('offline')) : kv('mute', t('latency'), '—'),
      lat ? kv(lat.loss > 1 ? (lat.loss > 5 ? 'bad' : 'warn') : 'ok', t('loss'), `${lat.loss}%`) : null,
      kv(linkLevel(q.link), t('conn'), linkText(q.link)),
      cap ? kv('ok', t('capacity'), `≈ ${cap.visitors_per_min.toLocaleString(locale())} ${t('visitors_min')}`) : null,
      speed && speed.at ? el('li', 'note', `${t('tested')} ${t('ago', span(now - speed.at))}`) : null,
    ].filter(Boolean);
    fill($('inet'), rows, '—');
  }
  function main(data, hist, m) {
    const cpu = m.cpu || 0, mem = m.memory || {}, disk = m.disk || {}, swap = m.swap || {}, net = m.network || {};
    kpi('k-cpu', { value: cpu.toFixed(0), unit: '%', top: m.cores ? `${m.cores} ${t('cores')}` : '', sub: m.load ? `${t('load')} ${m.load.map(v => v.toFixed(2)).join('  ')}` : '', level: tone(cpu) });
    spark($('k-cpu').querySelector('svg'), [{ values: hist.cpu || [], cls: 'k1', max: 100 }]);
    // sensores: a temperatura do processador, as ventoinhas e os discos/sensores mais quentes
    const h0 = data.health || {}, sens = h0.sensors || [], fans = h0.fans || [];
    const disksT = sens.filter(x => x.name.startsWith('Disco')), hottest = sens.filter(x => !x.name.startsWith('Disco') && !x.name.startsWith('CPU') && !x.name.startsWith('Núcleo'))[0];
    kpi('k-sens', { value: h0.temp != null ? Math.round(h0.temp) : '—', unit: h0.temp != null ? '°C' : '', top: fans.length ? fans.map(f => `${f.rpm} rpm`).join(' · ') : '',
      sub: [...disksT.map(d => `${d.name} ${Math.round(d.value)}°C`), hottest ? `${hottest.name} ${Math.round(hottest.value)}°C` : ''].filter(Boolean).join('  ·  ') || (sens.length ? `${sens.length} ${t('sensors').toLowerCase()}` : t('no_sensors')),
      level: h0.temp != null ? tone(h0.temp, 70, 85) : 'ok' });
    kpi('k-mem', { value: (mem.percent || 0).toFixed(0), unit: '%', top: size(mem.total), sub: `${size(mem.used)} ${t('used')}`, level: tone(mem.percent || 0) });
    spark($('k-mem').querySelector('svg'), [{ values: hist.mem || [], cls: 'k2', max: 100 }]);
    const diskCard = kpi('k-disk', { value: (disk.percent || 0).toFixed(0), unit: '%', top: disk.total ? size(disk.total) : '', sub: `${size(disk.free)} ${t('free')}`, level: tone(disk.percent || 0, 80, 90) });
    const bars = diskCard.querySelectorAll('.bar');
    setBar(bars[0], disk.percent || 0, tone(disk.percent || 0, 80, 90));
    diskCard.querySelector('.k-swap').textContent = `${t('swap')}  ${(swap.percent || 0).toFixed(0)}%${swap.total ? `  ·  ${size(swap.total)}` : ''}`;
    setBar(bars[1], swap.percent || 0, tone(swap.percent || 0, 50, 80));
    const peak = Math.max(1024, ...(hist.rx || []), ...(hist.tx || []));
    kpi('k-net', { value: `↓ ${size(net.rx)}/s`, sub: `↑ ${size(net.tx)}/s`, top: net.total_rx ? `Σ ${size(net.total_rx + (net.total_tx || 0))}` : '' });
    spark($('k-net').querySelector('svg'), [{ values: hist.rx || [], cls: 'k4', max: peak }, { values: hist.tx || [], cls: 'k3', max: peak }]);

    // internet: a qualidade real da ligação (medida pelo painel), não só o débito de agora
    const q = data.netq || {}, lat = q.latency, speed = q.speed, grade = q.grade || {};
    const gradeLevel = { excellent: 'ok', good: 'ok', fair: 'warn', poor: 'bad', offline: 'bad' }[grade.level] || 'ok';
    kpi('k-inet', { value: lat && lat.avg != null ? String(Math.round(lat.avg)) : '—', unit: lat && lat.avg != null ? 'ms' : '', top: grade.level ? t('g_' + grade.level) : '',
                    sub: speed ? `↓ ${mbps(speed.down)}   ↑ ${mbps(speed.up)}` : q.running ? t('testing') : t('no_speed'), level: gradeLevel });
    spark($('k-inet').querySelector('svg'), [{ values: q.lat_history || [], cls: 'k2' }]);
    renderInternet(q, data);

    const sites = [...(data.sites || [])].sort((a, b) => (a.up === true) - (b.up === true) || String(a.name).localeCompare(String(b.name)));
    $('sites-count').textContent = sites.length ? `${sites.filter(s => s.up === true).length}/${sites.length}` : '';
    $('sites').classList.toggle('two', sites.length > 5);
    fill($('sites'), sites.map(s => row(s.up, String(s.name || ''), s.up && s.latency != null ? `${Math.round(s.latency)} ms` : String(s.detail || ''))), t('no_sites'));

    const services = (data.services || []).map(s => row(s.up, String(s.name))), c = data.containers;
    if (c) services.unshift(row(c.stopped ? 'warn' : true, `${t('containers')}: ${c.running} ${t('running')}${c.stopped ? `, ${c.stopped} ${t('stopped')}` : ''}`));
    $('services-count').textContent = (data.services || []).length ? `${data.services.filter(s => s.up === true).length}/${data.services.length}` : '';
    fill($('services'), services, '—');

    const consumers = data.consumers || {}, total = mem.total || 1;
    const cons = (name, count, value, percent, cls) => { const r = el('div', 'cons'); r.append(el('span', 'n', `${name}${count > 1 ? ` ×${count}` : ''}`), el('span', 'd', value), meter(percent, cls)); return r; };
    fill($('top-mem'), top5(consumers.memory, g => cons(g.name, g.count, size(g.memory), g.memory / total * 100, 'ok')), '—');
    fill($('top-cpu'), top5((consumers.cpu || []).filter(g => g.cpu >= 0.1), g => cons(g.name, g.count, `${g.cpu.toFixed(1)}%`, g.cpu, 'ok')), '—');

    const b = data.backup || {}, rows = [], now = data.time || Date.now() / 1000;
    // cópias feitas fora do painel (XDC_SCREEN_BACKUPS): uma linha por destino
    for (const d of b.external || []) rows.push(row(d.ok ? true : d.present === false ? 'warn' : false, String(d.name), d.present === false ? t('bk_absent') : d.last ? t('ago', span(now - d.last)) : String(d.detail || t('bk_never'))));
    if (b.enabled || !(b.external || []).length) {   // as cópias do próprio painel (sem destinos externos, como antes)
      if (b.failed) rows.push(row(false, t('bk_failed')));
      if (!b.enabled) rows.push(row('warn', t('bk_off')));
      else if (b.overdue) rows.push(row('warn', t('bk_old')));
      if (b.last) rows.push(row(!(b.failed || b.overdue) ? true : 'warn', `${t('bk_last')}: ${t('ago', span(now - b.last))}`));
      else rows.push(row('warn', t('bk_never')));
      if (b.next) rows.push(el('li', 'note', `${t('bk_next')}: ${new Date(b.next * 1000).toLocaleString(locale(), { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })}`));
      if (b.local_only) rows.push(el('li', 'note', t('bk_local')));
    }
    fill($('backups'), rows, '—');

    const alerts = (data.alerts || []).map(a => row(a.level === 'danger' ? false : 'warn', String(a.title || '')));
    if (data.panel === false) alerts.unshift(row(false, t('panel_down')));
    if (data.panel_update) alerts.push(row('warn', t('panel_update')));
    $('alerts-count').textContent = alerts.length ? String(alerts.length) : '';
    fill($('alerts'), alerts.length ? alerts : [row(true, t('all_good'))], t('all_good'));

    const s = data.security || {}, certs = data.certs || [], soon = certs.find(x => x.days < 21);
    fill($('security'), [
      s.f2b ? kv(s.banned > 0 ? 'warn' : 'ok', t('s_banned'), String(s.banned)) : kv('mute', t('s_banned'), t('nof2b')),
      s.f2b ? kv(s.failed > 10 ? 'warn' : 'ok', t('s_failed'), String(s.failed)) : null,
      kv('ok', t('s_ssh'), String((s.logins || []).length)),
      kv('ok', t('s_ext'), `${s.external ?? 0}`),
      kv((s.exposed || []).length ? 'warn' : 'ok', t('s_exposed'), (s.exposed || []).length ? s.exposed.map(p => p.port).join(', ') : t('none_f')),
      kv(soon ? (soon.days < 7 ? 'bad' : 'warn') : certs.length ? 'ok' : 'mute', t('s_certs'), soon ? `${soon.name} · ${soon.days}${t('days')}` : certs.length ? t('certs_ok') : '—'),
    ].filter(Boolean), '—');

    const h = data.health || {}, clock = data.clock || {}, inet = data.network || {};
    const pr = data.procs, sys = [kv('ok', t('y_uptime'), `${span(m.uptime || 0)}${m.load ? ` · ${m.load[0].toFixed(2)}` : ''}`)];
    const count = pr ? pr.total : m.process_count;
    if (count != null) sys.push(kv(pr && pr.zombie > 20 ? 'warn' : 'ok', t('p_total'), pr ? `${num(count)} · ${num(pr.running)} ${t('p_running').toLowerCase()}` : num(count)));
    if (h.updates != null) sys.push(kv(h.updates ? 'warn' : 'ok', t('y_updates'), h.updates ? `${h.updates}${h.security ? ` (${h.security} ${t('sec')})` : ''}` : t('uptodate')));
    if (h.reboot != null) sys.push(kv(h.reboot ? 'warn' : 'ok', t('y_reboot'), h.reboot ? t('yes') : t('no')));
    if (h.firewall != null) sys.push(kv(h.firewall ? 'ok' : 'bad', t('y_fw'), h.firewall ? t('on') : t('off')));
    if (h.temp != null) sys.push(kv(tone(h.temp, 70, 85), t('y_temp'), `${Math.round(h.temp)}°C${h.fan ? ` · ${Math.round(h.fan)} rpm` : ''}`));
    if (clock.ntp != null) sys.push(kv(clock.ntp ? 'ok' : 'warn', t('y_clock'), clock.ntp ? t('clock_ok') : t('clock_bad')));
    for (const d of clock.display || []) sys.push(kv('ok', t('y_display'), `${d.connector} · ${d.mode}`));
    fill($('system'), sys, '—');
  }

  // ---------------------------------------------------------------- página 2: gráficos e detalhe
  /** Gráfico grande com linhas de grelha; a legenda mostra agora, média e pico de cada série. */
  function chart(svgId, legendId, series, { max, fmt = v => String(Math.round(v)) } = {}) {
    const svg = $(svgId);
    spark(svg, series.map(s => ({ values: s.values, cls: s.cls, max })));
    const legend = $(legendId);
    legend.replaceChildren(...series.map(s => {
      const vals = s.values.length ? s.values : [0], avg = vals.reduce((a, b) => a + b, 0) / vals.length, item = el('span', 'lg');
      item.append(el('i', `k-dot ${s.cls}`), el('span', '', s.label), el('b', '', fmt(vals[vals.length - 1])), el('em', '', `Ø ${fmt(avg)} · ▲ ${fmt(Math.max(...vals))}`));
      return item;
    }));
  }
  function details(data, hist, m) {
    const cores = m.per_cpu || [], inet = data.network || {}, io = m.io || {}, s = data.security || {}, q = data.netq || {};
    fill($('cores'), cores.map((v, i) => { const c = el('div', 'core'); c.append(el('span', 'n', `${i}`), meter(v, tone(v)), el('span', 'p', `${Math.round(v)}%`)); return c; }), '—');
    chart('h-chart', 'h-legend', [{ values: hist.cpu || [], cls: 'k1', label: t('cpu') }, { values: hist.mem || [], cls: 'k2', label: t('memory_t') }], { max: 100, fmt: v => `${Math.round(v)}%` });
    const peak = Math.max(1024, ...(hist.rx || []), ...(hist.tx || []));
    chart('n-chart', 'n-legend', [{ values: hist.rx || [], cls: 'k4', label: '↓' }, { values: hist.tx || [], cls: 'k3', label: '↑' }], { max: peak, fmt: v => `${size(v)}/s` });
    const nics = (inet.ifaces || []).map(i => row(i.up ? true : null, String(i.name), i.speed ? (i.speed >= 1000 ? `${i.speed / 1000} Gb/s` : `${i.speed} Mb/s`) : ''));
    fill($('ifaces'), nics, '—');

    // internet: latência ao longo do tempo e histórico dos testes de velocidade
    const lat = q.latency;
    $('inet-now').textContent = lat && lat.avg != null ? `${Math.round(lat.avg)} ms` : '';
    chart('l-chart', 'l-legend', [{ values: q.lat_history || [], cls: 'k2', label: t('latency') }], { fmt: v => `${Math.round(v)} ms` });
    renderSpeeds(q.speed_history || []);

    fill($('disks'), (data.disks || []).map(d => { const r = el('div', 'diskrow'); r.append(el('span', 'n', String(d.label || d.mount)), meter(d.percent, tone(d.percent, 80, 90)), el('span', 'p', `${Math.round(d.percent)}%`), el('span', 'f', `${size(d.free)} ${t('free')}`)); return r; }), '—');
    fill($('io'), [row(el('i', 'dotl'), t('read'), `${size(io.read)}/s`), row(el('i', 'dotl'), t('write'), `${size(io.write)}/s`)], '—');

    // processos: quantos há, em que estado, e os que mais trabalham agora
    const pr = data.procs;
    $('pr-count').textContent = pr ? num(pr.total) : m.process_count != null ? num(m.process_count) : '';
    // números em grelha (cabem sempre, nunca passam de página): estados, threads, ligações, ficheiros abertos e quantos já foram criados
    const short = n => n == null ? '—' : n >= 1e6 ? `${(n / 1e6).toFixed(n >= 1e7 ? 0 : 1)} M` : n >= 1e4 ? `${Math.round(n / 1e3)} k` : num(n);
    const tile = (value, label, level) => { const b = el('div', `ps ${level || ''}`); b.append(el('b', '', short(value)), el('span', '', label)); return b; };
    $('pr-stats').replaceChildren(...(pr ? [
      tile(pr.running, t('p_running'), 'ok'), tile(pr.sleeping, t('p_sleeping')), tile(pr.zombie, t('p_zombie'), pr.zombie > 20 ? 'warn' : ''),
      tile(pr.threads, t('p_threads')), tile(pr.tcp, t('p_tcp')), tile(pr.fds, t('p_fds'), pr.fds_max && pr.fds / pr.fds_max > .8 ? 'warn' : ''),
    ] : []));
    $('pr-stats').title = pr && pr.forks != null ? `${t('p_forks')}: ${num(pr.forks)}` : '';
    fill($('pr-top'), (pr ? pr.top : []).map(p => { const r = el('div', 'cons'); r.append(el('span', 'n', `${p.name}${p.user && p.user !== '—' ? ` · ${p.user}` : ''}`), el('span', 'd', `${Number(p.cpu || 0).toFixed(1)}% · ${size(p.memory)}`), meter(Math.min(100, p.cpu || 0), tone(p.cpu || 0))); return r; }), '—');

    // sites e APIs com o tempo de resposta medido a partir do servidor
    const live = new Map((data.sites || []).map(x => [String(x.name).toLowerCase(), x])), apps = data.apps || [];
    const liveOf = a => live.get(String(a.domain || a.name).toLowerCase());
    $('apps-count').textContent = apps.length ? String(apps.length) : '';
    fill($('apps'), [...apps].sort((a, b) => ((liveOf(a) || {}).up === true) - ((liveOf(b) || {}).up === true) || String(a.name).localeCompare(String(b.name))).map(a => {
      const l = liveOf(a) || {};
      return row(l.up ?? null, String(a.name), l.up && l.latency != null ? `${String(a.domain || a.kind)} · ${Math.round(l.latency)} ms` : String(a.domain || a.kind));
    }), t('no_apps'));

    fill($('certs'), (data.certs || []).map(c => row(c.days < 7 ? false : c.days < 21 ? 'warn' : true, String(c.name), c.days < 0 ? t('expired') : `${c.days} ${t('days')}`)), t('no_certs'));
    fill($('logins'), (s.logins || []).map(u => row(el('i', 'dotl'), String(u.user), `${mask(u.host)} · ${when(u.since)}`)), t('no_logins'));
    fill($('jails'), (s.jails || []).map(j => row(j.banned ? 'warn' : true, String(j.jail), `${j.banned} ${t('banned')} · ${j.failed} ${t('failing')}`)), s.f2b ? t('nothing') : t('nof2b'));
    const log = [...(data.jobs || []).map(j => ({ time: j.time, name: j.kind, status: j.status })), ...(data.audit || []).map(a => ({ time: a.time, name: a.action }))].sort((a, b) => b.time - a.time).slice(0, 14);
    fill($('activity'), log.map(x => row(x.status === 'failed' ? false : x.status === 'running' || x.status === 'queued' ? 'warn' : el('i', 'dotl'), String(x.name), when(x.time))), t('no_activity'));

    // a máquina: o que ela é
    const mem = m.memory || {}, h = data.health || {};
    fill($('hw'), [
      data.os ? kv('mute', 'OS', String(data.os)) : null,
      data.kernel ? kv('mute', t('kernel'), `${data.kernel}${data.arch ? ` · ${data.arch}` : ''}`) : null,
      data.cpu_model ? kv('mute', t('cpu_model'), String(data.cpu_model).replace(/\((R|TM)\)|CPU @.*$/g, '').replace(/\s+/g, ' ').trim()) : null,
      kv('mute', t('cpu'), `${m.cores || '—'} ${t('cores')} · ${size(mem.total)}`),
      data.ip ? kv('mute', t('address'), String(data.ip)) : null,
      h.temp != null ? kv(tone(h.temp, 70, 85), t('y_temp'), `${Math.round(h.temp)}°C${h.fan ? ` · ${Math.round(h.fan)} rpm` : ''}`) : null,
      m.uptime ? kv('ok', t('y_uptime'), `${span(m.uptime)}${m.load ? ` · ${m.load.map(v => v.toFixed(2)).join(' ')}` : ''}`) : null,
      pr && pr.boot ? kv('mute', t('p_boot'), stamp(pr.boot)) : null,
      pr ? kv('mute', t('p_users'), num(pr.users)) : null,
      pr && pr.forks != null ? kv('mute', t('p_forks'), num(pr.forks)) : null,
    ].filter(Boolean), '—');
  }
  /** Barras dos últimos testes de velocidade: descarga e envio lado a lado. */
  function renderSpeeds(list) {
    const box = $('speeds');
    if (!list.length) { box.replaceChildren(el('div', 'empty', t('no_speed'))); return; }
    const top = Math.max(1, ...list.flatMap(x => [x.down, x.up])), cols = list.slice(-10);
    box.replaceChildren(...cols.map(x => {
      const col = el('div', 'sp-col'), d = el('i', 'sp-bar k1'), u = el('i', 'sp-bar k2');
      d.style.height = `${Math.max(4, x.down / top * 100)}%`; u.style.height = `${Math.max(4, x.up / top * 100)}%`;
      const pair = el('div', 'sp-pair'); pair.append(d, u);
      col.append(pair, el('small', '', `${Math.round(x.down)}/${Math.round(x.up)}`));
      return col;
    }));
  }
  // ---------------------------------------------------------------- página 3: visitas, sensores e armazenamento
  function traffic(data, hist, m) {
    const tr = data.traffic || {}, tot = tr.totals || {}, series = tr.series || [], fmt = n => n == null ? '—' : Number(n).toLocaleString(locale());
    const live = tr.live;      // o que está a acontecer agora (últimos 5 minutos), ao lado do total do dia
    $('visits-when').textContent = live ? `${t('last24')}  ·  ${t('now5')}: ${fmt(live.requests)} ${t('requests').toLowerCase()} · ${fmt(live.visitors)} ${t('visitors').toLowerCase()}` : t('last24');
    $('vnums').replaceChildren(...[['visitors', tot.visitors], ['pages', tot.pages], ['requests', tot.requests]].map(([k, v], i) => {
      const b = el('div', `vnum k${i + 1}`); b.append(el('b', '', fmt(v)), el('span', '', t(k))); return b;
    }));
    const svg = $('vchart'), NS = 'http://www.w3.org/2000/svg';
    svg.replaceChildren();
    if (series.length) {
      const pMax = Math.max(1, ...series.map(s => s.pages || 0)), rMax = Math.max(1, ...series.map(s => s.requests || 0)), w = 100 / series.length;
      series.forEach((s, i) => { const r = document.createElementNS(NS, 'rect'), hgt = (s.pages || 0) / pMax * 36; r.setAttribute('x', (i * w + w * .15).toFixed(2)); r.setAttribute('width', (w * .7).toFixed(2)); r.setAttribute('y', (40 - hgt).toFixed(2)); r.setAttribute('height', hgt.toFixed(2)); r.setAttribute('class', 'vb'); svg.append(r); });
      const line = series.map((s, i) => `${i ? 'L' : 'M'}${(i * w + w / 2).toFixed(2)} ${(39 - (s.requests || 0) / rMax * 34).toFixed(2)}`).join(' '), path = document.createElementNS(NS, 'path');
      path.setAttribute('d', line); path.setAttribute('class', 'ln k2'); svg.append(path);
      const hour = ts => new Date(ts * 1000).toLocaleTimeString(locale(), { hour: '2-digit', minute: '2-digit' });
      $('vaxis').replaceChildren(...[series[0], series[Math.floor(series.length / 2)], series[series.length - 1]].map(s => el('span', '', hour(s.ts))));
    } else {
      $('vaxis').replaceChildren(el('span', '', data.traffic === undefined || data.traffic === null ? '' : t('no_traffic')));
    }

    const sens = (data.health || {}).sensors || [], fans = (data.health || {}).fans || [];
    $('sensors-count').textContent = sens.length ? String(sens.length + fans.length) : '';
    fill($('fans'), fans.map(f => { const li = el('li', 'fan'); li.append(el('span', 'n', f.name), f.max ? meter((f.rpm - (f.min || 0)) / Math.max(1, f.max - (f.min || 0)) * 100, 'ok') : el('span'), el('span', 'd', `${f.rpm} rpm`)); return li; }), t('fan') + ' —');
    const lv = l => l === 'critical' ? 'bad' : l === 'hot' ? 'warn' : 'ok';
    fill($('sensors'), sens.map(x => { const r = el('div', 'srow'); r.append(el('span', 'n', x.name), meter(Math.min(100, x.value), lv(x.level)), el('span', `p ${lv(x.level)}`, `${Math.round(x.value)}°`)); return r; }), t('no_sensors'));

    const top = tr.top_sites || [], peak = Math.max(1, ...top.map(s => s.pages));
    fill($('topsites'), top.map(s => { const r = el('div', 'cons'); r.append(el('span', 'n', s.host), el('span', 'd', `${fmt(s.pages)} · ${fmt(s.visitors)} ${t('visitors').toLowerCase()}`), meter(s.pages / peak * 100, 'ok')); return r; }), t('no_traffic'));

    const ev = tr.events || {}, sec = data.security || {};
    fill($('sec24'), [
      ev.firewall != null ? kv(ev.firewall > 200 ? 'warn' : 'ok', t('fw_events'), fmt(ev.firewall)) : null,
      ev.bans != null ? kv(ev.bans ? 'warn' : 'ok', t('bans24'), fmt(ev.bans)) : null,
      kv((tr.banned_now ?? sec.banned) ? 'warn' : 'ok', t('banned_now'), fmt(tr.banned_now ?? sec.banned ?? 0)),
      sec.f2b ? kv(sec.failed > 10 ? 'warn' : 'ok', t('s_failed'), fmt(sec.failed)) : null,
      kv('ok', t('s_ssh'), fmt((sec.logins || []).length)),
      tr.mail_queue != null ? kv(tr.mail_queue > 20 ? 'warn' : 'ok', t('mail_queue'), fmt(tr.mail_queue)) : null,
    ].filter(Boolean), '—');

    const nas = tr.nas, dh = tr.disk_health, st = [];
    for (const d of data.disks || []) st.push(kv(tone(d.percent, 80, 90), String(d.label || d.mount), `${Math.round(d.percent)}% · ${size(d.free)} ${t('free')}`));
    if (nas && !nas.mounted) st.push(kv('bad', t('nas'), t('not_mounted')));
    if (dh) {
      st.push(kv(dh.passed ? 'ok' : 'bad', t('smart'), dh.passed ? t('smart_ok') : t('smart_bad')));
      if (dh.pending != null) st.push(kv(dh.pending ? 'warn' : 'ok', t('pending'), fmt(dh.pending)));
      if (dh.reallocated != null) st.push(kv(dh.reallocated ? 'warn' : 'ok', t('reallocated'), fmt(dh.reallocated)));
    }
    fill($('storage'), st, '—');
  }
  const VIEWS = { main, details, traffic };

  // ---------------------------------------------------------------- desenho completo
  function render() {
    const payload = state.data;
    if (!payload) return;
    const data = payload.data, hist = payload.history || {}, m = data.metric, cfg = state.config;
    const lang = data.lang in LANG_INDEX ? data.lang : 'en';
    if (lang !== state.drawnLang) {      // os rótulos fixos só se reescrevem quando muda a língua
      state.lang = state.drawnLang = lang;
      document.documentElement.lang = locale();
      document.querySelectorAll('[data-t]').forEach(n => { n.textContent = t(n.dataset.t); });
    }
    safely('brand', () => renderBrand(data.brand));
    $('host-name').textContent = data.hostname || '';
    $('host-info').textContent = [data.ip, data.os].filter(Boolean).join('  ·  ');
    $('f-version').textContent = data.version || '';
    const panel = $('panel-state');
    panel.lastElementChild.textContent = data.panel === false ? t('panel_off') : data.panel ? t('panel_on') : '';
    panel.firstElementChild.className = `dot ${data.panel === false ? 'bad' : data.panel ? '' : 'mute'}`;
    panel.hidden = data.panel === undefined;
    const access = String(data.access || '').replace(/\s*->\s*/, '  →  ');
    $('access').textContent = access; $('access').title = access;
    // «À espera da primeira leitura» só antes da primeira leitura de sempre: depois disso o ecrã nunca volta a ficar em branco
    $('waiting').hidden = !!m || state.drawn;
    $('waiting-text').textContent = t('waiting');
    if (!m) return;
    state.drawn = true;

    safely('incidents', () => renderIncidents(incidents(data)));
    const views = cfg.views, current = views[state.view % views.length];
    for (const v of VIEW_IDS) { const node = $('v-' + v); if (node.hidden !== (v !== current)) node.hidden = v !== current; }
    safely(current, () => VIEWS[current](data, hist, m));
    // blocos cujo dado envelheceu (a verificação falha ou demora): ficam apagados em vez de mentirem
    const ages = data.ages || {}, nowS = Date.now() / 1000 - state.skew;
    document.querySelectorAll(`#v-${current} [data-part]`).forEach(n => { const at = ages[n.dataset.part]; n.classList.toggle('stale', at !== undefined && nowS - at > 300); });
    const box = $('dots'), key = `${state.lang}|${views.join()}|${current}`;
    if (box.dataset.key !== key) {
      box.dataset.key = key;
      box.replaceChildren(...(views.length < 2 ? [] : views.map(v => el('span', v === current ? 'on' : '', t('v_' + v)))));
    }
  }

  // ---------------------------------------------------------------- configuração aplicada ao ecrã
  function applyConfig(cfg, payload) {
    // ?view=details fixa uma página (útil para pré-visualizar e para verificar o desenho)
    state.config = VIEWS[query.get('view')] ? { ...cfg, views: [query.get('view')] } : cfg;
    cfg = state.config;
    const root = document.documentElement, theme = THEMES.includes(payload.theme) ? payload.theme : 'azul';
    [...root.classList].filter(c => c.startsWith('t-')).forEach(c => root.classList.remove(c));
    root.classList.add(`t-${theme}`);
    if (query.get('lite') === '1') root.classList.add('lite');
    root.style.setProperty('--mx', `${cfg.margin}vw`);
    root.style.setProperty('--my', `${cfg.margin}vh`);
  }
  function applyNight() {
    const cfg = state.config, dim = $('dim');
    if (!cfg || !cfg.dim_enabled) { dim.style.opacity = '0'; return; }
    const now = new Date(), cur = now.getHours() * 60 + now.getMinutes(), mins = s => +s.slice(0, 2) * 60 + +s.slice(3);
    const from = mins(cfg.dim_from), to = mins(cfg.dim_to), night = from === to ? false : from < to ? cur >= from && cur < to : cur >= from || cur < to;
    dim.style.opacity = night ? String((100 - cfg.dim_level) / 100) : '0';
  }
  const SHIFTS = [[0, 0], [.5, .3], [-.5, .4], [.3, -.5], [-.4, -.3]];
  function applyShift() {
    const [x, y] = state.config && state.config.shift ? SHIFTS[state.shift % SHIFTS.length] : [0, 0];
    $('screen').style.transform = x || y ? `translate(${x}rem, ${y}rem)` : '';
  }

  // ---------------------------------------------------------------- relógio, páginas e ligação
  function tick() {
    const now = new Date();
    $('clock').textContent = now.toLocaleTimeString(locale(), { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
    $('date').textContent = now.toLocaleDateString(locale(), { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
    const ago = state.lastOk ? Math.round((Date.now() - state.lastOk) / 1000) : null;
    $('live-dot').className = `dot ${ago === null ? 'mute' : ago > 10 ? 'bad' : ago > 6 ? 'warn' : ''}`;
    $('live-text').textContent = ago === null ? '…' : ago > 6 ? t('lost') : `${t('live')} · ${t('updated')} ${now.toLocaleTimeString(locale(), { hour12: false })}`;
    const cfg = state.config;
    if (!cfg) return;
    const nowMs = Date.now();
    let redraw = false;
    const rotating = cfg.views.length > 1;
    if (rotating && nowMs - state.viewSince >= cfg.rotate * 1000) {
      const next = (state.view + 1) % cfg.views.length;
      // recarregar (código novo do painel, ou a renovação de algumas em algumas horas) só no regresso à página 1 e sem ecrã de espera
      if (next === 0 && wantsReload(nowMs)) { reloadSeamlessly(); return; }
      state.view = next; state.viewSince = nowMs; state.tick = 0; state.pageSince = nowMs; redraw = true;
      // o pequeno deslocamento contra marcas no monitor acontece na troca de página, escondido por ela (nunca a meio de uma página)
      if (nowMs - (state.shiftSince || 0) >= 180000) { state.shift++; state.shiftSince = nowMs; applyShift(); }
    }
    if (nowMs - (state.pageSince || 0) >= cfg.page * 1000) { state.tick++; state.pageSince = nowMs; redraw = true; }
    if (!rotating) {
      if (wantsReload(nowMs)) { reloadSeamlessly(); return; }
      if (nowMs - (state.shiftSince || 0) >= 180000) { state.shift++; state.shiftSince = nowMs; applyShift(); }
    }
    if (redraw) render();
    if (now.getSeconds() % 20 === 0) applyNight();
  }

  /** Aplica a configuração quando ela muda; a primeira vez arranca os relógios das páginas. Mudar a configuração volta à página 1. */
  function takeConfig(payload, view = 0) {
    const raw = JSON.stringify(payload.config);
    if (state.config && raw === state.raw) return;
    const first = !state.config;
    state.raw = raw;
    applyConfig(payload.config, payload);
    state.view = view;
    if (first) { state.viewSince = state.pageSince = state.shiftSince = Date.now(); applyNight(); applyShift(); }
  }

  // ---------------------------------------------------------------- recarregar sem se notar
  // O ecrã fica ligado meses. De algumas em algumas horas (ou quando o painel traz código novo, ou depois de muitos erros) a página
  // recarrega-se, mas só quando a rotação volta à página 1 e levando consigo os últimos dados: desenha logo, sem «À espera…» nem ecrã em branco.
  const BOOTED = Date.now(), RENEW_MS = 6 * 3600 * 1000, KEEP = 'xdc-screen-state';
  const wantsReload = nowMs => !PREVIEW && (state.newBuild || nowMs - BOOTED >= RENEW_MS || (state.errors || 0) >= 50);
  function reloadSeamlessly() {
    try { sessionStorage.setItem(KEEP, JSON.stringify({ at: Date.now(), payload: state.data, shift: state.shift })); } catch { /* sem armazenamento: recarrega na mesma */ }
    location.reload();
  }
  function restore() {
    let saved = null;
    try { saved = JSON.parse(sessionStorage.getItem(KEEP) || 'null'); sessionStorage.removeItem(KEEP); } catch { saved = null; }
    if (!saved || !saved.payload || Date.now() - saved.at > 60000) return;
    state.data = saved.payload; state.shift = saved.shift || 0;
    state.build = null;     // a versão nova chega na primeira leitura
    takeConfig(saved.payload);
    render();
  }

  async function poll() {
    let next = 2000;      // o serviço mede CPU, memória e rede de 2 em 2 s: a página acompanha
    try {
      const response = await fetch(SOURCE, { cache: 'no-store', headers: PREVIEW ? { 'X-XDC-Preview': '1' } : {} });
      if (!response.ok) throw new Error(response.status);
      const payload = await response.json();
      // o serviço de dados acabou de arrancar e ainda não mediu nada: fica o último desenho em vez de um ecrã vazio
      if (payload.data && !payload.data.metric && state.data && state.data.data.metric) payload.data.metric = state.data.data.metric;
      state.lastOk = Date.now(); state.data = payload;
      state.skew = Date.now() / 1000 - (payload.now || Date.now() / 1000);
      // depois de uma atualização do painel a página recarrega-se para correr o código novo, mas só no regresso à página 1
      if (state.build && payload.build && payload.build !== state.build) state.newBuild = true;
      else state.build = payload.build || state.build;
      takeConfig(payload);
      render();
    } catch (error) {
      next = 1000;      // sem ligação (o serviço está a reiniciar): tenta outra vez de segundo a segundo
      if (state.data) renderIncidents(incidents(state.data.data));
    }
    setTimeout(poll, next);
  }

  // Rato e teclado: o ponteiro e o botão «Consola» só aparecem enquanto alguém os usa e desaparecem sozinhos. Sem os usar, nada sai deste ecrã.
  const consoleButton = $('console-btn'), pointer = $('ptr');
  let awake = 0, armed = 0;
  const arm = on => { clearTimeout(armed); consoleButton.dataset.armed = on ? '1' : ''; consoleButton.textContent = t('console'); if (on) { consoleButton.textContent = t('console_ask'); armed = setTimeout(() => arm(false), 4000); } };
  // O Chromium envia um «mousemove» sozinho sempre que o desenho muda debaixo do cursor parado (a troca de página fazia-o):
  // só conta como alguém a mexer no rato quando o ponteiro muda mesmo de sítio.
  let lastX = null, lastY = null;
  const moved = event => {
    const x = event.screenX, y = event.screenY, first = lastX === null;
    const far = !first && Math.abs(x - lastX) + Math.abs(y - lastY) > 3;
    if (first || far) { lastX = x; lastY = y; }
    return far;
  };
  const wake = event => {
    if (PREVIEW) return;
    if (event && event.type === 'mousemove' && !moved(event)) return;
    document.body.classList.add('awake');
    if (event && event.clientX !== undefined) { pointer.style.left = `${event.clientX}px`; pointer.style.top = `${event.clientY}px`; }
    clearTimeout(awake);
    awake = setTimeout(() => { document.body.classList.remove('awake'); arm(false); }, 5000);
  };
  ['mousemove', 'mousedown', 'keydown', 'touchstart'].forEach(name => window.addEventListener(name, wake, { passive: true }));
  consoleButton.addEventListener('click', async () => {
    if (PREVIEW) return;
    if (!consoleButton.dataset.armed) { arm(true); return; }      // dois toques: um deles sozinho nunca sai do ecrã
    consoleButton.textContent = t('console_wait');
    try { await fetch('/console', { method: 'POST', headers: { 'X-XDC-Console': '1' } }); } catch { /* o serviço já pode ter parado o ecrã */ }
  });
  consoleButton.textContent = t('console');

  restore(); tick(); poll();
  setInterval(() => safely('tick', tick), 1000);
  let resizing = 0;
  window.addEventListener('resize', () => { clearTimeout(resizing); resizing = setTimeout(() => safely('resize', render), 250); });
  // um erro fora do desenho também conta: depois de muitos, a página renova-se sozinha no regresso à página 1 (nunca a meio)
  window.addEventListener('error', () => { state.errors = (state.errors || 0) + 1; });
})();
