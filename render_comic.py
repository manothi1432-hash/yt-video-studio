import os
import sys
import json
import wave
import shutil
import asyncio
import subprocess
import requests
import edge_tts
import imageio_ffmpeg
from gtts import gTTS
from playwright.sync_api import sync_playwright

FFMPEG = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TOPIC = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("TOPIC", "The Man Who Threw Away Eight Thousand Bitcoin in the Trash")).strip()
MODE = (sys.argv[2] if len(sys.argv) > 2 else os.environ.get("MODE", "short")).strip().lower()

FPS = 24
OUT_W, OUT_H = (720, 1280) if MODE == "short" else (1280, 720)

MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
VOICES = ["en-US-AndrewNeural", "en-US-GuyNeural", "en-US-ChristopherNeural", "en-US-BrianNeural"]


def generate_script(topic, mode):
    count = "11" if mode == "short" else "22"
    dur = "55-58 seconds" if mode == "short" else "3-4 minutes"
    prompt = f"""Write a viral English 2D cozy-vector explainer script about: "{topic}"
Target audience: USA. Length: exactly {count} punchy sentences ({dur}).
Rules:
1. Sentence 1 MUST be a 3-second shock hook.
2. Write ALL numbers as spoken words (no digits 0-9 or $/% symbols).
3. Last sentence MUST end with: "Hit subscribe for more!"
4. For each sentence return:
   - "text": sentence
   - "scene": one of ["cozy_desk", "city_night", "office_chart", "vault_shock"]
   - "mood": one of ["calm", "explaining", "shocked", "thinking", "excited"]
   - "keyword": 1-3 uppercase punch words

Return ONLY a valid JSON array. No markdown fences."""

    for model in MODELS:
        if not GEMINI_API_KEY:
            break
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
            r = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=35)
            if r.status_code == 200:
                raw = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                raw = raw.replace("```json", "").replace("```", "").strip()
                data = json.loads(raw)
                if isinstance(data, list) and len(data) >= 3:
                    return data
        except Exception as e:
            print(f"{model} failed: {e}")

    return [
        {"text": f"Imagine throwing away a fortune worth hundreds of millions without even knowing it.", "scene": "cozy_desk", "mood": "shocked", "keyword": "LOST FORTUNE"},
        {"text": "In twenty thirteen, one engineer cleaned his desk and tossed an old hard drive.", "scene": "cozy_desk", "mood": "calm", "keyword": "ONE HARD DRIVE"},
        {"text": "Inside that tiny metal box sat the keys to eight thousand Bitcoin.", "scene": "vault_shock", "mood": "explaining", "keyword": "EIGHT THOUSAND BTC"},
        {"text": "Back then, nobody took digital money seriously, so he forgot all about it.", "scene": "office_chart", "mood": "thinking", "keyword": "FORGOTTEN"},
        {"text": "Years later, the price exploded and his trash turned into generational wealth.", "scene": "city_night", "mood": "excited", "keyword": "SKYROCKETED"},
        {"text": "He rushed to the local landfill only to see mountains of garbage.", "scene": "city_night", "mood": "shocked", "keyword": "TONS OF TRASH"},
        {"text": "He offered the city millions of dollars just for permission to dig.", "scene": "office_chart", "mood": "explaining", "keyword": "MILLIONS OFFERED"},
        {"text": "They said no every single time, fearing toxic leaks and environmental damage.", "scene": "vault_shock", "mood": "thinking", "keyword": "REJECTED"},
        {"text": "Even today, that hard drive sits buried beneath layers of dirt and steel.", "scene": "cozy_desk", "mood": "calm", "keyword": "STILL BURIED"},
        {"text": "One spring cleaning mistake became the most expensive error in modern history.", "scene": "vault_shock", "mood": "shocked", "keyword": "COSTLY MISTAKE"},
        {"text": "Hit subscribe for more!", "scene": "cozy_desk", "mood": "excited", "keyword": "SUBSCRIBE!"},
    ]


async def _save_edge(text, voice, out_mp3):
    await edge_tts.Communicate(text, voice).save(out_mp3)


def make_tts(text, out_wav):
    raw_mp3 = out_wav.replace(".wav", "_raw.mp3")
    ok = False
    for v in VOICES:
        try:
            asyncio.run(_save_edge(text, v, raw_mp3))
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


HTML_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body { overflow: hidden; background: #1e1829; font-family: Arial, sans-serif; }
  canvas { display: block; width: 100vw; height: 100vh; }
  #kw-box {
    position: absolute; top: 8%; left: 50%; transform: translateX(-50%);
    background: #ffd166; color: #1d1628; padding: 10px 24px;
    border: 4px solid #1d1628; border-radius: 14px;
    box-shadow: 6px 6px 0px #1d1628;
    font-size: 30px; font-weight: 900; letter-spacing: 1px;
    white-space: nowrap; z-index: 20;
  }
  #sub-box {
    position: absolute; bottom: 10%; left: 6%; width: 88%;
    text-align: center; z-index: 20;
  }
  #sub-text {
    display: inline-block; background: rgba(18,14,26,0.88);
    color: #fff; padding: 14px 22px; border-radius: 16px;
    font-size: 28px; font-weight: 900; line-height: 1.35;
    border: 2px solid rgba(255,255,255,0.18);
  }
  .hl { color: #ffd166; }
</style>
</head>
<body>
<div id="kw-box">LOADING</div>
<canvas id="c" width="__W__" height="__H__"></canvas>
<div id="sub-box"><span id="sub-text"></span></div>
<script>
const W = __W__, H = __H__, SHOW_SUB = __SHOW_SUB__;
if (!SHOW_SUB) document.getElementById('sub-box').style.display = 'none';
const canvas = document.getElementById('c');
const ctx = canvas.getContext('2d');

function drawSceneBg(scene, t) {
  // Wall & Floor split
  const wallH = H * 0.54;
  if (scene === 'vault_shock') {
    ctx.fillStyle = '#3b1d2a'; ctx.fillRect(0, 0, W, wallH);
    ctx.fillStyle = '#2b4c59'; ctx.fillRect(0, wallH, W, H - wallH);
  } else if (scene === 'office_chart') {
    ctx.fillStyle = '#2d3250'; ctx.fillRect(0, 0, W, wallH);
    ctx.fillStyle = '#3c6e71'; ctx.fillRect(0, wallH, W, H - wallH);
  } else if (scene === 'city_night') {
    ctx.fillStyle = '#181d31'; ctx.fillRect(0, 0, W, wallH);
    ctx.fillStyle = '#253b47'; ctx.fillRect(0, wallH, W, H - wallH);
  } else {
    // Cozy Desk Room (matches reference purple wall + teal lower wall!)
    ctx.fillStyle = '#4e3352'; ctx.fillRect(0, 0, W, wallH);
    ctx.fillStyle = '#489399'; ctx.fillRect(0, wallH, W, H - wallH);
  }

  // Night Window with City Skyline & Twinkling Stars
  const winX = W * 0.08, winY = H * 0.16, winW = W * 0.52, winH = H * 0.30;
  ctx.fillStyle = '#241b35';
  ctx.fillRect(winX, winY, winW, winH);
  ctx.strokeStyle = '#2b213a'; ctx.lineWidth = 6;
  ctx.strokeRect(winX, winY, winW, winH);

  // Twinkling stars
  ctx.fillStyle = '#ffe5a3';
  for (let i = 0; i < 12; i++) {
    const sx = winX + ((i * 73 + 20) % (winW - 20));
    const sy = winY + ((i * 41 + 15) % (winH * 0.55));
    const r = 1.5 + Math.sin(t * 3 + i) * 1.2;
    ctx.beginPath(); ctx.arc(sx, sy, Math.max(0.8, r), 0, Math.PI * 2); ctx.fill();
  }

  // City Silhouette inside Window
  ctx.fillStyle = '#150f21';
  const bHeights = [0.35, 0.52, 0.42, 0.65, 0.48, 0.38];
  const bw = winW / bHeights.length;
  bHeights.forEach((bh, idx) => {
    const h = winH * bh;
    ctx.fillRect(winX + idx * bw + 2, winY + winH - h, bw - 4, h);
  });

  // Warm Curtains
  ctx.fillStyle = '#d96b43';
  ctx.fillRect(winX - 18, winY - 10, 32, winH + 20);
  ctx.fillRect(winX + winW - 14, winY - 10, 32, winH + 20);

  // Wall Clock (top right)
  const clkX = W * 0.80, clkY = H * 0.22;
  ctx.fillStyle = '#fff8e7';
  ctx.beginPath(); ctx.arc(clkX, clkY, 44, 0, Math.PI * 2); ctx.fill();
  ctx.strokeStyle = '#2b213a'; ctx.lineWidth = 6; ctx.stroke();
  ctx.beginPath(); ctx.moveTo(clkX, clkY); ctx.lineTo(clkX, clkY - 24); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(clkX, clkY); ctx.lineTo(clkX + 18, clkY + 8); ctx.stroke();

  // Office Chart extra prop
  if (scene === 'office_chart') {
    const cx = W * 0.68, cy = H * 0.30;
    ctx.fillStyle = '#fff8e7';
    ctx.fillRect(cx, cy, 150, 100);
    ctx.strokeStyle = '#2b213a'; ctx.lineWidth = 5; ctx.strokeRect(cx, cy, 150, 100);
    ctx.strokeStyle = '#10b981'; ctx.lineWidth = 6;
    ctx.beginPath(); ctx.moveTo(cx + 20, cy + 80); ctx.lineTo(cx + 60, cy + 50); ctx.lineTo(cx + 95, cy + 62); ctx.lineTo(cx + 130, cy + 20); ctx.stroke();
  }
}

function drawCharacterAndDesk(scene, mood, t) {
  const cx = W * 0.46;
  const deskY = H * 0.66;
  const breathe = Math.sin(t * 3.5) * 4;

  // Coral-Orange Hoodie Torso
  ctx.lineWidth = 5;
  ctx.strokeStyle = '#2b213a';
  ctx.fillStyle = '#ff7b54';
  ctx.beginPath();
  ctx.roundRect(cx - 72, deskY - 145 + breathe, 144, 155, 28);
  ctx.fill(); ctx.stroke();

  // Hoodie Collar & Hood behind neck
  ctx.fillStyle = '#e8623d';
  ctx.beginPath();
  ctx.ellipse(cx, deskY - 148 + breathe, 54, 24, 0, 0, Math.PI * 2);
  ctx.fill(); ctx.stroke();

  // Hoodie Pocket
  ctx.strokeStyle = '#d9532f'; ctx.lineWidth = 3;
  ctx.strokeRect(cx - 42, deskY - 55 + breathe, 84, 38);

  // Left Arm (Resting or Gesturing)
  ctx.strokeStyle = '#2b213a'; ctx.lineWidth = 5; ctx.fillStyle = '#ff7b54';
  ctx.beginPath();
  if (mood === 'excited' || mood === 'shocked') {
    ctx.roundRect(cx - 115, deskY - 175 + breathe, 34, 95, 16);
  } else {
    ctx.roundRect(cx - 98, deskY - 125 + breathe, 34, 110, 16);
  }
  ctx.fill(); ctx.stroke();

  // Right Arm (Bent toward laptop)
  ctx.beginPath();
  const armWave = mood === 'explaining' ? Math.sin(t * 7) * 12 : 0;
  ctx.moveTo(cx + 55, deskY - 120 + breathe);
  ctx.lineTo(cx + 105, deskY - 75 + breathe + armWave);
  ctx.lineTo(cx + 95, deskY - 10 + breathe);
  ctx.lineWidth = 28; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  ctx.strokeStyle = '#ff7b54'; ctx.stroke();

  // Cream-White Round Cartoon Head
  const hy = deskY - 210 + breathe;
  ctx.fillStyle = '#fff8e7';
  ctx.strokeStyle = '#2b213a'; ctx.lineWidth = 5;
  ctx.beginPath(); ctx.arc(cx, hy, 64, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

  // Blinking Eyes
  const blink = (Math.floor(t * 24) % 72) < 3;
  ctx.fillStyle = '#1e1829';
  if (blink) {
    ctx.lineWidth = 4;
    ctx.beginPath(); ctx.moveTo(cx - 28, hy - 8); ctx.lineTo(cx - 12, hy - 8); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx + 12, hy - 8); ctx.lineTo(cx + 28, hy - 8); ctx.stroke();
  } else {
    const er = mood === 'shocked' ? 8 : 6;
    ctx.beginPath(); ctx.arc(cx - 20, hy - 8, er, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.arc(cx + 20, hy - 8, er, 0, Math.PI * 2); ctx.fill();
  }

  // Eyebrows
  ctx.lineWidth = 4; ctx.strokeStyle = '#1e1829';
  if (mood === 'thinking') {
    ctx.beginPath(); ctx.moveTo(cx - 32, hy - 26); ctx.lineTo(cx - 10, hy - 22); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx + 10, hy - 28); ctx.lineTo(cx + 32, hy - 28); ctx.stroke();
  } else if (mood === 'shocked') {
    ctx.beginPath(); ctx.moveTo(cx - 32, hy - 30); ctx.lineTo(cx - 10, hy - 34); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx + 10, hy - 34); ctx.lineTo(cx + 32, hy - 30); ctx.stroke();
  } else {
    ctx.beginPath(); ctx.moveTo(cx - 32, hy - 24); ctx.lineTo(cx - 10, hy - 24); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx + 10, hy - 24); ctx.lineTo(cx + 32, hy - 24); ctx.stroke();
  }

  // Lip-Sync Mouth
  const talking = Math.floor(t * 12) % 2 === 0;
  ctx.fillStyle = '#1e1829';
  if (mood === 'shocked') {
    ctx.beginPath(); ctx.ellipse(cx, hy + 22, 10, 14, 0, 0, Math.PI * 2); ctx.fill();
  } else if (talking) {
    ctx.beginPath(); ctx.ellipse(cx, hy + 20, 14, 8, 0, 0, Math.PI); ctx.fill();
  } else {
    ctx.beginPath(); ctx.arc(cx, hy + 14, 16, 0.2, Math.PI - 0.2); ctx.stroke();
  }

  // Wooden Desk
  ctx.fillStyle = '#9c522b';
  ctx.strokeStyle = '#2b213a'; ctx.lineWidth = 5;
  ctx.fillRect(W * 0.08, deskY, W * 0.84, 24);
  ctx.strokeRect(W * 0.08, deskY, W * 0.84, 24);
  ctx.fillStyle = '#7b3e1d';
  ctx.fillRect(W * 0.12, deskY + 24, W * 0.76, H - deskY);
  ctx.strokeRect(W * 0.12, deskY + 24, W * 0.76, H - deskY);

  // Silver Laptop on Desk + Translucent Light Cone onto Face!
  const lx = cx + 110, ly = deskY - 12;
  ctx.fillStyle = '#cbd5e1';
  ctx.fillRect(lx - 20, ly, 110, 12);
  ctx.strokeRect(lx - 20, ly, 110, 12);
  // Laptop Screen tilted
  ctx.beginPath();
  ctx.moveTo(lx + 80, ly);
  ctx.lineTo(lx + 96, ly - 95);
  ctx.lineTo(lx + 106, ly - 95);
  ctx.lineTo(lx + 90, ly);
  ctx.closePath();
  ctx.fill(); ctx.stroke();

  // Translucent Light Cone (Signature Effect!)
  const coneGrad = ctx.createLinearGradient(lx + 88, ly - 50, cx + 20, hy);
  coneGrad.addColorStop(0, 'rgba(255, 245, 200, 0.34)');
  coneGrad.addColorStop(1, 'rgba(255, 245, 200, 0.0)');
  ctx.fillStyle = coneGrad;
  ctx.beginPath();
  ctx.moveTo(lx + 94, ly - 92);
  ctx.lineTo(cx + 35, hy - 45);
  ctx.lineTo(cx + 35, hy + 45);
  ctx.lineTo(lx + 82, ly - 4);
  ctx.closePath();
  ctx.fill();
}

window.renderState = function(t, progress, camType, scene, mood, keyword, subText) {
  document.getElementById('kw-box').innerText = keyword || '';
  if (SHOW_SUB && subText) {
    const words = subText.trim().split(/\\s+/);
    const activeIdx = Math.min(words.length - 1, Math.floor(progress * words.length));
    document.getElementById('sub-text').innerHTML = words.map((w, idx) => idx === activeIdx ? `<span class="hl">${w}</span>` : w).join(' ');
  }

  ctx.save();
  ctx.clearRect(0, 0, W, H);

  // Smooth Ease-In-Out Camera Zoom & Pan
  const e = 0.5 - 0.5 * Math.cos(Math.PI * progress);
  let zoom = 1.0, ox = 0, oy = 0;
  if (camType === 0) { zoom = 1.0 + 0.10 * e; }
  else if (camType === 1) { zoom = 1.10 - 0.10 * e; }
  else if (camType === 2) { zoom = 1.08; ox = -22 + 44 * e; }
  else { zoom = 1.08; ox = 22 - 44 * e; }

  ctx.translate(W / 2 + ox, H / 2 + oy);
  ctx.scale(zoom, zoom);
  ctx.translate(-W / 2, -H / 2);

  drawSceneBg(scene, t);
  drawCharacterAndDesk(scene, mood, t);
  ctx.restore();
};
</script>
</body>
</html>
"""


def main():
    work_dir = "comic_work"
    frames_dir = os.path.join(work_dir, "frames")
    if os.path.exists(work_dir):
        shutil.rmtree(work_dir)
    os.makedirs(frames_dir, exist_ok=True)

    script = generate_script(TOPIC, MODE)
    wav_files, durations = [], []
    for i, item in enumerate(script):
        wav = os.path.join(work_dir, f"s_{i:02d}.wav")
        dur = make_tts(item["text"], wav)
        wav_files.append(wav)
        durations.append(dur)

    concat_txt = os.path.join(work_dir, "concat.txt")
    with open(concat_txt, "w") as f:
        for wf in wav_files:
            f.write(f"file '{os.path.abspath(wf)}'\n")
    full_wav = os.path.join(work_dir, "full.wav")
    subprocess.run(
        [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", full_wav],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )

    html_path = os.path.abspath(os.path.join(work_dir, "scene.html"))
    html_code = (
        HTML_TEMPLATE
        .replace("__W__", str(OUT_W))
        .replace("__H__", str(OUT_H))
        .replace("__SHOW_SUB__", "true" if MODE == "short" else "false")
    )
    with open(html_path, "w") as f:
        f.write(html_code)

    frame_idx = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": OUT_W, "height": OUT_H})
        page.goto(f"file://{html_path}")
        page.wait_for_function("typeof window.renderState === 'function'")

        for s_idx, (item, dur) in enumerate(zip(script, durations)):
            n_frames = max(1, int(round(dur * FPS)))
            cam_type = s_idx % 4
            for f in range(n_frames):
                progress = f / max(1, n_frames - 1)
                t = frame_idx / FPS
                page.evaluate(
                    "([t, p, c, sc, m, k, s]) => window.renderState(t, p, c, sc, m, k, s)",
                    [t, progress, cam_type, item.get("scene", "cozy_desk"), item.get("mood", "calm"), item.get("keyword", ""), item["text"]],
                )
                page.screenshot(path=os.path.join(frames_dir, f"frame_{frame_idx:05d}.png"))
                frame_idx += 1
        browser.close()

    out_mp4 = "final_comic_video.mp4"
    subprocess.run([
        FFMPEG, "-y", "-framerate", str(FPS),
        "-i", os.path.join(frames_dir, "frame_%05d.png"),
        "-i", full_wav,
        "-c:v", "libx264", "-preset", "slow", "-crf", "30", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", "-shortest",
        out_mp4,
    ], check=True)
    print(f"DONE: {out_mp4} ({os.path.getsize(out_mp4)/(1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
