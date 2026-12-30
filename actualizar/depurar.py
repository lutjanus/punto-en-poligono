"""Correcciones que se aplican a cada registro antes de entrar al mapa.

Fila: [titulo, autores, anio, revista o repositorio, DOI o enlace, sitios en el titulo,
       sitios solo en el resumen, temas, tipo, regiones, director o contribuciones, ambito (1 naturaleza, 0 otros)]
"""
import re

import cosecha_tesis as c

N = c.N
NOMBRES = [p[0] for p in c.P]
TUX = NOMBRES.index('Tuxpan')
MAN = next(i for i, n in enumerate(NOMBRES) if n.startswith('Manzanillo'))
ENC = next(i for i, n in enumerate(NOMBRES) if 'Encrucijada' in n)
CHIAPAS = re.compile(r'chiapa|soconusco|reserva|biosfera|biosphere|manglar|mangrove|humedal|wetland|carretas|pereyra')
INF = next(i for i, n in enumerate(NOMBRES) if 'Infiernillo' in n)
AJENAS = re.compile(r'''cancer de mama|frail elderly|sincronizacion de sistemas mec|computo colaborativo|fermentacion en sustrato|solar de secado|proceso cervecero|material compuesto|moquillo|analisis semantico|qos entre|subestaciones electricas|sistema de orientacion local|nanoparticulas de plata argovit|control optimo de una pesq''')


def clave(r):
    return re.sub(r'\W', '', N(r[0]))[:90]


def homonimos(r):
    """Tuxpan tambien existe en Jalisco, Nayarit y Michoacan; Manzanillo, en la ciencia de las plantas;
    y 'en la encrucijada' es una frase comun."""
    t = N(r[0])
    for s in (r[5], r[6]):
        if ENC in s and 'encrucijada' in t and (not CHIAPAS.search(t) or re.search(r'en la encrucijada d', t)):
            s.remove(ENC)
    if TUX in r[5] and re.search(r'jalisco|\bjal\b|nayarit|michoac|ixcuintla|wixa', t):
        r[5].remove(TUX)
    if 'rosa morada' in t and MAN in r[5]:
        r[5].remove(MAN)


def depurar(r):
    """Corrige una fila de repositorio. Devuelve (fila, None) o (None, motivo del descarte)."""
    r = r + [''] * (11 - len(r))
    r = r[:11]
    r[3] = r[3].replace('IPN2', 'IPN')
    rep = r[3].split()[-1]
    r[10] = c.personas(r[10].split(';')) if r[10] else ''
    r[4] = r[4].replace('http://', 'https://')
    if rep == 'UABC' and r[8] == 'Otro':
        r[8] = 'Tesis probable'
    nt = N(r[0])
    if AJENAS.search(nt):
        return None, 'ajeno al tema'
    s1 = set(r[5]) | {i for i, p in enumerate(c.P) if p[1].search(nt)}
    if 'presa' in nt:
        s1.discard(INF)
    if rep == 'UDEG':
        if r[2] == 1969:
            r[2] = None
        if 'veracruz' not in nt:
            s1.discard(TUX)
        r[6] = [i for i in r[6] if i != TUX]
    r[5] = sorted(s1)
    homonimos(r)
    r[6] = [i for i in r[6] if i not in s1]
    r[9] = sorted(set(r[9]) | set(c.regiones(nt, r[5])))
    r[7] = [i for i, x in enumerate(c.TEMAS) if x[1].search(c.PROPIOS.sub(' ', nt))] or r[7]
    if r[1].isupper():
        r[1] = r[1].title()
    am = c.natural(nt, rep)
    r.append(int(am))
    if rep == 'UABC' or not am:
        r[6] = [i for i in r[6] if not NOMBRES[i].startswith(c.SEDES.get(rep, ('\0',)))]
    if not (r[5] or r[6] or r[9]):
        return None, 'sin lugar'
    if not r[5] and not r[9] and (not r[7] or not am):
        return None, 'lugar solo mencionado, sin tema'
    return r, None
