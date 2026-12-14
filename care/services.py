"""Cambios de estado de una reserva.

En SQLite, BEGIN IMMEDIATE toma el turno de escritura antes de las consultas de
cada transacción. Así, dos solicitudes de pago no pueden decidir a la vez sobre
un mismo horario libre. Los intervalos son semiabiertos [inicio, fin).
"""

import secrets
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from PIL import Image, ImageOps

from .models import (
    Alert, Authorization, Availability, Booking, Notice, Payment, Profile, Report, Review,
)

BLOCK = timedelta(minutes=45)


def _require_role(actor, *roles):
    if not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied
    try:
        role = actor.profile.role
    except Profile.DoesNotExist:
        raise PermissionDenied from None
    if role not in roles or (role == "admin" and not actor.is_staff):
        raise PermissionDenied
    return role


def _owned(actor, booking_id, role=None):
    """Autorizar al participante antes de revelar el estado o tocar sus datos."""
    role = _require_role(actor, role) if role else _require_role(actor, "family", "carer")
    booking = Booking.objects.select_for_update().filter(pk=booking_id).first()
    if not booking or getattr(booking, f"{role}_id") != actor.pk:
        raise PermissionDenied
    return booking


def _require_state(booking, *states):
    if booking.status not in states:
        raise ValidationError("Esta acción ya no está disponible para la reserva.")


def _notify(booking, user_id, text):
    Notice.objects.create(booking=booking, user_id=user_id, text=f"Reserva #{booking.pk} · {text}")


def _set_state(booking, status, *fields):
    booking.status = status
    booking.save(update_fields=["status", *fields])
    return booking


def _text(value, label, limit):
    value = value.strip() if isinstance(value, str) else ""
    if not 1 <= len(value) <= limit or "\x00" in value:
        raise ValidationError(f"{label} debe tener entre 1 y {limit} caracteres.")
    return value


def _integer(value, message):
    if isinstance(value, str) and len(value) <= 10 and value.isdecimal():
        value = int(value)
    if type(value) is not int:
        raise ValidationError(message)
    return value


def _available_carer(carer_id, start, end):
    carer = Profile.objects.select_for_update().filter(
        user_id=carer_id, role="carer", user__is_active=True, review_status="verified"
    ).first()
    if not carer:
        raise ValidationError("La cuidadora aún no está habilitada para recibir reservas.")
    if not all(isinstance(d, datetime) and timezone.is_aware(d) for d in (start, end)):
        raise ValidationError("Revisa la fecha y el horario de la reserva.")
    if start <= timezone.now() or end.astimezone(UTC) <= start.astimezone(UTC):
        raise ValidationError("Elige un horario futuro con fin posterior al inicio.")
    if not Availability.objects.filter(carer_id=carer_id, start__lte=start, end__gte=end).exists():
        raise ValidationError("El horario está fuera de la disponibilidad de la cuidadora.")
    if Booking.objects.filter(
        carer_id=carer_id, status__in=Booking.BUSY, start__lt=end, end__gt=start
    ).exists():
        raise ValidationError("Ya hay una reserva en ese horario. Elige otro turno.")
    return carer


def quote(rate, start, end):
    """Calcular pesos enteros. La comisión se descuenta del total cobrado."""
    percent = settings.COMMISSION_PERCENT
    duration = end.astimezone(UTC) - start.astimezone(UTC)
    seconds = Decimal(str(duration.total_seconds()))
    total = int((rate * seconds / 3600).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if total < 1 or not 0 <= percent <= 100:
        raise ValidationError("Revisa la tarifa y la duración de la reserva.")
    commission = int((Decimal(total) * percent / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return {
        "rate": rate,
        "commission_percent": percent,
        "total": total,
        "commission": commission,
        "net": total - commission,
    }


@transaction.atomic
def request_booking(actor, carer_id, start, end):
    _require_role(actor, "family")
    carer = _available_carer(carer_id, start, end)
    booking = Booking.objects.create(
        family=actor, carer_id=carer_id, start=start, end=end, commune=carer.commune,
        status="requested", **quote(carer.rate, start, end)
    )
    _notify(booking, carer_id, "Tienes una nueva solicitud de cuidado.")
    return booking


@transaction.atomic
def decide(actor, booking_id, accept):
    booking = _owned(actor, booking_id, "carer")
    _require_state(booking, "requested")
    if type(accept) is not bool:
        raise ValidationError("Selecciona si aceptas o rechazas la solicitud.")
    if accept:
        _available_carer(booking.carer_id, booking.start, booking.end)
        _notify(booking, booking.family_id, "Solicitud aceptada. Simula el pago para confirmar.")
        return _set_state(booking, "accepted")
    _notify(booking, booking.family_id, "La cuidadora rechazó tu solicitud.")
    return _set_state(booking, "rejected")


@transaction.atomic
def pay(actor, booking_id, approve):
    booking = _owned(actor, booking_id, "family")
    if type(approve) is not bool:
        raise ValidationError("Elige aprobar o rechazar el pago de prueba.")
    if approve:
        previous = booking.payments.filter(status="approved").first()
        if previous:
            return previous

    _require_state(booking, "accepted")
    if approve:
        _available_carer(booking.carer_id, booking.start, booking.end)
        _set_state(booking, "confirmed")
        _notify(booking, booking.carer_id, "Pago de prueba aprobado. Reserva confirmada.")
    return Payment.objects.create(
        booking=booking, amount=booking.total, status="approved" if approve else "declined"
    )


@transaction.atomic
def cancel(actor, booking_id):
    booking = _owned(actor, booking_id)
    _require_state(booking, "requested", "accepted", "confirmed")
    recipient = booking.carer_id if actor.pk == booking.family_id else booking.family_id
    text = "Reserva cancelada."
    if booking.status == "confirmed":
        booking.payments.filter(status="approved").update(status="refunded", refunded_at=timezone.now())
        text += " Reembolso simulado completado."
    _notify(booking, recipient, text)
    return _set_state(booking, "cancelled")


def _stage(booking):
    _require_state(booking, "confirmed", "active")
    if booking.status == "active":
        return "finish"
    now = timezone.now()
    if now >= booking.end or (now < booking.start and not settings.DEMO_MODE):
        raise ValidationError("El servicio se puede iniciar durante el horario reservado.")
    if Booking.objects.filter(carer_id=booking.carer_id, status="active").exists():
        raise ValidationError("La cuidadora debe cerrar su otro servicio antes de iniciar este.")
    return "start"


def _verifier(booking_id, stage, method, code):
    # El secreto que protege el PIN de baja entropía vive fuera de la base de datos.
    domain = f"alokid:{booking_id}:{stage}:{method}"
    return salted_hmac(domain, code, algorithm="sha256").hexdigest()


@transaction.atomic
def issue(actor, booking_id):
    booking = _owned(actor, booking_id, "family")
    stage = _stage(booking)
    previous = list(booking.authorizations.values_list("stage", "pin_hash"))
    while True:
        pin = f"{secrets.randbelow(1_000_000):06}"
        if all(_verifier(booking.pk, old, "pin", pin) != digest for old, digest in previous):
            break
    qr = secrets.token_urlsafe(24)
    now = timezone.now()
    authorization, _ = Authorization.objects.update_or_create(
        booking=booking, stage=stage, defaults={
            "pin_hash": _verifier(booking.pk, stage, "pin", pin),
            "qr_hash": _verifier(booking.pk, stage, "qr", qr),
            "created_at": now,
            "expires_at": now + timedelta(minutes=settings.PIN_TTL_MINUTES),
            "attempts": 0,
            "used_at": None,
        }
    )
    return pin, qr, authorization


def validate(actor, booking_id, stage, code, method="pin"):
    with transaction.atomic():
        booking = _owned(actor, booking_id, "carer")
        if stage != _stage(booking) or method not in ("pin", "qr"):
            raise ValidationError("La autorización no corresponde a esta etapa.")
        auth = booking.authorizations.select_for_update().filter(stage=stage).first()
        now = timezone.now()
        if not auth or auth.used_at or auth.expires_at <= now:
            raise ValidationError("Código inexistente, vencido o usado. Pide uno nuevo a la familia.")
        if auth.attempts >= settings.PIN_MAX_ATTEMPTS:
            raise ValidationError("Se agotaron los intentos. Pide un nuevo código a la familia.")

        digest = auth.pin_hash if method == "pin" else auth.qr_hash
        code = code.strip() if isinstance(code, str) and len(code) <= 128 else ""
        if constant_time_compare(_verifier(booking.pk, stage, method, code), digest):
            auth.used_at = now
            auth.save(update_fields=["used_at"])
            if stage == "start":
                booking.started_at = now
                _notify(booking, booking.family_id, "La cuidadora inició el servicio.")
                return _set_state(booking, "active", "started_at")
            booking.finished_at = clock(booking)
            _notify(booking, booking.family_id, "Servicio finalizado. Ya puedes calificarlo.")
            return _set_state(booking, "finished", "finished_at")
        auth.attempts += 1
        auth.save(update_fields=["attempts"])

    # El intento fallido debe quedar confirmado aunque se rechace el código.
    remaining = settings.PIN_MAX_ATTEMPTS - auth.attempts
    if not remaining:
        raise ValidationError("Se agotaron los intentos. Pide un nuevo código a la familia.")
    raise ValidationError(f"Código incorrecto. Intentos disponibles: {remaining}.")


def clock(booking):
    """Reloj solo del servicio. Nunca altera la vigencia real de una autorización."""
    return timezone.now() + timedelta(minutes=booking.demo_minutes)


def due_blocks(booking):
    if not booking.started_at:
        return 0
    elapsed = (booking.finished_at or clock(booking)) - booking.started_at
    return max(0, elapsed // BLOCK)


@transaction.atomic
def advance(actor, booking_id):
    if not settings.DEMO_MODE:
        raise PermissionDenied
    booking = _owned(actor, booking_id)
    _require_state(booking, "active")
    booking.demo_minutes += 45
    booking.save(update_fields=["demo_minutes"])
    return booking


def _clean_image(upload):
    """Limitar la imagen ya decodificada y descartar metadatos y nombre originales."""
    if not hasattr(upload, "size") or upload.size > 3 * 1024 * 1024:
        raise ValidationError("Adjunta una imagen de hasta 3 MB.")
    try:
        upload.seek(0)
        with Image.open(upload, formats=("JPEG", "PNG")) as source:
            if source.width * source.height > 8_000_000:
                raise ValidationError("La imagen supera los 8 megapíxeles.")
            photo = ImageOps.exif_transpose(source).convert("RGB")
            photo.info.clear()
            buffer = BytesIO()
            photo.save(buffer, format="PNG")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ValidationError("Usa una imagen ficticia válida en formato JPEG o PNG.") from None
    # Report.image sustituye este nombre por un UUID en el almacenamiento privado.
    return ContentFile(buffer.getvalue(), name="reporte.png")


@transaction.atomic
def report(actor, booking_id, text, image=None, block=None):
    booking = _owned(actor, booking_id, "carer")
    _require_state(booking, "active")
    due = due_blocks(booking)
    block = due if block is None else _integer(block, "El bloque indicado no es válido.")
    if not 1 <= block <= due:
        raise ValidationError("Aún no se cumplen los 45 minutos de este bloque.")
    if booking.reports.filter(block=block).exists():
        raise ValidationError("Ya enviaste un reporte para este bloque.")
    text = _text(text, "El reporte", 1200)
    attachment = _clean_image(image) if image is not None else None
    _notify(booking, booking.family_id, f"Nuevo reporte de la cuidadora para el bloque {block}.")
    return Report.objects.create(
        booking=booking, block=block, text=text, image=attachment, created_at=clock(booking)
    )


@transaction.atomic
def alert(actor, booking_id):
    booking = _owned(actor, booking_id)
    _require_state(booking, "confirmed", "active")
    if booking.alerts.filter(raised_by=actor, attended_at__isnull=True).exists():
        raise ValidationError("Ya tienes una alerta pendiente de atención.")
    event = Alert.objects.create(booking=booking, raised_by=actor)
    recipient = booking.carer_id if actor.pk == booking.family_id else booking.family_id
    _notify(booking, recipient, "Se activó una alerta de prueba.")
    admins = Profile.objects.filter(role="admin", user__is_staff=True, user__is_active=True)
    for admin_id in admins.values_list("user_id", flat=True):
        _notify(booking, admin_id, "Hay una alerta de prueba pendiente de atención.")
    return event


@transaction.atomic
def attend(actor, alert_id, note):
    _require_role(actor, "admin")
    event = Alert.objects.select_for_update().filter(pk=alert_id).first()
    if not event or event.attended_at:
        raise ValidationError("La alerta no existe o ya fue atendida.")
    event.note = _text(note, "La nota de atención", 500)
    event.attended_by = actor
    event.attended_at = timezone.now()
    event.save(update_fields=["note", "attended_by", "attended_at"])
    _notify(event.booking, event.raised_by_id, "Administración atendió tu alerta de prueba.")
    return event.booking


@transaction.atomic
def review(actor, booking_id, rating, comment):
    booking = _owned(actor, booking_id, "family")
    _require_state(booking, "finished")
    if Review.objects.filter(booking=booking).exists():
        raise ValidationError("Ya calificaste este servicio.")
    message = "Selecciona una calificación de 1 a 5."
    rating = _integer(rating, message)
    if not 1 <= rating <= 5:
        raise ValidationError(message)
    comment = _text(comment, "El comentario", 600)
    _notify(booking, booking.carer_id, "La familia calificó el servicio.")
    return Review.objects.create(booking=booking, rating=rating, comment=comment)
