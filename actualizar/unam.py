#!/usr/bin/env python3
"""Cosecha las tesis de la UNAM (coleccion TesiUNAM del Repositorio Institucional, unas 600 mil fichas).

Se usa el servicio OAI-PMH que ofrece la propia UNAM, segun sus terminos: https://repositorio.unam.mx/normatividad
Cita: Direccion General de Repositorios Universitarios, UNAM. 2019. Sitio Web Repositorio Institucional UNAM.
Mexico. Disponible en https://repositorio.unam.mx

  python3 actualizar/unam.py cosechar --minutos 290   lee fichas hasta agotar el tiempo y guarda donde se quedo
  python3 actualizar/unam.py integrar                 pasa al mapa lo que se encontro

Solo se conservan las tesis cuyo titulo nombra un sitio o una region de la costa.
"""
import argparse
import collections
import datetime
import json
import re
import time
from pathlib import Path

import actualizar as A
import cosecha_tesis as c
from depurar import clave, depurar

BASE = 'https://repositorio.unam.mx/oai'
AQUI = Path(__file__).resolve().parent
ESTADO, HALLADAS = AQUI / 'unam_estado.json', AQUI / 'salida' / 'unam.json'
DC = '{http://purl.org/dc/elements/1.1/}'


def leer_estado():
    return json.loads(ESTADO.read_text()) if ESTADO.exists() else {'tok': None, 'leidas': 0, 'desde': None, 'inicio': None, 'completo': False, 'huecos': []}


def licencia(rec):
    t = ' '.join(x.text or '' for x in rec.iter(DC + 'rights'))
    m = re.search(r'licenses/(by[a-z-]*)/(\d\.\d)', t) or re.search(r'\bCC[ -](BY[A-Z-]*)[ -](\d\.\d)', t)
    return 'CC %s %s' % (m.group(1).upper(), m.group(2)) if m else 'Consultar licencia'


def fila(rec):
    r = c.leer(rec)
    if not r or not r['t']:
        return None
    t = [c.limpio(x) for x in r['t']]
    nt = c.N(' | '.join(t))
    if c.FUERA.search(nt) and 'mexic' not in nt:
        return None
    s1 = [i for i, p in enumerate(c.P) if p[1].search(nt)]
    g = c.regiones(nt, s1)
    if not (s1 or g):
        return None
    te = [i for i, x in enumerate(c.TEMAS) if x[1].search(c.PROPIOS.sub(' ', nt))]
    a = [c.limpio(x) for x in r['a']]
    au = 'Sin autor registrado' if not a else a[0] if len(a) == 1 else ' y '.join(a) if len(a) == 2 else a[0] + ' et al.'
    ti = t[0][:300]
    return [ti.capitalize() if ti.isupper() else ti, au, r['y'], 'Repositorio UNAM', r['u'], s1, [], te, 'Tesis', g,
            c.personas(r.get('c', [])), licencia(rec)]


def cosechar(minutos):
    e, fin, filas, paginas, mal = leer_estado(), time.time() + minutos * 60, [], 0, 0
    if e['completo']:   # ya se leyo todo: pedir solo lo nuevo
        e.update(tok=None, desde=e['inicio'], completo=False, leidas=0)
        e['inicio'] = None
    e['inicio'] = e['inicio'] or datetime.date.today().isoformat()
    while time.time() < fin and not e['completo']:
        q = {'resumptionToken': e['tok']} if e['tok'] else dict({'metadataPrefix': 'oai_dc', 'set': 'TesiUNAM'}, **({'from': e['desde']} if e['desde'] else {}))
        try:
            x = c.pedir(BASE, verb='ListRecords', **q)
        except c.ErrorOAI as err:
            if str(err) == 'noRecordsMatch':
                e['completo'] = True
                break
            print('\nEl repositorio respondio %s en %s' % (err, e['tok']))
            break
        except RuntimeError as err:
            m = re.match(r'(.*/)(\d+)$', e['tok'] or '')
            mal += 1
            if mal == 5 or not m:   # el servidor no esta disponible: seguir en otra corrida
                print('\nMe detengo: %s' % err)
                break
            e['huecos'].append(e['tok'])
            e['tok'] = m.group(1) + str(int(m.group(2)) + 1)
            continue
        mal = 0
        recs = list(x.iter(c.O + 'record'))
        filas += [f for f in map(fila, recs) if f]
        e['leidas'] += len(recs)
        paginas += 1
        t = x.find('.//' + c.O + 'resumptionToken')
        e['tok'] = ((t.text or '').strip() if t is not None else '') or None
        e['completo'] = not e['tok']
        if e['completo'] and e['huecos']:   # segunda oportunidad para los bloques que fallaron
            quedan = []
            for h in e['huecos']:
                try:
                    rs = list(c.pedir(BASE, verb='ListRecords', resumptionToken=h).iter(c.O + 'record'))
                    filas += [f for f in map(fila, rs) if f]
                    e['leidas'] += len(rs)
                except (RuntimeError, c.ErrorOAI):
                    quedan.append(h)
                time.sleep(c.PAUSA)
            e['huecos'] = quedan
        if paginas % 20 == 1:
            print('%d fichas leidas de %s, %d con lugar' % (e['leidas'], t.get('completeListSize') if t is not None else '?', len(filas)), flush=True)
        time.sleep(c.PAUSA)
    HALLADAS.parent.mkdir(exist_ok=True)
    HALLADAS.write_text(json.dumps({'estado': e, 'filas': filas, 'paginas': paginas}, ensure_ascii=False), encoding='utf-8')
    print('Fin de esta corrida: %d paginas, %d tesis con lugar, %s' % (paginas, len(filas), 'completo' if e['completo'] else 'falta continuar'))


def integrar():
    h = json.loads(HALLADAS.read_text(encoding='utf-8'))
    filas = json.loads(A.DATOS.read_text(encoding='utf-8'))
    vistas, antes, nuevas, fuera = {clave(r) for r in filas}, len(filas), [], collections.Counter()
    for r in h['filas']:
        lic = r.pop()
        r, motivo = depurar(r)
        if not r:
            fuera[motivo] += 1
        elif clave(r) in vistas:
            fuera['ya estaba'] += 1
        else:
            vistas.add(clave(r))
            nuevas.append(r + [lic])
    A.escribir(filas + nuevas)
    e = h['estado']
    ESTADO.write_text(json.dumps(e, indent=1) + '\n')
    hoy = datetime.date.today().isoformat()
    m = ['## UNAM, %s' % time.strftime('%Y-%m-%d %H:%M'), '', 'Fichas leidas en total: %d. %s' % (e['leidas'], 'Completo.' if e['completo'] else 'Falta continuar.'), '',
         'El mapa paso de %d a **%d** trabajos (%d tesis nuevas).' % (antes, len(filas) + len(nuevas), len(nuevas)), '']
    if fuera:
        m += ['No entraron: ' + ', '.join('%s (%d)' % x for x in fuera.most_common()) + '.', '']
    if e['huecos']:
        m += ['Bloques sin leer: ' + ', '.join(e['huecos'][-20:]), '']
    d = A.AQUI.parent / 'novedades'
    d.mkdir(exist_ok=True)
    with (d / ('unam-%s.md' % hoy[:7])).open('a', encoding='utf-8') as f:
        f.write('\n'.join(m) + '\n')
    print('\n'.join(m))


if __name__ == '__main__':
    a = argparse.ArgumentParser()
    a.add_argument('paso', choices=['cosechar', 'integrar'])
    a.add_argument('--minutos', type=float, default=290)
    o = a.parse_args()
    cosechar(o.minutos) if o.paso == 'cosechar' else integrar()
