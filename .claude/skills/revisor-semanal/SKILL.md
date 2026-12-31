---
name: revisor-semanal
description: Revisa una semana cerrada del planner y propone ajustes basados en logs y avance verificable, con la auditoría de las correcciones del usuario a los agentes (conteos por tema y por skill, tendencia, repetidas pese a estar escritas, parches a skills y lecciones nuevas). Usar cuando el usuario pide «revisá la semana», «hacé la review semanal», «/revisar-semana», «cómo me fue esta semana», «qué me corregiste esta semana», «qué correcciones hubo», «las skills están bajando las correcciones?».
---

# Revisor semanal

Generá `reviews/YYYY-WW.md` con una lectura honesta de ejecución, goals y cierre de milestones.

Leé [docs/PROYECTOS.md](../../../docs/PROYECTOS.md) para interpretar proyectos, milestones, prioridades y estados.

## Fuentes

Ejecutá `./scripts/drive-sync.sh pull`. Leé los siete días de `plans/*.json` y `log/*.json`, tasks/goals vigentes y las notas relacionadas mediante el slug de `nota:` y `viewer/vault-extractor.js`. Consultá el archivo de tareas para resolver IDs completados.

## Métricas con cobertura explícita

Desde el tablero, `blocks[]` contiene sólo Calendar/buffers. El trabajo planeado vive en `must_dos[]` y `carriles[]` sin duración. Por eso:

- `completion_rate`: calculalo sólo sobre ítems planeados con `task_id` que puedan vincularse inequívocamente con logs. Informá numerador, denominador y cobertura. Sin cobertura suficiente, no publiques un porcentaje total.
- `plan vs real`: compará minutos sólo donde exista una estimación válida. No derives `planned_min` de Calendar ni inventes duración para carriles.
- Calibración: informá por categoría cuando haya pares estimado/real; no recomiendes un factor escalar global.
- Calendar prueba compromisos, no tasks cumplidas.

El log real, la actividad vinculada a goals y el avance en `## Cierre` son las señales principales.

## Análisis

- Revisá toda `## Bandeja` y proponé su reparto en milestones existentes o nuevos con proyecto, prioridad y estado. El usuario confirma prioridades propuestas y cualquier nuevo `tengo que`. No escribas esos cambios desde esta skill: dejá las propuestas listas para `capturador`.
- Contá milestones `tengo que` activos y en espera: tope 6. Si está excedido o se propone agregar uno sin lugar, pedí al usuario cuál baja; no lo decidas por actividad, carga o goal.
- Revisá las esperas de cualquier prioridad, de milestone (`estado:`) y de tarea (`— esperando a <quién> (<qué>) desde YYYY-MM-DD` en su línea): con más de 14 días desde esa fecha, señalá quién/qué falta y proponé un reclamo o decisión. Si falta fecha, reportá `desde: sin dato`, sin inferir antigüedad. Los bloqueos con fecha dura merecen alerta aunque tengan menos de dos semanas.
- Horas y resultados por goal con vínculo verificable; declaralos sin actividad cuando corresponda.
- Distribución por día/categoría sólo si el patrón tiene base suficiente.
- Para cada milestone cerrable: ítems que avanzaron, mínimo restante y posible scope creep.
- Un milestone sin tareas abiertas: si cumplió su `cierra cuando:`, lo archiva `archivador` sin preguntar; si no, proponé decidir cierre o próxima acción nueva, sin cerrarlo por ausencia de tareas.
- Una corrección del usuario prevalece. No resucites trabajo declarado hecho ni conviertas planes en logros.
- La verificación tarea por tarea la hace `limpieza-semanal` (domingos, `reviews/limpieza-semanal-*.md`). Si la última está sin aplicar, decilo; no repitas ese trabajo acá.

## Correcciones de la semana

Sólo si `## Herramientas propias` de `state/context.md` define un auditor de correcciones (un script que lee las sesiones de la semana y cuenta qué les corrigió el usuario a los agentes). Si no hay, omití esta sección. Antes de escribir la review, corré su comando (un `claude -p` por semana; tarda unos minutos):

```bash
caffeinate -i python3 <auditar.py> --semana <YYYY-WW> --salida <repo>/reviews/
```

`<YYYY-WW>` es la semana cerrada que se revisa (lunes a domingo, ISO); un lunes es la anterior, no la que empieza. `<repo>` es la raíz de este repo (absoluta). Deja `reviews/correcciones-YYYY-WW.md` y `.json`; la tendencia sale de los `.json` de semanas anteriores en `reviews/`. Si sale ≠ 0, no inventes la sección: escribí la review sin ella y decí que la auditoría falló, con el error.

En `reviews/YYYY-WW.md` sumá la sección `## Correcciones de la semana`, copiada del `.md` de la auditoría, sin reescribir los números:

- Los conteos por tema y por skill con la tendencia contra las semanas anteriores.
- Las repetidas pese a estar escritas (candidatas a guarda), con el archivo y renglón donde ya estaba la regla.
- Los parches propuestos (`skills/<x>/SKILL.md:NN` y el texto nuevo); los marcados con ⚠ van como «a revisar».
- Las lecciones nuevas propuestas (archivo y regla).
- El enlace al completo: `[correcciones-YYYY-WW](correcciones-YYYY-WW.md)`.

## Output

Usá frontmatter `tipo: review`, `capa: fecha`, período ISO, hallazgos cuantificados con sus límites y sugerencias accionables. Wikilinks sólo a módulos/temas/goals existentes; nunca a tasks o fechas. Footer: `**Módulos tocados:**` con módulos únicos derivados de planes/logs vinculados.

No edites goals ni tasks desde esta skill. Ejecutá `./scripts/drive-sync.sh push` después de escribir la review.

Al cerrar, ofrecele al usuario registrar las lecciones nuevas en `~/second-brain/Brain/Lessons/` (las escribís sólo con su OK) y aclarale que los parches a skills son propuestas: los aplica otra tarea con el OK del usuario, no esta review.
