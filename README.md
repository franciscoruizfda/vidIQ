# Canal Lab

Estudio personal para explorar canales de YouTube y preparar videos largos.

## Abrir

- Web: https://franciscoruizfda.github.io/vidIQ/
- Windows: descargar `docs/canal-lab-windows.zip`, extraer y abrir `Iniciar.cmd`.
- Código de la aplicación local: `app/`. Requiere Python 3.11 o posterior.

## Qué incluye la web

GitHub Pages publica únicamente `docs/`. Permite abrir un historial JSON exportado por la aplicación, explorar sus métricas y curvas guardadas, reproducir un video local, capturar fotogramas y preparar un pedido para la skill. Los archivos se procesan en el navegador y no se suben a GitHub. El historial permanece en memoria hasta cerrar o recargar.

## Qué requiere la aplicación local

Conectar canales mediante OAuth de Google, sincronizar estadísticas, consultar retención y solicitar análisis audiovisual con Gemini. La configuración está en `app/LEEME.txt`. El análisis con IA requiere una clave propia y puede tener costo. No hay un predictor de viralidad validado.

La sincronización recorre el catálogo accesible completo; el informe de IA usa una muestra explícita de hasta 60 videos de referencia. No analiza automáticamente el audiovisual de todos los videos del canal.

No incluir credenciales, tokens, carpetas `data`, videos privados ni bases de datos en este repositorio público. El ZIP publicado contiene solo código e instrucciones. Para uso íntegramente remoto falta implementar y desplegar un servidor protegido.

## Validación

En `app/`: `py -3 -m unittest discover -s tests -v`.
Las integraciones externas se prueban con respuestas simuladas; cada usuario debe validar su conexión real.
