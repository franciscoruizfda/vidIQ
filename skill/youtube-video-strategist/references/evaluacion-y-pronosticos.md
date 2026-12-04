# Evaluación, planificación y pronósticos

## Definir el éxito

Pregunta o acuerda qué significa «ir bien»: vistas a siete días, tiempo de reproducción, audiencia recurrente, suscriptores obtenidos u otro objetivo. No trates viralidad, satisfacción y rentabilidad como la misma variable.

Para explorar el rendimiento relativo puede usarse `resultado del video / mediana de comparables`, con igual horizonte, formato y definición de métrica. Explica la selección y cantidad de comparables; si la mediana es cero, el índice no se calcula. Llamar «viral» a superar cierto múltiplo es una definición de trabajo elegida, no un estándar de YouTube.

No infieras vistas a siete días a partir del total actual de videos antiguos. Para construir una referencia histórica previa a un lanzamiento, usa solamente datos que ya habrían estado disponibles en ese momento y excluye el video evaluado.

## Tres niveles de evidencia

1. **Evaluación editorial:** claridad, adecuación al público, diferenciación, promesa y estructura. Describe fortalezas y riesgos. Si el usuario pide puntuaciones, presenta la rúbrica y aclara que no representan probabilidades.
2. **Escenarios descriptivos:** distribución de resultados de videos comparables. Informa mediana, dispersión, tamaño y sesgos de la muestra. Sus cuantiles son referencias históricas, no intervalos predictivos calibrados para el nuevo video.
3. **Predicción validada:** estimación de un modelo entrenado y evaluado en videos posteriores a los de entrenamiento. Solo este nivel puede justificar afirmaciones cuantitativas sobre su precisión, dentro del dominio probado.

Con pocos ejemplos, temas nuevos o cambios de audiencia, prioriza los dos primeros niveles. No hay una cantidad universal de videos que garantice un modelo útil. No inventes una probabilidad de éxito porque el usuario pide exactitud.

## Evitar información del futuro

Separa predicción **antes de publicar** de actualización **tras 24 o 48 horas**. El modelo previo puede usar concepto, guion, título, miniatura, contexto temporal conocido e historial disponible. No puede usar CTR, retención, vistas ni comentarios del video que todavía no se publicó.

Versiona los títulos y miniaturas tal como estaban al pronosticar. Evaluar un pronóstico con la miniatura optimizada después del éxito introduce información futura. Las ventanas objetivo de entrenamiento deben haber finalizado antes del corte temporal de validación.

## Demostrar utilidad predictiva

Cuando se implemente un modelo, compara contra referencias simples: mediana reciente del canal y mediana de videos comparables. Usa evaluación temporal con entrenamiento, ajuste y prueba separados; evita mezclar videos de una misma campaña entre particiones cuando eso facilite memorizar el resultado.

Para vistas u otras cantidades, informa error absoluto y una medida adecuada a su gran dispersión. Para un evento definido como éxito, evalúa probabilidades mediante calibración y Brier score, además de discriminación; la exactitud sola engaña cuando los éxitos son raros. Muestra tamaño de la prueba, período y resultado de las referencias simples.

Si se entregan intervalos, comprueba su cobertura en datos futuros reservados. No afirmes precisión si no hay mejora reproducible frente a las referencias. Revisa cambios de tema, formato, audiencia y definición de métricas antes de aplicar el modelo fuera de su contexto.

## Diseñar pruebas útiles

Plantea una hipótesis concreta, variantes distinguibles, métrica principal y ventana de evaluación antes de observar resultados. No detengas una prueba apenas aparezca una ventaja casual. Si falta exposición, conserva «inconcluso» como resultado válido.

Las pruebas nativas de YouTube de títulos y miniaturas pueden evaluar combinaciones mediante tiempo de reproducción; verifica elegibilidad actual. Si cambias ambos a la vez, evaluás el conjunto y no aislás la contribución de cada elemento. Los cambios secuenciales mezclan efectos de fecha, fuente de tráfico y público.

Fuente: [pruebas A/B de títulos y miniaturas](https://support.google.com/youtube/answer/16391400).

## Priorizar producción

Para cada idea, relaciona necesidad del público, evidencia del canal, novedad, factibilidad y costo. Si la capacidad de producción es desconocida, prioriza una secuencia sin fijar una frecuencia ficticia. Reserva espacio para explorar hipótesis nuevas y para repetir formatos que funcionaron, sin convertir una proporción arbitraria en una regla.

Al evaluar resultados, incorpora también videos fallidos y normales. Registra qué recomendación se aplicó, cuándo, con qué versión de título/miniatura y qué resultado produjo. Una mejora correlacionada no demuestra que la recomendación la causó.
