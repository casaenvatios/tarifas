"""Web «Precio de la luz» (carpeta precio-luz/, publicada con GitHub Pages).

Escribe en HTML los precios que ya están en pvpc.json, para que Google los lea sin
ejecutar JavaScript:
  - precio-luz/index.html: el precio de hoy entre <!--PRE--> y <!--/PRE--> (al abrirla,
    el JavaScript lo vuelve a pintar con los datos del momento) y los enlaces a otros días
    entre <!--DIAS--> y <!--/DIAS-->.
  - precio-luz/dias/AAAA-MM-DD/index.html: una página por día desde DESDE.
  - precio-luz/dias/index.html: lista de días.
  - precio-luz/estilo.css (copiado del <style> de index.html) y precio-luz/sitemap.xml.

Solo lee pvpc.json y reglas.json; no toca nada que use la app.
Uso: python generar_web.py
"""
import datetime as dt
import html
import json
import os
import re
from zoneinfo import ZoneInfo

RAIZ = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(RAIZ, "precio-luz")
URL = "https://casaenvatios.github.io/tarifas/precio-luz/"
PLAY = "https://play.google.com/store/apps/details?id=es.casaenvatios.app"
DESDE = "2026-12-01"  # primer día con página propia

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
COL = {"barato": "#2ea05a", "medio": "#ecb22e", "caro": "#d64541"}


def fecha_larga(iso, año=True):
    d = dt.date.fromisoformat(iso)
    t = f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"
    return t + (f" de {d.year}" if año else "")


def eur(v, dec=3):
    return f"{v:.{dec}f}".replace(".", ",")


def hh(i):
    return f"{i:02d}"


def etiqueta(i, n):
    return f"{hh(i)}-{hh((i + 1) % 24)} h" if n == 24 else f"Tramo {i + 1}"


def analiza(p):
    n = len(p)
    orden = sorted(p)
    t1, t2 = orden[n // 3 - 1], orden[2 * n // 3 - 1]
    nivel = lambda v: "barato" if v <= t1 else ("medio" if v <= t2 else "caro")
    imin, imax = p.index(orden[0]), p.index(orden[-1])
    media = sum(p) / n
    b = min(range(n - 2), key=lambda i: sum(p[i:i + 3]))
    return dict(n=n, nivel=nivel, imin=imin, imax=imax, media=media, b=b, mejor=sum(p[b:b + 3]) / 3)


def tarjeta(t, v, s, c):
    return (f'<div class="tarjeta"><div class="t">{t}</div><div class="v" style="color:{c}">{v}</div>'
            f'<div class="s">{s}</div></div>')


def grafico(p, nivel):
    n, W, H, x0, y0 = len(p), 900, 300, 44, 14
    y1 = H - 28
    ancho = (W - x0 - 6) / n
    mx = max(p) * 1.08
    paso = 0.1 if mx > 0.3 else 0.05
    s = [f'<svg class="grafico" viewBox="0 0 {W} {H}" role="img" aria-label="Precio de la luz por horas">']
    v = 0.0
    while v <= mx:
        y = y1 - (v / mx) * (y1 - y0)
        s.append(f'<line x1="{x0}" x2="{W}" y1="{y:.1f}" y2="{y:.1f}" stroke="#eee8de"/>')
        s.append(f'<text x="{x0 - 6}" y="{y + 4:.1f}" text-anchor="end">{eur(v, 2)}</text>')
        v += paso
    for i, val in enumerate(p):
        h = (val / mx) * (y1 - y0)
        x = x0 + i * ancho
        s.append(f'<rect x="{x + 3:.1f}" y="{y1 - h:.1f}" width="{ancho - 6:.1f}" height="{h:.1f}" rx="4" '
                 f'fill="{COL[nivel(val)]}"><title>{etiqueta(i, n)}: {eur(val, 4)} €/kWh</title></rect>')
        if i % 3 == 0:
            s.append(f'<text x="{x + ancho / 2:.1f}" y="{H - 10}" text-anchor="middle">{hh(i) if n == 24 else i + 1}</text>')
    s.append("</svg>")
    return "".join(s)


def leyenda():
    return ('<p class="leyenda"><span style="--c:#2ea05a">Horas baratas</span>'
            '<span style="--c:#ecb22e">Normales</span><span style="--c:#d64541">Caras</span></p>')


def franja(a):
    b, n = a["b"], a["n"]
    return f"de {hh(b)}:00 a {hh((b + 3) % 24)}:00" if n == 24 else f"los tramos {b + 1} a {b + 3}"


def bloque_principal(iso, p0, f):
    """Lo mismo que pinta el JavaScript para «hoy» (con impuestos), sin la hora actual."""
    p = [v * f for v in p0]
    a = analiza(p)
    h = [f'<p class="fecha">Hoy, {fecha_larga(iso, False)}</p>',
         '<p class="nota">PVPC 2.0TD en €/kWh con impuesto eléctrico e IVA: lo que pagas por cada kWh, '
         'sin la potencia. Hora peninsular.</p><div class="tarjetas">',
         tarjeta("Media del día", eur(a["media"]), "€/kWh", "var(--tinta)"),
         tarjeta("Más barata", etiqueta(a["imin"], a["n"]), eur(p[a["imin"]]) + " €/kWh", COL["barato"]),
         tarjeta("Más cara", etiqueta(a["imax"], a["n"]), eur(p[a["imax"]]) + " €/kWh", COL["caro"]),
         tarjeta("Diferencia", f'{round((p[a["imax"]] / p[a["imin"]] - 1) * 100)} %',
                 "de la más barata a la más cara", "var(--tinta)"),
         "</div>",
         f'<p class="consejo"><strong>Lavadora, lavavajillas o coche:</strong> la franja de 3 horas más barata es '
         f'{franja(a)}, a una media de {eur(a["mejor"])} €/kWh.</p>',
         grafico(p, a["nivel"]), leyenda()]
    return "".join(h)


def tabla(p0, f, nivel):
    n = len(p0)
    filas = "".join(
        f'<tr><td><span class="punto" style="background:{COL[nivel(v * f)]}"></span>{etiqueta(i, n)}</td>'
        f'<td class="num">{eur(v * f, 4)}</td><td class="num">{eur(v, 4)}</td></tr>'
        for i, v in enumerate(p0))
    return ('<table><thead><tr><th>Hora</th><th style="text-align:right">Con impuestos (€/kWh)</th>'
            f'<th style="text-align:right">Sin impuestos (€/kWh)</th></tr></thead><tbody>{filas}</tbody></table>')


PIE = f"""<footer>
  <div class="envoltura">
    <p><strong style="color:#fff">Casa en Vatios</strong> · <a href="{PLAY}">App en Google Play</a> · <a href="https://www.youtube.com/@Casaenvatios" target="_blank" rel="noopener">Canal de YouTube</a></p>
    <p>Aviso: la información es orientativa. Casa en Vatios no es una comercializadora ni un asesor energético, y no pertenece a la CNMC, a Datadis, a Red Eléctrica ni a ningún organismo público.</p>
    <p>Fuentes: Red Eléctrica (<a href="https://www.esios.ree.es" target="_blank" rel="noopener">esios.ree.es</a>), precio voluntario para el pequeño consumidor, término de energía del PVPC 2.0TD. Impuesto eléctrico e IVA: los mismos que usa la app.</p>
  </div>
</footer>"""


def cabecera(raiz):
    return f"""<header class="top">
  <div class="envoltura">
    <a class="marca" href="{raiz}">
      <img src="{raiz}img/icono.png" alt="" width="40" height="40">
      <span>Casa en Vatios<small>Precio de la luz</small></span>
    </a>
    <nav class="top" aria-label="Secciones">
      <a href="{raiz}">Precio hoy</a>
      <a href="{raiz}dias/">Otros días</a>
      <a href="{raiz}#videos">Vídeos</a>
    </nav>
  </div>
</header>"""


def pagina_dia(iso, p0, f, fiscal, anterior, siguiente):
    p = [v * f for v in p0]
    a = analiza(p)
    n = a["n"]
    titulo = f"Precio de la luz el {fecha_larga(iso)} por horas (PVPC)"
    desc = (f"Precio de la luz PVPC del {fecha_larga(iso)}: la hora más barata, {etiqueta(a['imin'], n)} "
            f"({eur(p[a['imin']])} €/kWh), la más cara, {etiqueta(a['imax'], n)} ({eur(p[a['imax']])} €/kWh), "
            f"y la tabla hora a hora con y sin impuestos.")
    url = f"{URL}dias/{iso}/"
    nav = []
    if anterior:
        nav.append(f'<a class="boton claro" href="../{anterior}/">← {fecha_larga(anterior, False)}</a>')
    nav.append('<a class="boton claro" href="../">Todos los días</a>')
    if siguiente:
        nav.append(f'<a class="boton claro" href="../{siguiente}/">{fecha_larga(siguiente, False)} →</a>')
    pct = lambda x: eur(x * 100, 2).rstrip("0").rstrip(",") + " %"
    ld = {"@context": "https://schema.org", "@type": "WebPage", "name": titulo, "description": desc,
          "url": url, "inLanguage": "es-ES", "datePublished": iso,
          "isPartOf": {"@type": "WebSite", "name": "Casa en Vatios", "url": URL}}
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(titulo)} | Casa en Vatios</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="article">
<meta property="og:locale" content="es_ES">
<meta property="og:title" content="{html.escape(titulo)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:image" content="{URL}img/compartir.png">
<meta property="og:url" content="{url}">
<meta name="theme-color" content="#0b6e5e">
<link rel="icon" type="image/png" href="../../img/icono.png">
<link rel="stylesheet" href="../../estilo.css">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body>
{cabecera("../../")}
<main class="envoltura">
  <section>
    <h1 style="font-size:clamp(26px,4.5vw,38px);line-height:1.2;margin:0 0 10px">Precio de la luz el {fecha_larga(iso)}</h1>
    <p>Precio del PVPC (la tarifa regulada) hora a hora el {fecha_larga(iso)}. La hora más barata es {etiqueta(a['imin'], n)},
    a {eur(p[a['imin']])} €/kWh con impuestos, y la más cara, {etiqueta(a['imax'], n)}, a {eur(p[a['imax']])} €/kWh.
    La media del día es de {eur(a['media'])} €/kWh y la franja de 3 horas más barata para poner la lavadora es {franja(a)}.</p>
  </section>
  <div class="panel" style="margin-top:10px">
    <p class="nota">PVPC 2.0TD en €/kWh con impuesto eléctrico ({pct(fiscal['impuesto_electrico'])}) e IVA ({pct(fiscal['iva'])}), sin la potencia. Hora peninsular.</p>
    <div class="tarjetas">
      {tarjeta("Más barata", etiqueta(a['imin'], n), eur(p[a['imin']]) + " €/kWh", COL['barato'])}
      {tarjeta("Más cara", etiqueta(a['imax'], n), eur(p[a['imax']]) + " €/kWh", COL['caro'])}
      {tarjeta("Media del día", eur(a['media']), "€/kWh", "var(--tinta)")}
      {tarjeta("Sin impuestos", eur(sum(p0) / n), "€/kWh de media", "var(--tinta)")}
    </div>
    {grafico(p, a['nivel'])}
    {leyenda()}
    <h2 style="margin-top:22px">Tabla hora a hora</h2>
    {tabla(p0, f, a['nivel'])}
  </div>
  <p style="display:flex;gap:10px;flex-wrap:wrap;margin-top:22px">{''.join(nav)}</p>
  <div class="cta-final">
    <div>
      <h2>El precio de la luz de hoy, en tu móvil</h2>
      <p>Mira <a href="../../" style="color:#fff">el precio de hoy y mañana</a> o descarga la app: gratis, sin registro y sin anuncios.</p>
    </div>
    <a class="boton ambar" href="{PLAY}">Descarga Casa en Vatios</a>
  </div>
</main>
{PIE}
</body>
</html>
"""


def pagina_lista(dias):
    por_mes = {}
    for d in sorted(dias, reverse=True):
        y, m, _ = d.split("-")
        por_mes.setdefault(f"{MESES[int(m) - 1].capitalize()} de {y}", []).append(d)
    cuerpo = "".join(
        f'<h2>{mes}</h2><ul class="lista-dias">' +
        "".join(f'<li><a href="{d}/">{fecha_larga(d, False).capitalize()}</a></li>' for d in ds) + "</ul>"
        for mes, ds in por_mes.items())
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Precio de la luz por días (PVPC) | Casa en Vatios</title>
<meta name="description" content="El precio de la luz PVPC de cada día, hora a hora, con la hora más barata y la más cara.">
<link rel="canonical" href="{URL}dias/">
<meta name="theme-color" content="#0b6e5e">
<link rel="icon" type="image/png" href="../img/icono.png">
<link rel="stylesheet" href="../estilo.css">
</head>
<body>
{cabecera("../")}
<main class="envoltura">
  <section>
    <h1 style="font-size:clamp(26px,4.5vw,38px);margin:0 0 10px">Precio de la luz por días</h1>
    <p>El precio del PVPC de cada día, hora a hora. Para el de hoy y el de mañana, mira <a href="../">el precio de la luz hoy</a>.</p>
    {cuerpo}
  </section>
</main>
{PIE}
</body>
</html>
"""


def enlaces_principal(dias, hoy, mañana):
    previos = [d for d in sorted(dias, reverse=True) if d < hoy][:7]
    items = []
    if mañana in dias:
        items.append(f'<li><a href="dias/{mañana}/">Mañana, {fecha_larga(mañana, False)}</a></li>')
    if hoy in dias:
        items.append(f'<li><a href="dias/{hoy}/">Hoy, {fecha_larga(hoy, False)}</a></li>')
    items += [f'<li><a href="dias/{d}/">{fecha_larga(d, False).capitalize()}</a></li>' for d in previos]
    return ('<h2>El precio de la luz de otros días</h2><ul class="lista-dias">' + "".join(items) +
            '</ul><p><a href="dias/">Ver todos los días</a></p>')


def reemplaza(texto, marca, nuevo):
    return re.sub(rf"<!--{marca}-->.*?<!--/{marca}-->", lambda _: f"<!--{marca}-->{nuevo}<!--/{marca}-->",
                  texto, count=1, flags=re.S)


def escribe(ruta, texto):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    viejo = open(ruta, encoding="utf-8").read() if os.path.exists(ruta) else None
    if viejo != texto:
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(texto)


def main():
    pvpc = json.load(open(os.path.join(RAIZ, "pvpc.json"), encoding="utf-8"))["dias"]
    fiscal = json.load(open(os.path.join(RAIZ, "reglas.json"), encoding="utf-8"))["fiscal"]
    f = (1 + fiscal["impuesto_electrico"]) * (1 + fiscal["iva"])
    hoy = dt.datetime.now(ZoneInfo("Europe/Madrid")).date()
    hoy_s, mañana_s = hoy.isoformat(), (hoy + dt.timedelta(days=1)).isoformat()

    dias = sorted(d for d in pvpc if d >= DESDE and len(pvpc[d].get("p", [])) >= 23)
    for i, d in enumerate(dias):
        ant = dias[i - 1] if i > 0 else None
        sig = dias[i + 1] if i + 1 < len(dias) else None
        escribe(os.path.join(WEB, "dias", d, "index.html"), pagina_dia(d, pvpc[d]["p"], f, fiscal, ant, sig))
    escribe(os.path.join(WEB, "dias", "index.html"), pagina_lista(dias))

    ruta = os.path.join(WEB, "index.html")
    principal = open(ruta, encoding="utf-8").read()
    estilo = re.search(r"<style>(.*?)</style>", principal, re.S).group(1)
    estilo += ("\n.lista-dias{columns:2;padding-left:20px}\n@media (max-width:600px){.lista-dias{columns:1}}"
               "\n.lista-dias li{margin:4px 0}\n")
    escribe(os.path.join(WEB, "estilo.css"), estilo.strip() + "\n")
    if hoy_s in pvpc:
        principal = reemplaza(principal, "PRE", bloque_principal(hoy_s, pvpc[hoy_s]["p"], f))
    principal = reemplaza(principal, "DIAS", enlaces_principal(dias, hoy_s, mañana_s))
    escribe(ruta, principal)

    urls = [(URL, hoy_s), (URL + "dias/", dias[-1] if dias else hoy_s)] + [(f"{URL}dias/{d}/", d) for d in dias]
    escribe(os.path.join(WEB, "sitemap.xml"),
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
            "".join(f"  <url><loc>{u}</loc><lastmod>{m}</lastmod></url>\n" for u, m in urls) + "</urlset>\n")
    print(f"Web: {len(dias)} días, hoy {hoy_s}")


if __name__ == "__main__":
    main()
