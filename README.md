# Maryada Ki Darar (Astro + Catbox + Synced Speaker Script)

Static, mobile-friendly audio drama player with **live speaker-labeled dialogue sync**, **forum deep-links**, and **Catbox.moe streaming** — deployed via **GitHub Pages** with zero large files in the repo.

## Hosted Audio Archives
- **Main Story (`Adhyay 101–130`, `78.09 MB`):** `https://files.catbox.moe/gcl1s3.ogg`
- **Side Story 1 (`Adhyay 1–5`, `21.84 MB`):** `https://files.catbox.moe/8sp35b.ogg`

## Adding Future Chapters (`131+`, `SS1 6+`)
1. Encode the new chapter to voice-optimized Opus `.ogg` (`20k` VBR mono, `-application voip`, `-frame_duration 40`).
2. Upload to `catbox.moe` and append a chapter entry in `src/data/stories.json` with its own `"audioUrl": "https://files.catbox.moe/<id>.ogg"`, `"start": <prev_end>`, `"duration": <dur>`, `"end": <prev_end + dur>`.
3. Run `python build_transcripts.py` to generate its synced speaker JSON in `public/transcripts/`.
4. Commit & push — GitHub Actions auto-deploys in ~15 seconds.

## Forum Deep-Links
- Jump to a chapter: `https://<user>.github.io/<repo>/?story=main&ch=130`
- Side Story: `https://<user>.github.io/<repo>/?story=ss1&ch=3`
- Exact second inside a chapter: `https://<user>.github.io/<repo>/?story=main&ch=122&t=245`

Every chapter row and the Now-Playing header include a one-click **`🔗`** Copy Link button.

## Local Dev
```bash
npm install
npm run build
npm run preview
# Open http://127.0.0.1:4321
```
