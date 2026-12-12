"""Rendu « plans rapides » : enchaîne des clips animés (Kling) et des images animées (fx.py),
avec recadrages gros plan / plan large, comme un vrai montage de dessin animé.

Chaque plan dans cfg["shots"] :
  {"t": 12.3, "vid": "v04.mp4", "ss": 1.0, "z": [1.0, 1.08], "f": "0.5:0.4"}
  {"t": 19.8, "img": "s06.png", "fx": "dust", "move": "in", "z": [1.0, 1.15], "f": "0.5:0.5", "flicker": 0.04}
Un plan dure jusqu'au "t" du plan suivant (le dernier jusqu'à la fin de la voix).
"""
import os, subprocess, sys

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))


def probe_dur(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout
    return float(out.strip())


def render(d, cfg, total, run):
    from concurrent.futures import ThreadPoolExecutor
    shots = cfg["shots"]
    clips = [f"{d}/build_shot{j:02d}.mp4" for j in range(len(shots))]
    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as ex:
        list(ex.map(lambda j: _one(d, shots, j, total, run), range(len(shots))))
    _concat(d, cfg, clips, run)


def _one(d, shots, j, total, run):
    if True:
        sh = shots[j]
        start = sh["t"]
        end = shots[j + 1]["t"] if j + 1 < len(shots) else total
        dur = end - start
        nf = max(1, round(dur * FPS))
        out = f"{d}/build_shot{j:02d}.mp4"
        z0, z1 = sh.get("z", [1.0, 1.06])
        fx_, fy_ = map(float, sh.get("f", "0.5:0.5").split(":"))
        fade = "fade=t=in:st=0:d=0.10," if sh.get("fadein", True) else ""
        if sh.get("bright"):
            fade = f"eq=brightness={sh['bright']}:gamma={1 + sh['bright'] * 3:.2f}," + fade
        if j == len(shots) - 1:
            fade += f"fade=t=out:st={max(0, dur - 1.2):.2f}:d=1.2,"
        if "vid" in sh:
            src = f"{d}/vid/{sh['vid']}"
            ss = sh.get("ss", 0.0)
            avail = probe_dur(src) - ss - 0.05
            speed = min(1.0, avail / dur) if avail > 0 else 1.0   # ralentit si le clip est trop court
            zexpr = f"{z0}+({z1}-{z0})*on/{nf}"
            xexpr = f"max(0,min(iw-iw/zoom,{fx_}*iw-iw/zoom/2))"
            yexpr = f"max(0,min(ih-ih/zoom,{fy_}*ih-ih/zoom/2))"
            vf = (f"setpts=PTS/{speed:.4f},fps={FPS},scale={W*2}:{H*2}:flags=lanczos,"
                  f"zoompan=z='{zexpr}':x='{xexpr}':y='{yexpr}':d=1:s={W}x{H}:fps={FPS},"
                  f"{fade}format=yuv420p")
            run(["ffmpeg", "-y", "-v", "error", "-ss", f"{ss:.3f}", "-i", src, "-vf", vf,
                 "-frames:v", str(nf), "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "16", out])
        else:
            tmp = out + ".raw.mp4"
            cmd = [sys.executable, os.path.join(HERE, "fx.py"), f"{d}/img/{sh['img']}", tmp,
                   "--dur", f"{nf / FPS:.4f}", "--fx", sh.get("fx", "none"), "--move", sh.get("move", "in"),
                   "--zoom", f"{z0}:{z1}", "--focus", sh.get("f", "0.5:0.5"),
                   "--flicker", str(sh.get("flicker", 0)), "--seed", str(j + 1)]
            run(cmd)
            run(["ffmpeg", "-y", "-v", "error", "-i", tmp, "-vf", f"{fade}format=yuv420p",
                 "-frames:v", str(nf), "-c:v", "libx264", "-preset", "medium", "-crf", "16", out])
            os.remove(tmp)


def _concat(d, cfg, clips, run):
    with open(f"{d}/build_list.txt", "w") as f:
        for c in clips:
            f.write(f"file '{os.path.basename(c)}'\n")
    grade = cfg.get("grade", "eq=saturation=1.06:contrast=1.03,vignette=PI/6,noise=alls=4:allf=t")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", f"{d}/build_list.txt",
         "-vf", f"{grade},format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
         f"{d}/build_video.mp4"])
