# MapsAntecedentes

Mapa para buscar antecedentes por lugar: se dibuja un polígono sobre las costas y mares de México y aparecen los artículos y tesis hechos ahí, con filtros por ámbito, tema, tipo y año, y exportación a BibTeX y CSV.

## Fuentes

- Crossref: trabajos con DOI.
- Repositorios institucionales (OAI-PMH): CICESE, IPN (CICIMAR y CIIDIR), UABC, UdeG (CUCBA y CUCosta), UV, UQROO, COLEF, UAT, UNAM (tesis), ECOSUR, CIAD, INECOL, UJAT, IMTA, Cinvestav Mérida, UAM (Iztapalapa, Xochimilco y Azcapotzalco), CICY, tesis de la UMAR publicadas en SIGALT, CIBNOR y TecNM (los dos últimos, incompletos).
- Pendientes: UAGro, UAS, UNACH, UNICACH, el resto de la UMAR y EPOMEX.

## Cómo se ubica cada trabajo

Por el nombre del lugar. Si aparece en el título, el trabajo se coloca en ese sitio. Si solo aparece en el resumen, queda como «Posible». Si el título nombra una región amplia, queda como «Regional». Las coordenadas son centros aproximados de cada sitio, no las estaciones de muestreo. Un trabajo que no nombra su lugar no aparece.

El ámbito (naturaleza y ambiente, o sociedad, salud y otros) se asigna por palabras del título y puede fallar. «Tesis probable» son trabajos de la UABC, que no declara el tipo de documento.

## Actualización

El día 2 de cada mes, GitHub Actions busca lo nuevo en todas las fuentes, lo agrega a `sitio/articulos.json` y deja un resumen en `novedades/`. Netlify publica el cambio. También se puede correr a mano en la pestaña Actions, «Actualizar el mapa», «Run workflow».

Para agregar una cosecha hecha en otra computadora:

```bash
python3 actualizar/actualizar.py --importar salida/tesis_ubicadas.json
```

Hay repositorios que no permiten la consulta automática, como el del Cinvestav. Sus listados se guardan desde el navegador y se convierten así:

```bash
python3 actualizar/listado_dspace.py CINVESTAV https://repositorio.cinvestav.mx pagina1.html pagina2.html > filas.json
python3 actualizar/actualizar.py --importar filas.json
```

## Carpetas

| Carpeta | Contenido |
|---|---|
| `sitio/` | La página y sus datos; es lo que publica Netlify |
| `actualizar/` | Cosecha, depuración y actualización (Python 3.8+ y curl, sin instalar nada) |
| `novedades/` | Resumen de cada actualización |

Las tesis de la UNAM se obtienen de su servicio OAI-PMH, conforme a sus términos de uso. Cita: Dirección General de Repositorios Universitarios, UNAM. 2019. *Sitio Web Repositorio Institucional UNAM*. México. Disponible en https://repositorio.unam.mx. Los metadatos de la UNAM no pueden usarse con fines comerciales.

Los metadatos provienen de fuentes abiertas y pertenecen a sus autores e instituciones. El código tiene licencia MIT.

## Búsqueda por palabras

La página reconoce singular, plural y género, y suma sinónimos en español e inglés desde `sitio/glosario.json`. Cada renglón es un grupo de términos equivalentes; se puede editar a mano. Las palabras entre comillas se buscan tal cual.
