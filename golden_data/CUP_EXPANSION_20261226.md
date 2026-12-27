# Ampliación gratuita de copas · 26 de diciembre de 2026

Se incorporan únicamente marcadores a 90 minutos (sin prórroga ni tanda de penales) desde los archivos OpenFootball con licencia CC0-1.0 verificada en la revisión exacta. No se descargaron imágenes, escudos ni datos de proveedores restringidos.

| Edición | Partidos en la instantánea | Cobertura |
|---|---:|---|
| Sudamericana 2024 | 157 | Completa según el archivo fuente |
| Sudamericana 2025 | 64 | Parcial; hasta 24/04/2025, no inferir faltantes |
| Europa League 2024-25 | 189 | Fase de liga y eliminatorias; no clasificatorias |
| Eurocopa 2024 | 51 | Fase final |
| Total | 461 | |

Las revisiones exactas y enlaces de licencia se almacenan en `golden_data/cup_data.py`. El archivo normalizado es `golden_data/cups_extra.json`. Las ediciones quedan visibles en `/copas/` tras integrar y desplegar; la carga inicial de Golden Data incorpora las mismas filas al esquema `gd_matches` mediante `seed_additional_cups`. El importador conserva las desactivaciones de fuentes (no vuelve a activar una fuente revocada), excluye fallos administrativos y es idempotente en SQLite. Es un archivo fijo: no promete actualización diaria de estas copas. No se modificó Render ni su PostgreSQL remoto.

Prueba local (módulos de datos y SQLite, sin credenciales): `python -m unittest discover -s tests -p 'test_cup_additional.py' -v` pasó 2 pruebas. La suite completa y la interfaz /copas/ deben validarse en CI antes de fusionar. Las cifras representan cobertura del archivo, no una auditoría independiente contra organismos deportivos.

Para NBA se prioriza el archivo ya revisado, los marcadores de proveedores que permitan ese uso y las fuentes con derechos trazables. No se incorporan los datasets de Kaggle/Hugging Face que reempaquetan NBA Stats sin comprobar las condiciones aguas arriba. Clutch publica sus propias probabilidades bajo CC BY 4.0 (https://clutchledger.com/data/); puede servir como referencia externa, no como predicción propia.
