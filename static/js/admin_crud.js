document.addEventListener("DOMContentLoaded", function () {
  const root = document.getElementById("admin-crud-app");
  if (!root) {
    return;
  }

  const classroomsApiUrl = root.dataset.classroomsApi;
  const materialsApiUrl = root.dataset.materialsApi;
  const csrfInput = document.querySelector("#crud-csrf-holder input[name='csrfmiddlewaretoken']");
  const csrfToken = csrfInput ? csrfInput.value : "";

  const feedbackEl = document.getElementById("crud-feedback");
  const tabBtnClassrooms = document.getElementById("tab-btn-classrooms");
  const tabBtnMaterials = document.getElementById("tab-btn-materials");
  const panelClassrooms = document.getElementById("panel-classrooms");
  const panelMaterials = document.getElementById("panel-materials");
  const countClassroomsEl = document.getElementById("count-classrooms");
  const countMaterialsEl = document.getElementById("count-materials");

  const classroomTbody = document.getElementById("classroom-table-body");
  const classroomPagination = document.getElementById("classroom-pagination");
  const materialTbody = document.getElementById("material-table-body");
  const materialPagination = document.getElementById("material-pagination");

  const classroomModal = document.getElementById("classroom-modal");
  const classroomForm = document.getElementById("classroom-form");
  const classroomModalTitle = document.getElementById("classroom-modal-title");
  const classroomFormError = document.getElementById("classroom-form-error");

  const materialModal = document.getElementById("material-modal");
  const materialForm = document.getElementById("material-form");
  const materialModalTitle = document.getElementById("material-modal-title");
  const materialFormError = document.getElementById("material-form-error");

  const deleteModal = document.getElementById("delete-confirm-modal");
  const deleteMessageEl = document.getElementById("delete-modal-message");
  const deleteWarningsEl = document.getElementById("delete-modal-warnings");
  const btnConfirmDelete = document.getElementById("btn-confirm-delete");

  const state = {
    activeTab: "classrooms",
    classroomPage: 1,
    materialPage: 1,
    editingClassroomId: null,
    editingMaterialId: null,
    pendingDelete: null,
  };

  function showFeedback(message, kind) {
    if (!feedbackEl) return;
    feedbackEl.textContent = message;
    feedbackEl.className = "alert alert-" + (kind || "info");
    feedbackEl.hidden = false;
  }

  function clearFeedback() {
    if (!feedbackEl) return;
    feedbackEl.hidden = true;
    feedbackEl.textContent = "";
  }

  function escapeHtml(value) {
    const div = document.createElement("div");
    div.textContent = value == null ? "" : String(value);
    return div.innerHTML;
  }

  async function apiRequest(url, options) {
    const opts = Object.assign({ headers: {} }, options || {});
    opts.headers = Object.assign(
      {
        Accept: "application/json",
        "X-Requested-With": "XMLHttpRequest",
      },
      opts.headers
    );
    if (opts.method && opts.method !== "GET" && opts.method !== "HEAD") {
      opts.headers["X-CSRFToken"] = csrfToken;
      if (opts.body && !opts.headers["Content-Type"]) {
        opts.headers["Content-Type"] = "application/json";
      }
    }

    let response;
    try {
      response = await fetch(url, opts);
    } catch (_networkErr) {
      throw { status: 0, data: { error: "Erreur réseau : impossible de contacter le serveur." } };
    }

    let data = {};
    try {
      data = await response.json();
    } catch (_parseErr) {
      data = { error: "Réponse invalide reçue du serveur (HTTP " + response.status + ")." };
    }

    if (!response.ok) {
      throw { status: response.status, data: data };
    }
    return data;
  }

  function clearFormErrors(form, errorBanner) {
    if (errorBanner) {
      errorBanner.hidden = true;
      errorBanner.textContent = "";
    }
    form.querySelectorAll(".is-invalid").forEach(function (el) {
      el.classList.remove("is-invalid");
    });
    form.querySelectorAll("[data-error-for]").forEach(function (el) {
      el.textContent = "";
    });
  }

  function applyFormErrors(form, errorBanner, errData) {
    clearFormErrors(form, errorBanner);
    const fieldErrors = (errData && errData.field_errors) || {};
    const nonFieldMessages = [];

    Object.keys(fieldErrors).forEach(function (field) {
      const msgs = fieldErrors[field] || [];
      if (field === "__all__" || field === "non_field_errors") {
        msgs.forEach(function (m) {
          nonFieldMessages.push(m);
        });
        return;
      }
      const errSlot = form.querySelector('[data-error-for="' + field + '"]');
      const inputEl = form.querySelector('[name="' + field + '"]');
      if (inputEl) {
        inputEl.classList.add("is-invalid");
      }
      if (errSlot) {
        errSlot.textContent = msgs.join(" ");
      } else {
        msgs.forEach(function (m) {
          nonFieldMessages.push(m);
        });
      }
    });

    const topMsg = nonFieldMessages.length ? nonFieldMessages.join(" ") : errData && errData.error;
    if (errorBanner && topMsg) {
      errorBanner.textContent = topMsg;
      errorBanner.hidden = false;
    }
  }

  function switchTab(tabName) {
    state.activeTab = tabName;
    const isRooms = tabName === "classrooms";
    tabBtnClassrooms.classList.toggle("is-active", isRooms);
    tabBtnClassrooms.setAttribute("aria-selected", String(isRooms));
    tabBtnMaterials.classList.toggle("is-active", !isRooms);
    tabBtnMaterials.setAttribute("aria-selected", String(!isRooms));
    panelClassrooms.hidden = !isRooms;
    panelMaterials.hidden = isRooms;
  }

  tabBtnClassrooms.addEventListener("click", function () {
    switchTab("classrooms");
  });
  tabBtnMaterials.addEventListener("click", function () {
    switchTab("materials");
  });

  function openModal(modal) {
    if (modal && typeof modal.showModal === "function") {
      modal.showModal();
    }
  }

  function closeModal(modal) {
    if (modal && modal.open) {
      modal.close();
    }
  }

  document.querySelectorAll("[data-close-modal]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const target = document.getElementById(btn.getAttribute("data-close-modal"));
      closeModal(target);
    });
  });

  function renderPagination(container, meta, onPageChange) {
    if (!meta || meta.total_pages <= 1) {
      container.hidden = true;
      container.innerHTML = "";
      return;
    }
    container.hidden = false;
    container.innerHTML = "";

    const info = document.createElement("span");
    info.className = "pagination-info";
    info.textContent = "Page " + meta.page + " sur " + meta.total_pages + " (" + meta.total_items + " éléments)";
    container.appendChild(info);

    const group = document.createElement("div");
    group.className = "actions-group";
    if (meta.has_previous) {
      const prevBtn = document.createElement("button");
      prevBtn.type = "button";
      prevBtn.className = "btn btn-sm btn-outline";
      prevBtn.textContent = "Précédent";
      prevBtn.addEventListener("click", function () {
        onPageChange(meta.page - 1);
      });
      group.appendChild(prevBtn);
    }
    if (meta.has_next) {
      const nextBtn = document.createElement("button");
      nextBtn.type = "button";
      nextBtn.className = "btn btn-sm btn-outline";
      nextBtn.textContent = "Suivant";
      nextBtn.addEventListener("click", function () {
        onPageChange(meta.page + 1);
      });
      group.appendChild(nextBtn);
    }
    container.appendChild(group);
  }

  function getSelectOptions(selectId, fallbackOptions) {
    const sel = document.getElementById(selectId);
    if (!sel || !sel.options || !sel.options.length) {
      return fallbackOptions;
    }
    return Array.from(sel.options)
      .filter(function (opt) {
        return Boolean(opt.value);
      })
      .map(function (opt) {
        return { value: opt.value, label: opt.textContent };
      });
  }

  const CLASSROOM_STATUS_OPTIONS = getSelectOptions("room-status", [
    { value: "OPERATIONAL", label: "Opérationnelle" },
    { value: "MAINTENANCE", label: "En maintenance" },
    { value: "OUT_OF_SERVICE", label: "Hors service" },
  ]);

  const MATERIAL_STATUS_OPTIONS = getSelectOptions("mat-status", [
    { value: "AVAILABLE", label: "Disponible" },
    { value: "MAINTENANCE", label: "En maintenance" },
    { value: "OUT_OF_SERVICE", label: "Hors service" },
  ]);

  function applyStatusSelectStyle(selectEl, statusVal) {
    selectEl.classList.remove(
      "is-status-operational",
      "is-status-maintenance",
      "is-status-out-of-service"
    );
    if (statusVal === "OPERATIONAL" || statusVal === "AVAILABLE") {
      selectEl.classList.add("is-status-operational");
    } else if (statusVal === "OUT_OF_SERVICE") {
      selectEl.classList.add("is-status-out-of-service");
    } else {
      selectEl.classList.add("is-status-maintenance");
    }
  }

  function createInlineStatusSelect(options, currentStatus, ariaLabel, onStatusCommit) {
    const select = document.createElement("select");
    select.className = "form-select status-inline-select";
    select.setAttribute("aria-label", ariaLabel);

    options.forEach(function (optData) {
      const opt = document.createElement("option");
      opt.value = optData.value;
      opt.textContent = optData.label;
      select.appendChild(opt);
    });

    const initial = options.some(function (o) { return o.value === currentStatus; })
      ? currentStatus
      : options[0].value;
    select.value = initial;
    applyStatusSelectStyle(select, initial);

    let committedStatus = initial;
    select.addEventListener("change", async function () {
      const nextStatus = select.value;
      if (nextStatus === committedStatus) {
        return;
      }
      clearFeedback();
      select.disabled = true;
      try {
        const persisted = await onStatusCommit(nextStatus);
        committedStatus = persisted || nextStatus;
        select.value = committedStatus;
        applyStatusSelectStyle(select, committedStatus);
      } catch (err) {
        select.value = committedStatus;
        applyStatusSelectStyle(select, committedStatus);
        const fieldErr =
          err &&
          err.data &&
          err.data.field_errors &&
          err.data.field_errors.status &&
          err.data.field_errors.status.join(" ");
        showFeedback(
          fieldErr || (err && err.data && err.data.error) || "Impossible de mettre à jour le statut.",
          "danger"
        );
      } finally {
        select.disabled = false;
      }
    });

    return select;
  }

  async function refreshClassroomSelectOptions() {
    try {
      const data = await apiRequest(classroomsApiUrl + "?page_size=100");
      const rooms = data.results || [];
      const selects = [
        document.getElementById("filter-mat-classroom"),
        document.getElementById("mat-assigned-classroom"),
      ];
      selects.forEach(function (sel, idx) {
        if (!sel) return;
        const currentVal = sel.value;
        const defaultOpts = idx === 0
          ? '<option value="">Toutes les affectations</option><option value="unassigned">Matériel mobile (non rattaché)</option>'
          : '<option value="">Matériel mobile (aucune salle fixe)</option>';
        sel.innerHTML = defaultOpts;
        rooms.forEach(function (room) {
          const opt = document.createElement("option");
          opt.value = String(room.id);
          opt.textContent = room.name ? room.code + " · " + room.name : room.code;
          sel.appendChild(opt);
        });
        sel.value = currentVal;
      });
    } catch (_err) {
      // Keep existing options if refresh fails
    }
  }

  async function loadClassrooms() {
    const params = new URLSearchParams();
    params.set("page", String(state.classroomPage));
    const q = document.getElementById("filter-room-q").value.trim();
    const roomType = document.getElementById("filter-room-type").value;
    const status = document.getElementById("filter-room-status").value;
    const minCap = document.getElementById("filter-room-capacity").value.trim();
    const includeArchived = document.getElementById("filter-room-archived").checked;

    if (q) params.set("q", q);
    if (roomType) params.set("room_type", roomType);
    if (status) params.set("status", status);
    if (minCap) params.set("min_capacity", minCap);
    if (includeArchived) params.set("include_archived", "true");

    try {
      const data = await apiRequest(classroomsApiUrl + "?" + params.toString());
      const rows = data.results || [];
      countClassroomsEl.textContent = String((data.pagination && data.pagination.total_items) || rows.length);
      renderClassroomRows(rows);
      renderPagination(classroomPagination, data.pagination, function (nextPage) {
        state.classroomPage = nextPage;
        loadClassrooms();
      });
    } catch (err) {
      classroomTbody.innerHTML =
        '<tr><td colspan="6" class="empty-cell">' + escapeHtml(err.data.error || "Erreur de chargement.") + "</td></tr>";
      showFeedback(err.data.error || "Impossible de charger les salles.", "danger");
    }
  }

  function renderClassroomRows(rows) {
    if (!rows.length) {
      classroomTbody.innerHTML =
        '<tr><td colspan="6" class="empty-cell">Aucune salle ne correspond aux critères sélectionnés.</td></tr>';
      return;
    }
    classroomTbody.innerHTML = "";
    rows.forEach(function (room) {
      const tr = document.createElement("tr");
      if (room.is_deleted) tr.classList.add("row-archived");

      const matBadgeText = room.assigned_materials_count
        ? room.assigned_materials_count + " matériel(s)"
        : "Aucun matériel fixe";

      const roomNameHtml = room.name
        ? '<span class="cell-sub">' + escapeHtml(room.name) + "</span>"
        : '<span class="cell-sub">Sans nom</span>';

      tr.innerHTML =
        '<td><div class="cell-title"><a href="/resources/classrooms/' +
        room.id +
        '/" class="code-tag">' +
        escapeHtml(room.code) +
        "</a>" +
        roomNameHtml +
        "</div></td>" +
        '<td class="nowrap">Étage ' +
        escapeHtml(room.floor) +
        "</td>" +
        "<td>" +
        escapeHtml(room.room_type_display) +
        ' &middot; <span class="num-tabular">' +
        escapeHtml(room.capacity) +
        " places</span></td>" +
        '<td><button type="button" class="badge ' +
        (room.assigned_materials_count ? "badge-info" : "badge-neutral") +
        ' js-view-room-materials" data-room-id="' +
        room.id +
        '">' +
        escapeHtml(matBadgeText) +
        "</button></td>" +
        '<td class="js-status-cell"></td>' +
        '<td><div class="actions-group js-row-actions"></div></td>';

      const statusCell = tr.querySelector(".js-status-cell");
      if (room.is_deleted) {
        statusCell.innerHTML = '<span class="badge badge-neutral">Archivée</span>';
      } else {
        const currentRoomStatus = room.status || (room.is_operational === false ? "MAINTENANCE" : "OPERATIONAL");
        const statusSelect = createInlineStatusSelect(
          CLASSROOM_STATUS_OPTIONS,
          currentRoomStatus,
          "Statut de la salle " + room.code,
          async function (nextStatus) {
            const res = await apiRequest(classroomsApiUrl + room.id + "/", {
              method: "PATCH",
              body: JSON.stringify({ status: nextStatus }),
            });
            const updated = res.classroom || {};
            room.status = updated.status || nextStatus;
            room.status_display = updated.status_display || room.status_display;
            room.is_operational = updated.is_operational;
            room.is_bookable = updated.is_bookable;
            showFeedback(res.message || "Statut de la salle mis à jour.", "success");
            return room.status;
          }
        );
        statusCell.appendChild(statusSelect);
      }

      const viewMatsBtn = tr.querySelector(".js-view-room-materials");
      viewMatsBtn.addEventListener("click", function () {
        document.getElementById("filter-mat-classroom").value = String(room.id);
        state.materialPage = 1;
        switchTab("materials");
        loadMaterials();
      });

      const actionsEl = tr.querySelector(".js-row-actions");
      if (room.is_deleted) {
        const restoreBtn = document.createElement("button");
        restoreBtn.type = "button";
        restoreBtn.className = "btn btn-sm btn-accent";
        restoreBtn.textContent = "Restaurer";
        restoreBtn.addEventListener("click", function () {
          restoreResource("classroom", room.id);
        });
        actionsEl.appendChild(restoreBtn);
      } else {
        const editBtn = document.createElement("button");
        editBtn.type = "button";
        editBtn.className = "btn btn-sm btn-outline";
        editBtn.textContent = "Modifier";
        editBtn.addEventListener("click", function () {
          openClassroomEdit(room);
        });
        actionsEl.appendChild(editBtn);

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "btn btn-sm btn-danger";
        delBtn.textContent = "Archiver";
        delBtn.addEventListener("click", function () {
          requestDeletePreview("classroom", room.id);
        });
        actionsEl.appendChild(delBtn);
      }

      classroomTbody.appendChild(tr);
    });
  }

  async function loadMaterials() {
    const params = new URLSearchParams();
    params.set("page", String(state.materialPage));
    const q = document.getElementById("filter-mat-q").value.trim();
    const category = document.getElementById("filter-mat-category").value;
    const status = document.getElementById("filter-mat-status").value;
    const condition = document.getElementById("filter-mat-condition").value;
    const classroom = document.getElementById("filter-mat-classroom").value;
    const includeArchived = document.getElementById("filter-mat-archived").checked;

    if (q) params.set("q", q);
    if (category) params.set("category", category);
    if (status) params.set("status", status);
    if (condition) params.set("condition_status", condition);
    if (classroom) params.set("classroom", classroom);
    if (includeArchived) params.set("include_archived", "true");

    try {
      const data = await apiRequest(materialsApiUrl + "?" + params.toString());
      const rows = data.results || [];
      countMaterialsEl.textContent = String((data.pagination && data.pagination.total_items) || rows.length);
      renderMaterialRows(rows);
      renderPagination(materialPagination, data.pagination, function (nextPage) {
        state.materialPage = nextPage;
        loadMaterials();
      });
    } catch (err) {
      materialTbody.innerHTML =
        '<tr><td colspan="6" class="empty-cell">' + escapeHtml(err.data.error || "Erreur de chargement.") + "</td></tr>";
      showFeedback(err.data.error || "Impossible de charger le matériel.", "danger");
    }
  }

  function renderMaterialRows(rows) {
    if (!rows.length) {
      materialTbody.innerHTML =
        '<tr><td colspan="6" class="empty-cell">Aucun matériel ne correspond aux critères sélectionnés.</td></tr>';
      return;
    }
    materialTbody.innerHTML = "";
    rows.forEach(function (mat) {
      const tr = document.createElement("tr");
      if (mat.is_deleted) tr.classList.add("row-archived");

      const roomHtml = mat.assigned_classroom
        ? '<a href="/resources/classrooms/' +
          mat.assigned_classroom.id +
          '/" class="code-tag">' +
          escapeHtml(mat.assigned_classroom.code) +
          "</a>" +
          (mat.assigned_classroom.name
            ? ' <span class="muted">' + escapeHtml(mat.assigned_classroom.name) + "</span>"
            : "")
        : '<span class="badge badge-neutral">Matériel mobile</span>';

      tr.innerHTML =
        '<td><div class="cell-title"><a href="/resources/gadgets/' +
        mat.id +
        '/" class="code-tag">' +
        escapeHtml(mat.inventory_code) +
        '</a><span class="cell-sub">' +
        escapeHtml(mat.name) +
        "</span></div></td>" +
        '<td class="text-small">' +
        escapeHtml(mat.category_display) +
        "</td>" +
        "<td>" +
        escapeHtml(mat.brand_model) +
        "</td>" +
        '<td class="text-small">' +
        roomHtml +
        '<div class="muted mt-xs">' +
        escapeHtml(mat.storage_location) +
        "</div></td>" +
        '<td class="js-status-cell"></td>' +
        '<td><div class="actions-group js-row-actions"></div></td>';

      const statusCell = tr.querySelector(".js-status-cell");
      const conditionNote = document.createElement("div");
      conditionNote.className = "muted text-small mt-xs js-mat-condition-note";
      conditionNote.textContent = "État : " + (mat.condition_status_display || "");

      if (mat.is_deleted) {
        const archivedSpan = document.createElement("span");
        archivedSpan.className = "badge badge-neutral";
        archivedSpan.textContent = "Archivé";
        statusCell.appendChild(archivedSpan);
        statusCell.appendChild(conditionNote);
      } else {
        const currentMatStatus =
          mat.status || (mat.condition_status === "MAINTENANCE" ? "MAINTENANCE" : "AVAILABLE");
        const statusSelect = createInlineStatusSelect(
          MATERIAL_STATUS_OPTIONS,
          currentMatStatus,
          "Statut du matériel " + mat.inventory_code,
          async function (nextStatus) {
            const res = await apiRequest(materialsApiUrl + mat.id + "/", {
              method: "PATCH",
              body: JSON.stringify({ status: nextStatus }),
            });
            const updated = res.material || {};
            mat.status = updated.status || nextStatus;
            mat.status_display = updated.status_display || mat.status_display;
            mat.condition_status = updated.condition_status || mat.condition_status;
            mat.condition_status_display =
              updated.condition_status_display || mat.condition_status_display;
            mat.is_bookable = updated.is_bookable;
            conditionNote.textContent = "État : " + (mat.condition_status_display || "");
            showFeedback(res.message || "Statut du matériel mis à jour.", "success");
            return mat.status;
          }
        );
        statusCell.appendChild(statusSelect);
        statusCell.appendChild(conditionNote);
      }

      const actionsEl = tr.querySelector(".js-row-actions");
      if (mat.is_deleted) {
        const restoreBtn = document.createElement("button");
        restoreBtn.type = "button";
        restoreBtn.className = "btn btn-sm btn-accent";
        restoreBtn.textContent = "Restaurer";
        restoreBtn.addEventListener("click", function () {
          restoreResource("material", mat.id);
        });
        actionsEl.appendChild(restoreBtn);
      } else {
        const editBtn = document.createElement("button");
        editBtn.type = "button";
        editBtn.className = "btn btn-sm btn-outline";
        editBtn.textContent = "Modifier";
        editBtn.addEventListener("click", function () {
          openMaterialEdit(mat);
        });
        actionsEl.appendChild(editBtn);

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "btn btn-sm btn-danger";
        delBtn.textContent = "Archiver";
        delBtn.addEventListener("click", function () {
          requestDeletePreview("material", mat.id);
        });
        actionsEl.appendChild(delBtn);
      }

      materialTbody.appendChild(tr);
    });
  }

  function openClassroomCreate() {
    state.editingClassroomId = null;
    classroomForm.reset();
    document.getElementById("room-floor").value = "0";
    document.getElementById("room-capacity").value = "40";
    document.getElementById("room-status").value = "OPERATIONAL";
    document.getElementById("room-has-ac").checked = true;
    classroomModalTitle.textContent = "Enregistrer une nouvelle salle";
    clearFormErrors(classroomForm, classroomFormError);
    openModal(classroomModal);
  }

  function openClassroomEdit(room) {
    state.editingClassroomId = room.id;
    classroomModalTitle.textContent = "Modifier la salle : " + room.code;
    clearFormErrors(classroomForm, classroomFormError);
    document.getElementById("room-code").value = room.code || "";
    document.getElementById("room-name").value = room.name || "";
    document.getElementById("room-floor").value = room.floor != null ? String(room.floor) : "0";
    document.getElementById("room-status").value =
      room.status || (room.is_operational === false ? "MAINTENANCE" : "OPERATIONAL");
    document.getElementById("room-type").value = room.room_type || "LECTURE_ROOM";
    document.getElementById("room-capacity").value = room.capacity != null ? String(room.capacity) : "40";
    document.getElementById("room-has-projector").checked = Boolean(room.has_projector);
    document.getElementById("room-has-smartboard").checked = Boolean(room.has_smartboard);
    document.getElementById("room-has-ac").checked = Boolean(room.has_air_conditioning);
    document.getElementById("room-has-lab").checked = Boolean(room.has_lab_workstations);
    document.getElementById("room-description").value = room.description || "";
    openModal(classroomModal);
  }

  function openMaterialCreate() {
    state.editingMaterialId = null;
    materialForm.reset();
    document.getElementById("mat-status").value = "AVAILABLE";
    document.getElementById("mat-condition").value = "GOOD";
    materialModalTitle.textContent = "Enregistrer un nouveau matériel";
    clearFormErrors(materialForm, materialFormError);
    openModal(materialModal);
  }

  function openMaterialEdit(mat) {
    state.editingMaterialId = mat.id;
    materialModalTitle.textContent = "Modifier le matériel : " + mat.inventory_code;
    clearFormErrors(materialForm, materialFormError);
    document.getElementById("mat-inventory-code").value = mat.inventory_code || "";
    document.getElementById("mat-name").value = mat.name || "";
    document.getElementById("mat-category").value = mat.category || "VIDEO_PROJECTOR";
    document.getElementById("mat-status").value =
      mat.status || (mat.condition_status === "MAINTENANCE" ? "MAINTENANCE" : "AVAILABLE");
    document.getElementById("mat-condition").value = mat.condition_status || "GOOD";
    document.getElementById("mat-brand-model").value = mat.brand_model || "";
    document.getElementById("mat-assigned-classroom").value = mat.assigned_classroom_id
      ? String(mat.assigned_classroom_id)
      : "";
    document.getElementById("mat-storage-location").value = mat.storage_location || "";
    document.getElementById("mat-specifications").value = mat.specifications || "";
    document.getElementById("mat-safety-notes").value = mat.safety_and_usage_notes || "";
    openModal(materialModal);
  }

  classroomForm.addEventListener("submit", async function (evt) {
    evt.preventDefault();
    clearFeedback();
    clearFormErrors(classroomForm, classroomFormError);

    const payload = {
      code: document.getElementById("room-code").value.trim().toUpperCase(),
      name: document.getElementById("room-name").value.trim(),
      floor: document.getElementById("room-floor").value,
      status: document.getElementById("room-status").value,
      room_type: document.getElementById("room-type").value,
      capacity: document.getElementById("room-capacity").value,
      has_projector: document.getElementById("room-has-projector").checked,
      has_smartboard: document.getElementById("room-has-smartboard").checked,
      has_air_conditioning: document.getElementById("room-has-ac").checked,
      has_lab_workstations: document.getElementById("room-has-lab").checked,
      description: document.getElementById("room-description").value.trim(),
    };

    const isEdit = Boolean(state.editingClassroomId);
    const url = isEdit ? classroomsApiUrl + state.editingClassroomId + "/" : classroomsApiUrl;
    const method = isEdit ? "PUT" : "POST";

    try {
      const data = await apiRequest(url, { method: method, body: JSON.stringify(payload) });
      closeModal(classroomModal);
      showFeedback(data.message || "Salle enregistrée avec succès.", "success");
      await refreshClassroomSelectOptions();
      await loadClassrooms();
      await loadMaterials();
    } catch (err) {
      applyFormErrors(classroomForm, classroomFormError, err.data);
    }
  });

  materialForm.addEventListener("submit", async function (evt) {
    evt.preventDefault();
    clearFeedback();
    clearFormErrors(materialForm, materialFormError);

    const roomVal = document.getElementById("mat-assigned-classroom").value;
    const payload = {
      inventory_code: document.getElementById("mat-inventory-code").value.trim().toUpperCase(),
      name: document.getElementById("mat-name").value.trim(),
      category: document.getElementById("mat-category").value,
      status: document.getElementById("mat-status").value,
      condition_status: document.getElementById("mat-condition").value,
      brand_model: document.getElementById("mat-brand-model").value.trim(),
      assigned_classroom: roomVal ? Number(roomVal) : null,
      storage_location: document.getElementById("mat-storage-location").value.trim(),
      specifications: document.getElementById("mat-specifications").value.trim(),
      safety_and_usage_notes: document.getElementById("mat-safety-notes").value.trim(),
    };

    const isEdit = Boolean(state.editingMaterialId);
    const url = isEdit ? materialsApiUrl + state.editingMaterialId + "/" : materialsApiUrl;
    const method = isEdit ? "PUT" : "POST";

    try {
      const data = await apiRequest(url, { method: method, body: JSON.stringify(payload) });
      closeModal(materialModal);
      showFeedback(data.message || "Matériel enregistré avec succès.", "success");
      await loadMaterials();
      await loadClassrooms();
    } catch (err) {
      applyFormErrors(materialForm, materialFormError, err.data);
    }
  });

  async function requestDeletePreview(kind, id) {
    clearFeedback();
    const baseUrl = kind === "classroom" ? classroomsApiUrl : materialsApiUrl;
    try {
      await apiRequest(baseUrl + id + "/", { method: "DELETE" });
    } catch (err) {
      if (err.status === 409 && err.data && err.data.confirmation_required) {
        state.pendingDelete = { kind: kind, id: id };
        deleteMessageEl.textContent = err.data.message || "Confirmer l'archivage de cet élément ?";
        deleteWarningsEl.innerHTML = "";
        if (err.data.upcoming_bookings_count > 0) {
          const warn = document.createElement("div");
          warn.className = "alert alert-warning";
          warn.textContent =
            err.data.upcoming_bookings_count +
            " réservation(s) confirmée(s) à venir seront annulées automatiquement.";
          deleteWarningsEl.appendChild(warn);
        }
        if (err.data.assigned_materials_count > 0) {
          const info = document.createElement("div");
          info.className = "alert alert-info";
          info.textContent =
            err.data.assigned_materials_count +
            " matériel(s) rattaché(s) seront détachés vers l'inventaire mobile.";
          deleteWarningsEl.appendChild(info);
        }
        openModal(deleteModal);
        return;
      }
      showFeedback((err.data && err.data.error) || "Erreur lors de la préparation de l'archivage.", "danger");
    }
  }

  btnConfirmDelete.addEventListener("click", async function () {
    if (!state.pendingDelete) return;
    const target = state.pendingDelete;
    const baseUrl = target.kind === "classroom" ? classroomsApiUrl : materialsApiUrl;
    try {
      const data = await apiRequest(baseUrl + target.id + "/?confirm=true", {
        method: "DELETE",
        body: JSON.stringify({ confirm: true }),
      });
      closeModal(deleteModal);
      state.pendingDelete = null;
      showFeedback(data.message || "Élément archivé.", "warning");
      await refreshClassroomSelectOptions();
      await loadClassrooms();
      await loadMaterials();
    } catch (err) {
      closeModal(deleteModal);
      showFeedback((err.data && err.data.error) || "Impossible d'archiver cet élément.", "danger");
    }
  });

  async function restoreResource(kind, id) {
    clearFeedback();
    const baseUrl = kind === "classroom" ? classroomsApiUrl : materialsApiUrl;
    try {
      const data = await apiRequest(baseUrl + id + "/restore/", { method: "POST" });
      showFeedback(data.message || "Élément restauré.", "success");
      await refreshClassroomSelectOptions();
      await loadClassrooms();
      await loadMaterials();
    } catch (err) {
      showFeedback((err.data && err.data.error) || "Impossible de restaurer cet élément.", "danger");
    }
  }

  document.getElementById("btn-open-classroom-create").addEventListener("click", openClassroomCreate);
  document.getElementById("btn-open-material-create").addEventListener("click", openMaterialCreate);

  document.getElementById("classroom-filter-form").addEventListener("submit", function (evt) {
    evt.preventDefault();
    state.classroomPage = 1;
    loadClassrooms();
  });
  document.getElementById("btn-reset-room-filters").addEventListener("click", function () {
    document.getElementById("classroom-filter-form").reset();
    state.classroomPage = 1;
    loadClassrooms();
  });

  document.getElementById("material-filter-form").addEventListener("submit", function (evt) {
    evt.preventDefault();
    state.materialPage = 1;
    loadMaterials();
  });
  document.getElementById("btn-reset-mat-filters").addEventListener("click", function () {
    document.getElementById("material-filter-form").reset();
    state.materialPage = 1;
    loadMaterials();
  });

  loadClassrooms();
  loadMaterials();
});
