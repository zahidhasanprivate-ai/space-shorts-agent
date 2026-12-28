"""Makes one AI clip on a machine without a graphics card: a still picture from words, then a few seconds of film from it.

python tools/ai_clip.py scene.json outdir     scene.json: {"id": "3", "picture": "...", "motion": "...", "seed": 7}
Everything used is free for any use (Apache 2.0): FLUX.2 klein 4B, FastWan 2.2 5B, both run by stable-diffusion.cpp; TAEHV (MIT) turns the result into pictures."""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HF = "https://huggingface.co/{}/resolve/{}/{}"
MODELS = {
    "klein": ("leejet/FLUX.2-klein-4B-GGUF", "3b1f5a9dc3abb32238b053aeb3d823c30afdacbd", "flux-2-klein-4b-Q4_0.gguf"),
    "qwen": ("unsloth/Qwen3-4B-GGUF", "22c9fc8a8c7700b76a1789366280a6a5a1ad1120", "Qwen3-4B-Q4_K_M.gguf"),
    "vae": ("Comfy-Org/Flux-2-Klein-4B", "5b3abca5c0dc1ecd4eaf3340868d09063fc1c965", "split_files/vae/flux2-vae.safetensors"),
    "wan": ("Green-Sky/FastWan2.2-TI2V-5B-FullAttn-GGUF", "3e8fe5537b1200654868aa24ea8d0f4012fb3a1e", "FastWan2.2-TI2V-5B-q8_0.gguf"),
    "umt5": ("city96/umt5-xxl-encoder-gguf", "b535255bee98c2b0a59ea7c0ae2dcd0c6657b3b7", "umt5-xxl-encoder-Q4_K_M.gguf"),
}
# The full decoder of Wan needs more than two hours on such a machine; these small ones (MIT) need minutes. The better one first.
TINY = "https://raw.githubusercontent.com/madebyollin/taehv/9055eee0391548d1787938d040a161cbe396bf98/safetensors/{}.safetensors"
SMALL = ("taew2_2_super", "taew2_2")
STORE = Path("models")
WIDE, TALL, FRAMES, FPS = 480, 832, 81, 24


def get(name: str) -> str:
    if name in SMALL:
        file, url = f"{name}.safetensors", TINY.format(name)
    else:
        repo, rev, file = MODELS[name]
        url = HF.format(repo, rev, file)
    dest = STORE / Path(file).name
    if not dest.exists():
        STORE.mkdir(exist_ok=True)
        subprocess.run(["curl", "-sSfL", "--retry", "5", "--retry-all-errors", "-o", str(dest), url], check=True)
    return str(dest)


def sd(*args) -> None:
    subprocess.run(["bin/sd-cli", *map(str, args)], check=True)


def main() -> None:
    scene, out = json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    t = time.time()

    def lap(what):
        nonlocal t
        print(f"== {what}: {time.time() - t:.0f} s", flush=True)
        t = time.time()

    still, film, clip = out / "still.png", Path("film.avi"), out / "clip.mp4"
    models = [get(n) for n in ("klein", "qwen", "vae")]
    lap("picture models")
    sd("--diffusion-model", models[0], "--llm", models[1], "--vae", models[2], "-p", scene["picture"], "--cfg-scale", "1.0",
       "--sampling-method", "euler", "--steps", "4", "-W", "576", "-H", "1024", "-s", scene.get("seed", 7), "--diffusion-fa", "-o", still)
    lap("picture")
    models = [get(n) for n in ("wan", "umt5", *SMALL)]
    lap("film models")
    for n, small in enumerate(models[2:], 1):
        try:
            sd("-M", "vid_gen", "--diffusion-model", models[0], "--t5xxl", models[1], "--tae", small, "-i", still, "-p", scene["motion"],
               "--sampling-method", "lcm", "--steps", "3", "--cfg-scale", "1", "--sigmas", "1,0.757,0.522,0", "-W", WIDE, "-H", TALL,
               "--video-frames", FRAMES, "--fps", FPS, "--diffusion-fa", "-s", scene.get("seed", 7), "-o", film)
            break
        except subprocess.CalledProcessError:
            if n == len(SMALL) or time.time() - t > 600:  # it only pays to try again when it failed at once
                raise
            print(f"== {small} does not work here", flush=True)
    lap("film")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(film), "-vf", "scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
                    "crop=1080:1920,unsharp=5:5:0.6,fps=30", "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", str(clip)], check=True)
    lap("finish")


if __name__ == "__main__":
    main()
