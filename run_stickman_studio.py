import os
import re
import sys
import wave
import glob
import shutil
import zipfile
import asyncio
import subprocess
from pathlib import Path
import requests
import edge_tts
import imageio_ffmpeg
from gtts import gTTS

ZIP_PATH = Path("Stickman-Studio-main.zip")
EXTRACT_DIR = Path("studio_app")
if EXTRACT_DIR.exists():
    shutil.rmtree(EXTRACT_DIR)
with zipfile.ZipFile(ZIP_PATH, "r") as zf:
    zf.extractall(EXTRACT_DIR)

STUDIO_ROOT = next(EXTRACT_DIR.rglob("main.py")).parent.resolve()

# Fix Python 3.11+ 'flush of closed file' bug unconditionally in encoder.py
enc_file = STUDIO_ROOT / "src" / "video" / "encoder.py"
if enc_file.exists():
    enc_txt = enc_file.read_text(encoding="utf-8")
    enc_txt = enc_txt.replace(
        "_, stderr = process.communicate(timeout=120)",
        "process.stdin = None; _, stderr = process.communicate(timeout=120)",
    )
    enc_file.write_text(enc_txt, encoding="utf-8")

sys.path.insert(0, str(STUDIO_ROOT / "src"))

from video.pipeline import VideoPipeline  # noqa: E402

FFMPEG = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TOPIC = os.environ.get("TOPIC", "Why Yahoo Refused to Buy Google for One Million").strip()
MODE = os.environ.get("MODE", "short").strip().lower()
IS_LONG = (MODE == "long")

MODELS = [
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
]
VOICES = [
    "en-US-AndrewNeural",
    "en-US-GuyNeural",
    "en-US-ChristopherNeural",
    "en-US-BrianNeural",
]


class GeminiLLM:
    def check_ollama_running(self) -> bool:
        return bool(GEMINI_API_KEY)

    def generate(self, prompt: str, **kwargs) -> str:
        for model in MODELS:
            if not GEMINI_API_KEY:
                break
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
                r = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=40)
                if r.status_code == 200:
                    return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            except Exception as e:
                print(f"Gemini {model} failed: {e}")
        return ""


class EdgeTTSManager:
    def __init__(self):
        self.clips = []

    def estimate_duration(self, text: str, speed: float = 1.0) -> float:
        words = max(1, len(text.split()))
        return (words / 2.6) / max(0.5, speed)

    def get_audio_duration(self, path: str) -> float:
        if not path or not os.path.exists(path):
            return 2.0
        with wave.open(path, "rb") as w:
            return w.getnframes() / float(w.getframerate())

    async def _edge_save(self, text: str, voice: str, out_mp3: str):
        await edge_tts.Communicate(text, voice).save(out_mp3)

    def synthesize(self, text: str, voice_id: str = "", speed: float = 1.0, pitch: float = 0.0, output_path: str = "out.wav") -> str:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        raw_mp3 = output_path + ".raw.mp3"
        ok = False
        for v in VOICES:
            try:
                asyncio.run(self._edge_save(text, v, raw_mp3))
                if os.path.exists(raw_mp3) and os.path.getsize(raw_mp3) > 500:
                    ok = True
                    break
            except Exception:
                pass
        if not ok:
            gTTS(text=text, lang="en", tld="us").save(raw_mp3)

        subprocess.run(
            [FFMPEG, "-y", "-i", raw_mp3, "-filter:a", "atempo=1.10", "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", output_path],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
        self.clips.append(os.path.abspath(output_path))
        return output_path


def build_script(llm: GeminiLLM) -> str:
    if IS_LONG:
        p = f'Write a gripping 22-sentence US English documentary script (spell out ALL numbers in words, zero digits, plain text only) about: "{TOPIC}"'
    else:
        p = f'Write a high-retention 11-sentence US English YouTube Shorts script (around 55 seconds, spell out ALL numbers in words, zero digits, start sentence 1 with a 3-second shock hook, plain text only) about: "{TOPIC}"'
    txt = llm.generate(p).strip().strip('"')
    if not txt:
        txt = f"You will not believe the hidden story behind {TOPIC}. Most people never realize how close history came to changing forever. One small decision turned into a billion dollar mistake. Hit subscribe for more!"
    if re.search(r"[0-9$%]", txt):
        fixed = llm.generate(f"Rewrite spelling out all numbers and symbols in words only:\n{txt}").strip().strip('"')
        if fixed:
            txt = fixed
    if "subscribe" not in txt.lower():
        txt = txt.rstrip() + " Hit subscribe for more!"
    return txt


def build_guaranteed_voice(tts: EdgeTTSManager) -> str | None:
    # 1. Prefer Stickman-Studio's own voice_concat.wav if created
    found = glob.glob("studio_tmp/**/voice_concat.wav", recursive=True)
    if found and os.path.getsize(found[0]) > 2000:
        return os.path.abspath(found[0])
    # 2. Fallback: concatenate all synthesized TTS clips directly
    valid = [c for c in tts.clips if os.path.exists(c) and os.path.getsize(c) > 1000]
    if not valid:
        return None
    gap_wav = os.path.abspath("studio_tmp/gap_120ms.wav")
    subprocess.run(
        [FFMPEG, "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "0.12", "-c:a", "pcm_s16le", gap_wav],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )
    list_txt = os.path.abspath("studio_tmp/tts_concat.txt")
    with open(list_txt, "w") as f:
        for c in valid:
            f.write(f"file '{c}'\nfile '{gap_wav}'\n")
    master_wav = os.path.abspath("studio_tmp/master_voice.wav")
    subprocess.run(
        [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", list_txt, "-c", "copy", master_wav],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )
    return master_wav


def main():
    llm = GeminiLLM()
    tts = EdgeTTSManager()
    script_text = build_script(llm)
    print("SCRIPT:", script_text)

    pipeline = VideoPipeline(
        llm_manager=llm,
        tts_manager=tts,
        ffmpeg_path=FFMPEG,
        output_dir="studio_out",
        temp_dir="studio_tmp",
    )
    params = {
        "topic": TOPIC,
        "script": script_text,
        "script_mode": "use_as_is",
        "duration": 180 if IS_LONG else 55,
        "style": "s14_chameleon_adaptive",
        "format": "16:9" if IS_LONG else "9:16",
        "resolution": "720",
        "fps": 24,
        "use_hardware_encoding": False,
        "caption_style": "none" if IS_LONG else "bold_social",
        "voice_volume": 1.25,
        "music_volume": 0.15,
        "sfx_volume": 0.40,
    }
    raw_mp4 = pipeline.generate_video(
        params,
        progress_callback=lambda s, p: print(f"[{p}%] {s}"),
        log_callback=lambda m: print(m),
    )
    if not raw_mp4 or not os.path.exists(raw_mp4):
        raise RuntimeError("Stickman Studio failed to produce video")

    voice_wav = build_guaranteed_voice(tts)
    out_mp4 = "final_stickman_studio.mp4"
    if voice_wav and os.path.exists(voice_wav):
        print("Attaching guaranteed voiceover:", voice_wav)
        subprocess.run([
            FFMPEG, "-y", "-i", raw_mp4, "-i", voice_wav,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", "-shortest", out_mp4,
        ], check=True)
    else:
        subprocess.run([
            FFMPEG, "-y", "-i", raw_mp4,
            "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out_mp4,
        ], check=True)
    print(f"DONE: {out_mp4} ({os.path.getsize(out_mp4)/(1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
        
