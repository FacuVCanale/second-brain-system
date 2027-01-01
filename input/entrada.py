#!/usr/bin/env python3
"""La entrada única: lo nuevo de cada fuente desde la última vez que se procesó.

    entrada.py juntar --salida lote.md [--dias 7] [--solo FUENTE]    lo nuevo, a un archivo; al lado queda lote.json
    entrada.py hecho lote.json [--menos ID] [--con mail [--falto CUENTA]]
    entrada.py estado                                cuándo se procesó y hasta dónde

`juntar` no marca nada como visto: si el proceso se corta, lo mismo vuelve a salir. `hecho` marca sólo lo que ese
lote mostró. La memoria vive en state/entrada.json. --dias vale la primera vez que aparece una fuente o un chat;
después, nada queda afuera por viejo. La excepción: un mensaje que llega con más de SOLAPE de atraso.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fuentes  # noqa: E402
import yogurt  # noqa: E402

MARCAS = fuentes.RAIZ / "state/entrada.json"
TAREAS = fuentes.RAIZ / "state/tasks.md"
SOLAPE = timedelta(days=7)  # un mensaje puede llegar tarde, con hora anterior a la última leída
CONTEXTO = 4
CONECTORES = ("mail",)  # los lee el agente; acá sólo se recuerda hasta cuándo
FUENTES = {"reuniones": "Reuniones", "whatsapp": "WhatsApp", "inbox": "Inbox del vault",
           "bandeja": "Bandeja del planner", "calendario": "Calendario", "mail": "Mail"}


def iso(d: datetime) -> str:
    """Siempre en UTC y con el mismo largo, para que comparar como texto sea comparar la hora."""
    return d.astimezone(timezone.utc).isoformat(timespec="seconds")


# --- memoria -----------------------------------------------------------------
# {"inicio": hora, "procesado": hora del último lote cerrado, "reuniones": {id: duración en ms}, "mail": hora,
#  "mail_falta": {cuenta que no se pudo leer: desde cuándo},
#  "whatsapp": {jid: {"desde": hora, "hasta": hora, "vistos": {id: [hora, huella del texto]}}}}

def conflictos() -> list[Path]:
    """Lo que deja drive-sync cuando el archivo cambió en dos máquinas: el original desaparece."""
    return sorted(MARCAS.parent.glob(MARCAS.name + ".conflict-*"))


def tramo(a: tuple[str, str], b: tuple[str, str]) -> tuple[str, str]:
    """Lo leído por dos máquinas, cada una (desde, hasta). Con un hueco en el medio vale sólo el primero."""
    a, b = sorted((a, b))
    return (a[0], max(a[1], b[1])) if b[0] <= a[1] else a


def sumar_reuniones(m: dict, otras: dict) -> None:
    propias = m.setdefault("reuniones", {})
    for ident, dura in otras.items():
        propias[ident] = max(dura, propias.get(ident, 0))


def unir(a: dict, b: dict) -> dict:
    """Dos memorias en una: lo que cualquiera de las dos ya leyó, sin saltear lo que ninguna leyó."""
    if not a or not b:
        return a or b
    m: dict = {"inicio": min(a["inicio"], b["inicio"])}
    if ultimo := max(a.get("procesado", ""), b.get("procesado", "")):
        m["procesado"] = ultimo
    sumar_reuniones(m, a.get("reuniones", {}))
    sumar_reuniones(m, b.get("reuniones", {}))
    for c in CONECTORES:
        desde, hasta = tramo(*((x["inicio"], x.get(c) or x["inicio"]) for x in (a, b)))
        if hasta > desde:
            m[c] = hasta
    faltas = [f for x in (a, b) for f in x.get("mail_falta", {}).items()]
    if faltas and "mail" in m:  # si no, se lee todo desde el inicio
        m["mail_falta"] = {n: min(m["mail"], *(h for c, h in faltas if c == n)) for n, _ in faltas}
    for jid in {**a.get("whatsapp", {}), **b.get("whatsapp", {})}:
        chats = [x["whatsapp"][jid] for x in (a, b) if jid in x.get("whatsapp", {})]
        desde, hasta = tramo(*((x["desde"], x.get("hasta") or x["desde"]) for x in (chats[0], chats[-1])))
        m.setdefault("whatsapp", {})[jid] = {
            "desde": desde, **({"hasta": hasta} if hasta > desde else {}),
            "vistos": {k: v for x in chats for k, v in x.get("vistos", {}).items()}}
    return m


def leer_marcas() -> dict:
    m: dict = {}
    for p in [MARCAS] * MARCAS.exists() + conflictos():
        try:
            m = unir(m, json.loads(p.read_text()))
        except ValueError:
            sys.exit(f"{p} está roto. Recuperalo de .drive-backups/ antes de seguir; sin él se procesa todo de nuevo.")
    return m


def guardar_marcas(m: dict) -> None:
    viejos, texto = conflictos(), json.dumps(m, ensure_ascii=False, sort_keys=True) + "\n"
    if not viejos and MARCAS.exists() and MARCAS.read_text() == texto:
        return  # reescribirlo igual le cambia la fecha, y el sync lo toma como un cambio
    tmp = MARCAS.with_suffix(".tmp")
    tmp.write_text(texto)
    os.replace(tmp, MARCAS)
    for p in viejos:  # ya están adentro
        p.unlink()


# --- cada fuente devuelve (texto, lote) --------------------------------------

def huella(m: dict) -> int:
    return zlib.crc32("|".join(str(m.get(k) or "") for k in ("Text", "MediaCaption", "MediaType", "Revoked")).encode())


def un_chat(jid: str, nombre: str, marca: dict, zona) -> tuple[str, dict]:
    desde = datetime.fromisoformat(marca["desde"])
    if marca.get("hasta"):
        desde = max(desde, datetime.fromisoformat(marca["hasta"]) - SOLAPE)
    vistos, filas, nuevos = marca.get("vistos", {}), [], {}
    for m in fuentes.mensajes(jid, desde):
        antes = vistos.get(m["MsgID"])
        nuevo = not antes or antes[1] != huella(m)
        if nuevo:
            nuevos[m["MsgID"]] = [iso(fuentes.momento(m)), huella(m)]
        if m.get("ReactionToID") or (m.get("Revoked") and not (nuevo and antes)):
            continue
        if m.get("Revoked"):  # ya se había procesado: puede haber dejado una tarea
            r = fuentes.renglon({**m, "Revoked": False, "Text": m.get("Text") or "[mensaje]"}, zona, None)
            filas.append((True, r + " (borrado después de procesado)"))
            continue
        r = fuentes.renglon(m, zona, None) or fuentes.renglon({**m, "Text": "[mensaje sin texto]"}, zona, None)
        filas.append((nuevo, ("" if nuevo else "(ya visto) ") + r + (" (editado)" if nuevo and antes else "")))
    primero = next((i for i, (nuevo, _) in enumerate(filas) if nuevo), None)
    if primero is None:
        return "", nuevos
    return f"### {nombre} ({jid})\n" + "\n".join(r for _, r in filas[max(0, primero - CONTEXTO):]), nuevos


def whatsapp(marcas: dict, zona) -> tuple[str, dict, list[str]]:
    if not fuentes.CHATS.exists():
        raise RuntimeError("state/chats.txt quedó en conflicto entre dos máquinas: hay que unir las dos versiones")
    aviso = "" if fuentes.sincronizar_whatsapp() else \
        "NO SE PUDO confirmar que WhatsApp quedó al día: puede faltar lo último.\n\n"
    bloques, lote, fallaron = [], {}, []

    def leer(c):
        try:
            return c, *un_chat(*c, marcas["whatsapp"][c[0]], zona), False
        except Exception as e:  # un chat que falla no frena a los demás ni se marca
            return c, f"### {c[1]}\nNO SE PUDO: {e}", {}, True
    with ThreadPoolExecutor(4) as ex:
        for (jid, _), texto, ids, mal in ex.map(leer, fuentes.leer_chats(fuentes.CHATS.read_text())):
            if texto:
                bloques.append(texto)
            if ids:
                lote[jid] = ids
            if mal:
                fallaron.append(jid)
    return aviso + ("\n\n".join(bloques) or "nada nuevo"), lote, fallaron


def con_nota(vault: Path) -> set[str]:
    """Ids de reuniones que ya tienen nota en el vault: `yogurt: <id>` en el frontmatter, uno o una lista."""
    ids: set[str] = set()
    for p in vault.rglob("*.md"):
        if any(x.startswith(".") for x in p.relative_to(vault).parts):
            continue
        try:
            cabeza = re.match(r"---\n(.*?)\n---", p.read_text(errors="replace"), re.S)
        except OSError:  # un enlace roto no frena a las demás
            continue
        if cabeza and (m := re.search(r"^yogurt:(.*(?:\n\s*- .*)*)", cabeza[1], re.M)):
            ids.update(re.findall(r"[0-9a-f][0-9a-f-]{7,}", m[1].lower()))
    return ids


def reuniones(marcas: dict, vault: Path) -> tuple[str, dict, list[str]]:
    notas, lineas, lote = con_nota(vault), [], {}
    pendientes = []
    desde = datetime.fromisoformat(marcas["inicio"]).timestamp() * 1000
    con = yogurt.abrir()
    for m in yogurt.reuniones(con):
        if m["source"] == "import" or m["state"] == "prepared" or m["started_at"] < desde:
            continue
        dura, antes, aviso = m["duration_ms"] or 0, marcas.get("reuniones", {}).get(m["id"]), ""
        if antes is not None:
            if dura - antes < 60_000:
                continue
            aviso = "  (siguió después de procesada: falta el final)"
        elif any(m["id"].lower().startswith(n) for n in notas):  # la nota sola no prueba que se haya terminado
            aviso = "  (ya tiene nota: confirmá que esté entera y que sus tareas quedaron)"
        lineas.append("- " + yogurt.renglon(m) + aviso)
        if yogurt.falta(m):
            pendientes.append(m["id"])
        else:
            lote[m["id"]] = dura
    con.close()
    return "\n".join(lineas) or "nada nuevo", lote, pendientes


def inbox(vault: Path) -> str:
    todos = sorted(p.relative_to(vault) for p in (vault / "Inbox").rglob("*") if p.is_file() and not p.name.startswith("."))
    notas = [p for p in todos if "transcripts" not in p.parts]
    aparte = len(todos) - len(notas)
    return ("\n".join(f"- {n}" for n in notas) or "vacío") + (f"\n\nAparte, {aparte} en `transcripts/`." if aparte else "")


def bandeja() -> str:
    if not TAREAS.exists():
        raise RuntimeError("state/tasks.md quedó en conflicto entre dos máquinas: hay que unir las dos versiones")
    m = re.search(r"^## Bandeja[ \t]*\n(.*?)(?=^## |\Z)", TAREAS.read_text(), re.M | re.S)
    return "\n".join(l for l in (m[1] if m else "").splitlines() if l.strip() and "_vacía_" not in l) or "vacía"


# --- comandos ----------------------------------------------------------------

def juntar(a) -> int:
    lateral = a.salida.with_suffix(".json")
    if a.salida.suffix != ".md":
        sys.exit("--salida tiene que terminar en .md: al lado va el .json")
    if a.salida.exists() or lateral.exists():
        sys.exit(f"{a.salida} ya existe. Usá otro nombre: ese lote puede estar a medio procesar.")
    ahora = datetime.now().astimezone()
    inicio, marcas, vault = iso(ahora - timedelta(days=a.dias or 7)), leer_marcas(), fuentes.config()["vault"]
    if a.dias and marcas:
        print("Ojo: --dias vale sólo para un chat nuevo; lo demás sigue desde donde quedó.")
    # Desde cuándo se mira algo que nunca se procesó se fija una sola vez, o lo del medio envejece y se pierde.
    marcas.setdefault("inicio", inicio)
    con_wa = bool(shutil.which("wacli")) and any(fuentes.CHATS.parent.glob(fuentes.CHATS.name + "*"))
    for jid, _ in fuentes.leer_chats(fuentes.CHATS.read_text()) if con_wa and fuentes.CHATS.exists() else []:
        marcas.setdefault("whatsapp", {}).setdefault(jid, {}).setdefault("desde", inicio)
    guardar_marcas(marcas)
    hay = {
        "Reuniones": ((yogurt.DATOS / "yogurt.db").exists(), lambda: reuniones(marcas, vault)),
        "WhatsApp": (con_wa, lambda: whatsapp(marcas, ahora.tzinfo)),
        "Inbox del vault": ((vault / "Inbox").is_dir(), lambda: (inbox(vault), {}, [])),
        "Bandeja del planner": (any(TAREAS.parent.glob(TAREAS.name + "*")), lambda: (bandeja(), {}, [])),
    }
    pedidas = {FUENTES[x] for x in a.solo or FUENTES}
    hay = {n: x for n, x in hay.items() if n in pedidas}
    partes, lote = [], {"juntado": iso(ahora), "fuentes": a.solo or list(FUENTES), "fallaron": [], "pendientes": []}
    with ThreadPoolExecutor() as ex:
        tareas = {n: ex.submit(f) for n, (si, f) in hay.items() if si}
        for n, t in tareas.items():
            try:
                texto, ids, mal = t.result()
            except Exception as e:
                texto, ids, mal = f"NO SE PUDO: {e}", {}, [n]
            partes.append(f"## {n}\n\n{texto}")
            lote["pendientes" if n == "Reuniones" and n not in mal else "fallaron"] += mal
            if ids:
                lote[n.lower()] = ids
    if "Calendario" in pedidas:
        partes.append("## Calendario\n\nPor su conector: todo, de hoy a 30 días, contra lo que ya está anotado.")
    if "Mail" in pedidas:
        def desde(hora):
            d = datetime.fromisoformat(hora).astimezone()
            return f"desde {d:%Y-%m-%d %H:%M %Z} (en Gmail, `after:{d.timestamp():.0f}`)"
        partes.append("\n".join([
            f"## Mail\n\nPor donde dice `## Entrada`, en cada cuenta: lo que llegó o cambió {desde(marcas.get('mail') or marcas['inicio'])}."
            + (" Lo anterior ya se leyó." if marcas.get("mail") else ""),
            *(f"- En «{c}», {desde(h)}: la última vez no se pudo leer." for c, h in marcas.get("mail_falta", {}).items())]))
    faltan = [n for n, (si, _) in hay.items() if not si]
    cabeza = f"# Entrada\n\nJuntado {ahora:%a %d/%m/%Y %H:%M %Z}." + (f" Sin configurar: {', '.join(faltan)}." if faltan else "")
    a.salida.write_text("\n\n".join([cabeza, *partes]) + "\n")
    lateral.write_text(json.dumps(lote, ensure_ascii=False) + "\n")
    print(f"{a.salida}\n{lateral}" + (f"\nNO SE PUDO: {', '.join(lote['fallaron'])}" if lote["fallaron"] else ""))
    return 0


def resolver(menos: list[str], lote: dict) -> set[str]:
    """Los ids completos de lo que se deja afuera. El lote los muestra cortos: vale el principio, si es uno solo."""
    todos = [*lote.get("reuniones", {}), *lote.get("whatsapp", {}), *lote.get("fallaron", []),
             *lote.get("pendientes", [])]
    afuera = set()
    for x in menos:
        hits = [t for t in todos if t == x] or [t for t in todos if x and t.startswith(x)]
        if len(hits) != 1:
            sys.exit(f"--menos {x!r} coincide con {len(hits)} cosas del lote. No se marcó nada.")
        afuera.add(hits[0])
    return afuera


def marcar_mail(marcas: dict, hora: str, falto: list[str]) -> None:
    """Una cuenta a la que no se pudo entrar sale la próxima desde donde estaba, sin repetir las demás."""
    if hora <= marcas.get("mail", ""):
        return  # un lote viejo: uno más nuevo ya leyó lo mismo
    antes, viejas = marcas.get("mail") or marcas.get("inicio") or hora, marcas.pop("mail_falta", {})
    # Si la misma cuenta vuelve con otro nombre, arrastra lo que faltaba: antes releer que perder un mail.
    antes = min([antes, *(h for c, h in viejas.items() if c not in falto)])
    if falto:
        marcas["mail_falta"] = {c: viejas.get(c, antes) for c in falto}
    marcas["mail"] = hora


def aplicar(marcas: dict, lote: dict, menos: set[str], con: set[str], falto: list[str] = ()) -> dict:
    sumar_reuniones(marcas, {i: d for i, d in lote.get("reuniones", {}).items() if i not in menos})
    for jid, ids in lote.get("whatsapp", {}).items():
        if jid in menos:
            continue
        m = marcas.setdefault("whatsapp", {}).setdefault(jid, {})
        vistos = {**m.get("vistos", {}), **ids}
        # Un mensaje con hora futura no tiene que tapar lo que llegue antes.
        m["hasta"] = max(m.get("hasta", ""), min(max(t for t, _ in ids.values()), lote["juntado"]))
        piso = iso(datetime.fromisoformat(m["hasta"]) - SOLAPE)
        m["vistos"] = {i: v for i, v in vistos.items() if v[0] >= piso}
        m.setdefault("desde", min(t for t, _ in ids.values()))
    if "mail" in con:
        marcar_mail(marcas, lote["juntado"], falto)
    if set(FUENTES) <= set(lote["fuentes"]) and not lote["fallaron"]:  # si faltó algo, no está todo al día
        marcas["procesado"] = max(marcas.get("procesado", ""), lote["juntado"])
    return marcas


def hecho(a) -> int:
    lote = json.loads(a.lote.read_text())
    menos = resolver(a.menos, lote)
    if ajenas := set(a.con) - set(lote["fuentes"]):
        sys.exit(f"Este lote no pidió {', '.join(ajenas)}. No se marcó nada.")
    if a.falto and "mail" not in a.con:
        sys.exit("--falto va con --con mail. Si no se leyó ninguna cuenta, ninguno de los dos. No se marcó nada.")
    guardar_marcas(aplicar(leer_marcas(), lote, menos, set(a.con), a.falto))
    return estado(a)


def estado(_) -> int:
    m, nombres = leer_marcas(), dict(fuentes.leer_chats(fuentes.CHATS.read_text())) if fuentes.CHATS.exists() else {}

    def local(h):
        return f"hasta {datetime.fromisoformat(h).astimezone():%Y-%m-%d %H:%M}" if h else "nunca"
    print(f"Último lote completo: {local(m.get('procesado')).removeprefix('hasta ')}")
    print(f"Reuniones procesadas: {len(m.get('reuniones', {}))}")
    for jid, x in m.get("whatsapp", {}).items():
        print(f"WhatsApp, {nombres.get(jid, jid)}: {local(x.get('hasta')) if x.get('hasta') else 'sin mensajes'}")
    print(f"Mail: {local(m.get('mail'))}")
    for c, h in m.get("mail_falta", {}).items():
        print(f"Mail, {c}: {local(h)}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    j = sub.add_parser("juntar")
    j.add_argument("--salida", type=Path, required=True)
    j.add_argument("--dias", type=int, help="cuánto mirar para atrás la primera vez (7)")
    j.add_argument("--solo", action="append", choices=FUENTES, help="sólo esa fuente; se puede repetir")
    j.set_defaults(f=juntar)
    h = sub.add_parser("hecho")
    h.add_argument("lote", type=Path)
    h.add_argument("--menos", action="append", default=[], help="id de reunión o JID que quedó sin procesar; vale el principio")
    h.add_argument("--con", action="append", default=[], choices=CONECTORES)
    h.add_argument("--falto", action="append", default=[], metavar="CUENTA", help="con --con mail: una cuenta que no se pudo leer; se puede repetir")
    h.set_defaults(f=hecho)
    sub.add_parser("estado").set_defaults(f=estado)
    a = p.parse_args()
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
