# Golden Data: calidad y captura

La beta personal muestra `/archivo/historial/#calidad`, enlazada desde el centro de análisis y disponible en móvil. El panel consulta las tablas persistentes existentes sin solicitudes a proveedores, permisos nuevos ni escrituras.

- Caché de Jornada: solo metadatos `name, updated` de las seis claves normales (Premier League, La Liga, NBA; marcador y cuota). Si el histórico es de escritura y su lectura no está autorizada, se muestra como no disponible. La fecha de la caché no acredita persistencia histórica ni valida el contenido. No se amplían permisos ni se consulta el contenido.
- Jornada: conteo de observaciones y última captura por clave aprobada de The Odds API, con marcadores y cuotas separados. Incluye Premier League, La Liga, NBA, NFL, NHL, MLB, tenis y tenis de mesa. Una clave con cero observaciones **no** prueba que el proveedor tenga cobertura ni que se haya ejecutado su colector. Las cifras no son partidos únicos y no deben sumarse entre fuentes.
- Mercados individuales NBA: resumen separado de la tabla de observaciones del colector existente.
- Colectores avanzados: estado, último intento, competición y filas procesadas del último ciclo de DunkAPI NBA, DunkAPI jugadas, Puck Nightly, PuckAPI y rotación de StrikerAPI. Los conteos de un ciclo no son una temporada completa, y `complete` o `unchanged` no prueban cobertura ni nuevos resultados. Para jugadas, el conteo individual representa perfiles reconciliados por el colector.
- Un registro con tiempo futuro, fecha incoherente o conteo inválido no se muestra como válido. Un fallo de lectura es distinto de un cero comprobado y no interrumpe los demás resúmenes. Los tiempos se muestran en Colombia, mientras que los ciclos del colector se guardan por fecha UTC. Las etiquetas de 48 horas son exclusivamente la edad de la última observación, no un SLA ni una afirmación sobre el estado de un partido.

El histórico mantiene la ventana de tres temporadas NBA y cinco años en otros deportes. Esta vista operacional resume las observaciones almacenadas por separado; no modifica el histórico. No cambia cuotas de proveedores, derechos de acceso, estados pendientes ni credenciales.


- Cobertura persistente NBA DunkAPI: únicamente temporada actual y dos anteriores; partidos únicos registrados, partidos con al menos una fila individual, filas jugador-partido, jugadores únicos y fecha del último marcador/detalle. Cero solo si la lectura es exitosa, no equivale a temporada completa; sin consulta al proveedor. La prioridad de box scores conserva los marcadores en días avanzados y mantiene los límites existentes.


### Muestra DunkAPI NBA 2025-26
Fuente autorizada: https://sportsdatahq.com/data/dunkapi. Archivo descargado y validado por SHA256 (pin en `golden_data/nba_season_pack.py`); normalización de 1.322 finales, 661 filas jugador-equipo, 30 equipos y standings, 522 registros xPTS. Se mantiene separado del archivo de resultados previo y de los logs individuales. Se importó como 29 bloques privados de datos en `model_cache` y un manifiesto que se escribe solo tras comprobar tamaños y checksums de todos los bloques. No se redistribuye el CSV. Cruce 1.217/1.219 marcadores coincidentes con archivo previo por fecha/equipos; dos discrepancias no sobrescritas, 96 sin correspondencia exacta en fases comparables. La página privada permite consultar agregados individuales por nombre/equipo (máx. 20), con crédito, no exportación ni integración en L5/L10/L20.
