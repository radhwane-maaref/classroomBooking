from django import forms

from .models import Classroom, Gadget


class ClassroomForm(forms.ModelForm):
    """
    Formulaire d'administration guidé pour créer et mettre à jour les salles universitaires.
    """

    class Meta:
        model = Classroom
        fields = [
            "code",
            "name",
            "floor",
            "room_type",
            "capacity",
            "has_projector",
            "has_smartboard",
            "has_air_conditioning",
            "has_lab_workstations",
            "status",
            "description",
        ]
        widgets = {
            "code": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "ex. B1-102 ou AMPHI-A",
                    "pattern": "[A-Za-z0-9]{1,8}(-[A-Za-z0-9]{1,8}){0,2}",
                }
            ),
            "name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Optionnel — ex. Salle Ada Lovelace",
                }
            ),
            "floor": forms.NumberInput(
                attrs={"class": "form-control", "min": -2, "max": 20}
            ),
            "room_type": forms.Select(attrs={"class": "form-select"}),
            "capacity": forms.NumberInput(
                attrs={"class": "form-control", "min": 6, "max": 600, "placeholder": "ex. 40"}
            ),
            "has_projector": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "has_smartboard": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "has_air_conditioning": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "has_lab_workstations": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Notes facultatives : disposition des places, logiciels installés, accessibilité...",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].required = False
        self.fields["name"].label = "Nom de la salle (optionnel)"

    def clean_code(self):
        return (self.cleaned_data.get("code") or "").strip().upper()

    def clean_name(self):
        return " ".join((self.cleaned_data.get("name") or "").strip().split())


class GadgetForm(forms.ModelForm):
    """
    Formulaire d'administration guidé pour enregistrer et mettre à jour les équipements et matériels de laboratoire.
    """

    class Meta:
        model = Gadget
        fields = [
            "inventory_code",
            "name",
            "category",
            "brand_model",
            "storage_location",
            "status",
            "condition_status",
            "assigned_classroom",
            "specifications",
            "safety_and_usage_notes",
        ]
        widgets = {
            "inventory_code": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "ex. PROJ-EPSON-01 ou LAB-OSC-02",
                    "pattern": "[A-Za-z]{2,8}-[A-Za-z0-9]{2,10}(-[A-Za-z0-9]{1,6})?",
                }
            ),
            "name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "ex. Vidéoprojecteur Full HD sans fil",
                }
            ),
            "category": forms.Select(attrs={"class": "form-select"}),
            "brand_model": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "ex. Epson EB-FH52 / Tektronix TBS1102C",
                }
            ),
            "storage_location": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "ex. Bureau matériel informatique - Bâtiment A, Salle 004",
                }
            ),
            "status": forms.Select(attrs={"class": "form-select"}),
            "condition_status": forms.Select(attrs={"class": "form-select"}),
            "assigned_classroom": forms.Select(attrs={"class": "form-select"}),
            "specifications": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Spécifications techniques facultatives : adaptateurs HDMI/USB-C inclus, 4000 lumens, 100 MHz...",
                }
            ),
            "safety_and_usage_notes": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Obligatoire pour le matériel de laboratoire (15 caractères min.) : précautions, tension max, EPI...",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assigned_classroom"].queryset = Classroom.objects.all().order_by("code")
        self.fields["assigned_classroom"].empty_label = "— Matériel mobile (aucune salle fixe) —"

    def clean_inventory_code(self):
        return (self.cleaned_data.get("inventory_code") or "").strip().upper()
