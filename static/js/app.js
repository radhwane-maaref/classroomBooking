document.addEventListener("DOMContentLoaded", function () {
  // Responsive mobile navigation drawer toggle
  const navToggle = document.getElementById("nav-toggle");
  const primaryNav = document.getElementById("primary-nav");

  if (navToggle && primaryNav) {
    navToggle.addEventListener("click", function () {
      const expanded = navToggle.getAttribute("aria-expanded") === "true";
      navToggle.setAttribute("aria-expanded", String(!expanded));
      primaryNav.classList.toggle("is-open", !expanded);
    });
  }

  // Conditional classroom / gadget selector on booking creation form
  const resourceTypeSelect = document.getElementById("id_resource_type");
  const classroomGroup = document.getElementById("classroom-field-group");
  const gadgetGroup = document.getElementById("gadget-field-group");

  function syncResourceFields() {
    if (!resourceTypeSelect || !classroomGroup || !gadgetGroup) {
      return;
    }
    const isGadget = resourceTypeSelect.value === "GADGET";
    classroomGroup.hidden = isGadget;
    gadgetGroup.hidden = !isGadget;
  }

  if (resourceTypeSelect) {
    resourceTypeSelect.addEventListener("change", syncResourceFields);
    syncResourceFields();
  }

  // Keep end_hour ahead of start_hour on slot pickers when user changes start_hour
  const startHourSelect = document.getElementById("id_start_hour");
  const endHourSelect = document.getElementById("id_end_hour");

  if (startHourSelect && endHourSelect) {
    startHourSelect.addEventListener("change", function () {
      if (!startHourSelect.value || !endHourSelect.value) {
        return;
      }
      if (endHourSelect.value <= startHourSelect.value) {
        const nextIndex = Math.min(
          startHourSelect.selectedIndex + 1,
          endHourSelect.options.length - 1
        );
        if (nextIndex >= 0) {
          endHourSelect.selectedIndex = nextIndex;
        }
      }
    });
  }

  // Blur-triggered validation hints on the professor sign-up form
  const signupForm = document.getElementById("professor-signup-form");
  if (signupForm) {
    const COMMON_PASSWORDS = new Set([
      "1234567890",
      "0123456789",
      "password123",
      "motdepasse",
      "azerty1234",
      "qwerty1234",
      "admin12345",
      "universite",
      "professeur",
    ]);

    function validatePersonOrDept(rawValue, label) {
      const cleaned = rawValue.trim();
      if (!cleaned) {
        return "Ce champ est obligatoire : saisissez votre " + label + ".";
      }
      if (cleaned.length < 2) {
        return "Trop court : saisissez au moins 2 caractères.";
      }
      if (!/[A-Za-zÀ-ÖØ-öø-ÿ]{2,}/.test(cleaned)) {
        return "Saisissez des lettres alphabétiques valides (pas uniquement des chiffres ou symboles).";
      }
      if (/^(.)\1{3,}$/.test(cleaned.toLowerCase())) {
        return "Les caractères répétitifs factices ne sont pas autorisés.";
      }
      return "";
    }

    function validateSignupField(input) {
      const value = input.value;
      const trimmed = value.trim();

      switch (input.id) {
        case "id_username": {
          if (!trimmed) {
            return "Veuillez choisir un nom d'utilisateur (ex. mcurie).";
          }
          if (trimmed.length > 150) {
            return "Le nom d'utilisateur ne doit pas dépasser 150 caractères.";
          }
          if (/\s/.test(value)) {
            return "Le nom d'utilisateur ne peut pas contenir d'espaces.";
          }
          if (!/^[\w.@+-]+$/u.test(trimmed)) {
            return "Caractères autorisés : lettres, chiffres et « @ », « . », « + », « - », « _ » uniquement.";
          }
          return "";
        }
        case "id_first_name":
          return validatePersonOrDept(value, "prénom");
        case "id_last_name":
          return validatePersonOrDept(value, "nom");
        case "id_email": {
          if (!trimmed) {
            return "L'adresse e-mail institutionnelle est obligatoire.";
          }
          if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
            return "Format d'adresse e-mail invalide (attendu : nom@universite.edu).";
          }
          return "";
        }
        case "id_department":
          return validatePersonOrDept(value, "département ou faculté");
        case "id_password1": {
          if (!value) {
            return "Veuillez saisir un mot de passe d'au moins 10 caractères.";
          }
          if (value.length < 10) {
            return (
              "Mot de passe trop court : minimum 10 caractères requis (actuellement " +
              value.length +
              ")."
            );
          }
          if (/^\d+$/.test(value)) {
            return "Le mot de passe ne peut pas être composé uniquement de chiffres.";
          }
          if (COMMON_PASSWORDS.has(value.toLowerCase())) {
            return "Ce mot de passe est trop courant : choisissez une combinaison plus personnelle.";
          }
          const personalTokens = [
            document.getElementById("id_username")?.value,
            document.getElementById("id_first_name")?.value,
            document.getElementById("id_last_name")?.value,
            (document.getElementById("id_email")?.value || "").split("@")[0],
          ]
            .map((t) => (t || "").trim().toLowerCase())
            .filter((t) => t.length >= 3);

          const loweredPwd = value.toLowerCase();
          if (personalTokens.some((tok) => loweredPwd.includes(tok))) {
            return "Le mot de passe est trop proche de vos informations personnelles (identifiant, nom ou e-mail).";
          }
          return "";
        }
        case "id_password2": {
          const pwd1 = document.getElementById("id_password1")?.value || "";
          if (!value) {
            return "Veuillez confirmer votre mot de passe.";
          }
          if (value !== pwd1) {
            return "Les deux mots de passe ne correspondent pas.";
          }
          return "";
        }
        default:
          return "";
      }
    }

    function renderHint(input) {
      const hintEl = document.getElementById("hint-" + input.id);
      if (!hintEl) {
        return;
      }
      const message = validateSignupField(input);
      if (message) {
        hintEl.textContent = message;
        hintEl.hidden = false;
        input.classList.add("is-invalid");
        input.setAttribute("aria-invalid", "true");
        input.setAttribute("aria-describedby", hintEl.id);
      } else {
        hintEl.textContent = "";
        hintEl.hidden = true;
        input.classList.remove("is-invalid");
        input.removeAttribute("aria-invalid");
        input.removeAttribute("aria-describedby");
      }
    }

    const trackedInputs = signupForm.querySelectorAll("input.form-control");
    trackedInputs.forEach(function (input) {
      input.dataset.dirty = "false";

      input.addEventListener("input", function () {
        input.dataset.dirty = "true";
        const serverErrors = input.parentElement?.querySelectorAll(".field-error");
        if (serverErrors) {
          serverErrors.forEach((el) => el.remove());
        }
        // If already showing an invalid state, update/clear live as the user fixes it
        if (input.classList.contains("is-invalid")) {
          renderHint(input);
        }
        // Keep password confirmation synced if user already touched it
        if (input.id === "id_password1") {
          const pwd2 = document.getElementById("id_password2");
          if (pwd2 && pwd2.dataset.dirty === "true" && pwd2.dataset.blurred === "true") {
            renderHint(pwd2);
          }
        }
      });

      input.addEventListener("blur", function () {
        input.dataset.blurred = "true";
        if (input.dataset.dirty === "true") {
          renderHint(input);
        }
      });
    });
  }
});
