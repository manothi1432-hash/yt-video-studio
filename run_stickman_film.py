import os, re, json, math, wave, time, zipfile, asyncio, subprocess, urllib.request, urllib.parse
import numpy as np
from PIL import Image
import edge_tts
from playwright.sync_api import sync_playwright

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
TOPIC = os.environ.get("TOPIC", "Why NASA Stopped Exploring the Deep Ocean")
FMT = os.environ.get("VIDEO_FORMAT", "short").strip().lower()
IS_SHORT = (FMT != "long")
W, H = (720, 1280) if IS_SHORT else (1280, 720)
FPS = 24

os.makedirs("output", exist_ok=True)
os.makedirs("tmp_work/frames", exist_ok=True)
os.makedirs("tmp_work/bgs", exist_ok=True)

# 1. Unzip Stickman.zip from repo root
zip_name = next((f for f in os.listdir(".") if f.lower() == "stickman.zip"), None)
if not zip_name:
    raise FileNotFoundError("Stickman.zip not found in repo root!")
with zipfile.ZipFile(zip_name, "r") as z:
    z.extractall("tmp_work/stickman_ext")

def find_engine_file(fname):
    for root, _, files in os.walk("tmp_work/stickman_ext"):
        if fname in files:
            with open(os.path.join(root, fname), "r", encoding="utf-8") as f:
                return f.read()
    raise FileNotFoundError(f"Missing {fname} in {zip_name}")

core_js = find_engine_file("core.js").replace("const W=1920,H=1080,FPS=30;", f"const W={W},H={H},FPS={FPS};")
chars_js = find_engine_file("chars.js")
motion_js = find_engine_file("motion.js")

# 2. Ask Gemini for storyboard (scenes + visual prompts + stickman actions)
def call_gemini(prompt):
    models = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7}
    }).encode("utf-8")
    for m in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={GEMINI_KEY}"
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                txt = data["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(txt)
        except Exception as e:
            print(f"Model {m} failed: {e}")
    raise RuntimeError("All Gemini models failed.")

n_scenes = 6 if IS_SHORT else 12
word_target = "115 to 135 words total (~50-55 seconds)" if IS_SHORT else "400 to 450 words total (~3 minutes)"
story_prompt = f"""
Write a gripping, fast-paced USA documentary narration about: "{TOPIC}".
Target length: {word_target}.
Rules:
- Spell out ALL numbers, years, and acronyms cleanly for voiceover (e.g., "nineteen fifty-eight", "eighty million").
- End the final scene with "Hit subscribe for more!"
- Split into exactly {n_scenes} scenes.
- For each scene return:
  - "text": the exact spoken sentence(s) for that scene
  - "bg_prompt": moody dark cinematic 2D digital illustration prompt matching the scene (dark flat ground at bottom 25% for foreground character, NO text in image)
  - "action": one of ["walk", "point", "nervous_flashlight", "shock"]
  - "rim": CSS rgba string matching scene lighting, e.g. "rgba(255,95,80,0.9)" or "rgba(70,225,255,0.88)"
Return JSON object: {{"scenes": [...]}}
"""
story = call_gemini(story_prompt)["scenes"]
full_script = " ".join(s["text"].strip() for s in story)

# 3. Generate TTS + exact word timestamps using edge-tts
async def make_tts():
    comm = edge_tts.Communicate(full_script, "en-US-ChristopherNeural", rate="+5%")
    words = []
    audio_bytes = bytearray()
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            audio_bytes.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            t0 = chunk["offset"] / 10_000_000.0
            d = chunk["duration"] / 10_000_000.0
            words.append({"w": chunk["text"], "t0": round(t0, 3), "t1": round(t0 + d, 3)})
    with open("tmp_work/vo.mp3", "wb") as f:
        f.write(audio_bytes)
    return words

words_timeline = asyncio.run(make_tts())
subprocess.run(["ffmpeg", "-y", "-i", "tmp_work/vo.mp3", "-ar", "24000", "-ac", "1", "tmp_work/vo.wav"], check=True)

with wave.open("tmp_work/vo.wav", "rb") as w:
    sr = w.getframerate()
    n_vo = w.getnframes()
    vo_samples = np.frombuffer(w.readframes(n_vo), dtype=np.int16).astype(np.float32) / 32768.0
dur = n_vo / sr

# Map scene boundaries proportionally to word counts
tot_w = sum(len(s["text"].split()) for s in story)
cur_t = 0.0
for idx, s in enumerate(story):
    frac = len(s["text"].split()) / max(1, tot_w)
    s["t0"] = cur_t
    s["t1"] = dur if idx == len(story) - 1 else cur_t + dur * frac
    cur_t = s["t1"]

# 4. Download rich 2D backgrounds from Pollinations (with safe dark fallback)
for idx, s in enumerate(story):
    out_bg = f"tmp_work/bgs/bg_{idx}.jpg"
    q = urllib.parse.quote(s["bg_prompt"] + ", moody dark 2D documentary illustration, no text, cinematic lighting")
    url = f"https://image.pollinations.ai/prompt/{q}?width={W}&height={H}&nologo=true&seed={100+idx}"
    ok = False
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=35) as r:
                raw = r.read()
                if len(raw) > 8000:
                    with open(out_bg, "wb") as f:
                        f.write(raw)
                    ok = True
                    break
        except Exception as e:
            print(f"BG {idx} attempt {attempt+1} failed: {e}")
            time.sleep(2)
    if not ok:
        # Clean dark moody gradient fallback so workflow never fails
        arr = np.zeros((H, W, 3), dtype=np.uint8)
        for y in range(H):
            k = y / H
            arr[y, :, 0] = int(15 + 55 * math.sin(k * math.pi))
            arr[y, :, 1] = int(10 + 18 * k)
            arr[y, :, 2] = int(20 + 35 * (1 - k))
        Image.fromarray(arr).save(out_bg)

import base64
bg_b64 = []
for idx in range(len(story)):
    im = Image.open(f"tmp_work/bgs/bg_{idx}.jpg").convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    import io
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=90)
    bg_b64.append("data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii"))

# 5. Mix subtle dark drone + transition whooshes + footsteps
t_arr = np.arange(n_vo) / sr
drone = (0.035 * np.sin(2*np.pi*54*t_arr) + 0.02 * np.sin(2*np.pi*81*t_arr))
sfx = np.zeros(n_vo, dtype=np.float32)
np.random.seed(42)
for s in story[1:]:
    tc = s["t0"]
    i0, i1 = max(0, int((tc-0.25)*sr)), min(n_vo, int((tc+0.25)*sr))
    if i1 > i0:
        lt = np.linspace(-1, 1, i1-i0)
        ns = np.convolve(np.random.randn(i1-i0), np.ones(14)/14, mode="same")
        sfx[i0:i1] += 0.16 * np.exp(-lt**2 * 5) * ns / (np.max(np.abs(ns)) + 1e-6)

mix = np.clip(vo_samples * 0.94 + drone + sfx, -0.98, 0.98)
with wave.open("tmp_work/mix.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((mix * 32767).astype(np.int16).tobytes())

# 6. Render frames via Playwright + Stickman IK engine
scenes_meta = [{"t0": s["t0"], "t1": s["t1"], "action": s.get("action", "walk"), "rim": s.get("rim", "rgba(255,95,80,0.9)")} for s in story]
floor_y = int(H * 0.80)
char_scale = 0.72 if IS_SHORT else 0.56
cap_y = int(H * 0.88)

html_code = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>body{{margin:0;background:#000;overflow:hidden;}}</style></head>
<body><canvas id="c" width="{W}" height="{H}"></canvas>
<script>
const cv = document.getElementById('c');
const DUR = {dur:.3f};
const WORDS = {json.dumps(words_timeline)};
const SCENES = {json.dumps(scenes_meta)};
const IS_SHORT = {"true" if IS_SHORT else "false"};
const FILM = {{ w: {W}, h: {H}, dur: DUR }};
{core_js}
{chars_js}
{motion_js}
const NOIR = {{ cloth:'#242E42', hood:'#161C29', pants:'#36445C', skin:'#F2DEC6', hand:'#F2DEC6', face:'#101218', hair:'#141720' }};
const BGS = {json.dumps(bg_b64)}.map(s => {{ const i=new Image(); i.src=s; return i; }});
const FLOOR_Y = {floor_y};

function getWalkAt(t, stop) {{
  const bx = (IS_SHORT ? 220 : 280) + (t % 5) * 24;
  if (stop) return {{ c:[bx, FLOOR_Y], s:{char_scale}, lW:[bx-26, FLOOR_Y], rW:[bx+26, FLOOR_Y], bob:0, moving:false, U:1 }};
  const ph = t / 0.45, i = Math.floor(ph), f = ph - i, even = (i % 2 === 0);
  const lift = Math.sin(f*Math.PI), bob = Math.sin(f*Math.PI)*7, stride = 56;
  const stX = bx - (f-0.5)*stride, swX = bx + (f-0.5)*stride;
  return {{ c:[bx, FLOOR_Y], s:{char_scale}, lW:even?[stX,FLOOR_Y]:[swX,FLOOR_Y-lift*26], rW:even?[swX,FLOOR_Y-lift*26]:[stX,FLOOR_Y], bob, moving:true, U:0.5 }};
}}

function drawBg(idx, t, sc, alpha) {{
  const img = BGS[idx]; if (!img || !img.complete) return;
  const u = Math.min(1, Math.max(0, (t - sc.t0) / Math.max(0.1, sc.t1 - sc.t0)));
  const scale = 1.03 + 0.08 * u, panX = (idx % 2 === 0 ? -1 : 1) * 18 * u;
  ctx.save(); ctx.globalAlpha = alpha;
  ctx.translate(W/2 + panX, H/2); ctx.scale(scale, scale);
  ctx.drawImage(img, -W/2, -H/2, W, H);
  let gg = ctx.createLinearGradient(0, H*0.2, 0, H*0.5);
  gg.addColorStop(0, 'rgba(0,0,0,0)'); gg.addColorStop(1, 'rgba(0,0,0,0.68)');
  ctx.fillStyle = gg; ctx.fillRect(-W/2, H*0.2, W, H*0.32);
  ctx.restore();
}}

function drawCaptions(t) {{
  if (!IS_SHORT) return;
  let ai = -1;
  for (let i=0; i<WORDS.length; i++) {{
    if (t >= WORDS[i].t0 && t <= WORDS[i].t1) {{ ai = i; break; }}
    if (t > WORDS[i].t1) ai = i;
  }}
  if (ai < 0) return;
  const cs = Math.floor(ai/2)*2, ch = WORDS.slice(cs, cs+2);
  ctx.save(); ctx.font = '900 46px sans-serif'; ctx.textBaseline = 'middle';
  const sp = 15; let tot = 0;
  const ws = ch.map(it => {{ const w=ctx.measureText(it.w).width; tot+=w; return w; }});
  tot += sp*(ch.length-1); let cx = (W-tot)/2;
  for (let i=0; i<ch.length; i++) {{
    ctx.lineJoin='round'; ctx.lineWidth=11; ctx.strokeStyle='rgba(0,0,0,0.95)';
    ctx.strokeText(ch[i].w, cx, {cap_y});
    ctx.fillStyle = (cs+i===ai) ? '#FFD82A' : '#FFFFFF';
    ctx.fillText(ch[i].w, cx, {cap_y});
    cx += ws[i] + sp;
  }}
  ctx.restore();
}}

function renderFrame(t) {{
  ctx.setTransform(1,0,0,1,0,0); ctx.clearRect(0,0,W,H);
  let si = SCENES.findIndex(s => t >= s.t0 && t <= s.t1);
  if (si < 0) si = SCENES.length - 1;
  const sc = SCENES[si];
  drawBg(si, t, sc, 1);

  const isShock = (sc.action === 'shock');
  const w = getWalkAt(t, isShock);
  ctx.save(); ctx.fillStyle='rgba(0,0,0,0.52)';
  ctx.beginPath(); ctx.ellipse(w.c[0], FLOOR_Y+5, 42, 9, 0, 0, 7); ctx.fill(); ctx.restore();

  const pose = {{ x:w.c[0], y:standY(FLOOR_Y, w.s), s:w.s, face:1, blink:blinkAt(t,[2,6,11,16,22,29,37,45]), open:talk(t,0.1,DUR-0.2,12), hat:true }};
  walkPose(pose, w);
  if (sc.action === 'point') {{ pose.look=0.65; pose.lookY=-0.4; pose.wide=0.65; pose.hands.r=[145,-18]; }}
  else if (sc.action === 'nervous_flashlight') {{
    pose.look=-0.55; pose.sad=0.7; pose.wide=0.55; pose.tilt=0.08; pose.hands.r=[135,65];
    const fx=pose.x+120*pose.s, fy=pose.y+55*pose.s;
    let fg=ctx.createLinearGradient(fx,fy,fx+300,fy-40); fg.addColorStop(0,'rgba(255,245,190,0.45)'); fg.addColorStop(1,'rgba(255,245,190,0)');
    ctx.fillStyle=fg; ctx.beginPath(); ctx.moveTo(fx,fy); ctx.lineTo(fx+320,fy-110); ctx.lineTo(fx+320,fy+70); ctx.closePath(); ctx.fill();
  }}
  else if (sc.action === 'shock') {{ pose.look=0.35; pose.wide=1.0; pose.brow=0.85; pose.hands={{l:[-95,110],r:[95,110]}}; }}
  else {{ pose.look=0.4; }}

  personRim(ctx, NOIR, pose, sc.rim, 4, -1);
  drawCaptions(t);
}}
window.renderFrame = renderFrame;
</script></body></html>"""

total_frames = int(math.ceil(dur * FPS))
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": W, "height": H})
    b64h = base64.b64encode(html_code.encode("utf-8")).decode("ascii")
    page.goto(f"data:text/html;base64,{b64h}")
    page.evaluate("Promise.all(BGS.map(i => i.decode().catch(()=>{})))")
    for idx in range(total_frames):
        t = idx / FPS
        data_url = page.evaluate(f"renderFrame({t:.4f}); cv.toDataURL('image/jpeg', 0.90);")
        with open(f"tmp_work/frames/f_{idx:05d}.jpg", "wb") as f:
            f.write(base64.b64decode(data_url.split(",", 1)[1]))
    browser.close()

out_mp4 = f"output/stickman_{FMT}.mp4"
subprocess.run([
    "ffmpeg", "-y", "-framerate", str(FPS),
    "-i", "tmp_work/frames/f_%05d.jpg", "-i", "tmp_work/mix.wav",
    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "28", "-preset", "veryfast",
    "-c:a", "aac", "-b:a", "96k", "-shortest", out_mp4
], check=True)
print("Generated:", out_mp4)
