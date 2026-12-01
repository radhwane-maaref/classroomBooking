from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from resources.models import Classroom, Gadget

from .models import Booking


def build_slot_datetimes(target_date: date, start_t: time, end_t: time) -> tuple[datetime, datetime]:
    tz = timezone.get_current_timezone()
    start_dt = timezone.make_aware(datetime.combine(target_date, start_t), tz)
    end_dt = timezone.make_aware(datetime.combine(target_date, end_t), tz)
    return start_dt, end_dt


def get_operating_time_choices() -> list[tuple[str, str]]:
    """
    Returns 30-minute time slot choices across university operating hours (e.g. 08:00 -> 20:00).
    """
    open_hour = getattr(settings, "UNIVERSITY_OPEN_HOUR", 8)
    close_hour = getattr(settings, "UNIVERSITY_CLOSE_HOUR", 20)
    choices = []
    current = datetime(2000, 1, 1, open_hour, 0)
    end = datetime(2000, 1, 1, close_hour, 0)
    while current <= end:
        label = current.strftime("%H:%M")
        choices.append((label, label))
        current += timedelta(minutes=30)
    return choices


def get_conflicting_bookings_map(
    *,
    start_dt: datetime,
    end_dt: datetime,
    resource_type: str | None = None,
) -> dict[tuple[str, int], Booking]:
    """
    Returns a lookup dictionary mapping (resource_type, resource_id) -> conflicting Booking
    for any confirmed reservation overlapping [start_dt, end_dt).
    """
    qs = Booking.objects.filter(
        status=Booking.Status.CONFIRMED,
        start_time__lt=end_dt,
        end_time__gt=start_dt,
    ).select_related("professor")

    if resource_type:
        qs = qs.filter(resource_type=resource_type)

    conflicts: dict[tuple[str, int], Booking] = {}
    for b in qs:
        key = (
            (Booking.ResourceType.CLASSROOM, b.classroom_id)
            if b.classroom_id
            else (Booking.ResourceType.GADGET, b.gadget_id)
        )
        conflicts.setdefault(key, b)
    return conflicts


def build_daily_timeline(
    *,
    target_date: date,
    classroom: Classroom | None = None,
    gadget: Gadget | None = None,
) -> list[dict]:
    """
    Builds a 1-hour or 30-minute visual timeline of slots for a single Classroom or Gadget
    on `target_date`, showing free vs booked segments and who booked them.
    """
    open_hour = getattr(settings, "UNIVERSITY_OPEN_HOUR", 8)
    close_hour = getattr(settings, "UNIVERSITY_CLOSE_HOUR", 20)
    day_start, day_end = build_slot_datetimes(
        target_date, time(open_hour, 0), time(close_hour, 0)
    )

    qs = Booking.objects.filter(
        status=Booking.Status.CONFIRMED,
        start_time__lt=day_end,
        end_time__gt=day_start,
    ).select_related("professor")

    if classroom is not None:
        qs = qs.filter(classroom=classroom)
    elif gadget is not None:
        qs = qs.filter(gadget=gadget)

    day_bookings = list(qs)
    slots = []
    cursor = day_start
    now = timezone.now()

    while cursor < day_end:
        next_cursor = cursor + timedelta(minutes=30)
        occupying = next(
            (b for b in day_bookings if b.start_time < next_cursor and b.end_time > cursor),
            None,
        )
        slots.append(
            {
                "start_label": timezone.localtime(cursor).strftime("%H:%M"),
                "end_label": timezone.localtime(next_cursor).strftime("%H:%M"),
                "is_booked": occupying is not None,
                "is_past": next_cursor <= now,
                "booking": occupying,
            }
        )
        cursor = next_cursor

    return slots


def create_booking_atomic(booking: Booking) -> Booking:
    """
    Atomically validates and saves a Booking inside a database transaction so concurrent
    requests cannot double-book the same classroom or university gadget.
    """
    with transaction.atomic():
        if booking.classroom_id:
            # Refresh resource state inside transaction
            booking.classroom = Classroom.all_objects.get(pk=booking.classroom_id)
        elif booking.gadget_id:
            booking.gadget = Gadget.all_objects.get(pk=booking.gadget_id)

        booking.full_clean()
        booking.save()
    return booking
