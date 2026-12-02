import os
import re
import sys
import json
import wave
import shutil
import zipfile
import asyncio
import subprocess
from pathlib import Path
import requests
import edge_tts
import imageio_ffmpeg
from gtts import gTTS

FFMPEG = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TOPIC = os.environ.get("TOPIC", "The Stranger Who Left a Million Dollar Note at a Rainy Cafe").strip()
MODE = os.environ.get("MODE", "short").strip().lower()
IS_LONG = (MODE == "long")

MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
VOICES = ["en-US-AndrewNeural", "en-US-GuyNeural", "en-US-ChristopherNeural", "en-US-BrianNeural"]


def ask_gemini(prompt):
    for m in MODELS:
        if not GEMINI_API_KEY:
            break
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={GEMINI_API_KEY}",
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=40,
            )
            if r.status_code == 200:
                return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception as e:
            print(f"{m} failed: {e}")
    return ""


async def _edge_save(text, voice, out_mp3):
    await edge_tts.Communicate(text, voice).save(out_mp3)


def make_tts(text, out_wav):
    raw_mp3 = out_wav.replace(".wav", "_raw.mp3")
    ok = False
    for v in VOICES:
        try:
            asyncio.run(_edge_save(text, v, raw_mp3))
            if os.path.exists(raw_mp3) and os.path.getsize(raw_mp3) > 500:
                ok = True
                break
        except Exception:
            pass
    if not ok:
        gTTS(text=text, lang="en", tld="us").save(raw_mp3)

    subprocess.run(
        [FFMPEG, "-y", "-i", raw_mp3, "-filter:a", "atempo=1.12", "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", out_wav],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )
    with wave.open(out_wav, "rb") as w:
        return w.getnframes() / float(w.getframerate())


def fmt_ass(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass(sentences_with_dur, ass_path: Path):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,52,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,40,40,210,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    t_cur = 0.0
    for text, dur in sentences_with_dur:
        words = text.strip().split()
        if not words:
            t_cur += dur
            continue
        w_step = dur / len(words)
        for i in range(0, len(words), 3):
            chunk = words[i:i + 3]
            for j in range(len(chunk)):
                w_idx = i + j
                st = fmt_ass(t_cur + w_idx * w_step)
                en = fmt_ass(t_cur + (w_idx + 1) * w_step)
                parts = []
                for k, cw in enumerate(chunk):
                    safe = cw.replace("{", "").replace("}", "")
                    if k == j:
                        parts.append(r"{\c&H0015CCFA&}" + safe + r"{\c&H00FFFFFF&}")
                    else:
                        parts.append(safe)
                lines.append(f"Dialogue: 0,{st},{en},Default,,0,0,0,,{' '.join(parts)}")
        t_cur += dur
    ass_path.write_text("\n".join(lines), encoding="utf-8")


def main():
    extract_dir = Path("stickman_kit")
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    with zipfile.ZipFile("stickman.zip", "r") as zf:
        zf.extractall(extract_dir)

    kit_root = next(extract_dir.rglob("SKILL.md")).parent.resolve()
    film_dir = Path("film_project").resolve()
    if film_dir.exists():
        shutil.rmtree(film_dir)

    shutil.copytree(kit_root / "engine", film_dir)
    shutil.copy2(kit_root / "templates" / "audio_mix.py", film_dir / "audio_mix.py")
    shutil.copy2(kit_root / "templates" / "film_2d.js", film_dir / "film.js")

    n_sent = "20" if IS_LONG else "11"
    dur_hint = "3 minutes" if IS_LONG else "55-58 seconds (around 145 words)"
    s_prompt = f'Write a gripping {n_sent}-sentence US English story narration ({dur_hint}, start sentence 1 with a 3-second shock hook, spell out ALL numbers in words with zero digits 0-9, plain text only, end with "Hit subscribe for more!") about: "{TOPIC}"'
    script = ask_gemini(s_prompt).strip().strip('"')
    if not script:
        script = (
            f"On a rainy night, a quiet stranger walked into a small cafe and changed everything. "
            f"Nobody at the counter knew what was hidden inside his wet coat pocket. "
            f"Every footstep echoed across the wooden floor as the rain hammered the glass. "
            f"He sat down slowly, ordered a single cup of black coffee, and waited. "
            f"Minutes later, he slid a folded envelope across the table without saying a word. "
            f"When the owner opened it, his hands began shaking immediately. "
            f"Inside was a handwritten note and a fortune worth one million dollars. "
            f"Years earlier, that same cafe owner had helped him survive his darkest night. "
            f"He had never forgotten the kindness shown to him when he had nothing left. "
            f"Before anyone could look up, the stranger vanished back into the storm. "
            f"Hit subscribe for more!"
        )
    if re.search(r"[0-9$%]", script):
        fixed = ask_gemini(f"Rewrite spelling out all numbers in words only:\n{script}").strip().strip('"')
        if fixed:
            script = fixed
    if "subscribe" not in script.lower():
        script = script.rstrip() + " Hit subscribe for more!"
    print("SCRIPT:", script)

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", script) if s.strip()]
    wavs, sent_durs = [], []
    for i, s in enumerate(sentences):
        w_path = str(film_dir / f"vo_{i:02d}.wav")
        d = make_tts(s, w_path)
        wavs.append(os.path.abspath(w_path))
        sent_durs.append((s, d))

    concat_txt = film_dir / "vo_concat.txt"
    concat_txt.write_text("\n".join(f"file '{w}'" for w in wavs), encoding="utf-8")
    full_vo = str(film_dir / "full_vo.wav")
    subprocess.run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", full_vo], check=True)
    total_dur = sum(d for _, d in sent_durs)
    print(f"Total voiceover duration: {total_dur:.2f}s")

    # Render base 12s animated film with SFX
    build_py = kit_root / "scripts" / "build.py"
    raw_out = film_dir / "raw_film.mp4"
    subprocess.run(
        [sys.executable, str(build_py), str(film_dir), "--out", str(raw_out), "--crf", "28"],
        check=True,
    )

    out_mp4 = "final_stickman_film.mp4"
    if IS_LONG:
        subprocess.run([
            FFMPEG, "-y",
            "-stream_loop", "-1", "-i", str(raw_out),
            "-i", full_vo,
            "-filter_complex", "[0:a]volume=0.35[sfx];[1:a]volume=1.25[vo];[sfx][vo]amix=inputs=2:duration=longest[a]",
            "-map", "0:v:0", "-map", "[a]",
            "-vf", "scale=1280:720",
            "-t", f"{total_dur:.2f}",
            "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out_mp4,
        ], check=True)
    else:
        ass_path = Path("film_captions.ass").resolve()
        build_ass(sent_durs, ass_path)
        subprocess.run([
            FFMPEG, "-y",
            "-stream_loop", "-1", "-i", str(raw_out),
            "-i", full_vo,
            "-filter_complex", "[0:a]volume=0.35[sfx];[1:a]volume=1.25[vo];[sfx][vo]amix=inputs=2:duration=longest[a]",
            "-map", "0:v:0", "-map", "[a]",
            "-vf", "crop=ih*9/16:ih,scale=720:1280,ass=film_captions.ass",
            "-t", f"{total_dur:.2f}",
            "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out_mp4,
        ], check=True)

    print(f"DONE: {out_mp4} ({os.path.getsize(out_mp4)/(1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
            
