from datetime import datetime, time, timedelta

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from resources.models import Classroom, Gadget
from resources.validators import validate_meaningful_text

from .models import Booking
from .services import build_slot_datetimes, get_operating_time_choices


def _parse_hhmm(value: str) -> time:
    try:
        return datetime.strptime(value, "%H:%M").time()
    except (TypeError, ValueError) as exc:
        raise ValidationError("Format d'heure invalide. Utilisez HH:MM.") from exc


class AvailabilityFilterForm(forms.Form):
    booking_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    start_hour = forms.ChoiceField(
        required=False, choices=[], widget=forms.Select(attrs={"class": "form-select"})
    )
    end_hour = forms.ChoiceField(
        required=False, choices=[], widget=forms.Select(attrs={"class": "form-select"})
    )
    q = forms.CharField(
        required=False,
        max_length=100,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "Code, salle ou modèle..."}
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        choices = get_operating_time_choices()
        self.fields["start_hour"].choices = choices[:-1]
        self.fields["end_hour"].choices = choices[1:]

    def get_resolved_window(self):
        now_local = timezone.localtime(timezone.now())
        default_date = now_local.date()
        next_hour = max(8, min(18, now_local.hour + 1))
        if now_local.hour >= 19:
            default_date = default_date + timedelta(days=1)
            next_hour = 9
        default_start = f"{next_hour:02d}:00"
        default_end = f"{next_hour + 1:02d}:00"

        if self.is_valid():
            target_date = self.cleaned_data.get("booking_date") or default_date
            start_str = self.cleaned_data.get("start_hour") or default_start
            end_str = self.cleaned_data.get("end_hour") or default_end
        else:
            target_date, start_str, end_str = default_date, default_start, default_end

        start_t = _parse_hhmm(start_str)
        end_t = _parse_hhmm(end_str)
        if end_t <= start_t:
            end_dt_tmp = datetime.combine(target_date, start_t) + timedelta(hours=1)
            end_t = min(end_dt_tmp.time(), time(20, 0))
            end_str = end_t.strftime("%H:%M")

        if not self.is_bound:
            self.initial["booking_date"] = target_date
            self.initial["start_hour"] = start_str
            self.initial["end_hour"] = end_str
        else:
            mutable = self.data.copy()
            if not mutable.get("start_hour"):
                mutable["start_hour"] = start_str
            if not mutable.get("end_hour"):
                mutable["end_hour"] = end_str
            self.data = mutable

        start_dt, end_dt = build_slot_datetimes(target_date, start_t, end_t)
        return target_date, start_dt, end_dt, start_str, end_str


class BookingCreateForm(forms.Form):
    resource_type = forms.ChoiceField(
        label="Type de ressource",
        choices=Booking.ResourceType.choices,
        widget=forms.Select(attrs={"class": "form-select", "id": "id_resource_type"}),
    )
    classroom = forms.ModelChoiceField(
        label="Salle",
        queryset=Classroom.objects.filter(status=Classroom.Status.OPERATIONAL, is_operational=True),
        required=False,
        empty_label="-- Sélectionnez une salle active --",
        widget=forms.Select(attrs={"class": "form-select", "id": "id_classroom"}),
    )
    gadget = forms.ModelChoiceField(
        label="Équipement / Matériel de laboratoire",
        queryset=Gadget.objects.filter(status=Gadget.Status.AVAILABLE).exclude(
            condition_status=Gadget.ConditionStatus.MAINTENANCE
        ),
        required=False,
        empty_label="-- Sélectionnez un équipement disponible --",
        widget=forms.Select(attrs={"class": "form-select", "id": "id_gadget"}),
    )
    booking_date = forms.DateField(
        label="Date",
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    start_hour = forms.ChoiceField(
        label="Heure de début",
        choices=[],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    end_hour = forms.ChoiceField(
        label="Heure de fin",
        choices=[],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    purpose = forms.CharField(
        label="Objet académique / Séance de cours",
        max_length=200,
        validators=[validate_meaningful_text],
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "ex. Cours réseaux informatiques L3 / TP optique physique",
            }
        ),
    )

    def __init__(self, *args, professor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.professor = professor
        choices = get_operating_time_choices()
        self.fields["start_hour"].choices = choices[:-1]
        self.fields["end_hour"].choices = choices[1:]

    def clean(self):
        cleaned_data = super().clean()
        r_type = cleaned_data.get("resource_type")
        classroom = cleaned_data.get("classroom")
        gadget = cleaned_data.get("gadget")
        b_date = cleaned_data.get("booking_date")
        s_str = cleaned_data.get("start_hour")
        e_str = cleaned_data.get("end_hour")
        purpose = cleaned_data.get("purpose")

        if r_type == Booking.ResourceType.CLASSROOM:
            if not classroom:
                self.add_error("classroom", "Veuillez choisir la salle à réserver.")
            cleaned_data["gadget"] = None
            gadget = None
        elif r_type == Booking.ResourceType.GADGET:
            if not gadget:
                self.add_error("gadget", "Veuillez choisir l'équipement universitaire à réserver.")
            cleaned_data["classroom"] = None
            classroom = None

        if self.errors or not (b_date and s_str and e_str and purpose):
            return cleaned_data

        start_dt, end_dt = build_slot_datetimes(b_date, _parse_hhmm(s_str), _parse_hhmm(e_str))
        candidate = Booking(
            professor=self.professor,
            resource_type=r_type,
            classroom=classroom,
            gadget=gadget,
            booking_date=b_date,
            start_time=start_dt,
            end_time=end_dt,
            purpose=purpose.strip(),
            status=Booking.Status.CONFIRMED,
        )
        try:
            candidate.clean()
        except ValidationError as exc:
            field_map = {
                "start_time": "start_hour",
                "end_time": "end_hour",
            }
            if hasattr(exc, "error_dict"):
                for field, error_list in exc.error_dict.items():
                    target_field = field_map.get(field, field)
                    if target_field not in self.fields:
                        target_field = None
                    for err in error_list:
                        self.add_error(target_field, err)
            else:
                self.add_error(None, exc)
            return cleaned_data

        self.booking_instance = candidate
        return cleaned_data
