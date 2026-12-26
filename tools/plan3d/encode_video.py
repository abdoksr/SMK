"""Diaporama MP4 local des captures 3D de SMK. Nécessite FFmpeg avec libx264."""

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

FPS = 24
FIT = ("scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos,"
       "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=white,setsar=1,format=rgb24")


def encode(frames: Path, output: Path, seconds: float = 3) -> None:
    if not 1 / FPS <= seconds <= 60:
        raise ValueError("Durée requise entre 1/24 et 60 secondes par vue.")
    if output.suffix.lower() != ".mp4":
        raise ValueError("Choisir un nom de sortie .mp4.")
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Sortie déjà présente : {output}")
    images = sorted(frames.glob("frame-*.png"))
    if not images:
        raise ValueError("Aucune capture frame-0001.png dans ce dossier.")
    for index, image in enumerate(images, 1):
        if image.name != f"frame-{index:04d}.png" or not image.is_file() or image.is_symlink():
            raise ValueError(f"Série invalide. Fichier attendu : frame-{index:04d}.png")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("Installer FFmpeg avec libx264 et l’ajouter au PATH.")
    command = [ffmpeg, "-nostdin", "-v", "error", "-xerror", "-n"]
    ticks = round(seconds * FPS)
    # Normaliser chaque capture pour éviter la réinitialisation des filtres
    # temporels quand la taille du navigateur change entre deux captures.
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        for image in images:
            with image.open("rb") as source:
                subprocess.run(command + [
                    "-f", "image2pipe", "-c:v", "png", "-i", "pipe:0",
                    "-frames:v", "1", "-vf", FIT, "-update", "1", image.name,
                ], cwd=folder, stdin=source, check=True)
        subprocess.run(command + [
            "-framerate", f"{FPS}/{ticks}", "-start_number", "1",
            "-i", "frame-%04d.png", "-vf", f"fps={FPS}", "-an",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
            "-movflags", "+faststart", "video.mp4",
        ], cwd=folder, check=True)
        # Publication atomique sans écraser un fichier apparu pendant le rendu.
        os.link(Path(folder) / "video.mp4", output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path, help="Dossier local, frame-0001.png puis frame-0002.png, etc.")
    parser.add_argument("output", type=Path, help="Nouveau fichier .mp4 dans un dossier existant")
    parser.add_argument("--seconds", type=float, default=3, help="Secondes par vue, arrondies au 1/24 s (défaut 3)")
    args = parser.parse_args()
    try:
        encode(args.frames, args.output, args.seconds)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Échec du diaporama : {exc}\n")
    print(f"Diaporama sans son créé : {args.output}")


if __name__ == "__main__":
    main()
