# NBA · Cinco temporadas completas de referencia

Se tomaron las cinco últimas campañas finalizadas de 2021-22 a 2025-26. La fase regular en curso se mantiene en una instantánea separada descrita a continuación; el archivo histórico no incluye el play-in, la pretemporada ni las finales de la Copa NBA. Los 422 partidos de [playoffs](POSTSEASON.md) se importan por separado. Cada temporada tiene su propia clasificación y modelos. Las clasificaciones de fase regular son parciales.

| Temporada | Fase regular cotejada | Pendientes | Playoffs | Perfiles de fase regular | Perfiles de playoffs |
|---|---:|---:|---:|---:|---:|
| 2021-22 | 1.202 | 28 | 87 | 674 | 191 |
| 2022-23 | 1.206 | 24 | 84 | 537 | 191 |
| 2023-24 | 1.221 | 9 | 82 | 639 | 214 |
| 2024-25 | 1.228 | 2 | 84 | 632 | 219 |
| 2025-26 | 1.214 | 16 | 85 | 633 | 230 |
| Total | 6.071 | 79 | 422 | 3.115 | 1.045 |

## Fase regular 2026–27 · corte parcial del 28 de diciembre de 2026

`nba-current-2027.json` conserva únicamente observaciones normalizadas de marcador y localía, con las 30 revisiones fijas de las fichas de equipo (campo `revisions`). Adaptación de los colaboradores de Wikipedia en inglés, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); cada revisión se consulta con `https://en.wikipedia.org/w/index.php?oldid=ID`. Las fechas, equipos y marcadores se normalizaron. No se reutilizaron textos narrativos, fotografías ni escudos.

- 949 observaciones de equipo; 461 partidos corroborados recíprocamente (87 en octubre, 208 en noviembre, 166 en diciembre), del 20 de octubre al 27 de diciembre.
- 16 claves de fecha y pareja de equipos quedan excluidas por desacuerdo de marcador/localía o por faltar una ficha. Dos fichas presentan también una discrepancia entre su registro global de victorias y sus filas; se ignora ese registro global al cotejar cada partido.
- Solo fase regular: no se incluye pretemporada, la final de Copa NBA ni partidos sin marcador. No es un censo completo ni una segunda fuente independiente.
- La ruta `golden_data.reference_history.nba_batches` cruza nuevamente las observaciones, registra licencia, revisiones y checksum y conserva solo las coincidencias exactas en `golden_reference_finals` para validación histórica. No sobreescribe ni elimina resultados previos al cambiar una instantánea sin revisión.
- No incorpora cuotas, jugadas, estadísticas por jugador, datos en vivo ni una actualización diaria automática de esta instantánea. Debe renovarse con revisiones verificadas. Reentrenar y comprobar la nueva cobertura por separado de la importación.

## Método y límites

Se compararon los registros de los 30 equipos por año. Cada resultado de fase regular requiere coincidencia de fecha, rival, condición de local o visitante y ambos marcadores en las dos fichas. Ambas fichas proceden de Wikipedia y pueden compartir errores. Los encuentros sin corroborar quedan excluidos de los modelos y la clasificación. No se han imputado marcadores ni calculado promedios a partir de partidos ausentes.

Los 4.160 perfiles representan jugador, equipo, temporada y fase. Los promedios provienen de las tablas de estadísticas individuales disponibles en cada ficha, con cobertura parcial y sin segunda comprobación independiente. Incluyen puntos, rebotes, asistencias, robos, tapones, minutos y partidos jugados. Pueden corresponder a más partidos que los cotejados en el archivo.

## Procedencia y licencia

Adaptación de los colaboradores de Wikipedia en inglés. Se normalizaron fechas, equipos, columnas y marcadores. Los datos adaptados de nba.json.gz se distribuyen bajo [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Cada enlace lleva a la revisión empleada. Las fuentes se consultaron sin suscripciones. No se importaron fotografías ni escudos.

Para reconstruir la instantánea usa Python con lxml. Guarda las revisiones enlazadas en un directorio como AÑO-ÍNDICE.html, por ejemplo 2022-0.html. Copia allí el archivo tools/teams.json, que enumera los equipos en orden desde cero. Ejecuta `python tools/nba_regular.py DIRECTORIO` desde la raíz. La descarga de fichas y la revisión de discrepancias son manuales. La orden `python -m golden_data.bootstrap` carga el archivo incluido en la base configurada. La sincronización diaria de fútbol no actualiza la NBA.

### 2021-22

- 0 · [Atlanta Hawks](https://en.wikipedia.org/w/index.php?oldid=1383585112)
- 1 · [Boston Celtics](https://en.wikipedia.org/w/index.php?oldid=1386503279)
- 2 · [Brooklyn Nets](https://en.wikipedia.org/w/index.php?oldid=1358706998)
- 3 · [Charlotte Hornets](https://en.wikipedia.org/w/index.php?oldid=1360219180)
- 4 · [Chicago Bulls](https://en.wikipedia.org/w/index.php?oldid=1364273136)
- 5 · [Cleveland Cavaliers](https://en.wikipedia.org/w/index.php?oldid=1360219708)
- 6 · [Dallas Mavericks](https://en.wikipedia.org/w/index.php?oldid=1385143731)
- 7 · [Denver Nuggets](https://en.wikipedia.org/w/index.php?oldid=1386503325)
- 8 · [Detroit Pistons](https://en.wikipedia.org/w/index.php?oldid=1360223285)
- 9 · [Golden State Warriors](https://en.wikipedia.org/w/index.php?oldid=1391188961)
- 10 · [Houston Rockets](https://en.wikipedia.org/w/index.php?oldid=1366978568)
- 11 · [Indiana Pacers](https://en.wikipedia.org/w/index.php?oldid=1381151836)
- 12 · [Los Angeles Clippers](https://en.wikipedia.org/w/index.php?oldid=1380659138)
- 13 · [Los Angeles Lakers](https://en.wikipedia.org/w/index.php?oldid=1386503377)
- 14 · [Memphis Grizzlies](https://en.wikipedia.org/w/index.php?oldid=1390773027)
- 15 · [Miami Heat](https://en.wikipedia.org/w/index.php?oldid=1371466968)
- 16 · [Milwaukee Bucks](https://en.wikipedia.org/w/index.php?oldid=1360222464)
- 17 · [Minnesota Timberwolves](https://en.wikipedia.org/w/index.php?oldid=1364835157)
- 18 · [New Orleans Pelicans](https://en.wikipedia.org/w/index.php?oldid=1356877409)
- 19 · [New York Knicks](https://en.wikipedia.org/w/index.php?oldid=1359301581)
- 20 · [Oklahoma City Thunder](https://en.wikipedia.org/w/index.php?oldid=1390403562)
- 21 · [Orlando Magic](https://en.wikipedia.org/w/index.php?oldid=1359986123)
- 22 · [Philadelphia 76ers](https://en.wikipedia.org/w/index.php?oldid=1386503472)
- 23 · [Phoenix Suns](https://en.wikipedia.org/w/index.php?oldid=1360220547)
- 24 · [Portland Trail Blazers](https://en.wikipedia.org/w/index.php?oldid=1360220853)
- 25 · [Sacramento Kings](https://en.wikipedia.org/w/index.php?oldid=1371449301)
- 26 · [San Antonio Spurs](https://en.wikipedia.org/w/index.php?oldid=1360221330)
- 27 · [Toronto Raptors](https://en.wikipedia.org/w/index.php?oldid=1360222974)
- 28 · [Utah Jazz](https://en.wikipedia.org/w/index.php?oldid=1360221005)
- 29 · [Washington Wizards](https://en.wikipedia.org/w/index.php?oldid=1386503533)

### 2022-23

- 0 · [Atlanta Hawks](https://en.wikipedia.org/w/index.php?oldid=1357686353)
- 1 · [Boston Celtics](https://en.wikipedia.org/w/index.php?oldid=1357141113)
- 2 · [Brooklyn Nets](https://en.wikipedia.org/w/index.php?oldid=1358982999)
- 3 · [Charlotte Hornets](https://en.wikipedia.org/w/index.php?oldid=1356877560)
- 4 · [Chicago Bulls](https://en.wikipedia.org/w/index.php?oldid=1358984007)
- 5 · [Cleveland Cavaliers](https://en.wikipedia.org/w/index.php?oldid=1356366641)
- 6 · [Dallas Mavericks](https://en.wikipedia.org/w/index.php?oldid=1356877569)
- 7 · [Denver Nuggets](https://en.wikipedia.org/w/index.php?oldid=1361582635)
- 8 · [Detroit Pistons](https://en.wikipedia.org/w/index.php?oldid=1341747202)
- 9 · [Golden State Warriors](https://en.wikipedia.org/w/index.php?oldid=1359342059)
- 10 · [Houston Rockets](https://en.wikipedia.org/w/index.php?oldid=1383583795)
- 11 · [Indiana Pacers](https://en.wikipedia.org/w/index.php?oldid=1381151903)
- 12 · [Los Angeles Clippers](https://en.wikipedia.org/w/index.php?oldid=1355200182)
- 13 · [Los Angeles Lakers](https://en.wikipedia.org/w/index.php?oldid=1358983801)
- 14 · [Memphis Grizzlies](https://en.wikipedia.org/w/index.php?oldid=1383158709)
- 15 · [Miami Heat](https://en.wikipedia.org/w/index.php?oldid=1364396043)
- 16 · [Milwaukee Bucks](https://en.wikipedia.org/w/index.php?oldid=1341747235)
- 17 · [Minnesota Timberwolves](https://en.wikipedia.org/w/index.php?oldid=1358352835)
- 18 · [New Orleans Pelicans](https://en.wikipedia.org/w/index.php?oldid=1349375415)
- 19 · [New York Knicks](https://en.wikipedia.org/w/index.php?oldid=1359334609)
- 20 · [Oklahoma City Thunder](https://en.wikipedia.org/w/index.php?oldid=1390438174)
- 21 · [Orlando Magic](https://en.wikipedia.org/w/index.php?oldid=1359986533)
- 22 · [Philadelphia 76ers](https://en.wikipedia.org/w/index.php?oldid=1388038346)
- 23 · [Phoenix Suns](https://en.wikipedia.org/w/index.php?oldid=1341747282)
- 24 · [Portland Trail Blazers](https://en.wikipedia.org/w/index.php?oldid=1388112283)
- 25 · [Sacramento Kings](https://en.wikipedia.org/w/index.php?oldid=1374231322)
- 26 · [San Antonio Spurs](https://en.wikipedia.org/w/index.php?oldid=1391118094)
- 27 · [Toronto Raptors](https://en.wikipedia.org/w/index.php?oldid=1383585419)
- 28 · [Utah Jazz](https://en.wikipedia.org/w/index.php?oldid=1354360691)
- 29 · [Washington Wizards](https://en.wikipedia.org/w/index.php?oldid=1389914490)

### 2023-24

- 0 · [Atlanta Hawks](https://en.wikipedia.org/w/index.php?oldid=1368678513)
- 1 · [Boston Celtics](https://en.wikipedia.org/w/index.php?oldid=1364965269)
- 2 · [Brooklyn Nets](https://en.wikipedia.org/w/index.php?oldid=1358707329)
- 3 · [Charlotte Hornets](https://en.wikipedia.org/w/index.php?oldid=1382077767)
- 4 · [Chicago Bulls](https://en.wikipedia.org/w/index.php?oldid=1356365642)
- 5 · [Cleveland Cavaliers](https://en.wikipedia.org/w/index.php?oldid=1358219434)
- 6 · [Dallas Mavericks](https://en.wikipedia.org/w/index.php?oldid=1356364972)
- 7 · [Denver Nuggets](https://en.wikipedia.org/w/index.php?oldid=1358234379)
- 8 · [Detroit Pistons](https://en.wikipedia.org/w/index.php?oldid=1391721486)
- 9 · [Golden State Warriors](https://en.wikipedia.org/w/index.php?oldid=1358231333)
- 10 · [Houston Rockets](https://en.wikipedia.org/w/index.php?oldid=1366479268)
- 11 · [Indiana Pacers](https://en.wikipedia.org/w/index.php?oldid=1387376568)
- 12 · [Los Angeles Clippers](https://en.wikipedia.org/w/index.php?oldid=1379621081)
- 13 · [Los Angeles Lakers](https://en.wikipedia.org/w/index.php?oldid=1358934092)
- 14 · [Memphis Grizzlies](https://en.wikipedia.org/w/index.php?oldid=1358222884)
- 15 · [Miami Heat](https://en.wikipedia.org/w/index.php?oldid=1341747364)
- 16 · [Milwaukee Bucks](https://en.wikipedia.org/w/index.php?oldid=1358220431)
- 17 · [Minnesota Timberwolves](https://en.wikipedia.org/w/index.php?oldid=1358352703)
- 18 · [New Orleans Pelicans](https://en.wikipedia.org/w/index.php?oldid=1358221799)
- 19 · [New York Knicks](https://en.wikipedia.org/w/index.php?oldid=1379781334)
- 20 · [Oklahoma City Thunder](https://en.wikipedia.org/w/index.php?oldid=1358234673)
- 21 · [Orlando Magic](https://en.wikipedia.org/w/index.php?oldid=1359986701)
- 22 · [Philadelphia 76ers](https://en.wikipedia.org/w/index.php?oldid=1358224524)
- 23 · [Phoenix Suns](https://en.wikipedia.org/w/index.php?oldid=1365053821)
- 24 · [Portland Trail Blazers](https://en.wikipedia.org/w/index.php?oldid=1364584763)
- 25 · [Sacramento Kings](https://en.wikipedia.org/w/index.php?oldid=1358231984)
- 26 · [San Antonio Spurs](https://en.wikipedia.org/w/index.php?oldid=1391118142)
- 27 · [Toronto Raptors](https://en.wikipedia.org/w/index.php?oldid=1377597207)
- 28 · [Utah Jazz](https://en.wikipedia.org/w/index.php?oldid=1354360627)
- 29 · [Washington Wizards](https://en.wikipedia.org/w/index.php?oldid=1365870565)

### 2024-25

- 0 · [Atlanta Hawks](https://en.wikipedia.org/w/index.php?oldid=1382237109)
- 1 · [Boston Celtics](https://en.wikipedia.org/w/index.php?oldid=1358206835)
- 2 · [Brooklyn Nets](https://en.wikipedia.org/w/index.php?oldid=1358707479)
- 3 · [Charlotte Hornets](https://en.wikipedia.org/w/index.php?oldid=1365300282)
- 4 · [Chicago Bulls](https://en.wikipedia.org/w/index.php?oldid=1392879262)
- 5 · [Cleveland Cavaliers](https://en.wikipedia.org/w/index.php?oldid=1358069171)
- 6 · [Dallas Mavericks](https://en.wikipedia.org/w/index.php?oldid=1374959546)
- 7 · [Denver Nuggets](https://en.wikipedia.org/w/index.php?oldid=1350292763)
- 8 · [Detroit Pistons](https://en.wikipedia.org/w/index.php?oldid=1393089286)
- 9 · [Golden State Warriors](https://en.wikipedia.org/w/index.php?oldid=1390943850)
- 10 · [Houston Rockets](https://en.wikipedia.org/w/index.php?oldid=1382241902)
- 11 · [Indiana Pacers](https://en.wikipedia.org/w/index.php?oldid=1383115261)
- 12 · [Los Angeles Clippers](https://en.wikipedia.org/w/index.php?oldid=1356915301)
- 13 · [Los Angeles Lakers](https://en.wikipedia.org/w/index.php?oldid=1381255597)
- 14 · [Memphis Grizzlies](https://en.wikipedia.org/w/index.php?oldid=1360846691)
- 15 · [Miami Heat](https://en.wikipedia.org/w/index.php?oldid=1351775253)
- 16 · [Milwaukee Bucks](https://en.wikipedia.org/w/index.php?oldid=1341747494)
- 17 · [Minnesota Timberwolves](https://en.wikipedia.org/w/index.php?oldid=1358450613)
- 18 · [New Orleans Pelicans](https://en.wikipedia.org/w/index.php?oldid=1389173075)
- 19 · [New York Knicks](https://en.wikipedia.org/w/index.php?oldid=1379629124)
- 20 · [Oklahoma City Thunder](https://en.wikipedia.org/w/index.php?oldid=1389382528)
- 21 · [Orlando Magic](https://en.wikipedia.org/w/index.php?oldid=1378114257)
- 22 · [Philadelphia 76ers](https://en.wikipedia.org/w/index.php?oldid=1372894811)
- 23 · [Phoenix Suns](https://en.wikipedia.org/w/index.php?oldid=1391888136)
- 24 · [Portland Trail Blazers](https://en.wikipedia.org/w/index.php?oldid=1356819123)
- 25 · [Sacramento Kings](https://en.wikipedia.org/w/index.php?oldid=1378142338)
- 26 · [San Antonio Spurs](https://en.wikipedia.org/w/index.php?oldid=1370508147)
- 27 · [Toronto Raptors](https://en.wikipedia.org/w/index.php?oldid=1351299773)
- 28 · [Utah Jazz](https://en.wikipedia.org/w/index.php?oldid=1358208904)
- 29 · [Washington Wizards](https://en.wikipedia.org/w/index.php?oldid=1356826418)

### 2025-26

- 0 · [Atlanta Hawks](https://en.wikipedia.org/w/index.php?oldid=1388043157)
- 1 · [Boston Celtics](https://en.wikipedia.org/w/index.php?oldid=1383158390)
- 2 · [Brooklyn Nets](https://en.wikipedia.org/w/index.php?oldid=1353787263)
- 3 · [Charlotte Hornets](https://en.wikipedia.org/w/index.php?oldid=1382389588)
- 4 · [Chicago Bulls](https://en.wikipedia.org/w/index.php?oldid=1392879175)
- 5 · [Cleveland Cavaliers](https://en.wikipedia.org/w/index.php?oldid=1361855576)
- 6 · [Dallas Mavericks](https://en.wikipedia.org/w/index.php?oldid=1362460894)
- 7 · [Denver Nuggets](https://en.wikipedia.org/w/index.php?oldid=1392913704)
- 8 · [Detroit Pistons](https://en.wikipedia.org/w/index.php?oldid=1391721699)
- 9 · [Golden State Warriors](https://en.wikipedia.org/w/index.php?oldid=1390975698)
- 10 · [Houston Rockets](https://en.wikipedia.org/w/index.php?oldid=1386611537)
- 11 · [Indiana Pacers](https://en.wikipedia.org/w/index.php?oldid=1353788041)
- 12 · [Los Angeles Clippers](https://en.wikipedia.org/w/index.php?oldid=1387289105)
- 13 · [Los Angeles Lakers](https://en.wikipedia.org/w/index.php?oldid=1392913821)
- 14 · [Memphis Grizzlies](https://en.wikipedia.org/w/index.php?oldid=1381241611)
- 15 · [Miami Heat](https://en.wikipedia.org/w/index.php?oldid=1372990482)
- 16 · [Milwaukee Bucks](https://en.wikipedia.org/w/index.php?oldid=1384076698)
- 17 · [Minnesota Timberwolves](https://en.wikipedia.org/w/index.php?oldid=1385646217)
- 18 · [New Orleans Pelicans](https://en.wikipedia.org/w/index.php?oldid=1383142127)
- 19 · [New York Knicks](https://en.wikipedia.org/w/index.php?oldid=1392872838)
- 20 · [Oklahoma City Thunder](https://en.wikipedia.org/w/index.php?oldid=1390949464)
- 21 · [Orlando Magic](https://en.wikipedia.org/w/index.php?oldid=1367524275)
- 22 · [Philadelphia 76ers](https://en.wikipedia.org/w/index.php?oldid=1360770172)
- 23 · [Phoenix Suns](https://en.wikipedia.org/w/index.php?oldid=1388276478)
- 24 · [Portland Trail Blazers](https://en.wikipedia.org/w/index.php?oldid=1360668569)
- 25 · [Sacramento Kings](https://en.wikipedia.org/w/index.php?oldid=1392879157)
- 26 · [San Antonio Spurs](https://en.wikipedia.org/w/index.php?oldid=1387586971)
- 27 · [Toronto Raptors](https://en.wikipedia.org/w/index.php?oldid=1367039085)
- 28 · [Utah Jazz](https://en.wikipedia.org/w/index.php?oldid=1358209245)
- 29 · [Washington Wizards](https://en.wikipedia.org/w/index.php?oldid=1384077416)
