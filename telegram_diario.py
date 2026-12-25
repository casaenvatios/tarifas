"""Publica en el canal de Telegram de Casa en Vatios el precio de la luz (PVPC) de mañana.

Corre en GitHub Actions (.github/workflows/telegram.yml), sin ninguna IA. Reutiliza los precios, la
imagen y los cálculos de promocion_diaria.py. No escribe en pvpc.json ni en nada que lea la app.

GitHub lanza las tareas con horas de retraso, así que el flujo arranca a media tarde y este script
espera hasta que Red Eléctrica publica los precios (hacia las 20:15 de Madrid). Si todo falla y ya
es de madrugada, publica el precio «de hoy» antes de las 9:00.

Variables de entorno:
  TELEGRAM_BOT_TOKEN   secreto del repositorio. Nunca se escribe en archivos ni en el registro.
  TELEGRAM_CANAL       nombre público del canal, con @.
  GITHUB_TOKEN         para leer la marca del último día publicado (rama telegram-estado).

Uso:
  python telegram_diario.py                     espera, publica y deja la marca en --salida
  python telegram_diario.py --ensayo [--dia D]  solo genera imagen y texto, no publica
  python telegram_diario.py --comprobar         mira si el bot puede publicar en el canal
Con --dia no espera ni mira la marca: publica ese día aunque ya se hubiera publicado.
El domingo del cambio de hora de marzo (23 horas) no publica, igual que promocion_diaria.py.
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from zoneinfo import ZoneInfo

import promocion_diaria as promo

MADRID = ZoneInfo('Europe/Madrid')
WEB = 'https://casaenvatios.es/'
# «referrer» permite ver en Play Console cuántas instalaciones llegan del canal.
APP = ('https://play.google.com/store/apps/details?id=es.casaenvatios.app'
       '&referrer=utm_source%3Dtelegram%26utm_medium%3Dcanal')
RAMA_ESTADO = 'telegram-estado'
HORA_PRECIOS = dt.time(20, 17)   # desde cuándo se pregunta a Red Eléctrica
HORA_LIMITE = dt.time(23, 30)    # hasta cuándo se insiste; después lo intenta otra pasada
ESPERA_MAX = 5.25 * 3600         # un trabajo de GitHub dura como mucho 6 horas
CADA = 240                       # segundos entre intentos


def salir(mensaje, codigo=0):
    print(mensaje)
    sys.exit(codigo)


# ---------------------------------------------------------------- mensaje

def franja(ini, fin):
    return f'de {ini}:00 a {fin}:00'


def texto(r, manana):
    p, e = r['p'], html.escape
    cuando = 'mañana' if manana else 'hoy'
    return (f"<b>Precio de la luz {cuando}, {e(r['fecha'])}</b>\n\n"
            f"Más barata: {franja(r['imin'], r['imin'] + 1)}, {promo.cent(p[r['imin']])} céntimos/kWh\n"
            f"Más cara: {franja(r['imax'], r['imax'] + 1)}, {promo.cent(p[r['imax']])} céntimos/kWh\n"
            f"Media del día: {promo.cent(r['media'])} céntimos/kWh\n\n"
            f"Para la lavadora o el lavavajillas, mejor {franja(r['b'], r['b'] + 3)}.\n\n"
            "Tarifa regulada (PVPC), sin impuestos. Fuente: Red Eléctrica.")


def botones():
    return {'inline_keyboard': [[{'text': 'Ver hora a hora', 'url': WEB}],
                                [{'text': 'App gratis en Google Play', 'url': APP}]]}


# ---------------------------------------------------------------- Telegram

def llamar(token, metodo, campos, foto=None):
    """Llama a la API de bots. Los errores se cuentan sin enseñar nunca la dirección (lleva el token)."""
    sep = uuid.uuid4().hex
    partes = [f'--{sep}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
              for k, v in campos.items()]
    if foto:
        with open(foto, 'rb') as f:
            partes.append(f'--{sep}\r\nContent-Disposition: form-data; name="photo"; filename="precio.jpg"\r\n'
                          'Content-Type: image/jpeg\r\n\r\n'.encode() + f.read() + b'\r\n')
    partes.append(f'--{sep}--\r\n'.encode())
    for intento in range(3):
        # Sin campos (getMe) va sin cuerpo: Telegram rechaza un formulario vacío.
        req = urllib.request.Request(f'https://api.telegram.org/bot{token}/{metodo}',
                                     data=b''.join(partes) if campos else None,
                                     headers={'Content-Type': f'multipart/form-data; boundary={sep}'} if campos else {})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp)['result']
        except urllib.error.HTTPError as e:
            try:
                d = json.load(e)
            except ValueError:
                d = {}
            # Solo se repite si Telegram pide esperar: así no puede salir el mensaje dos veces.
            if e.code == 429 and intento < 2:
                time.sleep(min(int(d.get('parameters', {}).get('retry_after', 5)), 60) + 1)
                continue
            salir(f"Telegram ha rechazado {metodo}: {e.code} {d.get('description', '')}", 1)
        except OSError as e:
            salir(f'No se ha podido hablar con Telegram ({type(e).__name__}).', 1)


def comprobar(token, canal):
    bot = llamar(token, 'getMe', {})
    m = llamar(token, 'getChatMember', {'chat_id': canal, 'user_id': bot['id']})
    if m.get('status') != 'administrator' or not m.get('can_post_messages'):
        salir(f"El bot @{bot['username']} no puede publicar en {canal}: hazlo administrador "
              'con permiso para publicar mensajes.', 1)
    salir(f"Todo bien: el bot @{bot['username']} puede publicar en {canal}.")


# ---------------------------------------------------------------- qué día toca

def ultimo_publicado():
    """Último día publicado (AAAA-MM-DD) o ''. Si no se puede saber, para: mejor no publicar que repetir."""
    repo, gh = promo.REPO, os.environ.get('GITHUB_TOKEN', '')
    cab = {'Accept': 'application/vnd.github.raw+json', 'User-Agent': 'casaenvatios'}
    if gh:
        cab['Authorization'] = f'Bearer {gh}'
    url = f'https://api.github.com/repos/{repo}/contents/ultimo.json?ref={RAMA_ESTADO}'
    for intento in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=30) as resp:
                return json.load(resp)['dia']
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return ''   # primera vez: la rama aún no existe
            error = e.code
        except OSError as e:
            error = type(e).__name__
        time.sleep(5)
    salir(f'No se puede leer la marca del último día publicado ({error}).', 1)


def toca(ahora, ultimo):
    """(día, segundos que faltan para empezar a preguntar) o None si no hay nada que hacer."""
    if ahora.hour < 9:
        dia, espera = ahora.date(), 0
    else:
        dia = ahora.date() + dt.timedelta(days=1)
        inicio = dt.datetime.combine(ahora.date(), HORA_PRECIOS, MADRID)
        espera = max(0, (inicio - ahora).total_seconds())
    if ultimo >= dia.isoformat() or espera > ESPERA_MAX:
        return None
    return dia, espera


def esperar_precios(dia, ruta_pvpc):
    while True:
        p = promo.precios_del_dia(dia, ruta_pvpc)
        if p:
            return p
        ahora = dt.datetime.now(MADRID)
        if ahora.date() >= dia or ahora.time() >= HORA_LIMITE:
            return None
        print(f'{ahora:%H:%M} Aún no hay precios del {dia}.', flush=True)
        time.sleep(CADA)


# ---------------------------------------------------------------- principal

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dia', help='AAAA-MM-DD')
    ap.add_argument('--pvpc', default=os.path.join(promo.AQUI, 'pvpc.json'))
    ap.add_argument('--salida', default='out')
    ap.add_argument('--ensayo', action='store_true')
    ap.add_argument('--comprobar', action='store_true')
    a = ap.parse_args()

    token = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()
    canal = os.environ.get('TELEGRAM_CANAL', '').strip()
    if not a.ensayo:
        if not re.fullmatch(r'\d+:[\w-]+', token):
            salir('Falta el secreto TELEGRAM_BOT_TOKEN o no tiene la forma de un token de BotFather.', 1)
        if not re.fullmatch(r'@\w{4,}', canal):
            salir('TELEGRAM_CANAL tiene que ser el nombre público del canal, con @.', 1)
    if a.comprobar:
        comprobar(token, canal)

    if a.dia:
        dia = dt.date.fromisoformat(a.dia)
        p = promo.precios_del_dia(dia, a.pvpc)
    else:
        plan = toca(dt.datetime.now(MADRID), '' if a.ensayo else ultimo_publicado())
        if not plan:
            salir('Ya está publicado o es demasiado pronto. Nada que hacer.')
        dia, espera = plan
        if a.ensayo:
            p = promo.precios_del_dia(dia, a.pvpc)
        else:
            print(f'Toca el {dia}. Espera de {espera / 60:.0f} min hasta las {HORA_PRECIOS:%H:%M}.', flush=True)
            time.sleep(espera)
            p = esperar_precios(dia, a.pvpc)
    if not p:
        salir(f'No hay precios del {dia}.' + ('' if a.dia or a.ensayo else ' Lo intentará otra pasada.'))

    os.makedirs(a.salida, exist_ok=True)
    r = promo.resumen(dia, p)
    jpg = os.path.join(a.salida, 'precio.jpg')
    promo.dibujar(r, jpg)
    ahora = dt.datetime.now(MADRID)
    pie = texto(r, manana=dia > ahora.date())
    if a.ensayo:
        salir(f'{pie}\n\n({len(re.sub("<[^>]+>", "", pie))} caracteres; el máximo de Telegram es 1024)')

    # De noche llega sin sonido.
    silencio = ahora.hour >= 23 or ahora.hour < 8
    m = llamar(token, 'sendPhoto', {'chat_id': canal, 'caption': pie, 'parse_mode': 'HTML',
                                   'disable_notification': str(silencio).lower(),
                                   'reply_markup': json.dumps(botones())}, foto=jpg)
    os.makedirs('estado', exist_ok=True)
    with open('estado/ultimo.json', 'w', encoding='utf-8') as f:
        json.dump({'dia': dia.isoformat(), 'mensaje': m['message_id']}, f)
    promo.salida_github(publicado='true')
    print(f'Publicado el {dia} en {canal}.')


if __name__ == '__main__':
    main()
