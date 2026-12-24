# Golden Tips Analytics · V8.1 (24/12/2026)

## Trabajo realizado
- V8 sobre el repositorio principal, conservando historial.
- Blueprint de Render adoptó el servicio V8 existente. Sin recursos nuevos ni cambio del plan gratuito.
- PostgreSQL existente y claves API-Football / The Odds API referenciadas desde Render; secretos excluidos de Git.
- Sincronización automática con presupuestos locales de 80 solicitudes fútbol/día, 15 créditos cuotas/día y 450 créditos/mes (UTC). No son los límites reales del proveedor.
- Nuevos paneles Estado de conexiones (privado, base REAL, diagnóstico sin consultas externas) y Estadísticas de jugadores (fuente, filtros y modo real/demo).
- Normalización de observaciones reportadas de fútbol, NFL, NHL y MLB; NBA ya existente. Sólo encuentros finalizados; sin rellenar campos ausentes. Una consulta por ejecución y límites locales. Los parsers nuevos se comprueban con fixtures de prueba; disponibilidad real depende de la temporada y el proveedor.
- Verificación periódica de conexión para las APIs con clave y pasada inicial de cobertura de cuotas acotada a seis consultas, una vez, sin sustituir los límites diarios.
- Guardar la primera observación de marcador final sin alterar su fecha al repetir el mismo resultado. Una corrección conserva la fecha de la observación nueva; no se infiere hora de resultado a partir del inicio del partido. Histórico previo usa la actualización registrada, conservadora.
- Roles, demo aislado, validación temporal, conciliación reversible y verificación SQLite/PostgreSQL.

## Comprobación inicial en Render (V8 antes de los cambios de código V8.1)
- PostgreSQL migró y recibió 318 registros: 273 fútbol API-Football, 21 fútbol The Odds API, 20 NBA, 4 NFL.
- 471 capturas de cuota en EPL, región US.
- 416 observaciones individuales NBA; copia interna 47.045 bytes.
- Los seis calendarios respondieron. NHL, MLB y tenis devolvieron 0 registros para las fechas consultadas: respuesta válida no significa cobertura completa.
- El backfill de fútbol recibió un error del proveedor; no se inventan registros. La primera evaluación encontró muestra temporal insuficiente para un modelo validado.
- Los servicios antiguos están suspendidos, no eliminados: el V3 sigue siendo origen de referencias de claves. No eliminar hasta independizar las credenciales.

## Pendientes y motivo
- Mantener PostgreSQL antes de su fecha de expiración gratuita (22 enero 2027, 20:58 Colombia). Exportar/descargar y restaurar en una base independiente; copia dentro de la misma base no protege frente a su expiración.
- Render gratuito suspende procesos sin tráfico. No garantiza sincronización 24/7. No se usan pings artificiales ni servicios de pago. La copia interna es parcial.
- Cobertura histórica, lesiones y alineaciones: restricciones y ausencia de datos en días/competiciones concretos del proveedor; guardar fuentes y dejar que se acumulen resultados legítimos.
- Cuotas de casas colombianas, líneas por jugador fuera de NBA, y datos detallados de tenis, xG, tracking, vídeo, live: requieren cobertura y derechos de proveedores específicos, no simulaciones. Las cuotas US no representan el mercado colombiano.
- Validar fuera de muestra y calibrar con histórico suficiente. No publicar garantías, rendimiento o rentabilidad no verificados.
- Publicación comercial real, cobros y API de socios: desactivada redistribución real al público hasta tener los derechos de datos, privacidad, términos y medio de pago. El acceso de demostración continúa.
- Independizar las claves del V3 antes de eliminarlo definitivamente y conservar copias privadas.

## Parche V8.1.1
- La primera pasada de cuotas en V8.1 llegó a 1.460 capturas (762 fútbol, 84 NBA, 416 NFL, 198 NHL); MLB sin cuotas y tenis sin torneos activos en el catálogo.
- Corregido un error PostgreSQL de parámetros en la consulta de boxscores. Se fuerza una sola reejecución de las tareas fallidas, sin resetear consumo.
- La sonda de fútbol usa el endpoint de calendario real (el endpoint de estado administrativo fue rechazado). El rechazo de un endpoint no invalida las 273 filas ya recibidas. Se agregó prueba de integración del recolector en PostgreSQL.
