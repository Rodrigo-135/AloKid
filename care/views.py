from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Avg, Count, Exists, OuterRef
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import services
from .forms import RegistrationForm, ScheduleForm, SearchForm, SignInForm, initial_time
from .models import Alert, Availability, Booking, Notice, Profile, Review


def only(role):
    def decorate(view):
        @login_required
        @wraps(view)
        def scoped(request, *args, **kwargs):
            if getattr(getattr(request.user, "profile", None), "role", None) != role:
                raise PermissionDenied
            if role == "admin" and not request.user.is_staff:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return scoped
    return decorate


class SignIn(LoginView):
    authentication_form = SignInForm
    template_name = "care/login.html"
    redirect_authenticated_user = True

    def get_default_redirect_url(self):
        person = self.request.user.profile
        role = person.role
        if role == "carer" and not person.verified:
            return "/disponibilidad/"
        return {"admin": "/panel/", "carer": "/reservas/"}.get(role, "/")


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = RegistrationForm(request.POST if request.method == "POST" else None)
    target = request.GET.get("next", "")
    if not target.startswith("/") or not url_has_allowed_host_and_scheme(target, {request.get_host()}):
        target = ""
    if request.method == "POST":
        with transaction.atomic():
            if form.is_valid():
                user = form.create_account()
                login(request, user)
                messages.success(request, "Tu cuenta está lista.")
                if user.profile.role == "carer":
                    return redirect("availability")
                return redirect(target or "home")
    return render(request, "care/register.html", {"form": form, "next": target})


def directory():
    return Profile.objects.filter(
        role="carer", review_status="verified", user__is_active=True
    ).select_related("user").annotate(
        score=Avg("user__carer_bookings__review__rating"),
        n_reviews=Count("user__carer_bookings__review"),
    ).order_by("pk")


@require_GET
def home(request):
    return render(request, "care/home.html", {"carers": directory()[:3], "form": SearchForm()})


@require_GET
def search(request):
    people = directory()
    form = SearchForm(request.GET or None)
    if request.GET:
        if form.is_valid():
            data = form.cleaned_data
            start, end = data["start"], data["end"]
            slots = Availability.objects.filter(carer_id=OuterRef("user_id"), start__lte=start, end__gte=end)
            busy = Booking.objects.filter(carer_id=OuterRef("user_id"), status__in=Booking.BUSY,
                                          start__lt=end, end__gt=start)
            people = people.filter(Exists(slots), ~Exists(busy), commune=data["commune"])
        else:
            people = people.none()
    return render(request, "care/search.html", {"carers": people, "form": form})


def free_times(carer_id):
    now = timezone.now()
    slots = Availability.objects.filter(carer_id=carer_id, end__gt=now)
    busy = list(Booking.objects.filter(carer_id=carer_id, status__in=Booking.BUSY,
                                       end__gt=now).order_by("start"))
    # Restar los intervalos ya comprometidos, conservando los extremos consecutivos.
    for slot in slots:
        start = max(slot.start, (now + timedelta(minutes=1)).replace(second=0, microsecond=0))
        for booking in busy:
            if booking.end <= start or booking.start >= slot.end:
                continue
            if start < booking.start:
                yield start, booking.start
            start = max(start, booking.end)
        if start < slot.end:
            yield start, slot.end


def _profile(request, pk, form=None):
    person = get_object_or_404(directory(), user_id=pk)
    slots = list(free_times(pk))
    if form is None:
        initial = initial_time()
        if slots:
            start, end = map(timezone.localtime, slots[0])
            suggested = start.replace(hour=10, minute=0)
            if start <= suggested and suggested + timedelta(hours=2) <= end:
                start = suggested
            initial = {"date": start.date(), "start": start.time(),
                       "end": min(start + timedelta(hours=2), end).time()}
        form = ScheduleForm(request.GET or None, initial=initial)
    reviews = Review.objects.filter(booking__carer_id=pk).select_related("booking").order_by("-created_at")
    return render(request, "care/profile.html", {
        "person": person, "slots": slots, "reviews": reviews, "form": form,
    })


@require_GET
def profile(request, pk):
    return _profile(request, pk)


@only("family")
@require_POST
def request_booking(request, pk):
    form = ScheduleForm(request.POST)
    if form.is_valid():
        data = form.cleaned_data
        try:
            item = services.request_booking(request.user, pk, data["start"], data["end"])
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Solicitud enviada. Te avisaremos cuando responda la cuidadora.")
            return redirect("booking", pk=item.pk)
    return _profile(request, pk, form)


@only("carer")
@require_http_methods(["GET", "POST"])
def availability(request):
    form = ScheduleForm(request.POST if request.method == "POST" else None)
    slots = request.user.slots.filter(end__gt=timezone.now())
    if form.is_valid():
        start, end = form.cleaned_data["start"], form.cleaned_data["end"]
        with transaction.atomic():
            if slots.filter(start__lt=end, end__gt=start).exists():
                form.add_error(None, "Este horario se cruza con otro de tu disponibilidad.")
            else:
                request.user.slots.create(start=start, end=end)
                messages.success(request, "Horario agregado.")
                return redirect("availability")
    return render(request, "care/availability.html", {"form": form, "slots": slots})


@only("carer")
@require_POST
@transaction.atomic
def remove_slot(request, pk):
    slot = get_object_or_404(request.user.slots, pk=pk)
    if request.user.carer_bookings.filter(
        start__lt=slot.end, end__gt=slot.start, status__in=["requested", "accepted", "confirmed", "active"]
    ).exists():
        messages.error(request, "Resuelve las solicitudes o reservas de este horario antes de quitarlo.")
    else:
        slot.delete()
        messages.success(request, "Horario eliminado.")
    return redirect("availability")


@never_cache
@only("admin")
@require_GET
def dashboard(request):
    carers = Profile.objects.filter(role="carer").select_related("user", "reviewed_by")
    return render(request, "care/dashboard.html", {
        "pending": carers.filter(review_status="pending"),
        "reviewed": carers.exclude(review_status="pending").order_by("-reviewed_at"),
        "alerts": Alert.objects.select_related("booking", "raised_by", "attended_by").order_by(
            "attended_at", "-created_at"),
    })


@only("admin")
@require_POST
@transaction.atomic
def verify(request, pk):
    person = get_object_or_404(Profile, pk=pk, role="carer", review_status="pending")
    status = request.POST.get("decision")
    note = request.POST.get("note", "").strip()
    if status not in ("verified", "rejected") or not 1 <= len(note) <= 500 or "\x00" in note:
        messages.error(request, "Indica una decisión y una nota de 1 a 500 caracteres.")
    else:
        person.review_status = status
        person.review_note = note
        person.reviewed_by = request.user
        person.reviewed_at = timezone.now()
        person.save(update_fields=["reviewed_at", "reviewed_by", "review_status", "review_note"])
        Notice.objects.create(user=person.user, text=f"Revisión ficticia de antecedentes · {person.get_review_status_display()}.")
        messages.success(request, "Decisión registrada en el perfil.")
    return redirect("dashboard")


@only("admin")
@require_POST
def attend(request, pk):
    try:
        services.attend(request.user, pk, request.POST.get("note"))
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, "Atención registrada. Avisamos a quien activó la alerta.")
    return redirect("dashboard")


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def notices(request):
    if request.method == "POST":
        request.user.notices.filter(read=False).update(read=True)
        return redirect("notices")
    return render(request, "care/notices.html", {"items": request.user.notices.order_by("-created_at")})


def help_page(request):
    return render(request, "care/help.html")
