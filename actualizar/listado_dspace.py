#!/usr/bin/env python3
"""Convierte listados de DSpace guardados desde el navegador (Archivo > Guardar como) en filas para el mapa.

  python3 actualizar/listado_dspace.py CINVESTAV https://repositorio.cinvestav.mx pagina1.html pagina2.html > filas.json
  python3 actualizar/actualizar.py --importar filas.json

Para repositorios que no permiten la consulta automatica pero si se pueden ver en el navegador.
"""
import html
import json
import re
import sys
import urllib.parse

import cosecha_tesis as c


def registros(texto):
    for b in re.split(r'<li class="ds-artifact-item', texto)[1:]:
        m = re.search(r'<h4 class="artifact-title">\s*<a href="([^"]+)">(.*?)</a>', b, re.S)
        if not m:
            continue
        oculto = re.search(r'class="Z3988" title="([^"]*)"', b)
        d = urllib.parse.parse_qs(html.unescape(oculto.group(1))) if oculto else {}
        autor = re.findall(r'<span>([^<]+)</span>', (re.search(r'class="author h4">(.*?)</small>', b, re.S) or [''])[0])
        fecha = re.search(r'class="date">(\d{4})', b)
        yield {'url': m.group(1), 'titulo': c.limpio(m.group(2)), 'autores': [c.limpio(x) for x in autor],
               'anio': int(fecha.group(1)) if fecha else None, 'editor': c.limpio((re.search(r'class="publisher">(.*?)</span>', b, re.S) or ['', ''])[1]), 'oculto': d}


def fila(r, nombre, base):
    nt = c.N(r['titulo'])
    na = c.N(' '.join(r['oculto'].get('dcterms.abstract', []) + r['oculto'].get('rft_id_abstract', [])))
    s1 = [i for i, p in enumerate(c.P) if p[1].search(nt)]
    s2 = [i for i, p in enumerate(c.P) if i not in s1 and p[1].search(na)]
    reg = c.regiones(nt, s1)
    te = [i for i, x in enumerate(c.TEMAS) if x[1].search(c.PROPIOS.sub(' ', nt))]
    url = r['url'] if r['url'].startswith('http') else base.rstrip('/') + r['url']
    return [r['titulo'][:300], '; '.join(r['autores'])[:160] or 'Sin autor registrado', r['anio'], 'Repositorio ' + nombre, url,
            s1, s2, te, 'Tesis' if re.search('tesis', r['editor'], re.I) else 'Otro', reg, '']


if __name__ == '__main__':
    nombre, base = sys.argv[1:3]
    vistos = {}
    for f in sys.argv[3:]:
        with open(f, encoding='utf-8', errors='replace') as h:
            for r in registros(h.read()):
                vistos[r['url']] = r
    print(json.dumps([fila(r, nombre, base) for r in vistos.values()], ensure_ascii=False))
    print('%d registros leidos' % len(vistos), file=sys.stderr)
