"""SMK P73. Sequential, two-thread renders in a private local Blender session."""
from pathlib import Path
import json
import subprocess
import tempfile
import html
import os
import struct
import bpy

ROOT = Path(__file__).resolve().parent
PROFILES = {"proof": (640, 8), "review": (1280, 36), "print": (1920, 80)}
SOURCES = {"outside": ("exterieur.py", "cadrage.json", "SMK.glb"),
           "inside": ("studio.py", "scene.json", "textiles.py")}


def load_jobs(root):
    data = json.loads((root / "serie.json").read_text(encoding="utf-8"))
    profiles = data.get("profile")
    rows = data.get("jobs")
    if data.get("format") != "SMK-SERIE-75" or profiles not in PROFILES:
        raise ValueError("Format ou qualité inconnus")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 6:
        raise ValueError("Série vide ou trop longue")
    for row in rows:
        if row.get("kind") not in SOURCES:
            raise ValueError("Vue incompatible")
    return profiles, rows, data.get("lang") == "en"


def valid(file, width):
    if not file.is_file() or file.stat().st_size < 128:
        return False
    with file.open("rb") as stream:
        header = stream.read(24)
        stream.seek(-12, 2)
        return (header[:8] == b"\x89PNG\r\n\x1a\n" and header[12:16] == b"IHDR"
                and struct.unpack(">2I", header[16:]) == (width, width * 5 // 8)
                and stream.read(8) == b"\0\0\0\0IEND")


def gallery(output, completed, en):
    label = "Interior" if en else "Intérieur"
    outside = "Exterior" if en else "Extérieur"
    pages = []
    for num, kind, mood in completed:
        title = f"{num}  /  {label if kind == 'inside' else outside}  ·  {html.escape(str(mood))}"
        pages.append(f'<figure><img alt="{title}" src="{num}.png"><figcaption>{title}</figcaption></figure>')
    title = "Concept study" if en else "Esquisse de présentation"
    doc = ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src \'self\'; style-src \'unsafe-inline\'">'
           '<title>SMK</title><style>body{background:#f7f4ed;color:#263d33;font:16px system-ui;max-width:1280px;'
           'margin:3vw auto;padding:0 3vw}h1{font:2em Georgia}figure{margin:2em 0;break-inside:avoid}'
           'img{width:100%;display:block}figcaption{padding:10px 0;border-bottom:1px solid #ccc}'
           '@page{size:A4 landscape;margin:12mm}@media print{h1{display:none}figure{margin:0;break-after:page}}</style>'
           f'<h1>SMK · {title}</h1>' + "".join(pages))
    dest=output/"index.html"
    tmp=output/".index.html.tmp"
    tmp.write_text(doc, encoding="utf-8")
    os.replace(tmp,dest)


def run():
    if not bpy.app.background:
        raise RuntimeError("Lancer dans une nouvelle session Blender en arrière-plan")
    profile,jobs,en = load_jobs(ROOT)
    width,samples = PROFILES[profile]
    out=ROOT/("SMK-"+profile)
    out.mkdir(exist_ok=True)
    completed=[]
    errors=[]
    for i,job in enumerate(jobs, 1):
        num=f"{i:02d}"
        kind=job["kind"]
        png=out/(num+".png")
        blend=out/(num+".blend")
        if valid(png,width) and blend.is_file() and blend.stat().st_size>128:
            print("SMK REPRISE", num, flush=True)
        elif png.exists() or blend.exists():
            errors.append(num+" • sortie incomplète à déplacer / move incomplete file")
            continue
        else:
            print("SMK",num,"/",len(jobs),kind,width,samples,flush=True)
            try:
                # A child process isolates scene state. No shell expansion or
                # manifest-provided command or pathname is ever evaluated.
                with tempfile.TemporaryDirectory(prefix=".smk-",dir=out) as work:
                    wd=Path(work)
                    script,*deps=SOURCES[kind]
                    for name in (script,*deps):
                        (wd/name).write_bytes((ROOT/num/name).read_bytes())
                    command=[bpy.app.binary_path,"--background","--factory-startup","--disable-autoexec",
                             "--threads","2","--python-exit-code","1","--python",str(wd/script),
                             "--",str(width),str(samples)]
                    with (out/(num+".log")).open("wb") as stream:
                        subprocess.run(command, cwd=wd, check=True, stdout=stream, stderr=subprocess.STDOUT)
                    base="SMK" if kind=="inside" else "Facade"
                    if not valid(wd/(base+".png"),width):
                        raise RuntimeError("PNG incomplet")
                    os.replace(wd/(base+".blend"),blend)
                    os.replace(wd/(base+".png"),png)
            except (OSError,RuntimeError,subprocess.CalledProcessError) as err:
                errors.append(num+" • "+type(err).__name__)
                continue
        completed.append((num,kind,job.get("mood","")))
        gallery(out, completed, en)
    if errors:
        raise RuntimeError("SMK " + " / ".join(errors))
    print("SMK OK",len(completed),profile,flush=True)


if __name__ == "__main__":
    run()
