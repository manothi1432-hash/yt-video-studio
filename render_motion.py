import os
import json
import time
import subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright
from google import genai
from google.genai import types

topic = os.environ["TOPIC"].strip()
vtype = os.environ.get("VIDEO_TYPE", "short").strip().lower()
is_long = (vtype == "long")
W, H = (1280, 720) if is_long else (720, 1280)
FPS = 24
N_SCENES = 15 if is_long else 6

WORK = Path("motion_tmp")
AUD_DIR, FRM_DIR, CLIP_DIR = WORK / "audio", WORK / "frames", WORK / "clips"
for d in (AUD_DIR, FRM_DIR, CLIP_DIR):
    d.mkdir(parents=True, exist_ok=True)

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]

prompt = f"""You are a viral minimalist motion-graphics creator (warm cream aesthetic).
Create a {N_SCENES}-scene video on: "{topic}"

Return ONLY valid JSON:
{{
  "scenes": [
    {{
      "headline": "Short 3-5 word title",
      "highlight": "one key word from headline",
      "widget": "battery",
      "metric": "20 MIN",
      "narration": "{'2 clear, engaging US English sentences (180-240 chars)' if is_long else '1-2 punchy US English sentences (130-165 chars)'}"
    }}
  ]
}}
Allowed widget: "battery", "timer", "bars", "card", "mascot" """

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
  body { margin:0; overflow:hidden; background:#faf4eb; font-family:'Georgia', serif; color:#1c1917; }
  canvas { display:block; width:100vw; height:100vh; }
  #cap { position:fixed; left:50%; top:76%; transform:translate(-50%,-50%); text-align:center;
         font-family:'Arial Black', Impact, sans-serif; font-size:40px; font-weight:900; color:#1c1917; width:86%; line-height:1.15; }
  .hi { color:#ea580c; transform:scale(1.1); display:inline-block; }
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

function rCard(x, y, w, h, r, fill, stroke, lw=3) {
  ctx.beginPath(); ctx.roundRect(x, y, w, h, r);
  ctx.fillStyle = fill; ctx.fill();
  if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); }
}

function drawMascot(x, y, s, t) {
  ctx.save();
  const hop = Math.abs(Math.sin(t * 5)) * 12;
  ctx.translate(x, y - hop); ctx.scale(s, s);
  ctx.fillStyle = "rgba(0,0,0,0.08)";
  ctx.beginPath(); ctx.ellipse(0, 52 + hop, 48, 10, 0, 0, Math.PI*2); ctx.fill();
  rCard(-46, -34, 92, 68, 16, "#ea580c", "#1c1917", 4);
  // Legs & Eyes
  ctx.strokeStyle = "#1c1917"; ctx.lineWidth = 6; ctx.lineCap = "round";
  ctx.beginPath(); ctx.moveTo(-20, 34); ctx.lineTo(-22, 50); ctx.moveTo(20, 34); ctx.lineTo(22, 50); ctx.stroke();
  ctx.fillStyle = "#1c1917";
  ctx.fillRect(-20, -10, 10, 16); ctx.fillRect(10, -10, 10, 16);
  ctx.fillStyle = "#fff";
  ctx.fillRect(-18, -8, 4, 5); ctx.fillRect(12, -8, 4, 5);
  ctx.restore();
}

window.renderAt = (t, d) => {
  const p = Math.min(1, t / Math.max(0.1, d));
  const ease = 1 - Math.pow(1 - Math.min(1, p * 3.5), 3);
  ctx.fillStyle = "#faf4eb"; ctx.fillRect(0, 0, W, H);

  // Subtle Paper Grid
  ctx.strokeStyle = "rgba(28,25,23,0.045)"; ctx.lineWidth = 1.5;
  for (let x = 0; x < W; x += 48) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
  for (let y = 0; y < H; y += 48) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }

  // Top Mac-style Pill Header + Headline
  const topY = H * 0.14;
  ctx.save(); ctx.translate(W/2, topY); ctx.scale(0.92 + ease*0.08, 0.92 + ease*0.08);
  ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.font = `900 ${W<H ? 42 : 48}px Arial Black, sans-serif`;
  const hWords = (CFG.headline || "").split(" ");
  const hl = (CFG.highlight || "").toLowerCase();
  const full = hWords.join(" ");
  ctx.fillStyle = "#1c1917";
  ctx.fillText(full, 0, 0);
  if (hl && full.toLowerCase().includes(hl)) {
    ctx.fillStyle = "#ea580c";
    ctx.font = `italic bold ${W<H ? 34 : 38}px Georgia, serif`;
    ctx.fillText(CFG.metric || hl.toUpperCase(), 0, 52);
  }
  ctx.restore();

  // Center Animated UI Widget Card
  const cw = W < H ? W * 0.80 : W * 0.56;
  const ch = W < H ? H * 0.34 : H * 0.44;
  const cx = W/2 - cw/2, cy = H*0.44 - ch/2;
  rCard(cx, cy + (1-ease)*40, cw, ch, 28, "#ffffff", "#e7e5e4", 3);
  // Window Dots
  ["#ef4444","#facc15","#22c55e"].forEach((c, i) => {
    ctx.fillStyle = c; ctx.beginPath(); ctx.arc(cx + 28 + i*22, cy + 26 + (1-ease)*40, 6, 0, Math.PI*2); ctx.fill();
  });

  const wType = CFG.widget || "card";
  const wy = cy + ch * 0.56 + (1-ease)*40;
  if (wType === "battery") {
    const lvl = Math.min(1, p * 1.3);
    rCard(W/2 - 110, wy - 45, 210, 90, 16, "#f5f5f4", "#1c1917", 4);
    rCard(W/2 + 100, wy - 18, 16, 36, 4, "#1c1917", null);
    rCard(W/2 - 100, wy - 35, 190 * lvl, 70, 10, lvl > 0.6 ? "#22c55e" : "#ea580c", null);
  } else if (wType === "timer") {
    ctx.strokeStyle = "#e7e5e4"; ctx.lineWidth = 14;
    ctx.beginPath(); ctx.arc(W/2, wy, 72, 0, Math.PI*2); ctx.stroke();
    ctx.strokeStyle = "#ea580c"; ctx.lineCap = "round";
    ctx.beginPath(); ctx.arc(W/2, wy, 72, -Math.PI/2, -Math.PI/2 + Math.PI*2*p); ctx.stroke();
    ctx.fillStyle = "#1c1917"; ctx.font = "900 32px Arial Black, sans-serif"; ctx.textAlign = "center";
    ctx.fillText(CFG.metric || "1:00", W/2, wy + 10);
  } else if (wType === "bars") {
    [0.45, 0.85, 0.65].forEach((val, i) => {
      const bh = 130 * val * Math.min(1, p * 2);
      rCard(W/2 - 110 + i*85, wy + 60 - bh, 52, bh, 10, i===1 ? "#ea580c" : "#d6d3d1", null);
    });
  } else {
    drawMascot(W/2, wy - 6, W<H ? 1.15 : 1.25, t);
  }

  // Mascot Peek at Bottom-Right on Short/Long
  if (wType !== "mascot") drawMascot(W * 0.82, H * 0.56, 0.65, t);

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
        dur = get_dur(mp3) + 0.12
        frames = int(dur * FPS)

        html = (HTML_TPL
                .replace("__CFG__", json.dumps(sc))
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
subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(ct), "-c", "copy", "-movflags", "+faststart", "motion_video.mp4"], check=True)
print("SUCCESS: motion_video.mp4 ready!")
