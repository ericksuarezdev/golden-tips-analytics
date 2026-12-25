# Golden Tips Analytics V9 — lanzamiento fútbol y NBA

## Base y cambios
La rama se construye sobre V8.3 (commit 60ccdcfe8a665ca40da632bade8ada9bec83e8ea), que incluye las mejoras de competiciones, escudos, catálogo y observaciones de jugadores de V8.1–V8.3.

- Lanzamiento predeterminado: fútbol y NBA. El portal público, la API empresarial y las consultas de las cuentas públicas quedan limitados a estos deportes. No se borran datos existentes; el administrador mantiene acceso privado a todos los deportes y conectores para futuras ampliaciones.
- Sincronización automática: el calendario, históricos, escudos y estadísticas se concentran en el alcance de lanzamiento, al igual que la rotación de cuotas. Las claves y cuotas de proveedores siguen siendo necesarias cuando corresponda. La disponibilidad gratuita y los derechos de uso no están garantizados.
- Tres planes exactamente, con configuración orientativa en pesos colombianos: Gratis (0 COP), Estándar (9.900 COP/mes), Premium (19.900 COP/mes). Los precios son propuestas editables, no cobros vigentes.
- Gratis: calendario, resultados, equipos, centro de partidos, favoritos. Estándar: estadísticas de jugadores, clasificaciones, props, cuotas y laboratorio de modelos; Premium: además validación temporal, informes CSV y anotación manual de video. Gratis y Estándar admiten campañas patrocinadas; Premium no las muestra ni registra sus impresiones.
- Los permisos se verifican en el servidor. Las cuentas existentes conservan su identidad y comienzan como Gratis. El administrador asigna o revoca planes en **Panel comercial > Usuarios y planes**; el vencimiento es inclusivo según fecha de Colombia. Un plan vencido retorna a Gratis. El esquema incorpora una tabla de grants sin cambiar cuentas existentes.
- La app no hace cargos, almacena datos de tarjetas ni integra una pasarela de pagos. La activación y los ingresos siguen siendo manuales. La publicidad existente es de patrocinadores administrados en el panel; no hay red externa de anuncios.

## Configuración
En .env: LAUNCH_SPORTS=football,nba; STANDARD_PRICE_COP=9900; PREMIUM_PRICE_COP=19900. Al configurar LAUNCH_SPORTS=all, vuelven los seis deportes a las superficies públicas y a la automatización. Mantener PUBLIC_REAL_DATA=0 y COMMERCIAL_API_REAL=0 mientras no estén autorizados los derechos de redistribución. No subir .env, claves, bases de datos ni backups.

Para probar: abrir una instalación nueva con ACTIVAR_COMERCIAL.bat; crear una cuenta de usuario independiente, iniciar como administrador, asignar un plan y verificar portal, dashboard y vencimiento. No usar la base de producción sin copia verificada. Ver LEEME-PRIMERO.txt.

## Pruebas y límites
- 70 pruebas locales ejecutadas: 69 correctas y 1 omisión (PostgreSQL requiere un servidor aislado). Validación sintáctica de todos los archivos JS.
- Incluye regresiones nuevas de publicidad por plan, asignación exclusivamente administrativa, vencimiento, permisos en servidor, alcance de deportes y rotación de cuotas.
- La prueba de integración PostgreSQL incluye ahora el ciclo de planes; deberá ejecutarse en CI con la base temporal.
- No se han verificado cobertura actual con credenciales reales, compra de feeds, pagos, licencias ni el despliegue de Render. El entorno local no cuenta con un ejecutable de Chromium operativo; no se pudo realizar revisión visual en navegador, aunque se verificaron respuestas HTML y sintaxis JS.
