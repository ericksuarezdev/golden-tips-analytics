# Golden Tips Analytics · Informe de integración

Rama `stitch-redesign`, PR #4. Referencia inicial `f07871b`. La revisión cubrió el arranque, plantillas, navegación, API, control de acceso, procedencia, sincronización, modelos, copias y configuración del servicio. Queda pendiente el cotejo visual de las 16 pantallas. El ZIP no estaba en el árbol de Git, su historial accesible ni los archivos compartidos.

## Ampliación NBA · Cinco temporadas

[Informe de cobertura, 150 referencias de origen y licencias](golden_data/NBA.md). Se verificaron 6.071 partidos de temporada regular por coincidencia de las dos fichas y 422 partidos de playoffs por suma de periodos. Se incorporaron 4.160 perfiles por equipo y fase. En Chromium se abrieron las diez combinaciones de año y fase, se cotejaron sus recuentos, los siete campos del comparador, los enlaces a las fuentes y el simulador de margen. [Resumen](docs/qa/nba.png) · [Móvil](docs/qa/nba-movil.png) · [Selector de temporada](docs/qa/nba-campanas.png).

## Segunda integración · Archivo deportivo

En **Ligas y favoritos** se puede acceder a 16 vistas propias con el tema Stitch del proyecto. Resumen, calendario, resultados, clasificación, equipos, rachas, cara a cara, jugadores, comparador, simulador, cuotas, ratings, backtesting, favoritos, alertas y fuentes. Falta verificar la correspondencia con los originales del ZIP. El filtro de partidos abre resultados y se aplica también al calendario.

Se añadieron 251 partidos de [playoffs NBA con procedencia y licencia CC BY-SA 4.0](golden_data/POSTSEASON.md). Los resultados de 2024, 2025 y 2026 se almacenan por separado de la fase regular. Se comprobó cada marcador contra la suma de los periodos de la misma fuente, incluidas las prórrogas. No se importaron escudos ni estadísticas individuales de estas eliminatorias. La actualización de este archivo es manual mediante `tools/playoffs.py`. La sincronización automática sigue limitada al fútbol autorizado.

Las 16 vistas se abrieron en Chromium a 390 y 1366 px. Se probaron el filtro de partidos, la ficha de equipo, cuotas, favoritos, ambos simuladores y el cambio de playoffs a una temporada con comparador de jugadores. [Captura móvil](docs/qa/archivo-movil.png) · [Captura de escritorio](docs/qa/archivo-escritorio.png).

## Hallazgos y correcciones

- Render apuntaba al servidor estático. `wsgi.py` monta Flask y conserva el servidor anterior en `/beta/`. El panel comercial en `/api/` carga ahora Stitch y las tres familias locales con sus licencias OFL.
- La visibilidad de Golden Data dependía del estilo del aviso de demo. Ahora sigue el modo y la sección. En **Ligas y favoritos** se elige temporada, se filtran partidos, se comparan jugadores y se guardan equipos en este navegador. Las alertas muestran hasta cinco próximos partidos en la temporada elegida. No hay envío externo ni sincronización entre dispositivos.
- El archivo autorizado tiene permisos independientes. `PUBLIC_ARCHIVE=1` permite a usuarios registrados leer las temporadas verificadas sin desbloquear el resto de datos reales. El arranque respeta revocaciones de fuentes. El administrador Basic comercial requiere el usuario admin. La API incorpora CSP y las copias parciales usan una transacción coherente entre tablas.
- El importador contempla partidos de hoy y retira fechas obsoletas al refrescar una temporada completa. Se eliminó el corte de 1.000 filas que truncaba la NBA. Se añadió un índice para consultas por fuente, competición, temporada y fecha.
- Las clasificaciones son cálculos internos. No reproducen sanciones ni todos los desempates oficiales. Los modelos usan Elo con K 24, regresión logística para victoria local y evaluación temporal 75/25 con Brier frente a frecuencia base. Solo se evalúan muestras suficientes. Es una reconstrucción por fecha de partido, sin historial de cuándo se conoció cada resultado.
- En fútbol se ejecutan 10.000 simulaciones Poisson. En NBA se estima el margen normal con dispersión de la temporada. El comparador usa medias de la temporada seleccionada y una cuota decimal manual. El valor esperado por unidad es probabilidad por cuota menos uno. No equivale a una evaluación de rentabilidad histórica ni acredita una ventaja predictiva.

## Cobertura comprobada

| Archivo | Partidos | Con marcador | Observaciones |
| --- | ---: | ---: | --- |
| Fútbol 2024-25 | 2.921 | 2.911 | Ocho competiciones |
| Fútbol 2025-26 | 2.921 | 2.919 | Goleadores en cinco ligas |
| Fútbol 2026-27 | 2.916 | 470 | Último marcador el 20 de septiembre de 2026 |
| NBA 2013-14 y 2014-15 | 2.460 | 2.460 | Solo temporada regular |
| NBA 2023-24 a 2025-26 | 251 | 251 | Solo playoffs, 82, 84 y 85 partidos |
| NBA 2021-22 y 2022-23 | 171 | 171 | Playoffs |
| NBA 2021-22 a 2025-26 | 6.071 | 6.071 | Fase regular parcial |

Los 17.711 registros incluyen 15.253 marcadores. Al comprobar la sincronización había 1.623 partidos programados y 835 sin marcador confirmado. Las tablas excluyen resultados desconocidos.

[OpenFootball](https://github.com/openfootball/football.json/tree/d2e7f3a19cc33c927bc094a6206e6251475cfa20) publica con CC0. Se verificaron también las licencias de england, espana, deutschland, italy y europe. Se reutilizaron los eventos enlazados desde la beta para 1.751 partidos y 1.411 registros de goleador por equipo. No se atribuyen autogoles ni se infieren minutos o asistencias.

[FiveThirtyEight](https://github.com/fivethirtyeight/data) publica Historical NBA Elo y RAPTOR bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). La beta aporta 1.123 registros de jugador por equipo y temporada, fechas normalizadas y métricas redondeadas. Crédito de partidos a Basketball-Reference.com según la fuente. Los 79 partidos de fase regular sin cotejar, las cuotas en vivo y escudos oficiales nuevos siguen pendientes de una fuente con permisos verificables. Se preservaron los módulos anteriores y los distintivos con iniciales.

## Verificación local

- Antes del cambio pasaron 73 pruebas y se omitió PostgreSQL. Al final pasaron 82 con SQLite y PostgreSQL 16.2 temporal mediante `python -m pytest -q tests golden_data`. Hubo un aviso de obsolescencia de AnyIO en el entorno de pruebas. También pasaron compileall, node --check y git diff --check.
- Chromium y Gunicorn comprobaron el acceso de administración, salud, beta, selección de temporada, favorito, Monte Carlo con cuota, cambio a NBA, búsqueda de jugadores, comparador y margen. Se abrieron las 21 secciones del menú a 390 px sin desbordamiento horizontal de página. Las tablas anchas permiten desplazamiento interno. Capturas del comparador en [escritorio](docs/qa/escritorio.png) y [móvil](docs/qa/movil.png). No se certificaron todos los controles ni otros navegadores.
- La actualización real de OpenFootball procesó las ocho competiciones 2026-27. El Blueprint validó contra el [esquema de Render](https://render.com/schema/render.yaml.json). No se ejecutó despliegue ni restauración de producción.

## Arranque y operación

Para pruebas locales en un entorno virtual, desde la raíz y en una terminal sin credenciales de producción, usa rutas privadas distintas. La cuenta de administración es `admin`.

```bash
python -m pip install -r requirements.txt
export GOLDEN_DATA_PRODUCTION_DB="$PWD/data/archive.db"
export GOLDEN_DATA_LAB_DB="$PWD/data/lab.db"
export AUTO_SYNC=0 GOLDEN_SYNC=0 PUBLIC_ARCHIVE=1 COMMERCIAL_ENABLED=1
export SECRET_KEY="$(openssl rand -hex 32)"
read -rs -p "Contraseña local de 12 caracteres o más " APP_PASSWORD
export APP_PASSWORD
mkdir -p data
python -m golden_data.bootstrap
gunicorn --bind 127.0.0.1:8123 --workers 1 --threads 4 wsgi:app
```

Abre `/acceso` y después `/api/`. La beta independiente sigue disponible con `python run.py`.

El Blueprint conserva la rama main para después de la fusión y referencia la base existente golden-tips-db. Antes de aplicarlo hay que verificar que siga disponible, mantener la clave secreta existente si ya está configurada y definir APP_PASSWORD de forma privada. No se crea una base ni un disco de pago. El archivo SQLite en /tmp se reconstruye desde los archivos versionados tras perderse el almacenamiento efímero. Los cambios posteriores al corte pueden perderse hasta el siguiente refresco. La base principal conserva usuarios y copias parciales. Estas copias no sustituyen una copia externa completa. COPIA_COMPLETA.py permanece disponible para la base principal.

GOLDEN_SYNC=1 activa la actualización diaria de la temporada 2026-27 y la copia parcial mientras el proceso está despierto. La suspensión del servicio gratuito puede retrasarlas. La lista de temporadas requiere revisión al cambiar de campaña. AUTO_SYNC=0 mantiene desactivadas las descargas heredadas de terceros. El servicio no incorpora claves de proveedores. No se modificó el servicio remoto ni se fusionó el PR.

## Archivos

- Flask y seguridad en `app/__init__.py`, `app/routes.py`, `app/automation.py`, `app/v4data.py` y `wsgi.py`.
- Interfaz en `app/templates/{base,dashboard}.html`, `app/static/{dashboard,golden-v9,seasons,v4}.js`, `app/static/index.html`, `app/static/stitch-theme.css` y `app/static/fonts/`.
- Datos en `golden_data/{__init__,bootstrap,import_json,public_api,stats,sync_openfootball}.py`, `golden_data/schema.sql` y `golden_data/data/`.
- Pruebas y preparación en `tests/test_archive.py`, `render.yaml`, `README.md`, `docs/qa/` y este informe.
