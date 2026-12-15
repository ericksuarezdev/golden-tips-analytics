# Sports Analytics Pro — MVP 0.1

Aplicación inicial para pruebas locales. Incluye:
- PWA adaptable a móvil y escritorio.
- API local con FastAPI.
- Calculadora de EV, cuota justa y probabilidad implícita.
- Registro SQLite de pronósticos y cálculo de ROI.
- Endpoint de distribución Poisson.
- Escáner con registros ficticios claramente etiquetados como DEMO.

## Requisitos
Python 3.10 o superior.

## Ejecutar en Windows
1. Descomprime la carpeta.
2. Abre una terminal dentro de `sports_analytics_pro`.
3. Ejecuta:
   `py -m venv .venv`
   `.venv\\Scripts\\activate`
   `pip install -r requirements.txt`
   `uvicorn app:app --reload`
4. Abre http://127.0.0.1:8000

## Ejecutar en macOS / Linux
`python3 -m venv .venv`
`source .venv/bin/activate`
`pip install -r requirements.txt`
`uvicorn app:app --reload`
Abre http://127.0.0.1:8000

## Android
La forma más sencilla de probar esta primera versión es ejecutarla en un computador y abrir su dirección local desde el mismo equipo. Para usarla desde Android en la misma red Wi-Fi, ejecuta:
`uvicorn app:app --host 0.0.0.0 --port 8000`
y abre `http://IP-LOCAL-DEL-COMPUTADOR:8000` en el móvil. La instalación PWA requiere contexto seguro (HTTPS o localhost); la dirección LAN HTTP puede servir para probar, pero no garantiza instalación offline en Android.

## Endpoints
- `GET /api/health`
- `GET /api/scan` (solo datos DEMO)
- `POST /api/ev`
- `GET /api/bets`
- `POST /api/bets`
- `PATCH /api/bets/{id}?result=win|loss|void|pending`
- `GET /api/performance`
- `GET /api/poisson?lam=1.4`

## Seguridad y datos
- No introduzcas claves API en JavaScript del navegador.
- No hay proveedores de datos deportivos ni casas de apuestas conectadas todavía.
- El escáner no debe mostrar datos de ejemplo como pronósticos reales.
- Antes de publicar en internet, añade autenticación, HTTPS, gestión de secretos, límites de uso, copias de seguridad y validación de entradas.
- El ROI se calcula sobre apuestas liquidadas; no es garantía de rentabilidad futura.

## Próxima fase
Crear adaptadores independientes para estadísticas NBA y fútbol, normalizar eventos/mercados/cuotas, almacenar snapshots históricos y validar modelos con backtesting temporal. Comparar la disponibilidad, cobertura, licencias y límites de los proveedores gratuitos antes de elegirlos.
