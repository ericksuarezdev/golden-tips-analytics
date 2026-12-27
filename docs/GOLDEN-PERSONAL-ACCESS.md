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
Confirmar por separado las fechas y filas en Neon; en el plan gratuito,
la suspensión del servicio o un reinicio durante el lote pueden interrumpirlo.
