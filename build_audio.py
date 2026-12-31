#!/usr/bin/env python3
"""
Combine all available Main Story (Adhyay 101-130+) and Side Story 1 (Adhyay 1-5+)
audio drama masters into TWO ultra-compact, voice-optimized Opus (.ogg) files
for the Astro GitHub Pages audio player, plus generate `src/data/stories.json`
with exact chapter timestamps.

Voice optimization (best size-to-clarity ratio for speech):
  - Codec: libopus (Ogg container, .ogg for universal audio/ogg MIME support)
  - Bitrate: 20 kbps VBR mono, -application voip, -compression_level 10, 40ms frames
  - Result: ~8.6 MB/hour (~86 MB for 10 full hours of main story, <100 MB GitHub limit!)
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import tempfile
import tomllib

ROOT = pathlib.Path(r"c:\Users\ukd\Documents\clannew1")
TTS_OUT = ROOT / "tts_engine" / "outputs"
PLAYER_DIR = ROOT / "audio_player"
PUBLIC_AUDIO = PLAYER_DIR / "public" / "audio"
DATA_OUT = PLAYER_DIR / "src" / "data" / "stories.json"
CHAPTER_GAP_S = 1.2
OPUS_BITRATE = "20k"


def ffprobe_duration(path: pathlib.Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(r.stdout.strip())


def load_hindi_titles() -> dict[str, tuple[str, str]]:
    """Map adhyay key (e.g. '108', 'ss1:1') -> (chapter_id, hindi_title)."""
    titles: dict[str, tuple[str, str]] = {}
    state_p = ROOT / "clanstudio_state.json"
    if state_p.is_file():
        st = json.loads(state_p.read_text(encoding="utf-8"))
        for cid, cs in st.get("chapters", {}).items():
            sk = cs.get("story_key", "main")
            ad = str(cs.get("adhyay", "")).strip()
            ti = str(cs.get("title", "")).strip()
            if ad and ti:
                key = ad if sk == "main" else f"{sk}:{ad}"
                titles[key] = (cid, ti)

    # Also read `.story` headers directly for any chapter not in state
    for sp in (ROOT / "story").rglob("*.story"):
        txt = sp.read_text(encoding="utf-8", errors="ignore")
        sk = "main"
        ad = ""
        ti = ""
        cid = sp.stem
        for line in txt.splitlines()[:15]:
            s = line.strip()
            if s.startswith("@STORY "):
                sk = s.split(None, 1)[1].strip().lower()
            elif s.startswith("@ADHYAY "):
                ad = s.split(None, 1)[1].strip()
            elif s.startswith("@TITLE "):
                ti = s.split(None, 1)[1].strip()
            elif s.startswith("@ID "):
                cid = s.split(None, 1)[1].strip()
        if ad and ti:
            key = ad if sk == "main" else f"{sk}:{ad}"
            titles.setdefault(key, (cid, ti))

    # Fallback titles for pre-.story chapters (101..107) from chapters/*.md heading
    for mp in (ROOT / "chapters").glob("*.md"):
        txt = mp.read_text(encoding="utf-8", errors="ignore")
        for line in txt.splitlines()[:5]:
            m = re.match(r"^#\s*अध्याय\s+(\d+)\s*:\s*(.+?)\s*$", line.strip())
            if m:
                ad, ti = m.group(1), m.group(2)
                titles.setdefault(ad, (mp.stem, ti))
                break
    return titles


def collect_main_chapters() -> list[tuple[int, str, pathlib.Path]]:
    items: list[tuple[int, str, pathlib.Path]] = []
    # Adhyay 101
    p101 = TTS_OUT / "p5o73_complete_-_mayajaal" / "101.m4a"
    if p101.is_file():
        items.append((101, "Mayajaal", p101))

    for d in sorted(TTS_OUT.iterdir()):
        if not d.is_dir():
            continue
        m = re.match(r"^adhyay_(\d+)_-_(.+)$", d.name)
        if not m:
            continue
        num = int(m.group(1))
        m4as = list(d.glob("*_master.m4a"))
        if not m4as:
            continue
        roman = m.group(2).replace("_", " ").strip().title()
        man = d / "manifest.json"
        if man.is_file():
            try:
                mt = json.loads(man.read_text(encoding="utf-8")).get("title", "")
                if " - " in mt:
                    roman = mt.split(" - ", 1)[1].strip()
            except Exception:
                pass
        items.append((num, roman, m4as[0]))
    items.sort(key=lambda x: x[0])
    return items


def collect_side_chapters() -> list[tuple[int, str, pathlib.Path]]:
    items: list[tuple[int, str, pathlib.Path]] = []
    for d in sorted(TTS_OUT.iterdir()):
        if not d.is_dir():
            continue
        m = re.match(r"^ss1_adhyay_(\d+)_-_(.+)$", d.name)
        if not m:
            continue
        num = int(m.group(1))
        m4as = list(d.glob("*_master.m4a"))
        if not m4as:
            continue
        roman = m.group(2).replace("_", " ").strip().title()
        man = d / "manifest.json"
        if man.is_file():
            try:
                mt = json.loads(man.read_text(encoding="utf-8")).get("title", "")
                if " - " in mt:
                    roman = mt.split(" - ", 1)[1].strip()
            except Exception:
                pass
        items.append((num, roman, m4as[0]))
    items.sort(key=lambda x: x[0])
    return items


def encode_combined_opus(
    story_id: str,
    title: str,
    subtitle: str,
    chapters_raw: list[tuple[int, str, pathlib.Path]],
    hindi_map: dict[str, tuple[str, str]],
    out_ogg: pathlib.Path,
) -> dict:
    PUBLIC_AUDIO.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        # Generate a single clean 1.2s mono silence WAV (48 kHz)
        gap_wav = tmp / "gap.wav"
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=mono",
                "-t", str(CHAPTER_GAP_S),
                "-c:a", "pcm_s16le",
                str(gap_wav),
            ],
            check=True,
        )

        # Decode each chapter master to uniform 48kHz mono WAV (sample-accurate concat & exact seek offsets)
        concat_lines: list[str] = []
        chapters_meta: list[dict] = []
        cursor = 0.0

        print(f"\n=== [{story_id}] Preparing {len(chapters_raw)} chapters ===")
        for idx, (num, roman, src_path) in enumerate(chapters_raw):
            ch_wav = tmp / f"ch_{idx:03d}.wav"
            subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(src_path),
                    "-ac", "1", "-ar", "48000",
                    "-c:a", "pcm_s16le",
                    str(ch_wav),
                ],
                check=True,
            )
            dur = ffprobe_duration(ch_wav)
            key = str(num) if story_id == "main" else f"{story_id}:{num}"
            cid, hi_title = hindi_map.get(key, (f"ch{num}", ""))

            # Compute start/end timestamps
            chapters_meta.append({
                "index": idx + 1,
                "adhyay": num,
                "chapterId": cid,
                "title": roman,
                "titleHi": hi_title,
                "start": round(cursor, 2),
                "duration": round(dur, 2),
                "end": round(cursor + dur, 2),
            })
            print(f"  [{idx+1:2d}/{len(chapters_raw)}] Adhyay {num:3d}  {roman[:38]:38s}  start={cursor/60:6.2f}m  dur={dur/60:5.2f}m")

            concat_lines.append(f"file '{ch_wav.as_posix()}'")
            cursor += dur
            if idx + 1 < len(chapters_raw):
                concat_lines.append(f"file '{gap_wav.as_posix()}'")
                cursor += CHAPTER_GAP_S

        list_file = tmp / "concat.txt"
        list_file.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

        # Write FFMETADATA chapter markers into the Ogg container too
        meta_lines = [";FFMETADATA1", f"title={title}", "artist=Maryada Ki Darar"]
        for ch in chapters_meta:
            s_ms = int(round(ch["start"] * 1000))
            e_ms = int(round(ch["end"] * 1000))
            label = f"Adhyay {ch['adhyay']} - {ch['title']}"
            if ch["titleHi"]:
                label += f" ({ch['titleHi']})"
            meta_lines.extend([
                "[CHAPTER]",
                "TIMEBASE=1/1000",
                f"START={s_ms}",
                f"END={e_ms}",
                f"title={label}",
            ])
        meta_file = tmp / "chapters.ffmeta"
        meta_file.write_text("\n".join(meta_lines) + "\n", encoding="utf-8")

        print(f"  Encoding giant Opus file -> {out_ogg} ({OPUS_BITRATE} VBR mono, voip, 40ms frames)...")
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "warning", "-stats", "-y",
                "-f", "concat", "-safe", "0", "-i", str(list_file),
                "-i", str(meta_file),
                "-map_metadata", "1",
                "-map", "0:a:0",
                "-ac", "1", "-ar", "48000",
                "-c:a", "libopus",
                "-b:a", OPUS_BITRATE,
                "-vbr", "on",
                "-compression_level", "10",
                "-frame_duration", "40",
                "-application", "voip",
                str(out_ogg),
            ],
            check=True,
        )

    final_dur = ffprobe_duration(out_ogg)
    size_bytes = out_ogg.stat().st_size
    size_mb = size_bytes / (1024 * 1024)
    print(f"  [OK] {out_ogg.name}: {size_mb:.2f} MB | {final_dur/3600:.2f} hrs ({final_dur:.1f}s) | {len(chapters_meta)} chapters")
    return {
        "id": story_id,
        "title": title,
        "subtitle": subtitle,
        "audioFile": f"audio/{out_ogg.name}",
        "codec": f"Opus {OPUS_BITRATE} VBR Mono (Ogg)",
        "sizeBytes": size_bytes,
        "sizeMB": round(size_mb, 2),
        "totalDuration": round(final_dur, 2),
        "chapterCount": len(chapters_meta),
        "firstAdhyay": chapters_meta[0]["adhyay"] if chapters_meta else 0,
        "lastAdhyay": chapters_meta[-1]["adhyay"] if chapters_meta else 0,
        "chapters": chapters_meta,
    }


def main() -> None:
    hindi_map = load_hindi_titles()
    main_chs = collect_main_chapters()
    side_chs = collect_side_chapters()

    stories = [
        encode_combined_opus(
            "main",
            "Maryada Ki Dararein",
            "मर्यादा की दरारें — मुख्य कथा",
            main_chs,
            hindi_map,
            PUBLIC_AUDIO / "main_story.ogg",
        ),
        encode_combined_opus(
            "ss1",
            "Beerkheda Ki Reet",
            "बीरखेड़ा की रीत : एक खामोश नाता",
            side_chs,
            hindi_map,
            PUBLIC_AUDIO / "side_story_1.ogg",
        ),
    ]

    DATA_OUT.parent.mkdir(parents=True, exist_ok=True)
    DATA_OUT.write_text(json.dumps({"stories": stories}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n[DONE] Wrote chapter manifest -> {DATA_OUT}")


if __name__ == "__main__":
    main()
