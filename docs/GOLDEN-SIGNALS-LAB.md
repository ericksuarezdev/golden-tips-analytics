# Golden Signals: evaluación histórica (fase inicial)

Se agrega el evaluador estadístico independiente `app/engine/signal_lab.py`.
En el backend Flask habilitado para Golden Personal, el propietario puede
evaluar registros mediante `POST /api/analytics/signals/evaluate-history`.
El servidor independiente `run:app` es de solo lectura y no ofrece la ruta.

El evaluador requiere un deporte, mercado y versión de modelo, y registros
con evento único, fuente, probabilidad pronosticada, resultado binario y
cuotas completas de dos o tres resultados mutuamente excluyentes, de un
mismo operador, línea y momento. Las cuotas deben corresponder a la selección
mediante un índice basado en cero. No mezclar mercados ni versiones. Las
marcas ISO 8601 con zona horaria deben separar corte de entrenamiento,
pronóstico, inicio, observación del resultado y observación de cuotas.

Se comprueba que la cuota era conocida al pronosticar (no más antigua que
24 horas para este evaluador inicial), que el pronóstico precedía al evento,
que el resultado está disponible al momento de evaluación y que no se
duplican eventos. Se excluyen nulos, pushes y resultados pendientes; no se
deben convertir en pérdidas. Calcula Brier, log loss, frecuencia y bins de
calibración, y compara ambos errores con la referencia de mercado normalizada
sin margen. El mínimo descriptivo inicial de 200 eventos no es prueba de
calibración ni de rentabilidad. No hay etiquetas de confianza alta ni
recomendaciones, ejecución de apuestas o resultados inventados.

El sistema aún no reconstruye la disponibilidad real de todas las variables
del entrenamiento, ni valida permisos de origen o correlaciones entre eventos.
El módulo confía en los metadatos aportados; falta enlazarlo con snapshots
autorizados, registros de predicción inmutables y una validación prospectiva
antes de entrenar o certificar cualquier modelo.

Ejecutar pruebas:
```sh
python -m unittest discover -s tests -p 'test_signal_lab.py' -v
python -m unittest discover -s tests -p 'test_signal_endpoint.py' -v
```
