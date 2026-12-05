# Datos, métricas y gráficos

Documentación consultada el 4 de diciembre de 2026. Verifica el esquema vigente antes de programar consultas. La existencia de una métrica en una API no implica que admita todas las dimensiones, filtros o períodos.

## Acceso y fuentes

| Dato | Fuente habitual | Límite relevante |
|---|---|---|
| Título, miniatura, publicación, duración, vistas, likes, comentarios | Página pública o YouTube Data API | Campos según disponibilidad; instantánea actual, no historia completa |
| Consumo y retención de un video propio | YouTube Analytics API o datos aportados desde Studio | Autorización del propietario; consultas compatibles |
| Impresiones y CTR de miniaturas | Studio o informe API compatible | Reporting API documenta métricas de alcance; comprobar informe y esquema |
| País, dispositivo y fuentes de tráfico | Analytics/Reporting o exportaciones del propietario | Desgloses agregados, posibles restricciones y supresión |
| Público nuevo/recurrente y otras vistas de Studio | Reporte disponible en la cuenta | No asumir que toda la interfaz tiene equivalente API |
| Guion y contenido audiovisual | Archivos, transcripción accesible o herramienta audiovisual | Declarar exactamente qué se inspeccionó |

Las solicitudes de Analytics y Reporting requieren autorización del propietario. Para canales ajenos, usa únicamente lo publicado o lo que el propietario haya compartido. No solicites contraseñas ni tokens en el chat.

Fuentes: [acceso y diferencias entre APIs](https://developers.google.com/youtube/reporting), [recurso público de video](https://developers.google.com/youtube/v3/docs/videos), [informes de canal de Analytics](https://developers.google.com/youtube/analytics/channel_reports), [informes de canal de Reporting](https://developers.google.com/youtube/reporting/v1/reports/channel_reports).

## Interpretar sin mezclar denominadores

- **Likes por 100 vistas:** `100 × likes / vistas`, solo con el mismo video, período y alcance de datos. No equivale al porcentaje de personas únicas que dieron like. Las vistas pueden incluir repeticiones.
- **CTR de miniaturas:** proporción de impresiones contabilizadas que originaron una visualización. No calcularlo como todas las vistas divididas por impresiones: no todas las vistas proceden de esas impresiones. Para agregar CTR, ponderar por impresiones solo entre grupos compatibles y no superpuestos, comprobando unidades.
- **Duración media y porcentaje medio visto:** conservar la definición y unidad de la fuente. El porcentaje medio visto no es el porcentaje de espectadores que terminó el video. No reconstruir promedios con divisiones que mezclen poblaciones o definiciones de vistas.
- **Retención en un instante:** indicar tiempo, ratio o porcentaje y resolución. `audienceWatchRatio` puede superar 1 por reproducciones repetidas de un segmento; no recortarlo al 100% ni tratarlo como proporción de espectadores únicos.
- **Caída de retención:** diferencia en puntos porcentuales entre posiciones comparables. De 70% a 50% son 20 puntos, no «20% de abandono» demostrado.
- **Velocidad:** cambio de vistas entre dos instantáneas dividido por tiempo. Vistas acumuladas/edad es un promedio de vida, no velocidad reciente.
- **Fuentes y geografía:** calcular participaciones con un total compatible; mantener «otros», desconocidos y filas suprimidas. Una suma inferior al total no implica error automáticamente.

Identifica la definición de `views` y `engagedViews`, fecha, formato y fuente antes de comparar series; los cambios de metodología pueden romper comparabilidad. No equipares «se quedó mirando» de Shorts, retención a 30 segundos y porcentaje medio visto. Si se analiza Shorts, identifica la métrica específica disponible en Studio.

Fuentes: [métricas Analytics](https://developers.google.com/youtube/analytics/metrics), [métricas Reporting](https://developers.google.com/youtube/reporting/v1/reports/metrics), [métricas de contenido en Studio](https://support.google.com/youtube/answer/12220281).

## Leer una curva o captura

Comprueba video, período, filtros, ejes, unidades, escala, leyenda y si son cifras acumuladas o diarias. En capturas, conserva solo la precisión visible; no inventes decimales. Si un eje o denominador no aparece, pide esa parte o entrega una lectura cualitativa.

Analytics documenta 100 posiciones de retención normalizadas entre 0,01 y 1. Convierte posición a segundos con la duración y señala la resolución. Si no hay una muestra exactamente a 30 segundos, usa la más próxima indicando el instante o interpola explícitamente como aproximación. No diagnostiques un corte de un segundo a partir de muestras separadas por un minuto.

La retención relativa respecto de videos de duración similar no equivale a una comparación específica con el nicho. El último punto de la curva tampoco demuestra por sí solo una tasa de finalización de personas únicas.

Fuente: [dimensiones de retención](https://developers.google.com/youtube/analytics/dimensions).

## Normalizar archivos y resultados

Conserva campos originales y registra el mapeo utilizado. Una fila debería identificar como mínimo entidad, período o instante de captura, fuente, métrica, valor, unidad y filtros. Mantén aparte resultados por video, segmentos de retención y desgloses de audiencia: unir varias tablas de uno-a-muchos puede multiplicar conteos.

Distingue vacío, suprimido, no disponible y cero. Comprueba separadores decimales, porcentajes frente a fracciones, zonas horarias y ventanas de observación. No sumes instantáneas acumuladas ni mezcles filas totales con sus desgloses. Si el denominador es cero o falta, la tasa es no calculable.

Antes de entregar, verifica manualmente al menos un cálculo relevante y que cada comparación use períodos y unidades compatibles. Si no se recibieron datos privados, las secciones correspondientes deben figurar como no disponibles.
