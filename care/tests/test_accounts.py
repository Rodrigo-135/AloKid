"""Contratos de las vistas de acceso, disponibilidad y revisión."""
from datetime import timedelta
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from care import services
from care.models import Availability, Booking, Payment, Profile, Review


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AccountsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())
        cls.admin = User.objects.get(username="admin")
        cls.carer = User.objects.get(username="cuidadora")
        cls.pending = User.objects.get(username="pendiente")
        cls.family = User.objects.get(username="familia")
        cls.tomorrow = timezone.localdate() + timedelta(days=1)
        cls.slot = {"date": cls.tomorrow.isoformat(), "start": "10:00", "end": "12:00"}
        cls.new = {"role": "family", "first_name": "Prueba", "last_name": "Local",
                   "username": "cuenta_demo", "commune": "Iquique",
                   "password1": "ClaveSimulada!35", "password2": "ClaveSimulada!35"}

    def test_seed_twice(self):
        """Semilla repetida conserva cantidades, claves, decisiones y horarios futuros."""
        def counts():
            return [m.objects.count() for m in (User, Profile, Availability, Booking, Payment, Review)]

        self.assertEqual(counts(), [7, 7, 28, 3, 3, 3])
        self.client.force_login(self.admin)
        self.client.post(reverse("verify", args=[self.pending.profile.pk]),
                         {"decision": "rejected", "note": "Faltan datos ficticios"})
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(counts(), [7, 7, 28, 3, 3, 3])
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.profile.review_status, "rejected")
        self.assertTrue(self.pending.check_password("DemoAlo!35"))
        self.assertEqual(timezone.localtime(self.carer.slots.first().start).date(), self.tomorrow)

    def test_registration_login_logout(self):
        """Registro de familia ignora privilegios falsos y destino externo. Se puede salir e ingresar."""
        response = self.client.post("/registro/?next=https://example.org/",
                                    {**self.new, "is_staff": True, "review_status": "verified"})
        self.assertRedirects(response, "/")
        created = User.objects.get(username=self.new["username"])
        self.assertEqual(created.profile.role, "family")
        self.assertFalse(created.is_staff)
        self.assertFalse(created.profile.verified)
        self.assertRedirects(self.client.post("/salir/"), "/")
        self.assertEqual(self.client.get("/reservas/").status_code, 302)
        self.assertRedirects(self.client.post("/ingresar/?next=/buscar/", {
            "username": created.username, "password": self.new["password1"], "next": "/buscar/",
        }), "/buscar/")

    def test_registration_errors(self):
        """Rol administrativo, claves débiles, datos incompletos y usuario duplicado no crean cuentas."""
        for fields in [{"role": "admin"}, {"role": "carer"}, {"username": "familia"},
                       {"password1": "123", "password2": "123"}]:
            with self.subTest(fields=fields):
                result = self.client.post("/registro/", {**self.new, **fields})
                self.assertTrue(result.context["form"].errors)
        self.assertEqual(User.objects.count(), 7)

    def test_register_carer_review(self):
        """Solo administración puede aprobar, dejando constancia y aviso. La ficha interna no es pública."""
        data = dict(self.new, role="carer", rate=5700, years=0, experience="Juegos y cuentos",
                    background="FICHA-PRIVADA-DEMO")
        self.assertRedirects(self.client.post("/registro/", data), "/disponibilidad/")
        carer = User.objects.get(username=self.new["username"])
        person = carer.profile
        public = reverse("profile", args=[carer.pk])
        decision = reverse("verify", args=[person.pk])
        self.assertEqual(self.client.get(public).status_code, 404)
        self.assertEqual(self.client.post(decision, {"decision": "verified"}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/panel/"), "FICHA-PRIVADA-DEMO")
        self.client.post(decision, {"decision": "verified", "note": " "})
        person.refresh_from_db()
        self.assertFalse(person.verified)
        self.assertRedirects(self.client.post(decision, {"decision": "verified", "note": "Revisada"}), "/panel/")
        person.refresh_from_db()
        self.assertTrue(person.verified)
        self.assertIsNotNone(person.reviewed_at)
        self.assertEqual(person.reviewed_by, self.admin)
        self.assertEqual(person.review_note, "Revisada")
        self.assertEqual(carer.notices.count(), 1)
        self.client.logout()
        self.assertContains(self.client.get(public), "Juegos y cuentos")
        self.assertNotContains(self.client.get(public), "FICHA-PRIVADA-DEMO")

    def test_rejection_and_direct_booking(self):
        """Una cuidadora pendiente o rechazada no se contrata ni aparece por acceso directo."""
        for review in ("pending", "rejected"):
            if review == "rejected":
                self.client.force_login(self.admin)
                self.client.post(reverse("verify", args=[self.pending.profile.pk]),
                                 {"decision": "rejected", "note": "Ficha insuficiente"})
            self.client.force_login(self.family)
            self.assertNotContains(self.client.get("/buscar/"), self.pending.get_full_name())
            url = reverse("request_booking", args=[self.pending.pk])
            self.assertEqual(self.client.post(url, self.slot).status_code, 404)
            self.assertFalse(Booking.objects.filter(carer=self.pending).exists())

    def test_availability_ownership_and_bookings(self):
        """Alta, cruce y eliminación de horarios respetan titularidad y solicitudes abiertas."""
        slot = dict(self.slot, date=(self.tomorrow + timedelta(days=8)).isoformat())
        self.client.force_login(self.family)
        self.assertEqual(self.client.post("/disponibilidad/", slot).status_code, 403)
        self.client.force_login(self.carer)
        self.assertRedirects(self.client.post("/disponibilidad/", slot), "/disponibilidad/")
        self.assertContains(self.client.post("/disponibilidad/", slot), "se cruza")
        item = self.carer.slots.last()
        delete = reverse("remove_slot", args=[item.pk])
        self.client.force_login(self.pending)
        self.assertEqual(self.client.post(delete).status_code, 404)
        request = services.request_booking(self.family, self.carer.pk, item.start, item.end)
        self.client.force_login(self.carer)
        self.client.post(delete)
        self.assertTrue(Availability.objects.filter(pk=item.pk).exists())
        services.cancel(self.carer, request.pk)
        self.client.post(delete)
        self.assertFalse(Availability.objects.filter(pk=item.pk).exists())

    def test_directory_filters(self):
        """Búsqueda por fecha, comuna y hora resta los turnos ocupados y permite el contiguo."""
        def lookup(**change):
            response = self.client.get("/buscar/", {"commune": "Iquique", **self.slot, **change})
            return [p.user.username for p in response.context["carers"]]

        self.assertEqual(lookup(), ["cuidadora", "fernanda"])
        self.assertEqual(lookup(commune="Alto Hospicio"), ["isidora"])
        self.assertFalse(lookup(start="07:59"))
        self.assertFalse(lookup(end="09:55"))
        self.assertFalse(lookup(date="2020-01-01"))
        self.assertFalse(lookup(date="fecha"))
        self.assertFalse(lookup(commune="Otra"))
        start = self.carer.slots.first().start + timedelta(hours=2)
        booking = services.request_booking(self.family, self.carer.pk, start, start + timedelta(hours=2))
        services.decide(self.carer, booking.pk, True)
        services.pay(self.family, booking.pk, True)
        self.assertEqual(lookup(), ["fernanda"])
        self.assertIn("cuidadora", lookup(start="12:00", end="13:00"))
        slots = self.client.get(reverse("profile", args=[self.carer.pk])).context["slots"]
        self.assertEqual(slots[0][1], booking.start)
        self.assertEqual(slots[1][0], booking.end)

    def test_notices_scoped(self):
        """Cada cuenta solo lee y marca sus avisos. Familia no accede a administración."""
        self.family.notices.create(text="Mensaje de familia")
        self.admin.notices.create(text="Mensaje interno")
        self.client.force_login(self.family)
        self.assertEqual(self.client.get("/panel/").status_code, 403)
        self.assertNotContains(self.client.get("/avisos/"), "Mensaje interno")
        self.client.post("/avisos/")
        self.assertTrue(self.family.notices.get().read)
        self.assertFalse(self.admin.notices.get().read)

    @override_settings(DEMO_MODE=False)
    def test_login_without_demo(self):
        """Sin modo demo se ocultan los controles de acceso rápido."""
        self.assertNotContains(self.client.get("/ingresar/"), "data-account=")

    def test_relative_next_and_orphan_account(self):
        """Destino relativo usa la portada y una cuenta de Django sin perfil recibe un error de formulario."""
        User.objects.create_user("django", password=self.new["password1"])
        result = self.client.post("/ingresar/", {"username": "django", "password": self.new["password1"]})
        self.assertContains(result, "no tiene un perfil")
        self.assertRedirects(self.client.post("/registro/?next=perfil", self.new), "/")
