# SEO, descripción, capítulos, etiquetas y palabras clave

YouTube decide qué mostrar sobre todo por cómo responde el público (clics que se convierten en visualización satisfecha, tiempo, regreso). Los metadatos ayudan a **entender de qué trata** el video y a aparecer en búsquedas concretas; no compensan un empaquetado o un contenido débil. Prioriza en este orden: tema con demanda → título+miniatura → gancho/retención → metadatos.

## Reglas verificadas (ayuda de YouTube, consultada el 4/12/2026)

- **Capítulos desde la descripción:** la primera marca debe ser `00:00`, al menos 3 marcas en orden ascendente y cada capítulo de al menos 10 segundos. Los capítulos propios reemplazan a los automáticos. [Fuente](https://support.google.com/youtube/answer/9884579)
- **Hashtags:** hasta 3 de la descripción pueden mostrarse junto al título; con más de 60 hashtags se ignoran todos. Deben ser relevantes; los engañosos o el exceso pueden llevar a la eliminación. Repetir palabras o frases en la descripción para posicionar va contra las políticas de spam. [Fuente](https://support.google.com/youtube/answer/6390658)
- **Límites de campo:** título 100 caracteres; descripción 5.000; etiquetas ≈500 caracteres en total. Verificalo si el usuario está cerca del límite.

## Descripción

1. **Primeras 1-2 frases (lo visible sin desplegar):** qué obtiene el espectador, con la frase clave escrita de forma natural. No empezar con enlaces o redes.
2. **Resumen ampliado:** 2-4 párrafos con los términos y sinónimos que la gente usa; ayuda a búsqueda y a la comprensión del tema.
3. **Capítulos** con títulos descriptivos (no «Parte 2»): cada uno es una mini-promesa y una oportunidad de búsqueda.
4. **Recursos mencionados**, fuentes, productos (declarar afiliados/patrocinios y marcar la promoción pagada en Studio).
5. **Siguiente video o playlist** relacionada.
6. 2-5 hashtags específicos.

## Etiquetas

Pesan poco. Útiles para variantes ortográficas, nombres propios y sinónimos. Pon primero la frase clave exacta, después variantes de cola larga. Sin repeticiones ni temas ajenos.

## Investigación de palabras clave sin herramientas pagas

1. `keyword_suggestions.py "tema" --deep` → frases que la gente escribe (el autocompletado no da volumen; la repetición entre expansiones es una señal relativa).
2. `search_videos.py "frase" --limit 20` → qué compite: vistas, antigüedad, duración, tamaño de canal.
3. Señales de oportunidad en `analyze_video.py` (sección competencia):
   - **Resultados viejos** (poca proporción del último año) → espacio para una versión actualizada.
   - **Canales chicos con más vistas que suscriptores** → la demanda no depende del tamaño del canal.
   - **Títulos muy parecidos entre sí** → espacio para un ángulo diferente.
   - **Frases comunes ausentes en tu metadata** → vocabulario del público que no estás usando.
4. Elige una frase principal por video y 2-4 secundarias. No intentes posicionar un video para temas distintos.

La búsqueda está personalizada por idioma, país e historial: los resultados son una muestra, no un ranking objetivo. Indica región e idioma usados.

## Búsqueda vs. recomendación

- Videos de **búsqueda** (tutoriales, reseñas, «cómo», comparaciones): metadatos claros, frase clave al inicio del título, capítulos, respuestas rápidas. Acumulan vistas durante años.
- Videos de **recomendación** (entretenimiento, historias, opinión): empaquetado y retención mandan; la frase clave puede ir en descripción y capítulos sin forzar el título.
- Sin datos de fuentes de tráfico del propietario, no afirmes de dónde vienen las vistas: infiérelo como hipótesis (p. ej., resultados viejos con muchas vistas en búsqueda sugieren tráfico de búsqueda sostenido).
