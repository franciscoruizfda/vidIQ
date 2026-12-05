# Lupa: app local para analizar videos de YouTube

Pegás el enlace de un video público y Lupa te muestra, en el navegador, qué cambiar para que rinda mejor:
título, miniatura (vista a tamaño celular y entre la competencia), descripción, capítulos, etiquetas, SEO,
gancho de los primeros 30 segundos y ritmo (desde la transcripción), engagement frente al canal y la
competencia, y recomendaciones priorizadas. Usa el motor de la skill `skill/youtube-video-strategist`.

Corre en tu computadora (macOS, Windows o Linux) y se abre en `http://127.0.0.1:8770`. No se publica en internet.

## Abrir

1. Descargá el repositorio (botón **Code → Download ZIP** en GitHub, o `git clone`). Lupa necesita la carpeta
   `skill/` al lado de `analizador/`.
2. **Mac:** doble clic en `analizador/Abrir Lupa.command`. Si macOS lo bloquea, clic derecho → Abrir.
   O desde la Terminal: `cd analizador && python3 server.py`.
   **Windows:** doble clic en `analizador/Abrir Lupa.cmd`.
3. La primera vez instala `yt-dlp` y `Pillow` para tu usuario. Requiere Python 3.9 o posterior.

Para cerrar: Ctrl+C en la ventana de la Terminal. Otro puerto: `python3 server.py --port 8780`.

## Qué podés hacer

- **Analizar**: pegás el enlace; obtiene datos, miniatura, transcripción, videos del canal y competencia de la búsqueda.
- **Ejemplos que funcionaron**: cada recomendación muestra videos comparables a los que les fue bien haciendo
  eso, con cifras (mediana de vistas por día de los que lo hacen frente a los que no). La pestaña homónima reúne
  los videos similares con mejor rendimiento y los rasgos que más los separan del resto.
- **Variantes A/B/C**: cargás 2 o 3 títulos y miniaturas (las de una prueba «Probar y comparar», que YouTube no hace
  públicas) y Lupa las compara lado a lado, contra lo que funciona en la muestra y dentro de un feed simulado con la
  competencia real, a tamaño normal y móvil.
- **Carga manual**: si la descarga falla, pegás título, cifras, descripción, transcripción y competidores.
- **Ideas de palabras clave**: autocompletado de YouTube expandido.
- **Copiar pedido para Claude**: copia el informe con las instrucciones para que Claude (con la skill) escriba
  variantes de título, conceptos de miniatura y la apertura reescrita.
- **Ajustes**: API key de YouTube Data (opcional, más estable que yt-dlp).

## Datos y privacidad

Los análisis se guardan en `analizador/data/` (excluida de Git). La API key, si la cargás, queda en
`data/config.json` sin cifrar y con permisos solo para tu usuario. El servidor solo escucha en 127.0.0.1,
rechaza pedidos de otros sitios y no tiene usuarios ni contraseñas.

Los puntajes son una rúbrica editorial, no una predicción de vistas. Con datos públicos no hay CTR,
impresiones ni retención de videos ajenos.

## Pruebas

`python3 -m unittest discover -s tests -v` (sin red).
