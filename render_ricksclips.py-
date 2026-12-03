import os
import re
import json
import math
import asyncio
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
TOPIC = os.environ.get("TOPIC", "The Deadliest Tree On Earth That Burns You In The Rain").strip()
VIDEO_FORMAT = os.environ.get("VIDEO_FORMAT", "short").strip().lower()
MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]

IS_LONG = VIDEO_FORMAT == "long"
W, H = (1280, 720) if IS_LONG else (720, 1280)
FPS = 24
SCENE_COUNT = 24 if IS_LONG else 12
TARGET_LEN = "400-450 words (~3 minutes)" if IS_LONG else "130-145 words (~55 seconds)"
OUT_MP4 = Path("ricksclips_output.mp4")


def call_gemini(prompt: str) -> str:
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.75}
    }).encode("utf-8")
    last_err = None
    for m in MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={GEMINI_API_KEY}"
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            last_err = e
    raise RuntimeError(f"All Gemini models failed: {last_err}")


def generate_ricks_storyboard(topic: str) -> dict:
    prompt = f"""Write a @RicksClips3000 style fast-paced true-story / weird-fact YouTube {"video" if IS_LONG else "Short"} on: "{topic}"
Style formula:
- Paradoxical hook -> fast escalation -> mid-story pivot starting with "You see," -> punchy twist ending with "Hit subscribe for more!"
- Fast visual cuts (every 3-4 seconds).
- Spell out ALL numbers and years in words.
Return ONLY valid JSON (no markdown fences):
{{
  "scenes": [
    {{
      "narration": "1 short spoken sentence for this cut.",
      "bg_prompt": "2D cartoon painted illustration background of [exact setting/object, e.g. tropical beach with giant toxic tree / dark stormy night sky / close-up green leaf macro / satellite ocean map], clean dark ink outlines, vibrant animated YouTube background art, NO text, NO words, NO people, NO characters",
      "show_char": true,
      "char_action": "idle | run | shiver | shock | point",
      "shirt_hex": "#f59e0b",
      "overlay_type": "none | rain | radar | xray | alert",
      "overlay_text": "SHORT HUD LABEL (max 3 words, e.g. SEVERE STORM or MILKY SAP)"
    }}
  ]
}}
Exactly {SCENE_COUNT} scenes, {TARGET_LEN} total."""
    raw = call_gemini(prompt).strip()
    raw = re.sub(r"^```json\s*|^```\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
    return json.loads(raw)


def download_bg(prompt: str, out_path: Path, seed: int) -> bool:
    encoded = urllib.parse.quote(prompt)
    url = f"[https://image.pollinations.ai/prompt/](https://image.pollinations.ai/prompt/){encoded}?width={W}&height={H}&seed={seed}&nologo=true&model=flux"
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = resp.read()
                if len(data) > 5000:
                    out_path.write_bytes(data)
                    return True
        except Exception as e:
            print(f"BG retry {attempt+1} failed: {e}")
    return False


async def make_tts(text: str, out_mp3: str):
    import edge_tts
    comm = edge_tts.Communicate(text, "en-US-GuyNeural", rate="+6%")
    await comm.save(out_mp3)


def format_ass_time(sec: float) -> str:
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_oneword_captions(scenes: list, out_ass: Path):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: RicksCap,DejaVu Sans,64,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,6,2,2,40,40,340,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for sc in scenes:
        words = sc["narration"].split()
        t0, t1 = sc["t0"], sc["t1"]
        total_c = sum(len(w) for w in words) or 1
        wt = t0
        for w in words:
            wd = (len(w) / total_c) * (t1 - t0)
            lines.append(f"Dialogue: 0,{format_ass_time(wt)},{format_ass_time(wt + wd)},RicksCap,,0,0,0,,{w.lower()}")
            wt += wd
    out_ass.write_text(header + "\n".join(lines), encoding="utf-8")


def main():
    print(f"Generating @RicksClips3000 Illustrated {VIDEO_FORMAT.upper()} for: {TOPIC}")
    story = generate_ricks_storyboard(TOPIC)
    scenes = story["scenes"]

    full_script = " ".join(s["narration"] for s in scenes)
    vo_mp3 = Path("ricks_vo.mp3")
    asyncio.run(make_tts(full_script, str(vo_mp3)))

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(vo_mp3)],
        capture_output=True, text=True, check=True
    )
    duration = float(probe.stdout.strip())

    tot_chars = sum(len(s["narration"]) for s in scenes) or 1
    cur = 0.0
    bg_dir = Path("ricks_bgs")
    bg_dir.mkdir(exist_ok=True)

    for i, s in enumerate(scenes):
        d = (len(s["narration"]) / tot_chars) * duration
        s["t0"], s["t1"] = cur, cur + d
        cur += d
        bg_file = bg_dir / f"bg_{i:02d}.jpg"
        ok = download_bg(s["bg_prompt"], bg_file, seed=100 + i)
        s["bg_uri"] = bg_file.resolve().as_uri() if ok else ""

    ass_path = Path("ricks_captions.ass")
    if not IS_LONG:
        build_oneword_captions(scenes, ass_path)

    scenes_json = json.dumps(scenes)
    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>html,body{{margin:0;padding:0;overflow:hidden;background:#0f172a;}}</style>
</head><body>
<canvas id="c" width="{W}" height="{H}"></canvas>
<script>
const SCENES = {scenes_json};
const W = {W}, H = {H};
const BG_IMGS = SCENES.map(s => {{
  if (!s.bg_uri) return null;
  const img = new Image();
  img.src = s.bg_uri;
  return img;
}});

function drawHenryActor(ctx, x, y, scale, action, shirtHex, t) {{
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scale, scale);
  const bob = (action === 'run') ? Math.abs(Math.sin(t * 14)) * -12 : (action === 'shiver') ? Math.sin(t * 32) * 3 : Math.sin(t * 4) * 3;
  const shivX = (action === 'shiver') ? Math.sin(t * 40) * 3 : 0;
  ctx.translate(shivX, bob);

  ctx.fillStyle = 'rgba(0,0,0,0.35)';
  ctx.beginPath(); ctx.ellipse(0, 175 - bob, 52, 14, 0, 0, Math.PI * 2); ctx.fill();

  ctx.strokeStyle = '#111827'; ctx.lineWidth = 8; ctx.lineCap = 'round';
  const stride = (action === 'run') ? Math.sin(t * 14) * 38 : 0;
  ctx.beginPath();
  ctx.moveTo(-16, 70); ctx.lineTo(-22 - stride, 168);
  ctx.moveTo(16, 70); ctx.lineTo(22 + stride, 168);
  ctx.stroke();
  ctx.fillStyle = '#1f2937';
  ctx.beginPath(); ctx.ellipse(-28 - stride, 170, 16, 8, 0, 0, Math.PI * 2); ctx.fill();
  ctx.beginPath(); ctx.ellipse(28 + stride, 170, 16, 8, 0, 0, Math.PI * 2); ctx.fill();

  ctx.fillStyle = '#1e3a8a'; ctx.strokeStyle = '#111827'; ctx.lineWidth = 4;
  ctx.beginPath(); ctx.roundRect(-34, 42, 68, 36, 8); ctx.fill(); ctx.stroke();

  ctx.fillStyle = shirtHex || '#f59e0b';
  ctx.beginPath(); ctx.roundRect(-36, -32, 72, 82, 22); ctx.fill(); ctx.stroke();

  ctx.strokeStyle = '#111827'; ctx.lineWidth = 7;
  ctx.beginPath();
  if (action === 'shock') {{
    ctx.moveTo(-36, -15); ctx.lineTo(-65, -75);
    ctx.moveTo(36, -15); ctx.lineTo(65, -75);
  }} else if (action === 'point') {{
    ctx.moveTo(-36, -15); ctx.lineTo(-55, 35);
    ctx.moveTo(36, -15); ctx.lineTo(88, -30 + Math.sin(t * 8) * 8);
  }} else {{
    ctx.moveTo(-36, -15); ctx.lineTo(-56 + stride * 0.5, 40);
    ctx.moveTo(36, -15); ctx.lineTo(56 - stride * 0.5, 40);
  }}
  ctx.stroke();

  const hg = ctx.createRadialGradient(-18, -108, 10, 0, -90, 62);
  hg.addColorStop(0, '#ffffff');
  hg.addColorStop(0.7, '#e2e8f0');
  hg.addColorStop(1, '#94a3b8');
  ctx.fillStyle = hg; ctx.strokeStyle = '#111827'; ctx.lineWidth = 5;
  ctx.beginPath(); ctx.arc(0, -90, 56, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

  const blink = Math.sin(t * 2.2) > 0.96 ? 1.5 : 8;
  ctx.fillStyle = '#0f172a';
  ctx.beginPath();
  ctx.ellipse(-18, -94, 6, blink, 0, 0, Math.PI * 2);
  ctx.ellipse(18, -94, 6, blink, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = '#0f172a'; ctx.lineWidth = 4;
  ctx.beginPath();
  if (action === 'shock' || action === 'shiver') {{
    ctx.arc(-18, -110, 10, Math.PI * 1.1, Math.PI * 1.9);
    ctx.moveTo(8, -110); ctx.arc(18, -110, 10, Math.PI * 1.1, Math.PI * 1.9);
    ctx.stroke();
    ctx.beginPath(); ctx.ellipse(0, -64, 10, 12, 0, 0, Math.PI * 2); ctx.fill();
  }} else {{
    ctx.moveTo(-28, -110); ctx.lineTo(-8, -110);
    ctx.moveTo(8, -110); ctx.lineTo(28, -110);
    ctx.moveTo(-12, -66); ctx.lineTo(12, -66);
    ctx.stroke();
  }}
  ctx.restore();
}}

function drawOverlay(ctx, type, text, p, t) {{
  if (type === 'rain') {{
    ctx.fillStyle = 'rgba(10, 18, 38, 0.36)';
    ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = 'rgba(186, 230, 253, 0.55)';
    ctx.lineWidth = 2.5;
    for (let i = 0; i < 45; i++) {{
      const rx = ((i * 97 + t * 180) % (W + 100)) - 50;
      const ry = ((i * 173 + t * 950) % (H + 100)) - 50;
      ctx.beginPath(); ctx.moveTo(rx, ry); ctx.lineTo(rx - 14, ry + 34); ctx.stroke();
    }}
  }} else if (type === 'radar') {{
    ctx.strokeStyle = 'rgba(255,255,255,0.45)'; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(W/2, H*0.44, 150, 0, Math.PI*2); ctx.stroke();
    ctx.beginPath(); ctx.arc(W/2, H*0.44, 260, 0, Math.PI*2); ctx.stroke();
    const ang = t * 2.5;
    ctx.strokeStyle = 'rgba(74, 222, 128, 0.8)'; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.moveTo(W/2, H*0.44); ctx.lineTo(W/2 + Math.cos(ang)*260, H*0.44 + Math.sin(ang)*260); ctx.stroke();
    ctx.fillStyle = '#ef4444';
    ctx.beginPath(); ctx.arc(W/2, H*0.44, 10 + Math.sin(t*10)*4, 0, Math.PI*2); ctx.fill();
  }} else if (type === 'xray') {{
    const scanY = H*0.22 + p * (H*0.5);
    ctx.strokeStyle = '#38bdf8'; ctx.lineWidth = 5;
    ctx.beginPath(); ctx.moveTo(60, scanY); ctx.lineTo(W - 60, scanY); ctx.stroke();
    ctx.fillStyle = 'rgba(56, 189, 248, 0.16)';
    ctx.fillRect(60, scanY - 40, W - 120, 40);
  }}
  if (text && (type === 'alert' || type === 'radar' || type === 'xray')) {{
    const bgCol = type === 'xray' ? '#0284c7' : '#dc2626';
    ctx.fillStyle = bgCol;
    ctx.beginPath(); ctx.roundRect(W/2 - 220, H - 220, 440, 62, 14); ctx.fill();
    ctx.fillStyle = '#ffffff'; ctx.font = 'bold 28px sans-serif'; ctx.textAlign = 'center';
    ctx.fillText('⚠ ' + text, W/2, H - 179);
    ctx.textAlign = 'left';
  }}
}}

window.renderAt = function(t) {{
  const canvas = document.getElementById('c');
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, W, H);
  let idx = SCENES.length - 1;
  for (let i = 0; i < SCENES.length; i++) {{
    if (t >= SCENES[i].t0 && t <= SCENES[i].t1) {{ idx = i; break; }}
  }}
  const sc = SCENES[idx];
  const p = Math.max(0, Math.min(1, (t - sc.t0) / Math.max(0.01, sc.t1 - sc.t0)));
  const bg = BG_IMGS[idx];

  const zoom = 1.02 + p * 0.08;
  ctx.save();
  ctx.translate(W/2, H/2);
  ctx.scale(zoom, zoom);
  ctx.translate(-W/2 + (idx % 2 === 0 ? -p * 18 : p * 18), -H/2);
  if (bg && bg.complete && bg.naturalWidth > 0) {{
    ctx.drawImage(bg, 0, 0, W, H);
  }} else {{
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, '#1e293b'); g.addColorStop(1, '#0f172a');
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  }}
  ctx.restore();

  if (sc.show_char) {{
    const cx = (sc.char_action === 'run') ? (W * 0.25 + p * W * 0.45) : W * 0.56;
    const cy = {int(H * 0.62) if IS_LONG else int(H * 0.63)};
    drawHenryActor(ctx, cx, cy, {0.85 if IS_LONG else 1.05}, sc.char_action || 'idle', sc.shirt_hex, t);
  }}
  drawOverlay(ctx, sc.overlay_type || 'none', sc.overlay_text || '', p, t);
}};
</script></body></html>"""
    html_path = Path("ricks_render.html").resolve()
    html_path.write_text(html, encoding="utf-8")

    frames_dir = Path("ricks_frames")
    frames_dir.mkdir(exist_ok=True)
    total_frames = int(math.ceil(duration * FPS))

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.goto(html_path.as_uri(), wait_until="networkidle")
        for i in range(total_frames):
            t = i / FPS
            page.evaluate(f"window.renderAt({t:.4f})")
            page.screenshot(path=str(frames_dir / f"f_{i:05d}.png"))
        browser.close()

    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "f_%05d.png"),
        "-i", str(vo_mp3),
    ]
    if not IS_LONG:
        cmd += ["-vf", f"ass={ass_path}"]
    cmd += [
        "-c:v", "libx264", "-preset", "fast", "-crf", "29", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-ar", "44100",
        "-shortest", "-movflags", "+faststart",
        str(OUT_MP4)
    ]
    subprocess.run(cmd, check=True)
    print(f"Done! {OUT_MP4} ({OUT_MP4.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
