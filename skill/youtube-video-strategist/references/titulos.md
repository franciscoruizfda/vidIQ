# Títulos: evaluación y variantes

El título y la miniatura forman **una sola promesa**. El título no debe repetir lo que ya dice la imagen: debe completarla. Evalúa siempre el par, en el tamaño y el contexto en que se ve (feed móvil, búsqueda, sugeridos al costado de otro video).

## Qué medir (lo hace `analyze_video.py`)

- Largo en caracteres y texto visible aproximado en móvil (~60 caracteres). YouTube admite 100 caracteres; la parte que sigue al corte solo la leen quienes ya se interesaron.
- Presencia y posición de la palabra clave (importa más si el objetivo es búsqueda).
- Disparadores: número, cifra de dinero, año, pregunta, primera o segunda persona, palabras de curiosidad o emoción.
- Mayúsculas, emojis y fórmulas asociadas a clickbait.
- Similitud con los títulos competidores (si es casi igual, compite sin diferenciarse).
- Patrones del cuartil superior frente al inferior del propio canal.

Las cifras son señales. Una buena decisión de título se justifica con el público y la evidencia del canal, no con reglas universales.

## Rúbrica editorial (0-2 cada una, total sobre 10)

| Criterio | 0 | 1 | 2 |
|---|---|---|---|
| Claridad | No se entiende de qué trata sin ver la miniatura | Se entiende con esfuerzo | Se entiende en un vistazo |
| Deseo / relevancia | No conecta con un problema o deseo del público | Genérico | Toca algo específico que el público quiere o teme |
| Curiosidad / tensión | Todo resuelto en el título | Algo de intriga | Abre una pregunta que solo el video responde |
| Especificidad / credibilidad | Vago o exagerado | Parcialmente concreto | Concreto (cifra, plazo, resultado, prueba) y creíble |
| Coherencia con el video | Promete algo que no entrega | Entrega parcial | El video cumple la promesa pronto y literalmente |

Presenta la rúbrica cuando des puntajes. No conviertas el total en probabilidad.

## Ángulos que generan variantes distintas

Para proponer alternativas, cambia **la hipótesis**, no solo las palabras. Ángulos útiles:

1. **Resultado concreto:** «Gané 1.000 USD en 30 días con…», «Pan crujiente sin amasar en 4 pasos».
2. **Error o advertencia:** «El error que arruina tu pan casero», «Dejá de hacer esto si…».
3. **Experimento / prueba personal:** «Probé X durante 30 días», «Comparé los 5 más vendidos».
4. **Contraste / sorpresa:** «Barato vs caro: …», «Por qué lo más caro salió peor».
5. **Pregunta que el público ya se hace:** «¿Vale la pena X en 2026?».
6. **Historia / personaje:** «Cómo un panadero de pueblo…».
7. **Guía definitiva / referencia:** útil para búsqueda; necesita autoridad y especificidad.
8. **Desafío o restricción:** «Con solo 3 ingredientes», «Sin herramientas».
9. **Lista con criterio:** «7 trucos que uso todos los días» (el número indica alcance; no garantiza nada).
10. **Identidad / público:** «Para principiantes», «Si trabajás desde casa…».

Cada variante debe ser verdadera respecto del contenido. Si el ángulo más fuerte no se cumple en el video, recomienda cambiar el video (apertura, orden) o descarta el ángulo.

## Búsqueda frente a recomendación

- **Objetivo búsqueda:** la frase como la escribe la gente (usa `keyword_suggestions.py`), cerca del inicio. Claridad > intriga. Funciona para tutoriales, reseñas, comparaciones y preguntas concretas.
- **Objetivo sugeridos/inicio:** la curiosidad, la emoción y el contraste pesan más; el título debe funcionar para alguien que no buscaba el tema. Puede no contener la palabra clave literal.
- Muchos videos combinan: frase clave natural + gancho («Pan sin amasar: el error que nadie te dice»).

## Señales de alerta

- Más de ~70 caracteres con la idea clave al final.
- Todo en mayúsculas, varios emojis, «no vas a creer», «impactante» sin respaldo.
- Igual a un competidor: el espectador no tiene razón para elegir este.
- Promesa que el video demora minutos en confirmar: el espectador se va (lo verás en la caída inicial de retención).
- Jerga interna del canal que un nuevo espectador no entiende.

## Formato de entrega

Para cada propuesta: título · ángulo/hipótesis · concepto de miniatura que lo acompaña · qué tendría que confirmar el video en los primeros 15 s · riesgo. Entrega 3 combinaciones distinguibles (para el A/B nativo, que admite hasta 3 variantes) y señala cuál probarías primero y por qué.
