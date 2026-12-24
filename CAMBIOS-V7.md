# Golden Tips Analytics V7 — Elite Edition

**Fecha:** 24 de diciembre de 2026  
**Base:** Golden-Tips-Analytics-V6-Professional.zip

## Cambios
- Sistema visual propio: azul petróleo, esmeralda y dorado, estados y acentos por deporte.
- Portada comercial renovada, imagen deportiva existente mejor aprovechada, métricas de cobertura separadas y seis tarjetas de deportes.
- Dashboard de inteligencia con indicadores de datos, tarjetas de encuentros, selector Próximos/Hoy/Finalizados, filtro por deporte, marcadores, origen y acceso al análisis. Cada cifra se calcula de la base seleccionada.
- Gráfico de cobertura por deporte, tarjetas de acceso rápido, comparador, trazabilidad y visualización histórica.
- Coherencia visual de calendarios, mercados, player props, modelos, formularios y páginas comerciales.
- Adaptación a móvil, estados accesibles de filtros y controles, mejor manejo de nombres largos y tablas desplazables.
- La primera visita del dashboard usa demo salvo que ya exista elección guardada. La nueva configuración de ejemplo desactiva sincronización automática para no consumir solicitudes durante la prueba inicial.

## Compatibilidad
La V7 no reemplaza el motor ni altera el esquema de bases de datos de V6. Se conservan los proveedores, las rutas, el laboratorio de video, las cuentas, las autorizaciones y los módulos de análisis. El endpoint de salud sigue reportando la versión del backend existente (6.0.0 comercial o 4.0.0 privado); V7 designa la interfaz. Los logotipos reales solo aparecen si vienen de una fuente y están disponibles; en caso contrario se muestran iniciales.

## Pruebas
- 45 pruebas automatizadas de Python (42 de V6 y 3 nuevas), con bases temporales.
- Revisión de sintaxis JavaScript.
- Navegador Chromium: portada, calendario, ficha, login, dashboard demo, filtros, navegación al centro de partido, mercados, player props y modelos. Revisión visual de escritorio y móvil a 390 px, sin desbordamiento horizontal global; las tablas y pestañas que lo requieren se desplazan dentro de su contenedor.
- Las capturas son de la aplicación ejecutada con los datos de demostración, no prototipos independientes.

## Límites y próximos pasos
No se verificaron proveedores de datos reales ni derechos de redistribución: requieren tus credenciales privadas y condiciones autorizadas. No se desplegó a Render ni se modificó GitHub. No se ensayó una migración sobre tu base personal ni se ejecutó en Windows físico; se verificó el backend y Chromium en un entorno de pruebas. Los modelos siguen siendo experimentales y las estimaciones no garantizan resultados.
