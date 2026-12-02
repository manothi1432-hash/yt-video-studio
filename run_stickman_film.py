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
TOPIC = os.environ.get("TOPIC", "The Stranger Who Walked In From the Rain").strip()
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


def make_voiceover(text, out_wav):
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
        [FFMPEG, "-y", "-i", raw_mp3, "-filter:a", "atempo=1.10", "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", out_wav],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )
    with wave.open(out_wav, "rb") as w:
        return w.getnframes() / float(w.getframerate())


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

    # Create new film folder using kit's engine & templates
    shutil.copytree(kit_root / "engine", film_dir)
    shutil.copy2(kit_root / "templates" / "audio_mix.py", film_dir / "audio_mix.py")
    shutil.copy2(kit_root / "templates" / "film_2d.js", film_dir / "film.js")

    # Generate narration script matching the topic
    n_sent = "18" if IS_LONG else "7"
    s_prompt = f'Write a gripping {n_sent}-sentence US English story narration (spell out all numbers in words, zero digits, plain text only, end with "Hit subscribe for more!") about: "{TOPIC}"'
    script = ask_gemini(s_prompt).strip().strip('"')
    if not script:
        script = f"On a rainy night, nobody expected who would walk through that door. Every footstep echoed across the quiet room as the truth finally came out. Hit subscribe for more!"
    if re.search(r"[0-9$%]", script):
        fixed = ask_gemini(f"Rewrite spelling out all numbers in words only:\n{script}").strip().strip('"')
        if fixed:
            script = fixed
    print("SCRIPT:", script)

    vo_wav = str(film_dir / "vo.wav")
    dur = make_voiceover(script, vo_wav)
    print(f"Voiceover duration: {dur:.2f}s")

    # Enable voiceover + Foley SFX in audio_mix.py
    mix_txt = (film_dir / "audio_mix.py").read_text(encoding="utf-8")
    mix_txt = mix_txt.replace("SFX, MUSIC, VOICE = True, False, None", 'SFX, MUSIC, VOICE = True, True, "vo.wav"')
    (film_dir / "audio_mix.py").write_text(mix_txt, encoding="utf-8")

    # Render using stickman.zip's build.py
    build_py = kit_root / "scripts" / "build.py"
    raw_out = film_dir / "raw_film.mp4"
    subprocess.run(
        [sys.executable, str(build_py), str(film_dir), "--out", str(raw_out), "--crf", "29"],
        check=True,
    )

    out_mp4 = "final_stickman_film.mp4"
    if IS_LONG:
        subprocess.run([
            FFMPEG, "-y", "-i", str(raw_out),
            "-vf", "scale=1280:720",
            "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out_mp4,
        ], check=True)
    else:
        # Center-crop 16:9 film cleanly into 720x1280 vertical Short
        subprocess.run([
            FFMPEG, "-y", "-i", str(raw_out),
            "-vf", "crop=ih*9/16:ih,scale=720:1280",
            "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out_mp4,
        ], check=True)

    print(f"DONE: {out_mp4} ({os.path.getsize(out_mp4)/(1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
