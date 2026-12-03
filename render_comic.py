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
TOPIC = os.environ.get("TOPIC", "The Man Who Bought an Unlimited American Airlines Flight Pass").strip()
MODELS = ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]

W, H, FPS = 720, 1280, 24
OUT_MP4 = Path("comic_output.mp4")


def call_gemini(prompt: str) -> str:
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.7}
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


def generate_story_and_scenes(topic: str) -> dict:
    prompt = f"""Write a 55-second YouTube Shorts script for a US audience on: "{topic}"
Return ONLY valid JSON (no markdown fences) with this exact structure:
{{
  "scenes": [
    {{
      "narration": "Spoken sentence(s) for this scene. Spell out ALL numbers and years in words (e.g. nineteen eighty seven, two hundred fifty thousand).",
      "visual_brief": "Detailed animated scene: setting, topic-specific props (plane/ticket/court/vault/chart), and character movement (walking across room, pointing at board, shocked reaction, typing, celebrating)."
    }}
  ]
}}
Rules:
- Exactly 7 scenes, ~55 seconds total (~135-145 spoken words total).
- Scene 1 must be a strong 1-sentence hook.
- Scene 7 must end with the exact words: Hit subscribe for more!"""
    raw = call_gemini(prompt).strip()
    raw = re.sub(r"^```json\s*|^```\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
    return json.loads(raw)


def generate_canvas_js(topic: str, scenes: list) -> str:
    scenes_desc = "\n".join(
        f"Scene {i} (t0={s['t0']:.2f}s, t1={s['t1']:.2f}s): {s['visual_brief']}"
        for i, s in enumerate(scenes)
    )
    prompt = f"""You are an expert 2D Stickman Film animator.
Write ONLY JavaScript defining `function drawCustomScene(ctx, sceneIdx, p, t, t0, t1, W, H)` for: "{topic}".

IMPORTANT: A full articulated IK Stickman Film character rig (`playCharacter`) is ALREADY loaded globally!
Call it like this:
`playCharacter(ctx, {{ x: 220, floorY: 790, scale: 0.58, charType: 'HERO', action: 'walk', t, t0, t1, walkToX: 500, face: 1, mood: 'happy', talkNow: true, glasses: false, hat: false }})`
Parameters:
- `charType`: 'HERO' (coral hoodie), 'FRIEND' (gold), 'WOMAN' (teal), 'STRANGER' (dark trenchcoat), 'GUEST_A' (purple), 'GUEST_B' (navy suit).
- `action`: 'walk' (planted-foot natural walking from `x` to `walkToX`), 'point', 'type', 'shock', 'celebrate', 'talk'.
- `floorY`: ground Y coordinate (e.g., 780..850) where the shoes touch. `scale`: 0.48 to 0.65 fits 720x1280 nicely.
- `mood`: 'happy', 'serious', 'shocked', 'sad', 'angry'.

Here are the 7 unique scenes (`sceneIdx` 0..6, `p` 0..1 progress, `t` total seconds, `W=720`, `H=1280`):
{scenes_desc}

STRICT RULES:
1. EVERY sceneIdx (0..6) MUST draw a completely unique topic-specific background + props (sky/night, planes, tickets, courtrooms, offices, stock charts, vaults) AND use `playCharacter(...)` so the characters walk, gesture, and react naturally like a real human!
2. Keep all visuals and floorY above y=910 so bottom captions (y=960..1150) stay clear.
3. Return ONLY raw JavaScript starting with `function drawCustomScene(ctx, sceneIdx, p, t, t0, t1, W, H) {{` (no markdown fences)."""
    code = call_gemini(prompt).strip()
    code = re.sub(r"^```javascript\s*|^```js\s*|^```\s*|\s*```$", "", code, flags=re.MULTILINE).strip()
    return code


async def make_tts(text: str, out_mp3: str):
    import edge_tts
    comm = edge_tts.Communicate(text, "en-US-AndrewNeural")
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


STICKMAN_RIG_JS = r"""
const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));
const lerp=(a,b,t)=>a+(b-a)*t;
const ease=t=>{t=clamp(t);return t*t*(3-2*t)};
const seg=(t,a,b)=>clamp((t-a)/(b-a||1));
const blinkAt=(t,l)=>{for(const b of l)if(t>b&&t<b+.16)return Math.sin((t-b)/.16*Math.PI);return 0};
const talk=(t,a,b,sp=10)=>(t>a&&t<b)?(.22+.34*Math.abs(Math.sin(t*sp)*Math.sin(t*sp*.37+1))):0;
const ramp=(t,a,b,r=.14)=>{const u=seg(t,a,b);return u<r?u*u/(2*r*(1-r)):u>1-r?1-(1-u)*(1-u)/(2*r*(1-r)):(u-r/2)/(1-r)};
function limb(x,p0,p1,w0,w1,col){const dx=p1[0]-p0[0],dy=p1[1]-p0[1],l=Math.hypot(dx,dy)||1,nx=-dy/l,ny=dx/l;
 x.fillStyle=col;x.beginPath();x.moveTo(p0[0]+nx*w0/2,p0[1]+ny*w0/2);x.lineTo(p1[0]+nx*w1/2,p1[1]+ny*w1/2);
 x.arc(p1[0],p1[1],w1/2,Math.atan2(ny,nx),Math.atan2(ny,nx)+Math.PI,true);x.lineTo(p0[0]-nx*w0/2,p0[1]-ny*w0/2);
 x.arc(p0[0],p0[1],w0/2,Math.atan2(-ny,-nx),Math.atan2(-ny,-nx)+Math.PI,true);x.closePath();x.fill()}
function ik(s,t,a,b,dir){let dx=t[0]-s[0],dy=t[1]-s[1],d=Math.hypot(dx,dy);const reach=a+b-.5;let tt=t;
 if(d>reach){dx*=reach/d;dy*=reach/d;d=reach;tt=[s[0]+dx,s[1]+dy]}
 d=Math.max(d,Math.abs(a-b)+1);const ca=clamp((a*a+d*d-b*b)/(2*a*d),-1,1),ang=Math.atan2(dy,dx)+dir*Math.acos(ca);
 return {e:[s[0]+Math.cos(ang)*a,s[1]+Math.sin(ang)*a],h:tt}}
const INK='#1c1a2b';
const CHARS={
 HERO:{skin:'#F8E9CC',cloth:'#FF6B5E',hood:'#E4493F',hand:'#F8E9CC',face:INK,leg:'#2C2A49',shoe:'#17141F'},
 FRIEND:{skin:'#17141F',cloth:'#F6B73C',hood:'#D9962A',hand:'#17141F',face:'#FFFFFF',leg:'#3A2F55',shoe:'#17141F'},
 WOMAN:{skin:'#E9C6A0',cloth:'#2DB2AE',hood:'#187E86',hand:'#E9C6A0',face:INK,leg:'#2C2A49',shoe:'#17141F',hair:'#3A2230'},
 STRANGER:{skin:'#C9C3CF',cloth:'#2A2536',hood:'#191622',hand:'#C9C3CF',face:'#17141F',leg:'#17141F',shoe:'#0f0d15',coat:true},
 GUEST_A:{skin:'#17141F',cloth:'#7A56A0',hood:'#5C3F80',hand:'#17141F',face:'#FFFFFF',leg:'#2C2A49',shoe:'#17141F'},
 GUEST_B:{skin:'#E9C7A2',cloth:'#3A5C9A',hood:'#223A6C',hand:'#E9C7A2',face:INK,leg:'#2C2A49',shoe:'#17141F'}
};
const UA=102,FA=98,HR=96,TH=235,THIGH=130,SHIN=130,STANDY=TH+250,TW=215;
const standY=(floorY,s)=>floorY-(STANDY+22)*s;
function drawPerson(x,ch,p){x.save();x.translate(p.x,p.y);x.scale(p.s,p.s);const br=Math.sin(p.breath||0)*3,face=p.face||1;
 const ft=p.feet||{l:[-48,STANDY],r:[48,STANDY]};
 for(const k of (face<0?['r','l']:['l','r'])){const hip=[k=='l'?-46:46,TH-14],f=ft[k],r=ik(hip,f,THIGH,SHIN,face<0?1:-1);limb(x,hip,r.e,62,50,ch.leg);limb(x,r.e,r.h,50,38,ch.leg);
  x.fillStyle=ch.shoe;x.beginPath();x.roundRect(r.h[0]-(face<0?58:20),r.h[1]+6,78,28,13);x.fill()}
 if(p.bend){x.translate(0,TH-14);x.rotate(p.bend);x.translate(0,-(TH-14))}
 x.fillStyle=ch.hood;x.beginPath();x.ellipse(-8,-30+br,98,70,0,0,7);x.fill();
 if(ch.coat){const fl=p.flut||0,fa=Math.sin((p.time||0)*5.5),fb=Math.sin((p.time||0)*4.1+1),hem=TH+150;
  x.fillStyle=ch.cloth;x.beginPath();x.moveTo(-TW/2,70);x.quadraticCurveTo(-TW/2,-5,-TW/2+60,-8+br);x.lineTo(TW/2-60,-8+br);x.quadraticCurveTo(TW/2,-5,TW/2,70);
  x.quadraticCurveTo(TW/2+8,TH,TW/2+34+fl*(20+fa*20),hem+fb*fl*10);x.quadraticCurveTo(50,hem+24+fa*fl*12,0,hem+8);x.quadraticCurveTo(-60,hem+24-fb*fl*12,-TW/2-34-fl*(46+fb*20),hem-fa*fl*12);x.quadraticCurveTo(-TW/2-8,TH,-TW/2,70);x.closePath();x.fill();
  x.fillStyle=ch.hood;x.beginPath();x.moveTo(-70,-10);x.lineTo(0,70);x.lineTo(70,-10);x.lineTo(30,-16);x.lineTo(0,18);x.lineTo(-30,-16);x.closePath();x.fill()}
 else{x.fillStyle=ch.cloth;x.beginPath();x.moveTo(-TW/2,TH);x.lineTo(-TW/2,60);x.quadraticCurveTo(-TW/2,-5,-TW/2+60,-8+br);x.lineTo(TW/2-60,-8+br);x.quadraticCurveTo(TW/2,-5,TW/2,60);x.lineTo(TW/2,TH);x.quadraticCurveTo(0,TH+14,-TW/2,TH);x.closePath();x.fill();
  x.strokeStyle=ch.hood;x.lineWidth=14;x.lineCap='round';x.beginPath();x.arc(0,-8+br,52,.15*Math.PI,.85*Math.PI);x.stroke()}
 const sh={l:[-TW/2+34,34+br],r:[TW/2-34,34+br]},hd=p.hands||{};
 for(const k of ['l','r']){const s=sh[k],tgt=hd[k]||[s[0]+(k=='l'?-24:24),s[1]+UA+FA-14],side=k=='l'?1:-1;
  const dir=(p.walk?(face>0?1:-1):side),r=ik(s,tgt,UA,FA,dir);
  limb(x,s,r.e,66,54,ch.hood);limb(x,r.e,r.h,54,44,ch.hood);limb(x,s,r.e,58,48,ch.cloth);limb(x,r.e,r.h,46,38,ch.cloth);
  if(p.showH&&p.showH[k]){const a=Math.atan2(r.h[1]-r.e[1],r.h[0]-r.e[0]);x.save();x.translate(r.h[0],r.h[1]);x.rotate(a);x.fillStyle=ch.hand;x.beginPath();x.roundRect(-4,-12,32,24,12);x.fill();x.restore()}}
 x.save();x.translate(0,-HR-20+br);x.rotate(p.tilt||0);
 if(ch.hair){x.fillStyle=ch.hair;x.beginPath();x.moveTo(-HR-16,44);x.quadraticCurveTo(-HR-24,-HR-22,0,-HR-16);x.quadraticCurveTo(HR+24,-HR-22,HR+16,44);x.lineTo(-HR+18,62);x.closePath();x.fill()}
 x.fillStyle=ch.skin;x.beginPath();x.arc(0,0,HR,0,7);x.fill();
 const lk=p.look||0,fx=lk*46,fy=6,bl=p.blink||0;x.strokeStyle=ch.face;x.fillStyle=ch.face;x.lineCap='round';
 for(let i=0;i<2;i++){const e=(i?30:-30)+fx*(i?1.1:.9);x.lineWidth=8;
  if(p.laugh){x.beginPath();x.arc(e,fy+6,13,Math.PI*1.1,Math.PI*1.9);x.stroke()}
  else if(bl>.5){x.beginPath();x.moveTo(e-12,fy);x.lineTo(e+12,fy);x.stroke()}
  else{x.beginPath();x.ellipse(e,fy,7,13*(1-bl*1.6)+2+(p.wide||0)*4,0,0,7);x.fill()}
  const by=fy-30-(p.brow||0)*7,sl=(p.sad||0)*8*(i?-1:1);x.lineWidth=6;x.beginPath();x.moveTo(e-14,by+sl);x.lineTo(e+14,by-sl);x.stroke()}
 const m=p.mouth||0,my=fy+44,mx=fx*.95,mw=p.mouthW||26;x.lineWidth=7;x.beginPath();
 if((p.open||0)>.02){x.ellipse(mx,my+6,14+p.open*7,5+p.open*17,0,0,7);x.fill()}else{x.moveTo(mx-mw,my-m*5);x.quadraticCurveTo(mx,my+m*22,mx+mw,my-m*5);x.stroke()}
 if(p.glasses){x.fillStyle='#0d0b14';for(const s of [-1,1]){x.beginPath();x.roundRect(fx+s*32-26,fy-15,52,31,12);x.fill()}x.strokeStyle='#0d0b14';x.lineWidth=5;x.beginPath();x.moveTo(fx-8,fy-6);x.lineTo(fx+8,fy-6);x.stroke()}
 if(p.hat){x.fillStyle='#14111B';x.beginPath();x.ellipse(0,-68,150,20,0,0,7);x.fill();x.beginPath();x.moveTo(-82,-70);x.quadraticCurveTo(-78,-165,-30,-168);x.quadraticCurveTo(0,-154,30,-168);x.quadraticCurveTo(78,-165,82,-70);x.closePath();x.fill();x.fillStyle='#8E2F2C';x.fillRect(-81,-94,162,18)}
 x.restore();x.restore()}
function stepF(U,n){const q=U*n,i=Math.floor(q),f=q-i;return {st:clamp((i+.5)/n),sw:clamp(lerp((i-.5)/n,(i+1.5)/n,ease(f))),lift:Math.sin(f*Math.PI)*(U<1?1:0),even:i%2==0,f}}
function playCharacter(ctx, opts){
 const ch=CHARS[opts.charType||'HERO']||CHARS.HERO, s=opts.scale||0.56, t=opts.t||0, t0=opts.t0||0, t1=opts.t1||(t0+6);
 const floorY=opts.floorY||790, act=opts.action||'talk', mood=opts.mood||'happy';
 let x=opts.x||360, y=standY(floorY,s), face=opts.face||(opts.walkToX&&opts.walkToX<x?-1:1);
 const p={x,y,s,face,breath:t*2.4,time:t,blink:blinkAt(t,[t0+1.1,t0+3.4,t0+5.2]),open:opts.talkNow?talk(t,t0,t1):0};
 if(mood==='happy'){p.mouth=1;p.brow=.4}else if(mood==='shocked'){p.wide=1;p.brow=1.2;p.open=.7}else if(mood==='sad'){p.sad=1;p.mouth=-.6}else if(mood==='angry'){p.sad=-1;p.mouth=-.5}
 if(opts.glasses)p.glasses=true; if(opts.hat)p.hat=true;
 if(act==='walk'){
  const x2=opts.walkToX??(x+180), u=ramp(t,t0,t1,.14), cx=lerp(x,x2,u), F=stepF(u,5), moving=u>0&&u<1;
  const aX=lerp(x,x2,F.st), bX=lerp(x,x2,F.sw), bY=floorY-F.lift*36*s;
  const lW=F.even?[aX,floorY]:[bX,bY], rW=F.even?[bX,bY]:[aX,floorY], bob=Math.sin(F.f*Math.PI)*8*(moving?1:0)*s;
  p.x=cx; p.y=standY(floorY,s)-bob;
  const lat=42*s, toL=q=>[(q[0]-p.x)/s,(q[1]-p.y)/s-22];
  p.feet={l:toL([lW[0]-lat,lW[1]]),r:toL([rW[0]+lat,rW[1]])};
  if(moving){p.walk=true;p.flut=0.8;const sw=clamp(face*(rW[0]-lW[0])/s/110,-1,1);p.hands={l:[-96+sw*40,222],r:[96-sw*40,222]};}
 } else if(act==='point'){
  p.showH={r:true}; p.hands={l:[-92,210],r:[165*face,20+Math.sin(t*5)*16]}; p.look=face*0.6;
 } else if(act==='type'){
  p.bend=0.14*face; p.showH={l:true,r:true}; p.hands={l:[-40,120+Math.sin(t*20)*12],r:[60,120+Math.cos(t*20)*12]};
 } else if(act==='shock'){
  p.wide=1;p.brow=1.2;p.open=.75;p.showH={l:true,r:true};p.hands={l:[-115,-45+Math.sin(t*9)*8],r:[115,-45+Math.cos(t*9)*8]};
 } else if(act==='celebrate'){
  p.laugh=true;p.mouth=1;p.showH={l:true,r:true};p.hands={l:[-110,-90+Math.sin(t*7)*14],r:[110,-90+Math.sin(t*7)*14]};
 } else {
  p.showH={r:true}; p.hands={l:[-92,215],r:[105*face,115+Math.sin(t*4)*18]};
 }
 drawPerson(ctx,ch,p);
}
"""


def main():
    print(f"Generating Stickman-Rig Comic Video for: {TOPIC}")
    story = generate_story_and_scenes(TOPIC)
    scenes = story["scenes"]

    full_script = " ".join(s["narration"] for s in scenes)
    print("SCRIPT:", full_script)
    vo_mp3 = Path("vo.mp3")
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

    ass_path = Path("captions.ass")
    build_ass_captions(scenes, ass_path)

    js_code = generate_canvas_js(TOPIC, scenes)
    Path("custom_scenes.js").write_text(js_code, encoding="utf-8")
    chk = subprocess.run(["node", "--check", "custom_scenes.js"], capture_output=True, text=True)
    if chk.returncode != 0:
        print("Fixing JS syntax error:", chk.stderr)
        js_code = call_gemini(f"Fix the JavaScript syntax error ({chk.stderr}) in this code and return ONLY valid JS:\n{js_code}")
        js_code = re.sub(r"^```javascript\s*|^```js\s*|^```\s*|\s*```$", "", js_code.strip(), flags=re.MULTILINE).strip()

    scenes_json = json.dumps([{"t0": s["t0"], "t1": s["t1"]} for s in scenes])
    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>html,body{{margin:0;padding:0;overflow:hidden;background:#0c101c;}}</style>
</head><body>
<canvas id="c" width="{W}" height="{H}"></canvas>
<script>
const SCENES = {scenes_json};
const DURATION = {duration:.3f};
{STICKMAN_RIG_JS}
{js_code}
window.renderAt = function(t) {{
  const canvas = document.getElementById('c');
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, {W}, {H});
  ctx.fillStyle = '#0c101c';
  ctx.fillRect(0, 0, {W}, {H});
  let idx = SCENES.length - 1;
  for (let i = 0; i < SCENES.length; i++) {{
    if (t >= SCENES[i].t0 && t <= SCENES[i].t1) {{ idx = i; break; }}
  }}
  const sc = SCENES[idx];
  const p = Math.max(0, Math.min(1, (t - sc.t0) / Math.max(0.01, sc.t1 - sc.t0)));
  const zoom = 1.0 + p * 0.04;
  ctx.save();
  ctx.translate({W}/2, {H}/2);
  ctx.scale(zoom, zoom);
  ctx.translate(-{W}/2, -{H}/2);
  try {{
    drawCustomScene(ctx, idx, p, t, sc.t0, sc.t1, {W}, {H});
  }} catch (e) {{
    playCharacter(ctx, {{ x: 360, floorY: 800, scale: 0.6, charType: 'HERO', action: 'point', t, t0: sc.t0, t1: sc.t1, talkNow: true }});
  }}
  ctx.restore();
  ctx.fillStyle = '#1e293b';
  ctx.fillRect(0, 0, {W}, 8);
  ctx.fillStyle = '#facc15';
  ctx.fillRect(0, 0, {W} * Math.min(1, t / DURATION), 8);
}};
</script></body></html>"""
    html_path = Path("scene_render.html").resolve()
    html_path.write_text(html, encoding="utf-8")

    frames_dir = Path("frames")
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
