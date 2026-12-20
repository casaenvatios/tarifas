"""Cortos verticales (1080x1920) de Casa en Vatios a partir de un vídeo largo del canal.

Misma receta que los cortos 01-14 (promocion/cortos/cortos.py en el PC de Sergio): el tramo del vídeo
centrado sobre un fondo desenfocado, título de dos líneas arriba, subtítulos quemados y una tarjeta
final de 3 s («Vídeo completo en YouTube @Casaenvatios» + «Calcula lo tuyo con la app»).

Uso:
  python cortos_youtube.py --video v.mp4 --srt v.srt --plan plan.json --salida out

plan.json:
  {"video_id": "c7Tox-enqSo",
   "cortos": [{"n": "15", "inicio": "0:38", "fin": "1:07",
               "titulo": "Luces de Navidad:\\nmenos de 2 céntimos al día", ...}, ...]}
Los demás campos de cada corto (textos para Metricool) se copian tal cual a meta.json.
El inicio y el fin se ajustan al principio de la frase de subtítulos más cercana.
Deja en --salida corto-NN.mp4 por cada corto y meta.json con las URLs públicas (rama «cortos»).
"""
import argparse
import json
import os
import shutil
import subprocess

from PIL import Image, ImageDraw, ImageFont

REPO = os.environ.get('GITHUB_REPOSITORY') or 'casaenvatios/tarifas'
URL_BASE = f'https://raw.githubusercontent.com/{REPO}/cortos'
FUENTES = '/usr/share/fonts/opentype/inter'
F = FUENTES + '/Inter-%s.otf'
FFMPEG = shutil.which('ffmpeg') or 'ffmpeg'


def ts(t):
    h, m, s = t.replace(',', '.').split(':')
    return int(h) * 3600 + int(m) * 60 + float(s)


def mmss(t):
    partes = [float(x) for x in str(t).split(':')]
    seg = 0.0
    for p in partes:
        seg = seg * 60 + p
    return seg


def cues(path):
    out = []
    for b in open(path, encoding='utf-8-sig').read().replace('\r', '').strip().split('\n\n'):
        lineas = b.strip().split('\n')
        if len(lineas) < 3 or ' --> ' not in lineas[1]:
            continue
        a, z = lineas[1].split(' --> ')
        out.append((ts(a.strip()), ts(z.strip()), ' '.join(lineas[2:])))
    return out


def asstime(x):
    h = int(x // 3600)
    m = int(x % 3600 // 60)
    s = x % 60
    return f'{h}:{m:02d}:{s:05.2f}'


def esc(txt):
    return txt.replace('{', '(').replace('}', ')').replace('\n', ' ')


def endcard(path):
    W, H = 1080, 1920
    im = Image.new('RGB', (W, H), (14, 92, 70))
    d = ImageDraw.Draw(im)
    f = lambda w, s: ImageFont.truetype(F % w, s)  # noqa: E731
    d.text((W / 2, 700), 'Vídeo completo en YouTube', font=f('SemiBold', 54), fill=(220, 240, 232), anchor='mm')
    d.text((W / 2, 790), '@Casaenvatios', font=f('ExtraBold', 84), fill=(255, 255, 255), anchor='mm')
    d.text((W / 2, 1080), 'Calcula lo tuyo con la app', font=f('SemiBold', 54), fill=(220, 240, 232), anchor='mm')
    d.text((W / 2, 1170), 'Casa en Vatios', font=f('ExtraBold', 84), fill=(240, 190, 70), anchor='mm')
    d.text((W / 2, 1260), 'en Google Play', font=f('SemiBold', 54), fill=(220, 240, 232), anchor='mm')
    d.text((W / 2, 1700), 'Medido en mi casa, no en el catálogo', font=f('Regular', 40), fill=(200, 225, 215), anchor='mm')
    im.save(path)


def run(args, **kw):
    subprocess.run([FFMPEG, '-v', 'error', '-y', *args], check=True, **kw)


def corto(c, video, cs, out):
    n = c['n']
    i0, i1 = mmss(c['inicio']), mmss(c['fin'])
    # empieza en la frase que arranca más cerca del inicio pedido y acaba al final de la frase
    # que contiene el fin pedido
    s = min(cs, key=lambda q: abs(q[0] - i0))[0]
    e = min((q for q in cs if q[1] >= i1 - 0.3), key=lambda q: q[1], default=cs[-1])[1] + 0.4
    dur = e - s
    if not 8 <= dur <= 60:
        raise SystemExit(f'corto {n}: dura {dur:.1f} s; tiene que estar entre 8 y 60 s')
    t1, _, t2 = c['titulo'].partition('\n')
    ass = f"""[Script Info]
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: T,Inter ExtraBold,76,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,3,8,60,60,330,1
Style: S,Inter,62,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,1,0,0,0,100,100,0,0,1,4,0,8,80,80,1340,1
Style: H,Inter,40,&H00D0E8E0,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,2,2,60,60,120,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,{asstime(dur)},T,,0,0,0,,{esc(t1)}\\N{{\\c&H46BEF0&}}{esc(t2)}
Dialogue: 0,0:00:00.00,{asstime(dur)},H,,0,0,0,,Casa en Vatios · YouTube @Casaenvatios
"""
    for a, z, txt in cs:
        if z <= s or a >= e:
            continue
        ass += f'Dialogue: 0,{asstime(max(0, a - s))},{asstime(min(dur, z - s))},S,,0,0,0,,{esc(txt)}\n'
    open(f'{out}/{n}.ass', 'w', encoding='utf-8').write(ass)
    vf = (f'[0:v]split[a][b];[a]scale=-2:1920,crop=1080:1920,gblur=sigma=40,eq=brightness=-0.25[bg];'
          f'[b]scale=1080:-2[fg];[bg][fg]overlay=0:(H-h)/2-40,ass={n}.ass:fontsdir={FUENTES},fps=30,format=yuv420p[v]')
    body = f'{n}-body.mp4'
    run(['-ss', f'{s:.3f}', '-t', f'{dur:.3f}', '-i', os.path.abspath(video), '-filter_complex', vf,
         '-map', '[v]', '-map', '0:a', '-af', f'afade=t=out:st={dur - 0.4:.2f}:d=0.4,aresample=48000', '-ac', '2',
         '-c:v', 'libx264', '-crf', '21', '-preset', 'medium', '-c:a', 'aac', '-b:a', '160k', body], cwd=out)
    open(f'{out}/{n}.txt', 'w', encoding='utf-8').write(f"file '{body}'\nfile 'endcard.mp4'\n")
    nombre = f'corto-{n}.mp4'
    run(['-f', 'concat', '-safe', '0', '-i', f'{n}.txt', '-c:v', 'libx264', '-crf', '21', '-c:a', 'aac',
         '-b:a', '160k', '-movflags', '+faststart', nombre], cwd=out)
    for tmp in (body, f'{n}.txt', f'{n}.ass'):
        os.remove(f'{out}/{tmp}')
    print(f'corto {n}: {s:.2f}-{e:.2f} s, {dur + 3:.1f} s con la tarjeta final')
    return dict(c, archivo=nombre, media=f'{URL_BASE}/{nombre}', segundos=round(dur + 3, 1),
                tramo=[round(s, 2), round(e, 2)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True)
    ap.add_argument('--srt', required=True)
    ap.add_argument('--plan', required=True)
    ap.add_argument('--salida', default='out')
    a = ap.parse_args()
    plan = json.load(open(a.plan, encoding='utf-8'))
    os.makedirs(a.salida, exist_ok=True)
    cs = cues(a.srt)
    endcard(f'{a.salida}/endcard.png')
    run(['-loop', '1', '-t', '3', '-i', 'endcard.png', '-f', 'lavfi', '-t', '3', '-i', 'anullsrc=r=48000:cl=stereo',
         '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-r', '30', '-c:a', 'aac', '-b:a', '160k', '-shortest',
         'endcard.mp4'], cwd=a.salida)
    hechos = [corto(c, a.video, cs, a.salida) for c in plan['cortos']]
    os.remove(f'{a.salida}/endcard.png')
    os.remove(f'{a.salida}/endcard.mp4')
    meta = {k: v for k, v in plan.items() if k != 'cortos'}
    meta['cortos'] = hechos
    json.dump(meta, open(f'{a.salida}/meta.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
