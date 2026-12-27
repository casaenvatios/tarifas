"""Material del post diario «precio de la luz hoy» de Casa en Vatios: historia de Instagram (vídeo
de 8 s con música) y post de TikTok (imagen + texto), para publicar a las 9:00 del día siguiente.

Corre en GitHub Actions (.github/workflows/promocion.yml), sin ninguna IA. Deja en --salida:
  historia-precio-luz-AAAA-MM-DD.mp4   vídeo de la historia de Instagram
  precio-luz-AAAA-MM-DD.jpg            imagen del post de TikTok
  meta.json                            día, hora, textos y URLs públicas de los dos archivos
El flujo sube esa carpeta a la rama «promo»; una rutina corta de Claude lee meta.json y programa
los dos posts en Metricool (esa cuenta no tiene API, solo el conector de Claude).

Uso: python promocion_diaria.py --salida out [--dia AAAA-MM-DD] [--pvpc pvpc.json] [--url-base URL]
Por defecto el día es mañana en Madrid (o el propio día si aún no son las 9:00). Si pvpc.json
aún no trae el día, lo pide directamente a ESIOS (Red Eléctrica); si tampoco está, termina sin error (la siguiente pasada lo reintenta).
Si la rama promo ya tiene el material de ese día, no hace nada.
Salida para GitHub Actions (GITHUB_OUTPUT): hay=true solo si hay material nuevo que publicar.
"""
import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

TZ = 'Europe/Madrid'
HORA = '09:00:00'
REPO = os.environ.get('GITHUB_REPOSITORY') or 'casaenvatios/tarifas'
URL_BASE = f'https://raw.githubusercontent.com/{REPO}/promo'
DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre',
         'octubre', 'noviembre', 'diciembre']
HASHTAGS = '#preciodelaluz #preciodelaluzhoy #pvpc #compararTarifasLuz #facturadelaluz'


# ---------------------------------------------------------------- datos

def dia_a_preparar():
    """El día del próximo post de las 9:00: mañana, o el propio día si la pasada llega de madrugada."""
    try:
        from zoneinfo import ZoneInfo
        ahora = dt.datetime.now(ZoneInfo(TZ))
    except Exception:  # noqa: BLE001  (sin base de zonas horarias: UTC+1 basta para decidir el día)
        ahora = dt.datetime.utcnow() + dt.timedelta(hours=1)
    return ahora.date() if ahora.hour < 9 else ahora.date() + dt.timedelta(days=1)


def precios_del_dia(dia, ruta_pvpc):
    """Lista de 24 precios (€/kWh) del día, o None si todavía no están publicados."""
    clave = dia.isoformat()
    try:
        p = json.load(open(ruta_pvpc, encoding='utf-8'))['dias'].get(clave, {}).get('p')
    except (OSError, ValueError, KeyError):
        p = None
    if p and len(p) == 24 and all(v is not None for v in p):
        return p
    try:
        import actualizar_pvpc as esios
        horas = esios.descargar_dia(dia)
        if horas:
            p = esios.convertir_dia(horas)['p']
            if len(p) == 24 and all(v is not None for v in p):
                print('Precios leídos directamente de ESIOS (pvpc.json aún no los traía).')
                return p
    except Exception as e:  # noqa: BLE001
        print(f'ESIOS no responde: {e}')
    return None


def ya_publicado(url_base, dia):
    """True si meta.json de la rama promo ya es de ese día (el material ya está hecho)."""
    try:
        with urllib.request.urlopen(f'{url_base}/meta.json', timeout=30) as r:
            return json.load(r).get('dia') == dia.isoformat()
    except Exception:  # noqa: BLE001  (sin rama o sin red: se genera)
        return False


def resumen(dia, p):
    s = sorted(p)
    imin, imax = p.index(min(p)), p.index(max(p))
    b = min(range(22), key=lambda i: sum(p[i:i + 3]))  # mejor franja de 3 horas
    return {'dia': dia, 'p': p, 'imin': imin, 'imax': imax, 'media': sum(p) / 24, 'b': b,
            'fecha': f'{DIAS[dia.weekday()]} {dia.day} de {MESES[dia.month - 1]}', 't1': s[7], 't2': s[15]}


def cent(v):
    return f'{v * 100:.1f}'.replace('.', ',')


def texto_tiktok(r):
    p = r['p']
    # la primera línea tiene que empezar por «Precio de la luz hoy» (la tarea de Metricool la usa para no duplicar)
    return (f"Precio de la luz hoy, {r['fecha']}: {cent(p[r['imax']])} c€/kWh a las {r['imax']} h, la hora más cara.\n\n"
            f"La hora más barata: de {r['imin']} a {r['imin'] + 1} h ({cent(p[r['imin']])} c€/kWh).\n"
            f"Si puedes, pon la lavadora o el lavavajillas de {r['b']:02d}:00 a {r['b'] + 3:02d}:00.\n\n"
            "Precio PVPC (tarifa regulada 2.0TD), término de energía sin impuestos. Fuente: Red Eléctrica.\n\n"
            "Precio de la luz hoy y mañana y comparador de tarifas con tu factura: "
            "app gratis Casa en Vatios en Google Play.\n"
            "https://play.google.com/store/apps/details?id=es.casaenvatios.app\n"
            "App independiente: no pertenece a CNMC, Datadis ni Red Eléctrica.\n\n"
            + HASHTAGS)


# ---------------------------------------------------------------- imagen

def fuente(peso, tam):
    from PIL import ImageFont
    win = {'Regular': 'segoeui', 'SemiBold': 'seguisb', 'Bold': 'segoeuib', 'ExtraBold': 'seguibl'}
    for ruta in (f'/usr/share/fonts/opentype/inter/Inter-{peso}.otf',
                 f'/usr/share/fonts/truetype/inter/Inter-{peso}.ttf',
                 f'C:/Windows/Fonts/{win[peso]}.ttf'):
        if os.path.exists(ruta):
            return ImageFont.truetype(ruta, tam)
    return ImageFont.load_default(tam)


def dibujar(r, salida_png):
    from PIL import Image, ImageDraw
    p = r['p']
    W, H, M = 1080, 1350, 72
    BG, INK, MUTED = (250, 248, 243), (28, 33, 38), (110, 116, 122)
    VERDE, AMAR, ROJO = (46, 160, 90), (236, 178, 46), (214, 69, 65)
    im = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(im)
    f = fuente
    d.text((M, 70), 'PRECIO DE LA LUZ', font=f('Bold', 34), fill=MUTED)
    d.text((M, 112), r['fecha'].capitalize(), font=f('ExtraBold', 72), fill=INK)
    col = lambda v: VERDE if v <= r['t1'] else (AMAR if v <= r['t2'] else ROJO)  # noqa: E731

    def tarjeta(x, y, w, titulo, valor, sub, c):
        d.rounded_rectangle((x, y, x + w, y + 190), 24, fill=(255, 255, 255), outline=(230, 226, 218), width=2)
        d.text((x + 28, y + 24), titulo, font=f('SemiBold', 28), fill=MUTED)
        d.text((x + 28, y + 64), valor, font=f('ExtraBold', 60), fill=c)
        d.text((x + 28, y + 138), sub, font=f('Regular', 28), fill=MUTED)

    cw = (W - 2 * M - 2 * 24) // 3
    imin, imax = r['imin'], r['imax']
    tarjeta(M, 250, cw, 'Más barata', f'{imin:02d}-{imin + 1:02d} h', cent(p[imin]) + ' c€/kWh', VERDE)
    tarjeta(M + cw + 24, 250, cw, 'Más cara', f'{imax:02d}-{imax + 1:02d} h', cent(p[imax]) + ' c€/kWh', ROJO)
    tarjeta(M + 2 * (cw + 24), 250, cw, 'Media', cent(r['media']), 'c€/kWh', INK)

    gx0, gx1, gy0, gy1 = M, W - M, 520, 1000
    d.text((M, 470), 'Hora a hora', font=f('Bold', 32), fill=INK)
    vmax = max(p) * 1.05
    bw = (gx1 - gx0) / 24
    for i, v in enumerate(p):
        h = (v / vmax) * (gy1 - gy0)
        x = gx0 + i * bw
        d.rounded_rectangle((x + 4, gy1 - h, x + bw - 4, gy1), 8, fill=col(v))
    for i in range(0, 24, 3):
        d.text((gx0 + i * bw + bw / 2, gy1 + 14), f'{i:02d}', font=f('SemiBold', 24), fill=MUTED, anchor='mt')
    d.line((gx0, gy1, gx1, gy1), fill=(210, 205, 196), width=2)

    b = r['b']
    d.rounded_rectangle((M, 1075, W - M, 1195), 24, fill=(232, 245, 236))
    d.text((M + 32, 1097), 'Lavadora o lavavajillas:', font=f('SemiBold', 30), fill=INK)
    d.text((M + 32, 1139), f'de {b:02d}:00 a {b + 3:02d}:00, la franja de 3 horas más barata',
           font=f('Regular', 30), fill=INK)
    d.text((M, 1232), 'Casa en Vatios', font=f('ExtraBold', 36), fill=INK)
    d.text((M, 1280), 'PVPC 2.0TD, término de energía sin impuestos. Fuente: Red Eléctrica.',
           font=f('Regular', 22), fill=MUTED)
    d.text((W - M, 1240), 'Descárgala en Google Play', font=f('SemiBold', 28), fill=VERDE, anchor='ra')
    im.save(salida_png)
    return im


# ---------------------------------------------------------------- nota de la oferta de Reyes

OFERTA_INI, OFERTA_FIN = dt.date(2026, 12, 28), dt.date(2027, 1, 6)


def gorro():
    """Gorro de Papá Noel de 300x270 con fondo transparente."""
    from PIL import Image, ImageDraw
    s = 4
    im = Image.new('RGBA', (300 * s, 270 * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def curva(a, b, c, n=40):
        return [(((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * b[0] + t * t * c[0]) * s,
                 ((1 - t) ** 2 * a[1] + 2 * (1 - t) * t * b[1] + t * t * c[1]) * s)
                for t in (i / n for i in range(n + 1))]
    d.polygon(curva((35, 205), (55, 20), (165, 25)) + curva((165, 25), (245, 30), (262, 120))
              + curva((262, 120), (225, 85), (205, 100)) + curva((205, 100), (235, 150), (240, 205)), fill=(205, 38, 44))
    d.polygon(curva((205, 100), (225, 85), (262, 120)) + curva((262, 120), (215, 70), (165, 70))
              + curva((165, 70), (190, 80), (205, 100)), fill=(165, 26, 32))
    d.ellipse([232 * s, 100 * s, 292 * s, 160 * s], fill=(255, 255, 255), outline=(214, 218, 222), width=2 * s)
    d.rounded_rectangle([15 * s, 188 * s, 260 * s, 246 * s], 29 * s, fill=(255, 255, 255), outline=(214, 218, 222), width=2 * s)
    return im.resize((300, 270), Image.LANCZOS)


def historia_con_nota(tarjeta):
    """La historia de 1080x1920 con una nota de la oferta encima de la imagen del precio."""
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.new('RGB', (1080, 1920), (250, 248, 243))
    im.paste(tarjeta, (0, 425))
    AN, AL, B = 850, 232, 40
    nota = Image.new('RGBA', (AN + 2 * B, AL + 2 * B), (0, 0, 0, 0))
    sombra = Image.new('RGBA', nota.size, (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rounded_rectangle([B, B + 8, B + AN, B + AL + 8], 18, fill=(60, 45, 0, 90))
    nota.alpha_composite(sombra.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(nota)
    d.rounded_rectangle([B, B, B + AN, B + AL], 18, fill=(255, 221, 89))
    tinta, x = (28, 33, 38), B + 165
    d.text((x, B + 24), 'Premium a mitad de precio', font=fuente('Bold', 40), fill=tinta)
    d.text((x, B + 74), '9,99 € el primer año', font=fuente('ExtraBold', 58), fill=(180, 28, 34))
    d.text((x, B + 150), 'Hasta el 6 de enero, con 7 días gratis.', font=fuente('SemiBold', 27), fill=tinta)
    d.text((x, B + 186), 'Luego 19,99 €/año. Solo si nunca has tenido Premium.', font=fuente('Regular', 25), fill=tinta)
    nota = nota.rotate(1.5, Image.BICUBIC, expand=True)
    im.paste(nota, (95, 175), nota)
    g = gorro().resize((225, 202), Image.LANCZOS).transpose(Image.FLIP_LEFT_RIGHT).rotate(12, Image.BICUBIC, expand=True)
    im.paste(g, (48, 172), g)
    return im


# ---------------------------------------------------------------- vídeo con música

def ffmpeg():
    ff = shutil.which('ffmpeg')
    if ff:
        return ff
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def musica(dia, salida_wav, segundos=8):
    """Trozo de una canción libre de derechos (cambia cada día). Devuelve la ruta o None."""
    base = os.environ.get('MUSICA_BASE', 'https://raw.githubusercontent.com/casaenvatios/tarifas/main/musica/')

    def leer(nombre):
        local = os.path.join(AQUI, 'musica', nombre)
        if os.path.exists(local):
            return open(local, 'rb').read()
        with urllib.request.urlopen(base + nombre, timeout=60) as resp:
            return resp.read()

    try:
        lineas = [l.split() for l in leer('lista.txt').decode('utf-8').splitlines()
                  if l.strip() and not l.lstrip().startswith('#')]
        n = dia.toordinal()
        archivo, inicios = lineas[n % len(lineas)][0], lineas[n % len(lineas)][1:] or ['0']
        inicios = [float(x) for x in ','.join(inicios).split(',') if x]
        ini = inicios[(n // len(lineas)) % len(inicios)]
        tmp = salida_wav + os.path.splitext(archivo)[1]
        open(tmp, 'wb').write(leer(archivo))
        subprocess.run([ffmpeg(), '-y', '-ss', str(ini), '-t', str(segundos), '-i', tmp,
                        '-af', f'afade=t=in:d=0.3,afade=t=out:st={max(0, segundos - 1):g}:d=1,loudnorm=I=-14:TP=-1.5',
                        '-ar', '44100', '-ac', '2', salida_wav], check=True, capture_output=True)
        os.remove(tmp)
        print(f'Música: {archivo} desde {ini:g} s')
        return salida_wav
    except Exception as e:  # noqa: BLE001
        print(f'Sin música ({e}); el vídeo saldrá mudo.')
        return None


def video(png, wav, salida_mp4):
    audio = ['-i', wav] if wav else ['-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=stereo']
    vf = ("scale=1080:-2,pad=1080:1920:0:(oh-ih)/2:color=0xFAF8F3,"
          "zoompan=z='min(zoom+0.0006,1.05)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=240:s=1080x1920:fps=30,"
          "format=yuv420p")
    subprocess.run([ffmpeg(), '-y', '-loop', '1', '-i', png, *audio, '-vf', vf, '-t', '8', '-r', '30',
                    '-c:v', 'libx264', '-profile:v', 'high', '-preset', 'medium', '-crf', '20',
                    '-c:a', 'aac', '-b:a', '128k', '-shortest', '-movflags', '+faststart', salida_mp4],
                   check=True, capture_output=True)


# ---------------------------------------------------------------- principal

def salida_github(**kv):
    ruta = os.environ.get('GITHUB_OUTPUT')
    if ruta:
        with open(ruta, 'a', encoding='utf-8') as f:
            for k, v in kv.items():
                f.write(f'{k}={v}\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dia', help='AAAA-MM-DD (por defecto, el del próximo post de las 9:00)')
    ap.add_argument('--pvpc', default=os.path.join(AQUI, 'pvpc.json'))
    ap.add_argument('--salida', default='out')
    ap.add_argument('--url-base', default=URL_BASE, help='URL pública donde acabarán los archivos')
    ap.add_argument('--forzar', action='store_true', help='generar aunque la rama promo ya lo tenga')
    a = ap.parse_args()
    dia = dt.date.fromisoformat(a.dia) if a.dia else dia_a_preparar()

    if not a.forzar and ya_publicado(a.url_base, dia):
        print(f'El material del {dia} ya está publicado. Nada que hacer.')
        salida_github(hay='false')
        return
    p = precios_del_dia(dia, a.pvpc)
    if not p:
        print(f'Aún no hay precios del {dia}. Se reintentará en la siguiente pasada.')
        salida_github(hay='false')
        return

    os.makedirs(a.salida, exist_ok=True)
    r = resumen(dia, p)
    png = os.path.join(a.salida, f'precio-luz-{dia}.png')
    im = dibujar(r, png)
    jpg = f'precio-luz-{dia}.jpg'
    mp4 = f'historia-precio-luz-{dia}.mp4'
    im.save(os.path.join(a.salida, jpg), quality=92)
    wav = musica(dia, os.path.join(a.salida, 'm.wav'))
    if OFERTA_INI <= dia <= OFERTA_FIN:
        historia_con_nota(im).save(png)
    video(png, wav, os.path.join(a.salida, mp4))
    os.remove(png)
    if wav and os.path.exists(wav):
        os.remove(wav)

    base = a.url_base.rstrip('/')
    meta = {'dia': dia.isoformat(), 'hora': HORA, 'zona': TZ,
            'instagram': {'tipo': 'STORY', 'media': f'{base}/{mp4}'},
            'tiktok': {'media': f'{base}/{jpg}', 'texto': texto_tiktok(r),
                       'titulo': f'Precio de la luz hoy, {dia.day} de {MESES[dia.month - 1]}'}}
    json.dump(meta, open(os.path.join(a.salida, 'meta.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f"Generado el material del {r['fecha']} en {a.salida}")
    salida_github(hay='true')


if __name__ == '__main__':
    main()
