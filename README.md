# Canal Lab

Estudio personal para explorar canales de YouTube y preparar videos largos.

## Abrir

- Web: https://franciscoruizfda.github.io/vidIQ/
- Windows: descargar `docs/canal-lab-windows.zip`, extraer y abrir `Iniciar.cmd`.
- Código de la aplicación local: `app/`. Requiere Python 3.11 o posterior.

## Lupa: app para analizar videos

`analizador/` es una app local (macOS, Windows, Linux) que se abre en el navegador: pegás el enlace de un video público y muestra el análisis completo con pestañas (resumen priorizado, miniatura, título y SEO, gancho y ritmo, canal, competencia, transcripción). En Mac: doble clic en `analizador/Abrir Lupa.command`. Detalles en `analizador/README.md`.

## Skill de análisis de videos

`skill/youtube-video-strategist/` contiene la skill para Claude que analiza a fondo videos públicos de YouTube: título, miniatura (métricas y vistas previas a tamaño móvil), descripción, capítulos, etiquetas, SEO y palabras clave, gancho y estructura desde la transcripción, engagement relativo, outliers del canal y competencia en la búsqueda. Entrega recomendaciones priorizadas, variantes de título y miniatura, apertura reescrita y un plan de prueba. Instrucciones en `skill/youtube-video-strategist/README.md`. El ZIP para instalarla se publica en `docs/youtube-video-strategist.zip`; regeneralo después de cambiar la skill:

```bash
cd skill && rm -f ../docs/youtube-video-strategist.zip && zip -qr -X ../docs/youtube-video-strategist.zip youtube-video-strategist -x '*/tests/*' -x '*__pycache__*'
```

Pruebas de la skill: `cd skill/youtube-video-strategist && python3 -m unittest discover -s tests -v`.

## Qué incluye la web

GitHub Pages publica únicamente `docs/`. Permite abrir un historial JSON exportado por la aplicación, explorar sus métricas y curvas guardadas, reproducir un video local, capturar fotogramas y preparar un pedido para la skill. Los archivos se procesan en el navegador y no se suben a GitHub. El historial permanece en memoria hasta cerrar o recargar.

## Qué requiere la aplicación local

Conectar canales mediante OAuth de Google, sincronizar estadísticas, consultar retención y solicitar análisis audiovisual con Gemini. La configuración está en `app/LEEME.txt`. El análisis con IA requiere una clave propia y puede tener costo. No hay un predictor de viralidad validado.

La sincronización recorre el catálogo accesible completo; el informe de IA usa una muestra explícita de hasta 60 videos de referencia. No analiza automáticamente el audiovisual de todos los videos del canal.

No incluir credenciales, tokens, carpetas `data`, videos privados ni bases de datos en este repositorio público. El ZIP publicado contiene solo código e instrucciones. Para uso íntegramente remoto falta implementar y desplegar un servidor protegido.

## Validación

En `app/`: `py -3 -m unittest discover -s tests -v`.
Las integraciones externas se prueban con respuestas simuladas; cada usuario debe validar su conexión real.
