# letter-masked-portrait-cuts (字母里的人像快切)

In-app Agent skill: warm mustard-yellow textured paper with giant ultra-heavy block uppercase letter masks hard-cutting across 4 beats (`1088×816`, 4:3, 30 fps, 8.133 s MP4), revealing high-contrast monochrome halftone-textured portrait video inside each letter stroke before cutting cleanly to a centered dark date/tagline row.

- **Effect ID**: `b5-f049`
- **Output**: MP4 `1088×816` · 30 fps · 244 frames (`8.133s`) · H.264 `yuv420p` `+faststart`
- **Input**: Single video clip (`.mp4/.mov/.mkv/.webm`) or still photo (`.jpg/.png/.webp` with smooth Ken Burns motion)
- **In-App Compliant**: 100% offline deterministic rendering (Python stdlib + Pillow + NumPy + ffmpeg), bundled OFL fonts, zero external APIs or runtime downloads, validated with `creation-skill-creator` 7-gate strict preflight (`0 errors, 0 warnings`).

## Quick Usage

See [SKILL.md](SKILL.md) for the full in-app execution contract and [references/params.md](references/params.md) for all JSON parameters.

```bash
python3 scripts/render.py --out outputs --config-json '{"source": "input.mp4", "words": ["I", "STAY", "HERE", "NOW"], "end_text": "12 · 30 · 26"}'
```

## License

MIT (see [LICENSE](LICENSE); bundled fonts licensed under SIL OFL 1.1 in `assets/fonts/OFL.txt`).
