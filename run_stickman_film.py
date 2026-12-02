import os
import re
import sys
import wave
import shutil
import zipfile
import asyncio
import subprocess
from pathlib import Path
import requests
import edge_tts
import imageio_ffmpeg
from gtts import gTTS

FFMPEG = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TOPIC = os.environ.get("TOPIC", "The Stranger Who Left a Million Dollar Note at a Rainy Cafe").strip()
MODE = os.environ.get("MODE", "short").strip().lower()
IS_LONG = (MODE == "long")

MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
VOICES = ["en-US-AndrewNeural", "en-US-GuyNeural", "en-US-ChristopherNeural", "en-US-BrianNeural"]


def ask_gemini(prompt):
    for m in MODELS:
        if not GEMINI_API_KEY:
            break
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={GEMINI_API_KEY}",
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=40,
            )
            if r.status_code == 200:
                return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception as e:
            print(f"{m} failed: {e}")
    return ""


async def _edge_save(text, voice, out_mp3):
    await edge_tts.Communicate(text, voice).save(out_mp3)


def make_tts(text, out_wav):
    raw_mp3 = out_wav.replace(".wav", "_raw.mp3")
    ok = False
    for v in VOICES:
        try:
            asyncio.run(_edge_save(text, v, raw_mp3))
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


def fmt_ass(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass(sentences_with_dur, ass_path: Path):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,52,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,40,40,210,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    t_cur = 0.0
    for text, dur in sentences_with_dur:
        words = text.strip().split()
        if not words:
            t_cur += dur
            continue
        w_step = dur / len(words)
        for i in range(0, len(words), 3):
            chunk = words[i:i + 3]
            for j in range(len(chunk)):
                w_idx = i + j
                st = fmt_ass(t_cur + w_idx * w_step)
                en = fmt_ass(t_cur + (w_idx + 1) * w_step)
                parts = []
                for k, cw in enumerate(chunk):
                    safe = cw.replace("{", "").replace("}", "")
                    if k == j:
                        parts.append(r"{\c&H0015CCFA&}" + safe + r"{\c&H00FFFFFF&}")
                    else:
                        parts.append(safe)
                lines.append(f"Dialogue: 0,{st},{en},Default,,0,0,0,,{' '.join(parts)}")
        t_cur += dur
    ass_path.write_text("\n".join(lines), encoding="utf-8")


def build_full_film_js(total_dur: float, cuts: list[int]) -> str:
    t1 = round(total_dur * 0.25, 2)   # Act 1: Rainy Street walk -> 0..t1
    t2 = round(total_dur * 0.55, 2)   # Act 2: Cafe door open & walk in -> t1..t2
    t3 = round(total_dur * 0.85, 2)   # Act 3: Room table conversation -> t2..t3
    # Act 4: Symbolic / Final walk out -> t3..total_dur
    cuts_js = json.dumps(cuts)
    return f"""
const DUR = {total_dur:.2f};
const T1 = {t1}, T2 = {t2}, T3 = {t3};
const streetWalk = makeWalk({{pts:[[200,930],[1700,930]], t0:0.4, t1:T1-0.3, steps:10, s:0.68}});
const cafeWalk = makeWalk({{pts:[[DOOR.C,642],[DOOR.C-40,740],[1720,860]], t0:T1+1.5, t1:T2-1.0, steps:9, scale:cafeScale}});
const outWalk = makeWalk({{pts:[[1270,930],[400,930]], t0:T3+0.5, t1:DUR-0.4, steps:8, s:0.68}});

FILM = {{
  dur: DUR,
  cuts: {cuts_js},
  fadeIn: 0.4,
  fadeOut: 0.6,
  cam(s, u, t) {{
    if (t < T1) {{
      return {{x: lerp(700, 1450, easeIO(u)), y: 560, z: lerp(0.95, 1.15, ease(u)), b:[2,0.5,0]}};
    }} else if (t < T2) {{
      const zoom = s % 2 === 0 ? lerp(0.74, 0.92, ease(u)) : lerp(1.05, 0.85, ease(u));
      return {{x: lerp(1100, 1850, easeIO(u)), y: 580, z: zoom, b:[3,0.6,0]}};
    }} else if (t < T3) {{
      const focusX = s % 2 === 0 ? lerp(720, 820, ease(u)) : lerp(1180, 1080, ease(u));
      return {{x: focusX, y: 520, z: lerp(1.15, 1.35, ease(u)), b:[4,0.8,0]}};
    }} else {{
      return {{x: lerp(1200, 650, easeIO(u)), y: 560, z: lerp(1.0, 0.85, ease(u)), b:[2,0.5,0]}};
    }}
  }},
  draw(t, cam, s, u) {{
    if (t < T1) {{
      // ACT 1: Rainy Street
      let x = layer('sky', cam, 0.35); streetSky(x, 0.15);
      x = layer('bld', cam, 0.65); streetBuildings(x, 0.15);
      x = layer('gnd', cam); streetGround(x);
      const w = streetWalk.at(t);
      const p = walkPose({{x:w.c[0], y:standY(w.c[1], w.s), s:w.s, face:1, coat:true, hat:true, breath:t*2, mouth:talk(t,0,T1), blink:blinkAt(t,[2.1,5.4,9.2])}}, w);
      const a = layer('act', cam);
      softShadow(a, p.x, p.y+(STANDY+28)*p.s, 110*p.s, 14*p.s);
      actor(a, 'stranger', STRANGER, p, cam, 'rgba(180,210,255,0.9)', -1);
      const r = layer('rain', cam); drawRain(r, t, 1.0);
      comp([['sky', cam.b[0]], ['bld', cam.b[1]], ['gnd', 0], ['act', 0], ['rain', 0]]);
    }} else if (t < T2) {{
      // ACT 2: Cafe Entrance
      const open = ease(seg(t, T1+0.4, T1+1.5));
      const ang = open * 2.0;
      let x = layer('out', cam, 0.6); cafeOutside(x); camT(x, cam, 1); cafeRain(x, t);
      x = layer('wall', cam); cafeWall(x); cafeFloor(x);
      const w = cafeWalk.at(t);
      const inside = cafeWalk.U(t) > 0.15;
      const sp = walkPose({{x:w.c[0], y:standY(w.c[1], w.s), s:w.s, face:-1, hat:true, coat:true, breath:t*2, mouth:talk(t,T1,T2), blink:blinkAt(t,[T1+2,T1+6])}}, w);
      const v = layer('vl', cam); actor(v, 'stranger', STRANGER, sp, cam, 'rgba(255,190,150,1)', -1);
      const a = layer('act', cam); doorLight(a, open, sp);
      for (const lx of [300,860,1500,1950,2680]) pendant(a, lx, t, 0.2+open*0.5);
      const hp = {{x:440, y:600, s:0.86, face:1, noLegs:true, breath:t*2, look:0.7, mouth:talk(t,T1+3,T2), blink:blinkAt(t,[T1+3.5,T1+8])}};
      const h = layer('hero', cam); actor(h, 'hero', HERO, hp, cam);
      const d = layer('door', cam); doorLeaf(d, ang, 0);
      comp([['out', cam.b[0]]]);
      if (!inside) blit(ctx, L.vl, 0);
      blit(ctx, L.wall, cam.b[1]); cafeRefl(open, cam); blit(ctx, L.door, cam.b[1]*0.7); blit(ctx, L.act, cam.b[1]*0.45);
      if (inside) blit(ctx, L.vl, 0);
      blit(ctx, L.hero, 0);
    }} else if (t < T3) {{
      // ACT 3: Across the Table Conversation in Room
      let x = layer('room', cam); drawRoom(x, true, t);
      const p1 = {{x:650, y:560, s:1.0, face:1, noLegs:true, breath:t*2.1, mouth:talk(t,T2,T3), brow:0.4, look:0.8, blink:blinkAt(t,[T2+2,T2+6,T2+10])}};
      const p2 = {{x:1270, y:560, s:1.0, face:-1, noLegs:true, coat:true, breath:t*2.0, mouth:talk(t,T2+1.5,T3), brow:-0.2, look:-0.8, blink:blinkAt(t,[T2+3,T2+7.5])}};
      const a = layer('act', cam);
      actor(a, 'hero', HERO, p1, cam, 'rgba(255,215,160,0.8)', 1);
      actor(a, 'stranger', STRANGER, p2, cam, 'rgba(180,210,255,0.8)', -1);
      const tb = layer('tbl', cam); drawRoomTable(tb, true);
      comp([['room', cam.b[0]], ['act', 0], ['tbl', 0]]);
    }} else {{
      // ACT 4: Walking Back Into the Night
      let x = layer('sky', cam, 0.35); streetSky(x, 0.05);
      x = layer('bld', cam, 0.65); streetBuildings(x, 0.05);
      x = layer('gnd', cam); streetGround(x);
      const w = outWalk.at(t);
      const p = walkPose({{x:w.c[0], y:standY(w.c[1], w.s), s:w.s, face:-1, coat:true, hat:true, breath:t*2, mouth:talk(t,T3,DUR)}}, w);
      const a = layer('act', cam);
      softShadow(a, p.x, p.y+(STANDY+28)*p.s, 110*p.s, 14*p.s);
      actor(a, 'stranger', STRANGER, p, cam, 'rgba(180,210,255,0.9)', 1);
      const r = layer('rain', cam); drawRain(r, t, 0.9);
      comp([['sky', cam.b[0]], ['bld', cam.b[1]], ['gnd', 0], ['act', 0], ['rain', 0]]);
    }}
  }},
  plants() {{
    return {{stranger: [...streetWalk.plants(), ...cafeWalk.plants(), ...outWalk.plants()]}};
  }}
}};
say({t1+0.4:.2f}, 'door');
say({t1+1.5:.2f}, 'doorstop');
"""


def main():
    extract_dir = Path("stickman_kit")
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    with zipfile.ZipFile("stickman.zip", "r") as zf:
        zf.extractall(extract_dir)

    kit_root = next(extract_dir.rglob("SKILL.md")).parent.resolve()
    film_dir = Path("film_project").resolve()
    if film_dir.exists():
        shutil.rmtree(film_dir)

    shutil.copytree(kit_root / "engine", film_dir)
    shutil.copy2(kit_root / "templates" / "audio_mix.py", film_dir / "audio_mix.py")

    n_sent = "20" if IS_LONG else "11"
    dur_hint = "3 minutes" if IS_LONG else "55-58 seconds (around 145 words)"
    s_prompt = f'Write a gripping {n_sent}-sentence US English story narration ({dur_hint}, start sentence 1 with a 3-second shock hook, spell out ALL numbers in words with zero digits 0-9, plain text only, end with "Hit subscribe for more!") about: "{TOPIC}"'
    script = ask_gemini(s_prompt).strip().strip('"')
    if not script:
        script = (
            f"On a rainy night, a quiet stranger walked into a small cafe and changed everything. "
            f"Nobody at the counter knew what was hidden inside his wet coat pocket. "
            f"Every footstep echoed across the wooden floor as the rain hammered the glass. "
            f"He sat down slowly, ordered a single cup of black coffee, and waited. "
            f"Minutes later, he slid a folded envelope across the table without saying a word. "
            f"When the owner opened it, his hands began shaking immediately. "
            f"Inside was a handwritten note and a fortune worth one million dollars. "
            f"Years earlier, that same cafe owner had helped him survive his darkest night. "
            f"He had never forgotten the kindness shown to him when he had nothing left. "
            f"Before anyone could look up, the stranger vanished back into the storm. "
            f"Hit subscribe for more!"
        )
    if re.search(r"[0-9$%]", script):
        fixed = ask_gemini(f"Rewrite spelling out all numbers in words only:\n{script}").strip().strip('"')
        if fixed:
            script = fixed
    if "subscribe" not in script.lower():
        script = script.rstrip() + " Hit subscribe for more!"
    print("SCRIPT:", script)

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", script) if s.strip()]
    wavs, sent_durs = [], []
    for i, s in enumerate(sentences):
        w_path = str(film_dir / f"vo_{i:02d}.wav")
        d = make_tts(s, w_path)
        wavs.append(os.path.abspath(w_path))
        sent_durs.append((s, d))

    concat_txt = film_dir / "vo_concat.txt"
    concat_txt.write_text("\n".join(f"file '{w}'" for w in wavs), encoding="utf-8")
    full_vo = str(film_dir / "vo.wav")
    subprocess.run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", full_vo], check=True)
    total_dur = sum(d for _, d in sent_durs)
    print(f"Total duration: {total_dur:.2f}s")

    # Build cuts aligned to each sentence at 30fps
    cuts = [0]
    acc = 0.0
    for _, d in sent_durs:
        acc += d
        cuts.append(int(round(acc * 30)))
    cuts[-1] = int(round(total_dur * 30))

    (film_dir / "film.js").write_text(build_full_film_js(total_dur, cuts), encoding="utf-8")

    # Enable full-length voiceover + SFX in audio_mix.py
    mix_txt = (film_dir / "audio_mix.py").read_text(encoding="utf-8")
    mix_txt = mix_txt.replace("SFX, MUSIC, VOICE = True, False, None", 'SFX, MUSIC, VOICE = True, True, "vo.wav"')
    (film_dir / "audio_mix.py").write_text(mix_txt, encoding="utf-8")

    build_py = kit_root / "scripts" / "build.py"
    raw_out = film_dir / "raw_film.mp4"
    subprocess.run(
        [sys.executable, str(build_py), str(film_dir), "--out", str(raw_out), "--crf", "28"],
        check=True,
    )

    out_mp4 = "final_stickman_film.mp4"
    if IS_LONG:
        subprocess.run([
            FFMPEG, "-y", "-i", str(raw_out),
            "-vf", "scale=1280:720",
            "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out_mp4,
        ], check=True)
    else:
        ass_path = Path("film_captions.ass").resolve()
        build_ass(sent_durs, ass_path)
        subprocess.run([
            FFMPEG, "-y", "-i", str(raw_out),
            "-vf", "crop=ih*9/16:ih,scale=720:1280,ass=film_captions.ass",
            "-c:v", "libx264", "-preset", "slow", "-crf", "29", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out_mp4,
        ], check=True)

    print(f"DONE: {out_mp4} ({os.path.getsize(out_mp4)/(1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
