import os
import re
import json
import math
import asyncio
import subprocess
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
TOPIC = os.environ.get("TOPIC", "The Mystery of D.B. Cooper Who Vanished Mid-Air").strip()
MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]

W, H, FPS = 720, 1280, 24
OUT_MP4 = Path("stickman_film_output.mp4")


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
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            last_err = e
            print(f"Model {m} failed: {e}")
    raise RuntimeError(f"All Gemini models failed: {last_err}")


def generate_mystery_story(topic: str) -> dict:
    prompt = f"""Write a 55-second cinematic mystery / dark psychology YouTube Shorts script for a US audience on: "{topic}"
Return ONLY valid JSON (no markdown fences) with this exact structure:
{{
  "scenes": [
    {{
      "narration": "Suspenseful spoken sentence(s) for this scene. Spell out ALL numbers and years in words (e.g. nineteen seventy one, two hundred thousand).",
      "visual_brief": "Cinematic stickman mystery scene description: setting, lighting (moonlight/amber lamp/neon/fog), stickman pose & action, specific props."
    }}
  ]
}}
Rules:
- Exactly 7 scenes, ~55 seconds total (~130-140 spoken words total).
- Scene 1 must hook the viewer in 1 chilling sentence.
- Scene 7 must end with the exact words: Hit subscribe for more!"""
    raw = call_gemini(prompt).strip()
    raw = re.sub(r"^```json\s*|^```\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
    return json.loads(raw)


def generate_stickman_js(topic: str, scenes: list) -> str:
    scenes_desc = "\n".join(
        f"Scene {i} ({s['t0']:.2f}s to {s['t1']:.2f}s): {s['visual_brief']}"
        for i, s in enumerate(scenes)
    )
    prompt = f"""You are a cinematic 2D Stickman Mystery animator.
Write ONLY JavaScript code defining `function drawStickmanScene(ctx, sceneIdx, p, t, W, H)` for: "{topic}".
Here are the 7 unique scenes (`sceneIdx` 0..6, `p` 0.0..1.0 scene progress, `t` total seconds, `W=720`, `H=1280`):
{scenes_desc}

STRICT RULES:
1. Every sceneIdx (0..6) MUST draw a completely unique setting & action matching that scene's visual_brief (NO repeating the same street/cafe/door!).
2. Style: Dark atmospheric mystery (#070a12 to #141b2d gradients), dramatic spotlights/moonlight/amber glows, articulated expressive Stickman figures (circle head, expressive eyes/eyebrows or dramatic silhouette, animated limbs/walking/pointing/reacting, optional coat/hat/props), fog/dust/rain particles.
3. Keep all main visuals between y=130 and y=910 so bottom captions (y=960..1150) stay clear.
4. Smooth ease-out transitions with `p` and continuous motion with `t` (breathing, walking, flickering lights, moving camera zoom/pan, pulsing clues).
5. Use only standard Canvas 2D API (`ctx.fillRect`, `ctx.arc`, `ctx.lineTo`, `ctx.roundRect`, `ctx.fillText`, `ctx.createRadialGradient`, etc.). No external assets.
6. Return ONLY raw JavaScript starting with `function drawStickmanScene(ctx, sceneIdx, p, t, W, H) {{` (no markdown fences)."""
    code = call_gemini(prompt).strip()
    code = re.sub(r"^```javascript\s*|^```js\s*|^```\s*|\s*```$", "", code, flags=re.MULTILINE).strip()
    return code


async def make_tts(text: str, out_mp3: str):
    import edge_tts
    comm = edge_tts.Communicate(text, "en-US-ChristopherNeural", rate="-5%")
    await comm.save(out_mp3)


def format_ass_time(sec: float) -> str:
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass_captions(scenes: list, out_ass: Path):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,46,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,4,0,2,40,40,185,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for sc in scenes:
        words = sc["narration"].split()
        t0, t1 = sc["t0"], sc["t1"]
        total_c = sum(len(w) for w in words) or 1
        wt = t0
        w_timings = []
        for w in words:
            wd = (len(w) / total_c) * (t1 - t0)
            w_timings.append((w.upper(), wt, wt + wd))
            wt += wd
        for i in range(0, len(w_timings), 3):
            grp = w_timings[i:i+3]
            for j, (active_w, ws, we) in enumerate(grp):
                styled = []
                for k, (w_txt, _, _) in enumerate(grp):
                    if k == j:
                        styled.append(r"{\c&H0047E0FD&}" + w_txt + r"{\c&H00FFFFFF&}")
                    else:
                        styled.append(w_txt)
                lines.append(f"Dialogue: 0,{format_ass_time(ws)},{format_ass_time(we)},Cap,,0,0,0,,{' '.join(styled)}")
    out_ass.write_text(header + "\n".join(lines), encoding="utf-8")


def main():
    print(f"Generating Stickman Mystery Film for: {TOPIC}")
    story = generate_mystery_story(TOPIC)
    scenes = story["scenes"]

    full_script = " ".join(s["narration"] for s in scenes)
    print("SCRIPT:", full_script)
    vo_mp3 = Path("stickman_vo.mp3")
    asyncio.run(make_tts(full_script, str(vo_mp3)))

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(vo_mp3)],
        capture_output=True, text=True, check=True
    )
    duration = float(probe.stdout.strip())

    tot_chars = sum(len(s["narration"]) for s in scenes) or 1
    cur = 0.0
    for s in scenes:
        d = (len(s["narration"]) / tot_chars) * duration
        s["t0"] = cur
        s["t1"] = cur + d
        cur += d

    ass_path = Path("stickman_captions.ass")
    build_ass_captions(scenes, ass_path)

    js_code = generate_stickman_js(TOPIC, scenes)
    Path("stickman_scenes.js").write_text(js_code, encoding="utf-8")
    chk = subprocess.run(["node", "--check", "stickman_scenes.js"], capture_output=True, text=True)
    if chk.returncode != 0:
        print("Fixing JS syntax error:", chk.stderr)
        js_code = call_gemini(f"Fix the JavaScript syntax error ({chk.stderr}) in this code and return ONLY valid JS:\n{js_code}")
        js_code = re.sub(r"^```javascript\s*|^```js\s*|^```\s*|\s*```$", "", js_code.strip(), flags=re.MULTILINE).strip()

    scenes_json = json.dumps([{"t0": s["t0"], "t1": s["t1"]} for s in scenes])
    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>html,body{{margin:0;padding:0;overflow:hidden;background:#070a12;}}</style>
</head><body>
<canvas id="c" width="{W}" height="{H}"></canvas>
<script>
const SCENES = {scenes_json};
const DURATION = {duration:.3f};
{js_code}
window.renderAt = function(t) {{
  const canvas = document.getElementById('c');
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, {W}, {H});
  ctx.fillStyle = '#070a12';
  ctx.fillRect(0, 0, {W}, {H});
  let idx = SCENES.length - 1;
  for (let i = 0; i < SCENES.length; i++) {{
    if (t >= SCENES[i].t0 && t <= SCENES[i].t1) {{ idx = i; break; }}
  }}
  const sc = SCENES[idx];
  const p = Math.max(0, Math.min(1, (t - sc.t0) / Math.max(0.01, sc.t1 - sc.t0)));
  ctx.save();
  try {{
    drawStickmanScene(ctx, idx, p, t, {W}, {H});
  }} catch (e) {{
    ctx.fillStyle = '#fde047';
    ctx.font = 'bold 32px sans-serif';
    ctx.fillText('Scene ' + (idx + 1), 60, 400);
  }}
  ctx.restore();
  ctx.fillStyle = '#1e293b';
  ctx.fillRect(0, 0, {W}, 8);
  ctx.fillStyle = '#f59e0b';
  ctx.fillRect(0, 0, {W} * Math.min(1, t / DURATION), 8);
}};
</script></body></html>"""
    html_path = Path("stickman_render.html").resolve()
    html_path.write_text(html, encoding="utf-8")

    frames_dir = Path("stickman_frames")
    frames_dir.mkdir(exist_ok=True)
    total_frames = int(math.ceil(duration * FPS))

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.goto(html_path.as_uri(), wait_until="load")
        for i in range(total_frames):
            t = i / FPS
            page.evaluate(f"window.renderAt({t:.4f})")
            page.screenshot(path=str(frames_dir / f"f_{i:05d}.png"))
        browser.close()

    subprocess.run([
        "ffmpeg", "-y",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "f_%05d.png"),
        "-i", str(vo_mp3),
        "-vf", f"ass={ass_path}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "29", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-ar", "44100",
        "-shortest", "-movflags", "+faststart",
        str(OUT_MP4)
    ], check=True)
    print(f"Done! {OUT_MP4} ({OUT_MP4.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
