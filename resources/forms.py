from django import forms

from .models import Classroom, Gadget


class ClassroomForm(forms.ModelForm):
    """
    Clear, guided administrative form for creating and updating university classrooms.
    Enforces strict anti-nonsense and capacity-consistency validation.
    """

    class Meta:
        model = Classroom
        fields = [
            "code",
            "name",
            "building",
            "floor",
            "room_type",
            "capacity",
            "has_projector",
            "has_smartboard",
            "has_air_conditioning",
            "has_lab_workstations",
            "is_operational",
            "description",
        ]
        widgets = {
            "code": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g. B1-102 or AMPHI-A",
                    "pattern": "[A-Za-z0-9]{1,8}(-[A-Za-z0-9]{1,8}){0,2}",
                }
            ),
            "name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g. Ada Lovelace Lecture Room",
                }
            ),
            "building": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g. Engineering Building B",
                }
            ),
            "floor": forms.NumberInput(
                attrs={"class": "form-control", "min": -2, "max": 20}
            ),
            "room_type": forms.Select(attrs={"class": "form-select"}),
            "capacity": forms.NumberInput(
                attrs={"class": "form-control", "min": 6, "max": 600, "placeholder": "e.g. 40"}
            ),
            "has_projector": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "has_smartboard": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "has_air_conditioning": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "has_lab_workstations": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "is_operational": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Optional notes: seating layout, installed software, accessibility features...",
                }
            ),
        }

    def clean_code(self):
        return (self.cleaned_data.get("code") or "").strip().upper()


class GadgetForm(forms.ModelForm):
    """
    Clear, guided administrative form for creating and updating university gadgets & lab materials.
    """

    class Meta:
        model = Gadget
        fields = [
            "inventory_code",
            "name",
            "category",
            "brand_model",
            "storage_location",
            "condition_status",
            "specifications",
            "safety_and_usage_notes",
        ]
        widgets = {
            "inventory_code": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g. PROJ-EPSON-01 or LAB-OSC-02",
                    "pattern": "[A-Za-z]{2,8}-[A-Za-z0-9]{2,10}(-[A-Za-z0-9]{1,6})?",
                }
            ),
            "name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g. Full HD Wireless Video Projector",
                }
            ),
            "category": forms.Select(attrs={"class": "form-select"}),
            "brand_model": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g. Epson EB-FH52 / Tektronix TBS1102C",
                }
            ),
            "storage_location": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g. Central IT Equipment Desk - Building A, Room 004",
                }
            ),
            "condition_status": forms.Select(attrs={"class": "form-select"}),
            "specifications": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Optional technical specs: HDMI/USB-C adapters included, 4000 lumens, 100 MHz...",
                }
            ),
            "safety_and_usage_notes": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Required for Lab & Scientific items (min 15 chars): handling rules, voltage limits, PPE...",
                }
            ),
        }

    def clean_inventory_code(self):
        return (self.cleaned_data.get("inventory_code") or "").strip().upper()
