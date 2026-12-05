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
- **Carga manual**: si la descarga falla, pegás título, cifras, descripción, transcripción y competidores.
- **Ideas de palabras clave**: autocompletado de YouTube expandido.
- **Copiar pedido para Claude**: copia el informe con las instrucciones para que Claude (con la skill) escriba
  variantes de título, conceptos de miniatura y la apertura reescrita.
- **Prueba A/B/C**: si el video tiene una prueba de títulos o miniaturas activa («Probar y comparar»), Lupa la
  detecta buscándolo 12 veces como espectadores anónimos distintos, muestra cada variante y la compara con videos
  del tema. Quién gana solo se ve en YouTube Studio (YouTube decide por tiempo de reproducción).
  En la misma pestaña podés comparar 2 o 3 variantes propias (títulos y miniaturas que subís, o las detectadas):
  rúbrica de cada una, si hacen lo que funciona en el tema y cómo se verían en un feed con la competencia real,
  a tamaño normal y móvil.
- **Ejemplos del tema**: cada consejo comparable (mayúsculas, largo, palabra clave, miniatura…) viene con videos
  reales del mismo tema que lo hacen y funcionan, y con la comparación de rendimiento entre los que siguen la regla
  y los que no. Si en tu nicho la regla no se cumple, Lupa lo dice y baja la prioridad.
- **Mis canales** (cuenta de Google, solo lectura): ves tus videos, incluidos privados y no listados, y al analizar
  uno de tus videos se suman tus datos de YouTube Analytics: % visto frente a tus otros videos, curva de retención
  con lo que se dice en cada caída, fuentes de tráfico, búsquedas que traen vistas y videos junto a los que te
  sugieren. Requiere crear una vez un cliente OAuth gratis en Google
  Cloud (los pasos están en Ajustes). Aparecen tu canal y las cuentas de marca que administrás; un permiso de
  editor dado desde YouTube Studio no da acceso por la API.
- **Ajustes**: API key de YouTube Data (opcional) y cliente OAuth de Google.

## Datos y privacidad

Los análisis se guardan en `analizador/data/` (excluida de Git). La API key, si la cargás, queda en
`data/config.json` sin cifrar y con permisos solo para tu usuario. Los tokens de Google van en `data/secure.json`,
cifrados con DPAPI en Windows (solo tu usuario de Windows puede abrirlos). Para revocar el acceso:
https://myaccount.google.com/connections. El servidor solo escucha en 127.0.0.1,
rechaza pedidos de otros sitios y no tiene usuarios ni contraseñas.

Los puntajes son una rúbrica editorial, no una predicción de vistas. Con datos públicos no hay CTR,
impresiones ni retención de videos ajenos.

## Pruebas

`python3 -m unittest discover -s tests -v` (sin red).
