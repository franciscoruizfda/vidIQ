# Gancho, estructura y retención

Con la transcripción (`transcript.json`) y el informe (`report.md`), lee el guion completo antes de recomendar. La transcripción muestra el argumento; **no** muestra edición, imagen, música, ritmo de cortes ni actuación. Sin curva de retención del propietario, todo lo que digas sobre abandono es hipótesis.

## Los primeros 30 segundos

Lo que debe pasar, en este orden aproximado:

1. **Confirmar el clic (0-5 s):** mostrar o decir lo que prometieron el título y la miniatura. Quien hizo clic tiene que saber que está en el lugar correcto.
2. **Elevar la apuesta (5-20 s):** por qué importa, qué está en juego, qué sale mal si no lo ve, o qué resultado sorprendente viene.
3. **Abrir un bucle (≤30 s):** una pregunta o promesa que se resuelve más adelante («el paso 3 es el que todos hacen mal»).
4. **Entrar en materia:** sin saludo largo, sin biografía, sin pedido de suscripción.

Señales que `analyze_video.py` detecta: relleno (saludos, «antes de empezar», suscripción) en los primeros 30 s, demora hasta la primera mención del tema del título, ausencia de promesa/pregunta/bucle en el primer minuto, primera voz tardía (intro musical o logo).

### Patrones de apertura (para reescribir)

- **Resultado primero:** mostrar el final («así quedó») y volver al inicio.
- **Problema en una frase + promesa:** «Si tu pan queda denso, es por esto. En 8 minutos lo arreglás».
- **Contradicción:** «Todos te dicen que amases 10 minutos. No hace falta».
- **En medio de la acción:** empezar con el momento de mayor tensión.
- **Pregunta del espectador:** la que haría alguien del público, literal.
- **Apuesta / desafío:** «Tengo 24 horas y 20 dólares para…».

Entrega siempre una apertura reescrita (texto de los primeros 20-30 s) basada en el contenido real del video.

## Estructura del cuerpo

Revisa en la transcripción:

- **Progresión:** cada sección agrega algo nuevo; las repeticiones (`repeated_phrases`) pueden indicar relleno.
- **Pruebas:** demostraciones, ejemplos, datos, antes/después, no solo afirmaciones.
- **Tensión sostenida:** contrastes («pero», «el problema es»), preguntas y bucles abiertos distribuidos (`pace_deciles` los cuenta por tramo). Un tramo largo sin ninguno es candidato a caída.
- **Reenganches (pattern interrupts):** cambios de escena, plano, gráfico o tono cada cierto tiempo. No se ven en la transcripción: pregunta o pide el video.
- **Ritmo de habla:** `wpm` global y por tramo. Un tramo con mucha menos voz puede ser una demostración visual (bien) o un tiempo muerto (recortar).
- **Capítulos:** un primer capítulo largo («Intro» >15% del video) demora el valor.
- **Promesa cumplida:** las palabras del título deben aparecer en lo hablado; si el núcleo de la promesa aparece recién al final, la mayoría no llega.

## El cierre

- Las frases «para terminar», «en resumen», «eso es todo» antes del final avisan que el valor terminó (`outro_signals_at`).
- Termina con un puente a otro video específico («si ahora querés hacer masa madre, mirá este») mientras todavía hay atención; eso alimenta la sesión.
- Pide suscripción o comentario después de entregar valor, con una razón concreta y una pregunta específica.

## Cuando hay curva de retención (datos del propietario)

Ver `datos-y-metricas.md`. Alinea caídas, mesetas y subidas con lo que pasa en el guion en ese instante. Patrones habituales (hipótesis, no diagnósticos automáticos):

| Forma | Lectura posible | Acción |
|---|---|---|
| Caída fuerte en los primeros 30-60 s | Promesa no confirmada, intro lenta, desajuste con miniatura | Reescribir apertura, acercar el título a lo que se ve |
| Escalones en el medio | Transición o sección débil | Recortar, mover o reforzar con un bucle antes |
| Subida localizada | Rebobinado (algo valioso o confuso) o saltos desde capítulos | Ver qué pasa ahí; puede ser material para un próximo video |
| Caída al final antes de terminar | Cierre anunciado | Puente al siguiente video antes de concluir |

## Formato de entrega

1. Diagnóstico de la apertura con la cita exacta y su tiempo.
2. Apertura reescrita.
3. Mapa de estructura (secciones con tiempo, función y riesgo).
4. 3-5 cambios concretos para la edición actual o el próximo video, cada uno con «qué se observó → qué cambiar → cómo comprobarlo».
