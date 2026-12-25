# Golden Tips Analytics V11 · Fútbol abierto

La entrada run.py fuerza BETA_MODE=1, COMMERCIAL_ENABLED=1 (cuentas y portal) y AUTO_SYNC=0 incluso si el entorno conservaba otras opciones. No se registran rutas de consulta a proveedores ni se habilita el programador de sincronización. Los módulos anteriores se conservan por compatibilidad con las pruebas y no se sirven en esta beta. El despliegue existente no cambia al crear esta rama.

## Procedencia
Las diez tablas JSON de app/open_data provienen de [OpenFootball](https://github.com/openfootball/football.json/tree/d2e7f3a19cc33c927bc094a6206e6251475cfa20) bajo [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/deed.es). Cada archivo indica el identificador de revisión y la ruta originales. Se conservaron solo fecha, nombres de los dos equipos y goles al final del encuentro (score.ft). No se incluyen escudos, fotografías, cuotas, ni datos de otras fuentes. Los nombres identifican a los participantes. No existe afiliación oficial.

Se incluyeron 3.380 marcadores de cinco ligas europeas, temporadas 2024-25 y 2025-26. Consulta /cobertura para el desglose. La copia es histórica y estática. Se omiten los partidos sin resultado. Las posiciones se calculan con tres puntos por victoria, uno por empate y desempate por diferencia de goles y goles anotados. No se aplican sanciones ni reglas especiales. La simulación de Poisson utiliza los promedios de la temporada seleccionada y no es una validación predictiva.

## Operación
Las cuentas y comentarios usan la base configurada. Para lanzar en Render, respaldar la base y revisar su fecha de expiración, conservar APP_PASSWORD y SECRET_KEY privados, configurar PUBLIC_CONTACT y PUBLIC_BASE_URL con origen HTTPS, revisar privacidad y términos y probar el servicio. Por defecto PUBLIC_INDEXING=0. No se precisa clave deportiva. No activar el servicio anterior en paralelo si se quiere detener su sincronización. No hay planes comerciales, patrocinadores ni publicidad activa en la beta.
