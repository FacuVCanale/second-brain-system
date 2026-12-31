// cc-life-planner — a qué categoría pertenece una tarea (estadísticas del viewer y calibración).
//
// Los nombres de proyectos son data personal: el mapeo vive en state/config.json (gitignored), clave
// `categorias`. Ejemplo en examples/config.example.json. Sin config, la categoría es el prefijo del
// módulo (`cocina-menu` → `cocina`) y lo que no tiene módulo cae en `otros`.
//
//   por_modulo   { "<prefijo del módulo>": "<categoría>" }
//   por_task_id  [ ["<regex sobre el id>", "<categoría>"], … ]   gana la primera que matchea
//   tipo         { "<categoría>": "dev|research|admin" }         qué renglón de `## Calibración` de context.md le toca

const fs = require('fs');
const path = require('path');

const CONFIG = path.resolve(__dirname, '..', 'state', 'config.json');

function loadCategories(file = CONFIG) {
  let c = {};
  if (fs.existsSync(file)) c = JSON.parse(fs.readFileSync(file, 'utf8')).categorias || {};
  return {
    por_modulo: c.por_modulo || {},
    por_task_id: (c.por_task_id || []).map(([re, cat]) => [new RegExp(re), cat]),
    tipo: c.tipo || {},
  };
}

function catFromModule(cats, mod) {
  if (!mod) return null;
  const prefijo = mod.split('-')[0];
  return cats.por_modulo[prefijo] || prefijo;
}

function catFromTaskId(cats, id) {
  const s = String(id).toLowerCase();
  const regla = cats.por_task_id.find(([re]) => re.test(s));
  return regla ? regla[1] : 'otros';
}

// meta: { task_id: {category?, module?} } armado desde los planes
function categoryOf(cats, meta, id) {
  const m = meta[id];
  if (m && m.category) return m.category;
  return catFromModule(cats, m && m.module) || catFromTaskId(cats, id);
}

module.exports = { loadCategories, categoryOf };
