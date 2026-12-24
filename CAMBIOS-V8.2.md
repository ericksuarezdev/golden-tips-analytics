# Golden Tips Analytics V8.2 — cobertura gratuita

- Fútbol: fuente pública ESPN alternativa a API-Football para ocho ligas, incluida Colombia Primera A. Ventanas de siete días; no consume la cuota de API-Football.
- Catálogo de escudos y participantes con búsqueda, filtro deportivo y paginación. Solo se conservan imágenes HTTPS de hosts deportivos permitidos y entregadas por la fuente.
- Estadísticas individuales observadas: fútbol, NBA, NFL, NHL, MLB; tenis individual con sets y juegos a partir de marcadores completos. No se atribuyen cifras a suplentes sin evidencia de participación.
- Importación histórica acotada y estacional, incluso cuando no hay encuentros hoy. No es un histórico retrospectivo completo. Los resultados se registran con la fecha de observación real.
- Búsqueda de jugadores, fotografías suministradas por la fuente, escudo del equipo y estadísticas registradas por partido. Mejor diagnóstico de errores de API-Football y contadores por deporte.
- No requiere claves nuevas, servicios de pago, ni cambios de infraestructura. El sincronizador trabaja mientras Render está despierto; el almacenamiento debe mantenerse disponible.

## Límites
Los endpoints públicos de ESPN no son una API comercial con SLA. No garantizan todos los partidos, jugadores, clubes, estadísticas avanzadas ni disponibilidad continua. NHL y MLB tampoco garantizan cobertura y derechos de uso comercial para esta aplicación. Las imágenes, datos y cuotas pueden requerir autorización para redistribución comercial. La aplicación nunca sustituye valores ausentes por cifras inventadas. Los datos históricos nuevos no garantizan una ventaja predictiva. Las cuotas siguen sujetas a su proveedor y presupuesto local.
