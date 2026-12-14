from uuid import uuid4

from django.contrib.auth.models import User
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

COMMUNES = [("Iquique", "Iquique"), ("Alto Hospicio", "Alto Hospicio")]


class Profile(models.Model):
    ROLES = [("family", "Familia"), ("carer", "Cuidadora"), ("admin", "Administración")]
    STATUS = [("pending", "Pendiente"), ("verified", "Verificada"), ("rejected", "Rechazada")]
    user = models.OneToOneField(User, related_name="profile", on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=ROLES)
    commune = models.CharField(max_length=20, choices=COMMUNES, default="Iquique")
    experience = models.TextField(blank=True, max_length=800)
    years = models.PositiveSmallIntegerField(default=0)
    rate = models.PositiveIntegerField(default=0)
    background = models.TextField(blank=True, max_length=600)
    review_status = models.CharField(max_length=12, choices=STATUS, default="pending")
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(User, null=True, blank=True, related_name="decisions",
                                    on_delete=models.PROTECT)
    avatar = models.CharField(max_length=30, default="avatar1.svg")

    @property
    def verified(self):
        return self.role == "carer" and self.review_status == "verified"


class Availability(models.Model):
    carer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="slots")
    start = models.DateTimeField()
    end = models.DateTimeField()

    class Meta:
        ordering = ["start"]
        constraints = [
            models.CheckConstraint(condition=Q(end__gt=F("start")), name="slot_positive"),
            models.UniqueConstraint(fields=["carer", "start", "end"], name="unique_slot"),
        ]


class Booking(models.Model):
    BUSY = ("confirmed", "active", "finished")
    STATUS = [
        ("requested", "Solicitada"), ("accepted", "Aceptada"), ("rejected", "Rechazada"),
        ("confirmed", "Confirmada"), ("active", "En curso"), ("finished", "Finalizada"),
        ("cancelled", "Cancelada"),
    ]
    family = models.ForeignKey(User, related_name="family_bookings", on_delete=models.PROTECT)
    carer = models.ForeignKey(User, related_name="carer_bookings", on_delete=models.PROTECT)
    commune = models.CharField(max_length=20, choices=COMMUNES)
    start = models.DateTimeField()
    end = models.DateTimeField()
    status = models.CharField(max_length=12, choices=STATUS, default="requested")
    rate = models.PositiveIntegerField()
    total = models.PositiveIntegerField()
    commission_percent = models.PositiveSmallIntegerField()
    commission = models.PositiveIntegerField()
    net = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    demo_minutes = models.PositiveIntegerField(default=0)

    class Meta:
        indexes = [models.Index(fields=["carer", "status", "start", "end"])]
        constraints = [
            models.CheckConstraint(condition=Q(end__gt=F("start")), name="booking_positive"),
            models.CheckConstraint(condition=~Q(carer=F("family")), name="distinct_participants"),
            models.CheckConstraint(condition=Q(commission_percent__lte=100,
                                               total=F("commission") + F("net")),
                                   name="booking_balanced"),
        ]


class Payment(models.Model):
    STATUS = [("approved", "Aprobado"), ("declined", "Rechazado"), ("refunded", "Reembolsado")]
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name="payments")
    status = models.CharField(max_length=12, choices=STATUS)
    amount = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    refunded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["booking"], condition=Q(status__in=["approved", "refunded"]),
                                    name="one_successful_charge"),
        ]


class Authorization(models.Model):
    booking = models.ForeignKey(Booking, related_name="authorizations", on_delete=models.CASCADE)
    stage = models.CharField(max_length=8, choices=[("start", "Inicio"), ("finish", "Cierre")])
    pin_hash = models.CharField(max_length=255)
    qr_hash = models.CharField(max_length=255)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["booking", "stage"], name="one_code_per_stage"),
        ]


def private_path(instance, filename):
    return f"reports/{uuid4().hex}.png"


class Report(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="reports")
    block = models.PositiveIntegerField()
    text = models.CharField(max_length=1200)
    image = models.ImageField(upload_to=private_path, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["booking", "block"], name="one_report_per_block"),
            models.CheckConstraint(condition=Q(block__gt=0), name="one_based_blocks"),
        ]


class Alert(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name="alerts")
    raised_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="alerts_raised")
    created_at = models.DateTimeField(auto_now_add=True)
    attended_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="alerts_attended",
                                   null=True, blank=True)
    attended_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=500, blank=True)


class Review(models.Model):
    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name="review")
    rating = models.PositiveSmallIntegerField()
    comment = models.CharField(max_length=600)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(rating__gte=1, rating__lte=5), name="star_range"),
        ]


class Notice(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notices")
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, null=True, blank=True)
    text = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)
