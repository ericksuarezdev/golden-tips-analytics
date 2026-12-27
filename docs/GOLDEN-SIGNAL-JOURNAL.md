# Golden Signals · diario prospectivo v1

Panel privado: `/signals/journal/`. El diario no extrae datos de proveedores ni
entrena, propone o ejecuta apuestas. La versión inicial admite solamente fútbol
(1X2 a 90 minutos, API-Football FT) y NBA (ganador del partido completo,
ESPN status_final). Otros estados finales, incluidos fútbol con prórroga/penaltis,
NBA empate inválido, y observaciones sin fecha, no se liquidan.

## Datos y permisos

- La lista consulta eventos ya almacenados en `events`: fuente admitida,
  estado programado, inicio en los próximos 7 días y calendario actualizado
  dentro de 48 horas. Se excluye cualquier marcador o resultado previo.
- El propietario debe declarar la autorización aplicable al calendario y las
  cuotas, identificar una fuente/casa y aportar la instantánea completa de un
  mismo mercado y la versión del modelo con fecha de corte. La declaración
  no prueba licencias, autenticidad de las cuotas ni entrenamiento real.
- Las cuotas deben haberse observado antes del registro y tener como máximo
  24 horas; el servidor asigna la fecha del pronóstico. No acepta fecha de
  registro ni resultado aportados por el cliente.
- Las cuotas siguen orden local, empate, visitante en fútbol; local, visitante
  en NBA. No se aceptan mercados incompletos.
- No se reconstruyen históricos ni se reclasifican muestras seleccionadas
  a posteriori. No se generan pronósticos automáticamente.

## Persistencia y correcciones

En el servicio Render se exige `DATABASE_URL` PostgreSQL. No se usa SQLite,
archivos temporales ni demo como alternativa de producción. El primer registro
válido crea, en la misma transacción, dos tablas nuevas:
`golden_signal_forecasts_v1` y `golden_signal_settlements_v1`. Las consultas
antes del primer registro no crean tablas. No se altera la tabla existente
`predictions`, ni se escribe en producción durante pruebas.

La aplicación solo inserta pronósticos/ liquidaciones. La restricción única
por fuente, identificador externo, mercado y versión evita la reescritura.
Se conserva el resultado original; si la identidad, inicio, marcador o fecha
observada cambian, la evaluación marca revisión requerida y excluye ese
registro. La inmutabilidad es una regla de aplicación, no una garantía
criptográfica o un permiso de base de datos de solo inserción. Un administrador
de PostgreSQL todavía puede alterar tablas. Las copias y el control de acceso
deben incluir estas tablas.

La evaluación separa modelos y deportes, compara probabilidades sin margen,
Brier y log loss con resultados válidos, y conserva los errores. Una muestra
mínima no certifica calidad, independencia o rentabilidad. No hay selección
ni tamaño de apuesta recomendados.

## Pruebas

Contratos iguales en SQLite y PostgreSQL aislado; endpoint real standalone
con credenciales sintéticas y prueba de Chromium móvil/escritorio. Ningún
fixture procede de producción.
