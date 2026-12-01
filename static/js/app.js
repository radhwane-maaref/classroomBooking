document.addEventListener("DOMContentLoaded", function () {
  const resourceTypeSelect = document.getElementById("id_resource_type");
  const classroomGroup = document.getElementById("classroom-field-group");
  const gadgetGroup = document.getElementById("gadget-field-group");

  function syncResourceFields() {
    if (!resourceTypeSelect || !classroomGroup || !gadgetGroup) {
      return;
    }
    if (resourceTypeSelect.value === "GADGET") {
      classroomGroup.style.display = "none";
      gadgetGroup.style.display = "block";
    } else {
      classroomGroup.style.display = "block";
      gadgetGroup.style.display = "none";
    }
  }

  if (resourceTypeSelect) {
    resourceTypeSelect.addEventListener("change", syncResourceFields);
    syncResourceFields();
  }
});
