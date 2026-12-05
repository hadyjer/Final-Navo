from .models import AuditEvent


def record_audit(actor, instance, action, details=None):
    return AuditEvent.objects.create(
        actor=actor if getattr(actor, 'is_authenticated', False) else None,
        action=action,
        object_type=instance._meta.label_lower,
        object_id=str(instance.pk),
        details=details or {},
    )
