#!/usr/bin/env python3
"""Télécharge les clips terminés depuis une réponse JSON get_flow_run_status sauvegardée."""
import json, os, subprocess, sys
MAP = {"gfAhwURhPHQcmREbXf4p": "v03", "tincNqfNylktfDSKNWyc": "v04", "LIoysmEsn5LDpdXoem6s": "v08",
       "8Rb465adM8qIeRq56pe3": "v10", "xzXqtJ46fhlKKnjv47rq": "v11", "j2MJDaF4Dv88iHCgVOVI": "v14",
       "nyQsCeapmxeljQJ2WkNg": "v15", "2rUnxSdPCXUMqTeIR7DH": "v16", "mjA6G41bYTfqrpjOiJhA": "v17"}
d = json.load(open(sys.argv[1]))
for g in d["generations"]:
    name = MAP.get(g["id"])
    out = f"/home/user/VILLA-MOTION/video01/vid/{name}.mp4"
    if name and g["status"] == "completed" and not os.path.exists(out):
        subprocess.run(["curl", "-sS", "-o", out, g["content_url"]], check=True)
        print("ok", name)
    elif name:
        print(name, g["status"], "(déjà là)" if os.path.exists(out) else "")
