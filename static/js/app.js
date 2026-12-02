document.addEventListener("DOMContentLoaded", function () {
  // Responsive mobile navigation drawer toggle
  const navToggle = document.getElementById("nav-toggle");
  const primaryNav = document.getElementById("primary-nav");
  const adminSubnav = document.getElementById("admin-subnav");

  if (navToggle && primaryNav) {
    navToggle.addEventListener("click", function () {
      const expanded = navToggle.getAttribute("aria-expanded") === "true";
      navToggle.setAttribute("aria-expanded", String(!expanded));
      primaryNav.classList.toggle("is-open", !expanded);
      if (adminSubnav) {
        adminSubnav.classList.toggle("is-open", !expanded);
      }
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

  // Accessible password visibility toggle (login & signup)
  const passwordToggleButtons = document.querySelectorAll("[data-toggle-password]");
  passwordToggleButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      const wrapper = button.closest(".password-field");
      const input = wrapper ? wrapper.querySelector("input") : null;
      if (!input) {
        return;
      }
      const reveal = input.type === "password";
      input.type = reveal ? "text" : "password";
      button.setAttribute("aria-pressed", String(reveal));
      button.setAttribute(
        "aria-label",
        reveal ? "Masquer le mot de passe" : "Afficher le mot de passe"
      );
      const eyeIcon = button.querySelector(".icon-eye");
      const eyeOffIcon = button.querySelector(".icon-eye-off");
      if (eyeIcon) {
        eyeIcon.hidden = reveal;
      }
      if (eyeOffIcon) {
        eyeOffIcon.hidden = !reveal;
      }
    });
  });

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
        return "Saisissez votre " + label + ".";
      }
      if (cleaned.length < 2) {
        return "Minimum 2 caractères requis.";
      }
      if (!/[A-Za-zÀ-ÖØ-öø-ÿ]{2,}/.test(cleaned)) {
        return "Saisissez au moins 2 lettres.";
      }
      if (/^(.)\1{3,}$/.test(cleaned.toLowerCase())) {
        return "Caractères répétitifs non autorisés.";
      }
      return "";
    }

    function validateSignupField(input) {
      const value = input.value;
      const trimmed = value.trim();

      switch (input.id) {
        case "id_username": {
          if (!trimmed) {
            return "Choisissez un nom d'utilisateur (ex. mcurie).";
          }
          if (trimmed.length > 150) {
            return "Maximum 150 caractères.";
          }
          if (/\s/.test(value)) {
            return "Aucun espace autorisé.";
          }
          if (!/^[\w.@+-]+$/u.test(trimmed)) {
            return "Caractères autorisés : lettres, chiffres et . _ - @ +.";
          }
          return "";
        }
        case "id_first_name":
          return validatePersonOrDept(value, "prénom");
        case "id_last_name":
          return validatePersonOrDept(value, "nom");
        case "id_email": {
          if (!trimmed) {
            return "Saisissez votre e-mail institutionnel.";
          }
          if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
            return "Format invalide (ex. m.curie@universite.edu).";
          }
          return "";
        }
        case "id_department":
          return validatePersonOrDept(value, "département");
        case "id_password1": {
          if (!value) {
            return "Saisissez au moins 10 caractères.";
          }
          if (value.length < 10) {
            return "10 caractères minimum (" + value.length + "/10).";
          }
          if (/^\d+$/.test(value)) {
            return "Ne peut pas contenir uniquement des chiffres.";
          }
          if (COMMON_PASSWORDS.has(value.toLowerCase())) {
            return "Mot de passe trop courant.";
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
            return "Trop proche de votre nom, identifiant ou e-mail.";
          }
          return "";
        }
        case "id_password2": {
          const pwd1 = document.getElementById("id_password1")?.value || "";
          if (!value) {
            return "Confirmez votre mot de passe.";
          }
          if (value !== pwd1) {
            return "Les mots de passe ne correspondent pas.";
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
      if (input.dataset.baseDescribedby === undefined) {
        input.dataset.baseDescribedby = (input.getAttribute("aria-describedby") || "").trim();
      }
      const baseDescribedBy = input.dataset.baseDescribedby;
      const message = validateSignupField(input);
      if (message) {
        hintEl.textContent = message;
        hintEl.hidden = false;
        input.classList.add("is-invalid");
        input.setAttribute("aria-invalid", "true");
        const tokens = baseDescribedBy ? baseDescribedBy.split(/\s+/) : [];
        if (!tokens.includes(hintEl.id)) {
          tokens.push(hintEl.id);
        }
        input.setAttribute("aria-describedby", tokens.join(" "));
      } else {
        hintEl.textContent = "";
        hintEl.hidden = true;
        input.classList.remove("is-invalid");
        input.removeAttribute("aria-invalid");
        if (baseDescribedBy) {
          input.setAttribute("aria-describedby", baseDescribedBy);
        } else {
          input.removeAttribute("aria-describedby");
        }
      }
    }

    const trackedInputs = signupForm.querySelectorAll("input.form-control");
    trackedInputs.forEach(function (input) {
      input.dataset.dirty = "false";

      input.addEventListener("input", function () {
        input.dataset.dirty = "true";
        const fieldGroup = input.closest(".form-group");
        const serverErrors = fieldGroup ? fieldGroup.querySelectorAll(".field-error") : null;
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
