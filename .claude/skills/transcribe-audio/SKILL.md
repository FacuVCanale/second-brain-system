---
name: escuchar-audios
description: Transcribir archivos locales de audio o video a texto, sin mandar nada a la nube. Usar cuando el usuario pide escuchar o pasar a texto uno o más archivos, y cuando otra skill necesita entender un audio (una nota de voz de un chat, un tramo dudoso de una reunión).
---

# Escuchar audios (transcripción local)

Convierte audio a texto en la máquina del usuario. Motor por defecto: **faster-whisper `large-v3`** en CPU. En una Mac con Apple Silicon hay otro, mucho más rápido: **Parakeet** (`--engine parakeet`), que detecta el idioma solo y con un audio en rioplatense se puede ir al inglés.

Necesita `uv` y `ffmpeg`. Las dependencias las baja `uv` y no tocan el Python del sistema. La primera vez baja el modelo (unos 3 GB) y tarda.

```bash
S=.claude/skills/escuchar-audios/transcribe.py          # desde la raíz del repo; enlazada: ~/.claude/skills/escuchar-audios/transcribe.py
caffeinate -i uv run $S "audio 1.opus" b.m4a            # uno o varios archivos
caffeinate -i uv run $S --dir ~/Downloads --last 2      # los 2 más nuevos de una carpeta
caffeinate -i uv run $S --json a.opus                   # texto, duración e idioma, para otro script
```

`caffeinate -i` evita que la Mac se duerma a la mitad: en CPU tarda más o menos lo que dura el audio. En Linux va sin eso.

- `--lang en`: idioma del audio para Whisper (default `es`).
- `--model medium`: un modelo más chico y más rápido.
- `--no-vad`: no recorta silencios. Con el filtro puesto, Whisper repite menos en notas largas.
- `--bench`: corre los dos motores sobre los mismos archivos y los compara (`--help`).

El progreso sale por stderr y la transcripción por stdout, con un encabezado por audio. Sale con 1 sólo si no pudo transcribir ninguno; si falló alguno, ese audio figura con `(ERROR)`.

**Una nota de voz de WhatsApp:** si `## Herramientas propias` de `state/context.md` (en la raíz de este repo, resolviendo el enlace) nombra una skill para WhatsApp, va por ésa. Si no, se baja con `wacli media download --chat <JID> --id <MsgID> --output <archivo>.ogg`, sólo de los chats de `state/chats.txt`. Las viejas pueden dar 404: WhatsApp las borra de su servidor.

Después de transcribir, el texto se atribuye por archivo. Para una nota de voz suele alcanzar un resumen, y el texto completo si lo piden. Lo que haya que guardar va al vault con la skill `second-brain`, un párrafo por línea, sin cortar renglones a mano.
