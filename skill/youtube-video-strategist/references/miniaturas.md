# Miniaturas: evaluación visual

`analyze_thumbnail.py` (o `analyze_video.py`) produce métricas técnicas y tres vistas previas: `thumb_mobile.png` (feed móvil), `thumb_small.png` (sugeridos) y `thumb_gray.png` (legibilidad sin color). Con competidores, `comparison_grid.png` muestra la miniatura con borde rojo entre las de esa búsqueda. **Mira esas imágenes antes de opinar**: las métricas no ven caras, texto ni emoción.

## Requisitos vigentes (consultados el 4/12/2026)

Recomendado 3840×2160 (mínimo 640 de ancho), 16:9, JPG/PNG, hasta 50 MB. En pruebas A/B, si alguna variante está bajo 1280×720, todas se muestran a 480p. Verifica en [la ayuda de YouTube](https://support.google.com/youtube/answer/72431) si el usuario sube algo fuera de lo común.

## Cómo leer las métricas

| Métrica | Qué indica | Señal para revisar |
|---|---|---|
| `contrast_small` | Separación de luces y sombras a tamaño chico | < 45: se ve plana en el feed |
| `brightness` | Valor medio 0-255 | < 55 muy oscura; > 205 muy clara |
| `saturation`, `colorfulness` | Intensidad del color | Compararlas con la mediana de la competencia, no con un número fijo |
| `edge_density` | Cantidad de detalle / desorden | > 0,22: demasiados elementos |
| `grid_energy` | Dónde está la información (3×3) | Todo en una franja o en la esquina inferior derecha |
| `corner_busy` | Información donde YouTube pone la duración | > 0,18: algo queda tapado |
| `distinctiveness_vs_peers` | Diferencia de brillo, saturación y colorido frente a la competencia | < 0,15: se mimetiza |

## Rúbrica visual (0-2 cada una, total sobre 10)

| Criterio | Qué mirar |
|---|---|
| Lectura en 1 segundo | En `thumb_small.png`, ¿se entiende el sujeto y la idea? |
| Punto focal | Un sujeto dominante (cara, objeto, resultado), no tres compitiendo |
| Emoción / tensión | Expresión, situación, contraste antes/después, algo «fuera de lugar» |
| Texto | 0-4 palabras grandes que **suman** al título, no lo repiten; legible en gris |
| Diferenciación y coherencia | Destaca en `comparison_grid.png` y representa algo que realmente ocurre en el video |

## Preguntas de diagnóstico

1. ¿Qué ve alguien en 1 segundo, con el pulgar en movimiento? Describe literalmente lo que se percibe en la vista móvil.
2. ¿Qué pregunta abre la imagen y qué responde el título? Si ambos dicen lo mismo, se desperdicia un canal.
3. ¿El sujeto está recortado al tamaño adecuado? Caras o objetos chicos desaparecen en móvil.
4. ¿Hay contraste figura/fondo? En `thumb_gray.png` el sujeto debe separarse del fondo.
5. ¿Cumple el estilo reconocible del canal o lo rompe sin motivo? La consistencia ayuda a los suscriptores; la diferencia ayuda a destacar en una búsqueda.
6. ¿Se parece a todas las demás de la grilla? Entonces conviene cambiar paleta, composición o valor (claro/oscuro).
7. ¿Es honesta? Imágenes que no aparecen en el video generan clic y abandono.

## Conceptos de variante

Describe cada concepto con: sujeto, expresión/acción, fondo, texto (palabras exactas), paleta y qué hipótesis prueba. Ejemplos de hipótesis: «una cara con reacción supera a un plano del objeto», «mostrar el resultado final supera a mostrar el proceso», «antes/después dividido supera a una sola imagen». No generes imágenes si solo se pidió evaluarlas.

No hay reglas universales (caras, flechas, rojo, amarillo). Lo que funciona depende del nicho: úsalas como hipótesis y valida con la prueba A/B nativa o con los datos del canal.
