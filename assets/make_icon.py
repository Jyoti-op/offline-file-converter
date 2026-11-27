"""Draws assets/icon.ico (blue tile, two swap arrows). Run once before building."""
from pathlib import Path

from PIL import Image, ImageDraw

S = 512
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((16, 16, S - 16, S - 16), radius=110, fill=(37, 99, 235, 255))
w = (255, 255, 255, 255)
# top arrow  ->
d.rounded_rectangle((120, 170, 360, 214), radius=22, fill=w)
d.polygon([(340, 120), (420, 192), (340, 264)], fill=w)
# bottom arrow <-
d.rounded_rectangle((152, 298, 392, 342), radius=22, fill=w)
d.polygon([(172, 248), (92, 320), (172, 392)], fill=w)
out = Path(__file__).with_name("icon.ico")
img.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
img.resize((256, 256), Image.LANCZOS).save(out.with_name("icon.png"))
print("wrote", out)
