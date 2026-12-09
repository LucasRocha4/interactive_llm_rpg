from hashlib import sha256

from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.shortcuts import render


MAX_LOGIN_ATTEMPTS = 5
LOGIN_LOCKOUT_SECONDS = 15 * 60


class EmailLoginView(auth_views.LoginView):
    """Aplica limite temporário de tentativas por IP e endereço informado."""

    def _rate_limit_key(self):
        email = self.request.POST.get("username", "").strip().lower()
        address = self.request.META.get("REMOTE_ADDR", "")
        digest = sha256(f"{address}:{email}".encode("utf-8")).hexdigest()
        return f"login-failures:{digest}"

    def post(self, request, *args, **kwargs):
        self.request = request
        self._login_key = self._rate_limit_key()
        if cache.get(self._login_key, 0) >= MAX_LOGIN_ATTEMPTS:
            form = self.get_form()
            form.add_error(None, "Muitas tentativas. Aguarde 15 minutos e tente novamente.")
            return render(
                request,
                self.template_name,
                self.get_context_data(form=form),
                status=429,
            )
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        try:
            attempts = cache.incr(self._login_key)
        except ValueError:
            cache.set(self._login_key, 1, timeout=LOGIN_LOCKOUT_SECONDS)
            attempts = 1
        if attempts >= MAX_LOGIN_ATTEMPTS:
            response = super().form_invalid(form)
            response.status_code = 429
            return response
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(self._login_key)
        return super().form_valid(form)
