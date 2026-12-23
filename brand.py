"""Generate the original TubeDrop application icon at build time."""
from PIL import Image, ImageDraw

icon = Image.new("RGBA", (512, 512))
canvas = ImageDraw.Draw(icon)
canvas.rounded_rectangle((8, 8, 504, 504), radius=125, fill="#244FE3")
canvas.polygon([(165, 102), (367, 215), (165, 328)], fill="white")
canvas.line([(130, 347), (130, 386), (382, 386), (382, 347)], fill="#80F4DD", width=34)
icon.save("icon.ico", sizes=[(s,s) for s in (16,24,32,48,64,128,256)])
