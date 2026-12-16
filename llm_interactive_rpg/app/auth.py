import json
import logging
import math
import time
from hashlib import sha256
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import render


LOGGER = logging.getLogger(__name__)
GENERIC_LOGIN_ERROR = 'Usuário ou senha inválidos. Tente novamente.'
TURNSTILE_VERIFY_URL = 'https://challenges.cloudflare.com/turnstile/v0/siteverify'


def _identity(request):
    email = request.POST.get('username', '').strip().lower()
    address = request.META.get('REMOTE_ADDR', '')
    return email, address


def _failure_key(request):
    email, address = _identity(request)
    digest = sha256(f'{address}:{email}'.encode('utf-8')).hexdigest()
    return f'login-failures:{digest}'


def _rate_key(request):
    address = request.META.get('REMOTE_ADDR', '')
    digest = sha256(address.encode('utf-8')).hexdigest()
    return f'login-rate:{digest}'


def _block_key(request):
    return f'{_rate_key(request)}:blocked-until'


def _increment(key, timeout):
    try:
        value = cache.incr(key)
    except ValueError:
        if cache.add(key, 1, timeout=timeout):
            value = 1
        else:
            value = cache.incr(key)
    cache.touch(key, timeout=timeout)
    return value


def _verify_turnstile(token, remote_ip):
    secret = settings.TURNSTILE_SECRET_KEY
    if not secret or not token:
        return False

    data = {'secret': secret, 'response': token}
    if remote_ip:
        data['remoteip'] = remote_ip
    request = Request(
        TURNSTILE_VERIFY_URL,
        data=urlencode(data).encode('ascii'),
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        method='POST',
    )
    try:
        with urlopen(request, timeout=5) as response:
            result = json.loads(response.read().decode('utf-8'))
        return result.get('success') is True
    except (OSError, URLError, ValueError, json.JSONDecodeError):
        LOGGER.warning('Falha ao validar token Turnstile no login.')
        return False


class EmailLoginView(auth_views.LoginView):
    """Login com CAPTCHA progressivo e limite compartilhado por IP."""

    def post(self, request, *args, **kwargs):
        self.request = request
        rate_key = _rate_key(request)
        now = time.time()
        blocked_until = cache.get(_block_key(request), 0)
        if blocked_until > now:
            return self._rate_limited_response(request, math.ceil(blocked_until - now))

        attempts = _increment(rate_key, settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS)
        if attempts > settings.LOGIN_RATE_LIMIT_ATTEMPTS:
            blocked_until = now + settings.LOGIN_RATE_LIMIT_BLOCK_SECONDS
            cache.set(
                _block_key(request),
                blocked_until,
                timeout=settings.LOGIN_RATE_LIMIT_BLOCK_SECONDS,
            )
            return self._rate_limited_response(
                request, settings.LOGIN_RATE_LIMIT_BLOCK_SECONDS,
            )

        self._login_failure_key = _failure_key(request)
        failures = cache.get(self._login_failure_key, 0)
        if failures >= settings.LOGIN_FAILURE_THRESHOLD:
            token = request.POST.get('cf-turnstile-response', '')
            if not _verify_turnstile(token, request.META.get('REMOTE_ADDR', '')):
                self._register_failure()
                return self._invalid_response(request, captcha_required=True)

        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        cache.delete(self._login_failure_key)
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.setdefault('captcha_required', False)
        context.setdefault('turnstile_site_key', settings.TURNSTILE_SITE_KEY)
        return context

    def form_invalid(self, form):
        failures = self._register_failure()
        return self._invalid_response(
            self.request,
            captcha_required=failures >= settings.LOGIN_FAILURE_THRESHOLD,
            form=form,
        )

    def _register_failure(self):
        return _increment(
            self._login_failure_key,
            settings.LOGIN_FAILURE_WINDOW_SECONDS,
        )

    def _invalid_response(self, request, captcha_required, form=None):
        form = form or self.get_form()
        context = self.get_context_data(
            form=form,
            captcha_required=captcha_required,
            turnstile_site_key=settings.TURNSTILE_SITE_KEY,
            login_error=GENERIC_LOGIN_ERROR,
        )
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({
                'detail': GENERIC_LOGIN_ERROR,
                'captcha_required': captcha_required,
                'turnstile_site_key': settings.TURNSTILE_SITE_KEY,
            })
        return self.render_to_response(context)

    def _rate_limited_response(self, request, retry_after):
        retry_after = max(1, retry_after)
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            response = JsonResponse({
                'detail': 'Acesso bloqueado por excesso de tentativas.',
                'retry_after': retry_after,
            }, status=429)
        else:
            response = render(
                request,
                'accounts/login_blocked.html',
                {'retry_after': retry_after},
                status=429,
            )
        response['Retry-After'] = str(retry_after)
        return response


def login_blocked(request):
    try:
        retry_after = max(1, int(request.GET.get('retry_after', '1')))
    except (TypeError, ValueError):
        retry_after = 1
    response = render(
        request,
        'accounts/login_blocked.html',
        {'retry_after': retry_after},
        status=429,
    )
    response['Retry-After'] = str(retry_after)
    return response
