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
TOPIC = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("TOPIC", "Why Yahoo Refused to Buy Google for One Million")).strip()
MODE = (sys.argv[2] if len(sys.argv) > 2 else os.environ.get("MODE", "short")).strip().lower()

FPS = 24
OUT_W, OUT_H = (720, 1280) if MODE == "short" else (1280, 720)

MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
VOICES = ["en-US-AndrewNeural", "en-US-GuyNeural", "en-US-ChristopherNeural", "en-US-BrianNeural"]


def generate_script(topic, mode):
    count = "11" if mode == "short" else "22"
    dur = "55-58 seconds" if mode == "short" else "3-4 minutes"
    prompt = f"""Write a viral English 2D cozy-vector + motion-graphics explainer script about: "{topic}"
Target audience: USA. Length: exactly {count} punchy sentences ({dur}).
Rules:
1. Sentence 1 MUST be a 3-second shock hook.
2. Write ALL numbers as spoken words in "text" (no digits 0-9 or $/% in "text").
3. Last sentence MUST end with: "Hit subscribe for more!"
4. Mix ALL 5 visual scene types across the story for maximum motion & acting:
   - "cozy_desk": character at laptop with glowing screen
   - "terminal_ui": scrolling code/data screen with a pop-up badge (e.g. "OFFER REJECTED", "BLOCK FOUND", "SYSTEM ERROR")
   - "counter_screen": animated big number counting up (e.g. $0 -> $1,000,000 or 0 -> 8,000)
   - "office_chart": character with animated rising/crashing chart behind him
   - "laptop_smoke": character looking sad/shocked as smoke pours out of the laptop!

For each sentence return JSON object:
- "text": spoken sentence
- "scene": one of ["cozy_desk", "terminal_ui", "counter_screen", "office_chart", "laptop_smoke"]
- "mood": one of ["calm", "sad", "shocked", "thinking", "excited"]
- "keyword": 1-3 uppercase punch words for badge/header
- "terminal_label": short status label like "LOADING...", "MINING...", "VALUATION...", "ANALYZING..."
- "icon": one character symbol matching the topic, like "$", "₿", "!", "★", "⚡"
- "counter_prefix": "$" or ""
- "counter_end": integer (e.g., 1000000 or 8000 if scene is counter_screen, else 0)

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
        {"text": f"You will not believe the crazy mistake behind {topic}.", "scene": "cozy_desk", "mood": "shocked", "keyword": "BIG MISTAKE", "terminal_label": "SCANNING...", "icon": "$", "counter_prefix": "$", "counter_end": 0},
        {"text": "Back then, an entire empire could have been bought for pocket change.", "scene": "counter_screen", "mood": "calm", "keyword": "STARTING PRICE", "terminal_label": "LOADING...", "icon": "$", "counter_prefix": "$", "counter_end": 1000000},
        {"text": "Lines of data flashed across the screen showing massive potential.", "scene": "terminal_ui", "mood": "excited", "keyword": "OPPORTUNITY", "terminal_label": "ANALYZING...", "icon": "⚡", "counter_prefix": "", "counter_end": 0},
        {"text": "Yet the executives laughed and pushed the offer straight off the desk.", "scene": "cozy_desk", "mood": "thinking", "keyword": "REJECTED", "terminal_label": "STATUS...", "icon": "!", "counter_prefix": "", "counter_end": 0},
        {"text": "Before long, their own system began breaking down under pressure.", "scene": "laptop_smoke", "mood": "sad", "keyword": "SYSTEM CRASH", "terminal_label": "ERROR...", "icon": "!", "counter_prefix": "", "counter_end": 0},
        {"text": "Meanwhile, that tiny underdog exploded vertically on every single chart.", "scene": "office_chart", "mood": "excited", "keyword": "SKYROCKETED", "terminal_label": "GROWTH...", "icon": "$", "counter_prefix": "$", "counter_end": 0},
        {"text": "Within just a few years, the missed value climbed into the billions.", "scene": "counter_screen", "mood": "shocked", "keyword": "MISSED VALUE", "terminal_label": "VALUATION...", "icon": "$", "counter_prefix": "$", "counter_end": 3000000000},
        {"text": "They realized too late that the future had slipped right through their fingers.", "scene": "laptop_smoke", "mood": "sad", "keyword": "TOO LATE", "terminal_label": "WARNING...", "icon": "!", "counter_prefix": "", "counter_end": 0},
        {"text": "Today, business schools still study this disaster as a cautionary tale.", "scene": "office_chart", "mood": "thinking", "keyword": "CASE STUDY", "terminal_label": "REPORT...", "icon": "★", "counter_prefix": "", "counter_end": 0},
        {"text": "One bad decision changed tech history forever.", "scene": "cozy_desk", "mood": "shocked", "keyword": "HISTORY CHANGED", "terminal_label": "FINAL...", "icon": "$", "counter_prefix": "", "counter_end": 0},
        {"text": "Hit subscribe for more!", "scene": "cozy_desk", "mood": "excited", "keyword": "SUBSCRIBE!", "terminal_label": "DONE", "icon": "★", "counter_prefix": "", "counter_end": 0},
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
  body { overflow: hidden; background: #14111d; font-family: Arial, sans-serif; }
  canvas { display: block; width: 100vw; height: 100vh; }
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
<canvas id="c" width="__W__" height="__H__"></canvas>
<div id="sub-box"><span id="sub-text"></span></div>
<script>
const W = __W__, H = __H__, SHOW_SUB = __SHOW_SUB__;
if (!SHOW_SUB) document.getElementById('sub-box').style.display = 'none';
const canvas = document.getElementById('c');
const ctx = canvas.getContext('2d');

const HEX_LINES = [
  "90816c6f8b3c3f8a750132450539ed8be6a0858a",
  "379948b55d94b53139944e4f58764378b9435789",
  "b60b2531cc5f01204628d1e48870f42d41cd9617",
  "9c84b959a900a94095838823c42a3fc93059954",
  "e09996d544f6eb8b347a9fe85b4c2d8a05d198a3",
  "2a3b79448b5d2134ec5a5b33290b6d11f2aa917c",
  "8e55b525a155fe6d323e5563557a8858b2564e7",
  "f891087822e1ed4035b58c6256ca4f9d5c4287a2"
];

function drawTerminalScreen(scene, progress, t, keyword, termLabel, icon, prefix, counterEnd) {
  ctx.fillStyle = '#221426';
  ctx.fillRect(0, 0, W, H);

  const bx = W * 0.06, by = H * 0.24, bw = W * 0.88, bh = H * 0.44;
  const grad = ctx.createLinearGradient(bx, by, bx, by + bh);
  grad.addColorStop(0, '#16202a');
  grad.addColorStop(1, '#10141d');
  ctx.fillStyle = grad;
  ctx.beginPath(); ctx.roundRect(bx, by, bw, bh, 24); ctx.fill();
  ctx.strokeStyle = '#4e3352'; ctx.lineWidth = 8; ctx.stroke();

  ctx.save();
  ctx.beginPath(); ctx.roundRect(bx + 8, by + 8, bw - 16, bh - 16, 20); ctx.clip();
  ctx.font = 'bold 20px monospace';
  ctx.fillStyle = 'rgba(220, 175, 110, 0.28)';
  const scrollY = (t * 45) % 34;
  for (let i = 0; i < 16; i++) {
    const ln = HEX_LINES[i % HEX_LINES.length];
    ctx.fillText(ln + ln, bx + 20, by + 35 + i * 32 - scrollY);
  }
  ctx.restore();

  if (scene === 'terminal_ui') {
    ctx.fillStyle = '#e5e7eb';
    ctx.font = 'bold 24px monospace';
    ctx.fillText(termLabel || 'PROCESSING...', bx + 30, by + 48);

    const pop = Math.min(1, progress * 3);
    const pw = Math.min(bw * 0.85, 360) * pop, ph = 84 * pop;
    const px = W / 2 - pw / 2, py = by + bh / 2 - ph / 2;
    ctx.fillStyle = '#18181b';
    ctx.beginPath(); ctx.roundRect(px, py, pw, ph, 16); ctx.fill();
    ctx.strokeStyle = '#f59e0b'; ctx.lineWidth = 4; ctx.stroke();
    if (pop > 0.6) {
      ctx.fillStyle = '#ffffff';
      ctx.font = 'bold 30px Arial';
      ctx.textAlign = 'center';
      ctx.fillText(keyword || 'ALERT', W / 2, by + bh / 2 + 10);
      ctx.textAlign = 'left';
    }
  } else {
    ctx.fillStyle = '#9ca3af';
    ctx.font = 'bold 28px Arial';
    ctx.textAlign = 'center';
    ctx.fillText(keyword || 'VALUE', W / 2, by + bh * 0.28);

    ctx.fillStyle = '#f59e0b';
    ctx.font = '900 100px Arial';
    ctx.fillText(icon || '$', W * 0.22, by + bh * 0.66);

    const e = 1 - Math.pow(1 - progress, 3);
    const val = counterEnd > 0 ? (prefix || '') + Math.floor(counterEnd * e).toLocaleString() : (prefix || '$') + '0.00';
    ctx.fillStyle = '#ffffff';
    ctx.font = val.length > 9 ? '900 54px Arial' : '900 72px Arial';
    ctx.fillText(val, W * 0.60, by + bh * 0.64);
    ctx.textAlign = 'left';
  }
}

function drawCozyRoom(scene, mood, progress, t) {
  const wallH = H * 0.54;
  ctx.fillStyle = '#4e3352'; ctx.fillRect(0, 0, W, wallH);
  ctx.fillStyle = '#489399'; ctx.fillRect(0, wallH, W, H - wallH);

  const winX = W * 0.08, winY = H * 0.16, winW = W * 0.52, winH = H * 0.30;
  ctx.fillStyle = '#241b35'; ctx.fillRect(winX, winY, winW, winH);
  ctx.strokeStyle = '#2b213a'; ctx.lineWidth = 6; ctx.strokeRect(winX, winY, winW, winH);

  ctx.fillStyle = '#ffe5a3';
  for (let i = 0; i < 10; i++) {
    const sx = winX + ((i * 73 + 20) % (winW - 20));
    const sy = winY + ((i * 41 + 15) % (winH * 0.55));
    ctx.beginPath(); ctx.arc(sx, sy, 2, 0, Math.PI * 2); ctx.fill();
  }
  ctx.fillStyle = '#150f21';
  [0.35, 0.52, 0.42, 0.65, 0.48].forEach((bh, idx) => {
    const bw = winW / 5;
    ctx.fillRect(winX + idx * bw + 2, winY + winH - winH * bh, bw - 4, winH * bh);
  });

  ctx.fillStyle = '#d96b43';
  ctx.fillRect(winX - 18, winY - 10, 32, winH + 20);
  ctx.fillRect(winX + winW - 14, winY - 10, 32, winH + 20);

  const clkX = W * 0.80, clkY = H * 0.22;
  ctx.fillStyle = '#fff8e7';
  ctx.beginPath(); ctx.arc(clkX, clkY, 44, 0, Math.PI * 2); ctx.fill();
  ctx.strokeStyle = '#2b213a'; ctx.lineWidth = 6; ctx.stroke();
  ctx.beginPath(); ctx.moveTo(clkX, clkY); ctx.lineTo(clkX, clkY - 24); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(clkX, clkY); ctx.lineTo(clkX + 18, clkY + 8); ctx.stroke();

  if (scene === 'office_chart') {
    const cx = W * 0.58, cy = H * 0.24;
    ctx.fillStyle = '#fff8e7'; ctx.fillRect(cx, cy, 200, 130);
    ctx.strokeStyle = '#2b213a'; ctx.lineWidth = 5; ctx.strokeRect(cx, cy, 200, 130);
    ctx.strokeStyle = '#10b981'; ctx.lineWidth = 7;
    ctx.beginPath();
    ctx.moveTo(cx + 20, cy + 105);
    ctx.lineTo(cx + 20 + 160 * Math.min(1, progress * 1.4), cy + 105 - 85 * Math.min(1, progress * 1.4));
    ctx.stroke();
  }

  const cx = W * 0.45, deskY = H * 0.66;
  const breathe = Math.sin(t * 3.5) * 4;
  ctx.lineWidth = 5; ctx.strokeStyle = '#2b213a';

  ctx.fillStyle = '#ff7b54';
  ctx.beginPath(); ctx.roundRect(cx - 72, deskY - 145 + breathe, 144, 155, 28); ctx.fill(); ctx.stroke();
  ctx.fillStyle = '#e8623d';
  ctx.beginPath(); ctx.ellipse(cx, deskY - 148 + breathe, 54, 24, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

  const hy = deskY - 210 + breathe;
  ctx.fillStyle = '#fff8e7';
  ctx.beginPath(); ctx.arc(cx, hy, 64, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

  const blink = (Math.floor(t * 24) % 72) < 3;
  ctx.fillStyle = '#1e1829';
  if (blink) {
    ctx.beginPath(); ctx.moveTo(cx - 28, hy - 8); ctx.lineTo(cx - 12, hy - 8); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx + 12, hy - 8); ctx.lineTo(cx + 28, hy - 8); ctx.stroke();
  } else {
    ctx.beginPath(); ctx.arc(cx - 20, hy - 8, 6, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.arc(cx + 20, hy - 8, 6, 0, Math.PI * 2); ctx.fill();
  }

  ctx.lineWidth = 4; ctx.strokeStyle = '#1e1829';
  if (mood === 'sad') {
    ctx.beginPath(); ctx.moveTo(cx - 32, hy - 20); ctx.lineTo(cx - 12, hy - 28); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx + 12, hy - 28); ctx.lineTo(cx + 32, hy - 20); ctx.stroke();
    ctx.beginPath(); ctx.arc(cx, hy + 28, 15, Math.PI + 0.3, -0.3); ctx.stroke();
  } else if (mood === 'shocked') {
    ctx.beginPath(); ctx.moveTo(cx - 32, hy - 28); ctx.lineTo(cx - 12, hy - 32); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx + 12, hy - 32); ctx.lineTo(cx + 32, hy - 28); ctx.stroke();
    ctx.beginPath(); ctx.ellipse(cx, hy + 22, 10, 14, 0, 0, Math.PI * 2); ctx.fill();
  } else {
    ctx.beginPath(); ctx.moveTo(cx - 32, hy - 24); ctx.lineTo(cx - 12, hy - 24); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx + 12, hy - 24); ctx.lineTo(cx + 32, hy - 24); ctx.stroke();
    ctx.beginPath(); ctx.arc(cx, hy + 14, 14, 0.2, Math.PI - 0.2); ctx.stroke();
  }

  ctx.fillStyle = '#9c522b'; ctx.strokeStyle = '#2b213a'; ctx.lineWidth = 5;
  ctx.fillRect(W * 0.08, deskY, W * 0.84, 24); ctx.strokeRect(W * 0.08, deskY, W * 0.84, 24);
  ctx.fillStyle = '#7b3e1d';
  ctx.fillRect(W * 0.12, deskY + 24, W * 0.76, H - deskY); ctx.strokeRect(W * 0.12, deskY + 24, W * 0.76, H - deskY);

  const lx = cx + 100, ly = deskY - 12;
  ctx.fillStyle = '#cbd5e1';
  ctx.fillRect(lx - 15, ly, 105, 12); ctx.strokeRect(lx - 15, ly, 105, 12);
  ctx.beginPath();
  ctx.moveTo(lx + 80, ly); ctx.lineTo(lx + 96, ly - 95); ctx.lineTo(lx + 106, ly - 95); ctx.lineTo(lx + 90, ly);
  ctx.closePath(); ctx.fill(); ctx.stroke();

  if (scene === 'laptop_smoke') {
    for (let s = 0; s < 5; s++) {
      const sp = ((t * 0.9 + s * 0.2) % 1);
      const sx = lx + 92 + Math.sin(t * 4 + s) * 14;
      const sy = ly - 105 - sp * 110;
      const sr = 12 + sp * 22;
      ctx.fillStyle = `rgba(210, 215, 225, ${(1 - sp) * 0.65})`;
      ctx.beginPath(); ctx.arc(sx, sy, sr, 0, Math.PI * 2); ctx.fill();
    }
  } else {
    const cg = ctx.createLinearGradient(lx + 88, ly - 50, cx + 20, hy);
    cg.addColorStop(0, 'rgba(255, 245, 200, 0.34)');
    cg.addColorStop(1, 'rgba(255, 245, 200, 0.0)');
    ctx.fillStyle = cg;
    ctx.beginPath();
    ctx.moveTo(lx + 94, ly - 92); ctx.lineTo(cx + 35, hy - 45);
    ctx.lineTo(cx + 35, hy + 45); ctx.lineTo(lx + 82, ly - 4);
    ctx.closePath(); ctx.fill();
  }
}

window.renderState = function(t, progress, camType, scene, mood, keyword, termLabel, icon, prefix, counterEnd, subText) {
  if (SHOW_SUB && subText) {
    const words = subText.trim().split(/\\s+/);
    const activeIdx = Math.min(words.length - 1, Math.floor(progress * words.length));
    document.getElementById('sub-text').innerHTML = words.map((w, idx) => idx === activeIdx ? `<span class="hl">${w}</span>` : w).join(' ');
  }

  ctx.save();
  ctx.clearRect(0, 0, W, H);

  const e = 0.5 - 0.5 * Math.cos(Math.PI * progress);
  let zoom = 1.0, ox = 0;
  if (camType === 0) zoom = 1.0 + 0.14 * e;
  else if (camType === 1) zoom = 1.14 - 0.12 * e;
  else if (camType === 2) { zoom = 1.08; ox = -24 + 48 * e; }
  else { zoom = 1.08; ox = 24 - 48 * e; }

  ctx.translate(W / 2 + ox, H / 2);
  ctx.scale(zoom, zoom);
  ctx.translate(-W / 2, -H / 2);

  if (scene === 'terminal_ui' || scene === 'counter_screen') {
    drawTerminalScreen(scene, progress, t, keyword, termLabel, icon, prefix, counterEnd);
  } else {
    drawCozyRoom(scene, mood, progress, t);
  }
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
                    "([t, p, c, sc, m, k, tl, ic, pf, ce, s]) => window.renderState(t, p, c, sc, m, k, tl, ic, pf, ce, s)",
                    [
                        t, progress, cam_type,
                        item.get("scene", "cozy_desk"),
                        item.get("mood", "calm"),
                        item.get("keyword", ""),
                        item.get("terminal_label", "PROCESSING..."),
                        item.get("icon", "$"),
                        item.get("counter_prefix", "$"),
                        int(item.get("counter_end", 0)),
                        item["text"],
                    ],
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
