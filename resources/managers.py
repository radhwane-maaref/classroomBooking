from django.db import models
from django.utils import timezone


class SoftDeleteQuerySet(models.QuerySet):
    """
    QuerySet that converts bulk `.delete()` calls into soft-deletions (`is_deleted=True`).
    """

    def delete(self):
        return super().update(is_deleted=True, deleted_at=timezone.now())

    def active(self):
        return self.filter(is_deleted=False)

    def archived(self):
        return self.filter(is_deleted=True)


class ActiveManager(models.Manager):
    """
    Default manager returning ONLY non-deleted university classrooms and gadgets.
    """

    def get_queryset(self):
        return SoftDeleteQuerySet(self.model, using=self._db).filter(is_deleted=False)


class AllObjectsManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    """
    Administrative manager returning both active and soft-deleted records,
    with `.archived()` and `.active()` helpers available directly.
    """

    pass
