# Auditoría: refresco de documentos de expedientes PLACSP

**Fecha:** 04/12/2026  
**Rama de trabajo:** `fase-1/telemetria-historico`  
**Alcance:** solo lectura de MAIN y pruebas aisladas en esta rama. No se modificó MAIN ni ningún checkpoint del histórico.

## Caso reproducido: Coín, expediente 4835/2026

- Identificador PLACSP: `20716093`.
- Objeto: construcción del puente sobre el río Pereilas.
- En la base de MAIN, el expediente sí está capturado, con importe de 3.796.334,26 €, municipio Coín y última actualización ATOM `2026-11-30T13:43:24.397+01:00`.
- La lista `dc` de MAIN contiene 17 documentos, pero no contiene «Convocatoria mesa de contratación sesión 3».
- La ficha oficial de PLACSP consultada el 04/12/2026 muestra la fila **03/12/2026 14:49:24 | Convocatoria mesa de contratación sesión 3** y un enlace directo `GetDocumentByIdServlet`.

## Causa técnica

1. `scripts/actualizar.py` obtiene los documentos de los nodos CODICE/ATOM incluidos en cada entrada del feed.
2. El acumulador sustituye el registro cuando llega una entrada con `updated` igual o posterior a la guardada.
3. No existe una consulta periódica independiente a la ficha de detalle para refrescar `dc`.
4. `scripts/enriquecer.py` consulta la ficha para extraer texto del anuncio y los PDF, pero no reconstruye ni actualiza la lista de documentos de la ficha.

Por tanto, si PLACSP añade documentos a la ficha sin emitir una nueva entrada ATOM con una fecha `updated` posterior, LICITAPUB conserva una lista de documentos antigua aunque el expediente esté correctamente capturado.

## Corrección preparada

Se añade `scripts/refrescar_documentos.py`, que:

- Consulta la ficha oficial de los expedientes activos/en evaluación/adjudicados.
- Extrae las filas documentales fechadas y sus enlaces directos.
- Añade los documentos nuevos sin borrar los ya guardados.
- Evita duplicados por nombre normalizado.
- Guarda `docs_refrescados_en` y `docs_refresco_fuente` para controlar la cadencia.
- Permite prueba dirigida con `--id` y simulación sin escritura con `--dry-run`.

Se añade `.github/workflows/refrescar-documentos.yml` para ejecutarlo tres veces al día, con lotes de 40 expedientes y una cadencia de revisión de 7 días. El workflow queda en esta rama y solo ejecuta su job cuando la referencia es `main`; no se activa desde esta rama.

## Validación

- La suite existente y las pruebas añadidas para el parser/deduplicación pasan en GitHub Actions.
- La validación final descargó una copia temporal de `data/obras.json` desde MAIN.
- Ejecutó el refresco del expediente `20716093` sobre `/tmp/obras-main.json`, nunca sobre MAIN.
- El proceso encontró 16 filas documentales oficiales y añadió 6 documentos ausentes en esa copia temporal, entre ellos «Convocatoria mesa de contratación sesión 3».
- Una comprobación posterior confirmó que el título de la sesión 3 estaba presente en `dc`.

## Estado y límites

- **MAIN no se ha modificado.**
- **No se ha reiniciado ni alterado la descarga histórica ni sus checkpoints.**
- El expediente Pereilas ya estaba capturado; el fallo reproducido afecta al refresco de documentos, no a la detección del expediente.
- La corrección queda preparada y validada en `fase-1/telemetria-historico`, pendiente de revisión/merge para que el workflow programado entre en producción.
