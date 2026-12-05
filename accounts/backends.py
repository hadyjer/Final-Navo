from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailOrUsernameModelBackend(ModelBackend):
    """Allow client accounts and Django-created staff users to sign in by email."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(get_user_model().USERNAME_FIELD)
        if not username or password is None:
            return None
        user_model = get_user_model()
        user = user_model._default_manager.filter(email__iexact=username).first()
        if user is None:
            user = user_model._default_manager.filter(username__iexact=username).first()
        if user is None:
            user_model().set_password(password)
            return None
        if user and user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
