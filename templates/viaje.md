<%* /* Viaje (type: project + tag `viaje`). Lo indexa el MOC de viajes por tag, no por contexto. */ -%>
---
type: project
status: active
context: vida
module: <% tp.file.title %>
inicio: 
fin: 
fechas-firmes: true   # false si todavía no están cerradas: el MOC las marca como tentativas
destinos: []
base: 
people: []
costo-estimado: 
costo-real: 
summary: ""
tags: [project, viaje]
---
<!-- `inicio` / `fin` deciden si el viaje es próximo o hecho (el MOC los compara con hoy).
     `status` dice si queda trabajo por hacer: un viaje puede estar `cerrado` (todo reservado)
     y todavía no haber salido. -->
# <% tp.file.title %>

## Estado actual
<!-- snapshot vivo, sin fechas: qué está reservado, qué falta decidir, restricciones duras. -->

## Cierre
<!-- reservas y decisiones. El MOC junta los ítems sin tildar de TODOS los viajes, así que cada uno
     tiene que entenderse fuera de esta nota: "tren Lisboa→Oporto 12/5", no "el tren". -->
- [ ] 

## Itinerario
<!-- día por día, con horarios sólo donde son una restricción real (vuelos, entradas con franja). -->

## Aprendizajes
<!-- append, señal alta. Lo que sirve para cualquier viaje va a una nota transversal. -->
- 

## Conocimiento (Brain)
- 

## Tasks activas
<!-- vista derivada de los milestones del planner con `nota:` a esta nota. No editar a mano. -->
