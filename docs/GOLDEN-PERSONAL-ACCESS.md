# Golden Personal: primera barrera privada

Este candidato añade una barrera HTTP Basic compartida para `run:app`,
`public_archive:archive` y la fábrica Flask (también montada bajo `wsgi:app`).
No añade cuentas ni modifica la base de datos. El modo histórico permanece
igual hasta activar explícitamente el modo personal.

## Activación controlada

1. Ejecutar las pruebas unitarias e integración y comprobar CI.
2. Confirmar cuál servicio Render y comando sirve cada URL. Revisar también
   despliegues antiguos: un servicio que conserva acceso público no queda
   protegido por activar otro.
3. Configurar **GOLDEN_PERSONAL_MODE=1** y una contraseña **APP_PASSWORD**
   robusta de 12–256 caracteres, mediante secretos del servicio, nunca en
   GitHub. No copiar la contraseña de ejemplo de las pruebas. Usar HTTPS.
   El usuario inicial es `admin`. La aplicación no arrancará con el modo
   activo y una contraseña ausente o inválida.
4. Comprobar que `GET /api/health` devuelve 200 y que las peticiones sin
   credenciales a Jornada, Radar, Datos, Archivo, recursos estáticos y APIs
   devuelven 401. Verificar la sesión del propietario en móvil y escritorio.
   Las respuestas protegidas no se deben guardar en caches compartidos.
5. Verificar que registro, portal comercial y API de socios no están disponibles
   y que las tareas de captura autorizadas continúan sin depender de visitas.
   No incorporar datos de licencia personal hasta completar la revisión.

La barrera es solo la primera fase. Están pendientes autenticación de dos
factores, gestión de invitados y permisos por licencia, limitación distribuida
y auditoría de sesiones, y revisión de todos los servicios y la visibilidad del
repositorio. El repositorio público no debe almacenar datos restringidos ni
credenciales. No confundir este cambio de código con privacidad ya comprobada
en producción.

## Protección inicial de intentos

En modo personal, el proceso limita los intentos fallidos de credenciales
a 10 por dirección de conexión y a 60 en total por ventana móvil de 60
segundos. Si se alcanza un límite, los intentos con credenciales se rechazan
antes de comprobar la contraseña con HTTP 429 y Retry-After. Los desafíos
anónimos sin credenciales no gastan el presupuesto de intentos. Health sigue
disponible. No se confía en X-Forwarded-For proporcionado por el cliente.

El estado es local al proceso, no se guarda en Neon ni cuesta servicios
adicionales. Un reinicio lo borra y varios workers tendrían límites
independientes. Render puede presentar la dirección de un proxy común, por
lo que el límite de conexión puede afectar a varios usuarios; un atacante
también puede generar una denegación temporal de acceso. Esta protección
es una primera capa para el worker único existente, no un sustituto de MFA
o limitación distribuida.

## Pruebas

```sh
python -m unittest discover -s tests -p 'test_personal_access.py' -v
python -m unittest discover -s tests -p 'test_personal_entrypoints.py' -v
python -m unittest discover -s tests -v
```

## Captura independiente del acceso privado

El servicio de Render comprobado utiliza Gunicorn con `run:app`, un worker
y cuatro threads. Gunicorn carga `gunicorn.conf.py` por defecto en la raíz.
Su hook inicia un planificador ligero dentro del worker solo en Render y
si `GOLDEN_ARCHIVE_REFRESH=1` (valor predeterminado). Este comprueba el ciclo
diario de 11:37 UTC; las reservas persistentes evitan repetir consumo tras
reinicios y la preparación del archivo no bloquea las capturas privadas.

La acción diaria despierta el servicio mediante `/api/health`, que sigue
siendo un endpoint de estado sin datos deportivos. No necesita guardar la
contraseña de propietario en GitHub ni hacer una excepción de acceso a Jornada.
Un 200 únicamente confirma disponibilidad HTTP, no finalización del lote.
En `run:app` el estado distingue `personal` de `public-archive` según el modo
de arranque. Si Render proporciona su variable estándar `RENDER_GIT_COMMIT`,
solo se devuelve un SHA completo válido de 40 hexadecimales del repositorio
público; no se devuelven variables, credenciales ni detalles de conexiones.
Referencia: https://render.com/docs/environment-variables#render_git_commit.
Comparar la revisión observada con el commit esperado; no asumir que una
respuesta anterior al auto-deploy representa el código nuevo.

La misma acción programada y manual verifica la portada estática y comprueba 17 rutas clave sin credenciales,
mediante GET HTTPS sin redirecciones. Exige HTTP 401, desafío Basic Golden
Personal, `Cache-Control: private, no-store` y `Vary: Authorization`. Descarta
el cuerpo de respuesta, no guarda cabeceras ni usa contraseñas, y falla si
alguna ruta se abre o no se puede comprobar. La comprobación en vivo se omite
en el disparo `push`, porque el commit puede estar aún esperando auto-deploy;
la petición health existente se conserva. No sustituye la comprobación con
credenciales reales del propietario, otros servicios antiguos ni la auditoría
de persistencia. Las pruebas offline verifican que exposición, redirección,
desafío ajeno, caché insegura y fallo de red se detecten sin efectuar consultas.
Confirmar por separado las fechas y filas en Neon; en el plan gratuito,
la suspensión del servicio o un reinicio durante el lote pueden interrumpirlo.


## Calendario privado desde Jornada

El planificador de `run:app` no arranca el programador legado de Flask.
Después de Jornada, el puente de calendario copia únicamente identidad,
competición, equipos y hora de partidos próximos desde las observaciones
persistidas correspondientes a la revisión de caché vigente. Utiliza la
identidad existente `the_odds_api` (sin reconstruir IDs) en `events`;
conserva `observed_at` como `updated_at`. Solo se ejecuta en Render y modo
Personal; `GOLDEN_CALENDAR_BRIDGE=0` lo deshabilita. Utiliza `DATABASE_URL`,
la base canónica PostgreSQL del diario para escribir `events`. Prefiere
leer la proyección del histórico por esa misma conexión cuando existen las
relaciones. La conexión especializada de captura tiene permiso de inserción,
no lectura del histórico; no se amplían sus permisos.
No crea tablas, no consulta proveedores ni adquiere cuotas. Si falta acceso,
el resto de las etapas
sigue funcionando y se registra únicamente el tipo de error.

Solo se aceptan capturas de hasta 36 horas y partidos futuros de hasta siete
días. Repeticiones, cambios de identidad, estados no programados y resultados
ya existentes no se sobrescriben. Cada liga mantiene la identidad de proveedor;
si se detectan conflictos de fecha/equipos se conservan para revisión. El
diario muestra un conteo separado de calendario reciente sin habilitar
pronósticos: todavía se debe verificar la correspondencia de resultados y,
especialmente, el marcador a 90 minutos del fútbol. El puente no copia
marcadores, cuotas ni payloads ni certifica predicciones.


## Auditoría retrospectiva de referencia NBA

The Odds API conserva el ID del partido cuando cambia la hora de inicio dentro
de su política de identidad (véase https://the-odds-api.com/releases/game-id.html);
su documentación v4 confirma el mismo ID entre odds y scores:
https://the-odds-api.com/liveapi/guides/v4/. El uso analítico y almacenamiento
está permitido por sus términos, no la redistribución como producto de datos:
https://the-odds-api.com/terms-and-conditions.html.

Golden limita esta auditoría a 5 minutos de diferencia, **únicamente NBA**,
equipos idénticos, ID del proveedor y resultado completo coherente. Selecciona
la última observación de consenso H2H anterior a la **primera** hora de inicio
registrada y excluye finales observados antes de la última hora de inicio.
Los marcadores distintos, identidades ambiguas, datos inválidos y cuotas
posteriores se excluyen. Una muestra por ID, hasta 90 días y 10.000 observaciones;
si se supera el límite, no se presenta un resultado truncado. El informe privado
muestra conteos y Brier/log loss del consenso; con menos de 200 partidos, la
referencia es insuficiente. No es el rendimiento ni el entrenamiento del bot,
no habilita registros o liquidaciones y no autoriza señales. No se hacen
llamadas a proveedores ni se devuelven equipos, IDs, cuotas o resultados brutos.

## Verificación operativa del puente (sin gastar créditos)

El puente deja un único registro privado `golden-calendar-bridge-status-v1`
en la tabla existente `model_cache`, separado de las revisiones de Jornada.
La marca de ejecución es UTC y el informe solo contiene estado, horas,
conteos de filas y, si falla, la clase del error (sin mensaje, secretos ni
datos deportivos). Un trabajador anterior no puede sobrescribir una
ejecución más reciente. Se intenta usar el destino PostgreSQL ya configurado
en `GOLDEN_DAY_DATABASE_URL` para informar incluso si falla `DATABASE_URL`;
si no existe, se utiliza el destino canónico. Estos son metadatos
operativos, no una réplica de datos entre bases. Sin DDL ni permisos nuevos.
La telemetría no bloquea la reconciliación aunque no se pueda escribir.

Ejecutar **en modo lectura** `scripts/check_calendar_bridge_status.sql`
sobre la base del caché efectivo. Interpretación:

- `absent`: no hay evidencia de ejecución; comprobar deploy, scheduler y
  destino/privilegios del caché, sin asumir que el puente corrió.
- `incomplete`: comenzó sin confirmar finalización; revisar interrupción.
- `failed`: error de reconciliación o destino canónico ausente; consultar
  el tipo de error y corregir la causa sin ampliar permisos automáticamente.
- `waiting_receipt`/`partial_receipts`: la relación del histórico canónico
  no existe y faltan comprobantes de captura vigentes de una o más ligas;
  no confundir con éxito completo ni generar nuevas consultas por fuerza.
- `stale`/`future`: edad o reloj anómalo.
- `no_candidates`: ejecución finalizó pero no halló próximos elegibles.
- `conflicts`: preservar y revisar discrepancias; no sobrescribir resultados.
- `completed`: finalizó; comparar conteos y marcas de observación con
  `events` y `scripts/check_jornada_batches.sql` antes de dar por verificada
  la captura diaria. Ni un estado completo ni una marca reciente demuestran
  cobertura integral, acceso del propietario ni preparación predictiva.

La primera prueba real antes de integrar este cambio devuelve `absent`,
como corresponde a una versión que aún no escribe esta clave. No insertar
manualmente una marca de éxito: verificar la ejecución posterior al deploy.

### Recuperación cuando Jornada y el diario usan conexiones separadas

La primera ejecución real de #54 dejó `UndefinedTable` en el caché de Neon.
No implica por sí sola que se conozca qué relación faltaba en Render. El
puente ahora distingue específicamente SQLSTATE `42P01` durante la lectura
canónica (no otros fallos ni errores al escribir `events`). El colector
publica un comprobante privado `golden-calendar-receipt-v1-<liga>` en
`model_cache` **después** de confirmar la transacción de inserción del ledger,
solo para nuevas filas válidas y cuando no hubo duplicados parciales. Si
falla el comprobante se conserva el ledger, sin generar un éxito falso.
Es una proyección mínima de ID, equipos y hora de inicio, sin cuotas,
marcadores, casas, payloads ni probabilidades. Las tres ligas siguen siendo
EPL/LaLiga/NBA y la revisión debe coincidir exactamente con el caché de odds
actual. Una revisión nueva invalida el comprobante anterior. La lectura
alternativa usa exclusivamente el destino PostgreSQL explícito
`GOLDEN_DAY_DATABASE_URL`; la escritura sigue usando `DATABASE_URL` sin
permisos nuevos ni escrituras en el histórico. Si el servicio tiene ambas
relaciones canónicas, el recorrido original sigue funcionando. No habilita
pronósticos, señales ni liquidaciones de partidos de The Odds API.

El monitor informa `calendar_source_mode` y `receipt_scopes` cuando usa dicha
alternativa. El primer deploy puede mostrar `waiting_receipt` hasta la próxima
captura autorizada real; no consumir créditos extra ni sembrar marcas falsas.
Un comprobante parcial nunca se presenta como captura completa. Verificar
por separado las revisiones y filas de `events` en su destino efectivo.

### Auditoría NBA con un agregado de propietario

Cuando el ledger canónico no existe en el destino configurado (SQLSTATE
42P01) o el rol no tiene permiso de lectura (42501), el endpoint privado
puede consultar **solo** el agregado almacenado bajo
`gd-nba-market-owner-audit-v1` en el `model_cache` del destino explícito
`GOLDEN_DAY_DATABASE_URL`. Esta alternativa no se usa para ocultar errores
de conexión, consultas defectuosas u otros fallos. No se prueban credenciales
ni se amplían privilegios del servicio. Si falta una instantánea vigente,
la tarjeta anuncia que el informe está pendiente y no muestra cifras.

`scripts/nba_market_owner_report.sql` es una consulta de lectura para el
propietario previamente autorizado del ledger (PostgreSQL 16+). Calcula
solo un agregado JSON en la base de datos: fuente, ventana UTC, conteos,
clasificación y métricas. No extrae identidades, cuotas, marcadores,
payloads individuales ni credenciales. Usa los mismos filtros conservadores
del motor Python y no presenta métricas parciales al superar 10.000 filas.
Los casos ambiguos se excluyen; el test PostgreSQL compara el resultado con
el motor sobre registros sintéticos, incluidas fechas y datos inválidos.

Procedimiento operativo, sin tareas nuevas ni llamadas a proveedores:

1. Ejecutar la consulta **SELECT** exacta en el ledger autorizado bajo
   control del propietario; verificar que responde un único informe.
2. Validar ese agregado con `validate_owner_snapshot` (marca UTC, ventana
   de 90 días, valores finitos, conteos coherentes y estructura cerrada).
   Si no cumple, no publicarlo. Nunca guardar datos subyacentes en el caché
   ni el repositorio.
3. En el destino de caché ya autorizado publicar únicamente esa instantánea
   con `name='gd-nba-market-owner-audit-v1'`, `updated=report.as_of` y
   `data=JSON del informe`, usando INSERT con conflicto condicionado a que
   la fecha no retroceda. No tocar los demás registros de `model_cache`.
   Mantener el recurso privado; como máximo una renovación diaria en el
   flujo operativo existente y solo si una consulta nueva la justifica.
4. Confirmar la lectura por la ruta privada y comprobar que no hay métricas
   al faltar, caducar (>36 h), adelantarse al reloj o alterarse el informe.
   No falsear la marca de observación; un informe antiguo no demuestra
   una captura nueva.

La alternativa no sustituye a la auditoría directa cuando esta funciona,
no cambia las condiciones de fuente o uso y no entrena un modelo. El
consenso retrospectivo de NBA no es una señal predictiva de Golden Bot.

### Arranque privado obligatorio en Render

En Render (`RENDER=true`), `GOLDEN_PERSONAL_MODE=1` es obligatorio: si falta o no es `1`, el arranque HTTP falla antes de habilitar el archivo público. También se exige `APP_PASSWORD` conforme a la validación existente. El archivo local, fuera de Render, conserva su modo anterior. El servicio comprobado usa `run:app`; este control es compartido por los puntos de entrada Flask y WSGI. No aplicar automáticamente el Blueprint histórico `render.yaml` ni sustituir las conexiones de base de datos del servicio existente: su comando y configuración deben revisarse contra producción por separado.

## Portada pública sin datos y acceso personal

En el servicio desplegado `run:app`, solo GET/HEAD de la raíz exacta sin consulta
sirven `public/welcome.html`, una página estática sin datos ni dependencias de red.
El botón Iniciar sesión dirige a `/signals/trends/`, que conserva el desafío
HTTP Basic existente; no se almacenan ni se transmiten contraseñas mediante
un formulario nuevo. El modo local de archivo y la fábrica Flask no cambian.
Las rutas de datos, API, scripts privados, variantes de la raíz y escrituras
siguen protegidas. La portada usa una ilustración etiquetada, no estadísticas
reales ni fotos de terceros. En la aplicación privada, navegación rápida, paleta
Golden y bloques desplegables de compañero/contexto simplifican el flujo sin
modificar cálculos, filtros ni reglas de cobertura.
