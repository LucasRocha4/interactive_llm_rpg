from hashlib import sha256

from django.conf import settings
from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.shortcuts import render


class EmailLoginView(auth_views.LoginView):
    """Limita os envios do login por IP e endereço informado."""

    def _rate_limit_key(self):
        email = self.request.POST.get("username", "").strip().lower()
        address = self.request.META.get("REMOTE_ADDR", "")
        digest = sha256(f"{address}:{email}".encode("utf-8")).hexdigest()
        return f"login-rate-limit:{digest}"

    def post(self, request, *args, **kwargs):
        self.request = request
        self._login_key = self._rate_limit_key()
        if cache.get(self._login_key, 0) >= settings.LOGIN_MAX_ATTEMPTS:
            return self._rate_limited_response(request)

        try:
            attempts = cache.incr(self._login_key)
        except ValueError:
            cache.set(
                self._login_key,
                1,
                timeout=settings.LOGIN_LOCKOUT_MINUTES * 60,
            )
            attempts = 1
        if attempts > settings.LOGIN_MAX_ATTEMPTS:
            return self._rate_limited_response(request)
        return super().post(request, *args, **kwargs)

    def _rate_limited_response(self, request):
        form = self.get_form()
        form.add_error(
            None,
            f"Muitas tentativas. Aguarde {settings.LOGIN_LOCKOUT_MINUTES} minutos e tente novamente.",
        )
        return render(
            request,
            self.template_name,
            self.get_context_data(form=form),
            status=429,
        )
