"""Publica cada domingo en el canal de Telegram un vídeo del canal de YouTube con una introducción corta.

Corre en GitHub Actions (.github/workflows/telegram-video.yml), sin ninguna IA. Orden:
  1. el vídeo largo más nuevo, si salió en los últimos 7 días y aún no se ha publicado aquí;
  2. si no, el siguiente de telegram-videos.json (con su introducción escrita a mano);
  3. si no, el más antiguo del canal que falte.
Los que no están en la lista llevan como introducción el primer párrafo de su descripción en YouTube.
Los publicados se apuntan en la rama telegram-videos-estado, así no se repite ninguno.

Uso:
  python telegram_video.py             espera a las 12:00 de Madrid, publica y deja la marca en estado/
  python telegram_video.py --ensayo    enseña qué saldría, no publica
  --video ID                           publica ese vídeo ya, aunque no sea domingo o ya saliera
  --feed ARCHIVO                       lee de un archivo la lista de vídeos del canal (pruebas)
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import promocion_diaria as promo
import telegram_diario as tg

# «UULF» + el id del canal sin «UC»: solo vídeos largos, sin Shorts.
FEED = 'https://www.youtube.com/feeds/videos.xml?playlist_id=UULFxjPUF_EM5W_WboSfIOnvxw'
LISTA = os.path.join(promo.AQUI, 'telegram-videos.json')
RAMA_ESTADO = 'telegram-videos-estado'
HORA = dt.time(12, 0)
NOVEDAD = dt.timedelta(days=7)
MAX_INTRO = 350


def descargar(url, cabeceras=None):
    """(código, contenido). Reintenta los fallos de red y del servidor; código 0 si no hay manera."""
    codigo = 0
    for intento in range(3):
        if intento:
            time.sleep(10)
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'casaenvatios', **(cabeceras or {})})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            codigo = e.code
            if codigo in (400, 401, 403, 404):
                break
        except OSError:
            codigo = 0
    return codigo, b''


# ---------------------------------------------------------------- vídeos

def leer_feed(xml):
    ns = {'a': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015',
          'm': 'http://search.yahoo.com/mrss/'}
    return [{'id': e.findtext('yt:videoId', '', ns), 'titulo': e.findtext('a:title', '', ns),
             'fecha': dt.datetime.fromisoformat(e.findtext('a:published', '', ns)),
             'intro': primer_parrafo(e.findtext('m:group/m:description', '', ns))}
            for e in ET.fromstring(xml).findall('a:entry', ns)]


def primer_parrafo(descripcion):
    """Primer párrafo, en una línea y cortado por una frase entera."""
    t = ' '.join(re.split(r'\n\s*\n', descripcion.strip())[0].split())
    if len(t) <= MAX_INTRO:
        return t
    corte = t[:MAX_INTRO]
    fin = max(corte.rfind(s) for s in ('. ', '? ', '! '))
    return corte[:fin + 1] if fin > 0 else corte.rsplit(' ', 1)[0] + '…'


def candidatos(feed, lista, publicados, ahora):
    """Vídeos por publicar, en el orden en que tocan."""
    escritos = {v['id']: v for v in lista}
    fuera = set(publicados) | {v['id'] for v in lista if v.get('saltar')}
    faltan = [escritos.get(v['id'], v) | {'fecha': v['fecha']} for v in feed if v['id'] not in fuera]
    nuevos = sorted((v for v in faltan if ahora - v['fecha'] <= NOVEDAD), key=lambda v: v['fecha'], reverse=True)
    resto = sorted(faltan, key=lambda v: v['fecha'])
    orden, vistos = [], set()
    for v in nuevos + [v for v in lista if v['id'] not in fuera] + resto:
        if v['id'] not in vistos:
            vistos.add(v['id'])
            orden.append(v)
    return orden


def enlace(video):
    return f'https://www.youtube.com/watch?v={video}'


def es_publico(video):
    """Pregunta a YouTube: un vídeo borrado o privado no se anuncia."""
    codigo, _ = descargar('https://www.youtube.com/oembed?format=json&url=' + urllib.parse.quote(enlace(video), safe=''))
    if codigo == 200:
        return True
    if codigo in (400, 401, 403, 404):
        print(f'El vídeo {video} no está público ({codigo}). Se salta.')
        return False
    tg.salir(f'YouTube no responde ({codigo}). Lo intentará otra pasada.', 1)


# ---------------------------------------------------------------- estado

def leer_estado():
    """Si no se puede leer, para: mejor no publicar que repetir."""
    cab = {'Accept': 'application/vnd.github.raw+json'}
    if os.environ.get('GITHUB_TOKEN'):
        cab['Authorization'] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    codigo, datos = descargar(f'https://api.github.com/repos/{promo.REPO}/contents/videos.json?ref={RAMA_ESTADO}', cab)
    if codigo == 404:
        return {'fecha': '', 'publicados': []}   # primera vez: la rama aún no existe
    if codigo != 200:
        tg.salir(f'No se puede leer qué vídeos se han publicado ({codigo}).', 1)
    return json.loads(datos)


def espera(ahora, ultima):
    """Segundos hasta la hora de publicar, o None si hoy no toca."""
    if ahora.weekday() != 6 or ultima == ahora.date().isoformat() or ahora.hour >= 20:
        return None
    s = max(0, (dt.datetime.combine(ahora.date(), HORA, tg.MADRID) - ahora).total_seconds())
    return s if s <= tg.ESPERA_MAX else None


# ---------------------------------------------------------------- mensaje

def texto(v):
    return f"<b>{html.escape(v['titulo'])}</b>\n\n{html.escape(v['intro'])}".strip()


def mensaje(v, canal):
    return {'chat_id': canal, 'text': texto(v), 'parse_mode': 'HTML',
            'link_preview_options': json.dumps({'url': enlace(v['id']), 'prefer_large_media': True}),
            'reply_markup': json.dumps({'inline_keyboard': [
                [{'text': 'Ver el vídeo en YouTube', 'url': enlace(v['id'])}],
                [{'text': 'App gratis en Google Play', 'url': tg.APP}]]})}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--ensayo', action='store_true')
    ap.add_argument('--video', default='')
    ap.add_argument('--feed')
    a = ap.parse_args()
    if a.video and not re.fullmatch(r'[\w-]{11}', a.video):
        tg.salir('El id de un vídeo de YouTube tiene 11 caracteres.', 1)

    token = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()
    canal = os.environ.get('TELEGRAM_CANAL', '').strip()
    if not a.ensayo and not (re.fullmatch(r'\d+:[\w-]+', token) and re.fullmatch(r'@\w{4,}', canal)):
        tg.salir('Falta TELEGRAM_BOT_TOKEN o TELEGRAM_CANAL, o no tienen la forma correcta.', 1)

    estado = leer_estado()
    if not a.ensayo and not a.video:
        s = espera(dt.datetime.now(tg.MADRID), estado['fecha'])
        if s is None:
            tg.salir('Hoy no toca, ya está publicado o es demasiado pronto. Nada que hacer.')
        print(f'Espera de {s / 60:.0f} min hasta las {HORA:%H:%M}.', flush=True)
        time.sleep(s)

    with open(LISTA, encoding='utf-8') as f:
        lista = json.load(f)
    if a.feed:
        with open(a.feed, 'rb') as f:
            feed = leer_feed(f.read())
    else:
        codigo, xml = descargar(FEED)
        feed = leer_feed(xml) if codigo == 200 else []
        if codigo != 200:
            print(f'No se puede leer la lista de vídeos del canal ({codigo}). Se usa solo la escrita a mano.')

    ahora = dt.datetime.now(tg.MADRID)
    if a.video:
        cola = [v for v in candidatos(feed, lista, [], ahora) if v['id'] == a.video]
    else:
        cola = candidatos(feed, lista, estado['publicados'], ahora)
    if a.ensayo:
        for n, v in enumerate(cola, 1):
            print(f"--- {n}. {enlace(v['id'])}\n{texto(v)}\n")
        return
    v = next((v for v in cola if es_publico(v['id'])), None)
    if not v:
        tg.salir('No queda ningún vídeo por publicar.', 1 if a.video else 0)

    tg.llamar(token, 'sendMessage', mensaje(v, canal))
    publicados = [i for i in estado['publicados'] if i != v['id']] + [v['id']]
    os.makedirs('estado', exist_ok=True)
    with open('estado/videos.json', 'w', encoding='utf-8') as f:
        json.dump({'fecha': ahora.date().isoformat(), 'publicados': publicados}, f, indent=1)
    promo.salida_github(publicado='true')
    print(f"Publicado {v['id']} en {canal}.")


if __name__ == '__main__':
    main()
