from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError
from django.core.validators import MaxLengthValidator
from django.views.decorators.debug import sensitive_variables

from .models import User, validate_person_or_dept_name


class HardenedAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        label="Nom d'utilisateur ou e-mail",
        max_length=254,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "mcurie ou m.curie@universite.edu",
                "autocomplete": "username",
                "autofocus": True,
            }
        ),
    )
    password = forms.CharField(
        label="Mot de passe",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Entrez votre mot de passe",
                "autocomplete": "current-password",
            }
        ),
    )

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request=request, *args, **kwargs)
        # Allow institutional emails up to 254 chars even though AuthenticationForm
        # resets max_length to User.username.max_length (150).
        email_max_length = User._meta.get_field("email").max_length or 254
        max_len = max(self.fields["username"].max_length or 0, email_max_length)
        self.fields["username"].max_length = max_len
        self.fields["username"].widget.attrs["maxlength"] = str(max_len)
        for validator in self.fields["username"].validators:
            if isinstance(validator, MaxLengthValidator):
                validator.limit_value = max_len

    def clean_username(self):
        return (self.cleaned_data.get("username") or "").strip()

    @sensitive_variables()
    def clean(self):
        identifier = self.cleaned_data.get("username")
        password = self.cleaned_data.get("password")

        if identifier and password:
            self.user_cache = authenticate(
                self.request, username=identifier, password=password
            )
            if self.user_cache is None and "@" in identifier:
                matched = User.objects.filter(email__iexact=identifier).first()
                if matched is not None and matched.get_username() != identifier:
                    self.user_cache = authenticate(
                        self.request,
                        username=matched.get_username(),
                        password=password,
                    )
            if self.user_cache is None:
                raise self.get_invalid_login_error()
            self.confirm_login_allowed(self.user_cache)

        return self.cleaned_data


class ProfessorSignUpForm(UserCreationForm):
    """
    Self-registration form for new university professors.
    Role is unconditionally locked to PROFESSOR; admin flags are never exposed.
    """

    first_name = forms.CharField(
        label="Prénom",
        max_length=80,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Marie",
                "autocomplete": "given-name",
                "autofocus": True,
            }
        ),
    )
    last_name = forms.CharField(
        label="Nom",
        max_length=80,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Curie",
                "autocomplete": "family-name",
            }
        ),
    )
    email = forms.EmailField(
        label="E-mail institutionnel",
        required=True,
        widget=forms.EmailInput(
            attrs={
                "class": "form-control",
                "placeholder": "m.curie@universite.edu",
                "autocomplete": "email",
            }
        ),
    )
    department = forms.CharField(
        label="Département",
        max_length=100,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Physique",
                "autocomplete": "organization",
            }
        ),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = [
            "first_name",
            "last_name",
            "username",
            "email",
            "department",
            "password1",
            "password2",
        ]
        labels = {
            "username": "Nom d'utilisateur",
        }
        help_texts = {
            "username": "Lettres, chiffres et . _ - @ + sans espace.",
        }
        widgets = {
            "username": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "mcurie",
                    "autocomplete": "username",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # BaseUserCreationForm sets autofocus on username; keep autofocus on first_name only.
        self.fields["username"].widget.attrs.pop("autofocus", None)
        self.fields["password1"].label = "Mot de passe"
        self.fields["password1"].help_text = "10 caractères minimum, sans vos nom ou e-mail."
        self.fields["password1"].widget.attrs.update(
            {
                "class": "form-control",
                "placeholder": "10 caractères minimum",
                "autocomplete": "new-password",
            }
        )
        self.fields["password2"].label = "Confirmation"
        self.fields["password2"].help_text = ""
        self.fields["password2"].widget.attrs.update(
            {
                "class": "form-control",
                "placeholder": "Répétez le mot de passe",
                "autocomplete": "new-password",
            }
        )

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("Un compte utilise déjà cette adresse e-mail institutionnelle.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.PROFESSOR
        user.is_staff = False
        user.is_superuser = False
        user.is_active = True
        if commit:
            user.save()
        return user


class AdminUserCreateForm(UserCreationForm):
    first_name = forms.CharField(
        label="Prénom",
        max_length=80,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "ex. Marie"}),
    )
    last_name = forms.CharField(
        label="Nom",
        max_length=80,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "ex. Curie"}),
    )
    email = forms.EmailField(
        label="Adresse e-mail institutionnelle",
        required=True,
        widget=forms.EmailInput(
            attrs={"class": "form-control", "placeholder": "m.curie@universite.edu"}
        ),
    )
    department = forms.CharField(
        label="Département",
        max_length=100,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "ex. Département de physique"}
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
        labels = {
            "username": "Nom d'utilisateur",
            "role": "Rôle",
        }
        widgets = {
            "username": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "ex. mcurie"}
            ),
            "role": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].label = "Mot de passe"
        self.fields["password2"].label = "Confirmation du mot de passe"
        self.fields["password1"].widget.attrs.update({"class": "form-control"})
        self.fields["password2"].widget.attrs.update({"class": "form-control"})

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("Un utilisateur possède déjà cette adresse e-mail institutionnelle.")
        return email


class AdminUserUpdateForm(forms.ModelForm):
    first_name = forms.CharField(
        label="Prénom",
        max_length=80,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    last_name = forms.CharField(
        label="Nom",
        max_length=80,
        required=True,
        validators=[validate_person_or_dept_name],
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "department", "role", "is_active"]
        labels = {
            "email": "Adresse e-mail",
            "department": "Département",
            "role": "Rôle",
            "is_active": "Compte actif",
        }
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
            raise ValidationError("Un autre compte utilise déjà cette adresse e-mail.")
        return email

    def clean(self):
        cleaned_data = super().clean()
        if self.instance.is_superuser and not getattr(self.current_user, "is_superuser", False):
            raise ValidationError(
                "Seul un super-administrateur peut modifier un compte super-administrateur."
            )
        if self.current_user and self.instance.pk == self.current_user.pk:
            if not cleaned_data.get("is_active", True):
                self.add_error("is_active", "Vous ne pouvez pas désactiver votre propre compte actif.")
            if (
                cleaned_data.get("role") != User.Role.ADMIN
                and not self.instance.is_superuser
            ):
                self.add_error(
                    "role",
                    "Vous ne pouvez pas retirer votre propre rôle d'administration universitaire.",
                )
        return cleaned_data
