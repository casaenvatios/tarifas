"""Publica en el canal el aviso de la oferta de Reyes: «inicio» o «ultimo» (6 de enero). Solo vive en esta rama."""
import datetime as dt
import json
import os
import sys

import telegram_diario as tg

COMUN = ('Son 7 días gratis, luego 9,99 € el primer año y después 19,99 € al año. Solo si nunca has tenido Premium. '
         'Se renueva sola y la cancelas cuando quieras en Google Play.\n\n'
         'La app enseña 19,99 €: los 9,99 € salen en la pantalla de pago de Google Play, antes de confirmar.\n\n'
         'La app es gratis y este canal también: Premium añade tu consumo hora a hora con Datadis, límite de gasto al mes '
         'y avisos si aparece una tarifa mejor.')
TEXTOS = {
    'inicio': ('oferta-1.jpg', '<b>Premium de Casa en Vatios a mitad de precio hasta el 6 de enero</b>\n\n' + COMUN),
    'ultimo': ('oferta-2.jpg', '<b>Último día: Premium de Casa en Vatios a mitad de precio</b>\n\nHasta las 23:59 de hoy.\n\n' + COMUN),
}

cual = sys.argv[1]
foto, pie = TEXTOS[cual]
if len(sys.argv) > 2:
    print(pie, len(pie))
    sys.exit()
hoy = dt.datetime.now(tg.MADRID).date()
if hoy > dt.date(2027, 1, 6) or (cual == 'ultimo' and hoy != dt.date(2027, 1, 6)):
    tg.salir('Fuera de fechas. No se publica.', 1)
m = tg.llamar(os.environ['TELEGRAM_BOT_TOKEN'].strip(), 'sendPhoto',
              {'chat_id': os.environ['TELEGRAM_CANAL'], 'caption': pie, 'parse_mode': 'HTML',
               'reply_markup': json.dumps({'inline_keyboard': [[{'text': 'Abrir en Google Play', 'url': tg.APP}]]})}, foto=foto)
print('Publicado, mensaje', m['message_id'])
