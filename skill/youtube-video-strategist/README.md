# youtube-video-strategist

Skill para analizar a fondo videos públicos de YouTube y decidir cómo hacer que rindan mejor:
título, miniatura, descripción, etiquetas, SEO, gancho y estructura (desde la transcripción),
engagement relativo, contexto del canal (outliers) y competencia en la búsqueda.

- `SKILL.md`: instrucciones y flujo de trabajo.
- `scripts/`: obtención de datos públicos y cálculos deterministas (Python 3.9+, solo biblioteca estándar;
  opcionales `yt-dlp`, `pillow` y la variable `YOUTUBE_API_KEY`).
- `references/`: guías para la lectura editorial (títulos, miniaturas, SEO, gancho y retención,
  competencia, métricas del propietario, pronósticos, plantilla del informe).
- `tests/`: pruebas sin red: `python3 -m unittest discover -s tests -v`.

Flujo rápido:

```bash
python3 scripts/fetch_video.py "https://youtu.be/ID" --out analisis/ID
python3 scripts/fetch_channel.py "@canal" --out analisis/ID
python3 scripts/search_videos.py "frase clave" --out analisis/ID --exclude ID
python3 scripts/analyze_video.py analisis/ID
```

Sin acceso de red a YouTube: `scripts/manual_input.py` arma la misma carpeta con datos copiados de la página.

Los puntajes son una rúbrica editorial, no una predicción. Con datos públicos no hay CTR, impresiones ni
retención de videos ajenos.

Para instalarla, comprimí la carpeta `youtube-video-strategist` en un ZIP (o usá `docs/youtube-video-strategist.zip`)
y subila en Claude → Configuración → Capacidades → Skills.
