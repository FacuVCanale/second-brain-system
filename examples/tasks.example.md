# Proyectos

Formato y reglas en [docs/PROYECTOS.md](../docs/PROYECTOS.md). Los proyectos corresponden a carpetas del vault; cada milestone tiene un resultado finito, prioridad confirmada y próxima acción. Ejemplo ficticio, con 2 milestones `tengo que` (tope: 6).

## Carrera

### Corregir los tickets duplicados (id: ms-tickets)
prioridad: tengo que · estado: activo · vence: 2026-11-06 · nota: [[ferr-ventas]]
cierra cuando: una semana de ventas sin tickets duplicados
próxima: reproducir y corregir la doble emisión al cerrar una venta
- [ ] Arreglar el sistema que duplica tickets (id: ferr-ventas-pos) — vence 2026-11-06 — est 3h

### Completar el inventario del local (id: ms-inventario)
prioridad: debería · estado: activo · vence: 2026-11-20 · nota: [[ferr-inventario]]
cierra cuando: el stock del sistema coincide con el recuento del local
próxima: recontar tornillería y bulones
- [ ] Recontar stock de tornillería y bulones (id: ferr-inventario-recuento) — est 4h
- [ ] Cargar productos nuevos al sistema (id: ferr-inventario-altas) — depende: ferr-inventario-recuento
- [ ] Cargar la lista de precios nueva — esperando al proveedor (lista de precios de noviembre) desde 2026-10-28 (id: ferr-inventario-precios)

### Entregar cotización del catering (id: ms-catering)
prioridad: puedo adelantar · estado: activo · vence: 2026-11-25 · nota: [[cocina-eventos]]
cierra cuando: la cotización está enviada al cliente
próxima: cotizar el catering con los precios disponibles
- [ ] Cotizar catering para un casamiento (id: cocina-eventos-catering) — est 3h
  - preguntar si hay menú vegetariano

## Personal

### Renovar la habilitación (id: ms-habilitacion)
prioridad: tengo que · estado: esperando a la gestoría (comprobante del trámite) desde 2026-10-15 · vence: 2026-11-03 · nota: —
cierra cuando: la habilitación renovada está en mano
próxima: con el comprobante, presentar la renovación
- [ ] Presentar renovación de habilitación municipal (id: habilitacion) — est 2h

## Bandeja
- Consultar por el curso de marketing; falta decidir el resultado y el milestone.
