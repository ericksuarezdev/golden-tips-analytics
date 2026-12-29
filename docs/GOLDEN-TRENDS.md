# Golden Trends · explorador privado
Ruta: /signals/trends/ (solo Golden Personal). Enlaces desde menú, Golden Data y Golden Signals. Diseño original oscuro/dorado; no se incorporaron imágenes, marcas ni datos de las referencias aportadas.

## Funciones
- Equipos, totales de partido (sumas apiladas), rival y jugadores. Fuentes separadas por competición; sin combinar nombres entre proveedores. Ventanas L5/L10/L20/todos/H2H, temporada, rival, local/visitante, dirección más/menos y línea manual ajustable. Línea inicial ilustrativa, no una cuota cotizada.
- Frecuencia, media, mediana, rango, minutos disponibles, intervalo descriptivo de Wilson, tamaño y registros sin dato. Igual a línea se cuenta aparte y se excluye de la frecuencia; nunca se rellena un valor faltante con cero. Gráfica de hasta 40 partidos visibles; análisis de hasta 1.000 con aviso.
- NBA SportScore: puntos de equipo/partido por cuartos/mitades completos, box score completo, métricas de jugador y agregaciones verificables (PRA, PR, PA, RA, dobles, triples, FGA/FGM, libres, faltas, robos, tapones, etc.). No distribuir caché fuera del uso temporal: expira a 36 h. No inferir parciales individuales o de otros deportes.
- Fútbol SportScore: goles y categorías de equipo (córners, remates, a puerta, fuera, tarjetas, faltas, paradas) cuando el detalle realmente existe. OpenFootball CC0: marcadores e intervalo del primer tiempo solo cuando registrado. NBA/Wikipedia: finales históricos CC BY-SA 4.0. NFL/nflverse: resultados e individuales por ID nativo, yardas de carrera/recepción y combinadas, pases, recepciones, TD, defensa. MLB/Retrosheet: finales y estadísticas de equipo con crédito obligatorio.
- Jornada de hoy: tarjetas L5 de participantes de encuentros pendientes en una sola captura SportScore vigente; misma línea manual para todas, orden por horario/cobertura, no por tasa de aciertos. Jugadores: pertenencia histórica al equipo, no participación confirmada. No se inventan eventos para los archivos que solo tienen finales.
- Cuotas NBA: vista de mercado separada de The Odds API, solo observaciones previas al inicio, de hasta 12 horas y dos casas o más; probabilidad implícita bruta, no EV. No se vincula automáticamente la identidad de proveedor con otro proveedor. Sin consultas adicionales, sin relajar cuotas.
- SQL aditivo scripts/provision_trends_props.sql: proyección actual limitada a columnas agregadas; el rol golden_jornada mantiene INSERT únicamente en la tabla de origen; prueba QA previa. El panel no escribe datos.
- Cobertura por fuente independiente: fútbol jugadores, NHL/tenis/mesa, props por cuarto, lesiones, duplas, defensa por rango de oposición, mapas de tiro, minutos por rol y EV calibrado necesitan datos autorizados adicionales. No habilitar una cifra si no se cuenta con datos. El entrenamiento experimental de marcadores no valida mercados de jugador ni EV.

## Golden Players: contextos con y sin compañeros
- El selector de cohortes aplica la misma muestra a la gráfica, ficha descargable y módulo de tiros/jugadas; incluye toda la ventana, presencia, DNP explícito y no consta. No se infiere lesión ni coincidencia de minutos en cancha.
- Con dos compañeros, una matriz 3×3 separa cada estado (jugó, no jugó explícitamente, no consta) por identidad nativa. Las nueve muestras son mutuamente excluyentes y suman la ventana filtrada; las categorías agregadas siguen disponibles. Cada celda muestra partidos, media de la métrica elegida y tamaño observado. Seleccionarla actualiza gráfica, ficha y contexto de jugadas sin tomar datos de otras cohortes.
- TC, dobles, triples y libres: anotados e intentados por partido sobre parejas válidas, acierto ponderado por intentos y cobertura por métrica. Los ceros observados se distinguen de datos ausentes; no se reconstruyen coordenadas a partir del box score.
- DunkAPI: las zonas, destinatarios de asistencias y contexto del rebote proceden exclusivamente de juegos reconciliados dentro de la cohorte. Se informa la cobertura por tipo, los destinatarios de identidad no verificable y cuántos rebotes se vinculan al tiro fallado anterior frente al total registrado en esos juegos. No son coordenadas del rebote.
- Las pruebas usan datos sintéticos y no consumen créditos. El despliegue puede mostrar volumen de tiro real incluso cuando todavía no existen jugadas avanzadas capturadas.

## Validación
tests/test_trends.py verifica fuente, deduplicación por identidad nativa (no mezcla), valores faltantes, igual a línea, localía/H2H, períodos, caché expirada, próximos eventos, yardas negativas, acceso privado y cuotas caducadas. tests/browser/check_trends.py verifica móvil 320/390 px y escritorio 1440 px con datos sintéticos y autenticación. No ejecutar con credenciales productivas.

### MLB: archivo individual de Retrosheet

La vista Jugador de MLB lee exclusivamente `golden_mlb_player_games`, unida a
los partidos de temporada regular de `golden_open_games` por identidad nativa
de fuente y partido. Los filtros de temporada, rival, sede y ventana histórica
se aplican a las apariciones guardadas, no al calendario completo. La selección
usa el identificador de Retrosheet y conserva juegos dobles en la misma fecha.
Se distingue archivo inaccesible de archivo accesible sin filas; en ambos casos
no se muestran datos individuales inventados.

Las métricas de bateo y lanzamiento son claves distintas. Bases totales:
H + 2B + 2×3B + 3×HR, solo si sencillos y extrabases son coherentes; hits +
carreras + impulsadas exige los tres valores. Los outs de lanzamiento se
muestran como enteros, no como un decimal de innings. Una ausencia de métrica
de lanzador no es un cero de ponches. La muestra y las líneas son descriptivas,
no pronósticos ni cuotas. Se muestra la atribución de la fuente CSV y no se
consulta ningún proveedor para estas vistas.

### Productividad NBA ajustada por minutos

Golden Players muestra, para la muestra activa (incluidas las nueve combinaciones de compañeros), puntos, rebotes, asistencias, triples, rebotes ofensivos/defensivos, robos, tapones, pérdidas y PRA por partido y por 36 minutos. El cálculo por 36 es `36 × suma de conteos / suma de minutos`, con cada métrica en su propio conjunto de registros válidos; no promedia tasas por partido. La media por partido de esa tabla usa la misma muestra pareada. Solo se cuentan minutos positivos de hasta 80 y estadísticas enteras no negativas; PRA exige sus tres componentes válidos. El cero observado conserva su valor y un dato ausente queda sin calcular. Una muestra menor de cinco partidos o 60 minutos se etiqueta como limitada, sin implicar una prueba de confianza. No se estima el tiempo simultáneo de jugadores, no se infiere lesión y no se convierte una tasa histórica en pronóstico. La tabla con/sin/no consta compara PTS/REB/AST por 36 con sus muestras y minutos; la ficha PNG incorpora estas métricas de la misma cohorte cuando existen.

### Escenarios de minutos hipotéticos

Sobre la cohorte y métrica elegidas, el usuario puede variar minutos centrales (5–44), con tres valores comparables (±4 minutos; 1–48). El punto de partida usa la media de los minutos válidos de esa métrica, redondeada y acotada. Cada resultado aplica la tasa histórica pareada a los minutos elegidos (`per36 × minutos / 36`), no estima minutos, probabilidad ni rendimiento futuro. Cero válido se conserva; sin tasa válida no se dibujan escenarios. La muestra y advertencia de muestra limitada se muestran siempre que corresponda. No hay lecturas de proveedores ni nuevas escrituras.
