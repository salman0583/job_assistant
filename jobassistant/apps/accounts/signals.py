import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Role, User

logger = logging.getLogger("django")


@receiver(post_save, sender=User)
def assign_default_role(sender, instance: User, created, **kwargs):
    if created:
        role, _ = Role.objects.get_or_create(name="job_seeker", defaults={"description": "Default end-user role"})
        instance.roles.add(role)
        logger.info("Assigned default role 'job_seeker' to new user %s", instance.email)
