"""Rehace un corto ya montado: gancho grande los 2 primeros segundos y nueva tarjeta final.
Uso: python3 rehacer.py entrada.mp4 salida.mp4 "línea 1" "línea 2" [segundos_tarjeta_vieja=3]"""
import os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont
F = '/usr/share/fonts/opentype/inter/Inter-%s.otf'
f = lambda w, s: ImageFont.truetype(F % w, s)
W, H = 1080, 1920
src, out, l1, l2 = sys.argv[1:5]
vieja = float(sys.argv[5]) if len(sys.argv) > 5 else 3.0
tmp = tempfile.mkdtemp()

def envolver(d, txt, fuente, ancho):
    lin, act = [], ''
    for w in txt.split():
        p = (act + ' ' + w).strip()
        if d.textlength(p, font=fuente) <= ancho or not act: act = p
        else: lin.append(act); act = w
    return lin + [act]

# gancho: panel oscuro en el centro con dos líneas grandes (blanco + amarillo)
g = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(g)
f1, f2 = f('ExtraBold', 92), f('ExtraBold', 104)
a = envolver(d, l1, f1, W - 160); b = envolver(d, l2, f2, W - 160)
alto = len(a) * 112 + len(b) * 124 + 40
y0 = 960 - alto // 2
d.rounded_rectangle((40, y0 - 60, W - 40, y0 + alto + 40), 40, fill=(8, 20, 16, 235))
y = y0
for t in a: d.text((W/2, y), t, font=f1, fill=(255, 255, 255), anchor='mt'); y += 112
y += 40
for t in b: d.text((W/2, y), t, font=f2, fill=(240, 190, 70), anchor='mt'); y += 124
g.save(f'{tmp}/gancho.png')

# tarjeta final
im = Image.new('RGB', (W, H), (14, 92, 70)); d = ImageDraw.Draw(im)
d.text((W/2, 640), 'App gratis en Google Play', font=f('ExtraBold', 70), fill=(255, 255, 255), anchor='mm')
d.text((W/2, 790), 'Casa en Vatios', font=f('ExtraBold', 120), fill=(240, 190, 70), anchor='mm')
d.rounded_rectangle((200, 920, W-200, 1040), 60, fill=(255, 255, 255))
d.text((W/2, 980), 'Búscala: Casa en Vatios', font=f('Bold', 50), fill=(14, 92, 70), anchor='mm')
d.text((W/2, 1180), 'Precio de la luz hoy y mañana', font=f('SemiBold', 50), fill=(220, 240, 232), anchor='mm')
d.text((W/2, 1250), 'Compara tu tarifa con tu factura', font=f('SemiBold', 50), fill=(220, 240, 232), anchor='mm')
d.text((W/2, 1540), 'Vídeo completo: YouTube @Casaenvatios', font=f('Regular', 40), fill=(200, 225, 215), anchor='mm')
d.text((W/2, 1610), 'Medido en mi casa, no en el catálogo', font=f('Regular', 40), fill=(200, 225, 215), anchor='mm')
im.save(f'{tmp}/final.png')

dur = float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', src]))
cuerpo = dur - vieja
run = lambda *a: subprocess.run(['ffmpeg', '-v', 'error', '-y', *a], check=True)
run('-i', src, '-loop', '1', '-i', f'{tmp}/gancho.png', '-t', f'{cuerpo:.3f}',
    '-filter_complex', "[1:v]format=rgba,fade=t=out:st=1.8:d=0.25:alpha=1[g];[0:v][g]overlay=0:0:enable='lte(t,2.05)':shortest=1,fps=30,format=yuv420p[v]",
    '-map', '[v]', '-map', '0:a', '-c:v', 'libx264', '-crf', '20', '-preset', 'medium', '-c:a', 'aac', '-b:a', '160k', '-ar', '48000', '-ac', '2', f'{tmp}/a.mp4')
run('-loop', '1', '-t', '3.5', '-i', f'{tmp}/final.png', '-f', 'lavfi', '-t', '3.5', '-i', 'anullsrc=r=48000:cl=stereo',
    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-r', '30', '-c:a', 'aac', '-b:a', '160k', '-shortest', f'{tmp}/b.mp4')
open(f'{tmp}/l.txt', 'w').write(f"file '{tmp}/a.mp4'\nfile '{tmp}/b.mp4'\n")
run('-f', 'concat', '-safe', '0', '-i', f'{tmp}/l.txt', '-c:v', 'libx264', '-crf', '20', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', out)
print(out, round(cuerpo + 3.5, 1), 's')
