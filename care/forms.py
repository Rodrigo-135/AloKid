from datetime import UTC, datetime, time, timedelta

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone

from .models import COMMUNES, Profile


class SignInForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not hasattr(user, "profile"):
            raise forms.ValidationError("Esta cuenta no tiene un perfil de AloKid.")

    username = forms.CharField(label="Usuario", max_length=150,
                               widget=forms.TextInput(attrs={"autocomplete": "username"}))
    password = forms.CharField(label="Contraseña", strip=False,
                               widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))


class RegistrationForm(UserCreationForm):
    role = forms.ChoiceField(choices=Profile.ROLES[:2], initial="family", label="Tipo de cuenta", widget=forms.RadioSelect)
    first_name = forms.CharField(max_length=60, label="Nombre")
    last_name = forms.CharField(max_length=60, label="Apellido")
    commune = forms.ChoiceField(choices=COMMUNES, label="Comuna")
    years = forms.IntegerField(min_value=0, max_value=80, label="Años de experiencia", required=False)
    rate = forms.IntegerField(min_value=500, max_value=200000, label="Tarifa por hora en CLP", required=False)
    experience = forms.CharField(max_length=800, label="Experiencia declarada", required=False,
                                 widget=forms.Textarea(attrs={"rows": 3}))
    background = forms.CharField(label="Antecedentes ficticios para revisión", max_length=600,
                                 widget=forms.Textarea(attrs={"rows": 2}), required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["role", "first_name", "last_name", "commune", "username",
                  "years", "rate", "experience", "background"]

    def clean(self):
        data = super().clean()
        if data.get("role") == "carer":
            for name in ("years", "rate", "experience", "background"):
                if data.get(name) in ("", None) and not self.has_error(name):
                    self.add_error(name, "Completa este dato para solicitar la revisión.")
        return data

    def create_account(self):
        user = self.save()
        data = self.cleaned_data
        details = {}
        if data["role"] == "carer":
            details = {k: data[k] for k in ("years", "rate", "experience", "background")}
        Profile.objects.create(user=user, role=data["role"], commune=data["commune"], **details)
        return user


def initial_time():
    return {"date": timezone.localdate() + timedelta(days=1), "start": time(10), "end": time(12)}


class ScheduleForm(forms.Form):
    date = forms.DateField(label="Fecha", input_formats=["%Y-%m-%d"],
                           widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    start = forms.TimeField(label="Desde", input_formats=["%H:%M"],
                            widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}))
    end = forms.TimeField(label="Hasta", input_formats=["%H:%M"],
                          widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}))

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("initial", initial_time())
        super().__init__(*args, **kwargs)
        self.fields["date"].widget.attrs["min"] = timezone.localdate().isoformat()

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        if data["end"] <= data["start"]:
            raise forms.ValidationError("La hora de término debe ser posterior al inicio en el mismo día.")
        day = data["date"]
        if day < timezone.localdate() or day.year >= 9999:
            raise forms.ValidationError("Selecciona una fecha actual o futura válida.")
        for name in ("start", "end"):
            naive = datetime.combine(day, data[name])
            local = timezone.make_aware(naive)
            if local.utcoffset() != local.replace(fold=1).utcoffset():
                raise forms.ValidationError("Elige otra hora para evitar el cambio de horario de Chile.")
            data[name] = local.astimezone(UTC)
        if data["start"] <= timezone.now():
            raise forms.ValidationError("Elige un horario futuro.")
        return data


class SearchForm(ScheduleForm):
    commune = forms.ChoiceField(label="Comuna", choices=COMMUNES)
