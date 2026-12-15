# Mapa de fuentes para la captación de obras en Andalucía

**Rama:** `fase-2/auditoria-captacion`  
**Estado:** inventario inicial; cobertura pendiente de contraste con el escaneo independiente.  
**Regla de seguridad:** este documento no modifica `data/obras.json`, checkpoints ni el capturador de producción.

## Fuentes ya consultadas por LICITAPUB

| Fuente | Endpoint | Cobertura conocida |
|---|---|---|
| PLACSP - perfiles alojados | `https://contrataciondelestado.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom` | Perfiles de contratante alojados directamente en la Plataforma estatal. |
| PLACSP - plataformas agregadas | `https://contrataciondelestado.es/sindicacion/sindicacion_1044/PlataformasAgregadasSinMenores.atom` | Publicaciones agregadas desde plataformas externas, sin contratos menores. |

Ambos endpoints son los que utiliza actualmente `scripts/actualizar.py`. La auditoría independiente recorre sus páginas ATOM desde la fecha de corte y compara las entradas válidas con la base actual.

## Fuentes autonómicas y cobertura local

La documentación oficial distingue entre perfiles alojados en PLACSP y perfiles alojados en plataformas propias de una comunidad autónoma. En el caso de las administraciones locales, pueden adherirse a PLACSP o a la plataforma autonómica disponible. Cuando se utiliza una plataforma propia, la información se comunica a PLACSP mediante mecanismos de agregación, con un conjunto reducido de datos.

La Junta de Andalucía mantiene una Plataforma de Contratación propia con buscadores de licitaciones, adjudicaciones, formalizaciones, anulaciones y otros estados:

- Plataforma de Contratación de la Junta: https://www.juntadeandalucia.es/contratacion/document/MainMenuProfile.action
- Buscador de licitaciones: https://www.juntadeandalucia.es/contratacion/document/ContractNoticeSearch.action
- Información general de contratación de la Junta: https://www.juntadeandalucia.es/servicios/licitaciones-contratos.html

## Consecuencias para el nuevo motor

1. No basta con afirmar que se cubren todos los ayuntamientos por consultar el feed estatal: hay que comprobar qué plataforma utiliza cada órgano y si sus publicaciones llegan al feed agregado.
2. El feed 1044 es imprescindible para detectar publicaciones de plataformas externas, pero el conjunto reducido puede no contener todos los datos necesarios para enriquecer la ficha.
3. Cuando una entrada agregada incluya un enlace oficial externo, el motor debe conservarlo y, si hace falta, consultar la ficha de origen para completar campos y documentos.
4. La incorporación directa de otra plataforma solo se aprobará después de demostrar que aporta expedientes ausentes en ambos feeds, evitando duplicados y dobles conteos.
5. El inventario municipal debe crecer a partir de ausencias comprobadas en la auditoría, no de una lista indiscriminada de portales.

## Fuentes oficiales de referencia

- Punto de Acceso General, publicidad de los procedimientos: https://administracion.gob.es/tu-espacio-europeo/derechos-obligaciones/empresas/contratacion-publica/participar-licitaciones/publicidad
- Especificación del mecanismo de sindicación PLACSP: https://www.hacienda.gob.es/DGPatrimonio/Plataforma_Contratacion/especificacion-sindicacion-1-3.pdf
- Página de contratación pública de la Junta de Andalucía: https://www.juntadeandalucia.es/temas/contratacion-publica/perfiles-licitaciones.html

## Pendiente de validar

- Cuántos expedientes que cumplen los criterios aparecen en los dos feeds y no están en `data/obras.json`.
- Si hay registros de plataformas externas con enlace de origen que no se puedan enriquecer correctamente.
- Qué ayuntamientos u órganos concretos publican fuera de los feeds consultados.
- Si las ausencias son de captura inicial, de actualizaciones posteriores o de datos/documentos de la ficha.

## Riesgo técnico detectado en el planificador actual

En `scripts/actualizar.py`, el presupuesto de páginas por ejecución se comparte entre los feeds, pero se recorren en orden fijo (`perfiles` antes que `agregadas`). Si el primer feed consume las 12 páginas disponibles, el segundo no avanza en esa ejecución. Esto no demuestra por sí solo una pérdida definitiva, pero sí puede retrasar la detección de publicaciones de plataformas agregadas mientras se procesa el primer feed.

La nueva estrategia debe repartir el presupuesto de forma equilibrada entre los feeds pendientes (round-robin), sin borrar ni reiniciar los cursores existentes. La auditoría medirá las ausencias antes de cambiar el capturador.

La propuesta de reparto justo ya está implementada en la copia de trabajo de `scripts/actualizar.py` de esta rama. Mantiene los cursores existentes y alterna una página por feed pendiente; si uno falla, el otro puede seguir avanzando. Sus cinco pruebas unitarias han pasado en GitHub Actions. La validación con feeds reales y copia temporal del histórico queda como siguiente comprobación, antes de cualquier integración.

## Muestra de enlaces presentes en la base actual

En la base consultada (1.860 registros, actualización 04/12/2026) hay 112 expedientes cuyo órgano se clasifica como Junta de Andalucía. De ellos, 74 conservan un enlace de detalle en PLACSP y 38 enlazan directamente con `www.juntadeandalucia.es` (ruta SIREC/Perfil de contratante).

Esto confirma que el motor ya recibe registros procedentes de la plataforma autonómica a través de la sindicación, pero no todos tienen el mismo dominio de detalle. Los 38 enlaces autonómicos deben tratarse como una familia de origen diferenciada para las pruebas de enriquecimiento documental; no se deben descartar ni convertir a enlaces PLACSP por suposición.

## Caso de control positivo

El expediente `4835/2026` de Coín (identificador PLACSP `20716093`, puente sobre el río Pereilas, 3.796.334,26 €) está presente en la base de MAIN. Se usará como control positivo de la auditoría de captación, no como expediente ausente. La ausencia de «Convocatoria mesa de contratación sesión 3» en su lista documental pertenece al problema independiente de refresco documental validado en `fase-1/telemetria-historico`.

En esa misma muestra, los 38 registros con enlace directo a la Junta tienen `dc=[]`; 27 figuran en estados `En plazo`, `En evaluación` o `Adjudicada`. Por tanto, además de la cobertura de expedientes, queda pendiente un extractor documental específico para las fichas SIREC/Junta. El refrescador PLACSP actual no debe darse por válido para ese dominio sin una prueba separada.

## Diagnóstico técnico inicial de fichas SIREC

Se ha probado la consulta HTTP de dos fichas SIREC de la muestra. Ambas responden `HTTP 200` y redirigen desde la ruta antigua `pdc_sirec/.../detalle-licitacion.jsf` a `pdc-front-publico/perfiles-licitaciones/detalle-licitacion?idExpediente=...`. La respuesta HTML contiene unos 79 KB, pero no incluye enlaces de documentos ni formularios en el HTML inicial: la ficha es una aplicación Angular y carga un bundle `main.*.js`.

Conclusión provisional: el extractor documental basado en filas HTML de PLACSP no sirve directamente para estas fichas. El siguiente paso es localizar en el bundle Angular los endpoints JSON/REST que alimentan el detalle y sus documentos; el sondeo automatizado está en marcha.

## API de datos descubierta en el bundle Angular

El bundle público `main.c8676842586948c4.js` revela que la ficha no obtiene sus datos del HTML, sino de un servicio Elasticsearch expuesto bajo:

`https://www.juntadeandalucia.es/haciendayadministracionpublica/apl/pdc-front-publico/elastic/`

Índices y operaciones observados en el código cliente:

- `sirec_pdc_expedientes_details/_search?pretty`: detalle de expediente. La aplicación envía un POST con `{"query":{"match":{"_id":"<idExpediente>"}}}`.
- `sirec_pdc_expedientes/_search?pretty`: índice de expedientes para búsquedas/listados.
- `sirec_pdc_perfiles_contratante_details/_search?pretty`: detalle del perfil de contratante.
- `/feed/rssContratacionPublicaPost` y `/feed/rssContratacionPublica`: generación y descarga de RSS para consultas.
- `/feed/rssPublicadasPost`: generación de RSS de publicaciones.

Esto ofrece una vía mucho más sólida que raspar el HTML. Falta validar la respuesta JSON real y localizar en ella los anuncios/documentos y sus enlaces de descarga; el sondeo de solo lectura está comprobando ahora el endpoint de detalle para dos expedientes conocidos.

### Resultado de la consulta real del API

La consulta POST al índice de detalle ha respondido correctamente (`hits=1`) para ambos expedientes de prueba:

- `CONTR 2026 0000310097` (`idExpediente=1036598`, Huelva): 14 documentos. El más reciente es **«Acta Nº1 de la Mesa de Contratación.PDF»**, publicado el 03/12/2026 a las 13:59:14.
- `CONTR 2025 0000568996` (`idExpediente=935504`, Córdoba): 20 documentos. Entre ellos figura **«Acta de la Mesa de Contratación proponiendo la adjudicación del contrato.PDF»**, publicada el 03/12/2026 a las 14:06:18.

Cada documento trae `id`, `nombre`, `categoria`, `fechaPublicacion`, `estado`, `sha256` y una URL directa `descarga` bajo `pdc_sirec_documentacion/rest/descargar/documento/{id}`. El API también devuelve anuncios y sus PDF bajo `.../descargar/anuncio/{id}`.

Por tanto, el endpoint está verificado en vivo y proporciona los metadatos necesarios para construir un refrescador documental SIREC sin raspar HTML.

### Refrescador SIREC probado en copia temporal

Se ha creado `scripts/refrescar_documentos_sirec.py`. Consulta el índice de detalle, conserva los documentos existentes, añade los documentos activos por URL y marca la fuente como `SIREC`. El formato compacto es compatible con el visor actual de `dc`; las URL se guardan como enlaces absolutos.

GitHub Actions ha superado las 6 pruebas unitarias y una prueba real de extremo a extremo sobre una copia temporal de `data/obras.json`:

- Registro `20870863` / `CONTR 2026 0000310097`.
- API SIREC: 14 documentos.
- Documentos nuevos añadidos a la copia: 14.
- Se comprobó el acta publicada el 03/12/2026.
- Errores: 0.

La base del repositorio y MAIN no se han modificado. La ejecución de producción queda pendiente de integración selectiva y aprobación.

### Índice de búsqueda SIREC

La consulta `match_all` al índice `sirec_pdc_expedientes` ha respondido con **956.947 documentos** y permite ordenar por `fechaPublicacion`. Los registros devuelven campos de búsqueda útiles: `idExpediente`, `numeroExpediente`, `titulo`, `tipoContrato.codigo`, `codigosCpv`, `importeLicitacion`, `valorEstimado`, `fechaPublicacion`, `lugarEjecucion`, `provinciasEjecucion` y `perfilContratante`.

La búsqueda de listado devuelve publicaciones del día en curso. El siguiente paso es validar los filtros Elasticsearch de tipo de contrato, CPV 45, importe, fecha y provincias para que el conector directo recupere solo candidatos de obras andaluzas sin descargar los casi 957.000 registros.

### Impacto medido sobre la base completa (copia temporal)

Al aplicar el refrescador a todos los registros con enlace directo SIREC de la base de MAIN, el proceso seleccionó los 30 expedientes activos (6 adjudicados, 17 en evaluación y 7 en plazo), los procesó todos y añadió **705 documentos nuevos**, sin errores. Los 16 registros restantes con enlace SIREC están en estado resuelto y no se refrescan automáticamente con la política actual.

El total de enlaces directos SIREC en la base es 46; 38 están clasificados como órgano Junta de Andalucía y 8 pertenecen a otros perfiles que también publican en esa plataforma. Todo el resultado se escribió en `/tmp/obras-sirec-test.json` dentro del runner, no en la base del repositorio.

En la ficha de control `CONTR 2026 0000310097`, el tipo aparece como `tipoContrato.codigo="OBRA"` y `tipoContrato.codice="3"`; su CPV es `45247212-9` y la provincia de ejecución es `21` (Huelva). Por tanto, para el conector SIREC el código de obra no es `OBR`, sino `OBRA` (con `codice=3` como equivalencia CODICE).

La respuesta de detalle confirma que `codigosCpv` y `provinciasEjecucion` son arrays de objetos, no arrays de texto: los campos consultables son `codigosCpv.codigo` (por ejemplo `45247212-9`) y `provinciasEjecucion.codigo` (por ejemplo `21` para Huelva). Los filtros sobre el nombre del array padre no son válidos; el sondeo se ha ajustado a las rutas de campo anidadas.

Importante: el índice de listado y el índice de detalle no comparten la misma forma de datos. En el listado, `codigosCpv` y `provinciasEjecucion` son arrays de cadenas (`["45247212-9"]`, `["21"]`); en el detalle son arrays de objetos con `codigo` y `nombre`. El filtro `tipoContrato.codigo="OBRA"` funciona y devuelve 32.337 registros. Los filtros de CPV y la combinación exacta de provincia/importe siguen en validación; no se debe copiar la ruta de campos del índice de detalle al índice de listado.

### Filtros SIREC ya verificados

En el índice de listado funcionan estas consultas:

- `match tipoContrato.codigo=OBRA`: 32.337 resultados.
- `range valorEstimado > 1.000.000`: 613.675 resultados.
- `match provinciasEjecucion=21`: 69.710 resultados.
- Combinación de tipo `OBRA`, importe superior a 1 M€ y provincia Huelva (`21`): 1.405 resultados.
- `query_string codigosCpv:45*`: 32.450 resultados.

El campo `fechaPublicacion` no está respondiendo al filtro `range` probado, así que la fecha mínima 2024 deberá comprobarse localmente en los resultados hasta identificar el campo indexado correcto. El sondeo siguiente mide la consulta combinada por las ocho provincias y comprobará si el CPV 45 añade expedientes que no tengan tipo `OBRA`.

La consulta combinada de control para Huelva (`tipoContrato.codigo=OBRA`, `valorEstimado>1.000.000`, `provinciasEjecucion=21`) devuelve 1.405 expedientes. Esto demuestra que el índice puede filtrarse de forma suficientemente selectiva para hacer una auditoría directa por provincia sin recorrer sus 956.948 registros completos.

La consulta combinada por provincia devuelve estos totales brutos (antes del corte local de fecha y antes de deduplicar expedientes con varias provincias): Almería 2.178; Cádiz 2.391; Córdoba 2.045; Granada 2.615; Huelva 1.405; Jaén 2.363; Málaga 2.998; Sevilla 3.147. La suma de consultas es 19.142 filas; no equivale a expedientes únicos.

### Validación de candidatos ausentes en fichas de detalle

Se han contrastado cuatro candidatos del informe con el API de detalle SIREC. Los cuatro existen y sus campos de tipo, importe y provincia coinciden con el criterio de obras:

- `CONTR 2026 0000048095` (22.191.857,61 €, tipo `OBRA`, estado `EVA/Evaluación`, fecha de publicación 03/12/2026): 14 documentos, incluido un acta de mesa publicada el 03/12/2026.
- `CONTR 2025 0000563714` (6.418.068,60 €, tipo `OBRA`, estado `ADJ/Adjudicado`, fecha 26/11/2026): 44 documentos.
- `CONTR 2021 0000924573` (22.324.385,66 €, tipo `OBRA`, estado `RES/Resuelto`, actualización 03/12/2026): 40 documentos; su plazo terminó en 2022, pero el expediente recibió documentación nueva.
- `CONTR 2024 0000887491` (201.484.140 €, tipo `OBRA`, estado `RES/Resuelto`, actualización 03/12/2026): 898 documentos.

La muestra confirma que el índice de listado identifica tanto licitaciones en evaluación como adjudicadas y expedientes resueltos que reciben nuevas publicaciones. El importador deberá conservar el estado y la fecha de actualización; no debe descartar automáticamente los expedientes por tener un número de contrato de un año anterior.

### Prueba del importador en copia temporal

`scripts/importar_sirec.py` ya ha superado una prueba real con cuatro expedientes ausentes: importó los cuatro, mapeó sus estados y añadió 996 documentos (40, 14, 898 y 44 respectivamente), con cero errores. La salida se escribió únicamente en `/tmp/obras-sirec-import-test.json`; MAIN y la base del repositorio no se modificaron.

El importador conserva el identificador SIREC, el enlace oficial, la clasificación de obra, el importe total, las provincias de ejecución, el estado, el plazo y la documentación. Se ha añadido también el mapeo de lotes desde el detalle SIREC, que se está validando en la siguiente ejecución.

La ficha de detalle SIREC también expone `lotes` con `numeroLote`, `titulo`, `valorEstimado`, CPV y localización propia. El importador ya transforma esos datos al esquema actual `id/t/imp/mun/prov`, sin perder el desglose por lotes.

La auditoría completa ha leído todas las páginas del índice por provincia: 19.142 filas brutas, 721 filas que cumplen localmente fecha/importe/tipo/provincia y 562 expedientes únicos tras deduplicar los que se ejecutan en varias provincias. La paginación quedó completa en las ocho provincias (2–4 páginas por provincia), con cero errores; de esos 562, 42 ya estaban en la base y 520 faltaban.

### Tratamiento de expedientes con varias provincias

Los registros SIREC con varias provincias se mantienen como un único expediente (sin duplicarlos), pero el filtro provincial y la búsqueda consideran todas las provincias de `provincias_ejecucion`. La ficha y el CSV muestran la relación completa. El gráfico reparte el importe por lotes cuando hay desglose; si no, lo distribuye entre las provincias indicadas. Al seleccionar una provincia, el importe completo del expediente se refleja en esa selección.

### Interpretación de los contadores

Los contadores PLACSP de páginas, entradas vistas, coincidencias y expedientes nuevos son acumulados desde la instrumentación del 18/11/2026; no representan el total histórico de la base ni el número de expedientes de SIREC. La interfaz los etiqueta como acumulados y presenta la captura SIREC en un panel separado con detectados, ya existentes y agregados.
