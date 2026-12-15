# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:4b482f1d8a00e735 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Sensores do SMC da Apple (Mac mini, MacBook…), partilhados pelo painel (`hardware.py`) e pelo ecrã do monitor (`screen.py`).

Sem dependências: o ecrã do monitor corre sozinho e não pode importar o resto do painel.

O driver `applesmc` expõe todas as chaves T* do SMC e muitas não são temperaturas reais: TC0G e TCPG ficam presas a 99–103 °C e TC0J, TCTD,
TCXr, TH0F, TH1F, TH0O, TH1O e TMBS dão valores sem sentido; TC0c repete TC0C. Por isso só as chaves conhecidas contam (lista branca),
tanto para o pico de temperatura como para o ecrã."""

NAMES = {'TA0P': 'Ar de entrada', 'TA1P': 'Ar interior', 'TC0D': 'CPU (díodo)', 'TC0P': 'CPU (proximidade)', 'TCXC': 'CPU (PECI)',
         'TCSC': 'CPU (agente de sistema)', 'TCGC': 'Gráfica integrada', 'TM0P': 'Memória (proximidade)', 'TM0S': 'Memória (módulo)',
         'TP0P': 'Chipset (proximidade)', 'TPCD': 'Chipset (díodo)', 'TI0P': 'Thunderbolt 1', 'TI1P': 'Thunderbolt 2',
         'TW0P': 'Wi-Fi', 'Tp0C': 'Fonte de alimentação', 'Ts0S': 'Memória (superfície)', 'TH0P': 'Disco (proximidade)', 'TB0T': 'Bateria'}

# As chaves que se sabe darem leituras falsas (documentação; a lista branca é que decide).
BOGUS = frozenset({'TC0G', 'TCPG', 'TC0J', 'TCTD', 'TCXr', 'TH0F', 'TH1F', 'TH0O', 'TH1O', 'TMBS'})


def real(label):
    """A chave do `applesmc` é uma temperatura real? Chaves desconhecidas, falsas e duplicadas em minúsculas ficam de fora."""
    return (label or '') in NAMES
