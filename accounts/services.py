import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def send_welcome_email(user):
    try:
        send_mail(
            'Welcome to NAVO',
            render_to_string('emails/welcome.txt', {'user': user}),
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=False,
        )
    except Exception:
        logger.exception('Could not send the NAVO welcome email to user %s', user.pk)
