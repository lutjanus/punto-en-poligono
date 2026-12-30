#!/usr/bin/env python3
"""Actualiza sitio/articulos.json con lo nuevo de Crossref y de los repositorios.

  python3 actualizar/actualizar.py                 todas las fuentes
  python3 actualizar/actualizar.py --solo CICESE   solo algunas
  python3 actualizar/actualizar.py --importar salida/tesis_ubicadas.json   agrega una cosecha hecha en otra computadora

estado.json guarda, por fuente, la fecha desde la que hay que pedir. Una fuente que falla conserva su fecha
y se vuelve a intentar completa en la siguiente corrida. null = todavia no se ha cosechado completa.
"""
import argparse
import collections
import datetime
import json
import re
import shutil
import tempfile
from pathlib import Path

import cosecha_tesis as c
import crossref
from depurar import clave, depurar, homonimos

AQUI = Path(__file__).resolve().parent
DATOS, ESTADO = AQUI.parent / 'sitio' / 'articulos.json', AQUI / 'estado.json'


def escribir(filas):
    filas = sorted(filas, key=lambda r: -(r[2] or 0))
    DATOS.write_text('[\n' + ',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in filas) + '\n]', encoding='utf-8')


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--solo', default='')
    a.add_argument('--importar', default='')
    o = a.parse_args()
    hoy = datetime.date.today().isoformat()
    filas = json.loads(DATOS.read_text(encoding='utf-8'))
    estado = json.loads(ESTADO.read_text(encoding='utf-8'))
    indice = {}
    for r in filas:
        indice.setdefault(clave(r), r)
    antes, nuevas, fuera, fallas, completados = len(filas), [], collections.Counter(), [], 0

    def agregar(r):
        nonlocal completados
        k = clave(r)
        v = indice.get(k)
        if v is None:
            indice[k] = r
            filas.append(r)
            nuevas.append(r)
        elif r[10] and not v[10] and v[3] == r[3]:
            v[10] = r[10]   # el registro ya estaba, pero sin director
            completados += 1

    def repositorios(ruta):
        for r in json.loads(Path(ruta).read_text(encoding='utf-8')):
            r, motivo = depurar(r)
            if r:
                agregar(r)
            else:
                fuera[motivo] += 1

    if o.importar:
        repositorios(o.importar)
    else:
        fuentes = [x.strip().upper() for x in o.solo.split(',') if x.strip()] or list(estado)
        if 'CROSSREF' in fuentes:
            encontrados, mal = crossref.nuevos(estado['CROSSREF'])
            for r in encontrados:
                homonimos(r)
                if r[5] or r[9] or (r[6] and r[7] and r[11]):
                    agregar(r)
            if mal:
                fallas += ['Crossref: ' + x for x in mal]
            else:
                estado['CROSSREF'] = hoy
        tmp = Path(tempfile.mkdtemp())
        c.AVANCE, c.SALIDA = tmp / 'avance', tmp / 'salida'
        for f in [x for x in fuentes if x != 'CROSSREF']:
            c.DESDE = estado.get(f)
            try:
                c.cosechar(f, saltar=True)
                e = json.loads((c.AVANCE / (f + '_estado.json')).read_text())
                if e.get('huecos'):
                    fallas.append('%s: quedaron %d bloques sin leer' % (f, len(e['huecos'])))
                else:
                    estado[f] = hoy
            except (RuntimeError, c.ErrorOAI) as e:
                fallas.append('%s: %s' % (f, e))
                print('\n  FALLA %s: %s' % (f, e), flush=True)
        if c.AVANCE.exists() and any(c.AVANCE.glob('*.jsonl')):
            c.ubicar()
            repositorios(c.SALIDA / 'tesis_ubicadas.json')
        shutil.rmtree(tmp, ignore_errors=True)

    assert len(filas) >= antes
    escribir(filas)
    pagina = DATOS.with_name('index.html')
    meses = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()
    d = datetime.date.today()
    pagina.write_text(re.sub(r'Corte: \d+ de \w+ de \d{4}', 'Corte: %d de %s de %d' % (d.day, meses[d.month - 1], d.year),
                             pagina.read_text(encoding='utf-8')), encoding='utf-8')
    ESTADO.write_text(json.dumps(estado, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    por = collections.Counter(r[3] if r[3].startswith('Repositorio ') else 'Crossref' for r in nuevas)
    m = ['# Actualización del %s' % hoy, '', 'El mapa pasó de %d a **%d** trabajos.' % (antes, len(filas)), '']
    m += ['- %s: %d nuevos' % x for x in por.most_common()]
    if completados:
        m.append('- %d registros que ya estaban ahora tienen director' % completados)
    if fuera:
        m += ['', 'No entraron: ' + ', '.join('%s (%d)' % x for x in fuera.most_common()) + '.']
    if fallas:
        m += ['', '## Fuentes con falla', '', 'Se vuelven a intentar en la siguiente corrida.', ''] + ['- ' + x for x in fallas]
    ubic = [r for r in nuevas if r[5]]
    dudosas = [r for r in nuevas if not r[5] and not r[9]]
    for tit, v in (('Ubicados por el título', ubic), ('Por revisar: el lugar solo aparece en el resumen', dudosas)):
        if v:
            m += ['', '## ' + tit, ''] + ['- %s (%s). %s. %s' % (r[0], r[2] or 's. f.', r[3], ', '.join(c.P[i][0] for i in (r[5] or r[6]))) for r in v[:100]]
            if len(v) > 100:
                m.append('- … y %d más' % (len(v) - 100))
    d = AQUI.parent / 'novedades'
    d.mkdir(exist_ok=True)
    (d / (hoy + '.md')).write_text('\n'.join(m) + '\n', encoding='utf-8')
    print('\n'.join(m[:14]))


if __name__ == '__main__':
    main()
