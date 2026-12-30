"""Busca en Crossref trabajos nuevos con DOI cuyo titulo nombre un sitio o una region del mapa."""
import json
import re
import time
import urllib.parse
import urllib.request

import cosecha_tesis as c

N, limpio = c.N, c.limpio
AGENTE = 'punto-en-poligono/%s (https://github.com/lutjanus/punto-en-poligono)' % c.VERSION
MEX = re.compile(r'mexic|baja california|oaxaca|yucatan|quintana roo|campeche|veracruz|tabasco|chiapas|guerrero|michoacan|colima|jalisco|nayarit|sinaloa|sonora|tamaulipas|gulf of california|golfo de california|sea of cortez|mar de cortes|caribbean|caribe')
# nombres que existen en otros paises: exigen que el registro mencione Mexico
AMBIGUOS = {'Tonalá y Puerto Arista','Tijuana y Rosarito','Akumal y Tulum','Cancún e Isla Mujeres','Cozumel','Santa Rosalía','Archipiélago de Revillagigedo','Manzanillo y Cuyutlán','Isla Guadalupe','Los Cabos','Loreto','Alto Golfo de California','Laguna de Tamiahua','Bahía Concepción','Isla Isabel','Bahía San Quintín','Tuxpan','Costa de Chiapas (La Encrucijada)','Lagunas Superior e Inferior','Costa Chica y Punta Maldonado','Laguna Madre de Tamaulipas','Los Cabos','Pantanos de Centla','Acapulco'}
TIPOS = {'journal-article': 'Artículo', 'book-chapter': 'Capítulo', 'dissertation': 'Tesis', 'posted-content': 'Preprint',
         'proceedings-article': 'Congreso', 'book': 'Libro', 'monograph': 'Libro', 'edited-book': 'Libro', 'report': 'Informe'}


def consultar(q, desde):
    u = 'https://api.crossref.org/works?' + urllib.parse.urlencode({
        'query.title': q, 'rows': 200, 'filter': 'from-created-date:' + desde,
        'select': 'DOI,title,abstract,author,issued,container-title,type'})
    error = None
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': AGENTE}), timeout=60) as x:
                return json.load(x)['message']['items']
        except Exception as e:
            error = e
            time.sleep(20 * (k + 1))   # Crossref limita las consultas seguidas
    raise RuntimeError('%s: %s' % (q, error))


def fila(w):
    t = [limpio(x) for x in w.get('title') or []]
    if not t or w.get('type') not in TIPOS:
        return None
    rev = limpio((w.get('container-title') or [''])[0])
    nt, na = N(' | '.join(t)), N(limpio(w.get('abstract')))
    if c.FUERA.search(nt) and 'mexic' not in nt:
        return None
    mex = MEX.search(nt + ' ' + na + ' ' + N(rev))
    s1, s2 = [], []
    for i, p in enumerate(c.P):
        if p[0] in AMBIGUOS and not mex:
            continue
        if p[1].search(nt):
            s1.append(i)
        elif p[1].search(na):
            s2.append(i)
    reg = [i for i, p in enumerate(c.R) if p[1].search(nt)]
    if not (s1 or s2 or reg):
        return None
    te = [i for i, x in enumerate(c.TEMAS) if x[1].search(c.PROPIOS.sub(' ', nt))] or \
         [i for i, x in enumerate(c.TEMAS) if x[1].search(c.PROPIOS.sub(' ', na))][:3]
    au = [limpio(x.get('family') or x.get('name') or '') for x in w.get('author') or []]
    au = [x for x in au if x]
    a = 'Sin autor registrado' if not au else au[0] if len(au) == 1 else ' y '.join(au) if len(au) == 2 else au[0] + ' et al.'
    ti = t[0][:300]
    anio = ((w.get('issued') or {}).get('date-parts') or [[None]])[0][0]
    return [ti.capitalize() if ti.isupper() else ti, a, anio, rev[:120], w['DOI'], s1, s2, te, TIPOS[w['type']], reg, '',
            int(c.natural(nt, 'CROSSREF'))]


def nuevos(desde):
    nombres = [v for t, k in ((c.LUGARES, 3), (c.REGIONES, 2)) for l in t.split('\n') for v in l.split('|')[k].split(';')]
    vistos = {}
    fallas = []
    for i, q in enumerate(nombres):
        try:
            for w in consultar(q, desde):
                vistos[w['DOI'].lower()] = w
        except RuntimeError as e:
            fallas.append(str(e))
            if len(fallas) == 5:   # el servicio no esta disponible: no insistir
                break
        if i % 25 == 24:
            print('  Crossref: %d de %d nombres' % (i + 1, len(nombres)), flush=True)
        time.sleep(1)
    return [f for f in map(fila, vistos.values()) if f], fallas
