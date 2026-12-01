from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError

from .models import User, validate_person_or_dept_name


class HardenedAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Enter your university username",
                "autocomplete": "username",
                "autofocus": True,
            }
        ),
    )
    password = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Enter your password",
                "autocomplete": "current-password",
            }
        ),
    )

    def clean_username(self):
        return (self.cleaned_data.get("username") or "").strip()


class AdminUserCreateForm(UserCreationForm):
    first_name = forms.CharField(
        max_length=80,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Marie"}),
    )
    last_name = forms.CharField(
        max_length=80,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Curie"}),
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(
            attrs={"class": "form-control", "placeholder": "m.curie@university.edu"}
        ),
    )
    department = forms.CharField(
        max_length=100,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "e.g. Department of Physics"}
        ),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "department",
            "role",
            "password1",
            "password2",
        ]
        widgets = {
            "username": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. mcurie"}
            ),
            "role": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].widget.attrs.update({"class": "form-control"})
        self.fields["password2"].widget.attrs.update({"class": "form-control"})

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("A user with this institutional email already exists.")
        return email


class AdminUserUpdateForm(forms.ModelForm):
    first_name = forms.CharField(
        max_length=80,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    last_name = forms.CharField(
        max_length=80,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "department", "role", "is_active"]
        widgets = {
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "department": forms.TextInput(attrs={"class": "form-control"}),
            "role": forms.Select(attrs={"class": "form-select"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, current_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.current_user = current_user

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        qs = User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("Another account already uses this email address.")
        return email

    def clean(self):
        cleaned_data = super().clean()
        if self.current_user and self.instance.pk == self.current_user.pk:
            if not cleaned_data.get("is_active", True):
                self.add_error("is_active", "You cannot deactivate your own active account.")
            if (
                cleaned_data.get("role") != User.Role.ADMIN
                and not self.instance.is_superuser
            ):
                self.add_error("role", "You cannot remove your own University Administration role.")
        return cleaned_data
