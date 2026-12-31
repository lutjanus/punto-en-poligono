"""Nombres completos de los autores para la red de personas: sitio/autores.json = {DOI o enlace: ["Apellidos, Nombre", ...]}.

  python3 actualizar/autores.py    pide a Crossref los DOI que aun no estan y,
                                   a los repositorios, las fichas abreviadas con 'et al.'
"""
import collections
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

import cosecha_tesis as c
from crossref import AGENTE

SITIO = Path(__file__).resolve().parent.parent / 'sitio'
F = SITIO / 'autores.json'


def leer():
    return json.loads(F.read_text(encoding='utf-8')) if F.exists() else {}


def guardar(d):
    F.write_text('{\n' + ',\n'.join(json.dumps(k) + ':' + json.dumps(v, ensure_ascii=False, separators=(',', ':')) for k, v in sorted(d.items())) + '\n}\n', encoding='utf-8')


def pedir(dois):
    u = 'https://api.crossref.org/works?' + urllib.parse.urlencode({'filter': ','.join('doi:' + x for x in dois), 'rows': len(dois), 'select': 'DOI,author'})
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': AGENTE}), timeout=60) as x:
                return json.load(x)['message']['items']
        except Exception as e:
            if getattr(e, 'code', 0) == 400:   # un DOI con caracteres raros invalida el bloque
                if len(dois) == 1:
                    return []
                m = len(dois) // 2
                return pedir(dois[:m]) + pedir(dois[m:])
            error = e
            time.sleep(15 * (k + 1))
    raise RuntimeError(error)


def nombre(x):
    f, g = c.limpio(x.get('family') or ''), c.limpio(x.get('given') or '')
    if not f:
        return None   # instituciones (campo name)
    f, g = (v.title() if v.isupper() and len(v) > 3 else v for v in (f, g))
    return f + (', ' + g if g else '')


def repositorios(d):
    """GetRecord por ficha; el identificador se arma con la forma del primero que da cada repositorio."""
    por = collections.defaultdict(list)
    for r in json.loads((SITIO / 'articulos.json').read_text(encoding='utf-8')):
        if r[3].startswith('Repositorio ') and 'et al.' in r[1] and r[4] and r[4] not in d:
            k = r[3][12:]
            por['IPN2' if k == 'IPN' and 'repositoriodigital' in r[4] else k].append((r[4], r[0]))
    for k, us in por.items():
        n = mal = 0
        try:
            base = 'https://repositorio.unam.mx/oai' if k == 'UNAM' else c.base_de(k)
            x = c.pedir(base, intentos=2, verb='ListIdentifiers', metadataPrefix='oai_dc', **({'set': 'TesiUNAM'} if k == 'UNAM' else {}))
            uno = x.find('.//' + c.O + 'identifier').text
        except (RuntimeError, c.ErrorOAI, AttributeError) as e:
            print('%s: no respondio (%s)' % (k, e), flush=True)
            continue
        m = re.search(r'[\d.]+/\d+$', uno)
        T = lambda t: re.sub(r'\W', '', c.N(c.limpio(t)))[:60]
        for u, titulo in us:
            h = re.search(r'([\d.]+/\d+)$', u) if m else re.search(r'(\d+)$', u)
            if not h:
                mal += 1
                continue
            try:
                q = c.pedir(base, intentos=2, verb='GetRecord', metadataPrefix='oai_dc', identifier=uno[:m.start() if m else re.search(r'\d*$', uno).start()] + h.group(1))
                v = c.leer(next(q.iter(c.O + 'record')))
                if v and v['a'] and any(T(t) == T(titulo) for t in v['t']):   # misma ficha
                    d[u] = [c.limpio(a) for a in v['a']][:60]
                    n += 1
                else:
                    mal += 1
            except (RuntimeError, c.ErrorOAI, StopIteration):
                mal += 1
                if mal > 15 and not n:
                    break
            time.sleep(.5)
        guardar(d)
        print('%s: %d fichas con autores, %d sin respuesta (ejemplo de identificador: %s)' % (k, n, mal, uno), flush=True)


def main():
    d = leer()
    falta = [r[4].lower() for r in json.loads((SITIO / 'articulos.json').read_text(encoding='utf-8')) if str(r[4]).startswith('10.') and r[4].lower() not in d]
    con_coma = [x for x in falta if ',' in x]
    falta = [x for x in falta if ',' not in x]
    B = 20
    for i in range(0, len(falta), B):
        b = falta[i:i + B]
        try:
            for w in pedir(b):
                d[w['DOI'].lower()] = [n for n in map(nombre, w.get('author') or []) if n][:60]
        except RuntimeError as e:
            print('Bloque sin leer:', e, flush=True)
        if i // B % 25 == 24:
            print(i + B, 'de', len(falta), flush=True)
            guardar(d)
        time.sleep(1.5)   # Crossref pide una consulta por segundo
    guardar(d)
    repositorios(d)
    print('Autores de %d trabajos; %d DOI sin respuesta' % (len(d), sum(x not in d for x in falta) + len(con_coma)))


if __name__ == '__main__':
    main()
