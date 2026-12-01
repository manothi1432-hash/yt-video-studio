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
TOPIC = os.environ.get("TOPIC", "The Ancient Jar That Warned an Empire of Earthquakes").strip()
MODE = os.environ.get("MODE", "short").strip().lower()

FPS = 24
OUT_W, OUT_H = (720, 1280) if MODE == "short" else (1280, 720)

MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
VOICES = ["en-US-AndrewNeural", "en-US-GuyNeural", "en-US-ChristopherNeural", "en-US-BrianNeural"]


def generate_script(topic, mode):
    count = "11" if mode == "short" else "22"
    dur = "55-60 seconds" if mode == "short" else "3-4 minutes"
    prompt = f"""Write a viral @RicksClips3000 style true-story cartoon script about: "{topic}"
Target audience: USA. Length: exactly {count} punchy sentences ({dur}).
Story Formula:
1. Sentence 1: Paradox / bizarre hook with ZERO intro (no "Hey guys" or "In the year...").
2. Setup & Mocker: Someone laughs at the hero.
3. Pivot: Include "You see," to reveal how it actually works.
4. Escalation & Twist: Final sentence is a shocking payoff twist, ending with "Hit subscribe for more!"
5. Spell out ALL numbers as words (no digits 0-9).

Return ONLY a valid JSON array of objects with:
- "text": sentence
- "setting": one of ["courtyard", "workshop", "city", "desert"]
- "pose": one of ["calm", "laughing", "shocked", "explaining"]
- "prop": one of ["jar", "crate", "pillar", "gold"]
No markdown fences."""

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
        {"text": f"He placed a tiny metal ball in front of the king and said, if this drops, run.", "setting": "courtyard", "pose": "calm", "prop": "jar"},
        {"text": "The entire royal court burst out laughing at his strange little toy.", "setting": "courtyard", "pose": "laughing", "prop": "pillar"},
        {"text": "You see, hidden inside that bronze jar was a delicate pendulum balanced on eight levers.", "setting": "workshop", "pose": "explaining", "prop": "jar"},
        {"text": "Days passed and nothing happened while the nobles mocked him every morning.", "setting": "city", "pose": "laughing", "prop": "crate"},
        {"text": "Suddenly, one single ball dropped into a bronze frog mouth with a loud clang.", "setting": "courtyard", "pose": "shocked", "prop": "jar"},
        {"text": "Nobody felt a single tremor under their feet, so they laughed even harder.", "setting": "courtyard", "pose": "laughing", "prop": "pillar"},
        {"text": "Three days later, a rider galloped into the palace covered in dust and panic.", "setting": "desert", "pose": "shocked", "prop": "gold"},
        {"text": "An entire city hundreds of miles away had collapsed at that exact hour.", "setting": "city", "pose": "shocked", "prop": "crate"},
        {"text": "The jar had detected an invisible earthquake wave long before humans could feel it.", "setting": "workshop", "pose": "explaining", "prop": "jar"},
        {"text": "The toy maker was instantly named the smartest engineer in the empire.", "setting": "courtyard", "pose": "calm", "prop": "gold"},
        {"text": "Hit subscribe for more!", "setting": "courtyard", "pose": "explaining", "prop": "jar"},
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
        [FFMPEG, "-y", "-i", raw_mp3, "-filter:a", "atempo=1.14", "-ar", "44100", "-ac", "1", out_wav],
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
  body { overflow: hidden; background: #1e294b; font-family: Arial, sans-serif; }
  canvas { display: block; width: 100vw; height: 100vh; }
  #sub-box {
    position: absolute; bottom: 14%; left: 6%; width: 88%;
    text-align: center; z-index: 20;
  }
  #sub-text {
    display: inline-block; color: #ffffff;
    font-size: 46px; font-weight: 900; text-transform: uppercase;
    -webkit-text-stroke: 3px #161b33;
    text-shadow: 4px 4px 0px #161b33;
    letter-spacing: 1px;
  }
</style>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
</head>
<body>
<div id="sub-box"><span id="sub-text"></span></div>
<script>
const W = __W__, H = __H__, SHOW_SUB = __SHOW_SUB__;
if (!SHOW_SUB) document.getElementById('sub-box').style.display = 'none';

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xf6d39c);
scene.fog = new THREE.Fog(0xd8b494, 12, 35);

const camera = new THREE.PerspectiveCamera(45, W / H, 0.1, 100);
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setSize(W, H);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
document.body.appendChild(renderer.domElement);

// Warm Low Sun + Deep Navy-Blue Shadows (RicksClips Signature!)
const hemi = new THREE.HemisphereLight(0xffe8c2, 0x263259, 0.85);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xffcf87, 1.35);
sun.position.set(6, 7, 5);
sun.castShadow = true;
sun.shadow.mapSize.set(1024, 1024);
scene.add(sun);

// 3D Ground & Stone Wall
const ground = new THREE.Mesh(
  new THREE.PlaneGeometry(40, 40),
  new THREE.MeshStandardMaterial({ color: 0xd9a773, roughness: 0.9 })
);
ground.rotation.x = -Math.PI / 2;
ground.receiveShadow = true;
scene.add(ground);

const backWall = new THREE.Mesh(
  new THREE.BoxGeometry(16, 4.2, 0.6),
  new THREE.MeshStandardMaterial({ color: 0xb08968, roughness: 0.85 })
);
backWall.position.set(0, 2.1, -4.5);
backWall.receiveShadow = true;
backWall.castShadow = true;
scene.add(backWall);

// 3D Props with Dark Comic Outlines
function addOutlinedBox(w, h, d, color, x, y, z) {
  const g = new THREE.Group();
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshStandardMaterial({ color, roughness: 0.7 }));
  m.castShadow = true; m.receiveShadow = true;
  const edges = new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry), new THREE.LineBasicMaterial({ color: 0x161b33, linewidth: 2 }));
  g.add(m, edges);
  g.position.set(x, y, z);
  scene.add(g);
  return g;
}

const propCrate = addOutlinedBox(1.1, 1.1, 1.1, 0x9c6644, -2.1, 0.55, -0.5);
const propPillar = addOutlinedBox(0.9, 3.2, 0.9, 0xcbd5e1, 2.5, 1.6, -2.0);

const propJar = new THREE.Group();
const jarMesh = new THREE.Mesh(
  new THREE.CylinderGeometry(0.45, 0.35, 1.0, 16),
  new THREE.MeshStandardMaterial({ color: 0xca8a04, metalness: 0.3, roughness: 0.4 })
);
jarMesh.castShadow = true;
propJar.add(jarMesh);
propJar.position.set(1.3, 0.5, 0.3);
scene.add(propJar);

// 2D Flat Cartoon Cutout Character inside 3D World
function makeCartoonTexture(pose, shirtHex) {
  const c = document.createElement('canvas');
  c.width = 512; c.height = 768;
  const ctx = c.getContext('2d');
  ctx.strokeStyle = '#161b33';
  ctx.lineWidth = 14;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';

  // Legs
  ctx.fillStyle = '#242b47';
  ctx.fillRect(190, 480, 50, 210); ctx.strokeRect(190, 480, 50, 210);
  ctx.fillRect(272, 480, 50, 210); ctx.strokeRect(272, 480, 50, 210);

  // Shirt / Tunic
  ctx.fillStyle = shirtHex;
  ctx.beginPath();
  ctx.roundRect(160, 290, 192, 200, 32);
  ctx.fill(); ctx.stroke();

  // Arms
  ctx.fillStyle = '#ffffff';
  if (pose === 'shocked') {
    ctx.beginPath(); ctx.moveTo(160, 330); ctx.lineTo(80, 220); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(352, 330); ctx.lineTo(432, 220); ctx.stroke();
  } else if (pose === 'explaining') {
    ctx.beginPath(); ctx.moveTo(160, 330); ctx.lineTo(100, 430); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(352, 330); ctx.lineTo(430, 290); ctx.stroke();
  } else {
    ctx.beginPath(); ctx.moveTo(160, 330); ctx.lineTo(115, 460); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(352, 330); ctx.lineTo(397, 460); ctx.stroke();
  }

  // Deadpan White Cartoon Head
  ctx.fillStyle = '#ffffff';
  ctx.beginPath(); ctx.arc(256, 190, 95, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

  // Eyes & Brows
  ctx.fillStyle = '#161b33';
  ctx.beginPath(); ctx.arc(224, 180, 10, 0, Math.PI * 2); ctx.fill();
  ctx.beginPath(); ctx.arc(288, 180, 10, 0, Math.PI * 2); ctx.fill();

  if (pose === 'laughing') {
    ctx.beginPath(); ctx.arc(256, 210, 28, 0, Math.PI); ctx.fill();
  } else if (pose === 'shocked') {
    ctx.beginPath(); ctx.ellipse(256, 225, 18, 24, 0, 0, Math.PI * 2); ctx.fill();
  } else {
    // Deadpan flat mouth
    ctx.beginPath(); ctx.moveTo(234, 220); ctx.lineTo(278, 220); ctx.stroke();
  }

  const tex = new THREE.CanvasTexture(c);
  tex.needsUpdate = true;
  return tex;
}

const heroMat = new THREE.MeshStandardMaterial({
  map: makeCartoonTexture('calm', '#3b82f6'),
  transparent: true, alphaTest: 0.4, side: THREE.DoubleSide
});
const heroPlane = new THREE.Mesh(new THREE.PlaneGeometry(1.7, 2.55), heroMat);
heroPlane.position.set(-0.3, 1.32, 0.2);
heroPlane.castShadow = true;
scene.add(heroPlane);

let lastPose = 'calm';
window.renderState = function(t, progress, camIdx, setting, pose, prop, subText) {
  if (pose !== lastPose) {
    heroMat.map = makeCartoonTexture(pose, setting === 'workshop' ? '#ef4444' : '#3b82f6');
    heroMat.needsUpdate = true;
    lastPose = pose;
  }

  if (SHOW_SUB && subText) {
    const words = subText.trim().split(/\\s+/);
    const pairIdx = Math.floor(progress * Math.ceil(words.length / 2));
    const start = pairIdx * 2;
    document.getElementById('sub-text').innerText = words.slice(start, start + 2).join(' ');
  }

  // Setting sky/ground color shifts
  if (setting === 'workshop') {
    scene.background.setHex(0xe2b887);
  } else if (setting === 'city') {
    scene.background.setHex(0x93c5fd);
  } else if (setting === 'desert') {
    scene.background.setHex(0xfdba74);
  } else {
    scene.background.setHex(0xf6d39c);
  }

  propJar.visible = (prop === 'jar' || prop === 'gold');
  propCrate.visible = (prop === 'crate' || prop === 'pillar');
  propJar.rotation.y = t * 0.8;

  // Subtle alive bounce
  heroPlane.position.y = 1.32 + Math.abs(Math.sin(t * 4)) * 0.04;

  // Smooth Continuous Gliding Camera (Low-angle RicksClips style)
  const e = 0.5 - 0.5 * Math.cos(Math.PI * progress);
  if (camIdx % 3 === 0) {
    camera.position.set(-1.4 + 2.6 * e, 1.15, 4.6 - 0.8 * e);
  } else if (camIdx % 3 === 1) {
    camera.position.set(1.2 - 2.2 * e, 1.35, 3.9 + 0.7 * e);
  } else {
    camera.position.set(-0.6 + 1.2 * e, 1.0 + 0.35 * e, 4.2 - 0.6 * e);
  }
  camera.lookAt(0.1, 1.45, 0);
  renderer.render(scene, camera);
};
</script>
</body>
</html>
"""


def main():
    work_dir = "ricks_work"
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
        browser = p.chromium.launch(
            args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"]
        )
        page = browser.new_page(viewport={"width": OUT_W, "height": OUT_H})
        page.goto(f"file://{html_path}")
        page.wait_for_function("typeof window.renderState === 'function'")

        for s_idx, (item, dur) in enumerate(zip(script, durations)):
            n_frames = max(1, int(round(dur * FPS)))
            for f in range(n_frames):
                progress = f / max(1, n_frames - 1)
                t = frame_idx / FPS
                page.evaluate(
                    "([t, p, c, st, po, pr, sub]) => window.renderState(t, p, c, st, po, pr, sub)",
                    [t, progress, s_idx, item.get("setting", "courtyard"), item.get("pose", "calm"), item.get("prop", "jar"), item["text"]],
                )
                page.screenshot(path=os.path.join(frames_dir, f"frame_{frame_idx:05d}.png"))
                frame_idx += 1
        browser.close()

    out_mp4 = "final_ricksclips.mp4"
    subprocess.run([
        FFMPEG, "-y", "-framerate", str(FPS),
        "-i", os.path.join(frames_dir, "frame_%05d.png"),
        "-i", full_wav,
        "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", "-shortest",
        out_mp4,
    ], check=True)
    print(f"DONE: {out_mp4} ({os.path.getsize(out_mp4)/(1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
