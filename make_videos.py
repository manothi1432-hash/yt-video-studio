import asyncio, os, sys, json, wave, math, shutil, subprocess
import requests, edge_tts, imageio_ffmpeg
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont

FFMPEG = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TOPIC = os.environ.get("TOPIC", "Why Yahoo Refused to Buy Google for One Million").strip()

FPS = 24
OUT_W, OUT_H = 720, 1280
CW, CH = int(OUT_W * 1.18), int(OUT_H * 1.18)
MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
VOICES = ["en-US-AndrewNeural", "en-US-GuyNeural", "en-US-ChristopherNeural", "en-US-BrianNeural"]

def get_font(size):
    for p in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

FONT_SUB = get_font(34)

def generate_scenes(topic):
    prompt = f"""Write a 11-sentence viral US English YouTube Shorts script (~55 sec) about: "{topic}".
Spell out ALL numbers in words (no digits). End last sentence with "Hit subscribe for more!".
Return ONLY a JSON array of objects: [{{"text": "...", "pose": "wave|walk|win|explain"}}]"""
    for m in MODELS:
        if not GEMINI_API_KEY:
            break
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={GEMINI_API_KEY}",
                json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=35,
            )
            if r.status_code == 200:
                raw = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                raw = raw.replace("```json", "").replace("```", "").strip()
                data = json.loads(raw)
                if isinstance(data, list) and len(data) >= 3:
                    return [(d["text"], d.get("pose", "explain")) for d in data]
        except Exception as e:
            print(f"{m} failed: {e}")

    return [
        (f"You will not believe the hidden story behind {topic}.", "wave"),
        ("Almost everyone thought this tiny idea would fail immediately.", "walk"),
        ("Top executives laughed and walked right out of the room.", "explain"),
        ("Within a few years, that small startup exploded into billions.", "win"),
        ("Hit subscribe for more!", "win"),
    ]

async def _save_tts(text, out_mp3):
    for v in VOICES:
        try:
            await edge_tts.Communicate(text, v).save(out_mp3)
            if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 500:
                return
        except Exception:
            pass
    gTTS(text=text, lang="en", tld="us").save(out_mp3)

async def main():
    scenes = generate_scenes(TOPIC)
    work = "stick_work"
    frames_dir = os.path.join(work, "frames")
    if os.path.exists(work):
        shutil.rmtree(work)
    os.makedirs(frames_dir, exist_ok=True)

    wav_files, durations = [], []
    for i, (text, _) in enumerate(scenes):
        mp3 = os.path.join(work, f"a_{i}.mp3")
        wav = os.path.join(work, f"a_{i}.wav")
        await _save_tts(text, mp3)
        subprocess.run([
            FFMPEG, "-y", "-i", mp3, "-filter:a", "atempo=1.10",
            "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", wav
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        with wave.open(wav, "rb") as w:
            durations.append(w.getnframes() / float(w.getframerate()))
        wav_files.append(os.path.abspath(wav))

    concat_txt = os.path.join(work, "concat.txt")
    with open(concat_txt, "w") as f:
        for wf in wav_files:
            f.write(f"file '{wf}'\n")
    full_wav = os.path.join(work, "full.wav")
    subprocess.run([
        FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", full_wav
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    f_idx = 0
    for s_idx, ((text, pose), dur) in enumerate(zip(scenes, durations)):
        n_frames = max(1, int(round(dur * FPS)))
        cam_mode = s_idx % 3
        for f in range(n_frames):
            p = f / max(1, n_frames - 1)
            t = f_idx / FPS
            canvas = Image.new("RGB", (CW, CH), (244, 246, 250))
            d = ImageDraw.Draw(canvas)

            gy = int(CH * 0.72)
            d.line([(60, gy), (CW - 60, gy)], fill=(50, 55, 65), width=7)

            cx, cy = CW // 2, int(CH * 0.56)
            bob = int(math.sin(t * 6) * 10)
            ink = (20, 22, 28)

            d.ellipse([cx - 58, cy - 190 + bob, cx + 58, cy - 74 + bob], outline=ink, width=9, fill=(255, 255, 255))
            d.ellipse([cx - 24, cy - 148 + bob, cx - 12, cy - 136 + bob], fill=ink)
            d.ellipse([cx + 12, cy - 148 + bob, cx + 24, cy - 136 + bob], fill=ink)
            d.line([(cx, cy - 74 + bob), (cx, cy + 95 + bob)], fill=ink, width=9)

            if pose == "wave":
                ay = cy - 90 + int(math.sin(t * 10) * 40)
                d.line([(cx, cy - 30 + bob), (cx - 100, cy + 30 + bob)], fill=ink, width=9)
                d.line([(cx, cy - 30 + bob), (cx + 110, ay)], fill=ink, width=9)
            elif pose == "win":
                d.line([(cx, cy - 30 + bob), (cx - 105, cy - 115 + bob)], fill=ink, width=9)
                d.line([(cx, cy - 30 + bob), (cx + 105, cy - 115 + bob)], fill=ink, width=9)
            else:
                d.line([(cx, cy - 30 + bob), (cx - 85, cy + 55 + bob)], fill=ink, width=9)
                d.line([(cx, cy - 30 + bob), (cx + 85, cy + 55 + bob)], fill=ink, width=9)

            walk = int(math.sin(t * 8) * 30) if pose == "walk" else 0
            d.line([(cx, cy + 95 + bob), (cx - 60 + walk, gy)], fill=ink, width=9)
            d.line([(cx, cy + 95 + bob), (cx + 60 - walk, gy)], fill=ink, width=9)

            e = 0.5 - 0.5 * math.cos(math.pi * p)
            if cam_mode == 0:
                sc = 1.0 - 0.12 * e
                vw, vh = int(OUT_W * sc * 1.12), int(OUT_H * sc * 1.12)
                x0, y0 = (CW - vw) // 2, (CH - vh) // 2
            elif cam_mode == 1:
                vw, vh = OUT_W, OUT_H
                x0, y0 = int((CW - vw) * (0.2 + 0.6 * e)), (CH - vh) // 2
            else:
                sc = 0.88 + 0.12 * e
                vw, vh = int(OUT_W * sc * 1.12), int(OUT_H * sc * 1.12)
                x0, y0 = (CW - vw) // 2, (CH - vh) // 2

            out = canvas.crop((x0, y0, x0 + vw, y0 + vh)).resize((OUT_W, OUT_H), Image.BILINEAR)
            od = ImageDraw.Draw(out)

            words = text.split()
            lines = [" ".join(words[i:i + 5]) for i in range(0, len(words), 5)]
            sy = int(OUT_H * 0.78)
            od.rounded_rectangle([44, sy, OUT_W - 44, sy + 180], radius=16, fill=(22, 24, 32), outline=(90, 95, 115), width=3)
            for li, line in enumerate(lines[:3]):
                tw = od.textbbox((0, 0), line, font=FONT_SUB)[2]
                od.text(((OUT_W - tw) // 2, sy + 24 + li * 48), line, fill=(255, 255, 255), font=FONT_SUB)

            out.save(os.path.join(frames_dir, f"f_{f_idx:05d}.png"), compress_level=1)
            f_idx += 1

    out_mp4 = "stickman_final.mp4"
    subprocess.run([
        FFMPEG, "-y", "-framerate", str(FPS),
        "-i", os.path.join(frames_dir, "f_%05d.png"),
        "-i", full_wav,
        "-c:v", "libx264", "-preset", "slow", "-crf", "30", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", "-shortest", out_mp4
    ], check=True)
    print(f"DONE: {out_mp4} ({os.path.getsize(out_mp4)/(1024*1024):.2f} MB)")

asyncio.run(main())
EOF
