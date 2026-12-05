# Competencia, outliers e ideas

## Elegir competidores

Dos fuentes complementarias:

- **Búsqueda** (`search_videos.py "frase" --region XX --lang es`): lo que compite por la misma intención. Indica región, idioma y fecha.
- **Selección manual** (`search_videos.py --ids ...`): videos que el usuario considera referencia, o los que aparecen como sugeridos junto al suyo (pídelos: los sugeridos no se obtienen por API).

Incluye resultados normales y bajos, no solo virales. Declara cuántos videos sustentan cada conclusión.

## Outliers

Un **outlier** rinde mucho más que lo habitual **en su propio canal**. Es la señal más útil para encontrar temas y empaquetados que funcionan, porque descuenta el tamaño del canal.

- `multiplicador = vistas del video / mediana de vistas del canal` (de `fetch_channel.py`).
- Compara con videos de antigüedad igual o mayor (`outlier_vs_older`) para no castigar a los recientes.
- Llamar «outlier» a ≥3× es una definición de trabajo, no un estándar de YouTube.
- En búsquedas, `views_per_sub ≥ 1` en canales chicos (`small_channel_breakouts`) indica que el tema atrae a gente que no es suscriptora.

## Qué extraer de un outlier ajeno

1. **Tema y ángulo:** ¿qué deseo/miedo toca? ¿Qué lo hace distinto de los otros resultados?
2. **Empaquetado:** estructura del título (fórmula, palabras), concepto de miniatura (sujeto, texto, contraste).
3. **Formato:** duración, estilo (tutorial, historia, prueba, lista), ritmo de la apertura (transcribe sus primeros 30 s).
4. **Momento:** ¿coincidió con una noticia, un lanzamiento, una tendencia? Eso no se repite.
5. **Transferibilidad:** ¿qué parte puede adaptar el usuario con su audiencia, recursos y credibilidad?

No recomiendes copiar: recomienda **la misma necesidad del público con un ángulo propio** y mejor ejecutado.

## Generar ideas de video desde el análisis

Para cada idea: título provisional · concepto de miniatura · público · por qué ahora · evidencia (outliers, búsquedas, comentarios) · esfuerzo · métrica de éxito. Fuentes de ideas:

- Outliers del propio canal → secuelas, versiones para otro público, «parte 2», el error opuesto.
- Outliers de canales del nicho → mismo deseo, otro ángulo.
- Frases de `keyword_suggestions.py` con pocos resultados recientes.
- Preguntas repetidas en comentarios (muestra autoseleccionada: tómalas como lenguaje del público, no como encuesta).
- Huecos en la búsqueda: resultados viejos, demasiado largos o demasiado básicos.

## Límites

Las vistas públicas son acumuladas: un video de 3 años no es comparable con uno de 1 semana. Los suscriptores actuales no son los que había al publicar. Las búsquedas están personalizadas. Sin datos del propietario no se conocen CTR, retención ni fuentes de tráfico de un video ajeno: no las estimes como si fueran medidas.
