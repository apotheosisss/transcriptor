"""Dibuja icono.ico: barras de sonido blancas sobre fondo azul."""
from PIL import Image, ImageDraw

img = Image.new("RGBA", (256, 256))
d = ImageDraw.Draw(img)
d.rounded_rectangle((8, 8, 248, 248), 56, fill="#1f5fbf")
for x, alto in zip((52, 90, 128, 166, 204), (50, 110, 150, 90, 40)):
    d.rounded_rectangle((x - 11, 128 - alto // 2, x + 11, 128 + alto // 2), 11, fill="white")
img.save("icono.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
