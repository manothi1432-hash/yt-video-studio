import os
import sys
import json
import math
import shutil
import asyncio
import subprocess
import requests
import edge_tts
from gtts import gTTS
from playwright.sync_api import sync_playwright

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TOPIC = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("TOPIC", "Why Nobody Ever Crossed This Ocean")).strip()
MODE = (sys.argv[2] if len(sys.argv) > 2 else os.environ.get("MODE", "short")).strip().lower()

FPS = 24
OUT_W, OUT_H = (720, 1280) if MODE == "short" else (1280, 720)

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


def generate_script(topic, mode):
    count = "7" if mode == "short" else "22"
    dur = "35-40 seconds" if mode == "short" else "3-4 minutes"
    prompt = f"""Write a viral English 3D stickman explainer script about: "{topic}"
Target audience: USA. Length: exactly {count} punchy sentences ({dur}).
Rules:
1. Sentence 1 MUST be a 3-second shock hook.
2. Write ALL numbers as spoken words (e.g., "ten thousand" not "10,000").
3. Last sentence MUST end with: "Hit subscribe for more!"
4. For each sentence return:
   - "text": sentence text
   - "mood": one of ["walking", "explaining", "shocked", "thinking", "excited"]
   - "keyword": 1-3 uppercase punch words
   - "color": hex accent color like "#38bdf8", "#facc15", "#fb7185", "#4ade80", "#a78bfa"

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
        {"text": f"You will not believe the hidden truth behind {topic}.", "mood": "shocked", "keyword": "SHOCKING TRUTH", "color": "#fb7185"},
        {"text": "Most people walk past this mystery every single day without noticing.", "mood": "walking", "keyword": "HIDDEN MYSTERY", "color": "#38bdf8"},
        {"text": "Experts studied the numbers for years and found something wild.", "mood": "thinking", "keyword": "WILD DISCOVERY", "color": "#facc15"},
        {"text": "One simple mistake changed the entire outcome forever.", "mood": "explaining", "keyword": "ONE MISTAKE", "color": "#a78bfa"},
        {"text": "And once you see the pattern, everything finally makes sense.", "mood": "excited", "keyword": "GAME CHANGER", "color": "#4ade80"},
        {"text": "That is why this story still shocks researchers today.", "mood": "explaining", "keyword": "STILL SHOCKING", "color": "#38bdf8"},
        {"text": "Hit subscribe for more!", "mood": "excited", "keyword": "SUBSCRIBE!", "color": "#facc15"},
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
        ["ffmpeg", "-y", "-i", raw_mp3, "-filter:a", "atempo=1.12", "-ar", "44100", "-ac", "1", out_wav],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )
    dur = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", out_wav]
    ).decode().strip()
    return float(dur)


HTML_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body { overflow: hidden; background: #0b0f19; font-family: Arial, sans-serif; }
  canvas { display: block; width: 100vw; height: 100vh; }
  #kw-box {
    position: absolute; top: 8%; left: 50%; transform: translateX(-50%);
    background: #facc15; color: #111; padding: 10px 24px;
    border: 4px solid #111; border-radius: 14px;
    box-shadow: 6px 6px 0px #111;
    font-size: 30px; font-weight: 900; letter-spacing: 1px;
    white-space: nowrap; z-index: 10;
  }
  #sub-box {
    position: absolute; bottom: 10%; left: 7%; width: 86%;
    text-align: center; z-index: 10;
  }
  #sub-text {
    display: inline-block; background: rgba(10,12,18,0.86);
    color: #fff; padding: 12px 20px; border-radius: 14px;
    font-size: 26px; font-weight: 800; line-height: 1.3;
    border: 2px solid rgba(255,255,255,0.18);
  }
</style>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
</head>
<body>
<div id="kw-box">LOADING</div>
<div id="sub-box"><span id="sub-text"></span></div>
<script>
const W = __W__, H = __H__, SHOW_SUB = __SHOW_SUB__;
if (!SHOW_SUB) document.getElementById('sub-box').style.display = 'none';

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0b0f19);
scene.fog = new THREE.FogExp2(0x0b0f19, 0.045);

const camera = new THREE.PerspectiveCamera(48, W / H, 0.1, 100);
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setSize(W, H);
renderer.shadowMap.enabled = true;
document.body.appendChild(renderer.domElement);

// Lights
scene.add(new THREE.AmbientLight(0xffffff, 0.55));
const dirLight = new THREE.DirectionalLight(0xffffff, 1.1);
dirLight.position.set(4, 8, 5);
dirLight.castShadow = true;
scene.add(dirLight);
const rimLight = new THREE.PointLight(0x38bdf8, 2.2, 20);
rimLight.position.set(-4, 3, -3);
scene.add(rimLight);

// Grid Floor
const grid = new THREE.GridHelper(30, 30, 0x38bdf8, 0x1e293b);
scene.add(grid);

// Floating 3D Rings in Background
const rings = [];
for (let i = 0; i < 4; i++) {
  const rg = new THREE.Mesh(
    new THREE.TorusGeometry(2.8 + i * 1.4, 0.04, 12, 64),
    new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.35 })
  );
  rg.position.set(0, 2.2, -3 - i * 1.2);
  scene.add(rg);
  rings.push(rg);
}

// Build Articulated 3D Stickman
const stickman = new THREE.Group();
const bodyMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.25, metalness: 0.1 });
const jointMat = new THREE.MeshStandardMaterial({ color: 0x38bdf8, roughness: 0.2, emissive: 0x0284c7, emissiveIntensity: 0.4 });

// Torso
const torso = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.14, 1.1, 16), bodyMat);
torso.position.y = 1.65;
stickman.add(torso);

// Head
const headGroup = new THREE.Group();
headGroup.position.y = 2.52;
const head = new THREE.Mesh(new THREE.SphereGeometry(0.32, 24, 24), bodyMat);
headGroup.add(head);
// Glowing Visor Eyes
const eyeMat = new THREE.MeshBasicMaterial({ color: 0x0f172a });
const eyeL = new THREE.Mesh(new THREE.SphereGeometry(0.055, 12, 12), eyeMat);
eyeL.position.set(-0.11, 0.04, 0.28);
const eyeR = eyeL.clone();
eyeR.position.x = 0.11;
headGroup.add(eyeL, eyeR);
stickman.add(headGroup);

function makeLimb(len, r) {
  const g = new THREE.Group();
  const joint = new THREE.Mesh(new THREE.SphereGeometry(r * 1.2, 12, 12), jointMat);
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(r, r * 0.9, len, 12), bodyMat);
  mesh.position.y = -len / 2;
  g.add(joint, mesh);
  return g;
}

const armL = makeLimb(0.95, 0.075); armL.position.set(-0.26, 2.12, 0);
const armR = makeLimb(0.95, 0.075); armR.position.set(0.26, 2.12, 0);
const legL = makeLimb(1.1, 0.09);   legL.position.set(-0.14, 1.1, 0);
const legR = makeLimb(1.1, 0.09);   legR.position.set(0.14, 1.1, 0);
stickman.add(armL, armR, legL, legR);
scene.add(stickman);

window.renderState = function(t, progress, camType, mood, keyword, subText, accentHex) {
  document.getElementById('kw-box').innerText = keyword || '';
  document.getElementById('kw-box').style.background = accentHex || '#facc15';
  if (SHOW_SUB) document.getElementById('sub-text').innerText = subText || '';

  const col = new THREE.Color(accentHex || '#38bdf8');
  rimLight.color.copy(col);
  jointMat.color.copy(col);
  jointMat.emissive.copy(col);

  // Reset pose
  armL.rotation.set(0, 0, 0.15); armR.rotation.set(0, 0, -0.15);
  legL.rotation.set(0, 0, 0); legR.rotation.set(0, 0, 0);
  headGroup.rotation.set(0, 0, 0);
  stickman.position.y = Math.abs(Math.sin(t * 4)) * 0.04;

  if (mood === 'walking') {
    const sw = Math.sin(t * 7) * 0.7;
    legL.rotation.x = sw; legR.rotation.x = -sw;
    armL.rotation.x = -sw * 0.8; armR.rotation.x = sw * 0.8;
    stickman.position.y = Math.abs(Math.sin(t * 7)) * 0.08;
  } else if (mood === 'excited') {
    armL.rotation.z = 2.4 + Math.sin(t * 10) * 0.25;
    armR.rotation.z = -2.4 - Math.sin(t * 10) * 0.25;
    stickman.position.y = Math.abs(Math.sin(t * 8)) * 0.18;
  } else if (mood === 'shocked') {
    armL.rotation.set(-1.2, 0, 0.6); armR.rotation.set(-1.2, 0, -0.6);
    headGroup.rotation.x = -0.25;
    torso.rotation.x = -0.12;
  } else if (mood === 'thinking') {
    armR.rotation.set(-1.6, 0, 0.35);
    headGroup.rotation.set(0.15, 0.2, 0.15);
  } else {
    armR.rotation.set(-1.1 + Math.sin(t * 6) * 0.35, 0, -0.3);
    armL.rotation.set(Math.sin(t * 3) * 0.15, 0, 0.2);
    headGroup.rotation.y = Math.sin(t * 2.5) * 0.18;
  }

  rings.forEach((rg, idx) => {
    rg.rotation.z = t * (0.3 + idx * 0.15) * (idx % 2 === 0 ? 1 : -1);
    rg.material.color.copy(col);
  });

  // 4 Smooth Ease-In-Out Camera Paths
  const e = 0.5 - 0.5 * Math.cos(Math.PI * progress);
  if (camType === 0) {
    camera.position.set(0.8 * Math.sin(e * 0.6), 2.1, 5.2 - 1.4 * e);
  } else if (camType === 1) {
    camera.position.set(-0.7 + 1.4 * e, 2.3, 3.8 + 1.5 * e);
  } else if (camType === 2) {
    camera.position.set(-1.8 + 3.6 * e, 1.85, 4.4);
  } else {
    camera.position.set(1.8 - 3.6 * e, 2.7 - 0.5 * e, 4.5);
  }
  camera.lookAt(0, 1.75, 0);
  renderer.render(scene, camera);
};
</script>
</body>
</html>
"""


def main():
    work_dir = "stickman_work"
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
        print(f"Scene {i+1}/{len(script)}: {dur:.2f}s | {item['mood']} | {item['keyword']}")

    concat_txt = os.path.join(work_dir, "concat.txt")
    with open(concat_txt, "w") as f:
        for wf in wav_files:
            f.write(f"file '{os.path.abspath(wf)}'\n")
    full_wav = os.path.join(work_dir, "full.wav")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", full_wav],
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
        browser = p.chromium.launch(
            args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"]
        )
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
                    "([t, p, c, m, k, s, col]) => window.renderState(t, p, c, m, k, s, col)",
                    [t, progress, cam_type, item.get("mood", "explaining"), item.get("keyword", ""), item["text"], item.get("color", "#38bdf8")],
                )
                page.screenshot(path=os.path.join(frames_dir, f"frame_{frame_idx:05d}.png"))
                frame_idx += 1
        browser.close()

    out_mp4 = "final_stickman_3d.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-framerate", str(FPS),
        "-i", os.path.join(frames_dir, "frame_%05d.png"),
        "-i", full_wav,
        "-c:v", "libx264", "-preset", "slow", "-crf", "30", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", "-shortest",
        out_mp4,
    ], check=True)
    print(f"DONE: {out_mp4} ({os.path.getsize(out_mp4)/(1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
