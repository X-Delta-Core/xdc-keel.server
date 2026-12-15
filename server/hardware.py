# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:30509c906516c0d8 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Hardware, temperaturas e ajustes do servidor.

Lê o que o computador realmente tem (CPU, memória, discos, placas gráficas, BIOS, sensores) com os comandos do sistema
(lscpu, lsblk, dmidecode, lspci, smartctl, nvidia-smi, sensors, timedatectl…) e, no Windows de desenvolvimento, com CIM.
Todos os comandos usam listas de argumentos; o que não existe devolve campos vazios, nunca erros.

Os ajustes (sysctl, swap, NTP, journald, atualizações automáticas) são propostos com o valor atual e o recomendado,
aplicados só depois de confirmados, ficam num ficheiro gerido (`/etc/sysctl.d/99-xdc-tuning.conf`) e podem ser revertidos."""
import collections
import json
import os
import platform
import re
import shutil
import threading
import time
from pathlib import Path

import psutil
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import applesmc, compat, store, system

router = APIRouter(prefix='/api')
WARN_C, CRIT_C = 75.0, 90.0
_history = collections.defaultdict(lambda: collections.deque(maxlen=720))
_history_lock = threading.Lock()
_cache = {}


def _core():
    from . import app
    return app


def tool(args, timeout=8):
    """Corre um comando e devolve o texto; '' se não existir ou falhar. Nunca levanta."""
    if not shutil.which(args[0]):
        return ''
    try:
        return system.run(args, check=False, timeout=timeout)
    except RuntimeError:
        return ''


def cached(key, ttl, fn):
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < ttl:
        return hit[1]
    value = fn()
    _cache[key] = (time.monotonic(), value)
    return value


def powershell(script, timeout=15):
    if platform.system() != 'Windows':
        return None
    out = tool(['powershell', '-NoProfile', '-NonInteractive', '-Command', script], timeout)
    try:
        return json.loads(out) if out.strip() else None
    except ValueError:
        return None


def as_list(value):
    return value if isinstance(value, list) else [] if value is None else [value]


# ---------------------------------------------------------------- temperatures
def level(current, high=None, critical=None):
    """ok | warm | hot | critical, usando os limites do próprio sensor quando existem."""
    crit = critical or CRIT_C
    warn = min(high, crit) if high else WARN_C
    return 'critical' if current >= crit else 'hot' if current >= warn else 'warm' if current >= warn - 15 else 'ok'


def parse_nvidia(text):
    gpus = []
    for line in text.strip().splitlines():
        p = [x.strip() for x in line.split(',')]
        if len(p) >= 7:
            num = lambda v: float(v) if re.fullmatch(r'-?\d+(\.\d+)?', v) else None
            gpus.append({'name': p[0], 'temperature': num(p[1]), 'fan': num(p[2]), 'power': num(p[3]), 'utilization': num(p[4]),
                         'memory_used': num(p[5]), 'memory_total': num(p[6])})
    return gpus


def parse_smart_temperature(raw):
    """Temperatura de `smartctl -j -A`: campo temperature.current ou o atributo 190/194 (ATA) / Temperature (NVMe)."""
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if isinstance(data.get('temperature', {}).get('current'), (int, float)):
        return float(data['temperature']['current'])
    for attr in data.get('ata_smart_attributes', {}).get('table', []):
        if attr.get('id') in (190, 194):
            return float(attr.get('raw', {}).get('value', 0) & 0xFF)
    return None


def _thermal_zones():
    out = []
    for zone in sorted(Path('/sys/class/thermal').glob('thermal_zone*')):
        try:
            kind = (zone / 'type').read_text().strip()
            milli = int((zone / 'temp').read_text().strip())
        except (OSError, ValueError):
            continue
        out.append({'group': 'Zonas térmicas', 'label': kind or zone.name, 'current': milli / 1000, 'high': None, 'critical': None, 'source': zone.name})
    return out


def _psutil_sensors():
    out = []
    try:
        data = psutil.sensors_temperatures()
    except (AttributeError, OSError):
        data = {}
    group = {'coretemp': 'Processador', 'k10temp': 'Processador', 'zenpower': 'Processador', 'cpu_thermal': 'Processador', 'nvme': 'Discos NVMe',
             'drivetemp': 'Discos', 'acpitz': 'Placa-mãe', 'pch_': 'Chipset', 'amdgpu': 'Gráficos', 'nouveau': 'Gráficos', 'iwlwifi': 'Wi-Fi',
             'applesmc': 'Placa (SMC Apple)'}
    for chip, entries in (data or {}).items():
        name = next((v for k, v in group.items() if chip.startswith(k)), 'Outros sensores')
        for e in entries:
            # O SMC dos Mac Intel expõe chaves que não são temperaturas reais (TC0G/TCPG a 99–103 °C, etc.): só contam as conhecidas.
            if chip == 'applesmc' and not applesmc.real(e.label):
                continue
            if e.current and system.plausible_temperature(e.current):
                out.append({'group': name, 'label': e.label or chip, 'current': float(e.current), 'high': e.high, 'critical': e.critical, 'source': chip})
    return out


def _windows_sensors():
    data = powershell("Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction SilentlyContinue | "
                      "Select-Object InstanceName,CurrentTemperature | ConvertTo-Json -Compress")
    return [{'group': 'Zonas térmicas', 'label': re.sub(r'^.*?([A-Z0-9_]+)_\d+$', r'\1', str(d.get('InstanceName', 'ACPI'))), 'current': round(d['CurrentTemperature'] / 10 - 273.15, 1),
             'high': None, 'critical': None, 'source': 'wmi'} for d in as_list(data) if d.get('CurrentTemperature')]


def _disk_temperatures():
    out = []
    if not (system.LINUX and shutil.which('smartctl')):
        return out
    for line in tool(['lsblk', '-dn', '-o', 'NAME,TYPE'], 5).splitlines():
        name, _, kind = line.partition(' ')
        if kind.strip() != 'disk' or not re.fullmatch(r'[a-z0-9]+', name):
            continue
        t = parse_smart_temperature(tool(['smartctl', '-j', '-A', f'/dev/{name}'], 10))
        if t is not None:
            out.append({'group': 'Discos', 'label': f'/dev/{name}', 'current': t, 'high': 60.0, 'critical': 70.0, 'source': 'smartctl'})
    return out


def temperatures():
    sensors = _psutil_sensors()
    if not sensors:
        sensors = _thermal_zones() if system.LINUX else _windows_sensors()
    known = {(s['group'], s['label']) for s in sensors}
    sensors += [d for d in cached('disk-temps', 120, _disk_temperatures) if (d['group'], d['label']) not in known]
    gpus = parse_nvidia(tool(['nvidia-smi', '--query-gpu=name,temperature.gpu,fan.speed,power.draw,utilization.gpu,memory.used,memory.total', '--format=csv,noheader,nounits'], 6))
    for g in gpus:
        if g['temperature'] is not None:
            sensors.append({'group': 'Gráficos', 'label': g['name'], 'current': g['temperature'], 'high': 83.0, 'critical': 95.0, 'source': 'nvidia-smi'})
    try:
        fans = [{'chip': chip, 'label': f.label or chip, 'rpm': f.current} for chip, entries in (psutil.sensors_fans() or {}).items() for f in entries]
    except (AttributeError, OSError):
        fans = []
    for s in sensors:
        s['level'] = level(s['current'], s['high'], s['critical'])
        s['current'] = round(s['current'], 1)
    sensors.sort(key=lambda s: (-s['current']))
    peak = sensors[0] if sensors else None
    battery = None
    try:
        b = psutil.sensors_battery()
        battery = {'percent': b.percent, 'plugged': b.power_plugged} if b else None
    except (AttributeError, OSError):
        pass
    return {'sensors': sensors, 'fans': fans, 'gpus': gpus, 'battery': battery, 'peak': peak, 'level': peak['level'] if peak else None,
            'available': bool(sensors), 'virtual': bool(system.host_extra().get('virtualization')) and system.host_extra().get('virtualization') not in {'Físico (bare metal)', None},
            'help': _sensor_help(bool(sensors))}


def _sensor_help(has):
    if has:
        return None
    if system.LINUX and str(system.host_extra().get('vendor') or '').startswith('Apple'):
        return 'Este Mac não está a expor sensores. Instala o lm-sensors; nos modelos com chip T2, o controlo e a leitura das ventoinhas precisam do kernel do projeto t2linux.'
    if system.LINUX:
        return 'Este sistema não expõe sensores. Num servidor físico instala o lm-sensors (sudo apt install lm-sensors && sudo sensors-detect) e o smartmontools para os discos. Máquinas virtuais não têm sensores reais: lê a temperatura no hipervisor.'
    return 'O Windows só expõe sensores térmicos com permissões de administrador e suporte do fabricante. Num servidor Linux estes dados aparecem automaticamente.'


def record_temperatures():
    """Chamado pelo ciclo de métricas: guarda a série de cada sensor (1 h a cada 5 s) para o gráfico."""
    data = temperatures()
    now = time.time()
    with _history_lock:
        if data['peak']:
            _history['__peak__'].append((now, data['peak']['current']))
        for s in data['sensors'][:12]:
            _history[f"{s['group']}|{s['label']}"].append((now, s['current']))
    return data


def temperature_history(label=None):
    with _history_lock:
        keys = [label] if label else ['__peak__']
        return {k: list(_history.get(k, [])) for k in keys}


@router.get('/temperatures')
def temperatures_api():
    data = temperatures()
    with _history_lock:
        series = {k: [v for _, v in vals] for k, vals in _history.items() if k != '__peak__'}
        times = [t for t, _ in _history.get('__peak__', [])]
        peak = [v for _, v in _history.get('__peak__', [])]
    return {**data, 'history': {'times': times, 'peak': peak, 'series': series}, 'thresholds': {'warm': WARN_C - 15, 'hot': WARN_C, 'critical': CRIT_C}}


# ---------------------------------------------------------------- hardware inventory
def parse_kv(text, sep=':'):
    return {k.strip(): v.strip() for k, _, v in (l.partition(sep) for l in text.splitlines() if sep in l)}


def parse_lsblk(raw):
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    disks = []
    for d in data.get('blockdevices', []):
        if d.get('type') != 'disk':
            continue
        mounts = []

        def walk(n):
            for m in as_list(n.get('mountpoints')) or as_list(n.get('mountpoint')):
                if m:
                    mounts.append(m)
            for c in n.get('children', []) or []:
                walk(c)
        walk(d)
        if '/' in mounts:      # o systemd (PrivateTmp) volta a montar /tmp e /var/tmp: não são volumes
            mounts = [m for m in mounts if m not in ('/tmp', '/var/tmp')]
        rota = str(d.get('rota')).lower() in {'1', 'true'}
        transport = (d.get('tran') or '').lower()
        disks.append({'name': d.get('name'), 'model': (d.get('model') or '').strip() or None, 'size': int(d['size']) if str(d.get('size', '')).isdigit() else None,
                      'kind': 'Virtual' if 'virtual' in str(d.get('model') or '').lower() else 'NVMe' if transport == 'nvme' or str(d.get('name', '')).startswith('nvme') else 'HDD' if rota else 'SSD',
                      'transport': transport or None, 'serial': d.get('serial'), 'mounts': mounts[:8], 'removable': str(d.get('rm')).lower() in {'1', 'true'}})
    return disks


def parse_dmidecode_memory(text):
    slots = []
    for block in text.split('\n\n'):
        if 'Memory Device' not in block:
            continue
        kv = {k: v for k, v in parse_kv(block).items() if v not in ('Unknown', 'Not Specified', 'None', '')}   # «Unknown» não é informação
        size = kv.get('Size', '')
        if not size or 'No Module' in size:
            slots.append({'locator': kv.get('Locator'), 'size': None})
            continue
        m = re.match(r'(\d+)\s*(MB|GB)', size)
        slots.append({'locator': kv.get('Locator'), 'size': int(m[1]) * (1024 ** 3 if m[2] == 'GB' else 1024 ** 2) if m else None, 'type': kv.get('Type'),
                      'speed': kv.get('Configured Memory Speed') or kv.get('Speed'), 'manufacturer': kv.get('Manufacturer')})
    return slots


def plain_label(value):
    """O hostnamectl acrescenta um emoji ao tipo de chassis («vm 🖴»), que nem todas as fontes desenham."""
    return re.sub(r'[^\w ().,/-]', '', value or '').strip() or None


def _linux_hardware():
    cpu = parse_kv(tool(['lscpu']))
    os_release = parse_kv(Path('/etc/os-release').read_text(errors='replace').replace('"', ''), '=') if Path('/etc/os-release').exists() else {}
    hostnamectl = parse_kv(tool(['hostnamectl']))
    dmi = lambda f: system._read(f'/sys/class/dmi/id/{f}') or None
    mem_text = tool(['dmidecode', '-t', 'memory'], 10) if os.geteuid() == 0 else ''
    gpus = [l.split(': ', 1)[-1] for l in tool(['lspci']).splitlines() if re.search(r'VGA|3D|Display', l)]
    pci = [l.split(' ', 1)[1] if ' ' in l else l for l in tool(['lspci']).splitlines()][:60]
    return {
        'system': {'vendor': dmi('sys_vendor'), 'product': dmi('product_name'), 'version': dmi('product_version'), 'chassis': plain_label(hostnamectl.get('Chassis')),
                   'bios': {'vendor': dmi('bios_vendor'), 'version': dmi('bios_version'), 'date': dmi('bios_date')}, 'board': dmi('board_name'),
                   'virtualization': system.host_extra().get('virtualization'), 'machine_id': system._read('/etc/machine-id')[:8] or None},
        'os': {'name': os_release.get('PRETTY_NAME') or platform.platform(), 'id': os_release.get('ID'), 'kernel': platform.release(), 'arch': platform.machine(),
               'hostname': platform.node(), 'init': 'systemd' if system.capabilities()['systemd'] else None, 'timezone': system.host_extra().get('timezone'),
               'locale': os.environ.get('LANG') or parse_kv(tool(['localectl', 'status'])).get('System Locale')},
        'cpu': {'model': cpu.get('Model name') or system._cpu_model(), 'vendor': cpu.get('Vendor ID'), 'architecture': cpu.get('Architecture'), 'sockets': cpu.get('Socket(s)'),
                'cores_per_socket': cpu.get('Core(s) per socket'), 'threads_per_core': cpu.get('Thread(s) per core'), 'mhz_max': cpu.get('CPU max MHz'),
                'cache_l2': cpu.get('L2 cache'), 'cache_l3': cpu.get('L3 cache'), 'virtualization': cpu.get('Virtualization') or cpu.get('Hypervisor vendor'),
                'flags': [f for f in cpu.get('Flags', '').split() if f in {'aes', 'avx', 'avx2', 'avx512f', 'sse4_2', 'vmx', 'svm', 'rdrand', 'sha_ni'}]},
        'memory': {'slots': parse_dmidecode_memory(mem_text), 'ecc': bool(re.search(r'Error Correction Type:\s*(?!None|Unknown)\w', mem_text)), 'needs_root': not mem_text},
        'disks': parse_lsblk(tool(['lsblk', '-J', '-b', '-o', 'NAME,TYPE,SIZE,MODEL,SERIAL,ROTA,RM,TRAN,MOUNTPOINTS'])),
        'gpus': gpus, 'pci': pci,
    }


def _windows_hardware():
    raw = powershell("[pscustomobject]@{"
                     "cs=(Get-CimInstance Win32_ComputerSystem | Select Manufacturer,Model,TotalPhysicalMemory,HypervisorPresent);"
                     "bios=(Get-CimInstance Win32_BIOS | Select Manufacturer,SMBIOSBIOSVersion);"
                     "cpu=(Get-CimInstance Win32_Processor | Select -First 1 Name,Manufacturer,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed,L2CacheSize,L3CacheSize);"
                     "os=(Get-CimInstance Win32_OperatingSystem | Select Caption,Version,OSArchitecture);"
                     "mem=@(Get-CimInstance Win32_PhysicalMemory | Select BankLabel,Capacity,Speed,Manufacturer);"
                     "disks=@(Get-CimInstance Win32_DiskDrive | Select Model,Size,MediaType,InterfaceType,SerialNumber);"
                     "gpu=@(Get-CimInstance Win32_VideoController | Select Name)} | ConvertTo-Json -Compress -Depth 4", timeout=40) or {}
    cs, bios, cpu, osr = (raw.get(k) or {} for k in ('cs', 'bios', 'cpu', 'os'))
    mem, disks, gpu = as_list(raw.get('mem')), as_list(raw.get('disks')), as_list(raw.get('gpu'))
    return {
        'system': {'vendor': cs.get('Manufacturer'), 'product': cs.get('Model'), 'version': None, 'chassis': None, 'board': None, 'machine_id': None,
                   'bios': {'vendor': bios.get('Manufacturer'), 'version': bios.get('SMBIOSBIOSVersion'), 'date': None}, 'virtualization': 'Hyper-V ativo' if cs.get('HypervisorPresent') else None},
        'os': {'name': osr.get('Caption') or platform.platform(), 'id': 'windows', 'kernel': osr.get('Version') or platform.version(), 'arch': osr.get('OSArchitecture') or platform.machine(),
               'hostname': platform.node(), 'init': None, 'timezone': time.tzname[0], 'locale': None},
        'cpu': {'model': cpu.get('Name') or system._cpu_model(), 'vendor': cpu.get('Manufacturer'), 'architecture': platform.machine(), 'sockets': '1', 'cores_per_socket': str(cpu.get('NumberOfCores') or ''),
                'threads_per_core': '', 'mhz_max': str(cpu.get('MaxClockSpeed') or ''), 'cache_l2': f"{cpu.get('L2CacheSize')} KB" if cpu.get('L2CacheSize') else None,
                'cache_l3': f"{cpu.get('L3CacheSize')} KB" if cpu.get('L3CacheSize') else None, 'virtualization': None, 'flags': []},
        'memory': {'slots': [{'locator': m.get('BankLabel'), 'size': m.get('Capacity'), 'type': None, 'speed': f"{m.get('Speed')} MT/s" if m.get('Speed') else None, 'manufacturer': m.get('Manufacturer')} for m in mem], 'ecc': False, 'needs_root': False},
        'disks': [{'name': d.get('Model'), 'model': d.get('Model'), 'size': d.get('Size'), 'kind': 'SSD' if 'SSD' in str(d.get('MediaType', '')) or 'NVMe' in str(d.get('Model', '')) else 'HDD' if 'Fixed' in str(d.get('MediaType', '')) else None,
                   'transport': d.get('InterfaceType'), 'serial': (d.get('SerialNumber') or '').strip() or None, 'mounts': [], 'removable': False} for d in disks],
        'gpus': [g.get('Name') for g in gpu if g.get('Name')], 'pci': [],
    }


def hardware():
    data = _linux_hardware() if system.LINUX else _windows_hardware()
    data['logins'] = _logins()
    data['uptime'] = time.time() - psutil.boot_time()
    data['collected'] = time.time()
    data['readiness'] = compat.report(compat.collect(data, temperatures()))
    return data


def _logins():
    if not system.LINUX:
        return {'recent': [], 'failed': [], 'sessions': [{'name': u.name, 'terminal': u.terminal, 'host': u.host, 'started': u.started} for u in psutil.users()]}
    recent = [l for l in tool(['last', '-n', '8', '-w', '-F']).splitlines() if l.strip() and not l.startswith(('wtmp', 'reboot'))][:8]
    failed = [l for l in tool(['lastb', '-n', '8', '-w', '-F']).splitlines() if l.strip() and not l.startswith('btmp')][:8] if os.geteuid() == 0 else []
    return {'recent': recent, 'failed': failed, 'sessions': [{'name': u.name, 'terminal': u.terminal, 'host': u.host, 'started': u.started} for u in psutil.users()]}


@router.get('/hardware')
def hardware_api(force: bool = False):
    if force:
        _cache.pop('hardware', None)
    return cached('hardware', 90, hardware)


# ---------------------------------------------------------------- tuning
SYSCTL_FILE = Path(os.environ.get('XDC_SYSCTL_FILE', '/etc/sysctl.d/99-xdc-tuning.conf'))
JOURNALD_FILE = Path('/etc/systemd/journald.conf.d/99-xdc.conf')
SYSCTLS = [
    # id, chave, recomendado, grupo, título, explicação, comparação (>=, ==)
    ('swappiness', 'vm.swappiness', '10', 'Memória', 'Reduzir o uso de swap', 'Mantém os dados quentes em RAM e só usa swap quando necessário. Ideal para servidores com bases de dados.', '=='),
    ('somaxconn', 'net.core.somaxconn', '4096', 'Rede', 'Fila de ligações pendentes maior', 'Evita recusar ligações em picos de tráfego (Nginx, Node, Redis).', '>='),
    ('syn-backlog', 'net.ipv4.tcp_max_syn_backlog', '4096', 'Rede', 'Fila de SYN maior', 'Aguenta rajadas de novas ligações TCP sem perder pedidos.', '>='),
    ('file-max', 'fs.file-max', '2097152', 'Sistema', 'Mais ficheiros abertos em simultâneo', 'Servidores com muitos sites, sockets e bases de dados precisam de um limite alto.', '>='),
    ('inotify', 'fs.inotify.max_user_watches', '524288', 'Sistema', 'Mais observadores de ficheiros', 'Necessário para builds Node, hot reload e ferramentas de monitorização em pastas grandes.', '>='),
    ('syncookies', 'net.ipv4.tcp_syncookies', '1', 'Segurança', 'Proteção contra SYN flood', 'Mantém o servidor a responder durante ataques de saturação de ligações.', '=='),
    ('rp-filter', 'net.ipv4.conf.all.rp_filter', '1', 'Segurança', 'Filtro de endereços falsificados', 'Descarta pacotes cuja origem não faz sentido para a interface.', '=='),
    ('redirects', 'net.ipv4.conf.all.accept_redirects', '0', 'Segurança', 'Ignorar redirecionamentos ICMP', 'Impede que um vizinho malicioso altere as rotas do servidor.', '=='),
    ('icmp-broadcast', 'net.ipv4.icmp_echo_ignore_broadcasts', '1', 'Segurança', 'Ignorar pings de broadcast', 'Evita amplificação de ataques Smurf.', '=='),
    ('send-redirects', 'net.ipv4.conf.all.send_redirects', '0', 'Segurança', 'Não enviar redirecionamentos ICMP', 'Um servidor não é um router: impede que seja usado para desviar tráfego.', '=='),
    ('source-route', 'net.ipv4.conf.all.accept_source_route', '0', 'Segurança', 'Recusar pacotes com rota de origem', 'Impede que um atacante dite o caminho dos pacotes para contornar a firewall.', '=='),
    ('log-martians', 'net.ipv4.conf.all.log_martians', '1', 'Segurança', 'Registar pacotes impossíveis', 'Regista tráfego com origens falsificadas, útil para detetar ataques.', '=='),
    ('rfc1337', 'net.ipv4.tcp_rfc1337', '1', 'Segurança', 'Proteção contra TIME-WAIT assassination', 'Ignora RST em ligações a fechar, evitando que sejam terminadas por pacotes forjados.', '=='),
    ('kptr', 'kernel.kptr_restrict', '2', 'Segurança', 'Esconder endereços do kernel', 'Dificulta a exploração de falhas locais do kernel.', '>='),
    ('dmesg', 'kernel.dmesg_restrict', '1', 'Segurança', 'Restringir o dmesg ao administrador', 'Utilizadores normais deixam de ler mensagens do kernel.', '=='),
    ('symlinks', 'fs.protected_symlinks', '1', 'Segurança', 'Proteger ligações simbólicas', 'Bloqueia ataques de corrida em pastas como /tmp.', '=='),
    ('hardlinks', 'fs.protected_hardlinks', '1', 'Segurança', 'Proteger hard links', 'Impede criar hard links para ficheiros de outros utilizadores.', '=='),
    ('netdev-backlog', 'net.core.netdev_max_backlog', '16384', 'Rede', 'Fila da placa de rede maior', 'Evita perder pacotes quando a placa recebe mais do que o processador consegue ler.', '>='),
    ('tcp-fastopen', 'net.ipv4.tcp_fastopen', '3', 'Rede', 'TCP Fast Open', 'Poupa uma ida e volta em ligações repetidas (cliente e servidor).', '>='),
    ('keepalive', 'net.ipv4.tcp_keepalive_time', '600', 'Rede', 'Detetar ligações mortas mais cedo', 'Liberta ligações de clientes que desapareceram em 10 minutos em vez de 2 horas.', '<='),
    ('vfs-cache', 'vm.vfs_cache_pressure', '50', 'Memória', 'Manter a cache de ficheiros', 'Mantém nomes e pastas em memória, acelerando sites com muitos ficheiros.', '<='),
    ('dirty-ratio', 'vm.dirty_ratio', '15', 'Memória', 'Escritas em disco mais frequentes', 'Evita pausas longas quando muita memória suja é gravada de uma vez.', '<='),
    ('max-map', 'vm.max_map_count', '262144', 'Sistema', 'Mais mapeamentos de memória', 'Exigido por Elasticsearch, bases de dados e algumas aplicações Java/Node.', '>='),
]

# Intervalo permitido para valores personalizados (o painel valida no servidor) e perfis de utilização.
RANGES = {'swappiness': (0, 100, ''), 'somaxconn': (128, 65535, ''), 'syn-backlog': (128, 65535, ''), 'file-max': (65536, 10000000, ''), 'inotify': (8192, 4194304, ''),
          'netdev-backlog': (1000, 262144, ''), 'keepalive': (60, 7200, 's'), 'vfs-cache': (10, 200, ''), 'dirty-ratio': (5, 40, '%'), 'max-map': (65530, 4194304, ''), 'swapfile': (256, 16384, 'MB')}
PROFILES = {
    'equilibrado': ('Equilibrado', 'Ajustes seguros para qualquer servidor.', 'scale', ['swappiness', 'somaxconn', 'syn-backlog', 'file-max', 'inotify', 'syncookies', 'rp-filter', 'bbr', 'swapfile', 'nosleep', 'ntp', 'journald', 'fstrim']),
    'web': ('Sites e APIs', 'Muitas ligações curtas: Nginx, Node, PHP.', 'globe', ['somaxconn', 'syn-backlog', 'netdev-backlog', 'tcp-fastopen', 'keepalive', 'file-max', 'inotify', 'bbr', 'vfs-cache', 'swappiness', 'swapfile', 'nosleep', 'ntp', 'journald']),
    'database': ('Bases de dados', 'Memória estável, escritas suaves e mais mapeamentos.', 'database', ['swappiness', 'dirty-ratio', 'vfs-cache', 'max-map', 'file-max', 'somaxconn', 'swapfile', 'nosleep', 'ntp', 'journald', 'fstrim']),
    'seguro': ('Segurança máxima', 'Todas as proteções de rede e do sistema.', 'shield-check', ['syncookies', 'rp-filter', 'redirects', 'icmp-broadcast', 'send-redirects', 'source-route', 'log-martians', 'rfc1337', 'kptr', 'dmesg', 'symlinks', 'hardlinks', 'unattended', 'ntp', 'journald']),
}


def _sysctl_read(key):
    return system._read('/proc/sys/' + key.replace('.', '/')) if system.LINUX else ''


def _cmp(current, recommended, op):
    try:
        return int(current) >= int(recommended) if op == '>=' else int(current) <= int(recommended) if op == '<=' else int(current) == int(recommended)
    except ValueError:
        return False


def build_plan(read=_sysctl_read, facts=None):
    """Lista de verificações com valor atual e recomendado. `facts` permite testar sem Linux."""
    f = facts or {}
    plan = []
    pinned = f.get('ufw_sysctl') or {}
    for cid, key, rec, group, title, detail, op in SYSCTLS:
        cur = read(key)
        if cur != '' and key in pinned and not _cmp(pinned[key], rec, op) and not _cmp(cur, rec, op):
            # a firewall UFW repõe este valor sempre que arranca (/etc/ufw/sysctl.conf): o painel não o consegue manter, por isso não o propõe
            plan.append({'id': cid, 'group': group, 'title': title, 'detail': detail + ' Este valor é fixado pela firewall UFW em /etc/ufw/sysctl.conf.', 'key': key, 'current': cur,
                         'recommended': rec, 'status': 'na', 'op': 'sysctl', 'impact': 'baixo'})
            continue
        if cur == '':
            plan.append({'id': cid, 'group': group, 'title': title, 'detail': detail, 'key': key, 'current': None, 'recommended': rec, 'status': 'na', 'op': 'sysctl', 'impact': 'baixo'})
            continue
        plan.append({'id': cid, 'group': group, 'title': title, 'detail': detail, 'key': key, 'current': cur, 'recommended': rec, 'op': 'sysctl', 'impact': 'baixo', 'cmp': op,
                     'status': 'ok' if _cmp(cur, rec, op) else 'todo'})
    congestion = read('net.ipv4.tcp_congestion_control')
    available = read('net.ipv4.tcp_available_congestion_control').split()
    if congestion:
        plan.append({'id': 'bbr', 'group': 'Rede', 'title': 'Controlo de congestão BBR', 'detail': 'Melhor débito e menor latência em ligações longas ou com perdas. Requer o módulo tcp_bbr.', 'key': 'net.ipv4.tcp_congestion_control',
                     'current': congestion, 'recommended': 'bbr', 'op': 'sysctl', 'impact': 'baixo', 'status': 'ok' if congestion == 'bbr' else 'todo' if ('bbr' in available or f.get('bbr_loadable')) else 'na'})
    ram, swap = f.get('ram', 0), f.get('swap', 0)
    plan.append({'id': 'swapfile', 'group': 'Memória', 'title': 'Criar uma área de swap', 'detail': 'Sem swap, um pico de memória termina processos à força. Cria /swapfile com permissões 600 e regista-o no fstab.',
                 'key': None, 'current': 'sem swap' if not swap else f'{swap // 1048576} MB', 'recommended': f'{min(2048, max(512, ram // 2 // 1048576))} MB', 'op': 'swapfile', 'impact': 'médio',
                 'status': 'ok' if swap else 'todo' if f.get('linux', True) else 'na'})
    plan.append({'id': 'ntp', 'group': 'Sistema', 'title': 'Sincronização de relógio (NTP)', 'detail': 'Certificados TLS, logs e tokens dependem de um relógio certo.', 'key': None,
                 'current': {True: 'sincronizado', False: 'desligado', None: 'desconhecido'}[f.get('ntp')], 'recommended': 'sincronizado', 'op': 'ntp', 'impact': 'baixo',
                 'status': 'ok' if f.get('ntp') else 'todo' if f.get('ntp') is False else 'na'})
    plan.append({'id': 'journald', 'group': 'Sistema', 'title': 'Limitar o tamanho dos logs do systemd', 'detail': 'Impede que o journal encha o disco. Define 500 MB no máximo e 1 mês de retenção.', 'key': None,
                 'current': 'limitado' if f.get('journald_limited') else 'sem limite', 'recommended': '500 MB', 'op': 'journald', 'impact': 'baixo',
                 'status': 'ok' if f.get('journald_limited') else 'todo' if f.get('systemd') else 'na'})
    plan.append({'id': 'fstrim', 'group': 'Discos', 'title': 'TRIM periódico para SSD', 'detail': 'Mantém o desempenho e a vida útil de SSD e NVMe. Ativa o fstrim.timer do systemd.', 'key': None,
                 'current': 'ativo' if f.get('fstrim') else 'inativo', 'recommended': 'ativo', 'op': 'fstrim', 'impact': 'baixo',
                 'status': 'ok' if f.get('fstrim') else 'todo' if f.get('ssd') and f.get('systemd') else 'na'})
    plan.append({'id': 'unattended', 'group': 'Segurança', 'title': 'Atualizações de segurança automáticas', 'detail': 'Instala sozinho as correções de segurança (Debian e Ubuntu). Não reinicia o servidor.', 'key': None,
                 'current': 'ativas' if f.get('unattended') else 'desligadas', 'recommended': 'ativas', 'op': 'unattended', 'impact': 'médio',
                 'status': 'ok' if f.get('unattended') else 'todo' if f.get('apt') else 'na'})
    plan.append({'id': 'nosleep', 'group': 'Sistema', 'title': 'Impedir que o servidor suspenda', 'detail': 'Bloqueia a suspensão e a hibernação, para o servidor não adormecer sozinho. Para desfazer: sudo systemctl unmask sleep.target suspend.target hibernate.target hybrid-sleep.target', 'key': None,
                 'current': 'bloqueada' if f.get('sleep_masked') else 'permitida', 'recommended': 'bloqueada', 'op': 'nosleep', 'impact': 'baixo',
                 'status': 'ok' if f.get('sleep_masked') else 'todo' if f.get('systemd') else 'na'})
    for cid, title, key, bad, hint in [('ssh-root', 'SSH: login direto como root', 'permitrootlogin', {'yes'}, 'Define PermitRootLogin no (ou prohibit-password) depois de teres outro utilizador com sudo.'),
                                       ('ssh-password', 'SSH: login por palavra-passe', 'passwordauthentication', {'yes'}, 'Usa chaves SSH e define PasswordAuthentication no. Faz isto manualmente para não perderes o acesso.')]:
        value = (f.get('sshd') or {}).get(key)
        plan.append({'id': cid, 'group': 'Segurança', 'title': title, 'detail': hint, 'key': None, 'current': value or 'predefinido', 'recommended': 'no', 'op': 'manual', 'impact': 'alto',
                     'status': 'info' if value in bad or value is None else 'ok'})
    for p in plan:
        if p['id'] in RANGES:
            low, high, unit = RANGES[p['id']]
            p['range'] = {'min': low, 'max': high, 'unit': unit}
        p['profiles'] = [k for k, v in PROFILES.items() if p['id'] in v[3]]
        p['managed'] = False
    return plan


def _has_battery():
    try:
        return psutil.sensors_battery() is not None
    except (AttributeError, OSError):
        return False


def ufw_sysctl():
    """Valores de kernel que a UFW aplica ao arrancar (depois dos de /etc/sysctl.d), quando está ativa."""
    out = {}
    if 'IPT_SYSCTL=/etc/ufw/sysctl.conf' not in system._read('/etc/default/ufw').replace('"', '') or 'ENABLED=yes' not in system._read('/etc/ufw/ufw.conf'):
        return out
    for line in system._read('/etc/ufw/sysctl.conf').splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            key, _, value = line.partition('=')
            out[key.strip().replace('/', '.')] = value.strip()
    return out


def collect_facts():
    ram = psutil.virtual_memory().total
    swap = psutil.swap_memory().total
    extra = system.host_extra()
    systemd = system.capabilities()['systemd']
    sshd = {}
    for l in system._read('/etc/ssh/sshd_config').splitlines():
        m = re.match(r'\s*(PermitRootLogin|PasswordAuthentication)\s+(\S+)', l, re.I)
        if m:
            sshd[m[1].lower()] = m[2].lower()
    ssd = any(d['kind'] in {'SSD', 'NVMe'} for d in cached('hardware', 90, hardware).get('disks', [])) if system.LINUX else False
    return {'linux': system.LINUX, 'ram': ram, 'swap': swap, 'ntp': extra.get('ntp_synced'), 'systemd': systemd, 'ssd': ssd, 'apt': bool(shutil.which('apt-get')),
            'journald_limited': JOURNALD_FILE.exists() or 'SystemMaxUse' in system._read('/etc/systemd/journald.conf'),
            'fstrim': systemd and tool(['systemctl', 'is-enabled', 'fstrim.timer'], 4).strip() == 'enabled',
            'unattended': Path('/etc/apt/apt.conf.d/20auto-upgrades').exists() and 'Unattended-Upgrade "1"' in system._read('/etc/apt/apt.conf.d/20auto-upgrades'),
            'sshd': sshd, 'ufw_sysctl': ufw_sysctl() if system.LINUX else {}, 'bbr_loadable': bool(system.LINUX and Path('/lib/modules').exists()),
            'sleep_masked': bool(systemd and compat.sleep_masked()), 'battery': _has_battery()}


def render_sysctl(values):
    lines = ['# Managed by XDC Control. Remove este ficheiro (ou usa Reverter no painel) para voltar aos valores do sistema.']
    lines += [f'{k} = {v}' for k, v in sorted(values.items())]
    if values.get('net.ipv4.tcp_congestion_control') == 'bbr':
        lines.append('net.core.default_qdisc = fq')
    return '\n'.join(lines) + '\n'


def read_managed():
    out = {}
    if SYSCTL_FILE.exists():
        for l in SYSCTL_FILE.read_text(errors='replace').splitlines():
            if '=' in l and not l.startswith('#'):
                k, _, v = l.partition('=')
                out[k.strip()] = v.strip()
    return out


@router.get('/tuning')
def tuning_get():
    system_ok = system.LINUX
    plan = build_plan(facts=collect_facts()) if system_ok else build_plan(read=lambda k: '', facts={'linux': False})
    managed = read_managed()
    for p in plan:
        p['managed'] = bool(p.get('key') and p['key'] in managed)
    usable = [p for p in plan if p['status'] in {'ok', 'todo'}]
    score = round(100 * sum(p['status'] == 'ok' for p in usable) / len(usable)) if usable else None
    summary = {}
    if system_ok:
        try:
            du = shutil.disk_usage('/')
            summary = {'ram': psutil.virtual_memory().total, 'swap': psutil.swap_memory().total, 'cores': psutil.cpu_count() or 1, 'kernel': platform.release(), 'disk_free': du.free,
                       'load': round(os.getloadavg()[0], 2) if hasattr(os, 'getloadavg') else None}
        except OSError:
            pass
    return {'supported': system_ok, 'privileged': system.capabilities()['privileged'], 'plan': plan, 'managed': managed, 'file': str(SYSCTL_FILE), 'score': score, 'summary': summary,
            'profiles': [{'id': k, 'title': v[0], 'detail': v[1], 'icon': v[2], 'ids': v[3]} for k, v in PROFILES.items()],
            'pending': sum(1 for p in plan if p['status'] == 'todo')}


class ApplyIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=40)
    values: dict[str, str] = Field(default_factory=dict, max_length=40)


class RevertIn(BaseModel):
    ids: list[str] = Field(default_factory=list, max_length=40)


def clean_values(values, plan):
    """Valida os valores personalizados: só números dentro do intervalo permitido de cada ajuste."""
    out = {}
    by_id = {p['id']: p for p in plan}
    for cid, raw in (values or {}).items():
        if cid not in by_id or cid not in RANGES:
            raise HTTPException(400, f'O ajuste «{cid}» não aceita valores personalizados.')
        low, high, unit = RANGES[cid]
        try:
            number = int(str(raw).strip())
        except ValueError:
            raise HTTPException(400, f'«{by_id[cid]["title"]}»: indica um número inteiro.')
        if not low <= number <= high:
            raise HTTPException(400, f'«{by_id[cid]["title"]}»: o valor tem de estar entre {low} e {high}{" " + unit if unit else ""}.')
        out[cid] = str(number)
    return out


def apply_ids(ids, plan, log, values=None):
    values = values or {}
    by_id = {p['id']: p for p in plan}
    managed = read_managed()
    previous = store.setting('tuning:previous', {}) or {}
    sysctl_changes = {}
    for cid in ids:
        p = by_id.get(cid)
        if not p or p['status'] not in {'todo'}:
            continue
        if p['op'] == 'sysctl':
            previous.setdefault(p['key'], p['current'])
            sysctl_changes[p['key']] = values.get(cid, p['recommended'])
    if sysctl_changes:
        managed.update(sysctl_changes)
        SYSCTL_FILE.parent.mkdir(parents=True, exist_ok=True)
        if 'net.ipv4.tcp_congestion_control' in sysctl_changes and sysctl_changes['net.ipv4.tcp_congestion_control'] == 'bbr':
            tool(['modprobe', 'tcp_bbr'], 10)
        SYSCTL_FILE.write_text(render_sysctl(managed))
        log(system.run(['sysctl', '-p', str(SYSCTL_FILE)]))
        store.set_setting('tuning:previous', previous)
    for cid in ids:
        p = by_id.get(cid)
        if not p or p['status'] != 'todo':
            continue
        if p['op'] == 'swapfile':
            size = int(values['swapfile']) if values.get('swapfile') else min(2048, max(512, psutil.virtual_memory().total // 2 // 1048576))
            if shutil.disk_usage('/').free < (size + 1024) * 1048576:
                raise RuntimeError(f'Sem espaço para uma swap de {size} MB: o disco precisa de pelo menos {size + 1024} MB livres.')
            if Path('/swapfile').exists():
                raise RuntimeError('/swapfile já existe; remove-o ou ativa-o manualmente.')
            system.run(['fallocate', '-l', f'{size}M', '/swapfile'], timeout=120)
            os.chmod('/swapfile', 0o600)
            system.run(['mkswap', '/swapfile'])
            system.run(['swapon', '/swapfile'])
            fstab = Path('/etc/fstab')
            if '/swapfile' not in fstab.read_text(errors='replace'):
                with fstab.open('a') as f:
                    f.write('\n/swapfile none swap sw 0 0\n')
            log(f'Swap de {size} MB criada e ativa.')
        elif p['op'] == 'ntp':
            log(system.run(['timedatectl', 'set-ntp', 'true']) or 'NTP ativado.')
        elif p['op'] == 'journald':
            JOURNALD_FILE.parent.mkdir(parents=True, exist_ok=True)
            JOURNALD_FILE.write_text('# Managed by XDC Control\n[Journal]\nSystemMaxUse=500M\nMaxRetentionSec=1month\n')
            log(system.run(['systemctl', 'restart', 'systemd-journald']) or 'Journal limitado a 500 MB.')
        elif p['op'] == 'fstrim':
            log(system.run(['systemctl', 'enable', '--now', 'fstrim.timer']) or 'TRIM periódico ativo.')
        elif p['op'] == 'nosleep':
            system.run(['systemctl', 'mask', *compat.SLEEP_TARGETS])
            _cache.pop('hardware', None)
            log('Suspensão e hibernação bloqueadas.')
        elif p['op'] == 'unattended':
            log(system.install('unattended-upgrades'))
            Path('/etc/apt/apt.conf.d/20auto-upgrades').write_text('APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n')
            log('Atualizações de segurança automáticas ativas.')


@router.post('/tuning/apply')
def tuning_apply(data: ApplyIn):
    system.require_linux()
    plan = build_plan(facts=collect_facts())
    valid = {p['id'] for p in plan if p['status'] == 'todo' and p['op'] != 'manual'}
    chosen = [i for i in data.ids if i in valid]
    if not chosen:
        raise HTTPException(400, 'Nada para aplicar: os ajustes escolhidos já estão ativos ou não se aplicam.')
    values = {k: v for k, v in clean_values(data.values, plan).items() if k in chosen}
    store.audit('tuning.apply', ', '.join(f'{i}={values[i]}' if i in values else i for i in chosen))
    return _core().enqueue('tuning.apply', lambda log: apply_ids(chosen, plan, log, values))


@router.post('/tuning/revert')
def tuning_revert(data: RevertIn | None = None):
    system.require_linux()
    previous = store.setting('tuning:previous', {}) or {}
    if data and data.ids:
        keys = {p['key']: p for p in build_plan(facts=collect_facts()) if p['id'] in data.ids and p.get('key')}
        managed = read_managed()
        chosen = [k for k in keys if k in managed]
        if not chosen:
            raise HTTPException(400, 'Estes ajustes não foram aplicados pelo painel, por isso não há nada para reverter.')

        def partial(log):
            for key in chosen:
                old = previous.pop(key, None)
                managed.pop(key, None)
                if old not in {None, ''}:
                    system.run(['sysctl', '-w', f'{key}={old}'], check=False)
                log(f'{key} → {old if old not in {None, ""} else "valor do sistema (aplica-se no próximo arranque)"}')
            if managed:
                SYSCTL_FILE.write_text(render_sysctl(managed))
            else:
                SYSCTL_FILE.unlink(missing_ok=True)
            store.set_setting('tuning:previous', previous)
        store.audit('tuning.revert', ', '.join(data.ids))
        return _core().enqueue('tuning.revert', partial)

    def perform(log):
        SYSCTL_FILE.unlink(missing_ok=True)
        for key, value in previous.items():
            if value is not None:
                system.run(['sysctl', '-w', f'{key}={value}'], check=False)
        store.set_setting('tuning:previous', {})
        log('Ajustes revertidos para os valores anteriores.')
    store.audit('tuning.revert')
    return _core().enqueue('tuning.revert', perform)


# ---------------------------------------------------------------- CLI usada pelo instalador
SAFE_OPS = {'sysctl', 'journald', 'ntp', 'fstrim', 'swapfile', 'nosleep'}


def apply_safe(log=print):
    """Aplica só os ajustes de baixo risco: sysctl, limite do journal, NTP, TRIM e swap (se houver espaço). Idempotente."""
    store.init()
    facts = collect_facts()
    plan = build_plan(facts=facts)
    free = shutil.disk_usage('/').free
    ids = [p['id'] for p in plan if p['status'] == 'todo' and p['op'] in SAFE_OPS and not (p['op'] == 'swapfile' and free < 6 * 1024 ** 3)
           and not (p['op'] == 'nosleep' and facts['battery'])]   # num portátil a suspensão é uma escolha da pessoa
    if not ids:
        log('Nenhum ajuste pendente: o sistema já está otimizado.')
        return []
    apply_ids(ids, plan, log)
    store.audit('tuning.install', ', '.join(ids))
    return ids


if __name__ == '__main__':
    import sys
    if '--apply-safe' in sys.argv and system.LINUX and os.geteuid() == 0:
        done = apply_safe(lambda m: print('  ' + str(m).strip().splitlines()[0] if str(m).strip() else ''))
        print(f'  {len(done)} ajuste(s) aplicado(s): {", ".join(done) or "nenhum"}')
    else:
        print('Uso: python -m server.hardware --apply-safe (como root, em Linux)')
