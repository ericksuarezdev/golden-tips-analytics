# Golden Data · fuentes complementarias (2026-12-26, Colombia)

## Qué se incorpora

| Fuente | Datos | Derechos / límites |
|---|---|---|
| SportScore | NBA, Premier League, La Liga; fichas, resultados, box scores NBA parciales | [Términos específicos del API](https://sportscore.com/developers/terms/) (25/12/2026): gratuito, ~10.000 consultas por IP/día, caché y productos de análisis comercial con enlace visible en cada superficie, no reventa o redistribución de feed. Se usa caché acotada, no histórico permanente ni multimedia. |
| OpenLigaDB | Bundesliga y 2. Bundesliga 2026-27, resultados reglamentarios y calendario | [ODbL 1.0](https://www.openligadb.de/en/license), [condiciones](https://www.openligadb.de/en/terms-of-use), [API](https://api.openligadb.de/index.html). Atribución obligatoria; datos separados, sin republicar base modificada ni fotos/escudos. |
| Archivo existente OpenFootball, FiveThirtyEight, Wikipedia | Históricos del archivo con sus propias atribuciones | No se modifican ni se mezclan con los datos de las nuevas fuentes. |
| The Odds API | Comparador de mercados existente | Sin cambios de alcance o licencias, y sin cuotas inventadas. |

Big Balls Sports Data y DunkAPI/StrikerAPI/SportsDataHQ necesitan clave y pruebas de cobertura/licencia concreta. No están activados. La API SportScore puede incluir odds pero **no** se incorporan: formatos, frescura y derechos específicos requieren validación.

## Operación

- Se guardan snapshots normalizados por proveedor/ámbito en claves fijas `gd-supplemental-v1-*` de la tabla privada `model_cache`, incluyendo claves de intentos separadas. La función no requiere DDL en PostgreSQL: el usuario de Jornada posee solo SELECT/INSERT/UPDATE. Se vacía contenido vencido en su propia clave al refrescar. PostgreSQL existente si `GOLDEN_SUPPLEMENTAL_DB`, `GOLDEN_DAY_DATABASE_URL` o `DATABASE_URL` está configurada; de otro modo, SQLite temporal. Nunca se escribe en el laboratorio.
- TTL 36h, intento máximo cada 6h por ámbito, revisión en segundo plano al visitar Jornada/Golden Data y durante la actualización diaria del archivo. Render free puede suspenderse por inactividad: no se promete ejecución 24/7.
- SportScore: hasta 30 equipos NBA o 24 fútbol, ventana de 15 días hacia adelante y de 15 días hacia atrás en fútbol o 90 en NBA, hasta 75 box scores NBA por intento, consultas públicas por fecha UTC (91 días, sin ampliar a histórico de pago), priorización de IDs nativos, rotación de intentos faltantes para no repetir siempre un slug fallido, reutilización de box exactos dentro de la caché. El detalle de un slug puede corresponder a otro encuentro: se verifica fecha, equipo, estado, marcador e ID nativo si se conoce. Se registran días consultados y previstos; una fecha o liga incorrecta se rechaza. No se conserva información de transporte ni se amplía TTL de 36 h. Validar liga, local/visitante, tiempo, marcador y suma de puntos; rechazar conflictos entre duplicados y detalles con fecha distinta. El histórico completo no está garantizado.
- OpenLigaDB: una consulta de la temporada en curso al refrescar (temporada anual que comienza en julio); 36h caché, solo resultado tras 90 min y calendario. Datos aislados, sin exportación pública.
- Publicación: `/datos/?liga=nba|epl|laliga|bundesliga` es una página HTML, sin endpoints de volcado masivo ni odds brutas. Golden Players calcula L5 **observados** con tamaño de muestra, excluye DNP y no convierte ausencia en cero. Jornada usa fallback por fase vacía para no duplicar partidos entre APIs.
- Control: `GOLDEN_SUPPLEMENTAL=0` desactiva red y visualización. El acceso en línea se activa al estar en Render con el flag habilitado.
- CLI manual (ambiente local controlado): `python -m golden_data.multi_source --database /ruta/db --scope all`. Solo escribe la cache autorizada.
- No se incluyen respuestas de proveedores ni credenciales en GitHub.

## Primera prueba real

Captura local, 26/12/2026 21:49–21:51 hora Colombia. Verificación de estructura, identidad y aritmética, no verificación independiente de cada resultado.

| Ámbito | Partidos | Finalizados | Equipos consultados | Box scores completos |
|---|---:|---:|---:|---:|
| NBA | 227 | 107 | 30/30 | 43 |
| Premier League | 60 | 27 | 20/20 | — |
| La Liga | 38 | 19 | 20/20 | — |
| Bundesliga | 306 | 126 | temporada completa devuelta | — |

942 observaciones jugador-partido de NBA (392 combinaciones jugador/equipo). Total 631 partidos (ventanas distintas; no equivale a temporada completa de NBA o de las ligas inglesas/españolas). Se verificaron HTTP 200 de las cuatro vistas renderizadas con la caché real y 404 de ámbito inválido. No se copian estos registros al repositorio.

## Pendientes

- Ejecutar CI del candidato y verificar despliegue Render con datos PostgreSQL.
- Confirmar derechos y conservación de historial permanente SportScore antes de ampliar retención.
- Verificar cobertura independiente de cuotas, props de mercado, lesiones y estadísticas avanzadas. Falta clave de otros proveedores; no asumir datos gratuitos de producción.


## Auditoría NBA · 2027-01-01

- [API pública de baloncesto](https://sportscore.com/developers/basketball-api/): la prueba directa de `fixtures` del 22-oct-2026 devolvió 7 finales NBA. El detalle por slug Memphis/Utah devolvió un partido del 27-oct, no el del 22-oct; es imprescindible exigir identidad/fecha/marcador. Los datos siguen en caché temporal con crédito, nunca se archivan como históricos indefinidos ni se cuentan como cobertura persistente.
- [Big Balls Sports Data](https://bigballsdata.com/nba-api), [documentación individual](https://bigballsdata.com/docs/nba-player-stats), [términos](https://bigballsdata.com/legal/terms), [precios](https://bigballsdata.com/pricing): permite guardar datos y usarlos en modelos incluso en Free; 1.000 llamadas/día, un deporte, clave requerida, histórico anterior a la temporada actual sujeto a plan. Candidato a verificar con una clave autorizada de baloncesto; no está conectado, no asumir acceso a box históricos ni activar plan pago.
- [NBA Game Logs en Hugging Face](https://huggingface.co/datasets/cbratkovics/nba-game-logs): declara 26.158 filas 2024-25, 26.648 2025-26 y 10.838 2026-27 al 30-dic, pero deriva de NBA.com y su etiqueta CC0 cubre sólo el embalaje de la descarga Kaggle. [Términos NBA](https://www.nba.com/termsofuse), sección 9: restringen apuestas y bases exhaustivas actualizadas. No importar al proyecto de análisis personal de apuestas sin permiso pertinente.
- [Muestra DunkAPI 2025-26](https://huggingface.co/datasets/sportsdatahq/basketball-nba-wnba-ncaa-2025-26/blob/main/DATA-LICENSE.md): licencia de uso personal/modelos con crédito. Los registros `players` son agregados de temporada, no se deben convertir en partidos individuales ni computar como tendencias L5/L10/L20.
