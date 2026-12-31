#!/usr/bin/env python3
"""Control de `state/tasks.md` sin LLM: marca lo que quedó viejo. Sólo lee.

Uso:
  python3 scripts/control-tareas.py                  # markdown por stdout, contra este repo
  python3 scripts/control-tareas.py --json
  python3 scripts/control-tareas.py --root <repo> --hoy YYYY-MM-DD --sin-gh

Alertas:
  ref-cerrada         una tarea abierta cita un issue o PR que ya está cerrado o mergeado
  pr-con-id           un PR mergeado nombra la id de una tarea abierta
  depende-roto        `depende:` apunta a algo archivado, pausado, cerrado o inexistente, o no es una id
  vencida             `vence` es anterior a hoy (hora de Buenos Aires)
  espera-larga        «esperando a … desde …» hace más de 14 días
  sin-cierra-cuando   milestone activo sin `cierra cuando:`; si el valor empieza con «—», el usuario decidió que
                      por ahora no tiene cierre y no se marca

Las dos primeras usan `gh`. Sin red o sin `gh` se saltean y la salida lo dice.
Sale con 0 aunque haya alertas; con 2 si no pudo leer la data.
"""

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = str(Path(__file__).resolve().parent.parent)
DIAS_ESPERA = 14
LIMITE_PRS = 300  # por repo, los últimos mergeados; la salida dice si no alcanzó

TITULOS = {
    "ref-cerrada": "Issue o PR citado que ya está cerrado",
    "pr-con-id": "PR mergeado que nombra una tarea abierta",
    "depende-roto": "`depende:` roto",
    "vencida": "Vencidas",
    "espera-larga": "Esperas de más de %d días" % DIAS_ESPERA,
    "sin-cierra-cuando": "Milestones activos sin `cierra cuando:`",
}

RE_ID = re.compile(r"\(id:\s*([\w.-]+)\s*\)")
RE_TAREA = re.compile(r"^\s*- \[( |x|X)\]\s+(.*)$")
RE_ESPERA = re.compile(r"esperando (al?\s+.+?)\s+desde\s+(\d{4}-\d{2}-\d{2})")
RE_FORMA_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)+$")


class NoSePudoLeer(Exception):
    pass


class GhNoDisponible(Exception):
    """No hay `gh`, sesión o red: ninguna consulta va a andar."""


class GhFallo(Exception):
    """Falló una consulta puntual (repo sin acceso, número inexistente)."""


# ---------- lectura de state/ ----------

def parsear_tasks(texto):
    """Milestones con sus tareas. Las líneas sangradas bajo una tarea son sub-ítems suyos."""
    milestones, ms, tarea, proyecto = [], None, None, None
    for linea in texto.splitlines():
        if linea.startswith("## "):
            proyecto, ms, tarea = linea[3:].strip(), None, None
            continue
        if linea.startswith("### "):
            m = RE_ID.search(linea)
            ms = {
                "id": m.group(1) if m else None,
                "nombre": RE_ID.sub("", linea[4:]).strip(),
                "proyecto": proyecto, "prioridad": "", "estado": "", "vence": None,
                "nota": None, "cierra_cuando": None, "tareas": [],
            }
            milestones.append(ms)
            tarea = None
            continue
        if ms is None:
            continue
        m = RE_TAREA.match(linea)
        if m and (not linea[0].isspace() or RE_ID.search(linea)):
            cuerpo = m.group(2)
            mid = RE_ID.search(cuerpo)
            tarea = {
                "id": mid.group(1) if mid else None,
                "abierta": m.group(1) == " ",
                "texto": cuerpo,
                "titulo": titulo_de(cuerpo),
                "subitems": [],
            }
            ms["tareas"].append(tarea)
        elif tarea is not None and linea[:1].isspace() and linea.strip():
            tarea["subitems"].append(linea.strip())
        elif linea.startswith("prioridad:"):
            ms["prioridad"] = campo(linea, "prioridad") or ""
            ms["estado"] = campo(linea, "estado") or ""
            ms["vence"] = fecha(campo(linea, "vence"))
            nota = re.search(r"\[\[([^\]|]+)", campo(linea, "nota") or "")
            ms["nota"] = nota.group(1).strip() if nota else None
        elif linea.lower().startswith("cierra cuando:"):
            ms["cierra_cuando"] = linea.split(":", 1)[1].strip() or None
        if linea.strip() and not linea[0].isspace() and not RE_TAREA.match(linea):
            tarea = None
    return milestones


def campo(linea, nombre):
    """Valor de un campo de la línea de metadata; tolera « · » adentro del valor."""
    m = re.search(
        r"(?:^|\s·\s)%s:\s*(.*?)(?=\s·\s(?:prioridad|estado|vence|nota):|$)" % nombre, linea)
    return m.group(1).strip() if m else None


def fecha(texto):
    m = re.search(r"\d{4}-\d{2}-\d{2}", texto or "")
    if not m:
        return None
    try:
        return dt.date.fromisoformat(m.group(0))
    except ValueError:
        return None


def titulo_de(cuerpo):
    t = re.split(r"\s+—\s+(?=vence\b|est\b|depende:|esperando al?\b)", RE_ID.sub("", cuerpo))[0]
    t = re.sub(r"\s+", " ", t).strip(" —")
    return t if len(t) <= 90 else t[:87].rstrip() + "…"


def activa(ms):
    """Ni pausado ni cerrado: lo que sigue vivo en tasks.md, incluidas las esperas."""
    return not re.match(r"(pausado|cerrado|en pausa)", ms["estado"])


def tareas_abiertas(milestones):
    return [(ms, t) for ms in milestones for t in ms["tareas"] if t["abierta"]]


def leer(ruta, opcional=False):
    """`opcional`: que todavía no exista es normal (nada pausado o archivado) y vale vacío."""
    if opcional and not ruta.exists():
        return ""
    try:
        return ruta.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise NoSePudoLeer("no pude leer %s: %s" % (ruta, e))


# ---------- alertas locales ----------

def alerta(tipo, id_, texto, **extra):
    return dict({"tipo": tipo, "id": id_, "texto": texto}, **extra)


def ref_ms(ms):
    return ms["id"] or ms["nombre"]


def ref_tarea(ms, t):
    return t["id"] or "(sin id, en %s)" % ref_ms(ms)


def alertas_depende(milestones, pausadas, archivadas):
    ids_ms = {ms["id"] for ms in milestones if ms["id"]}
    abiertas = {t["id"] for _, t in tareas_abiertas(milestones) if t["id"]}
    cerradas = {t["id"] for ms in milestones for t in ms["tareas"] if t["id"] and not t["abierta"]}
    salida = []
    for ms, t in tareas_abiertas(milestones):
        m = re.search(r"\bdepende:\s*(.+?)(?=\s+—\s|\s*\(id:|$)", t["texto"])
        if not m or m.group(1).strip() in ("nada", "—", "-"):
            continue
        libres = []
        for dep in (d.strip().strip("`") for d in m.group(1).split(",")):
            if not dep or dep in abiertas:
                continue
            if dep in cerradas:
                motivo = "ya está marcada hecha en tasks.md: sacá la dependencia"
            elif dep in ids_ms:
                motivo = "es un milestone, no una tarea: apuntá a la tarea que frena"
            elif dep in pausadas:
                motivo = "está pausada: reactivala o sacá la dependencia"
            elif dep in archivadas:
                motivo = "está archivada: sacá la dependencia"
            elif RE_FORMA_ID.match(dep):
                motivo = "no existe en tasks, pausadas ni archivo: corregí la id"
            else:
                libres.append(dep)
                continue
            salida.append(alerta("depende-roto", t["id"],
                                 "%s depende de `%s`, que %s" % (ref_tarea(ms, t), dep, motivo)))
        if libres:
            salida.append(alerta(
                "depende-roto", t["id"],
                "%s depende de «%s», que no es una id: si es una persona o algo externo va como "
                "`esperando a <quién> (<qué>) desde <fecha>`" % (ref_tarea(ms, t), ", ".join(libres))))
    return salida


def alertas_vencidas(milestones, hoy):
    salida = []
    for ms in milestones:
        if not activa(ms):
            continue
        if ms["vence"] and ms["vence"] < hoy:
            salida.append(alerta("vencida", ms["id"], "milestone %s venció el %s: cerralo o poné la fecha nueva"
                                 % (ref_ms(ms), ms["vence"])))
        for t in ms["tareas"]:
            m = re.search(r"—\s*vence\s+(\d{4}-\d{2}-\d{2})", t["texto"])
            v = fecha(m.group(1)) if m else None
            if t["abierta"] and v and v < hoy:
                salida.append(alerta("vencida", t["id"], "%s venció el %s: cerrala o poné la fecha nueva (%s)"
                                     % (ref_tarea(ms, t), v, t["titulo"])))
    return salida


def espera_de(texto):
    m = RE_ESPERA.search(texto)
    return (m.group(1), fecha(m.group(2))) if m else None


def misma_espera(a, b):
    """Mismo quién y misma fecha: el formato repite la espera del milestone en la tarea que la recibe."""
    return b is not None and (a[0].split(" (")[0], a[1]) == (b[0].split(" (")[0], b[1])


def alertas_esperas(milestones, hoy):
    """Devuelve (alertas, ids que esperan sin fecha legible)."""
    salida, sin_fecha = [], []

    def revisar(id_, nombre, texto):
        e = espera_de(texto)
        if e is None or e[1] is None:
            sin_fecha.append(nombre)
            return
        dias = (hoy - e[1]).days
        if dias > DIAS_ESPERA:
            salida.append(alerta("espera-larga", id_,
                                 "%s espera %s hace %d días (desde %s): reclamá o decidí otra vía"
                                 % (nombre, e[0], dias, e[1])))

    for ms in milestones:
        if not activa(ms):
            continue
        del_ms = None
        if ms["estado"].startswith("esperando a"):
            revisar(ms["id"], "milestone " + ref_ms(ms), ms["estado"])
            del_ms = espera_de(ms["estado"])
        for t in ms["tareas"]:
            m = re.search(r"—\s*(esperando al?\s.*)$", t["texto"])
            if t["abierta"] and m and not (del_ms and misma_espera(del_ms, espera_de(m.group(1)))):
                revisar(t["id"], ref_tarea(ms, t), m.group(1))
    return salida, sin_fecha


def alertas_cierre(milestones):
    return [alerta("sin-cierra-cuando", ms["id"],
                   "%s (%s) no dice cuándo se cierra: agregale `cierra cuando:`"
                   % (ref_ms(ms), ms["nombre"]))
            for ms in milestones
            if re.match(r"activo\b", ms["estado"]) and not ms["cierra_cuando"]]


# ---------- GitHub ----------

class Gh:
    """Las dos consultas que hacen falta, por subprocess. Los tests pasan uno falso."""

    def _correr(self, args):
        if not shutil.which("gh"):
            raise GhNoDisponible("no está instalado `gh`")
        try:
            p = subprocess.run(["gh"] + args, capture_output=True, text=True, timeout=90)
        except subprocess.TimeoutExpired:
            raise GhNoDisponible("`gh` no contestó en 90 s")
        if p.returncode:
            err = (p.stderr or p.stdout).strip().splitlines()
            err = err[0] if err else "salió %d" % p.returncode
            if re.search(r"error connecting|no such host|dial tcp|network|timeout|auth login|HTTP 401", p.stderr):
                raise GhNoDisponible(err)
            raise GhFallo(err)
        return json.loads(p.stdout)

    def estado(self, slug, numero):
        """(«abierto» | «cerrado» | «mergeado», es_pr, título)"""
        d = self._correr(["api", "repos/%s/issues/%d" % (slug, numero)])
        pr = d.get("pull_request")
        if d["state"] == "open":
            estado = "abierto"
        else:
            estado = "mergeado" if pr and pr.get("merged_at") else "cerrado"
        return estado, bool(pr), d["title"]

    def prs_mergeados(self, slug):
        return self._correr(["pr", "list", "--repo", slug, "--state", "merged", "--limit", str(LIMITE_PRS),
                             "--json", "number,title,body,headRefName,mergedAt"])


def leer_repos(root, dir_codigo):
    """{nombre: {slug, module}} de repo-map.json; el slug sale del remoto del clon, en la carpeta que contiene a este repo."""
    mapa = json.loads(leer(root / "state" / "repo-map.json"))["repos"]
    repos = {}
    for nombre, info in mapa.items():
        slug = None
        if (dir_codigo / nombre / ".git").exists():
            p = subprocess.run(["git", "-C", str(dir_codigo / nombre), "remote", "get-url", "origin"],
                               capture_output=True, text=True)
            m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", p.stdout.strip())
            slug = m.group(1) if m else None
        repos[nombre] = {"slug": slug, "module": info.get("module")}
    return repos


def nombra(texto, palabra):
    return re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(palabra), texto, re.I) is not None


def refs_de(texto, nota, repos):
    """(refs {(slug, n)}, números sin repo conocido).

    El repo sale, en orden: de la URL, de `dueño/repo#N` o `Repo #N`, del único repo del mapa que el
    texto nombra, o del único repo cuyo `module` es la nota del milestone. Si no alcanza, no se marca.
    """
    refs, sueltos = set(), []
    for m in re.finditer(r"github\.com/([\w.-]+/[\w.-]+)/(?:issues|pull)/(\d+)", texto):
        refs.add((m.group(1), int(m.group(2))))
    por_nombre = {n.lower(): r["slug"] for n, r in repos.items() if r["slug"]}
    nombrados = {r["slug"] for n, r in repos.items() if r["slug"] and nombra(texto, n)}
    del_modulo = {r["slug"] for r in repos.values() if r["slug"] and nota and r["module"] == nota}
    for m in re.finditer(r"(?:([\w.-]+/[\w.-]+)|([\w.-]+)\s?)?#(\d+)\b", texto):
        n = int(m.group(3))
        resto = texto[m.end():]
        if m.group(1):
            refs.add((m.group(1), n))
        elif (m.group(2) or "").lower() in por_nombre:
            refs.add((por_nombre[m.group(2).lower()], n))
        elif re.match(r"\s+(?:de|en)\s+(?:su|otro|el)\s+repo", resto):
            sueltos.append(n)
        elif len(nombrados) == 1:
            refs.add((next(iter(nombrados)), n))
        elif not nombrados and len(del_modulo) == 1:
            refs.add((next(iter(del_modulo)), n))
        else:
            sueltos.append(n)
    return refs, sueltos


def alertas_github(milestones, repos, gh):
    """Devuelve (alertas, notas). Levanta GhNoDisponible si no hay `gh` o red."""
    salida, notas = [], []
    abiertas = [(ms, t) for ms, t in tareas_abiertas(milestones) if activa(ms)]

    vistos, sin_repo = {}, []
    for ms, t in abiertas:
        refs, sueltos = refs_de(" ".join([t["texto"]] + t["subitems"]), ms["nota"], repos)
        sin_repo += ["#%d (%s)" % (n, ref_tarea(ms, t)) for n in sueltos]
        for slug, n in sorted(refs):
            if (slug, n) not in vistos:
                try:
                    vistos[slug, n] = gh.estado(slug, n)
                except GhFallo as e:
                    vistos[slug, n] = None
                    notas.append("no pude consultar %s#%d: %s" % (slug, n, e))
            if not vistos[slug, n] or vistos[slug, n][0] == "abierto":
                continue
            estado, es_pr, titulo = vistos[slug, n]
            salida.append(alerta(
                "ref-cerrada", t["id"], "%s cita el %s %s#%d, que ya está %s («%s»): cerrala o actualizala"
                % (ref_tarea(ms, t), "PR" if es_pr else "issue", slug, n, estado, titulo)))
    if sin_repo:
        notas.append("citas sin repo identificable, no chequeadas: " + ", ".join(sin_repo))

    sin_slug = sorted(n for n, r in repos.items() if not r["slug"])
    if sin_slug:
        notas.append("repos del mapa sin clon o sin remoto de GitHub, no mirados: " + ", ".join(sin_slug))
    con_id = [(ms, t) for ms, t in abiertas if t["id"]]
    for slug in sorted({r["slug"] for r in repos.values() if r["slug"]}):
        try:
            prs = gh.prs_mergeados(slug)
        except GhFallo as e:
            notas.append("no pude listar los PRs de %s: %s" % (slug, e))
            continue
        if len(prs) >= LIMITE_PRS:
            notas.append("%s: miré los últimos %d PRs mergeados (desde el %s)"
                         % (slug, len(prs), min(p["mergedAt"] for p in prs)[:10]))
        for ms, t in con_id:
            hallados = [p for p in prs
                        if nombra(" ".join([p["title"], p["body"] or "", p["headRefName"]]), t["id"])]
            if hallados:
                salida.append(alerta(
                    "pr-con-id", t["id"], "%s aparece en %s: si era el trabajo entero, cerrala" % (
                        t["id"], "; ".join("%s#%d, mergeado el %s («%s»)" % (
                            slug, p["number"], p["mergedAt"][:10], p["title"]) for p in hallados))))
    return salida, notas


# ---------- armado ----------

def controlar(root, hoy, gh=None, dir_codigo=None):
    """`gh=None` saltea las alertas de GitHub."""
    state = root / "state"
    milestones = parsear_tasks(leer(state / "tasks.md"))
    if not milestones:
        raise NoSePudoLeer("%s no tiene ningún milestone: cambió el formato o está vacío" % (state / "tasks.md"))
    pausadas = set(RE_ID.findall(leer(state / "tasks-pausadas.md", opcional=True)))
    archivadas = set(RE_ID.findall(leer(state / "tasks-archive.md", opcional=True)))

    esperas, sin_fecha = alertas_esperas(milestones, hoy)
    alertas = (alertas_vencidas(milestones, hoy) + esperas
               + alertas_depende(milestones, pausadas, archivadas) + alertas_cierre(milestones))
    notas, github = [], "ok"
    if sin_fecha:
        notas.append("esperas sin `desde AAAA-MM-DD`, no se puede medir cuánto llevan: " + ", ".join(sin_fecha))
    if gh is None:
        github = "salteado con --sin-gh"
    else:
        try:
            repos = leer_repos(root, dir_codigo or root.parent)
            de_gh, notas_gh = alertas_github(milestones, repos, gh)
            alertas += de_gh
            notas += notas_gh
        except GhNoDisponible as e:
            github = "salteado: %s" % e
        except (NoSePudoLeer, KeyError, ValueError) as e:
            github = "salteado, no pude usar state/repo-map.json o la respuesta de gh: %s" % e
    if github != "ok":
        notas.insert(0, "no se chequearon los issues y PRs citados ni los PRs que nombran tareas (%s)" % github)

    orden = list(TITULOS)
    alertas.sort(key=lambda a: orden.index(a["tipo"]))
    return {
        "fecha": hoy.isoformat(), "github": github, "alertas": alertas, "notas": notas,
        "milestones": [{"id": ms["id"], "nombre": ms["nombre"], "prioridad": ms["prioridad"],
                        "estado": ms["estado"], "cierra_cuando": ms["cierra_cuando"],
                        "tareas": [t["id"] or t["titulo"] for t in ms["tareas"] if t["abierta"]]}
                       for ms in milestones],
    }


def a_markdown(r):
    lineas = ["# Control de tareas %s" % r["fecha"], "",
              "%d milestones, %d tareas abiertas, %d alertas." % (
                  len(r["milestones"]), sum(len(m["tareas"]) for m in r["milestones"]), len(r["alertas"]))]
    for tipo, titulo in TITULOS.items():
        de_tipo = [a for a in r["alertas"] if a["tipo"] == tipo]
        if de_tipo:
            lineas += ["", "## %s (%d)" % (titulo, len(de_tipo)), ""] + ["- " + a["texto"] for a in de_tipo]
    if r["notas"]:
        lineas += ["", "## Qué no se pudo mirar", ""] + ["- " + n for n in r["notas"]]
    return "\n".join(lineas)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=ROOT, help="repo con state/ (default: el de este script)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--hoy", help="AAAA-MM-DD; default, hoy en Buenos Aires")
    ap.add_argument("--sin-gh", action="store_true", help="saltea las alertas que consultan GitHub")
    a = ap.parse_args(argv)
    hoy = dt.date.fromisoformat(a.hoy) if a.hoy else dt.datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()
    try:
        r = controlar(Path(a.root).resolve(), hoy, None if a.sin_gh else Gh())
    except NoSePudoLeer as e:
        print("control-tareas: %s" % e, file=sys.stderr)
        return 2
    print(json.dumps(r, ensure_ascii=False, indent=2) if a.json else a_markdown(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
