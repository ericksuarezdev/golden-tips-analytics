# Golden Tips · laboratorio de datos

Rama independiente de main 140774296a21ccc05823ba49c3e2a6d2f0cb461c. Sin cambios de interfaz, tareas programadas, proveedores anteriores o Render. Consultar [licencias](LICENCIAS.md), [lanzamiento y riesgos](LANZAMIENTO.md), [métricas](benchmark.json) y [carga por archivo](coverage.tsv).

## Reproducción local

Desde la raíz, Python 3.12 y PostgreSQL 15+ con juego UTF-8. Usar una base de laboratorio vacía. Instalar requirements.txt. Configurar PGHOST, PGPORT, PGDATABASE y PGUSER para psql y pg_dump. Usar un servicio local o archivo de credenciales protegido. Definir DI_DSN en el entorno para la misma base (por ejemplo service=golden_lab). Nunca guardar secretos en Git. No reutilizar DATABASE_URL de producción.

```sh
python -m pip install -r requirements.txt
psql -v ON_ERROR_STOP=1 -f intelligence/schema.sql
python -m intelligence.fetch ../fuentes
python -m intelligence.catalog ../fuentes
python -m intelligence.models
sh intelligence/backup.sh ../respaldos
```

Crear antes el directorio privado de respaldos. Alternativa probada a fetch: colocar los cuatro repositorios openfootball bajo ../fuentes con nombres y revisiones de fetch.PINS (checkout sin conversión de finales de línea). catalog comprueba los SHA-256 de files.json. Se probaron los archivos de checkouts y la verificación local de fetch, no la descarga HTTP completa mediante fetch. Nunca actualizar hashes sin revisar licencia y contenido. Restaurar con pg_restore --exit-on-error --no-owner -d BASE_NUEVA RUTA_DUMP solo en una base vacía. Guardar copia cifrada aparte, probar periódicamente y registrar caducidad. No incluye otros esquemas ni roles. Para desactivar, retirar DI_DSN de Flask y reiniciar. No borrar tablas.

## Funcionamiento y límites

- schema.sql crea di y su catálogo sin alterar tablas anteriores. di.recent prioriza los tres años de inicio más recientes presentes por torneo, no elimina historial. di.latest conserva la última corrección por partido. Las tablas para jugadores, alineaciones, lesiones, cuotas, estadísticas y predicciones son estructuras disponibles sin carga automática. Los resultados de forecast se calculan al consultar y no se guardan.
- Para refrescar ligas con un checkout previamente revisado usar python -m intelligence.ingest ../fuentes/football.json 2026 2026-12-25. Fecha exclusiva. Para NBA usar python -m intelligence.ingest nba 2026 2026-12-25 solo con BDL_KEY de cuenta Free verificada. No iniciar prueba. Una ejecución a la vez. Por página usa cursor y espera 13 s. Errores HTTP detienen la ejecución. Reanudar repitiendo el comando. No hay scheduler ni cursor persistente. El lector manual confía en el directorio local, no reemplaza la validación del manifiesto.
- Relee lotes y escribe solo diferencias. Bloqueo transaccional por competición, rechazo atómico de lotes inválidos, identificadores NBA o fecha y equipos para fútbol, trazabilidad del lote por competición, año y hash de entrada (texto transformado para Sudamérica). di.runs registra conteo o clase de error de sincronización. Errores de transporte, manifiesto o apertura ocurren antes y quedan en consola. Sin fusión automática de alias, cambios de fecha, eliminaciones ni conciliación entre proveedores. Investigar antes de mezclar versiones.
- Fuentes de fútbol a tiempo reglamentario según ft o vector de dos números. En TXT se omiten marcadores ausentes, prórrogas o penales ambiguos. Ninguna estimación de cobertura total. Sin cuotas históricas ni rendimiento financiero calculado.
- Para pruebas usar DI_TEST_EMPTY solo con base PostgreSQL desechable sin esquema di y GTA_TEST_POSTGRES_URL con URL local de pruebas. Retirar DI_DSN del entorno global. Ejecutar python -m unittest discover -s tests -v y python -m unittest discover -s golden_data -t . . Las pruebas de integración se omiten sin variables. Los datos de prueba son artificiales y quedan fuera del informe.

## Contrato para integración

Activar con DI_DSN y APP_PASSWORD solo en laboratorio. La factoría create_app mantiene sus guardas y añade Blueprint privado, GET, sesión admin o autenticación Basic protegida por TLS. Sin DI_DSN no se registra. No usar demo. Prefijo /api/intelligence/v1. Tipos de respuesta en pseudocódigo, sin ejemplos de resultados inventados.

|Ruta|JSON|
|---|---|
|/coverage|{items: [{id: string, name: string, games: entero, last: fecha ISO o null}]}|
|/{comp}/teams|{items: [string]} identificadores opacos para parámetros, codificar con URLSearchParams|
|/{comp}/forecast?home=ID&away=ID&home_odds=DECIMAL|{status: "experimental", through: fecha ISO, order: [string], probabilities: [número], simulation: [{frequency: número, mc95: [inferior, superior]}], home_ev: número o null, backtest: {modelo: {n, brier, log_loss, ece}}}|

home_odds opcional, decimal finito mayor que 1, EV neto por unidad = p × cuota − 1, sin comisiones. Orden home/draw/away o home/away en NBA. through indica último resultado, no fecha de publicación. Mostrar solo análisis histórico privado y bloquear recomendaciones actuales. 400 parámetros inválidos, 401/403 acceso, 422 insuficiencia, 503 almacén inaccesible. Error JSON con clave error salvo respuestas de autenticación heredadas. La ruta recalcula historial en cada consulta, sin caché ni prueba de carga.

## Evaluación

Cada competición inicia desde cero. Pronosticar todo el día antes de actualizar. Frecuencias acumuladas con suavizado de Laplace como base. Elo K=20 y reparto de empate según frecuencia histórica. Regresión logística multinomial en línea con diferencia Elo, paso 0,035. Fútbol con ataque y defensa de media móvil exponencial (peso 0,1), medias iniciales 1,35, factores locales 1,1 y 0,9. Poisson truncado en 31, corrección Dixon-Coles de marcadores bajos con rho fijo −0,07, sin ajuste por máxima verosimilitud. Promedio simple de modelos excepto base. Calibración por clase con cinco intervalos, suavizado de 20 observaciones hacia la probabilidad original y renormalización. Parámetros exploratorios.

NBA usa Elo y logística. basketball calcula posesiones por 48 minutos a partir de posesiones compartidas y minutos de partido, eficiencias por 100, diferencial, puntos por 36 y tiro verdadero. Requiere box scores autorizados y no alimenta aún el pronóstico. Monte Carlo toma 10.000 categorías con semilla 17 e intervalo Wilson del 95 % para error de simulación, no incertidumbre del modelo o del rendimiento futuro.

Se puntúa a partir de 100 resultados previos y 5 por equipo. La API exige además 30 partidos puntuados. Brier multicategoría sin dividir por clases, log loss natural, ECE de la clase favorita en diez intervalos. Menor es mejor. benchmark.json es una reconstrucción cronológica con última versión disponible y posible sesgo por revisiones retrospectivas. prospective(db,comp) reconstruye con seen anterior a medianoche UTC y últimas tres temporadas conocidas entonces. El histórico cargado hoy no acredita disponibilidad pasada. No hay validación prospectiva, comparación con cuotas reales ni evidencia de rentabilidad.

## Acta de ejecución local del 25 de diciembre de 2026

PostgreSQL 16.2 y Python 3.12. Suite tests con ambas variables de integración, 74 pruebas correctas sin omisiones. Suite golden_data, 8 correctas. 40 lotes, 8.756 resultados, 553 identificadores de equipos (no entidades universales), 16 competiciones, 154 líneas TXT excluidas. Segunda carga sin resultados nuevos. Copia restaurada en otra base y comparación exacta de games, results, teams, runs y seasons. 6.654 partidos puntuados en reconstrucción histórica. Cero elegibles con corte estricto de observación. NBA probada solo con pruebas controladas. Sin gasto, publicación, fusión ni despliegue.
