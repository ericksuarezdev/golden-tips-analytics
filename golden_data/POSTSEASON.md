# NBA playoffs

Datos adaptados de los colaboradores de Wikipedia en inglés, bajo [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Esta misma licencia se aplica a la adaptación de datos en postseason.json. Se seleccionaron fechas y resultados, se ordenaron cronológicamente y se situó al equipo local en primer lugar. No se incluyen imágenes ni logotipos.

- [2022 NBA playoffs](https://en.wikipedia.org/w/index.php?oldid=1393218608) · 87 partidos
- [2023 NBA playoffs](https://en.wikipedia.org/w/index.php?oldid=1392590884) · 84 partidos
- [2024 NBA playoffs](https://en.wikipedia.org/w/index.php?oldid=1392591519) · 82 partidos
- [2025 NBA playoffs](https://en.wikipedia.org/w/index.php?oldid=1392592340) · 84 partidos
- [2026 NBA playoffs](https://en.wikipedia.org/w/index.php?oldid=1393276821) · 85 partidos

Para reconstruir el archivo, guarda las páginas HTML en un directorio como play2022, play2023, play2024, play2025 y play2026. Con beautifulsoup4 instalado, ejecuta `python tools/playoffs.py DIRECTORIO` desde la raíz. Se comprueban la suma de periodos y las 15 series al mejor de siete por año. La validación es interna a la fuente. No cubre play-in ni liga regular.
