"""Vistas de reservas. Las transiciones y la autorización de cada escritura viven en services."""

import base64
from io import BytesIO

import qrcode
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Case, When
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from . import services
from .models import Booking, Report


def _visible(user, *, participants_only=False):
    """Aplica el alcance de lectura antes de resolver cualquier identificador."""
    bookings = Booking.objects.all()
    role = getattr(getattr(user, "profile", None), "role", None)
    if role == "family":
        return bookings.filter(family=user)
    if role == "carer":
        return bookings.filter(carer=user)
    if role == "admin" and user.is_staff and not participants_only:
        return bookings
    return bookings.none()


@never_cache
@login_required
@require_GET
def bookings(request):
    items = (
        _visible(request.user)
        .select_related("family", "carer", "review")
        .order_by(
            Case(
                When(status="active", then=0),
                When(status__in=("requested", "accepted", "confirmed"), then=1),
                default=2,
            ),
            "-created_at",
        )
    )
    return render(request, "care/bookings.html", {"bookings": items})


def _qr_image(payload):
    stream = BytesIO()
    qrcode.make(payload, box_size=8).save(stream, format="PNG")
    return "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode("ascii")


def _detail(request, pk, issued=None):
    item = get_object_or_404(
        _visible(request.user).select_related("family", "carer", "review"), pk=pk
    )
    is_family = item.family_id == request.user.pk
    is_carer = item.carer_id == request.user.pk
    in_service = item.status in ("confirmed", "active")
    payments = list(item.payments.order_by("-created_at"))
    alerts = list(item.alerts.select_related("raised_by", "attended_by").order_by("-created_at"))
    context = {
        "booking": item,
        "is_family": is_family,
        "is_carer": is_carer,
        "in_service": in_service,
        "can_cancel": item.status in ("requested", "accepted", "confirmed") and (is_family or is_carer),
        "can_alert": in_service and (is_family or is_carer),
        "payments": payments,
        "alerts": alerts,
        "pending_alert": any(
            a.raised_by_id == request.user.pk and not a.attended_at for a in alerts
        ),
    }
    if in_service:
        now = timezone.now()
        stage = "start" if item.status == "confirmed" else "finish"
        authorization = item.authorizations.filter(stage=stage, used_at=None).first()
        context.update(
            stage=stage,
            authorization=authorization,
            too_early=stage == "start" and not settings.DEMO_MODE and now < item.start,
            too_late=stage == "start" and now >= item.end,
            expired=authorization is not None and authorization.expires_at <= now,
            locked=authorization is not None and authorization.attempts >= settings.PIN_MAX_ATTEMPTS,
            pin_limit=settings.PIN_MAX_ATTEMPTS,
            ttl=settings.PIN_TTL_MINUTES,
        )
        # Solo la respuesta al POST de emisión recibe el PIN y el PNG, nunca la sesión.
        if issued and is_family and authorization and issued[2].pin_hash == authorization.pin_hash:
            context.update(pin=issued[0], qr_image=_qr_image(issued[1]))
    if item.status in ("active", "finished"):
        if is_family or is_carer:
            reports = list(item.reports.order_by("-block"))
            context.update(reports=reports, report_count=len(reports))
            if item.status == "active":
                due = services.due_blocks(item)
                sent = {r.block for r in reports}
                next_block = 1
                while next_block in sent:
                    next_block += 1
                context.update(
                    service_time=services.clock(item),
                    next_block=next_block,
                    next_minutes=next_block * 45,
                    can_report=next_block <= due,
                )
        else:
            context["report_count"] = item.reports.count()
    return render(request, "care/booking.html", context)


@never_cache
@login_required
@require_GET
def booking(request, pk):
    return _detail(request, pk)


@never_cache
@login_required
@require_POST
def action(request, pk, action):
    actor = request.user
    get_object_or_404(_visible(actor), pk=pk)
    data = request.POST
    try:
        if action in ("accept", "reject"):
            services.decide(actor, pk, action == "accept")
            info = "Solicitud aceptada." if action == "accept" else "Solicitud rechazada."
        elif action == "cancel":
            services.cancel(actor, pk)
            info = "Reserva cancelada."
        elif action == "pay":
            if data.get("approve") not in ("0", "1"):
                raise ValidationError("Elige el resultado del pago de prueba.")
            payment = services.pay(actor, pk, data["approve"] == "1")
            if payment.status == "declined":
                messages.error(request, "Pago de prueba rechazado. Puedes volver a intentarlo.")
                return redirect("booking", pk=pk)
            info = "Pago de prueba aprobado. Ya puedes consultar el comprobante."
        elif action == "issue":
            issued = services.issue(actor, pk)
            return _detail(request, pk, issued)
        elif action == "validate":
            services.validate(
                actor, pk, data.get("stage", ""), data.get("code", ""), data.get("method", "pin")
            )
            info = "Servicio iniciado." if data.get("stage") == "start" else "Servicio finalizado."
        elif action == "advance":
            services.advance(actor, pk)
            info = "Adelantaste 45 minutos en esta reserva."
        elif action == "report":
            services.report(
                actor, pk, data.get("text", ""), request.FILES.get("image"), block=data.get("block")
            )
            info = "Reporte enviado a la familia."
        elif action == "alert":
            services.alert(actor, pk)
            info = "Alerta de prueba enviada a administración dentro de AloKid."
        elif action == "review":
            services.review(actor, pk, data.get("rating", ""), data.get("comment", ""))
            info = "Gracias por compartir tu experiencia."
        else:
            raise Http404
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(request, info)
    return redirect("booking", pk=pk)


@never_cache
@login_required
@require_GET
def attachment(request, pk):
    report = get_object_or_404(
        Report,
        pk=pk,
        booking__in=_visible(request.user, participants_only=True),
    )
    if not report.image:
        raise Http404
    try:
        image = report.image.open("rb")
    except FileNotFoundError as exc:
        raise Http404 from exc
    return FileResponse(image)
