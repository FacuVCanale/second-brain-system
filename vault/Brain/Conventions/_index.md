---
type: meta
summary: Qué es una convención, qué forma tiene y cómo entra una nueva.
tags: [brain, conventions]
---
# Convenciones

Las reglas vigentes de cómo trabajás, una nota por tema (`workflow`, `testing`, `redaccion`, lo que necesites). Nada de esto se carga solo: `~/.claude/CLAUDE.md` lista las notas, y cada sesión abre la que aplica antes de actuar. Una nota nueva se suma a esa lista.

- **Una regla ocupa de 1 a 3 líneas:** qué hacer, por qué en una frase, y el link a la lección que la sostiene. Sin casos, citas ni fechas: eso va en `Brain/Lessons/`.
- **El agente escribe lecciones sin preguntar. Una convención nueva o cambiada necesita tu sí.**
- La forma la vigila `_meta/scripts/check_conventions.py`, que corre cada vez que el agente edita una.
