import os
import json
import time
import subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright
from google import genai
from google.genai import types

topic = os.environ["TOPIC"].strip()
vtype = os.environ.get("VIDEO_TYPE", "long").strip().lower()
is_long = (vtype == "long")
W, H = (1280, 720) if is_long else (720, 1280)
FPS = 24
N_SCENES = 12 if is_long else 6

WORK = Path("comic_tmp")
AUD_DIR, FRM_DIR, CLIP_DIR = WORK / "audio", WORK / "frames", WORK / "clips"
for d in (AUD_DIR, FRM_DIR, CLIP_DIR):
    d.mkdir(parents=True, exist_ok=True)

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]

prompt = f"""You are a viral 2D comic explainer YouTube creator.
Break this topic into {N_SCENES} fast-paced scenes: "{topic}"

Return ONLY valid JSON:
{{
  "scenes": [
    {{
      "narration": "{'2 engaging US English sentences (170-230 chars)' if is_long else '1-2 punchy US English sentences (110-150 chars)'}",
      "bg_mode": 0,
      "expression": 0
    }}
  ]
}}
bg_mode: 0 (sunset/warm), 1 (day/sky), 2 (night/campfire). expression: 0 (normal), 1 (explaining/surprised)."""

resp = None
for m in MODELS:
    for _ in range(2):
        try:
            resp = client.models.generate_content(
                model=m, contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            break
        except Exception as e:
            print(f"{m} retry: {e}")
            time.sleep(3)
    if resp is not None:
        break
if resp is None:
    raise RuntimeError("All Gemini models failed")

scenes = json.loads(resp.text)["scenes"]
scenes[-1]["narration"] = scenes[-1]["narration"].rstrip() + " Hit subscribe for more!"

HTML_TPL = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
  body { margin:0; overflow:hidden; background:#111; font-family:'Arial Black', Impact, sans-serif; }
  canvas { display:block; width:100vw; height:100vh; }
  #cap { position:fixed; left:50%; top:74%; transform:translate(-50%,-50%); text-align:center;
         font-size:44px; font-weight:900; color:#fff; width:88%; line-height:1.15;
         text-shadow:0 4px 0 #000, -3px -3px 0 #000, 3px -3px 0 #000, -3px 3px 0 #000, 3px 3px 0 #000; }
  .hi { color:#ffd166; transform:scale(1.12); display:inline-block; }
</style></head><body>
<canvas id="cv" width="__W__" height="__H__"></canvas>
<div id="cap"></div>
<script>
const CFG = __CFG__;
const W = __W__, H = __H__;
const SHOW_CAP = __SHOW_CAP__;
const CAM_MODE = __CAM_MODE__;
if (!SHOW_CAP) document.getElementById("cap").style.display = "none";

const cv = document.getElementById("cv");
const ctx = cv.getContext("2d");
const WORDS = CFG.narration.split(/\s+/).filter(Boolean);

function drawComicBackground(t, mode) {
  const skyGrad = ctx.createLinearGradient(0, 0, 0, H);
  if (mode === 0) { skyGrad.addColorStop(0, '#f7d9aa'); skyGrad.addColorStop(1, '#e8b878'); }
  else if (mode === 1) { skyGrad.addColorStop(0, '#a8dadc'); skyGrad.addColorStop(1, '#f1faee'); }
  else { skyGrad.addColorStop(0, '#2b2d42'); skyGrad.addColorStop(1, '#4a4e69'); }
  ctx.fillStyle = skyGrad; ctx.fillRect(0, 0, W, H);

  ctx.fillStyle = mode === 2 ? '#1d1e2c' : '#8d99ae';
  ctx.strokeStyle = '#222'; ctx.lineWidth = 4;
  ctx.beginPath(); ctx.moveTo(0, H*0.63);
  ctx.quadraticCurveTo(W*0.25, H*0.40, W*0.50, H*0.59);
  ctx.quadraticCurveTo(W*0.75, H*0.38, W, H*0.61);
  ctx.lineTo(W, H); ctx.lineTo(0, H); ctx.closePath(); ctx.fill(); ctx.stroke();

  ctx.fillStyle = mode === 2 ? '#3d405b' : '#c9a66b';
  ctx.fillRect(0, H*0.68, W, H*0.32);
  ctx.beginPath(); ctx.moveTo(0, H*0.68); ctx.lineTo(W, H*0.68); ctx.stroke();

  const tx = W*0.12, ty = H*0.26;
  ctx.fillStyle = '#6f4e37'; ctx.fillRect(tx, ty, 38, H*0.42); ctx.strokeRect(tx, ty, 38, H*0.42);
  ctx.fillStyle = mode === 2 ? '#2a4d3e' : '#588157';
  ctx.beginPath(); ctx.arc(tx+19, ty, 80, 0, Math.PI*2); ctx.fill(); ctx.stroke();

  const fx = W*0.70, fy = H*0.71;
  ctx.fillStyle = '#5c4033'; ctx.fillRect(fx-35, fy, 70, 14); ctx.strokeRect(fx-35, fy, 70, 14);
  const flameH = 48 + Math.sin(t * 15) * 9;
  ctx.fillStyle = '#ff6b35';
  ctx.beginPath(); ctx.moveTo(fx-20, fy); ctx.quadraticCurveTo(fx, fy - flameH*1.4, fx+20, fy); ctx.fill(); ctx.stroke();
  ctx.fillStyle = '#ffd166';
  ctx.beginPath(); ctx.moveTo(fx-12, fy); ctx.quadraticCurveTo(fx, fy - flameH*0.9, fx+12, fy); ctx.fill();
}

function drawNarrator(x, y, scale, t, expr) {
  ctx.save(); ctx.translate(x, y); ctx.scale(scale, scale);
  const breathe = Math.sin(t * 3) * 3;
  ctx.strokeStyle = '#1a1a1a'; ctx.lineWidth = 4; ctx.lineJoin = 'round'; ctx.lineCap = 'round';

  ctx.fillStyle = '#2b2d42';
  ctx.beginPath(); ctx.roundRect(-32, 65, 26, 70, 8); ctx.roundRect(6, 65, 26, 70, 8); ctx.fill(); ctx.stroke();

  ctx.fillStyle = '#3a86ff';
  ctx.beginPath(); ctx.roundRect(-45, -25+breathe, 90, 98, 22); ctx.fill(); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(-14, -22+breathe); ctx.lineTo(-14, 15+breathe);
  ctx.moveTo(14, -22+breathe); ctx.lineTo(14, 15+breathe); ctx.stroke();

  const gesture = Math.sin(t * 10) * 0.25;
  ctx.save(); ctx.translate(45, -10+breathe); ctx.rotate(-0.4 + gesture);
  ctx.fillStyle = '#3a86ff'; ctx.beginPath(); ctx.roundRect(0, -10, 55, 22, 10); ctx.fill(); ctx.stroke();
  ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(62, 0, 14, 0, Math.PI*2); ctx.fill(); ctx.stroke();
  ctx.restore();

  ctx.fillStyle = '#3a86ff';
  ctx.beginPath(); ctx.roundRect(-62, -15+breathe, 20, 65, 10); ctx.fill(); ctx.stroke();

  ctx.fillStyle = '#fff';
  ctx.beginPath(); ctx.arc(0, -82+breathe, 56, 0, Math.PI*2); ctx.fill(); ctx.stroke();

  ctx.fillStyle = '#1a1a1a';
  ctx.beginPath(); ctx.arc(-16, -86+breathe, 5, 0, Math.PI*2); ctx.arc(20, -86+breathe, 5, 0, Math.PI*2); ctx.fill();

  ctx.beginPath();
  if (expr % 2 === 1) {
    ctx.moveTo(-26,-102+breathe); ctx.lineTo(-8,-96+breathe);
    ctx.moveTo(10,-104+breathe); ctx.lineTo(28,-100+breathe);
  } else {
    ctx.moveTo(-25,-98+breathe); ctx.lineTo(-8,-98+breathe);
    ctx.moveTo(11,-98+breathe); ctx.lineTo(28,-98+breathe);
  }
  ctx.stroke();

  const mouthOpen = Math.abs(Math.sin(t * 18)) * 10 + 3;
  ctx.fillStyle = '#d90429';
  ctx.beginPath(); ctx.ellipse(2, -62+breathe, 10, mouthOpen, 0, 0, Math.PI*2); ctx.fill(); ctx.stroke();
  ctx.restore();
}

window.renderAt = (t, d) => {
  const rawP = Math.min(1, t / Math.max(0.1, d));
  const p = rawP * rawP * (3 - 2 * rawP); // Smooth Ease-In-Out Camera!
  const z = CAM_MODE===0 ? (1.0 + p*0.24) : (CAM_MODE===1 ? (1.24 - p*0.24) : 1.18);
  const px = CAM_MODE===2 ? (W*0.05 - p*W*0.10) : (CAM_MODE===3 ? (-W*0.05 + p*W*0.10) : 0);
  const py = CAM_MODE===0 ? (-p*H*0.04) : 0;

  ctx.clearRect(0, 0, W, H);
  ctx.save(); ctx.translate(W/2 + px, H/2 + py); ctx.scale(z, z); ctx.translate(-W/2, -H/2);
  drawComicBackground(t, CFG.bg_mode || 0);
  drawNarrator(W < H ? W*0.42 : W*0.34, H*0.64, W < H ? 1.35 : 1.5, t, CFG.expression || 0);
  ctx.restore();

  if (SHOW_CAP && WORDS.length) {
    const wi = Math.min(WORDS.length - 1, Math.floor(rawP * WORDS.length));
    const start = Math.max(0, wi - 1);
    document.getElementById("cap").innerHTML = WORDS.slice(start, start + 3)
      .map((w, i) => (start + i === wi) ? `<span class='hi'>${w}</span>` : w).join(" ");
  }
};
renderAt(0, 4);
</script></body></html>"""

def get_dur(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(p)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())

def synth_voice(text: str, out_mp3: Path):
    for v in ["en-US-AndrewNeural", "en-US-BrianNeural", "en-US-GuyNeural", "en-US-ChristopherNeural"]:
        try:
            subprocess.run(["edge-tts", "--voice", v, "--text", text, "--write-media", str(out_mp3)], check=True)
            if out_mp3.exists() and out_mp3.stat().st_size > 1000:
                return
        except Exception as e:
            print(f"{v} retry: {e}")
            time.sleep(2)
    from gtts import gTTS
    gTTS(text=text, lang="en", tld="com").save(str(out_mp3))

clips = []
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": W, "height": H})
    for idx, sc in enumerate(scenes, start=1):
        mp3 = AUD_DIR / f"sc_{idx:02d}.mp3"
        synth_voice(sc["narration"], mp3)
        dur = get_dur(mp3) + 0.10
        frames = int(dur * FPS)

        html = (HTML_TPL
                .replace("__CFG__", json.dumps(sc))
                .replace("__W__", str(W))
                .replace("__H__", str(H))
                .replace("__CAM_MODE__", str(idx % 4))
                .replace("__SHOW_CAP__", "false" if is_long else "true"))
        hf = WORK / f"sc_{idx:02d}.html"
        hf.write_text(html, encoding="utf-8")
        page.goto(hf.resolve().as_uri(), wait_until="load")

        sf = FRM_DIR / f"s_{idx:02d}"
        sf.mkdir(parents=True, exist_ok=True)
        for f in range(frames):
            page.evaluate(f"window.renderAt({f/FPS:.4f}, {dur:.4f});")
            page.screenshot(path=str(sf / f"f_{f:04d}.png"))

        cmp4 = CLIP_DIR / f"c_{idx:02d}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-framerate", str(FPS), "-i", str(sf / "f_%04d.png"), "-i", str(mp3),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "27", "-preset", "fast",
            "-af", "acompressor=threshold=-18dB:ratio=3:attack=5:release=50,loudnorm=I=-14:TP=-1.5:LRA=7",
            "-c:a", "aac", "-b:a", "128k", "-t", f"{dur:.3f}", str(cmp4)
        ], check=True)
        clips.append(cmp4)
        print(f"Rendered {idx}/{len(scenes)} ({dur:.2f}s)")
    browser.close()

ct = WORK / "concat.txt"
ct.write_text("\n".join(f"file '{c.resolve()}'" for c in clips), encoding="utf-8")
subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(ct), "-c", "copy", "-movflags", "+faststart", "comic_video.mp4"], check=True)
print("SUCCESS: low-MB comic_video.mp4 ready!")
