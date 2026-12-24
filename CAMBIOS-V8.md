# Golden Tips Analytics V8 — Inteligencia y calidad de datos

## Auditoría y trabajo implementado (24 de diciembre de 2026)

La base local V7 tenía navegación premium, portal comercial, seis deportes, estadísticas, comparador, ratings, histórico, modelos experimentales, alertas, clips de video y controles de seguridad. La prioridad V8 es evitar presentar datos o modelos de calidad incierta como conclusiones verificadas.

| Área | Hallazgo | Implementación V8 |
|---|---|---|
| Identidad de partidos | Registros equivalentes podían aparecer varias veces al sincronizar diferentes proveedores. | Candidatos por deporte, liga y participantes normalizados, misma orientación y hora dentro de 15 minutos. Vinculación administrativa reversible; controles contra resultados incompatibles, ciclos y duplicación de fuente. Las cuotas y los registros originales se conservan. |
| Calidad | Estado general sin revisión detallada de registros. | Diagnóstico acotado de fechas, marcadores, estado, antigüedad y actualización; consulta administrativa y revisión por deporte. |
| Competiciones | El panel no calculaba una tabla de resultados de un período específico. | Clasificación derivada de una sola fuente y liga, con fechas, deduplicación y exclusión de resultados contradictorios. Para fútbol: 3 puntos por victoria y 1 por empate. Para otros deportes: victorias y diferencia de marcador; no replica desempates oficiales. |
| Validación | La evaluación histórica existente no comprobaba sistemáticamente qué resultados estaban disponibles al momento del pronóstico. | Validación cronológica walk-forward con Elo como proxy experimental de victoria local/no victoria local: solo resultados cuya fecha registrada de llegada es anterior al siguiente inicio; baseline, Brier, log loss, exactitud y grupos de fiabilidad; al menos 20 predicciones para reportar métricas. |
| Históricos | Una actualización de cuotas más antigua podía sustituir una nueva; partidos dobles del mismo día podían quedar mezclados. | Mantener la última actualización de cuotas válida y separar los registros del jugador por instante de partido. |
| Video | El análisis local no se podía trasladar fácilmente a otro equipo. | Importar/exportar proyecto JSON de anotaciones manuales, con validación y sin subir el video. |
| Recuperación | Copia JSON de datos deportivos no equivale a copia completa de la base. | Asistente COPIA_COMPLETA.py/.bat: copia SQLite fuera de la carpeta de datos, validación de integridad, sin sobrescritura; para PostgreSQL, pg_dump y verificación del listado mediante pg_restore. El archivo puede contener datos privados de cuentas. |
| Pruebas y despliegue | Falta comprobación continua en repositorio. | Flujo GitHub Actions con Python, validación sintáctica JavaScript, SQLite y prueba de integración PostgreSQL en esquema aislado. |

La interfaz V8 agrega páginas de Clasificaciones, Validación temporal y Calidad de datos, navegación integrada y diseño adaptable. Conserva modos Demo y Datos reales separados. No genera resultados ficticios en modo real.

## Lo que no se puede dar por resuelto sin acceso y datos

- Datos de fútbol, NBA, tenis, NFL, NHL y MLB: cobertura, actualidad, licencias y límites dependen de las fuentes. No se han comprado ni agregado feeds que requieran pago. No se han probado claves ajenas ni se han creado cuotas reales ficticias.
- Clasificaciones oficiales, desempates, sanciones, conferencias, estadísticas avanzadas, props de todos los deportes, cuotas de todas las casas colombianas, live play-by-play, xG y mercado de lesiones profundo requieren fuentes fiables, cobertura y derechos. Las funciones disponibles manejan la ausencia de datos.
- El modelo Elo no está calibrado como probabilidad real; las métricas históricas no garantizan rendimiento futuro. Datos importados retrospectivamente pueden no acreditar cuándo estaban disponibles: se excluyen del experimento si no es posible establecer una llegada anterior al inicio.
- El laboratorio de video etiqueta manualmente; no detecta automáticamente jugadores, acciones ni balón. No se distribuye video ni se utilizan grabaciones sin autorización.
- El portal comercial y roles no equivalen a un negocio listo para lanzar. Validar derechos de uso/redistribución, marca, términos y privacidad, gestión de clientes, pagos y operación antes de activar tráfico real. No integrar cobros sin requisitos y autorización.
- Mantener secretos fuera de Git, backup de producción verificado, HTTPS, persistencia, monitorización y pruebas de carga antes de publicar. Las cuentas gratuitas pueden tener límites y cambios.
- GitHub: esta migración parte de main en el commit f96948a (MVP Flask anterior, aunque su README decía FastAPI). Los archivos heredados se retiran de la rama V8 y se conservan en el historial. La publicación del código no equivale a desplegar o migrar una instancia de Render.

## Precauciones de migración

Lee LEEME-PRIMERO.txt y DEPLOY-V8.md. La V8 conserva los datos de V7 al crear tablas adicionales. No borres datos; prueba primero con una copia separada. No conectes dos instancias de sincronización automática a la base de producción al mismo tiempo.
