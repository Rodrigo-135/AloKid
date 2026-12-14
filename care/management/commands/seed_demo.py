from datetime import datetime, time, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from care.models import Availability, Booking, Payment, Profile, Review

PASSWORD = "DemoAlo!35"
CARERS = [
    ("cuidadora", "Camila Torres", "Iquique", 5, 6000,
     "Me encanta leer cuentos, inventar juegos y acompañar las rutinas de niños y niñas de 2 a 8 años."),
    ("isidora", "Isidora Rojas", "Alto Hospicio", 4, 5500,
     "Disfruto las manualidades y la música. Tengo experiencia con preescolares y en apoyo después del colegio."),
    ("fernanda", "Fernanda Díaz", "Iquique", 7, 7000,
     "Acompaño a las familias con actividades de movimiento, juegos de mesa y apoyo en tareas escolares."),
    ("pendiente", "Josefina Tapia", "Alto Hospicio", 2, 5000,
     "He trabajado con escolares en talleres de dibujo y juegos al aire libre."),
]


def local(day, hour):
    return timezone.make_aware(datetime.combine(day, time(hour)))


def account(username, name, role, **details):
    first, last = name.split()
    email = f"{username}@demo.alokid.invalid"
    user, created = User.objects.get_or_create(
        username=username,
        defaults=dict(first_name=first, last_name=last, email=email, is_staff=role == "admin"),
    )
    if created:
        user.set_password(PASSWORD)
        user.save(update_fields=["password"])
    elif user.email != email:
        raise CommandError(f"El usuario {username} ya existe fuera de la demostración.")
    Profile.objects.get_or_create(user=user, defaults=dict(role=role, **details))
    return user


class Command(BaseCommand):
    help = "Crea identidades, antecedentes y reservas exclusivamente ficticios."

    @transaction.atomic
    def handle(self, *args, **options):
        today = timezone.localdate()
        admin = account("admin", "Paula Silva", "admin")
        account("familia", "Valentina Soto", "family")
        family = account("familia2", "Daniel López", "family", commune="Alto Hospicio")
        for i, (username, name, commune, years, rate, experience) in enumerate(CARERS, 1):
            pending = username == "pendiente"
            carer = account(
                username, name, "carer", commune=commune, years=years, rate=rate,
                avatar=f"avatar{i}.svg", experience=experience,
                background=f"Ficha ficticia AK-00{i} · Identidad y certificado de ejemplo disponibles para revisión.",
                review_status="pending" if pending else "verified",
                reviewed_at=None if pending else timezone.now(),
                reviewed_by=None if pending else admin,
                review_note="" if pending else "Se revisaron las constancias ficticias de la ficha.",
            )
            for offset in range(1, 8):
                day = today + timedelta(days=offset)
                start, end = local(day, 8), local(day, 20)
                if not carer.slots.filter(start__lt=end, end__gt=start).exists():
                    Availability.objects.create(carer=carer, start=start, end=end)
            if pending:
                continue
            # Un antecedente histórico identificable, sin inventar promedios en la interfaz.
            marker = f"Experiencia de muestra {i} · "
            if Review.objects.filter(booking__family=family, booking__carer=carer,
                                     comment__startswith=marker).exists():
                continue
            day = today - timedelta(days=i)
            start, end = local(day, 10), local(day, 12)
            total = rate * 2
            commission = total * 15 // 100
            booking = Booking.objects.create(
                family=family, carer=carer, start=start, end=end, commune=commune,
                status="finished", rate=rate, total=total, commission_percent=15,
                commission=commission, net=total-commission, started_at=start, finished_at=end,
            )
            payment = Payment.objects.create(booking=booking, status="approved", amount=total)
            # Las fechas del comprobante también forman parte de la historia ficticia.
            Booking.objects.filter(pk=booking.pk).update(created_at=start - timedelta(hours=2))
            Payment.objects.filter(pk=payment.pk).update(created_at=start - timedelta(hours=1))
            review = Review.objects.create(
                booking=booking, rating=5 if i != 2 else 4,
                comment=marker + ["Llegó puntual y nos encantaron los cuentos.",
                                  "Muy atenta durante la tarde.", "Excelente comunicación."][i-1],
            )
            Review.objects.filter(pk=review.pk).update(created_at=end + timedelta(minutes=5))
        tomorrow = today + timedelta(days=1)
        self.stdout.write(self.style.SUCCESS(
            f"Demo lista · Iquique · {tomorrow:%Y-%m-%d} · 10:00 a 12:00 · Camila Torres"
        ))
