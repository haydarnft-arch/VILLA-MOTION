#!/usr/bin/env python3
"""Monte une vidéo TikTok 9:16 : voix + images (Ken Burns) + sous-titres mot à mot.

Usage : python3 build.py video01
Le dossier doit contenir : script.txt, scenes.json, audio/voice.mp3, audio/words.json, img/sNN.png
(optionnel : audio/music.mp3)
"""
import json, os, re, subprocess, sys

W, H, FPS = 1080, 1920, 30
TEMPO = 0.95          # voix légèrement ralentie (hauteur conservée)
PAUSE = 0.30          # silence ajouté après chaque phrase
LONG_PAUSE = 0.80     # silence avant les moments forts
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")


def run(cmd):
    print("+", " ".join(cmd)[:200])
    subprocess.run(cmd, check=True)


def main(d, cfgname="scenes.json"):
    lines = [l.strip() for l in open(f"{d}/script.txt", encoding="utf-8") if l.strip()]
    cfg = json.load(open(f"{d}/{cfgname}", encoding="utf-8"))
    words = [w for w in json.load(open(f"{d}/audio/words.json"))["words"]
             if w["type"] == "word" and not re.fullmatch(r"\[.*\]", w["text"])]

    # --- associer les mots aux lignes du script
    per_line, k = [], 0
    for l in lines:
        n = len(l.split())
        per_line.append(words[k:k + n])
        k += n
    assert k == len(words), f"mots script {k} != transcription {len(words)}"

    # --- points de coupe entre les phrases
    cuts = [0.0]
    for i in range(len(lines) - 1):
        a, b = per_line[i][-1]["end"], per_line[i + 1][0]["start"]
        cuts.append((a + b) / 2)
    cuts.append(per_line[-1][-1]["end"] + 0.4)

    long_before = set(cfg.get("long_pause_before", []))
    # --- nouvelle timeline audio
    segs, t = [], 0.0
    for i in range(len(lines)):
        dur = (cuts[i + 1] - cuts[i]) / TEMPO
        pause = LONG_PAUSE if (i + 1) in long_before else PAUSE
        if i == len(lines) - 1:
            pause = 1.5
        segs.append({"src0": cuts[i], "src1": cuts[i + 1], "t0": t, "dur": dur, "pause": pause})
        t += dur + pause
    total = t

    def remap(i, ts):
        s = segs[i]
        return s["t0"] + (ts - s["src0"]) / TEMPO

    # --- audio : découpe + tempo + silences
    parts, labels = [], []
    for i, s in enumerate(segs):
        parts.append(f"[0:a]atrim={s['src0']:.3f}:{s['src1']:.3f},asetpts=PTS-STARTPTS,"
                     f"atempo={TEMPO},apad=pad_dur={s['pause']:.3f}[a{i}]")
        labels.append(f"[a{i}]")
    fc = ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(segs)}:v=0:a=1[voice]"
    music = f"{d}/audio/music.mp3"
    inputs = ["-i", f"{d}/audio/voice.mp3"]
    if os.path.exists(music):
        inputs += ["-stream_loop", "-1", "-i", music]
        fc += (f";[1:a]volume={cfg.get('music_volume', 0.12)},atrim=0:{total:.3f},"
               f"afade=t=in:d=1.5,afade=t=out:st={total-2.5:.3f}:d=2.5[m];"
               f"[voice]loudnorm=I=-15:TP=-1.5[v2];[v2][m]amix=inputs=2:duration=first:normalize=0[out]")
    else:
        fc += ";[voice]loudnorm=I=-15:TP=-1.5[out]"
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[out]",
         "-ar", "48000", "-c:a", "pcm_s16le", f"{d}/build_audio.wav"])

    if "shots" in cfg:
        import shots
        shots.render(d, cfg, total, run)
    else:
        # --- scènes vidéo
        scenes = cfg["scenes"]  # [{"img": "s01.png", "lines": [1]}, ...] lignes numérotées à partir de 1
        clips = []
        for j, sc in enumerate(scenes):
            first = sc["lines"][0] - 1
            start = segs[first]["t0"] if j > 0 else 0.0
            if j + 1 < len(scenes):
                end = segs[scenes[j + 1]["lines"][0] - 1]["t0"]
            else:
                end = total
            dur = end - start
            nf = max(1, round(dur * FPS))
            mode = sc.get("move", ["in", "out", "left", "right", "up"][j % 5])
            z0, z1 = (1.0, 1.12) if mode != "out" else (1.12, 1.0)
            z = f"({z0}+({z1}-{z0})*on/{nf})"
            if mode == "left":
                x, y = f"(iw-iw/zoom)*(1-on/{nf})", "(ih-ih/zoom)/2"
            elif mode == "right":
                x, y = f"(iw-iw/zoom)*on/{nf}", "(ih-ih/zoom)/2"
            elif mode == "up":
                x, y = "(iw-iw/zoom)/2", f"(ih-ih/zoom)*(1-on/{nf})"
            else:
                x, y = "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
            out = f"{d}/build_clip{j:02d}.mp4"
            vf = (f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},"
                  f"zoompan=z='{z}':x='{x}':y='{y}':d={nf}:s={W}x{H}:fps={FPS},"
                  f"vignette=PI/5,fade=t=in:st=0:d=0.12,format=yuv420p")
            run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", f"{d}/img/{sc['img']}",
                 "-vf", vf, "-frames:v", str(nf), "-c:v", "libx264", "-preset", "medium",
                 "-crf", "16", "-r", str(FPS), out])
            clips.append(out)
        with open(f"{d}/build_list.txt", "w") as f:
            for c in clips:
                f.write(f"file '{os.path.basename(c)}'\n")
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", f"{d}/build_list.txt",
             "-c", "copy", f"{d}/build_video.mp4"])

    # --- sous-titres ASS (1 à 3 mots, style TikTok)
    chunks = []
    for i, lw in enumerate(per_line):
        cur = []
        for w in lw:
            txt = w["text"].replace("«", "").replace("»", "").strip()
            if not txt:
                continue
            cur.append((txt, remap(i, w["start"]), remap(i, w["end"])))
            joined = " ".join(c[0] for c in cur)
            if re.search(r"[.,!?…]$", txt) or len(cur) >= 3 or len(joined) >= 13:
                chunks.append(cur)
                cur = []
        if cur:
            chunks.append(cur)
    def ts(x):
        x = max(0, x)
        h = int(x // 3600); m = int(x % 3600 // 60); s = x % 60
        return f"{h}:{m:02d}:{s:05.2f}"
    ev = []
    for n, c in enumerate(chunks):
        st = c[0][1]
        en = c[-1][2] + 0.35
        if n + 1 < len(chunks):
            en = min(en, chunks[n + 1][0][1])
        text = " ".join(x[0] for x in c)
        ev.append(f"Dialogue: 0,{ts(st)},{ts(en)},TT,,0,0,0,,"
                  r"{\fscx85\fscy85\t(0,90,\fscx100\fscy100)}" + text)
    ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: TT,Courier Prime,100,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,-1,0,0,0,100,100,-4,0,1,9,3,5,30,30,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(e.replace(",TT,,0,0,0,,", ",TT,,0,0,0,,{\\pos(540,1180)}", 1) for e in ev) + "\n"
    open(f"{d}/subs.ass", "w", encoding="utf-8").write(ass)

    # --- assemblage final
    out = f"{d}/" + cfg.get("output", "final.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-i", f"{d}/build_video.mp4", "-i", f"{d}/build_audio.wav",
         "-vf", f"ass={d}/subs.ass:fontsdir={FONT_DIR}", "-c:v", "libx264", "-preset", "slow",
         "-crf", "18", "-pix_fmt", "yuv420p", "-profile:v", "high", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", out])
    for f in os.listdir(d):
        if f.startswith("build_"):
            os.remove(os.path.join(d, f))
    print(f"OK {out}  durée ~{total:.1f}s")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"), *(sys.argv[2:3]))
