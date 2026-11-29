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
N_SCENES = 30 if is_long else 6

WORK = Path("psych_tmp")
AUD_DIR, FRM_DIR, CLIP_DIR = WORK / "audio", WORK / "frames", WORK / "clips"
for d in (AUD_DIR, FRM_DIR, CLIP_DIR):
    d.mkdir(parents=True, exist_ok=True)

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]

prompt = f"""You are a viral USA Dark Psychology & Human Behavior YouTube creator.
Create a {N_SCENES}-scene video on: "{topic}"
(Scene 1 = strong curiosity hook; remaining scenes = numbered psychological signs, stories, and practical lessons.)

Return ONLY valid JSON:
{{
  "scenes": [
    {{
      "badge": "HOOK",
      "headline": "Short 3-5 word bold title",
      "narration": "{'2-3 deep, engaging US English sentences (220-300 chars)' if is_long else '1-2 punchy US English sentences (130-165 chars)'}",
      "accent": "#ef4444"
    }}
  ]
}}
Allowed accent: "#ef4444" (crimson), "#facc15" (gold), "#38bdf8" (ice blue), "#a855f7" (violet)"""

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
  body { margin:0; overflow:hidden; background:#050408; font-family:'Arial Black', Impact, sans-serif; color:#fff; }
  canvas { display:block; width:100vw; height:100vh; }
  #cap { position:fixed; left:50%; top:68%; transform:translate(-50%,-50%); text-align:center;
         font-size:44px; font-weight:900; color:#fff; width:88%; line-height:1.15;
         text-shadow:0 4px 0 #000, -3px -3px 0 #000, 3px -3px 0 #000, -3px 3px 0 #000, 3px 3px 0 #000; }
  .hi { color:__ACCENT__; transform:scale(1.12); display:inline-block; }
</style></head><body>
<canvas id="cv" width="__W__" height="__H__"></canvas>
<div id="cap"></div>
<script>
const CFG = __CFG__;
const W = __W__, H = __H__;
const SHOW_CAP = __SHOW_CAP__;
if (!SHOW_CAP) document.getElementById("cap").style.display = "none";

const cv = document.getElementById("cv");
const ctx = cv.getContext("2d");
const WORDS = CFG.narration.split(/\s+/).filter(Boolean);
const ACC = CFG.accent || "#ef4444";

function roundCard(x, y, w, h, r, fill, stroke, lw=3) {
  ctx.beginPath(); ctx.roundRect(x, y, w, h, r);
  ctx.fillStyle = fill; ctx.fill();
  if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); }
}

function wrapText(text, x, y, maxW, lh) {
  const words = (text || "").split(" ");
  let line = "", lines = [];
  for (const w of words) {
    const test = line ? line + " " + w : w;
    if (ctx.measureText(test).width > maxW && line) { lines.push(line); line = w; }
    else line = test;
  }
  if (line) lines.push(line);
  const sy = y - ((lines.length - 1) * lh) / 2;
  lines.forEach((l, i) => ctx.fillText(l, x, sy + i * lh));
}

window.renderAt = (t, d) => {
  const p = Math.min(1, t / Math.max(0.1, d));
  ctx.fillStyle = "#040308"; ctx.fillRect(0, 0, W, H);

  const gx = W * (0.5 + Math.sin(t * 0.9) * 0.15);
  const gy = H * 0.36;
  const rg = ctx.createRadialGradient(gx, gy, 10, gx, gy, Math.max(W, H) * 0.62);
  rg.addColorStop(0, ACC + "44");
  rg.addColorStop(0.5, "rgba(15,23,42,0.22)");
  rg.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = rg; ctx.fillRect(0, 0, W, H);

  ctx.strokeStyle = "rgba(255,255,255,0.14)"; ctx.lineWidth = 1.5;
  for (let i = 0; i < 45; i++) {
    const rx = (i * 97 + t * 80) % W;
    const ry = (i * 67 + t * 420) % H;
    ctx.beginPath(); ctx.moveTo(rx, ry); ctx.lineTo(rx - 4, ry + 20); ctx.stroke();
  }

  ctx.strokeStyle = ACC + "33"; ctx.lineWidth = 2;
  for (let k = 0; k < 3; k++) {
    const rad = ((t * 55 + k * 80) % 240) + 40;
    ctx.beginPath(); ctx.arc(W/2, H*0.35, rad, 0, Math.PI*2); ctx.stroke();
  }

  const pop = Math.min(1, p * 5);
  ctx.save(); ctx.translate(W/2, H*0.35); ctx.scale(0.9 + pop*0.1, 0.9 + pop*0.1);
  roundCard(-W*0.44, -H*0.13, W*0.88, H*0.26, 26, "rgba(10,10,18,0.82)", ACC, 3);
  if (CFG.badge) {
    roundCard(-110, -H*0.13 - 22, 220, 44, 22, ACC, "#fff", 2);
    ctx.fillStyle = "#fff"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = "900 22px Arial Black, sans-serif";
    ctx.fillText(CFG.badge.toUpperCase(), 0, -H*0.13);
  }
  ctx.fillStyle = "#ffffff"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.font = `900 ${W<H ? 42 : 46}px Arial Black, sans-serif`;
  wrapText((CFG.headline || "").toUpperCase(), 0, 8, W*0.78, W<H ? 50 : 54);
  ctx.restore();

  if (SHOW_CAP && WORDS.length) {
    const wi = Math.min(WORDS.length - 1, Math.floor(p * WORDS.length));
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
    for v in ["en-US-ChristopherNeural", "en-US-AndrewNeural", "en-US-GuyNeural", "en-US-BrianNeural"]:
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
        dur = get_dur(mp3) + 0.12
        frames = int(dur * FPS)

        html = (HTML_TPL
                .replace("__CFG__", json.dumps(sc))
                .replace("__ACCENT__", sc.get("accent", "#ef4444"))
                .replace("__W__", str(W))
                .replace("__H__", str(H))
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
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24", "-preset", "fast",
            "-af", "acompressor=threshold=-18dB:ratio=3:attack=5:release=50,loudnorm=I=-14:TP=-1.5:LRA=7",
            "-c:a", "aac", "-b:a", "128k", "-t", f"{dur:.3f}", str(cmp4)
        ], check=True)
        clips.append(cmp4)
        print(f"Rendered {idx}/{len(scenes)} ({dur:.2f}s)")
    browser.close()

ct = WORK / "concat.txt"
ct.write_text("\n".join(f"file '{c.resolve()}'" for c in clips), encoding="utf-8")
subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(ct), "-c", "copy", "-movflags", "+faststart", "psychology_video.mp4"], check=True)
print("SUCCESS: psychology_video.mp4 ready!")
