---
name: transcribe-audio
description: Transcribe local audio or video files to text, without sending anything to the cloud. Use when the user asks to listen to one or more files or turn them into text ("transcribe this", "what does this voice note say", "escuchá este audio", "pasalo a texto"), and when another skill needs to understand an audio (a voice note from a chat, an unclear stretch of a meeting).
---

# Transcribe audio (local transcription)

Turns audio into text on the user's machine. Default engine: **faster-whisper `large-v3`** on CPU. On a Mac with Apple Silicon there is another one, much faster: **Parakeet** (`--engine parakeet`), which detects the language itself and may drift into English with audio in Rioplatense Spanish.

It needs `uv` and `ffmpeg`. `uv` downloads the dependencies and they don't touch the system's Python. The first time it downloads the model (about 3 GB) and takes a while.

```bash
S=.claude/skills/transcribe-audio/transcribe.py         # from the root of the repo; linked: ~/.claude/skills/transcribe-audio/transcribe.py
caffeinate -i uv run $S --lang es "audio 1.opus" b.m4a  # one or several files, in Spanish
caffeinate -i uv run $S --dir ~/Downloads --last 2      # the 2 newest in a folder
caffeinate -i uv run $S --json a.opus                   # text, duration and language, for another script
```

`caffeinate -i` keeps the Mac from falling asleep halfway: on CPU it takes about as long as the audio lasts. On Linux, leave it out.

- `--lang es`: language of the audio for Whisper (`en`, `pt`…). **Pass it whenever you know it**, from the chat or from who is speaking. Without it, Whisper detects it, and in short notes it can get it wrong: then it drops words or mishears them, with no error.
- `--model medium`: a smaller, faster model.
- `--no-vad`: doesn't trim silences. With the filter on, Whisper repeats itself less in long notes.
- `--bench`: runs the two engines on the same files and compares them (`--help`).

Progress goes to stderr and the transcript to stdout, with a heading per file. It exits with 1 only if it couldn't transcribe any; if some failed, those files appear with `(ERROR)`.

**A WhatsApp voice note:** if `## Own tools` in `state/context.md` (at the root of this repo, resolving the link) names a skill for WhatsApp, use that one. If not, download it with `wacli media download --chat <JID> --id <MsgID> --output <file>.ogg`, only from the chats in `state/chats.txt`. Old ones may give a 404: WhatsApp deletes them from its server.

After transcribing, attribute the text file by file. For a voice note a summary is usually enough, and the full text if they ask for it. Whatever has to be kept goes to the vault with the `second-brain` skill, one paragraph per line, without breaking lines by hand.

Answer in the user's language and leave the transcript in the language it was spoken in; what you write down goes in the words the file or the vault already uses (section names and values come from its `_meta/taxonomy.md`; `## Own tools` can be `## Herramientas propias`).
