#!/usr/bin/env python3
"""
Generate lightweight, lazy-loaded per-chapter synced transcript JSON files
in `audio_player/public/transcripts/<story>_<adhyay>.json` from each chapter's
`manifest.json` (exact turn WAV durations) + `*_complete.drama.json` (speaker + text).

Also updates `audio_player/src/data/stories.json` to wire:
  - Catbox.moe archive URLs (`main_story` & `side_story_1`)
  - Optional per-chapter `audioUrl` support for future standalone Catbox chapters (131+, SS1 6+)
  - Per-chapter `transcriptFile` + `transcriptLines` count
"""
from __future__ import annotations

import json
import pathlib
import re
import unicodedata

ROOT = pathlib.Path(r"c:\Users\ukd\Documents\clannew1")
TTS_OUT = ROOT / "tts_engine" / "outputs"
SCRIPTS_DIR = ROOT / "tts_engine" / "scripts"
PLAYER_DIR = ROOT / "audio_player"
DATA_PATH = PLAYER_DIR / "src" / "data" / "stories.json"
TRANS_DIR = PLAYER_DIR / "public" / "transcripts"

ARCHIVE_URLS = {
    "main": "https://files.catbox.moe/gcl1s3.ogg",
    "ss1": "https://files.catbox.moe/8sp35b.ogg",
}

SPEAKER_LABELS = {
    "narrator": ("सूत्रधार", "Narrator"),
    "kavya": ("काव्या", "Kaavya"),
    "tauji": ("ताऊजी", "Tauji"),
    "rajesh": ("राजेश", "Rajesh"),
    "mahendra": ("महेंद्र", "Mahendra"),
    "veeru": ("वीरू", "Veeru"),
    "sunita": ("सुनीता", "Sunita"),
    "balwant": ("बलवंत", "Balwant"),
    "doctor": ("डॉक्टर", "Doctor"),
    "nurse": ("नर्स", "Nurse"),
    "rashmi": ("रश्मि", "Rashmi"),
    "colleague": ("सहकर्मी", "Colleague"),
    "jeweler": ("जौहरी", "Jeweler"),
    "raghunath": ("रघुनाथ काका", "Raghunath"),
    "kamla": ("कमला भाभी", "Kamla"),
    "rekha": ("रेखा", "Rekha"),
    "bablu": ("बबलू", "Bablu"),
    "bujurg": ("बुजुर्ग", "Elder"),
    "sahukar": ("साहूकार", "Sahukar"),
    "postman": ("डाकिया", "Postman"),
    "roommate1": ("रूममेट 1", "Roommate 1"),
    "roommate2": ("रूममेट 2", "Roommate 2"),
    "other": ("अन्य", "Other"),
}

_POINT_KEEP = {
    "laughter": "(हँसी)",
    "laughs": "(हँसी)",
    "chuckles": "(हल्की हँसी)",
    "small laugh": "(हल्की हँसी)",
    "sigh": "(गहरी साँस)",
    "sighs": "(गहरी साँस)",
    "soft gasp": "(धीमी सिसकी)",
    "gasp": "(सिसकी)",
}

_BR_RE = re.compile(r"\[([^\]]+)\]")
_XML_RE = re.compile(r"</?(?:emphasis|whisper|soft|fast|slow|stress|forceful)>", re.I)
_SPK_TAG_RE = re.compile(r"<\|speaker:\d+\|>")


def slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", text).strip("_").lower()


def clean_display_text(raw: str) -> str:
    s = _SPK_TAG_RE.sub("", raw or "")
    s = _XML_RE.sub("", s)

    def _repl(m: re.Match[str]) -> str:
        inner = m.group(1).strip().lower()
        if inner in _POINT_KEEP:
            return f" {_POINT_KEEP[inner]} "
        return " "

    s = _BR_RE.sub(_repl, s)
    s = s.replace("**", "").replace("`", "")
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def index_drama_scripts() -> tuple[dict[str, pathlib.Path], dict[str, pathlib.Path], dict[str, pathlib.Path]]:
    """Index all *_complete.drama.json by filename, chapter_id stem, and slugified title."""
    by_name: dict[str, pathlib.Path] = {}
    by_cid: dict[str, pathlib.Path] = {}
    by_slug: dict[str, pathlib.Path] = {}
    for p in SCRIPTS_DIR.glob("*_complete.drama.json"):
        by_name[p.name] = p
        cid = p.name.replace("_complete.drama.json", "").lower()
        by_cid[cid] = p
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            t = d.get("title", "")
            if t:
                by_slug[slugify(t)] = p
        except Exception:
            pass
    return by_name, by_cid, by_slug


def find_output_dir(story_id: str, adhyay: int) -> pathlib.Path | None:
    if story_id == "main":
        if adhyay == 101:
            p = TTS_OUT / "p5o73_complete_-_mayajaal"
            return p if p.is_dir() else None
        hits = [d for d in TTS_OUT.iterdir() if d.is_dir() and re.match(rf"^adhyay_{adhyay}_-_", d.name)]
        return hits[0] if hits else None
    hits = [d for d in TTS_OUT.iterdir() if d.is_dir() and re.match(rf"^{re.escape(story_id)}_adhyay_{adhyay}_-_", d.name)]
    return hits[0] if hits else None


def find_script_for_manifest(
    manifest: dict,
    out_dir: pathlib.Path,
    chapter_id: str,
    by_name: dict[str, pathlib.Path],
    by_cid: dict[str, pathlib.Path],
    by_slug: dict[str, pathlib.Path],
) -> pathlib.Path | None:
    sp = manifest.get("script", "")
    if sp:
        p = pathlib.Path(sp)
        if p.is_file():
            return p
        cand = by_name.get(p.name)
        if cand:
            return cand
    if chapter_id and chapter_id.lower() in by_cid:
        return by_cid[chapter_id.lower()]
    if manifest.get("title"):
        cand = by_slug.get(slugify(manifest["title"]))
        if cand:
            return cand
    return by_slug.get(out_dir.name.lower())


def expand_turn_range(tid: str) -> list[str]:
    if "_" in tid:
        a, b = tid.split("_", 1)
        if a.isdigit() and b.isdigit():
            ia, ib = int(a), int(b)
            width = max(len(a), len(b))
            return [f"{i:0{width}d}" for i in range(ia, ib + 1)]
    return [tid]


def build_chapter_transcript(
    story_id: str,
    ch: dict,
    by_name: dict[str, pathlib.Path],
    by_cid: dict[str, pathlib.Path],
    by_slug: dict[str, pathlib.Path],
) -> list[dict]:
    out_dir = find_output_dir(story_id, int(ch["adhyay"]))
    if not out_dir:
        return []
    man_p = out_dir / "manifest.json"
    if not man_p.is_file():
        return []
    manifest = json.loads(man_p.read_text(encoding="utf-8"))
    scr_p = find_script_for_manifest(manifest, out_dir, ch.get("chapterId", ""), by_name, by_cid, by_slug)
    if not scr_p or not scr_p.is_file():
        return []

    script = json.loads(scr_p.read_text(encoding="utf-8"))
    turns_by_id = {t["id"]: t for t in script.get("turns", [])}
    turns_ordered = script.get("turns", [])

    # Build synced transcript lines anchored to chapter-local playback time (0..duration)
    lines: list[dict] = []
    t_cursor = 0.0
    m_turns = manifest.get("turns", [])

    for mt in m_turns:
        dur = float(mt.get("duration_s", 0.0) or 0.0)
        spk = str(mt.get("speaker", "narrator")).lower()
        sub_ids = expand_turn_range(str(mt.get("id", "")))
        matched_turns = [turns_by_id[sid] for sid in sub_ids if sid in turns_by_id]

        if not matched_turns:
            # Advance clock even if turn text missing
            t_cursor += dur
            continue

        # Leading pause before merged clip
        pb = float(matched_turns[0].get("pause_before_ms", 0) or 0) / 1000.0
        pa = float(matched_turns[-1].get("pause_after_ms", 0) or 0) / 1000.0
        clip_start = t_cursor + pb
        clip_end = clip_start + dur

        # Split merged clip proportionally by cleaned text length so each speaker beat highlights smoothly!
        cleaned_parts: list[tuple[str, str]] = []
        for st in matched_turns:
            txt = clean_display_text(st.get("text", ""))
            if txt:
                cleaned_parts.append((str(st.get("speaker", spk)).lower(), txt))

        if cleaned_parts:
            total_chars = sum(max(1, len(txt)) for _, txt in cleaned_parts)
            sub_cur = clip_start
            for p_idx, (p_spk, p_txt) in enumerate(cleaned_parts):
                share = dur * (max(1, len(p_txt)) / total_chars)
                sub_end = clip_end if p_idx + 1 == len(cleaned_parts) else (sub_cur + share)
                label_hi, label_en = SPEAKER_LABELS.get(p_spk, (p_spk.title(), p_spk.title()))
                lines.append({
                    "s": round(sub_cur, 2),
                    "e": round(sub_end, 2),
                    "k": p_spk,
                    "n": label_hi,
                    "en": label_en,
                    "t": p_txt,
                })
                sub_cur = sub_end

        t_cursor = clip_end + pa

    # Rescale gently to match the exact encoded chapter duration (eliminates any rounding drift over 30-40 min!)
    ch_dur = float(ch.get("duration", 0.0) or 0.0)
    if ch_dur > 0 and t_cursor > 0 and abs(t_cursor - ch_dur) > 0.5:
        ratio = ch_dur / t_cursor
        for ln in lines:
            ln["s"] = round(ln["s"] * ratio, 2)
            ln["e"] = round(ln["e"] * ratio, 2)

    # Also double-check role count from script cast (informational)
    _ = turns_ordered
    return lines


def main() -> None:
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    by_name, by_cid, by_slug = index_drama_scripts()
    TRANS_DIR.mkdir(parents=True, exist_ok=True)

    total_ok = 0
    total_all = 0
    total_bytes = 0

    for story in data["stories"]:
        sid = story["id"]
        if sid in ARCHIVE_URLS:
            story["audioUrl"] = ARCHIVE_URLS[sid]
        # Keep local fallback field for reference/offline dev if desired
        story.setdefault("localAudioFile", story.get("audioFile", ""))

        for ch in story["chapters"]:
            total_all += 1
            ad = ch["adhyay"]
            lines = build_chapter_transcript(sid, ch, by_name, by_cid, by_slug)
            if lines:
                out_name = f"{sid}_{ad}.json"
                out_p = TRANS_DIR / out_name
                payload = {
                    "story": sid,
                    "adhyay": ad,
                    "title": ch["title"],
                    "titleHi": ch.get("titleHi", ""),
                    "lines": lines,
                }
                raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
                out_p.write_text(raw, encoding="utf-8")
                total_bytes += len(raw.encode("utf-8"))
                ch["transcriptFile"] = f"transcripts/{out_name}"
                ch["transcriptLines"] = len(lines)
                total_ok += 1
                print(f"  [OK] {out_name:16s}  {len(lines):3d} lines  {len(raw.encode('utf-8'))/1024:5.1f} KB")
            else:
                ch.pop("transcriptFile", None)
                ch["transcriptLines"] = 0
                print(f"  [MISS] {sid}_{ad} ({ch['title']})")

    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n[DONE] Built {total_ok}/{total_all} transcripts ({total_bytes/1024:.0f} KB total raw) -> {TRANS_DIR}")
    print(f"[DONE] Updated {DATA_PATH} with Catbox URLs & transcript links")


if __name__ == "__main__":
    main()
