// tasks-parser.js — lee state/tasks.md (formato en docs/PROYECTOS.md). Función pura, sólo lectura.
//
// Tolera el formato anterior: un milestone sin `cierra cuando:` devuelve cierra_cuando null, y las
// líneas libres debajo del milestone quedan en `notas`.
//
// CLI:  node viewer/tasks-parser.js <ruta a tasks.md>   -> JSON
'use strict';

const ID_RE = /\(id:\s*([^)\s]+)\s*\)/;

// `esperando a <quién> (<qué>) desde YYYY-MM-DD`. Lo que sigue a la fecha no es parte de la espera.
function parseEspera(text) {
  const m = String(text || '').match(/^esperando a(l)?\s+(.+)$/);
  if (!m) return null;
  const rest = m[2];
  const desde = rest.match(/\sdesde\s+(\d{4}-\d{2}-\d{2})/);
  const cuerpo = (desde ? rest.slice(0, desde.index) : rest.replace(/\sdesde:?\s+sin dato.*$/, '')).trim();
  const par = cuerpo.match(/^(.*?)\s*\((.*)\)$/);
  const quien = (m[1] ? 'el ' : '') + (par ? par[1] : cuerpo);
  return { quien, que: par ? par[2] : null, desde: desde ? desde[1] : null };
}

function parseTask(line) {
  const m = line.match(/^- \[([ xX])\]\s+(.*)$/);
  if (!m) return null;
  const idm = m[2].match(ID_RE);
  const task = {
    id: idm ? idm[1] : null, title: '', done: m[1] !== ' ',
    espera: null, vence: null, est: null, depende: [], depende_texto: null, notas: [], subitems: [],
  };
  // El título va antes de la id; los campos, antes o después.
  const split = (s) => s.split(/(?:^|\s+)—\s+/).map((x) => x.trim()).filter(Boolean);
  const antes = split(idm ? m[2].slice(0, idm.index) : m[2]);
  const despues = split(idm ? m[2].slice(idm.index + idm[0].length) : '');
  const title = [];
  [...antes, ...despues].forEach((p, i) => {
    let f;
    if ((f = parseEspera(p))) task.espera = f;
    else if ((f = p.match(/^vence:?\s+(\S+)$/))) task.vence = f[1];
    else if ((f = p.match(/^est:?\s+(.+)$/))) task.est = f[1];
    else if ((f = p.match(/^depende:\s*(.+)$/))) {
      const ids = f[1].split(',').map((s) => s.trim()).filter(Boolean);
      if (ids.every((s) => /^[a-z0-9][a-z0-9-]*$/.test(s))) task.depende = ids;
      else task.depende_texto = f[1];                       // formato viejo: una persona o algo externo
    } else if (i < antes.length) title.push(p);             // un título puede llevar su propia raya
    else task.notas.push(p);
  });
  task.title = title.join(' — ');
  return task;
}

// `prioridad: … · estado: … · vence: … · nota: [[slug]]`
function parseMeta(line) {
  const out = {};
  let key = null;
  for (const part of line.split(/\s+·\s+/)) {
    const m = part.match(/^(prioridad|estado|vence|nota):\s*(.*)$/);
    if (m) { key = m[1]; out[key] = m[2].trim(); }
    else if (key) out[key] += ` · ${part}`;                 // un `·` adentro de un valor
  }
  const clean = (v) => (!v || v === '—' ? null : v);
  return {
    prioridad: clean(out.prioridad), estado: clean(out.estado), vence: clean(out.vence),
    nota: clean((out.nota || '').replace(/^\[\[|\]\]$/g, '')),
  };
}

function parseTasks(md) {
  const projects = [];
  const bandeja = [];
  let project = null, ms = null, task = null, enBandeja = false;
  for (const raw of String(md).split(/\r?\n/)) {
    const line = raw.trimEnd();
    let m;
    if ((m = line.match(/^## (.+)$/))) {
      ms = task = null;
      enBandeja = m[1].trim() === 'Bandeja';
      project = enBandeja ? null : { name: m[1].trim(), milestones: [] };
      if (project) projects.push(project);
    } else if (enBandeja) {
      if ((m = line.match(/^- (.+)$/)) && m[1] !== '_vacía_') bandeja.push(m[1]);
    } else if (project && (m = line.match(/^### (.+)$/))) {
      const idm = m[1].match(ID_RE);
      ms = {
        id: idm ? idm[1] : null, name: m[1].replace(ID_RE, '').trim(),
        prioridad: null, estado: null, vence: null, nota: null, espera: null,
        cierra_cuando: null, proxima: null, notas: [], tasks: [],
      };
      task = null;
      project.milestones.push(ms);
    } else if (ms && line) {
      const t = parseTask(line);
      if (t) ms.tasks.push((task = t));
      else if (task && (m = line.match(/^\s+- (.+)$/))) task.subitems.push(m[1]);
      else if (/^prioridad:/.test(line)) { Object.assign(ms, parseMeta(line)); ms.espera = parseEspera(ms.estado); }
      else if ((m = line.match(/^cierra cuando:\s*(.+)$/))) ms.cierra_cuando = m[1];
      else if ((m = line.match(/^próxima:\s*(.+)$/))) ms.proxima = m[1];
      else ms.notas.push(line);
    }
  }
  return { projects, bandeja };
}

module.exports = { parseTasks, parseTask, parseEspera };

if (require.main === module) {
  console.log(JSON.stringify(parseTasks(require('fs').readFileSync(process.argv[2], 'utf8')), null, 2));
}
