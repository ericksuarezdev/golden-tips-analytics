# Actualización controlada en GitHub y Render

**Estado V8.1 (24/12/2026):** la instalación aquí descrita ya se sustituyó por el servicio gratuito existente `golden-tips-analytics-v8`. El `render.yaml` actual es un Blueprint específico de esta cuenta; referencia PostgreSQL y claves de servicios existentes de forma privada. No debe usarse sin revisar esos nombres en otra cuenta. Los pasos siguientes documentan la migración original.

Repositorio verificado: https://github.com/ericksuarezdev/golden-tips-analytics
Rama original observada: main (MVP 0.1). V8 es un proyecto Flask completo, no un simple parche de README sobre aquel MVP Flask de un solo archivo.

1. Conecta GitHub con permisos de escritura para ese repositorio. No compartas contraseñas ni tokens en el chat.
2. Crea una rama V8 desde el main remoto, sin reinicializar el historial ni utilizar force-push. Comprueba el commit actual y revisa cambios remotos posteriores.
3. Sube el **contenido** de esta carpeta (no el ZIP). El nuevo punto de entrada es run.py y los módulos/estáticos están dentro de app/. Los archivos antiguos app.py y static/ y requests.txt deben revisarse y retirarse de la rama si efectivamente son únicamente el MVP anterior, para evitar conflicto o confusión; permanecen accesibles en el historial de main.
4. No subas .env, .venv, data, backups, claves de API ni archivos privados. El ZIP excluye esos datos. .env.example solo contiene nombres y configuración de ejemplo.
5. Abre pull request, revisa el diff y ejecuta las pruebas de GitHub Actions. Une a main solamente después de verificar el cambio y preparar restauración.
6. En Render, verifica primero qué repositorio, rama y servicio usa la instalación existente. No cambies parámetros de producción sin hacer una copia completa validada. El archivo render.yaml es una guía para instalación nueva; no reemplaza automáticamente tu configuración de Render existente.
7. Para un servicio de prueba, conserva AUTO_SYNC=0, usa una base separada y configura secretos privados. Build: pip install -r requirements.txt. Start: gunicorn --workers 1 --threads 4 --timeout 90 run:app. Health: /api/health. Debe incluir release 8.1.0. Verifica roles, demo, datos y persistencia antes de cambiar el servicio principal.
8. Cuando autorices datos reales, configura claves y derechos de uso de los proveedores. No activar redistribución comercial por defecto.

## Compatibilidad al migrar desde el MVP

- Si Render usaba gunicorn app:app, actualiza manualmente su Start Command a gunicorn --workers 1 --threads 4 --timeout 90 run:app después de hacer una copia y probar en un servicio separado.
- Si usaba requests.txt, cambia Build Command a pip install -r requirements.txt.
- La clave antigua ODDS_API_KEY debe configurarse como THE_ODDS_API_KEY en el nuevo servicio, sin incluir su valor en GitHub.
- Configura APP_PASSWORD y un SECRET_KEY privado antes de desplegar. Si usas PostgreSQL, conserva la URL privada y verifica la base de prueba.
- No activar sincronización automática ni publicación comercial sin verificar fuentes, derechos y límites de las APIs.

## Copias

Windows (SQLite): ejecuta COPIA_COMPLETA.bat. La copia completa debe permanecer privada y fuera de Git.
PostgreSQL: con pg_dump y pg_restore disponibles, usa COPIA_COMPLETA.py. Haz una restauración de prueba en una base nueva; no apuntes a una base activa.
Las copias JSON deportivas anteriores siguen siendo compatibles como exportación parcial. 
