import os
import re
import json
import wave
import time
import subprocess
from pathlib import Path
from google import genai
from google.genai import types

topic = os.environ["TOPIC"].strip()
vtype = os.environ.get("VIDEO_TYPE", "short").strip().lower()
is_long = (vtype == "long")
W, H = (1280, 720) if is_long else (720, 1280)

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]


def ask_gemini(prompt: str, as_json: bool = False) -> str:
    cfg = types.GenerateContentConfig(response_mime_type="application/json") if as_json else None
    last_err = None
    for m in MODELS:
        for _ in range(2):
            try:
                r = client.models.generate_content(model=m, contents=prompt, config=cfg)
                return r.text
            except Exception as e:
                last_err = e
                print(f"{m} retry: {e}")
                time.sleep(3)
    raise RuntimeError(f"Gemini failed: {last_err}")


def clean_tsx(code: str) -> str:
    return re.sub(r"<Stars\b[^>]*/?>", "", code)


def fmt_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass_subtitles(words_json_path: Path, ass_path: Path):
    raw_items = json.loads(words_json_path.read_text(encoding="utf-8"))
    words = []
    for it in raw_items:
        txt = str(it.get("word") or it.get("text") or "").strip()
        if txt:
            words.append({
                "word": txt,
                "start": float(it.get("start", 0.0)),
                "end": float(it.get("end", 0.2)),
            })

    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,54,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,40,40,220,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for i in range(0, len(words), 3):
        chunk = words[i:i + 3]
        for j, w in enumerate(chunk):
            st = fmt_ass_time(w["start"])
            en = fmt_ass_time(max(w["end"], w["start"] + 0.08))
            parts = []
            for k, cw in enumerate(chunk):
                safe_w = cw["word"].replace("{", "").replace("}", "")
                if k == j:
                    parts.append(r"{\c&H0015CCFA&}" + safe_w + r"{\c&H00FFFFFF&}")
                else:
                    parts.append(safe_w)
            lines.append(f"Dialogue: 0,{st},{en},Default,,0,0,0,,{' '.join(parts)}")
    ass_path.write_text("\n".join(lines), encoding="utf-8")


pkg = next(Path(".").rglob("engine/package.json"))
eng_dir = pkg.parent.resolve()
pack_root = eng_dir.parent.resolve()
prep_script = next(pack_root.rglob("prep_voice.py")).resolve()
pub_dir = eng_dir / "public"
pub_dir.mkdir(parents=True, exist_ok=True)

if is_long:
    s_prompt = f'Write a gripping 24-sentence US English YouTube documentary script (around 1900 chars, start with a shocking hook in sentence 1, spell out ALL numbers in words with ZERO digits 0-9 or $/% symbols, plain text only) about: "{topic}"'
else:
    s_prompt = f'Write a high-retention 11-sentence US English YouTube Shorts script (around 850-950 chars for a tight 55-second Short). RULE 1: Sentence 1 MUST start immediately with a shocking number or twist in the first 6 words—NO "In the year..." slow intros! RULE 2: Spell out ALL numbers in words with ZERO digits 0-9 or $/% symbols, plain text only. Topic: "{topic}"'

script_text = ask_gemini(s_prompt).strip().strip('"')
if re.search(r"[0-9$%]", script_text):
    script_text = ask_gemini(f"Rewrite spelling out every number and symbol in English words only, no digits:\n{script_text}").strip().strip('"')
script_text = script_text.rstrip() + " Hit subscribe for more!"

script_file = (pack_root / "custom_script.txt").resolve()
script_file.write_text(script_text, encoding="utf-8")
print("Script:", script_text)

mp3_raw = (pack_root / "voice_raw.mp3").resolve()
wav_raw = (pack_root / "voice_raw.wav").resolve()

tts_ok = False
for v in ["en-US-AndrewNeural", "en-US-GuyNeural", "en-US-ChristopherNeural", "en-US-BrianNeural"]:
    try:
        subprocess.run(["edge-tts", "--voice", v, "--text", script_text, "--write-media", str(mp3_raw)], check=True)
        if mp3_raw.exists() and mp3_raw.stat().st_size > 1000:
            tts_ok = True
            print("TTS success with:", v)
            break
    except Exception as e:
        print(f"edge-tts {v} failed: {e}")
        time.sleep(2)

if not tts_ok:
    from gtts import gTTS
    gTTS(text=script_text, lang="en", tld="com").save(str(mp3_raw))

subprocess.run(["ffmpeg", "-y", "-i", str(mp3_raw), "-af", "atempo=1.12", "-ar", "16000", "-ac", "1", str(wav_raw)], check=True)

prep_res = subprocess.run(["python3", str(prep_script), str(wav_raw), str(script_file)], cwd=str(pack_root))
if prep_res.returncode != 0 or not (pub_dir / "words.json").exists():
    with wave.open(str(wav_raw), "rb") as wf:
        dur = wf.getnframes() / float(wf.getframerate())
    (pub_dir / "voice.wav").write_bytes(wav_raw.read_bytes())
    w_list = script_text.split()
    step = dur / max(1, len(w_list))
    words_data = [{"word": w, "start": round(i * step, 3), "end": round((i + 1) * step, 3)} for i, w in enumerate(w_list)]
    (pub_dir / "words.json").write_text(json.dumps(words_data, indent=2), encoding="utf-8")
    (pub_dir / "script.json").write_text(json.dumps({"text": script_text, "duration": round(dur, 3)}, indent=2), encoding="utf-8")

voice_wav = pub_dir / "voice.wav"
mix_wav = pub_dir / "mix.wav"
if voice_wav.exists() and not mix_wav.exists():
    mix_wav.write_bytes(voice_wav.read_bytes())


def read_opt(rel):
    p = eng_dir / rel
    return p.read_text(encoding="utf-8") if p.exists() else ""


words_json = read_opt("public/words.json")
nvidia_v4 = read_opt("src/videos/NvidiaV4.tsx")
kit_tsx = read_opt("src/style/kit.tsx")
extra_tsx = read_opt("src/style/extra.tsx")
props_tsx = read_opt("src/style/props.tsx")
root_tsx = read_opt("src/Root.tsx")

scene_desc = "18-scene horizontal 16:9 (1280x720, 30fps, NO captions)" if is_long else "11-scene fast-cut vertical 9:16 (720x1280, 30fps, NO captions inside TSX)"
code_prompt = f"""You are an elite Remotion + Three.js 3D director working inside this exact codebase.
Create a rich, detailed {scene_desc} video component `CustomVideo` in `src/videos/CustomVideo.tsx` for: "{topic}".

MANDATORY CHARACTER & DETAIL RULES:
1. **3D CHARACTERS IN EVERY SCENE:** You MUST render expressive animated 3D Stickman / 3D cartoon characters in EVERY scene! Use character components from `kit.tsx` / `extra.tsx` if available, OR build a dedicated reusable `<Character3D />` Three.js `<group>` with sphere head, eyes, glowing tie/hoodie accent, torso, animated waving/pointing/shocked arms, and walking legs (`Math.sin(frame * 0.25)`). Show 2 characters arguing/negotiating or 1 hero reacting with clear body language!
2. **HIGH VISUAL DETAIL (NO EMPTY SCENES):** Every scene MUST have at least 4 distinct 3D elements:
   - Ground plane / stage / glowing grid floor + atmospheric fog
   - Foreground hero character(s) with animated limbs
   - Topic-specific hero 3D props (e.g., giant glowing 3D servers, rising/crashing 3D bar charts, stacks of gold/cash bars, rockets, laptops, desks, or buildings)
   - Dramatic colored rim lighting + floating particles (using simple `<mesh>` spheres, NEVER `<Stars>`)
3. **SMOOTH CAMERA MOVEMENT:** Animate `camera.position` and `camera.lookAt` smoothly inside `useFrame` or via Remotion `interpolate(frame, ...)` in EVERY scene (slow dolly zoom, orbit pan, dramatic low-angle push-in).
4. **NO REPETITION:** Change scene background color, lighting accent, camera angle, and 3D props every 4-5 seconds.
5. Do NOT render any captions, subtitles, or bottom text inside `CustomVideo.tsx` (captions are burned cleanly in FFmpeg post-processing).

Script:
{script_text}

Word timings (`public/words.json`):
{words_json[:18000]}

Imports & wrapper reference (`src/videos/NvidiaV4.tsx` top):
{nvidia_v4[:3500]}

Helpers (`src/style/kit.tsx`):
{kit_tsx[:9000]}

Extra (`src/style/extra.tsx`):
{extra_tsx[:9000]}

Props (`src/style/props.tsx`):
{props_tsx[:6000]}

Current `src/Root.tsx`:
{root_tsx}

Return ONLY valid JSON:
{{
  "custom_video_tsx": "full TypeScript code for src/videos/CustomVideo.tsx exporting CustomVideo",
  "root_tsx": "updated src/Root.tsx registering Composition id='CustomVideo' with width={W} height={H} fps={30} and exact total durationInFrames matching words.json end time * 30"
}}
CRITICAL: Use ONLY imports and exact prop signatures from kit.tsx, extra.tsx, props.tsx. NEVER use <Stars> anywhere. Include <Audio src={{staticFile("mix.wav")}} />."""

gen = json.loads(ask_gemini(code_prompt, as_json=True))
custom_path = eng_dir / "src/videos/CustomVideo.tsx"
custom_path.parent.mkdir(parents=True, exist_ok=True)
custom_path.write_text(clean_tsx(gen["custom_video_tsx"]), encoding="utf-8")
(eng_dir / "src/Root.tsx").write_text(gen["root_tsx"], encoding="utf-8")

gl = (pack_root / ".gl-flag").read_text().strip() if (pack_root / ".gl-flag").exists() else "swangle"
out_mp4 = Path("remotion_video.mp4").resolve()

for attempt in range(2):
    res = subprocess.run(
        ["npx", "remotion", "render", "CustomVideo", str(out_mp4), f"--gl={gl}", "--concurrency=4", "--log=error"],
        cwd=str(eng_dir), capture_output=True, text=True
    )
    if res.returncode == 0 and out_mp4.exists():
        tmp_c = out_mp4.with_name("compressed.mp4")
        ff_cmd = ["ffmpeg", "-y", "-i", str(out_mp4)]
        if not is_long:
            ass_file = out_mp4.with_name("captions.ass")
            build_ass_subtitles(pub_dir / "words.json", ass_file)
            ff_cmd += ["-vf", "ass=captions.ass"]
        ff_cmd += [
            "-c:v", "libx264", "-crf", "27", "-preset", "fast",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(tmp_c)
        ]
        subprocess.run(ff_cmd, cwd=str(out_mp4.parent), check=True)
        tmp_c.replace(out_mp4)
        print("SUCCESS: compressed remotion_video.mp4 ready!")
        raise SystemExit(0)
    print(f"Render attempt {attempt+1} failed:\n{res.stderr[-2500:]}")
    if attempt == 0:
        fix = json.loads(ask_gemini(
            f"Fix the TypeScript/Remotion error in `CustomVideo.tsx` or `Root.tsx` (NEVER use <Stars>):\n{res.stderr[-2500:]}\n\n"
            f"extra.tsx:\n{extra_tsx[:6000]}\n\n"
            f"CustomVideo.tsx:\n{custom_path.read_text()}\n\nRoot.tsx:\n{(eng_dir / 'src/Root.tsx').read_text()}\n\n"
            'Return ONLY JSON: {"custom_video_tsx": "...", "root_tsx": "..."}',
            as_json=True
        ))
        custom_path.write_text(clean_tsx(fix["custom_video_tsx"]), encoding="utf-8")
        (eng_dir / "src/Root.tsx").write_text(fix["root_tsx"], encoding="utf-8")

raise RuntimeError("Remotion render failed after retry")
            
