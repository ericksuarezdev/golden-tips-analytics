# Continuidad de Jornada

Jornada solo necesita las tablas quota_usage y model_cache. El archivo histórico se reconstruye desde los conjuntos versionados. El laboratorio di y los usuarios quedan fuera de este procedimiento.

1. Mantener operativo el servicio anterior. Hacer un ensayo en una base PostgreSQL vacía con el respaldo deportivo privado de versión 4 que incluya los contadores y las capturas de Jornada. Nunca subir respaldos o conexiones a GitHub.
2. Guardar el destino de prueba como GOLDEN_RESTORE_URL en un entorno privado. Usar la conexión directa con TLS del proveedor. Desde la raíz del proyecto ejecutar `python -m golden_data.recover_jornada RUTA_AL_RESPALDO`. El ensayo crea tablas en una transacción, compara cada fila y revierte al terminar.
3. Antes del cambio, detener las consultas nuevas con GOLDEN_DAY=0. Verificar que los otros servicios no estén usando la misma clave y renovar el respaldo. Conservar los contadores mensuales y diarios para no duplicar consumo.
4. Repetir el ensayo y ejecutar el comando con --apply únicamente en el destino vacío definitivo. Solo se copian los contadores y las entradas de caché golden-day-v1-. El resto del respaldo privado se conserva aparte y no se publica.
5. Probar con un servicio aislado. Cambiar la conexión únicamente de la beta pública, comprobar el panel, las tres ligas y los límites. Volver a activar GOLDEN_DAY. No apuntar servicios antiguos a una base que solo contiene las dos tablas.
6. Ante fallos, desactivar las consultas, conciliar los créditos usados después del cambio y restablecer el destino anterior. No eliminar la base anterior durante la verificación.

El procedimiento no migra automáticamente la cuenta ni crea un proveedor. En GitHub Actions la prueba utiliza datos sintéticos dentro de un esquema que se revierte.
