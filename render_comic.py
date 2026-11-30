import os
import sys
import json
import math
import glob
import shutil
import asyncio
import subprocess
import requests
from PIL import Image, ImageDraw, ImageFont
import edge_tts
from gtts import gTTS

# ---------------- CONFIG ----------------
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TOPIC = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("TOPIC", "What If Humans Never Discovered Fire")).strip()
MODE = (sys.argv[2] if len(sys.argv) > 2 else os.environ.get("MODE", "short")).strip().lower()

FPS = 24
OUT_W, OUT_H = (720, 1280) if MODE == "short" else (1280, 720)
CANVAS_W, CANVAS_H = int(OUT_W * 1.2), int(OUT_H * 1.2)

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


def load_font(size):
    for path in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


FONT_KW = load_font(38 if MODE == "short" else 42)
FONT_SUB = load_font(34 if MODE == "short" else 36)


# ---------------- 1. GEMINI SCRIPT ----------------
def generate_script(topic, mode):
    count = "7" if mode == "short" else "22"
    duration_note = "35-40 seconds total" if mode == "short" else "3-4 minutes total"
    prompt = f"""Write a viral English 2D comic explainer script about: "{topic}"
Target audience: USA. Length: exactly {count} punchy sentences ({duration_note}).
Rules:
1. Sentence 1 MUST be a 3-second shock hook starting with "Imagine..." or a mind-blowing question/fact.
2. Write ALL numbers as spoken words (e.g., "ten thousand" not "10,000").
3. Last sentence MUST end with: "Hit subscribe for more!"
4. For each sentence assign:
   - "scene": one of ["fire_ancient", "money_city", "space_science", "tech_brain", "danger_shock"]
   - "mood": one of ["shocked", "explaining", "thinking", "excited", "warning"]
   - "keyword": 1 to 3 uppercase comic punch words (e.g., "NO FIRE!", "TEN THOUSAND YEARS", "GAME CHANGER")

Return ONLY a valid JSON array of objects with keys: "text", "scene", "mood", "keyword". No markdown fences."""

    for model in MODELS:
        if not GEMINI_API_KEY:
            break
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
            r = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=35,
            )
            if r.status_code == 200:
                raw = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                raw = raw.replace("```json", "").replace("```", "").strip()
                data = json.loads(raw)
                if isinstance(data, list) and len(data) >= 3:
                    print(f"Script generated via {model}: {len(data)} scenes")
                    return data
        except Exception as e:
            print(f"Model {model} failed: {e}")

    # Fallback script
    return [
        {"text": f"Imagine waking up in a world shaped by {topic}.", "scene": "danger_shock", "mood": "shocked", "keyword": "IMAGINE THIS!"},
        {"text": "Most people have no idea how close history came to changing forever.", "scene": "tech_brain", "mood": "thinking", "keyword": "HIDDEN TRUTH"},
        {"text": "One tiny discovery turned survival into modern civilization.", "scene": "fire_ancient", "mood": "explaining", "keyword": "ONE SPARK"},
        {"text": "Without it, cities, technology, and daily life would look completely alien.", "scene": "money_city", "mood": "warning", "keyword": "NO CITIES"},
        {"text": "Even our brains evolved faster because of this single breakthrough.", "scene": "space_science", "mood": "excited", "keyword": "EVOLUTION"},
        {"text": "What seems ordinary today was once the ultimate superpower.", "scene": "tech_brain", "mood": "explaining", "keyword": "SUPERPOWER"},
        {"text": "Hit subscribe for more!", "scene": "fire_ancient", "mood": "excited", "keyword": "SUBSCRIBE!"},
    ]


# ---------------- 2. TTS + AUDIO DURATION ----------------
async def _edge_tts_save(text, voice, out_mp3):
    comm = edge_tts.Communicate(text, voice)
    await comm.save(out_mp3)


def make_tts(text, out_wav):
    raw_mp3 = out_wav.replace(".wav", "_raw.mp3")
    ok = False
    for v in VOICES:
        try:
            asyncio.run(_edge_tts_save(text, v, raw_mp3))
            if os.path.exists(raw_mp3) and os.path.getsize(raw_mp3) > 500:
                ok = True
                break
        except Exception:
            pass
    if not ok:
        tts = gTTS(text=text, lang="en", tld="us")
        tts.save(raw_mp3)

    # Speed up 1.12x cleanly via FFmpeg
    subprocess.run(
        ["ffmpeg", "-y", "-i", raw_mp3, "-filter:a", "atempo=1.12", "-ar", "44100", "-ac", "1", out_wav],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )
    probe = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", out_wav]
    ).decode().strip()
    return float(probe)


# ---------------- 3. COMIC DRAWING ----------------
def draw_background(draw, w, h, scene, t):
    # Sky gradient bands
    palettes = {
        "fire_ancient": ((247, 217, 170), (232, 184, 120), (141, 153, 174), (201, 166, 107)),
        "money_city":   ((168, 218, 220), (241, 250, 238), (92, 107, 115), (173, 181, 189)),
        "space_science":((20, 24, 52), (48, 56, 102), (29, 30, 44), (58, 62, 92)),
        "tech_brain":   ((225, 240, 255), (190, 220, 250), (108, 138, 175), (210, 225, 240)),
        "danger_shock": ((255, 214, 165), (255, 173, 173), (120, 60, 75), (215, 140, 120)),
    }
    top_c, bot_c, hill_c, ground_c = palettes.get(scene, palettes["fire_ancient"])
    steps = 24
    band_h = h // steps + 1
    for i in range(steps):
        r = int(top_c[0] + (bot_c[0] - top_c[0]) * i / steps)
        g = int(top_c[1] + (bot_c[1] - top_c[1]) * i / steps)
        b = int(top_c[2] + (bot_c[2] - top_c[2]) * i / steps)
        draw.rectangle([0, i * band_h, w, (i + 1) * band_h], fill=(r, g, b))

    ground_y = int(h * 0.72)

    # Scene-specific background props
    if scene == "space_science":
        for sx, sy in [(0.15, 0.15), (0.35, 0.1), (0.65, 0.18), (0.82, 0.12), (0.5, 0.25), (0.22, 0.3)]:
            px, py = int(w * sx), int(h * sy)
            rad = 3 + int(2 * math.sin(t * 4 + sx * 10))
            draw.ellipse([px - rad, py - rad, px + rad, py + rad], fill=(255, 245, 180))
        # Glowing planet
        px, py = int(w * 0.78), int(h * 0.24)
        draw.ellipse([px - 55, py - 55, px + 55, py + 55], fill=(255, 183, 3), outline=(26, 26, 26), width=4)
        draw.arc([px - 80, py - 22, px + 80, py + 22], start=0, end=180, fill=(255, 230, 150), width=5)

    elif scene == "money_city":
        # City skyline
        buildings = [(0.05, 0.35, 0.12), (0.19, 0.28, 0.14), (0.36, 0.42, 0.11), (0.68, 0.30, 0.14), (0.84, 0.38, 0.12)]
        for bx, bh_pct, bw_pct in buildings:
            x0, y0 = int(w * bx), int(ground_y - h * bh_pct * 0.65)
            x1 = int(x0 + w * bw_pct)
            draw.rectangle([x0, y0, x1, ground_y], fill=(73, 80, 87), outline=(26, 26, 26), width=4)
        # Floating Gold Coin
        cy = int(h * 0.28 + math.sin(t * 4) * 10)
        cx = int(w * 0.78)
        draw.ellipse([cx - 42, cy - 42, cx + 42, cy + 42], fill=(255, 209, 102), outline=(26, 26, 26), width=4)
        draw.text((cx - 12, cy - 22), "$", fill=(26, 26, 26), font=FONT_KW)

    elif scene == "tech_brain":
        # Blueprint grid
        for gx in range(0, w, 60):
            draw.line([(gx, 0), (gx, ground_y)], fill=(180, 210, 240), width=1)
        for gy in range(0, ground_y, 60):
            draw.line([(0, gy), (w, gy)], fill=(180, 210, 240), width=1)
        # Lightbulb icon
        lx, ly = int(w * 0.78), int(h * 0.26 + math.sin(t * 3) * 8)
        draw.ellipse([lx - 38, ly - 38, lx + 38, ly + 38], fill=(255, 224, 102), outline=(26, 26, 26), width=4)
        draw.rectangle([lx - 16, ly + 34, lx + 16, ly + 52], fill=(160, 160, 160), outline=(26, 26, 26), width=3)

    elif scene == "danger_shock":
        # Comic radial burst lines
        cx, cy = w // 2, int(h * 0.42)
        for ang in range(0, 360, 24):
            rad = math.radians(ang + t * 8)
            x1 = cx + int(math.cos(rad) * w * 0.8)
            y1 = cy + int(math.sin(rad) * h * 0.8)
            draw.line([(cx, cy), (x1, y1)], fill=(255, 235, 205), width=4)

    # Hills
    draw.polygon(
        [(0, ground_y), (0, ground_y - 70), (int(w * 0.3), ground_y - 120), (int(w * 0.65), ground_y - 60), (w, ground_y - 100), (w, ground_y)],
        fill=hill_c, outline=(26, 26, 26),
    )
    # Ground
    draw.rectangle([0, ground_y, w, h], fill=ground_c, outline=(26, 26, 26), width=4)

    # Campfire + Tree for fire_ancient
    if scene == "fire_ancient":
        tx = int(w * 0.14)
        draw.rectangle([tx - 18, ground_y - 170, tx + 18, ground_y], fill=(111, 78, 55), outline=(26, 26, 26), width=4)
        draw.ellipse([tx - 65, ground_y - 250, tx + 65, ground_y - 120], fill=(88, 129, 87), outline=(26, 26, 26), width=4)

        fx, fy = int(w * 0.76), ground_y + 22
        draw.rectangle([fx - 40, fy, fx + 40, fy + 16], fill=(92, 64, 51), outline=(26, 26, 26), width=3)
        fh = int(52 + math.sin(t * 14) * 10)
        draw.polygon([(fx - 26, fy), (fx, fy - fh), (fx + 26, fy)], fill=(255, 107, 53), outline=(26, 26, 26))
        draw.polygon([(fx - 14, fy), (fx, fy - int(fh * 0.65)), (fx + 14, fy)], fill=(255, 209, 102))


def draw_narrator(draw, cx, cy, scale, mood, t, speaking):
    s = scale
    breathe = math.sin(t * 3.5) * 4 * s
    ink = (26, 26, 26)
    lw = max(3, int(4 * s))

    # Shadow
    draw.ellipse([cx - 55 * s, cy + 128 * s, cx + 55 * s, cy + 146 * s], fill=(0, 0, 0, 60))

    # Legs (Black Jeans)
    draw.rounded_rectangle([cx - 34 * s, cy + 60 * s, cx - 6 * s, cy + 135 * s], radius=8, fill=(43, 45, 66), outline=ink, width=lw)
    draw.rounded_rectangle([cx + 6 * s, cy + 60 * s, cx + 34 * s, cy + 135 * s], radius=8, fill=(43, 45, 66), outline=ink, width=lw)

    # Blue Hoodie Body
    by = cy + breathe
    draw.rounded_rectangle([cx - 48 * s, by - 12 * s, cx + 48 * s, by + 72 * s], radius=18, fill=(58, 134, 255), outline=ink, width=lw)
    # Hoodie pocket
    draw.rounded_rectangle([cx - 26 * s, by + 30 * s, cx + 26 * s, by + 58 * s], radius=8, fill=(45, 115, 230), outline=ink, width=max(2, lw - 1))

    # Arms (Expressive pose)
    wave = math.sin(t * 6) * 10 * s if speaking else 0
    if mood in ("excited", "shocked"):
        draw.line([(cx - 48 * s, by + 6 * s), (cx - 82 * s, by - 25 * s - wave)], fill=ink, width=lw + 6)
        draw.line([(cx + 48 * s, by + 6 * s), (cx + 82 * s, by - 25 * s + wave)], fill=ink, width=lw + 6)
        draw.ellipse([cx - 92 * s, by - 35 * s - wave, cx - 72 * s, by - 15 * s - wave], fill=(255, 255, 255), outline=ink, width=lw)
        draw.ellipse([cx + 72 * s, by - 35 * s + wave, cx + 92 * s, by - 15 * s + wave], fill=(255, 255, 255), outline=ink, width=lw)
    elif mood == "thinking":
        draw.line([(cx - 48 * s, by + 8 * s), (cx - 72 * s, by + 44 * s)], fill=ink, width=lw + 6)
        draw.line([(cx + 48 * s, by + 8 * s), (cx + 22 * s, by - 14 * s)], fill=ink, width=lw + 6)
        draw.ellipse([cx + 12 * s, by - 24 * s, cx + 32 * s, by - 4 * s], fill=(255, 255, 255), outline=ink, width=lw)
    else:
        draw.line([(cx - 48 * s, by + 8 * s), (cx - 74 * s, by + 42 * s)], fill=ink, width=lw + 6)
        draw.line([(cx + 48 * s, by + 8 * s), (cx + 78 * s, by + 18 * s - wave)], fill=ink, width=lw + 6)
        draw.ellipse([cx + 68 * s, by + 8 * s - wave, cx + 88 * s, by + 28 * s - wave], fill=(255, 255, 255), outline=ink, width=lw)

    # White Cartoon Head
    hy = by - 58 * s
    draw.ellipse([cx - 46 * s, hy - 46 * s, cx + 46 * s, hy + 46 * s], fill=(255, 255, 255), outline=ink, width=lw)

    # Blinking Eyes
    blink = (int(t * 24) % 72) < 3
    eye_h = 2 * s if blink else (10 * s if mood == "shocked" else 7 * s)
    for ex in (cx - 17 * s, cx + 17 * s):
        draw.ellipse([ex - 7 * s, hy - 8 * s - eye_h, ex + 7 * s, hy - 8 * s + eye_h], fill=ink)
        if not blink:
            draw.ellipse([ex - 3 * s, hy - 12 * s, ex + 1 * s, hy - 8 * s], fill=(255, 255, 255))

    # Eyebrows
    if mood == "warning":
        draw.line([(cx - 28 * s, hy - 26 * s), (cx - 8 * s, hy - 18 * s)], fill=ink, width=lw)
        draw.line([(cx + 28 * s, hy - 26 * s), (cx + 8 * s, hy - 18 * s)], fill=ink, width=lw)
    elif mood == "shocked":
        draw.arc([cx - 28 * s, hy - 32 * s, cx - 6 * s, hy - 18 * s], 180, 360, fill=ink, width=lw)
        draw.arc([cx + 6 * s, hy - 32 * s, cx + 28 * s, hy - 18 * s], 180, 360, fill=ink, width=lw)

    # Mouth (Lip-sync)
    mouth_open = speaking and (int(t * 14) % 2 == 0)
    if mood == "shocked":
        draw.ellipse([cx - 10 * s, hy + 10 * s, cx + 10 * s, hy + 28 * s], fill=ink)
    elif mouth_open:
        draw.chord([cx - 14 * s, hy + 10 * s, cx + 14 * s, hy + 28 * s], 0, 180, fill=ink)
    else:
        draw.arc([cx - 14 * s, hy + 8 * s, cx + 14 * s, hy + 22 * s], 10, 170, fill=ink, width=lw)


def draw_keyword_badge(img, keyword):
    if not keyword:
        return
    draw = ImageDraw.Draw(img)
    w, h = img.size
    bbox = draw.textbbox((0, 0), keyword, font=FONT_KW)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 24, 14
    x0 = (w - tw) // 2 - pad_x
    y0 = int(h * 0.08)
    x1 = x0 + tw + pad_x * 2
    y1 = y0 + th + pad_y * 2
    # Comic hard shadow + yellow pill
    draw.rounded_rectangle([x0 + 6, y0 + 6, x1 + 6, y1 + 6], radius=14, fill=(20, 20, 20))
    draw.rounded_rectangle([x0, y0, x1, y1], radius=14, fill=(255, 209, 102), outline=(20, 20, 20), width=4)
    draw.text((x0 + pad_x, y0 + pad_y - 2), keyword, fill=(20, 20, 20), font=FONT_KW)


def draw_subtitle(img, text):
    if MODE != "short" or not text:
        return
    draw = ImageDraw.Draw(img)
    w, h = img.size
    words = text.split()
    lines, cur = [], []
    for word in words:
        test = " ".join(cur + [word])
        if draw.textbbox((0, 0), test, font=FONT_SUB)[2] > w * 0.82 and cur:
            lines.append(" ".join(cur))
            cur = [word]
        else:
            cur.append(word)
    if cur:
        lines.append(" ".join(cur))

    line_h = 44
    total_h = len(lines) * line_h + 24
    y_start = int(h * 0.80)
    draw.rounded_rectangle([int(w * 0.06), y_start, int(w * 0.94), y_start + total_h], radius=14, fill=(15, 15, 18))
    for i, ln in enumerate(lines):
        tw = draw.textbbox((0, 0), ln, font=FONT_SUB)[2]
        draw.text(((w - tw) // 2, y_start + 12 + i * line_h), ln, fill=(255, 255, 255), font=FONT_SUB)


def apply_camera(canvas_img, cam_type, progress):
    # Smooth cosine ease-in-out
    e = 0.5 - 0.5 * math.cos(math.pi * progress)
    cw, ch = canvas_img.size

    if cam_type == 0:  # Slow Zoom-In
        scale = 1.0 - 0.14 * e
        vw, vh = int(OUT_W * scale * 1.12), int(OUT_H * scale * 1.12)
        x0 = (cw - vw) // 2
        y0 = (ch - vh) // 2
    elif cam_type == 1:  # Zoom-Out Reveal
        scale = 0.86 + 0.14 * e
        vw, vh = int(OUT_W * scale * 1.12), int(OUT_H * scale * 1.12)
        x0 = (cw - vw) // 2
        y0 = (ch - vh) // 2
    elif cam_type == 2:  # Pan Left -> Right
        vw, vh = OUT_W, OUT_H
        x0 = int((cw - vw) * (0.15 + 0.70 * e))
        y0 = (ch - vh) // 2
    else:  # Pan Right -> Left
        vw, vh = OUT_W, OUT_H
        x0 = int((cw - vw) * (0.85 - 0.70 * e))
        y0 = (ch - vh) // 2

    cropped = canvas_img.crop((x0, y0, x0 + vw, y0 + vh))
    return cropped.resize((OUT_W, OUT_H), Image.BILINEAR)


# ---------------- 4. MAIN RENDER PIPELINE ----------------
def main():
    work_dir = "comic_work"
    frames_dir = os.path.join(work_dir, "frames")
    if os.path.exists(work_dir):
        shutil.rmtree(work_dir)
    os.makedirs(frames_dir, exist_ok=True)

    script = generate_script(TOPIC, MODE)
    wav_files = []
    durations = []

    for i, item in enumerate(script):
        wav = os.path.join(work_dir, f"scene_{i:02d}.wav")
        dur = make_tts(item["text"], wav)
        wav_files.append(wav)
        durations.append(dur)
        print(f"Scene {i+1}/{len(script)}: {dur:.2f}s | {item['scene']} | {item['keyword']}")

    # Concat audio
    concat_txt = os.path.join(work_dir, "concat.txt")
    with open(concat_txt, "w") as f:
        for wf in wav_files:
            f.write(f"file '{os.path.abspath(wf)}'\n")
    full_wav = os.path.join(work_dir, "full_audio.wav")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", full_wav],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )

    # Render frames
    frame_idx = 0
    for s_idx, (item, dur) in enumerate(zip(script, durations)):
        n_frames = max(1, int(round(dur * FPS)))
        cam_type = s_idx % 4
        for f in range(n_frames):
            progress = f / max(1, n_frames - 1)
            t = frame_idx / FPS

            canvas = Image.new("RGB", (CANVAS_W, CANVAS_H))
            cdraw = ImageDraw.Draw(canvas)
            draw_background(cdraw, CANVAS_W, CANVAS_H, item.get("scene", "fire_ancient"), t)

            # Narrator position
            nx = int(CANVAS_W * (0.50 if MODE == "short" else 0.34))
            ny = int(CANVAS_H * (0.56 if MODE == "short" else 0.54))
            n_scale = 1.65 if MODE == "short" else 1.45
            draw_narrator(cdraw, nx, ny, n_scale, item.get("mood", "explaining"), t, speaking=True)

            out_frame = apply_camera(canvas, cam_type, progress)
            draw_keyword_badge(out_frame, item.get("keyword", ""))
            draw_subtitle(out_frame, item["text"])

            # Comic frame border
            bdraw = ImageDraw.Draw(out_frame)
            bdraw.rectangle([0, 0, OUT_W - 1, OUT_H - 1], outline=(20, 20, 20), width=6)

            out_frame.save(os.path.join(frames_dir, f"frame_{frame_idx:05d}.png"), compress_level=1)
            frame_idx += 1

    out_mp4 = "final_comic_video.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-framerate", str(FPS),
            "-i", os.path.join(frames_dir, "frame_%05d.png"),
            "-i", full_wav,
            "-c:v", "libx264",
            "-preset", "slow",
            "-crf", "30",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "96k",
            "-movflags", "+faststart",
            "-shortest",
            out_mp4,
        ],
        check=True,
    )
    size_mb = os.path.getsize(out_mp4) / (1024 * 1024)
    print(f"DONE! Output: {out_mp4} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
