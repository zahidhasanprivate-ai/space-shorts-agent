"""Render the same Bangla subtitle a few different ways, to see which one joins letters correctly.

    python tools/subtitle_check.py   (writes PNGs to work/subcheck/)
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent import video  # noqa: E402

out = Path("work/subcheck")
out.mkdir(parents=True, exist_ok=True)
video.write_ass("সূর্য প্রায় কমেন্টে ক্ষ্ম স্ত্র", "সূর্য নিভে গেলে কী হবে?", 5.0, out / "subs.ass")

variants = {
    "a_subtitles": "subtitles=subs.ass",
    "b_ass_complex": "ass=subs.ass:shaping=complex",
    "c_ass_simple": "ass=subs.ass:shaping=simple",
}
subprocess.run(["ffmpeg", "-version"], check=False)
for name, vf in variants.items():
    r = subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i",
         "color=c=0x223355:s=1080x1920:d=2", "-vf", vf, "-frames:v", "1", f"{name}.png"],
        cwd=out, capture_output=True, text=True,
    )
    print(name, "ok" if r.returncode == 0 else r.stderr[-500:])

# Pillow with libraqm, as an alternative to libass
try:
    from PIL import Image, ImageDraw, ImageFont, features

    print("Pillow raqm:", features.check("raqm"))
    font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf", 78)
    img = Image.new("RGB", (1080, 600), (34, 51, 85))
    ImageDraw.Draw(img).text((60, 200), "সূর্য প্রায় কমেন্টে ক্ষ্ম স্ত্র", font=font, fill="white")
    img.save(out / "d_pillow.png")
except Exception as e:  # noqa: BLE001
    print("Pillow test failed:", e)
