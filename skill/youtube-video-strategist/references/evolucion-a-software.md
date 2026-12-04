# Evolución de la skill a una herramienta

Esta es una propuesta de implementación, no software ya construido. La skill funciona como protocolo analítico con los datos y capacidades del entorno donde se use. Automatizar la adquisición y validar pronósticos requiere componentes adicionales.

## Primera entrega útil

Entrada: enlace, idea/guion, miniatura y, para el canal propio, exportaciones o gráficos de Studio. Salida: informe con fuentes, diagnóstico, variantes, prioridades y plan de medición. Validar primero que esas recomendaciones sean útiles en casos reales del canal.

## Aplicación con datos conectados

- Ingesta pública mediante YouTube Data API para metadatos y contadores disponibles; guardar instantáneas con fecha para observar evolución desde el inicio del seguimiento.
- OAuth con permisos de lectura adecuados para canales autorizados. Guardar credenciales fuera de informes y registros, permitir revocación y separar datos por propietario.
- Analytics para consultas compatibles y retención; Reporting para informes masivos, incluido alcance cuando corresponda. Revisar esquemas, cuotas, latencias, disponibilidad histórica y políticas vigentes antes de implementar.
- Importación de exportaciones para cubrir reportes sin acceso programático. No prometer que conectar una cuenta recupera toda su historia con cualquier granularidad.
- Almacenamiento de videos, versiones creativas, períodos, métricas, curvas, cohortes y experimentos. Conservar procedencia y distinguir errores, ausencia y supresión.
- Análisis audiovisual del material accesible o aportado, indicando cobertura, costo y límites. No asumir que obtener un enlace habilita la descarga o transcripción de cualquier video.
- Motor de cálculos deterministas y validación de datos; modelo de lenguaje para interpretar evidencia y proponer opciones. Mantener los números calculados separados de la redacción generativa.
- Interfaz con comparación de videos, curvas y planificación. Una extensión de navegador puede ser una interfaz posterior; no resuelve el acceso a métricas privadas de competidores.

## Orden de construcción

1. Importaciones y análisis de casos propios/referencias con la skill.
2. Conexión de datos y almacenamiento de historia consistente.
3. Panel y generación de informes trazables.
4. Evaluación temporal de modelos frente a referencias simples, siguiendo evaluacion-y-pronosticos.md.

Criterios de aceptación: ningún dato privado atribuido a un canal ajeno sin fuente; cálculos reproducibles; comparaciones al mismo horizonte; acceso y cobertura visibles; análisis parcial cuando falta material; pronósticos identificados como no validados hasta demostrar lo contrario.

La aplicación debe poder funcionar como herramienta de diagnóstico aunque el modelo predictivo no supere las referencias simples. Prometer «exactitud muy precisa» antes de esa prueba sería prematuro.
