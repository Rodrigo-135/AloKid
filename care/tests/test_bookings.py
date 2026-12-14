"""Reglas de reserva, permisos HTTP y carreras de confirmación sobre SQLite."""

from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from io import BytesIO
from tempfile import TemporaryDirectory
from threading import Barrier

from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, connections, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from care import services
from care.models import (
    Availability,
    Booking,
    Notice,
    Payment,
    Profile,
    Report,
    Review,
)


class BookingFixtures:
    def setUp(self):
        super().setUp()
        self.family = self.account("familia", "family")
        self.other = self.account("otra", "family")
        self.carer = self.account("cuidadora", "carer")
        self.substitute = self.account("suplente", "carer")
        self.admin = self.account("admin", "admin")
        tomorrow = timezone.localdate() + timedelta(days=1)
        self.start = timezone.make_aware(datetime.combine(tomorrow, time(10)))
        self.end = self.start + timedelta(hours=2)
        self.slot = Availability.objects.create(
            carer=self.carer, start=self.start, end=self.end + timedelta(hours=2)
        )

    @staticmethod
    def account(name, role):
        user = User.objects.create_user(name, first_name=name, is_staff=(role == "admin"))
        Profile.objects.create(
            user=user, role=role, commune="Iquique", review_status="verified", rate=6000
        )
        return user

    def requested(self, family=None, offset=0):
        shift = timedelta(minutes=offset)
        return services.request_booking(
            family or self.family, self.carer.pk, self.start + shift, self.end + shift
        )

    def accepted(self, family=None, offset=0):
        booking = self.requested(family, offset)
        return services.decide(self.carer, booking.pk, True)

    def confirmed(self):
        booking = self.accepted()
        services.pay(self.family, booking.pk, True)
        self.assert_status(booking, "confirmed")
        return booking

    def active(self):
        booking = self.confirmed()
        pin, _, _ = services.issue(self.family, booking.pk)
        return services.validate(self.carer, booking.pk, "start", pin)

    def assert_status(self, booking, status):
        booking.refresh_from_db()
        self.assertEqual(booking.status, status)


@override_settings(DEMO_MODE=True, COMMISSION_PERCENT=15)
class BookingTests(BookingFixtures, TestCase):
    def test_http_demo_journey(self):
        """Tres sesiones con CSRF recorren la búsqueda, el servicio con PIN y alerta y la valoración."""
        family, carer, admin = (Client(enforce_csrf_checks=True) for _ in range(3))
        for client, actor in ((family, self.family), (carer, self.carer), (admin, self.admin)):
            client.force_login(actor)
            client.get(reverse("home"))

        def post(client, path, **fields):
            return client.post(path, fields, HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)

        filters = {"commune": "Iquique", "date": self.start.date().isoformat(),
                   "start": "10:00", "end": "12:00"}
        profile = reverse("profile", args=[self.carer.pk])
        self.assertContains(family.get(reverse("search"), filters), profile)
        sent = post(family, reverse("request_booking", args=[self.carer.pk]), **filters)
        booking = Booking.objects.get(family=self.family)
        detail = reverse("booking", args=[booking.pk])
        self.assertRedirects(sent, detail)

        def action(client, name, **fields):
            response = post(client, reverse("action", args=[booking.pk, name]), **fields)
            if name == "issue":
                self.assertEqual(response.status_code, 200)
                return response.context["pin"]
            self.assertRedirects(response, detail)

        action(carer, "accept")
        action(family, "pay", approve="1")
        self.assert_status(booking, "confirmed")
        action(carer, "validate", stage="start", method="pin", code=action(family, "issue"))
        self.assert_status(booking, "active")
        action(carer, "advance")
        action(carer, "report", text="Jugamos con bloques", block="1")
        self.assertContains(family.get(detail), "Jugamos con bloques")
        action(family, "alert")
        attend = reverse("attend", args=[booking.alerts.get().pk])
        attended = post(admin, attend, note="Atención simulada")
        self.assertRedirects(attended, reverse("dashboard"), fetch_redirect_response=False)
        self.assertContains(family.get(detail), "Atención simulada")
        action(carer, "validate", stage="finish", method="pin", code=action(family, "issue"))
        self.assert_status(booking, "finished")
        self.assertGreaterEqual(booking.finished_at - booking.started_at, timedelta(minutes=45))
        self.assertContains(family.get(detail), "Jugamos con bloques")
        action(family, "review", rating="5", comment="Muy buena experiencia")
        directory = family.get(reverse("search"))
        person = directory.context["carers"].get(user=self.carer)
        self.assertEqual((person.score, person.n_reviews), (5, 1))

    def test_request_requires_eligible_carer_and_time(self):
        """Se exige verificación vigente, turno futuro, ordenado y cubierto por la agenda."""
        for state in ("pending", "rejected"):
            Profile.objects.filter(user=self.carer).update(review_status=state)
            with self.subTest(status=state), self.assertRaises(ValidationError):
                self.requested()
        Profile.objects.filter(user=self.carer).update(review_status="verified")
        for start, end in (
            (self.start - timedelta(minutes=1), self.end),
            (self.end, self.start),
            (self.start, self.start),
            (self.start - timedelta(days=2), self.end - timedelta(days=2)),
        ):
            with self.subTest(start=start, end=end), self.assertRaises(ValidationError):
                services.request_booking(self.family, self.carer.pk, start, end)
        self.assertFalse(Booking.objects.exists())

    def test_decision_and_cancellation(self):
        """Solo la asignada decide. Un rechazo o una cancelación previa impide el pago."""
        booking = self.requested()
        with self.assertRaises(PermissionDenied):
            services.decide(self.substitute, booking.pk, True)
        with self.assertRaises(ValidationError):
            services.pay(self.family, booking.pk, True)
        services.decide(self.carer, booking.pk, False)
        self.assert_status(booking, "rejected")
        with self.assertRaises(ValidationError):
            services.decide(self.carer, booking.pk, True)
        second = self.accepted()
        services.cancel(self.family, second.pk)
        self.assert_status(second, "cancelled")
        with self.assertRaises(ValidationError):
            services.pay(self.family, second.pk, True)
        self.assertFalse(Payment.objects.exists())

    def test_decline_retry_and_snapshot(self):
        """Un rechazo conserva la aceptación. El reintento cobra una vez con importes históricos."""
        booking = self.accepted()
        self.assertEqual((booking.total, booking.commission, booking.net), (12000, 1800, 10200))
        failed = services.pay(self.family, booking.pk, False)
        self.assertEqual(failed.status, "declined")
        self.assert_status(booking, "accepted")
        Profile.objects.filter(user=self.carer).update(rate=8000)
        with self.settings(COMMISSION_PERCENT=20):
            paid = services.pay(self.family, booking.pk, True)
            retry = services.pay(self.family, booking.pk, True)
            next_booking = self.requested(offset=120)
        self.assertEqual((paid.status, paid.amount, retry.pk), ("approved", 12000, paid.pk))
        self.assertEqual(booking.payments.count(), 2)
        self.assert_status(booking, "confirmed")
        self.assertEqual((booking.rate, booking.commission_percent), (6000, 15))
        self.assertEqual((booking.total, booking.commission, booking.net), (12000, 1800, 10200))
        self.assertEqual((next_booking.total, next_booking.commission), (16000, 3200))

    def test_conflicting_and_adjacent_payments(self):
        """Un minuto superpuesto bloquea la confirmación. El turno consecutivo sí se paga."""
        first = self.accepted()
        overlapping = self.accepted(self.other, offset=119)
        consecutive = self.accepted(self.other, offset=120)
        services.pay(self.family, first.pk, True)
        with self.assertRaises(ValidationError):
            services.pay(self.other, overlapping.pk, True)
        self.assert_status(overlapping, "accepted")
        self.assertFalse(overlapping.payments.filter(status="approved").exists())
        services.pay(self.other, consecutive.pk, True)
        self.assert_status(consecutive, "confirmed")
        with self.assertRaises(ValidationError):
            self.requested(self.other)

    def test_availability_rechecked_at_payment(self):
        """Si el turno deja de estar cubierto, no se genera un cobro aprobado."""
        booking = self.accepted()
        self.slot.delete()
        with self.assertRaises(ValidationError):
            services.pay(self.family, booking.pk, True)
        self.assert_status(booking, "accepted")
        self.assertFalse(booking.payments.filter(status="approved").exists())

    def test_refund_releases_time(self):
        """Cancelar una confirmada registra reembolso, invalida el inicio y libera el horario."""
        booking = self.confirmed()
        pin, _, _ = services.issue(self.family, booking.pk)
        services.cancel(self.family, booking.pk)
        self.assert_status(booking, "cancelled")
        refund = booking.payments.get()
        self.assertEqual((refund.status, refund.amount), ("refunded", 12000))
        self.assertIsNotNone(refund.refunded_at)
        with self.assertRaises(ValidationError):
            services.validate(self.carer, booking.pk, "start", pin)
        self.assert_status(booking, "cancelled")
        self.confirmed()

    def test_wrong_expired_and_limited_pin(self):
        """Los intentos persisten. Al alcanzar el límite tampoco sirve el QR y al vencer falla el PIN."""
        booking = self.confirmed()
        pin, qr, auth = services.issue(self.family, booking.pk)
        self.assertNotEqual(pin, auth.pin_hash)
        self.assertNotEqual(qr, auth.qr_hash)
        wrong = "000000" if pin != "000000" else "111111"
        for attempt in range(1, settings.PIN_MAX_ATTEMPTS + 1):
            with self.assertRaises(ValidationError):
                services.validate(self.carer, booking.pk, "start", wrong)
            auth.refresh_from_db()
            self.assertEqual(auth.attempts, attempt)
        with self.assertRaises(ValidationError):
            services.validate(self.carer, booking.pk, "start", qr, method="qr")
        self.assert_status(booking, "confirmed")
        fresh, _, auth = services.issue(self.family, booking.pk)
        auth.expires_at = timezone.now() - timedelta(seconds=1)
        auth.save(update_fields=["expires_at"])
        with self.assertRaises(ValidationError):
            services.validate(self.carer, booking.pk, "start", fresh)
        auth.refresh_from_db()
        self.assertIsNone(auth.used_at)
        self.assert_status(booking, "confirmed")

    def test_qr_and_pin_share_single_use(self):
        """El QR inicia una sola vez. Un PIN distinto permite cerrar y ambos métodos quedan consumidos."""
        booking = self.confirmed()
        pin, qr, auth = services.issue(self.family, booking.pk)
        with self.assertRaises(ValidationError):
            services.validate(self.carer, booking.pk, "finish", qr, method="qr")
        self.assert_status(booking, "confirmed")
        services.validate(self.carer, booking.pk, "start", qr, method="qr")
        auth.refresh_from_db()
        self.assertIsNotNone(auth.used_at)
        with self.assertRaises(ValidationError):
            services.validate(self.carer, booking.pk, "start", pin)
        self.assert_status(booking, "active")
        self.assertIsNotNone(booking.started_at)
        with self.assertRaises(ValidationError):
            services.cancel(self.family, booking.pk)
        finish_pin, finish_qr, _ = services.issue(self.family, booking.pk)
        self.assertNotEqual(pin, finish_pin)
        with self.assertRaises(ValidationError):
            services.validate(self.carer, booking.pk, "finish", pin)
        self.assert_status(booking, "active")
        services.validate(self.carer, booking.pk, "finish", finish_pin)
        with self.assertRaises(ValidationError):
            services.validate(self.carer, booking.pk, "finish", finish_qr, method="qr")
        self.assert_status(booking, "finished")
        self.assertGreaterEqual(booking.finished_at, booking.started_at)

    def test_qr_is_bound_to_booking_and_replaces_previous(self):
        """Un QR reemitido o de otra reserva no inicia el servicio."""
        one = self.confirmed()
        two = self.accepted(self.other, offset=120)
        services.pay(self.other, two.pk, True)
        _, old, _ = services.issue(self.family, one.pk)
        _, fresh, _ = services.issue(self.family, one.pk)
        services.issue(self.other, two.pk)
        for booking, qr in ((one, old), (two, fresh)):
            with self.assertRaises(ValidationError):
                services.validate(self.carer, booking.pk, "start", qr, method="qr")
            self.assert_status(booking, "confirmed")

    def test_start_requires_open_window_and_free_carer(self):
        """Fuera del modo demo se respeta el inicio previsto. Nunca se abren dos servicios a la vez."""
        one = self.confirmed()
        two = self.accepted(self.other, offset=120)
        services.pay(self.other, two.pk, True)
        with self.settings(DEMO_MODE=False), self.assertRaises(ValidationError):
            services.issue(self.family, one.pk)
        pin, _, _ = services.issue(self.family, one.pk)
        other_pin, _, _ = services.issue(self.other, two.pk)
        services.validate(self.carer, one.pk, "start", pin)
        with self.assertRaises(ValidationError):
            services.validate(self.carer, two.pk, "start", other_pin)
        self.assert_status(one, "active")
        self.assert_status(two, "confirmed")

    def test_actor_permissions(self):
        """La segunda familia y otra cuidadora no pueden intervenir en reservas ajenas."""
        booking = self.accepted()
        for operation, args in (
            (services.pay, (self.other, booking.pk, True)),
            (services.pay, (self.carer, booking.pk, True)),
            (services.cancel, (self.other, booking.pk)),
        ):
            with self.subTest(operation=operation), self.assertRaises(PermissionDenied):
                operation(*args)
        self.assert_status(booking, "accepted")
        services.pay(self.family, booking.pk, True)
        with self.assertRaises(PermissionDenied):
            services.issue(self.other, booking.pk)
        pin, _, auth = services.issue(self.family, booking.pk)
        for actor in (self.family, self.substitute):
            with self.assertRaises(PermissionDenied):
                services.validate(actor, booking.pk, "start", pin)
        auth.refresh_from_db()
        self.assertEqual(auth.attempts, 0)
        self.assert_status(booking, "confirmed")

    def test_reports_follow_elapsed_blocks(self):
        """Se permite un reporte por cada bloque cumplido de 45 minutos y llega un aviso a la familia."""
        booking = self.active()
        with self.assertRaises(ValidationError):
            services.report(self.carer, booking.pk, "Antes del bloque")
        services.advance(self.carer, booking.pk)
        with self.assertRaises(PermissionDenied):
            services.report(self.family, booking.pk, "Sin permiso")
        notices = Notice.objects.filter(booking=booking, user=self.family)
        before = notices.count()
        first = services.report(self.carer, booking.pk, "Lectura")
        self.assertEqual(first.block, 1)
        self.assertGreaterEqual(first.created_at - booking.started_at, timedelta(minutes=45))
        self.assertEqual(notices.count(), before + 1)
        with self.assertRaises(ValidationError):
            services.report(self.carer, booking.pk, "Duplicado")
        with self.assertRaises(ValidationError):
            services.report(self.carer, booking.pk, "Bloque adelantado", block="2")
        services.advance(self.family, booking.pk)
        second = services.report(self.carer, booking.pk, "Colación")
        self.assertEqual(second.block, 2)
        self.assertEqual(booking.reports.count(), 2)
        booking.refresh_from_db()
        self.assertEqual(booking.demo_minutes, 90)

    def test_demo_off(self):
        """Con el modo demo desactivado, ni el servidor ni la vista permiten adelantar el reloj."""
        booking = self.active()
        self.client.force_login(self.carer)
        url = reverse("action", args=[booking.pk, "advance"])
        with self.settings(DEMO_MODE=False):
            with self.assertRaises(PermissionDenied):
                services.advance(self.carer, booking.pk)
            self.assertNotContains(self.client.get(reverse("booking", args=[booking.pk])), url)
            self.assertEqual(self.client.post(url).status_code, 403)
        booking.refresh_from_db()
        self.assertEqual(booking.demo_minutes, 0)

    def test_private_image_and_booking(self):
        """La imagen privada se entrega a participantes. Otra familia recibe 404 en detalle y adjunto."""
        booking = self.active()
        services.advance(self.carer, booking.pk)
        with TemporaryDirectory() as directory, self.settings(MEDIA_ROOT=directory):
            invalid = SimpleUploadedFile("falsa.png", b"No es una imagen", "image/png")
            with self.assertRaises(ValidationError):
                services.report(self.carer, booking.pk, "Adjunto incorrecto", invalid)
            image = BytesIO()
            Image.new("RGB", (16, 16), "green").save(image, format="PNG")
            file = SimpleUploadedFile("demo.png", image.getvalue(), "image/png")
            file.size = 3 * 1024 * 1024 + 1
            with self.assertRaises(ValidationError):
                services.report(self.carer, booking.pk, "Tamaño excesivo", file)
            file.size = len(image.getvalue())
            report = services.report(self.carer, booking.pk, "Tarjeta ficticia", file)
            resource = reverse("attachment", args=[report.pk])
            page = reverse("booking", args=[booking.pk])
            for actor in (self.family, self.carer):
                self.client.force_login(actor)
                self.assertContains(self.client.get(page), report.text)
                response = self.client.get(resource)
                self.assertEqual(response.status_code, 200)
                with Image.open(BytesIO(b"".join(response.streaming_content))) as saved:
                    self.assertEqual(saved.size, (16, 16))
            self.client.force_login(self.admin)
            self.assertNotContains(self.client.get(page), report.text)
            self.assertEqual(self.client.get(resource).status_code, 404)
            self.client.force_login(self.other)
            self.assertEqual(self.client.get(page).status_code, 404)
            self.assertEqual(self.client.get(resource).status_code, 404)
            self.assertNotContains(self.client.get(reverse("bookings")), page)
            forbidden = reverse("action", args=[booking.pk, "advance"])
            self.assertEqual(self.client.post(forbidden).status_code, 404)
            booking.refresh_from_db()
            self.assertEqual(booking.demo_minutes, 45)

    def test_alerts_and_attention(self):
        """Ambos participantes pueden alertar durante el servicio y solo administración registra atención."""
        booking = self.accepted()
        with self.assertRaises(ValidationError):
            services.alert(self.family, booking.pk)
        services.pay(self.family, booking.pk, True)
        with self.assertRaises(PermissionDenied):
            services.alert(self.other, booking.pk)
        alerts_for_admin = Notice.objects.filter(booking=booking, user=self.admin)
        before = alerts_for_admin.count()
        alert = services.alert(self.family, booking.pk)
        self.assertGreater(alerts_for_admin.count(), before)
        with self.assertRaises(PermissionDenied):
            services.attend(self.family, alert.pk, "No corresponde")
        notices = Notice.objects.filter(booking=booking, user=self.family)
        before = notices.count()
        services.attend(self.admin, alert.pk, "Atención ficticia")
        alert.refresh_from_db()
        self.assertEqual(alert.attended_by, self.admin)
        self.assertIsNotNone(alert.attended_at)
        self.assertEqual(alert.note, "Atención ficticia")
        self.assertGreater(notices.count(), before)
        pin, _, _ = services.issue(self.family, booking.pk)
        services.validate(self.carer, booking.pk, "start", pin)
        other = services.alert(self.carer, booking.pk)
        self.assertEqual(other.raised_by, self.carer)
        self.assertIsNone(other.attended_at)

    def test_one_review_per_finished_service(self):
        """Solo la familia solicitante puede calificar una vez, entre 1 y 5, tras el cierre."""
        booking = self.active()
        with self.assertRaises(ValidationError):
            services.review(self.family, booking.pk, 5, "Muy pronto")
        pin, _, _ = services.issue(self.family, booking.pk)
        services.validate(self.carer, booking.pk, "finish", pin)
        with self.assertRaises(PermissionDenied):
            services.review(self.other, booking.pk, 4, "Ajena")
        for value in (0, 6):
            with self.assertRaises(ValidationError):
                services.review(self.family, booking.pk, value, "Fuera de rango")
        services.review(self.family, booking.pk, 5, "Muy puntual")
        with self.assertRaises(ValidationError):
            services.review(self.family, booking.pk, 1, "Duplicada")
        saved = Review.objects.get(booking=booking)
        self.assertEqual((saved.rating, saved.comment), (5, "Muy puntual"))

    def test_http_actions_and_csrf(self):
        """El pago por GET o sin CSRF falla. Los importes enviados por el navegador se ignoran."""
        booking = self.accepted()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.family)
        url = reverse("action", args=[booking.pk, "pay"])
        self.assertEqual(client.get(url).status_code, 405)
        self.assertEqual(client.post(url, {"approve": "1"}).status_code, 403)
        self.assert_status(booking, "accepted")
        client.get(reverse("booking", args=[booking.pk]))
        response = client.post(url, {
            "csrfmiddlewaretoken": client.cookies["csrftoken"].value,
            "approve": "1",
            "total": "1",
            "commission": "0",
        })
        self.assertEqual(response.status_code, 302)
        self.assert_status(booking, "confirmed")
        self.assertEqual(booking.payments.get().amount, 12000)

    def test_http_authorization_is_not_cached(self):
        """El PIN y el PNG del QR solo se muestran al emitir. Recargar el detalle no los revela."""
        booking = self.confirmed()
        self.client.force_login(self.family)
        response = self.client.post(reverse("action", args=[booking.pk, "issue"]))
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        pin = response.context["pin"]
        image_url = response.context["qr_image"]
        self.assertRegex(pin, r"^[0-9]{6}$")
        self.assertContains(response, pin)
        self.assertContains(response, image_url)
        with Image.open(BytesIO(b64decode(image_url.split(",", 1)[1]))) as image:
            self.assertEqual(image.format, "PNG")
            image.verify()
        detail = self.client.get(reverse("booking", args=[booking.pk]))
        self.assertNotIn("pin", detail.context)
        self.assertNotIn("qr_image", detail.context)
        self.assertNotIn("pin", self.client.session)

    def test_database_rejects_duplicates(self):
        """SQLite impide cobros aprobados, reportes del mismo bloque y valoraciones duplicados."""
        booking = self.active()
        services.advance(self.carer, booking.pk)
        services.report(self.carer, booking.pk, "Pausa")
        pin, _, _ = services.issue(self.family, booking.pk)
        services.validate(self.carer, booking.pk, "finish", pin)
        services.review(self.family, booking.pk, 5, "A tiempo")
        for model, fields in (
            (Payment, {"status": "approved", "amount": booking.total}),
            (Report, {"block": 1, "text": "Repetición"}),
            (Review, {"rating": 1, "comment": "Repetición"}),
        ):
            with self.subTest(model=model), self.assertRaises(IntegrityError), transaction.atomic():
                model.objects.create(booking=booking, **fields)


@override_settings(DEMO_MODE=True)
class ConcurrentPaymentTests(BookingFixtures, TransactionTestCase):
    """Se sincronizan dos conexiones reales antes de intentar la confirmación."""

    def race(self, first, second):
        barrier = Barrier(2)

        def pay(booking):
            try:
                actor = User.objects.get(pk=booking.family_id)
                barrier.wait(timeout=10)
                try:
                    return services.pay(actor, booking.pk, True).pk
                except ValidationError:
                    return None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(pay, [first, second]))

    def test_concurrent_overlapping(self):
        """Dos familias intentan confirmar turnos cruzados simultáneamente. Gana un solo pago."""
        first = self.accepted()
        second = self.accepted(self.other, offset=30)
        results = self.race(first, second)
        self.assertEqual(results.count(None), 1)
        self.assertCountEqual(Booking.objects.values_list("status", flat=True), ["accepted", "confirmed"])
        self.assertEqual(Payment.objects.filter(status="approved").count(), 1)

    def test_concurrent_duplicate(self):
        """Dos confirmaciones simultáneas de una reserva devuelven el mismo comprobante."""
        booking = self.accepted()
        results = self.race(booking, booking)
        self.assert_status(booking, "confirmed")
        self.assertEqual(results, [booking.payments.get().pk] * 2)
