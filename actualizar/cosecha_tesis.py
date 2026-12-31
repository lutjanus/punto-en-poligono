#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MapsAntecedentes: cosecha de tesis por OAI-PMH y ubicación por nombre de lugar.

  python3 cosecha_tesis.py --version          muestra la versión
  python3 cosecha_tesis.py --probar           comprueba los repositorios (no descarga registros)
  python3 cosecha_tesis.py                    cosecha todos; si se corta, repite el comando y continúa
  python3 cosecha_tesis.py --colecciones IPN,IPN2   guarda la lista de colecciones y marca las elegidas
  python3 cosecha_tesis.py --ubicar           vuelve a ubicar lo ya descargado, sin descargar
  python3 cosecha_tesis.py --solo TECNM --saltar   si el servidor falla en un bloque, lo salta y anota el hueco
  python3 cosecha_tesis.py --solo CICESE,IPN  cosecha solo algunos

Solo usa Python 3.8+ y curl, que ya vienen en la Mac. No instala nada.
Resultado: carpeta salida/ con tesis_ubicadas.json y resumen.md
"""
import argparse, collections, datetime, html, json, re, subprocess, sys, time, unicodedata, urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

VERSION = '1.10'
DESDE = None    # si es 'AAAA-MM-DD', solo pide lo agregado o modificado desde esa fecha
PAUSA = 1.0      # segundos entre peticiones, para no saturar los servidores
AQUI = Path(__file__).resolve().parent
SALIDA, AVANCE = AQUI / 'salida', AQUI / 'avance'

RX_IPN = r'CICIMAR|CIIDIR|Marin[oa]s|Integral Regional|Bioeconom|Pesquer|Acu[ií]cola'

# clave: (dirección OAI-PMH, colecciones por nombre; None = todo el repositorio)
REPOS = {
    'CICESE': ('https://cicese.repositorioinstitucional.mx/oai/request', None),
    'IPN':    ('https://tesis.ipn.mx/oai/request', RX_IPN),
    'IPN2':   ('https://repositoriodigital.ipn.mx/oai/request', RX_IPN),
    'UDEG':   ('https://riudg.udg.mx/oai/request', r'^CUCBA$|^CUCOSTA$'),
    'CICY':   ('https://cicy.repositorioinstitucional.mx/oai/request', None),
    'TECNM':  ('https://rinacional.tecnm.mx/oai/request', None),
    'UV':     ('https://cdigital.uv.mx/server/oai/request', r'marin|pesquer|biol[oó]g|ecol[oó]g|ecosistem|ambient|climatolog'),
    'COLEF':  ('https://colef.repositorioinstitucional.mx/oai/request', None),
    # direcciones por confirmar: se prueban en orden y se usa la primera que responda
    'UQROO':  ('https://risisbi.uqroo.mx/server/oai/request http://risisbi.uqroo.mx/server/oai/request https://risisbi.uqroo.mx/oai/request', None),
    'UAT':    ('https://riuat.uat.edu.mx/oai/request https://riuat.uat.edu.mx/server/oai/request', None),
    'UAGRO':  ('http://ri.uagro.mx/oai/request https://ri.uagro.mx/oai/request https://ri.uagro.mx/server/oai/request', None),
    'UAS':    ('http://repositorio.uas.edu.mx/oai/request https://repositorio.uas.edu.mx/oai/request https://repositorio.uas.edu.mx/server/oai/request', None),
    'UNACH':  ('http://www.repositorio.unach.mx/oai/request https://repositorio.unach.mx/oai/request http://www.repositorio.unach.mx:8080/oai/request', None),
    'CIBNOR': ('https://cibnor.repositorioinstitucional.mx/oai/request', r'tesis|art[ií]culo|libro|cap[ií]tulo'),
    'UABC':   ('https://repositorioinstitucional.uabc.mx/server/oai/request https://repositorioinstitucional.uabc.mx/oai/request', None),
    'UAMI':   ('https://bindani.izt.uam.mx/catalog/oai', None),
    'UAMX':   ('https://repositorio.xoc.uam.mx/oai/request', None),
    'UAMA':   ('https://zaloamati.azc.uam.mx/server/oai/request https://zaloamati.azc.uam.mx/oai/request', None),
    'ECOSUR': ('https://ecosur.repositorioinstitucional.mx/oai/request', r'tesis|art[ií]culo|libro|cap[ií]tulo'),
    'UNICACH':('https://repositorio.unicach.mx/oai/request https://repositorio.unicach.mx/server/oai/request http://repositorio.unicach.mx/oai/request', None),
    'CIAD':   ('https://ciad.repositorioinstitucional.mx/oai/request', r'tesis|art[ií]culo|libro|cap[ií]tulo'),
    'INECOL': ('https://inecol.repositorioinstitucional.mx/oai/request', None),
    'UJAT':   ('https://ri.ujat.mx/server/oai/request', None),
    'IMTA':   ('https://repositorio.imta.mx/server/oai/request http://repositorio.imta.mx/oai/request', None),
    # UMAR: en espera del permiso escrito de la biblioteca (sus terminos lo piden) y de que llenen su OAI, hoy vacio
    # 'UMAR':   ('https://bibliovirtual.umar.mx/server/oai/request', None),
}

# nombre|latitud|longitud|variantes (centros aproximados)
LUGARES = '''Ensenada (Bahía de Todos Santos)|31.80|-116.70|Bahía de Todos Santos;Bahía Todos Santos;Bay of Todos Santos;Todos Santos Bay;Estero de Punta Banda;Punta Banda;Ensenada, Baja California;Ensenada, México
Bahía San Quintín|30.45|-115.98|Bahía San Quintín;San Quintín Bay;Bahía de San Quintín;San Quintin
Isla Guadalupe|29.03|-118.28|Isla Guadalupe;Guadalupe Island
Isla Cedros|28.18|-115.22|Isla Cedros;Isla de Cedros;Cedros Island
Laguna Ojo de Liebre|27.80|-114.22|Ojo de Liebre;Guerrero Negro
Laguna San Ignacio|26.85|-113.20|Laguna San Ignacio;San Ignacio Lagoon
Bahía Magdalena|24.60|-112.00|Bahía Magdalena;Magdalena Bay;Bahia Magdalena-Almejas
Bahía de La Paz|24.35|-110.50|Bahía de La Paz;La Paz Bay;Bay of La Paz;Bahía La Paz;Cuenca Alfonso;Alfonso Basin;La Paz, Baja California Sur;La Paz, B.C.S;La Paz, BCS;Ensenada de La Paz;Balandra
Archipiélago Espíritu Santo|24.47|-110.35|Isla Espíritu Santo;Archipiélago de Espíritu Santo;Espíritu Santo Island;Archipiélago Espíritu Santo;Espíritu Santo Archipelago
Loreto|25.95|-111.20|Bahía de Loreto;Loreto Bay;Loreto, Baja California;Parque Nacional Loreto
Bahía Concepción|26.65|-111.80|Bahía Concepción;Concepción Bay;Bahia de Concepcion
Santa Rosalía|27.33|-112.23|Santa Rosalía, Baja California;Santa Rosalía, B
Cabo Pulmo|23.44|-109.41|Cabo Pulmo;Parque Nacional Cabo Pulmo
Los Cabos|22.92|-109.85|Los Cabos;Cabo San Lucas
Bahía de los Ángeles|28.97|-113.50|Bahía de los Ángeles;Bahia de Los Angeles
Alto Golfo de California|31.35|-114.40|Alto Golfo de California;Upper Gulf of California;Northern Gulf of California;norte del Golfo de California;Isla Montague;Delta del Río Colorado;Colorado River Delta
Puerto Peñasco|31.30|-113.55|Puerto Peñasco
Isla Tiburón y Canal de Infiernillo|28.98|-112.25|Isla Tiburón;Tiburón Island;Canal de Infiernillo;Canal del Infiernillo;Canal El Infiernillo;Infiernillo Channel
Guaymas|27.90|-110.90|Guaymas
Bahía de Lobos y Yaqui|27.35|-110.50|Bahía de Lobos;Valle del Yaqui;Yaqui Valley
Navachiste y Ohuira|25.55|-108.95|Navachiste;Ohuira;Topolobampo
Santa María-La Reforma|25.05|-108.15|Santa María-La Reforma;Santa María La Reforma
Altata-Ensenada del Pabellón|24.50|-107.70|Altata;Ensenada del Pabellón;Ensenada Pabellones
Mazatlán|23.22|-106.43|Mazatlán
Marismas Nacionales|22.15|-105.55|Marismas Nacionales;Teacapán;Agua Brava
Islas Marías|21.50|-106.45|Islas Marías;Marías Islands
Isla Isabel|21.85|-105.88|Isla Isabel;Isabel Island
San Blas, Nayarit|21.54|-105.29|San Blas, Nayarit;Bahía de Matanchén
Bahía de Banderas|20.63|-105.42|Bahía de Banderas;Bahía Banderas;Banderas Bay;Puerto Vallarta;Islas Marietas;Marietas Islands
Costa de Jalisco (Chamela)|19.50|-105.05|Chamela;Barra de Navidad;Bahía de Tenacatita
Manzanillo y Cuyutlán|19.05|-104.33|Manzanillo;Laguna de Cuyutlán;Cuyutlán
Archipiélago de Revillagigedo|18.80|-111.50|Revillagigedo;Isla Socorro;Socorro Island;Isla Clarión;Clarion Island
Lázaro Cárdenas|17.95|-102.18|Lázaro Cárdenas, Michoacán;Colola;Maruata
Ixtapa-Zihuatanejo|17.63|-101.56|Zihuatanejo;Ixtapa
Acapulco|16.84|-99.90|Acapulco;Laguna de Coyuca;Coyuca Lagoon;Coyuca de Benítez
Costa Chica y Punta Maldonado|16.33|-98.57|Punta Maldonado;Costa Chica
Chacahua-Pastoría|15.98|-97.60|Chacahua
Puerto Escondido y Manialtepec|15.86|-97.07|Puerto Escondido, Oaxaca;Manialtepec
Escobilla|15.72|-96.74|Playa Escobilla;La Escobilla;Escobilla beach;Escobilla, Oaxaca
Puerto Ángel y Mazunte|15.67|-96.50|Puerto Ángel;Mazunte;Zipolite
Huatulco|15.75|-96.12|Huatulco
Golfo de Tehuantepec|15.70|-94.90|Golfo de Tehuantepec;Gulf of Tehuantepec
Lagunas Superior e Inferior|16.27|-94.85|Laguna Superior;Mar Muerto, Oaxaca;Mar Muerto lagoon;lagunar Mar Muerto;Mar Muerto, Tonalá;Mar Muerto, Chiapas;Mar Muerto, México;Mar Muerto estuarine;Laguna Mar Muerto;San Mateo del Mar
Costa de Chiapas (La Encrucijada)|15.10|-92.80|La Encrucijada;Carretas-Pereyra;Puerto Chiapas;Costa de Chiapas;Chiapas coast;Puerto Madero, Chiapas
Laguna Madre de Tamaulipas|24.50|-97.65|Laguna Madre de Tamaulipas;Laguna Madre, Tamaulipas;Laguna Madre, México
Tampico y Ciudad Madero|22.27|-97.80|Tampico;Rancho Nuevo
Laguna de Tamiahua|21.55|-97.55|Tamiahua;Isla de Lobos;Isla Lobos
Tuxpan|20.96|-97.30|Tuxpan
Sistema Arrecifal Veracruzano|19.13|-95.95|Sistema Arrecifal Veracruzano;Veracruz Reef System;Veracruz Coral Reef;Veracruz reefs;Arrecifes de Veracruz;Antón Lizardo;Isla Sacrificios
La Mancha y Lechuguillas|19.60|-96.38|La Mancha, Veracruz;Lechuguillas
Laguna de Alvarado|18.78|-95.80|Laguna de Alvarado;Alvarado Lagoon;Alvarado, Veracruz
Los Tuxtlas y Sontecomapan|18.53|-95.03|Sontecomapan;Los Tuxtlas
Coatzacoalcos|18.14|-94.42|Coatzacoalcos
Pantanos de Centla|18.40|-92.65|Pantanos de Centla;Centla
Laguna de Términos|18.65|-91.55|Laguna de Términos;Términos Lagoon;Terminos Lagoon;Ciudad del Carmen;Isla Aguada
Banco de Campeche|21.00|-91.00|Banco de Campeche;Campeche Bank;Sonda de Campeche;Campeche Sound;Bahía de Campeche;Bay of Campeche
Los Petenes|20.10|-90.50|Los Petenes
Celestún|20.86|-90.38|Celestún
Arrecife Alacranes|22.45|-89.68|Arrecife Alacranes;Alacranes Reef;Arrecife Alacrán
Progreso y Sisal|21.28|-89.75|Progreso, Yucatán;Sisal, Yucatán;Puerto de Sisal;Bajos de Sisal;Playa de Sisal;Sisal beach;Sisal reef;Sisal reefs;Sisal, Mexico;Sisal, Yucatan Peninsula;Litoral de Sisal;Costa de Sisal;Chelem;Dzilam;Telchac Puerto
Ría Lagartos|21.58|-88.15|Ría Lagartos;El Cuyo, Yucatán
Holbox y Yalahau|21.50|-87.30|Holbox;Yalahau
Cancún e Isla Mujeres|21.15|-86.78|Cancún;Isla Mujeres;Nichupté;Isla Contoy
Puerto Morelos|20.85|-86.87|Puerto Morelos
Cozumel|20.42|-86.92|Cozumel
Akumal y Tulum|20.35|-87.35|Akumal;Tulum;Riviera Maya
Sian Ka'an|19.60|-87.55|Sian Ka'an;Sian Kaan;Bahía de la Ascensión;Ascensión Bay
Banco Chinchorro|18.58|-87.33|Banco Chinchorro;Chinchorro Bank
Mahahual y Xcalak|18.50|-87.75|Mahahual;Majahual;Xcalak
Bahía de Chetumal|18.45|-88.15|Bahía de Chetumal;Chetumal Bay;Bacalar
Canal de Ballenas e Isla Ángel de la Guarda|29.35|-113.40|Canal de Ballenas;Canales de Ballenas;Ballenas Channel;Isla Ángel de la Guarda;Ángel de la Guarda Island
Bahía Sebastián Vizcaíno|28.35|-114.70|Bahía Sebastián Vizcaíno;Bahía de Sebastián Vizcaíno;Sebastián Vizcaíno Bay;Sebastián Vizcaíno Basin;Bahía Vizcaíno;Vizcaíno Bay
Tonalá y Puerto Arista|15.93|-93.81|Tonalá, Chiapas;Puerto Arista;Boca del Cielo;La Joya-Buenavista
Tijuana y Rosarito|32.45|-117.08|Tijuana;Playas de Rosarito;Rosarito'''

# nombre|sur,oeste,norte,este|variantes
REGIONES = '''Pacífico mexicano|14.2,-118.5,32.6,-92|Pacífico mexicano;Mexican Pacific;Pacific coast of Mexico;costa del Pacífico de México
Pacífico sur mexicano|14.2,-102.5,18.2,-92|Pacífico sur mexicano;Pacífico sur de México;southern Mexican Pacific;Pacífico tropical mexicano;Mexican Tropical Pacific
Pacífico central mexicano|17.8,-106.5,22.6,-101.5|Pacífico central mexicano;central Mexican Pacific
Golfo de California|22.8,-115,32,-105.5|Golfo de California;Gulf of California;Sea of Cortez;Mar de Cortés
Península de Baja California (costa occidental)|22.8,-118.5,32.6,-111|west coast of Baja California;costa occidental de Baja California;Pacific coast of Baja California
Costa de Oaxaca|15.4,-98.6,16.5,-93.8|costa de Oaxaca;Oaxaca coast;coast of Oaxaca;costa oaxaqueña
Costa de Guerrero|16.2,-102.3,18.1,-98.4|costa de Guerrero;coast of Guerrero;Guerrero coast
Costa de Michoacán y Colima|17.8,-104.8,19.4,-102|costa de Michoacán;Michoacán coast;costa de Colima;Colima coast
Costa de Jalisco|19.1,-105.8,20.8,-104.5|costa de Jalisco;coast of Jalisco;Jalisco coast
Costa de Sinaloa y Nayarit|20.6,-109.5,26.6,-105|costa de Sinaloa;Sinaloa coast;costa de Nayarit;Nayarit coast
Costa de Sonora|26.3,-114.9,32,-109.3|costa de Sonora;coast of Sonora;Sonoran coast
Sur del Golfo de México|18,-98,24,-87|sur del Golfo de México;southern Gulf of Mexico;suroeste del Golfo de México;southwestern Gulf of Mexico
Costa de Tamaulipas|22.2,-98,26,-97|costa de Tamaulipas;Tamaulipas coast
Costa de Veracruz|18,-97.8,22.3,-94|costa de Veracruz;coast of Veracruz;costa veracruzana
Península de Yucatán|18.2,-91,22.6,-86.5|costa de Yucatán;Yucatán coast;Yucatan Shelf;plataforma de Yucatán
Caribe mexicano|18.1,-88.4,21.7,-86.3|Caribe mexicano;Mexican Caribbean'''

TEMAS = [('Arrecifes y corales',r'coral|arrecif|reef|zooxant|symbiodin|pocillopor'),
('Peces y pesquerías',r'fish|\bpeces\b|\bpez\b|ictio|pesc|pesq|shrimp|camaron|shark|tiburon|\brays?\b|\braya|lobster|langost|tuna|elasmob|snapper|callinectes|jaiba|clam|almeja|oyster|ostion|octopus|pulpo|acuac|aquac|acuic'),
('Tortugas, mamíferos y aves',r'turtle|tortug|whale|ballena|dolphin|delfin|tonina|tursiops|sea lion|lobo marino|lobos marinos|seal\b|vaquita|\bbirds?\b|\baves?\b|avian|avifauna|manat|seabird|heron|gull|pelican|chelonia|lepidochelys|eretmochelys|caretta|zalophus|shorebird|crocodil|cocodril'),
('Manglar, lagunas y estuarios',r'mangl|mangrove|lagoon|laguna|estuar|wetland|humedal|seagrass|pasto marino|pastos marinos|rhizophora|avicennia|salt marsh|marisma'),
('Bentos, plancton y algas',r'benth|benton|plancton|plankton|\balga|macroalga|seaweed|kelp|sargass|sargaz|diatom|dinoflag|mollus|molus|gastropod|bival|polych|poliquet|crustac|decapod|echino|equino|sponge|esponja|copepod|amphipod|isopod|foraminif|chiton|sea urchin|erizo|hydro(?:id|zoa)|nematod'),
('Oceanografía, clima y costa',r'ocean|upwelling|surgencia|current|corriente|tidal|marea|wave|oleaje|temperature|temperatura|el nino|hurricane|huracan|climat|sediment|beach|playa|coastal erosion|erosion costera|shoreline|linea de costa|sea level|nivel del mar|chlorophyll|clorofila|nutrient|bathym|tsunami|circulation|circulacion|hydrodynam|carbon'),
('Contaminación',r'contamin|pollut|heavy metal|metales|plastic|mercur|cadmi|hydrocarbon|hidrocarbur|oil spill|petrol|plaguicid|pesticid|\blead\b|trace metal|coliform|wastewater|residual'),
('Turismo, sociedad y manejo',r'touris|turis|social|communit(?:y|ies) (?:based|particip)|comunidad(?:es)? (?:pesq|local|indig)|manage|manejo|gestion|govern|gobern|conserv|protected area|area natural|areas naturales|parque nacional|national park|econom|polic|politic|urban|migra(?:tion|cion) |vulnerab'),
('Análisis espacial',r'spatial|espacial|\bgis\b|\bsig\b|remote sensing|percepcion remota|teledetec|satellit|satelit|landsat|sentinel|drone|\bdron|\buav|cartogra|mapping|mapeo|geoestad|geostat|habitat suit|species distribution model|nicho')]
TEMAS = [(a, re.compile(b)) for a, b in TEMAS]
PROPIOS = re.compile(r'''canal(es)? de ballenas|ballenas channel|(cuenca|isla|islas) tiburon|tiburon (island|basin)|(isla|ridge volcanico|cresta volcanica) tortuga|delfin (superior|inferior)|(superior|inferior) delfin''')
FUERA = re.compile(r'^(portada|front matter|editorial|contents|indice|index|erratum|corrigendum|book review|estacion de|review for|decision letter)|philippin|filipin|morocco|\btexas\b|costa rica|chile\b|cuba\b|\bcolombia\b|\bspain\b|argentin|dominican|honduras|\bperu\b|equator|ecuador|venezuel|guatemala|el salvador|brazil|brasil|panama')
# ámbito: naturaleza y ambiente frente a sociedad, salud, negocios y demás
SOC = re.compile(r'''hospital|pacient|clinic|medic|enfermer|diabet|cirug|quirurg|embaraz|obesidad|\bvih\b|\bhiv\b|depresi|psico|cancer|tubercul|epidemi|odont|terap|sindrome|salud|health|empresa|negocio|comercializ|administra|contab|fiscal|\btax|laboral|labor market|maquil|industria manuf|mercadot|market|ventas|recursos humanos|educa(?!cion ambiental)|docen|escol|escuel|estudiant|student|school|ensenanza|aprendiz|learning of|universi|alumn|migra(?:nt|cion (?:intern|irreg|labor))|inmigra|deport|genero y|mujeres|women|homicid|violen|narc|crimen|elector|senador|derecho|juridic|legal|penal|identidad|religi|iglesia|literat|novela|music|musica|arte\b|cinema|arquitect|vivienda|housing|urban|ciudad de|transporte|vial|trafico|software|automatiz|comunicaciones|bancari|competitiv|calidad en el servicio|hotel|gastronom|entrevista|histori(?:a|co|cal)|colonial|prehisp|arqueolog|archaeolog|maya\b|linguist|traducc|translation|entonacion''')
NAT = re.compile(r'''marin|costa|coster[oa]|oleaje|otolit|selva|plantul|semilla|nodulos polimet|zona economica exclusiva|batimetr|bathymetr|altimetr|coastal|oceano|ocean|\bmar\b|\bsea\b|playa|beach|bahia|\bbay\b|laguna|lagoon|golfo|gulf|arrecif|reef|estero|estuar|isla\b|island|ecolog|ecosist|biodivers|especie|species|fauna|flora|vegeta|habitat|taxon|poblacional|population (?:struct|dynam|gen)|genetic|filogen|phylog|diversidad|diversity|abundan|distribucion|distribution|ambient|environment|contamin|pollut|clima|climat|huracan|hurricane|sismic|seismic|geolog|geofis|geophys|geoquim|geochem|tecton|falla|fault|cuenca|basin|sediment|acuifer|aquifer|hidrol|hydrol|agua|water|suelo|soil|erosion|conserv|reserva de la bio|biosphere|area natural|sustentab|sostenib|sustainab|vulnerab|bosque|forest|cultivo de|acuicult|reptil|anfib|insect|mamifer|mammal|murcielag|\bbats?\b|parasit|bacteri|microb|crecimiento de|reproduc|new record|nuevo registro|paleo|isotop|volcan|inundac|flood|mesozo|cretac|jurass|miocen|pliocen|pleistocen|paleomag|remagnet|\balga|alginat|botan|rocky|rocoso''')


MED = re.compile(r'preeclamp|eclampsia|obstetr|gestante|embaraz|\bfetal|psicomotor|endouterin|maternas?\b.*(complic|mortal)|(complicaciones|mortalidad) materna|cirugia|derechohabiente')


def natural(nt, clave):
    if MED.search(nt) and not re.search(r'tortuga|lobo marino|delfin|ballena|manati|tiburon|\braya|\bpe(z|ces)\b|murciel', nt):
        return False   # tesis de medicina: el hospital es el que lleva el nombre del lugar
    t = PROPIOS.sub(' ', nt)
    fuerte = any(x[1].search(t) for x in TEMAS[:5])
    n, s = len(set(NAT.findall(t))), len(set(SOC.findall(t)))
    if fuerte:
        n += 2
    if n or s:
        return n > s or (n == s and fuerte)
    return clave in ('CICESE', 'IPN', 'IPN2', 'CICY', 'CIBNOR', 'ECOSUR', 'INECOL', 'CROSSREF')


# sedes: si solo aparecen en el resumen suelen ser el lugar de edición, no el de estudio
SEDES = {'UABC': ('Ensenada', 'Tijuana'), 'UQROO': ('Cancún', 'Cozumel', 'Bahía de Chetumal'), 'UAT': ('Tampico',),
         'UV': ('Coatzacoalcos', 'Tuxpan'), 'COLEF': ('Tijuana',), 'TECNM': ('Tijuana', 'Ensenada', 'Cancún', 'Acapulco'), 'CICESE': ('Ensenada',), 'ECOSUR': ('Bahía de Chetumal',), 'CIAD': ('Guaymas', 'Mazatlán'),
         'UMAR': ('Puerto Ángel', 'Huatulco', 'Puerto Escondido')}


def personas(v):
    v = [re.sub(r'^\s*(?:co-?)?(?:asesora?|directora?|tutora?)(?:\(a\))?\s*:\s*', '', limpio(x), flags=re.I) for x in v]
    v = [x for x in v if re.search(r'[^\W\d_]{2}', x) and 'http' not in x]
    return '; '.join(x.title() if x.isupper() else x for x in v[:3])[:160]


O, D = '{http://www.openarchives.org/OAI/2.0/}', '{http://purl.org/dc/elements/1.1/}'


def N(s):
    s = unicodedata.normalize('NFD', s or '')
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn').lower().replace('\u2019', "'")
    return re.sub(r'\s+', ' ', s)


def patron(v):
    return re.compile('|'.join(r'(?<!\w)' + re.escape(N(x)) + r'(?!\w)' for x in v.split(';')))


P = [(l.split('|')[0], patron(l.split('|')[3])) for l in LUGARES.split('\n')]
R = [(l.split('|')[0], patron(l.split('|')[2])) for l in REGIONES.split('\n')]
# 'Yucatan' o 'Quintana Roo' a secas tambien son tierra adentro: cuentan como region solo si el titulo es marino o costero
MARINO = re.compile(r'''marin|costa|coster|oleaje|playa|oceano|\bmar\b|arrecif|\breefs?\b|coral|mangl|mangrove|seagrass|sargaz|sargass|macroalga|pesquer|pescador|fisher|pulpo|octopus|\bmero\b|epinephel|pargo|lutjan|langosta|panulirus|lobster|pepino de mar|tiburon|shark|tursiops|delfin|dolphin|manati|manatee|tortuga|sea turtle|chelonia|eretmochelys|caretta|limulus|plataforma|\bshelf\b''')
AMPLIAS = [('Península de Yucatán', re.compile(r'\byucatan\b')),
           ('Caribe mexicano', re.compile(r'\bquintana roo\b|arrecifal mesoamericano|mesoamerican (?:barrier )?reef'))]


def regiones(nt, s1=()):
    # s1: sitios ya reconocidos; con un sitio concreto no hace falta la region amplia
    r = [i for i, p in enumerate(R) if p[1].search(nt)]
    if not s1 and MARINO.search(nt):
        r += [i for i, p in enumerate(R) for n, x in AMPLIAS if n == p[0] and i not in r and x.search(nt)]
    return sorted(r)


class ErrorOAI(Exception):
    pass


VIVAS = {}


def base_de(clave):
    dirs = REPOS[clave][0].split()
    if clave not in VIVAS:
        VIVAS[clave] = dirs[0]
        for d in dirs if len(dirs) > 1 else []:
            try:
                if pedir(d, intentos=1, verb='Identify').find('.//' + O + 'repositoryName') is not None:
                    VIVAS[clave] = d
                    break
            except (RuntimeError, ErrorOAI):
                pass
    return VIVAS[clave]


def pedir(base, intentos=5, **q):
    url = base + '?' + urllib.parse.urlencode(q)
    error = ''
    for k in range(intentos):
        r = subprocess.run(['curl', '-sSL', '--fail', '--compressed', '--http1.1', '--connect-timeout', '20', '--max-time', '300', '-A',
                            'punto-en-poligono/' + VERSION, url], capture_output=True)
        if r.returncode == 0:
            txt = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', r.stdout.decode('utf-8', 'replace'))
            try:
                x = ET.fromstring(txt)
            except ET.ParseError as e:
                error = 'respuesta que no es XML válido (%s)' % e
            else:
                e = x.find(O + 'error')
                if e is not None:
                    raise ErrorOAI(e.get('code') or 'error')
                return x
        else:
            error = r.stderr.decode('utf-8', 'replace').strip()
        if k < intentos - 1:
            time.sleep(4 * (k + 1))
    raise RuntimeError(error)


def colecciones(base, rx):
    out, tok = {}, None
    while True:
        x = pedir(base, verb='ListSets', **({'resumptionToken': tok} if tok else {}))
        for s in x.iter(O + 'set'):
            n = (s.findtext(O + 'setName') or '').strip()
            if re.search(rx, n, re.I):
                out[s.findtext(O + 'setSpec')] = n
        tok = (x.findtext('.//' + O + 'resumptionToken') or '').strip()
        if not tok:
            return out
        time.sleep(PAUSA)


def leer(rec):
    c = rec.find(O + 'header')
    if c is None or c.get('status') == 'deleted':
        return None
    g = lambda t: [e.text.strip() for e in rec.iter(D + t) if e.text and e.text.strip()]
    # algunos repositorios guardan 1969-12-31 o 1970-01-01 cuando no hay fecha
    a = [int(m.group()) for d in g('date') if d[:10] not in ('1969-12-31', '1970-01-01', '1969', '1970') for m in [re.match(r'(1[89]|20)\d\d', d)] if m]
    ids = g('identifier')
    url = next((i for i in ids if '/handle/' in i and i.startswith('http')), next((i for i in ids if i.startswith('http')), ''))
    if not url:   # algunos solo dan el DOI, sin enlace
        m = next((m for m in (re.search(r'\b10\.\d{4,9}/\S+', i) for i in ids) if m), None)
        url = 'https://doi.org/' + m.group() if m else ''
    return dict(id=c.findtext(O + 'identifier'), t=g('title'), a=g('creator'), y=min(a) if a else None,
                d=' '.join(g('description') + g('coverage')), c=g('contributor'), k=g('type'), u=url)


def partir(s):
    # divide una petición demasiado grande en dos periodos: 'coleccion|desde|hasta'
    c, a, b = (s.split('|') + ['', ''])[:3]
    a = datetime.date(*map(int, a.split('-'))) if a else datetime.date(*map(int, (DESDE or '2005-01-01').split('-')))
    b = datetime.date(*map(int, b.split('-'))) if b else datetime.date.today() + datetime.timedelta(1)
    if a >= b:
        return None
    m = a + (b - a) // 2
    return ['%s|%s|%s' % (c, a, m), '%s|%s|%s' % (c, m + datetime.timedelta(1), b)]


def cosechar(clave, saltar=False):
    base, rx = base_de(clave), REPOS[clave][1]
    AVANCE.mkdir(exist_ok=True)
    fe, fr = AVANCE / (clave + '_estado.json'), AVANCE / (clave + '.jsonl')
    est = json.loads(fe.read_text()) if fe.exists() else {'sets': None, 'i': 0, 'tok': None, 'n': 0}
    huecos, seguidos = est.setdefault('huecos', []), 0
    if rx and est['sets'] == [''] and not est['n'] and not est['tok']:
        est['sets'] = None   # antes se pedía completo y no llegó nada
    if est['sets'] is None:
        est['sets'] = sorted(colecciones(base, rx)) if rx else ['']
        if not est['sets']:
            print('  %s: no encontré esas colecciones por nombre; recorro todo el repositorio.' % clave)
            est['sets'] = ['']
        fe.write_text(json.dumps(est))
    elif rx and est.get('rx') != rx and est['sets'] != ['']:
        nuevas = sorted(set(colecciones(base, rx)) - set(est['sets']))
        if nuevas:
            print('  %s: agrego %d colecciones nuevas.' % (clave, len(nuevas)))
            est['sets'] += nuevas
    est['rx'] = rx
    fe.write_text(json.dumps(est))
    while est['i'] < len(est['sets']):
        s = est['sets'][est['i']]
        if est['tok']:
            q = {'resumptionToken': est['tok']}
        else:
            q = dict({'metadataPrefix': 'oai_dc'}, **({'set': s.split('|')[0]} if s.split('|')[0] else {}))
            if DESDE and '|' not in s:
                q['from'] = DESDE
            if '|' in s:
                q['from'], q['until'] = s.split('|')[1:]
        try:
            x = pedir(base, intentos=2 if clave in ('CIBNOR', 'ECOSUR', 'CIAD', 'INECOL') else 5, verb='ListRecords', **q)
            seguidos = 0
        except RuntimeError as e:
            dos = partir(s) if clave in ('CIBNOR', 'ECOSUR', 'CIAD', 'INECOL') and not est['tok'] and re.search(r'\((?:18|28|56|92)\)|XML', str(e)) else None
            if dos:
                print('\n  %s: respuesta demasiado grande; la pido en dos periodos.' % clave)
                est['sets'][est['i']:est['i'] + 1] = dos
                fe.write_text(json.dumps(est))
                continue
            m = re.match(r'(.*/)(\d+)$', est['tok'] or '')
            if not (saltar and m):
                raise RuntimeError('%s (se detuvo en el bloque %s; llevaba %d registros)' % (e, est['tok'] or 'inicial', est['n']))
            if seguidos == 5:
                raise RuntimeError('cinco bloques seguidos con falla: el servidor parece caído. Intenta más tarde.')
            seguidos += 1
            huecos.append(est['tok'])
            est['tok'] = m.group(1) + str(int(m.group(2)) + 100)
            fe.write_text(json.dumps(est))
            print('\n  %s: salto el bloque %s.' % (clave, m.group(2)))
            continue
        except ErrorOAI as e:
            if str(e) == 'badResumptionToken' and seguidos:
                est['tok'] = None
                est['i'] += 1
                seguidos = 0
                fe.write_text(json.dumps(est))
                continue
            if str(e) == 'badResumptionToken' and est['tok']:
                print('  %s: caducó el marcador; repito esta colección desde el inicio.' % clave)
                est['tok'] = None
                fe.write_text(json.dumps(est))
                continue
            if str(e) != 'noRecordsMatch':
                raise RuntimeError('el repositorio respondió ' + str(e))
            x = None
        tok = ''
        if x is not None:
            v = [r for r in map(leer, x.iter(O + 'record')) if r]
            with fr.open('a', encoding='utf-8') as f:
                for r in v:
                    f.write(json.dumps(r, ensure_ascii=False) + '\n')
            est['n'] += len(v)
            e = x.find('.//' + O + 'resumptionToken')
            tok = (e.text or '').strip() if e is not None else ''
            tot = e.get('completeListSize') if e is not None else None
            print('\r  %s: %d registros%s   ' % (clave, est['n'], ' (colección de %s)' % tot if tot else ''), end='', flush=True)
        est['tok'] = tok or None
        if not tok:
            est['i'] += 1
        fe.write_text(json.dumps(est))
        time.sleep(PAUSA)
    print('\r  %s: %d registros, completo%s.          ' % (clave, est['n'], ' con %d bloques saltados' % len(huecos) if huecos else ''))


def limpio(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', html.unescape(s or '')))).strip()


def clase(k):
    k = N(' '.join(k))
    if re.search('thesis|tesis|tesina', k):
        return 'Tesis'
    return 'Capítulo' if 'bookpart' in k or 'capitulo' in k else 'Libro' if 'book' in k or 'libro' in k else 'Artículo' if 'article' in k or 'articulo' in k else 'Otro'


def ubicar():
    alguno = re.compile('|'.join(p[1].pattern for p in P + R))
    print('\nUbicando los registros descargados…')
    dudoso = lambda i, t: (P[i][0] == 'Tuxpan' and re.search(r'jalisco|\bjal\b|nayarit|michoac|ixcuintla|wixa', t)) or (P[i][0].startswith('Manzanillo') and 'rosa morada' in t)
    filas, res, notas = {}, collections.OrderedDict(), []
    for c in REPOS:
        f = AVANCE / (c + '.jsonl')
        if not f.exists():
            continue
        vistos, tesis, dentro = set(), 0, 0
        for l in f.open(encoding='utf-8'):
            r = json.loads(l)
            if r['id'] in vistos or not r['t']:
                continue
            vistos.add(r['id'])
            if c == 'UJAT' and r['y'] == 2018 and not r['a']:
                r['y'] = None   # captura masiva de 2018: es la fecha de carga, no la de publicación
            # la UMAR anota al director entre los autores: "Apellido, Nombre (Director de tesis)"
            dirs = [x for x in r['a'] if re.search(r'\(\s*(co-?\s?)?(director|asesor|tutor)', x, re.I)]
            if dirs:
                r['a'] = [x for x in r['a'] if x not in dirs]
                r['c'] = [re.sub(r'\s*\([^)]*\)?', '', x) for x in dirs] + r.get('c', [])
            t, k = [limpio(x) for x in r['t']], clase(r['k'])
            tesis += k == 'Tesis' or (c == 'UABC' and not r['k'])
            if len(vistos) % 500 == 0:
                print('\r  %s: %d revisados   ' % (c, len(vistos)), end='', flush=True)
            nt, nd = N(' | '.join(t)), N(limpio(r['d']))
            # el nombre del centro no es un sitio de estudio
            nd = re.sub(r'educacion superior de ensenada(, (baja california|b\.? ?c\.?))?', ' ', nd)
            if not (alguno.search(nt) or alguno.search(nd)):
                continue
            if FUERA.search(nt) and 'mexic' not in nt:
                continue
            s1 = [i for i, p in enumerate(P) if p[1].search(nt)]
            s2 = [i for i, p in enumerate(P) if i not in s1 and p[1].search(nd)]
            if c == 'UDEG' and 'veracruz' not in nt + nd:   # en la UdeG, Tuxpan es Jalisco o Nayarit
                s1, s2 = [i for i in s1 if P[i][0] != 'Tuxpan'], [i for i in s2 if P[i][0] != 'Tuxpan']
            s1 = [i for i in s1 if not dudoso(i, nt)]
            am = natural(nt, c)
            if c == 'UABC' or not am:
                s2 = [i for i in s2 if not P[i][0].startswith(SEDES.get(c, ('\0',)))]
            if c == 'UABC' and k == 'Otro' and not r['k']:
                k = 'Tesis probable'   # la UABC no declara el tipo
            g = regiones(nt, s1)
            if not (s1 or s2 or g):
                continue
            te = [i for i, x in enumerate(TEMAS) if x[1].search(PROPIOS.sub(' ', nt))] or [i for i, x in enumerate(TEMAS) if x[1].search(PROPIOS.sub(' ', nd))][:3]
            a = [limpio(x) for x in r['a']]
            au = 'Sin autor registrado' if not a else a[0] if len(a) == 1 else ' y '.join(a) if len(a) == 2 else a[0] + ' et al.'
            ti = t[0][:300]
            filas[re.sub(r'\W', '', N(t[0]))[:90] + str(r['y'])] = [ti.capitalize() if ti.isupper() else ti, au, r['y'], 'Repositorio ' + c, r['u'], s1, s2, te, k, g, personas(r.get('c', [])) if k.startswith('Tesis') else '', int(am)]
            dentro += 1
        res[c] = (len(vistos), tesis, dentro)
        print('\r  %s: %d revisados, listo.   ' % (c, len(vistos)))
        fe = AVANCE / (c + '_estado.json')
        e = json.loads(fe.read_text()) if fe.exists() else {}
        falta = e.get('sets') is None or e.get('i', 0) < len(e['sets'])
        if falta or e.get('huecos'):
            notas.append('- %s: %s%s' % (c, 'cosecha incompleta. ' if falta else '', 'Bloques saltados: ' + ', '.join(e['huecos']) if e.get('huecos') else ''))
    SALIDA.mkdir(exist_ok=True)
    v = sorted(filas.values(), key=lambda r: -(r[2] or 0))
    (SALIDA / 'tesis_ubicadas.json').write_text('[\n' + ',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in v) + '\n]', encoding='utf-8')
    m = ['# Cosecha de tesis', '', 'Versión %s, %s' % (VERSION, time.strftime('%Y-%m-%d %H:%M')), '',
         '| Repositorio | Registros | Tesis | Con lugar reconocido |', '|---|---|---|---|']
    m += ['| %s | %d | %d | %d |' % ((c,) + x) for c, x in res.items()]
    m += ['', 'Registros distintos con lugar reconocido: **%d**' % len(v), ''] + notas + ['']
    (SALIDA / 'resumen.md').write_text('\n'.join(m), encoding='utf-8')
    print('\n' + '\n'.join(m[4:]) + '\nListo: ' + str(SALIDA / 'tesis_ubicadas.json'))


def main():
    a = argparse.ArgumentParser(description='Cosecha de tesis para MapsAntecedentes')
    a.add_argument('--version', action='version', version='cosecha_tesis ' + VERSION)
    a.add_argument('--probar', action='store_true', help='comprueba los repositorios')
    a.add_argument('--colecciones', default='', help='guarda la lista de colecciones de esas claves')
    a.add_argument('--saltar', action='store_true', help='salta los bloques que el servidor no puede entregar')
    a.add_argument('--ubicar', action='store_true', help='vuelve a ubicar lo ya descargado')
    a.add_argument('--solo', default='', help='claves separadas por coma: ' + ','.join(REPOS))
    o = a.parse_args()
    if o.colecciones:
        SALIDA.mkdir(exist_ok=True)
        for c in o.colecciones.upper().split(','):
            try:
                v = colecciones(base_de(c), '')
            except (KeyError, RuntimeError, ErrorOAI) as e:
                print('  FALLA %s %s' % (c, e))
                continue
            si = {k for k, n in v.items() if REPOS[c][1] and re.search(REPOS[c][1], n, re.I)}
            (SALIDA / ('colecciones_%s.txt' % c)).write_text('\n'.join('%s\t%s\t%s' % ('X' if k in si else '', k, n) for k, n in v.items()), encoding='utf-8')
            print('  OK    %s: %d colecciones, %d elegidas' % (c, len(v), len(si)))
        return
    if o.ubicar:
        return ubicar()
    claves = [c.strip().upper() for c in o.solo.split(',') if c.strip()] or list(REPOS)
    mal = [c for c in claves if c not in REPOS]
    if mal:
        sys.exit('No conozco: %s. Opciones: %s' % (', '.join(mal), ', '.join(REPOS)))
    fallas = []
    for c in claves:
        try:
            if o.probar:
                x = pedir(base_de(c), intentos=1, verb='Identify')
                n = x.findtext('.//' + O + 'repositoryName')
                if not n:
                    raise RuntimeError('responde, pero no es un servicio OAI-PMH')
                cs = colecciones(base_de(c), REPOS[c][1]) if REPOS[c][1] else None
                print('  OK    %-7s %s%s' % (c, ' '.join(n.split()), '' if cs is None else ' | colecciones: %d' % len(cs)))
            else:
                cosechar(c, o.saltar)
        except (RuntimeError, ErrorOAI) as e:
            fallas.append(c)
            print('\n  FALLA %-7s %s' % (c, e))
    if not o.probar:
        ubicar()
    if fallas:
        print('\nCon fallas: %s. %s' % (', '.join(fallas), 'Los demás se pueden cosechar con --solo.' if o.probar else 'Repite el mismo comando para continuar; si se detiene en el mismo bloque, agrega --saltar.'))


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        sys.exit('\nDetenido. Repite el mismo comando para continuar.')
