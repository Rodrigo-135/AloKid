"""Recorrido real de AloKid con Chromium. Usar una base demo con los turnos libres.

Desde la raíz, con el servidor de prueba en ejecución, correr
python docs/recorrido.py --base http://127.0.0.1:3050 --output evidencia-local
El script crea dos reservas consecutivas y conserva las capturas fuera de Git.
"""

import argparse
import json
import re
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

from playwright.sync_api import expect, sync_playwright


def submit(form):
    form.locator('button[type=submit], button:not([type]), input[type=submit]').first.click()


def authorize(family, carer, booking, stage, method):
    """La cuidadora usa el mismo PIN o PNG que obtuvo la familia en su sesión."""
    family.goto(booking)
    submit(family.locator('form[action$="/issue/"]'))
    pin = family.locator("#pin").inner_text().strip()
    assert re.fullmatch(r"[0-9]{6}", pin)
    carer.goto(booking)
    expect(carer.locator('#pin-form [name=stage]')).to_have_value(stage)
    if method == "PIN":
        form = carer.locator("#pin-form")
        wrong = f"{(int(pin) + 1) % 1_000_000:06}"
        form.locator('[name=code]').fill(wrong)
        submit(form)
        expect(carer.locator("body")).to_contain_text("Código incorrecto")
        expect(form.locator("[name=stage]")).to_have_value(stage)
        form.locator('[name=code]').fill(pin)
        submit(form)
    else:
        with family.expect_download() as file:
            family.locator("#download-qr").click()
        # Conservar el nombre y tipo originales aunque Playwright use una ruta temporal.
        qr = file.value
        with carer.expect_response(
            lambda r: r.request.method == "POST" and r.url == booking + "validate/"
        ):
            carer.locator("#qr-file").set_input_files({
                "name": qr.suggested_filename, "mimeType": "image/png", "buffer": qr.path().read_bytes(),
            })
        qr.delete()
    result = "Servicio iniciado." if stage == "start" else "Servicio finalizado."
    expect(carer.locator("body")).to_contain_text(result)
    # No guardar PIN o QR en capturas ni en el registro de resultados.
    family.goto(booking)
    return pin


def run(browser, args, width):
    base = args.base.rstrip("/")
    output = args.output / str(width)
    output.mkdir(parents=True, exist_ok=True)
    day = datetime.now(ZoneInfo("America/Santiago")).date() + timedelta(days=args.days)
    start, end = ("10:00", "12:00") if width == 1280 else ("12:00", "14:00")
    errors = []
    records = []

    def new_session():
        page = browser.new_context(
            viewport={"width": width, "height": 844 if width == 390 else 900},
            locale="es-CL", timezone_id="America/Santiago",
        ).new_page()
        page.set_default_timeout(7000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("dialog", lambda dialog: dialog.accept())
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        return page

    def record(page, name, observed):
        page.wait_for_load_state("load")
        page.evaluate("document.fonts.ready")
        size = page.evaluate("document.documentElement.scrollWidth")
        image = f"{len(records)+1:02}-{name}.png"
        page.screenshot(path=output / image, full_page=True, animations="disabled", caret="hide")
        assert size <= width, f"{name} mide {size}px en ventana de {width}px"
        assert not errors, errors
        records.append({"captura": image, "ancho": size, "observado": observed})
        print(width, image, observed, flush=True)
        (output / "resultados.json").write_text(json.dumps({
            "chromium": browser.version, "fecha_turno": day.isoformat(), "horario": [start, end],
            "casos": records,
        }, indent=2, ensure_ascii=False), encoding="utf-8")

    family, carer, admin, other = [new_session() for _ in range(4)]
    family.goto(base + "/")
    hero = family.locator('img[src*="hero.svg"]')
    expect(hero).to_be_visible()
    sample = hero.screenshot()
    record(family, "inicio", "Portada pública e ilustración cargadas.")
    family.keyboard.press("Tab")
    expect(family.locator(".skip")).to_be_focused()
    if width == 390:
        toggle = family.locator(".menu-toggle")
        toggle.focus()
        family.keyboard.press("Enter")
        expect(family.locator("#navigation a").first).to_be_focused()
        family.keyboard.press("Escape")
        expect(toggle).to_be_focused()
    family.locator('.account a[href="/registro/"]').click()
    expect(family.locator('[name=role]')).to_have_count(2)
    family.locator('[name=role][value=carer]').check()
    expect(family.locator("[name=background]")).to_be_visible()
    record(family, "registro", "Primer foco de teclado en saltar al contenido. Registro con dos roles públicos.")
    for page, username in [(family, "familia"), (carer, "cuidadora"), (admin, "admin"), (other, "familia2")]:
        page.goto(base + "/ingresar/")
        login = page.locator("#login-form")
        if page is family:
            record(page, "ingresar", "Acceso por usuario y contraseña.")
        login.locator("[name=username]").fill(username)
        login.locator("[name=password]").fill("DemoAlo!35")
        submit(login)
        expect(login).to_have_count(0)
    carer.goto(base + "/disponibilidad/")
    expect(carer.locator("[name=date]")).to_be_visible()
    record(carer, "disponibilidad", "Gestión de horarios visible para la cuidadora.")
    family.goto(base + "/")
    search = family.locator("#search-form")
    search.locator("[name=commune]").select_option("Iquique")
    schedule = [("date", day.isoformat()), ("start", start), ("end", end)]
    for name, value in schedule:
        search.locator(f"[name={name}]").fill(value)
    submit(search)
    expect(family).to_have_url(re.compile(r"/buscar/\?"))
    results = family.url
    camila = '.carer-card[data-username="cuidadora"]'
    card = family.locator(camila)
    expect(card).to_be_visible()
    record(family, "buscar", f"Camila Torres disponible en Iquique de {start} a {end}.")
    card.click()
    profile = family.url
    request = family.locator("#request-form")
    expect(request).to_be_visible()
    for name, value in schedule:
        expect(request.locator(f"[name={name}]")).to_have_value(value)
    record(family, "perfil", "La familia puede solicitar el servicio.")
    submit(request)
    expect(family).to_have_url(re.compile(r"/reservas/\d+/$"))
    booking = family.url
    path = urlparse(booking).path
    record(family, "solicitud", f"Solicitud creada en {path}.")
    carer.goto(base + "/reservas/")
    record(carer, "reservas", "La cuidadora puede abrir la solicitud desde sus reservas.")
    carer.locator(f'a[href="{path}"]').first.click()
    assert carer.request.post(booking + "accept/").status == 403
    submit(carer.locator('form[action$="/accept/"]'))
    expect(carer.locator("body")).to_contain_text("Solicitud aceptada.")
    record(carer, "aceptar", "POST sin token denegado (403). Formulario de aceptación válido.")

    family.goto(booking)
    family.locator('button[name=approve][value="0"]').click()
    expect(family.locator("body")).to_contain_text("Pago de prueba rechazado")
    record(family, "rechazo", "Se rechazó el pago y sigue disponible el reintento.")
    stale = family.context.new_page()
    stale.goto(booking)
    family.locator('button[name=approve][value="1"]').click()
    expect(family.locator("#receipt")).to_be_visible()
    stale.locator('button[name=approve][value="1"]').click()
    expect(stale.locator("#receipt")).to_have_count(1)
    assert stale.locator("#receipt").inner_text() == family.locator("#receipt").inner_text()
    stale.close()
    for amount in ("$12.000", "$1.800", "$10.200"):
        expect(family.locator("body")).to_contain_text(amount)
    record(family, "comprobante", "Una segunda aprobación conserva un comprobante. Total $12.000, comisión $1.800 y neto $10.200.")
    other.goto(results)
    expect(other.locator(camila)).to_have_count(0)
    record(other, "cruce", "El mismo horario confirmado quedó fuera de la búsqueda de familia2.")

    first, last = ("PIN", "QR") if width == 1280 else ("QR", "PIN")
    start_pin = authorize(family, carer, booking, "start", first)
    expect(carer.locator("#report-form")).to_have_count(0)
    record(carer, "inicio-servicio", f"Inicio con {first}. Aún no se puede reportar.")
    submit(carer.locator('form[action$="/advance/"]'))
    report = carer.locator("#report-form")
    expect(report).to_be_visible()
    record(carer, "avance", "Tras avanzar 45 minutos se habilitó el reporte.")
    text = "Leímos un cuento y dibujamos el mar."
    report.locator("[name=text]").fill(text)
    report.locator("[name=image]").set_input_files({
        "name": "cuento.png", "mimeType": "image/png", "buffer": sample,
    })
    submit(report)
    expect(carer.locator("body")).to_contain_text("Reporte enviado")
    expect(carer.locator("#report-form")).to_have_count(0)
    family.locator(".notice-icon").click()
    expect(family.locator("body")).to_contain_text("Nuevo reporte")
    record(family, "avisos", "La familia recibió el aviso del nuevo reporte.")
    family.locator(f'a[href="{path}"]').first.click()
    expect(family.locator("body")).to_contain_text(text)
    attachment = family.locator('a[href*="/reservas/adjuntos/"], img[src*="/reservas/adjuntos/"]').first
    url = urljoin(booking, attachment.get_attribute("href") or attachment.get_attribute("src"))
    response = family.request.get(url)
    assert response.status == 200 and response.headers["content-type"].startswith("image/")
    assert other.request.get(url).status == 404 and other.request.get(booking).status == 404
    record(family, "reporte", "Reporte con imagen privada (200). Familia2 recibe 404 en reserva y archivo.")

    actor = family if width == 1280 else carer
    submit(actor.locator("#alert-form"))
    expect(actor.locator("body")).to_contain_text("Alerta de prueba enviada")
    origin = "familia" if width == 1280 else "cuidadora"
    record(actor, "alerta", f"Alerta de {origin} registrada en el servicio activo.")
    admin.goto(base + "/panel/")
    form = admin.locator(f'article:has(a[href="{path}"]) form.attend-form')
    note = f"Atención simulada de la alerta de {origin}."
    form.locator("[name=note]").fill(note)
    record(admin, "panel", "Alerta disponible para atención en administración.")
    submit(form)
    actor.goto(booking)
    expect(actor.locator("body")).to_contain_text(note)
    record(actor, "atencion", "La persona que activó la alerta ve la respuesta.")
    finish_pin = authorize(family, carer, booking, "finish", last)
    assert finish_pin != start_pin
    expect(family.locator("body")).to_contain_text(text)
    review = family.locator("#review-form")
    expect(review).to_be_visible()
    record(family, "cierre", f"Cierre con {last} y código distinto. El PIN incorrecto mantuvo su etapa.")
    comment = f"Nos mantuvo informados durante el turno de {start} a {end}."
    stale = family.context.new_page()
    stale.goto(booking)
    for form in (review, stale.locator("#review-form")):
        form.locator("[name=rating]").select_option("5")
        form.locator("[name=comment]").fill(comment)
    submit(review)
    expect(review).to_have_count(0)
    expect(family.locator("body")).to_contain_text(comment)
    submit(stale.locator("#review-form"))
    expect(stale.locator("body")).to_contain_text("Ya calificaste este servicio.")
    stale.close()
    record(family, "valoracion", "Se guardaron cinco estrellas y se rechazó el envío desde otra pestaña.")
    family.goto(profile)
    expect(family.locator("body")).to_contain_text(comment)
    record(family, "reputacion", "El comentario aparece en el perfil de la cuidadora.")
    family.locator(".user-menu summary").click()
    submit(family.locator('form[action="/salir/"]'))
    family.goto(booking)
    expect(family).to_have_url(re.compile(r"/ingresar/\?next="))
    record(family, "salir", "Tras cerrar sesión, la reserva vuelve a pedir autenticación.")
    for page in (family, carer, admin, other):
        page.context.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:3050")
    parser.add_argument("--output", type=Path, default=Path("evidencia-local"))
    parser.add_argument("--days", type=int, default=1, help="Días desde hoy para buscar turnos libres")
    parser.add_argument("--widths", nargs="+", type=int, choices=[1280, 390], default=[1280, 390])
    options = parser.parse_args()
    if urlparse(options.base).hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("El recorrido usa credenciales de prueba en una instancia local.")
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            for viewport in options.widths:
                run(chromium, options, viewport)
        finally:
            chromium.close()
