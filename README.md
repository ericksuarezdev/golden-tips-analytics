# Golden Tips Analytics · Beta 15

En Análisis, selecciona un partido y compara las tendencias de cada equipo. Se incluye el encuentro seleccionado y se excluyen los posteriores. Las barras indican si el resultado supera la línea ajustable. La curva dorada muestra el promedio de hasta tres encuentros consecutivos dentro de la selección.

Edición gratuita de análisis histórico. Abre [el panel](https://golden-tips-analytics-v8.onrender.com/) o descarga public/index.html para usarlo sin instalación. Para servirlo localmente con Python 3, ejecuta `python run.py` y visita http://127.0.0.1:8123. No requiere claves, base de datos ni cuentas.

La ruta pública solo entrega el HTML y /api/health. En Render se mantiene gunicorn con run:app. Los módulos anteriores siguen en el repositorio para desarrollo y pruebas. No se inicializan desde run.py. No expongas el backend histórico como parte de esta beta.

* Fútbol · 3.743 marcadores de OpenFootball (CC0), temporadas 2024-25 a 2026-27. Se incluyen marcadores finales de score.ft o pares de resultado, ordenados por fecha. La temporada 2026-27 es parcial hasta el 20 de septiembre de 2026.
* Jugadores · Los archivos de goleadores de OpenFootball (Inglaterra, España, Alemania, Italia y Francia) se enlazan por competición y revisión en la página. Se cotejaron fecha, equipos y marcador en 1.751 partidos de 2025-26. Se excluyen los autogoles del ranking y se cuentan por separado los penales. No se infieren asistencias ni minutos. En NBA se compara WAR y RAPTOR por equipo y temporada.
* Radar · Frecuencia observada sobre una línea ajustable en 5, 10 o 20 partidos. El filtro por sede se aplica antes de recortar la muestra. Se excluyen los datos ausentes. Se utiliza la desviación típica poblacional. Los goleadores se analizan en partidos de su equipo porque faltan alineaciones. Una barra en cero no demuestra participación. Los porcentajes son descriptivos.
* Mitades · Hay 3.623 partidos con marcador al descanso cotejado con el resultado final o reconstruido desde goles por minuto. La ficha permite consultar cada mitad. Al descargar imágenes se conserva la procedencia. Los datos privados y las demos quedan fuera de la exportación gráfica.
* Cobertura · La ventana cambia el 1 de julio según Bogotá. Se admiten la temporada en curso y las dos anteriores. El archivo integrado de fútbol contiene 2024-25, 2025-26 y parte de 2026-27. El filtro oculta temporadas vencidas. Las nuevas requieren incorporar archivos revisados.
* Baloncesto · Se retiraron las temporadas antiguas. Solo hay demo ficticia y CSV privados. La columna final triples es opcional. La suma de puntos, rebotes y asistencias requiere las tres estadísticas.
* Sin actualizaciones automáticas. Las listas de seguimiento del Radar y los CSV duran hasta recargar. No se han habilitado cobros ni fuentes externas en vivo.

---

## Documentación histórica de desarrollo · No corresponde al lanzamiento público

# Golden Tips Analytics V8 — Inteligencia y calidad de datos

**Versión actual: V8.** Lee [LEEME-PRIMERO.txt](LEEME-PRIMERO.txt), [CAMBIOS-V8.md](CAMBIOS-V8.md) y [DEPLOY-V8.md](DEPLOY-V8.md) antes de instalar o actualizar. La V8 conserva la aplicación V7 y agrega clasificación derivada, conciliación reversible de eventos, diagnóstico de calidad, validación cronológica de modelos, proyectos de video locales, copia completa y CI. Los apartados V7/V6/V5/V4 de abajo documentan versiones históricas: no seguir sus antiguas instrucciones de actualización de GitHub o Render en lugar de DEPLOY-V8.md. No contiene claves ni datos reales y no se ha desplegado.

# Golden Tips Analytics V7 — Elite Edition

**Lee primero LEEME-PRIMERO.txt y CAMBIOS-V7.md.** La V7 conserva el backend de V6 y renueva la experiencia del dashboard y portal. Los documentos V6 y V5 son antecedentes. V6 incorpora el centro de competición, fichas con forma histórica y H2H, favoritos, laboratorio de video local, diagnóstico de calidad y correcciones de seguridad, fechas y sincronización. Conserva los módulos anteriores; las instrucciones V6 prevalecen sobre la documentación histórica siguiente. Prueba la demo sin claves y mantén la publicación de datos reales y la redistribución desactivadas hasta tener derechos.

# Golden Tips Analytics V5 — edición comercial gratuita

**Para instalar o actualizar V5, lee primero LEEME-V5-PRIMERO.txt.** Esta distribución conserva la funcionalidad V4 y su actualización de escudos. El portal se activa con ACTIVAR_COMERCIAL.bat o COMMERCIAL_ENABLED=1, y mantiene datos públicos/API en demostración hasta configurar los derechos correspondientes. Las instrucciones que siguen describen los módulos deportivos V4 conservados; las instrucciones de despliegue V5 del nuevo archivo tienen prioridad.

# Golden Tips Analytics V4 — edición gratuita

Plataforma web deportiva en español, construida sobre V3. El diseño usa un emblema original de trébol y corona dorados y una imagen de estadio generada con atletas ficticios. No imita una interfaz propietaria. La demo se separa de la base real y sus solicitudes no consultan proveedores; el proceso automático real trabaja independientemente, salvo AUTO_SYNC=0.

## 1. Windows: prueba sin modificar Render

Extrae el ZIP en una carpeta nueva (por ejemplo `C:\golden-tips-analytics-v4`). Abre la carpeta que contiene `run.py`, `app` y `INICIAR.bat`. Ejecuta `CONFIGURAR.bat` y rellena las claves que ya tienes, sin comillas. No publiques tu archivo `.env`. Deja `DATABASE_URL=` vacío si pruebas localmente. Ejecuta `INICIAR.bat` y visita http://127.0.0.1:5000. Para una prueba sin consultas de datos externos, cambia `AUTO_SYNC=0` antes de iniciar. La interfaz abre en Datos reales si no habías elegido Demo antes.

## 2. Actualizar tu instalación existente en GitHub y Render

Conserva V3 hasta comprobar V4. **No elimines tu base de datos.** Exporta antes tus eventos, cuotas y predicciones desde V3 (Datos y conexiones). Si tienes una copia completa de PostgreSQL, consérvala aparte.
1. Abre tu repositorio actual `ericksuarezdev/golden-tips-analytics-v3` en GitHub. Confirma que Render utiliza ese repositorio y rama `main`.
2. Haz clic en **Add file → Upload files**. Sube los archivos y carpetas que están **dentro** de golden-tips-analytics: `app`, `tests`, requirements, run.py, etc. No subas el ZIP en sí, `.env`, `.venv`, `data`, ni reemplaces el `render.yaml` de tu Blueprint V3.
3. Commit changes en main. En Render, comprueba los ajustes del servicio que ya funciona: origen correcto, Build Command `pip install -r requirements.txt`, Start Command `gunicorn --workers 1 --threads 4 --timeout 90 run:app`, health check `/api/health`.
4. Conserva tus 5 variables existentes: `DATABASE_URL` (la URL externa que funcionaba con tus regiones distintas), `SECRET_KEY`, `APP_PASSWORD`, `API_FOOTBALL_KEY`, `THE_ODDS_API_KEY`. Puedes agregar `AUTO_SYNC=1`. No muestres sus valores en capturas.
5. La actualización del código crea las tablas nuevas y conserva las tablas V3; no borra datos. Espera **Deploy succeeded** y visita tu enlace de Render. Valida `/api/health` con version 4.0.0. Si necesitas volver a V3, usa el despliegue previo de Render o revertir el commit (no borrar datos).
6. Si quieres un servicio V4 de prueba separado, el ejemplo `render.yaml` permite crear un servicio Free, sin crear una base nueva. Introduce una DATABASE_URL de prueba y tus propios secretos. No conectes dos versiones automáticas a la misma base de producción durante pruebas.

**Importante:** Render puede gestionar la configuración de entorno con Blueprints. Como tu conexión original falló por regiones distintas, no reemplaces la URL externa funcional por una interna. Verifica el valor en privado. El ejemplo render.yaml está diseñado exclusivamente para una instalación nueva y no reemplaza la configuración de la aplicación que ya funciona.

## 3. Módulos V4

- Dashboard: vista premium, selector de seis deportes, calendario, comparador y rendimiento basado en registros existentes.
- Props: datos NBA vía ESPN (fuente pública no oficial) y líneas de The Odds API en región us, según disponibilidad, Over/Under, puntos, rebotes, asistencias, triples, combinados, L5/L10/L20, media, mediana, desviación, aciertos, push y límite Wilson inferior 95%. Los nombres se emparejan de forma exacta; si no coinciden no se infiere. Se muestra fotografía de jugador si el box score del proveedor aporta una URL válida de ESPN; si falta, aparece un avatar con iniciales.
- Radar: ventanas L10/L20, al menos 10 muestras, 70% de frecuencia observada y captura reciente (<=120 minutos). Orden por límite inferior Wilson. No es probabilidad proyectada ni recomendación garantizada. Si faltan datos o cuotas recientes, permanece vacío. La ventana L5 no es elegible para el radar.
- Históricos: sincronización de ayer, hoy y mañana, y avance progresivo de hasta 90 días adicionales, por deporte, si el proveedor lo permite. Las ligas de tenis y temporadas disponibles dependen del proveedor. CSV de eventos, métricas de jugadores y cuotas de props (importaciones identificadas como manuales, no feeds verificados). No se garantiza cobertura histórica completa.
- Ratings: Elo desde resultados conocidos. Índice de forma de jugador = 100 × media últimos cinco / media de los 5 a 15 partidos previos; exige 10 y base no nula. No es un ranking de habilidad comparable entre personas.
- ML: regresión logística sencilla con diferencias Elo previas; etiqueta gana local/no gana local, incluidas tablas o empates en no-gana-local; división temporal inicial 75% / prueba 25%, Brier, exactitud y baseline. Al menos 30 muestras de entrenamiento y 10 de prueba. Proyecciones experimentales de victoria local solo si el modelo supera el Brier base en la muestra de prueba y ambos equipos tienen historial. No promete rendimiento futuro. No genera probabilidades de props sin validación.
- Monte Carlo: fútbol, Poisson independiente con goles esperados introducidos por el usuario, semilla reproducible, 1.000–50.000 iteraciones.
- Lesiones y alineaciones: API-Football día actual y hasta 2 partidos próximos cada ciclo, limitado por cobertura/temporada. Para otros deportes, registro manual con fuente/fecha. Los registros antiguos no son un pronóstico ni confirmación actual de titularidad.
- Alertas internas: movimiento de precio de props de al menos 0.1 y errores de trabajos; lectura en panel. No hay email, WhatsApp o notificación push externa configurada.
- Seguridad: contraseña de V3 sigue válida como administrador. Crea usuarios analista o lector desde Seguridad y copias. El navegador usa HTTP Basic: en otra ventana privada puedes iniciar otra sesión. La clave de administrador no se debe compartir. En producción usa HTTPS.
- Copias comprimidas: una diaria durante actividad, últimas tres en PostgreSQL o SQLite, límite 2 MB comprimidos y 70.000 filas por copia. Descarga el archivo gzip al PC, porque la base gratuita puede expirar. No contiene claves ni cuentas. Recuperación local: ejecuta `python RESTAURAR_COPIA.py golden-tips-backup.json.gz restaurada.db` (desde tu entorno Python con dependencias), cambia DATABASE_PATH a restaurada.db y deja DATABASE_URL vacío. Nunca sobrescribe un archivo existente. Para PostgreSQL se necesita efectuar una migración/importación separada.

## 4. Automatización sin contratar servicios

AUTO_SYNC=1 por defecto. Durante actividad del servidor, tareas con fecha de próxima ejecución y bloqueo en la base:
- Calendarios y resultados: 4 horas por deporte.
- Históricos: 1 fecha/deporte cada 30 minutos, intento progresivo.
- Cuotas: 1 liga cada 4 horas, round robin (Premier League, NBA, NFL, NHL, MLB, LaLiga, torneo activo de tenis si existe). Más ligas desde Datos y conexiones.
- Props NBA: 1 partido/mercado por ciclo de 4 horas. Rotación de mercados y encuentros. Cuotas solo si el proveedor entrega el mercado.
- Logs NBA: hasta 2 box scores cada 20 minutos, tras obtener resultados.
- Bajas/alineaciones fútbol: 4 horas. Backtesting cada hora. Copia cada día.
- El panel refresca datos almacenados cada 2 minutos cuando está visible; no consulta la API por cada refresco.
- Límite local conservador: API-Football 80 solicitudes UTC/día; The Odds API 15 créditos UTC/día y 450 por mes UTC. Los intentos se contabilizan incluso si fallan; el saldo del proveedor puede ser diferente, especialmente si usas la misma clave en otro servicio.

API-Football: https://www.api-football.com/pricing (100 solicitudes/día, temporadas limitadas)
The Odds API: https://the-odds-api.com/ (500 créditos/mes gratuito; sin odds históricos)
Render: https://render.com/docs/free (suspensión por inactividad, sistema de archivos efímero, PostgreSQL gratuito con vencimiento)

No es posible ofrecer siete feeds de Colombia de manera instantánea y gratuita sin una fuente con licencia y cobertura local verificadas. **Rushbet, Betano, BetPlay, Wplay, Stake, Betsson y Sportium** se muestran como cobertura deseada, no como cuotas activas inexistentes. Las precios reales que provee la API tienen región, fecha y fuente. Betano/Betsson internacionales no equivalen a sus operaciones colombianas. No se eluden controles ni se consultan páginas de casas automáticamente mediante scraping.

## 5. Pruebas y límites

Ejecuta PROBAR.bat, o `python -m unittest discover -s tests -v`. Los tests verifican SQLite, aislamiento demo, endpoints, seguridad, registro histórico, modelo, simulación, cuenta local de cuota, pruebas con respuestas simuladas de proveedores. PostgreSQL está contemplado en el código y migraciones pero se debe verificar con tu conexión real de Render; no se incluye acceso a tus claves. No se prueba ningún precio vivo sin tus credenciales de API. La cobertura depende de licencias y temporadas.

