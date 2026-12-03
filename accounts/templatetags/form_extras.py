from django import template

register = template.Library()


@register.filter(name="render_field")
def render_field(bound_field):
    """
    Renders a Django BoundField with accessible validation attributes when it has errors:
    - Adds `is-invalid` CSS class
    - Sets `aria-invalid="true"`
    - Appends `<id>_error` to `aria-describedby` while preserving any existing helptext ID
    """
    if not bound_field.errors:
        return bound_field

    attrs = {}
    widget_attrs = bound_field.field.widget.attrs
    existing_classes = widget_attrs.get("class", "").split()
    if "is-invalid" not in existing_classes:
        existing_classes.append("is-invalid")
    attrs["class"] = " ".join(existing_classes).strip()
    attrs["aria-invalid"] = "true"

    described_by = []
    if widget_attrs.get("aria-describedby"):
        described_by.extend(widget_attrs["aria-describedby"].split())
    if bound_field.help_text and bound_field.auto_id:
        help_id = f"{bound_field.auto_id}_helptext"
        if help_id not in described_by:
            described_by.append(help_id)
    error_id = f"{bound_field.id_for_label}_error"
    if error_id not in described_by:
        described_by.append(error_id)
    attrs["aria-describedby"] = " ".join(described_by)

    return bound_field.as_widget(attrs=attrs)
