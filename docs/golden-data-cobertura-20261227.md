# Golden Data: fuentes autorizadas y cobertura requerida

## Datos y condiciones
- The Odds API: autorización por correo del 26 de diciembre de 2026 para almacenamiento histórico y visualización analítica, incluso comercial; no redistribución del feed bruto ni logos. Respetar 15 créditos/día y 450/mes compartidos, y por jornada dos créditos de props NBA, un encuentro. Catálogo oficial: https://the-odds-api.com/sports-odds-data/betting-markets.html. Históricos de cuotas de pago; no adquirirlos automáticamente.
- SportScore: caché temporal con atribución, NO archivo permanente. Premier League y La Liga: córners, remates a puerta/fuera, otros totales cuando disponibles, goles/tarjetas/sustituciones y alineaciones confirmadas. NBA: box scores y períodos cuando existen. Nunca inferir tiros individuales de estadísticas de equipo.
- nflverse (https://nflverse.com/data.html#licensing): CC BY 4.0 para archivos seleccionados (sin FTN, imágenes, cuotas). Calendario Lee Sharpe y estadísticas nflfastR; guardar metadatos, hash y fecha de captura, sin mezcla de identidades entre proveedores. No supone autorización de otros productos de terceros.
- Retrosheet (https://www.retrosheet.org/gamelogs/index.html): Game Logs de temporada regular, uso permitido con el texto exacto de crédito (en pantalla). Marcadores y 28 categorías por equipo. Sin posiciones individuales ni jugada a jugada en esta fase.
- OpenFootball CC0; OpenLigaDB ODbL separada; otros permisos según docs/fuentes-beta.md. Proveedores pendientes no se incorporan como permanentes.

## Requisitos de las referencias visuales (diseño propio)
1. Fútbol: por encuentro y jugador, G/A, remates totales y a puerta, córners, tarjetas, faltas, posesión, alineaciones, minutos, goles por período, mapas de tiro/xG si existe autorización y datos espaciales. Los remates y pases por jugador necesitan una fuente adicional. Mercados 1X2, doble oportunidad, BTTS, totales, hándicap, córners, tarjetas, goleador, tiros, asistencias y períodos: separar cuotas observadas de estadísticas y resultados. Las cuotas individuales de fútbol están documentadas por Odds API para ciertas ligas, no implementadas en la rotación aquí.
2. NBA: PTS/REB/AST, PRA, PA, PR, RA, triples, robos, tapones, pérdidas, rebotes O/D, FGA/FGM, 3PA/3PM, 2PA/2PM, FTA/FTM, Q1P/Q1R/Q1A y por períodos, uso, ritmo, minutos, rotaciones y faltas. Mostrar tiros anotados/intentos y eficiencia por zona únicamente con coordenadas autorizadas. 29 mercados O/U normales/alternativos no DFS incluidos en rotación, 2/día. Primer enceste, doble/triple doble, método de primer enceste y DFS requieren representación diferenciada.
3. Filtros L5/L10/L20/temporada/H2H, localía, descanso, rival, nivel rival, compañeros presentes/ausentes y marcador. Comparativas en escala común, jornada, búsqueda, favoritos, líderes, seguimiento en vivo. H2H con marcadores reales y contexto; no mezclar equipos homónimos.
4. Modelos: tamaño y ventana de muestra, media/mediana, dispersión, frecuencia empírica con intervalo, ajuste por minutos/rol y rival, cuotas sin margen solo de pares comparables, EV con modelo calibrado y validación cronológica. No confundir frecuencia histórica ni consenso del mercado con probabilidad calibrada; abstenerse con muestras insuficientes. No prometer aciertos. Todas las métricas llevan procedencia y fecha.
5. NFL: passes/carries/recepciones y defensa; carrera por dirección requiere jugadas etiquetadas. MLB: batting/pitching y jugadas individuales pendientes. NHL, tenis y el séptimo deporte según catálogo: ampliar fuentes autorizadas, no asumir cobertura universal.
6. Golden Data conserva ventana de consulta móvil de cinco años; importador filtra nuevas filas y vista aplica límite de fechas. Expiración física de datos antiguos pendiente de política de respaldo/borrado aprobada. No se borra historial existente automáticamente.

## Verificación
La carga local de archivos oficiales al 27/12/2026 validó 1.420 finales NFL, 94.695 registros jugador-partido NFL y 12.148 finales MLB. La producción se verifica por SELECT en Neon, no por recuento local ni por el éxito de una llamada HTTP. Las tablas golden_open_* son aditivas y restringidas. 

## Censo diario verificable de cobertura

Ejecutar `scripts/check_seven_sport_coverage.sql` en modo lectura sobre Neon.
Incluye los siete deportes aun si no hay filas y señala cualquier clasificación
nueva/no reconocida. No suma capas ni identifica registros de proveedores
distintos como un único partido: cada columna conserva su propio significado
(finales de referencia, juegos abiertos, detalle, filas de jugador, observaciones
de cuotas y marcadores, ediciones de competiciones y calendario en Neon).
Las fechas máximas y los tamaños de muestra acompañan los conteos. Los ceros
son ausencia de filas en esa capa, no valores estadísticos imputados. El
calendario de Neon no demuestra cuál es el destino efectivo de `DATABASE_URL`;
verificar el puente y el diario canónico por separado.

La fecha de corte se recalcula con cinco años móviles en America/Bogota.
`historical_rows_outside_window` detecta filas de referencia, archivo abierto
o detalle que envejecen fuera del corte; no elimina ni modifica nada. El
entrenamiento debe seguir filtrando por el corte vigente. Revisar la política de
retención antes de cualquier operación destructiva.

Primera ejecución real de lectura, 28 dic 2026: fútbol 13.758 referencias
(hasta 20 sep 2026), NBA 6.015 (hasta 13 jun 2026), MLB 12.148 juegos abiertos,
NFL 1.420 juegos y 94.695 filas jugador-partido en 1.415 juegos, NHL 584 juegos
con detalle propio y 1.237 filas de jugadores (sin finales de esa capa), tenis
5 ediciones y mesa 4 ediciones sin registros de partidos en sus capas abiertas.
Props NBA 36 observaciones de un partido y dos mercados; no cobertura general.
Tres filas de referencia fútbol, seis NBA y un juego NFL quedan fuera del nuevo
corte del día. No afirmar que este censo certifica licencia, resultados,
recopilación diaria, restauración, estadísticas de tracking o validación del bot.
