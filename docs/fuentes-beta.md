# Golden Data · revisión del 26 de diciembre de 2026

Volver a revisar las condiciones antes de ampliar el uso o monetizar. El acceso gratuito y el permiso para publicar son verificaciones independientes.

| Fuente | Decisión y alcance |
| --- | --- |
| [The Odds API](https://the-odds-api.com/terms-and-conditions.html#restrictions) | Jornada. Mostrar análisis y comparaciones con identificación de las casas. Conservar cálculos para gráficos del proyecto. Sin logotipos ni descarga de cuotas en bruto, API competidora o reventa del suministro. Respetar los créditos y límites. |
| [OpenFootball](https://github.com/openfootball/football.json) | Archivo de fútbol de dominio público. Revisar por separado el [repositorio sudamericano](https://github.com/openfootball/south-america), el [Mundial](https://github.com/openfootball/worldcup) y [torneos europeos](https://github.com/openfootball/champions-league). Localizados [Libertadores 2026](https://github.com/openfootball/south-america/blob/master/copa-libertadores/2026_copal.txt) y [Mundial 2026](https://github.com/openfootball/worldcup.json/blob/master/2026/worldcup.json). Validar temporada, formato y cobertura antes de publicar. |
| [Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing) | Datos estructurados CC0 para identificar entidades. No extender esta condición a archivos gráficos enlazados. |
| [BALLDONTLIE](https://www.balldontlie.io/terms.html) | Candidato NBA. Sección 6 permite almacenamiento, publicación y uso comercial de datos obtenidos legalmente. El [nivel gratuito](https://nba.balldontlie.io/) incluye equipos, jugadores y partidos, con cinco consultas por minuto. Excluye estadísticas individuales por partido. Comprobar derechos de terceros. Usar únicamente el plan gratuito, sin activar pruebas con cobro automático. |
| [football-data.org](https://www.football-data.org/documentation/faq) | Candidato. Aplicar [términos, §§7 y 9](https://www.football-data.org/about). Mostrar “Football data provided by the Football-Data.org API”. Al cancelar, retirar referencias a sus datos. No incorporar al histórico permanente ni usar logotipos sin permiso. |
| [Events, Luca Pappalardo y Emanuele Massucco (2019)](https://doi.org/10.6084/m9.figshare.7770599) | Candidato para entrenar y evaluar xG con tiros históricos. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), citar autores, conjunto, [artículo](https://doi.org/10.1038/s41597-019-0247-7), licencia y cambios. No atribuir a la temporada actual. |
| [StatsBomb](https://github.com/hudl/open-data) | Análisis e investigación con condiciones de crédito y marca. No publicar en la beta comercial sin confirmar alcance. |
| [API-Football](https://www.api-football.com/terms) | Pendiente de derechos de publicación. La clave no los acredita. |

Las diferencias mostradas en Jornada comparan la probabilidad media sin margen entre dos capturas. No se genera historial retroactivo, no se comparan eventos reprogramados y puede cambiar el conjunto de casas. El dato se conserva junto a la última captura. No es una serie histórica completa.

## EuroLeague (30 diciembre 2026)

[The Odds API · EuroLeague](https://the-odds-api.com/sports/euroleague-odds.html)
confirma marcadores de los últimos tres días en el plan gratuito; la clave es
`basketball_euroleague`. Sus [condiciones](https://the-odds-api.com/terms-and-conditions.html)
permiten conservar datos y análisis derivados, no revender el feed. La
competición se registra por separado como `euroleague`, con ventana móvil
de tres temporadas y sin mezclar identificadores ni datos de NBA.

El colector de finales reutiliza dos plazas diarias de la rotación
NFL/NHL/MLB/Euroliga. No aumenta límites de créditos, no consulta históricos
de pago ni ofrece un feed. Con catálogo estable, dos ciclos consecutivos
cubren las competiciones activas si hay presupuesto; fallos, agotamiento de
cuota y servicio inactivo pueden impedir la captura. Un lote con finales
rechazados o conflictivos se registra como parcial si retiene finales válidos,
no como completo. Verificar persistencia en Neon, no solo HTTP.
Los años anteriores y estadísticas jugador/partido requieren otra fuente
expresamente habilitada; no se consulta la API oficial de EuroLeague ni se
presentan datos ficticios.

## Tenis: fuentes no habilitadas

[ATP/Tennis Data Innovations, términos §6](https://results.tennisdata.com/es/terms-and-conditions)
restringe la extracción y entrenamiento con sus contenidos.
[Tennis-Data.co.uk](https://www.tennis-data.co.uk/contact.php) excluye productos
de entrenamiento con automatización y pide no enviar solicitudes de permiso
automatizadas para esos usos. No incorporar ni consultar estos archivos desde
colectores automáticos. Mantener la búsqueda de fuentes autorizadas.

### Marcadores de tenis autorizados en la cuota existente

La [tabla oficial de deportes](https://the-odds-api.com/sports-odds-data/sports-apis)
identifica determinados torneos ATP y WTA con servicio de marcadores; no todos
los torneos tienen esa cobertura. `golden_data/tennis_scores.py` guarda la lista
exacta revisada. El catálogo activo y la lista permitida deben coincidir.
Solo se utilizan plazas sobrantes de la rotación de resultados, sin desplazar
NFL/NHL/MLB/Euroliga ni ampliar límites. Si hay dos competiciones principales
activas en el ciclo, no se consulta tenis. Se preserva la clave de torneo y
la observación numérica sin atribuir unidades no comprobadas, sin publicar
feeds ni entrenar con ella. Verificar muestras reales y cadencia cuando haya
torneos activos. El archivo de ediciones Wikidata permanece separado.
