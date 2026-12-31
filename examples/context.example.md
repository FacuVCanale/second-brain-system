# Contexto

## Calendarios

Los que lee el planner, con su nombre exacto en Google Calendar:

- `vos@example.com`: propio.
- `Local`: propio (turnos y proveedores).
- `Equipo`: de equipo. Un evento es tuyo sólo si figurás como invitado.

## Lugar y zona horaria

- Montevideo, America/Montevideo. La semana se muestra con esta hora.

## Herramientas propias

- _ninguna_

## Recurrentes (clases / reuniones / no negociables)

Anotá `(attention: full | partial | passive)` después del título si querés que el planner pueda meter tareas concurrentes:
- **full** (default): atención total, no concurrente.
- **partial**: podés hacer admin/shallow al mismo tiempo.
- **passive**: podés hacer cualquier cosa al mismo tiempo (incluso deep work).

- Lunes 11:00–13:00: Turno en el mostrador de la ferretería (attention: passive)
- Miércoles 11:00–13:00: Turno en el mostrador de la ferretería (attention: passive)
- Martes 18:00–19:00: Clase de spinning que doy (attention: full)
- Jueves 18:00–19:00: Clase de spinning que doy (attention: full)
- Viernes 09:00–10:00: Reunión con proveedores (attention: partial)

## Hábitos diarios

- Revisar el mail del local.

Estos ítems aparecen todos los días en MUST-DO como hábitos, sin convertirse en tareas ni consumir el tope de milestones.

## Ventanas de energía

- **Mañanas (08:00–11:00)**: alta energía, ideal para deep work / código complejo / estudio.
- **Mediodía (13:00–14:00)**: comida, evitar agendar.
- **Tarde (14:00–17:00)**: energía media. Ok para shallow work, code review, escritura.
- **Tarde-noche (17:00–20:00)**: energía baja. Admin, lectura, planning.
- **Noche (20:00+)**: descanso. Nada de trabajo si se puede evitar.

## Calibración

Cuánto se estira o se achica lo estimado, por tipo de trabajo. Es la guía mientras `scripts/calibration.js` no tenga datos suficientes:

- Cosas del local que ya hice mil veces: ~0.8x.
- Lo que hago por primera vez: ~2x.
- Trámites: ~1.5x.

## Panorama

Lo que la skill `panorama` tiene que saber de vos:

- No se abre ni se cuenta: el grupo de la familia y las cuentas del local.
- Los turnos del mostrador son fijos: van en una línea, no uno por día.

## Entrada

Lo que la skill `entrada` tiene que saber de vos:

- Mail: `vos@example.com`, por el conector de Gmail.
- No se guardan los pedidos de clientes del mostrador: se llevan en el cuaderno del local.

## Reuniones

Lo que la skill `yogurt-os` tiene que saber de vos:

- Carpetas en la app: Proveedores, Clases.
- La transcripción escribe mal: «Mar y Sol» es la distribuidora Marisol.

## Días cortos

- Sábados: el local cierra a las 13:00, tarde libre.
- Domingos: solo planning + revisión semanal, no trabajo deep.

## Otros

- Horas disponibles efectivas por día: ~5h (descontando clases, transición, comidas).
- Buffer mínimo entre bloques: 15min.
- Ningún bloque > 3h sin pausa.
- Si un día no alcanza: lo que no vence pasa al día siguiente.
