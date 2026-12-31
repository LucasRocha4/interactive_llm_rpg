(() => {
  'use strict';

  document.querySelectorAll('[data-alternar-senha]').forEach((botao) => {
    const campo = document.getElementById(botao.dataset.alternarSenha);
    if (!campo) return;

    botao.addEventListener('click', () => {
      const mostrar = campo.type === 'password';
      campo.type = mostrar ? 'text' : 'password';
      botao.textContent = mostrar ? 'Ocultar' : 'Mostrar';
      botao.setAttribute('aria-label', `${mostrar ? 'Ocultar' : 'Mostrar'} senha`);
      botao.setAttribute('aria-pressed', String(mostrar));
      campo.focus();
    });
  });

  const countdown = document.querySelector('[data-retry-countdown]');
  if (countdown) {
    const message = document.querySelector('[data-retry-message]');
    const retryLink = document.querySelector('[data-login-retry-link]');
    let remaining = Math.max(1, Number(countdown.dataset.seconds) || 1);
    const tick = () => {
      countdown.textContent = String(remaining);
      if (remaining <= 0) {
        message.textContent = 'Você já pode tentar novamente.';
        retryLink.textContent = 'Voltar ao login';
        retryLink.removeAttribute('aria-disabled');
        return;
      }
      message.textContent = remaining === 1 ? 'segundo restante' : 'segundos restantes';
      remaining -= 1;
      window.setTimeout(tick, 1000);
    };
    tick();
  }

  const form = document.getElementById('login-form');
  if (!form) return;

  const submitButton = form.querySelector('[data-login-submit]');
  const label = form.querySelector('[data-login-label]');
  const feedback = form.querySelector('[data-login-feedback]');
  let captchaRequired = form.dataset.captchaRequired === 'true';
  let siteKey = form.querySelector('#turnstile-widget')?.dataset.sitekey || '';
  let turnstileWidget = null;
  let turnstileToken = '';
  let busy = false;
  let waitingForCaptcha = false;

  const setBusy = (value) => {
    busy = value;
    submitButton.disabled = value;
    submitButton.setAttribute('aria-busy', String(value));
    label.textContent = value ? 'Validando…' : 'Entrar';
  };

  const showFeedback = (message) => {
    feedback.textContent = message;
  };

  const resetTurnstile = () => {
    turnstileToken = '';
    if (turnstileWidget !== null && window.turnstile) {
      window.turnstile.reset(turnstileWidget);
    }
  };

  const loadTurnstile = (key) => {
    siteKey = key || '';
    captchaRequired = true;
    form.dataset.captchaRequired = 'true';
    let widget = form.querySelector('#turnstile-widget');
    if (!widget) {
      widget = document.createElement('div');
      widget.id = 'turnstile-widget';
      widget.className = 'turnstile-bloco';
      const nextField = form.querySelector('input[name="next"]');
      form.insertBefore(widget, nextField);
    }
    let notice = form.querySelector('[data-turnstile-feedback]');
    if (!notice) {
      notice = document.createElement('p');
      notice.className = 'ajuda';
      notice.dataset.turnstileFeedback = '';
      notice.setAttribute('role', 'status');
      notice.textContent = 'A verificação de segurança será iniciada ao continuar.';
      widget.after(notice);
    }

    if (!siteKey) {
      showFeedback('A proteção de login está indisponível. Tente novamente mais tarde.');
      submitButton.disabled = true;
      return;
    }

    const render = () => {
      if (!window.turnstile || turnstileWidget !== null) return;
      turnstileWidget = window.turnstile.render(widget, {
        sitekey: siteKey,
        execution: 'execute',
        appearance: 'interaction-only',
        callback: (token) => {
          turnstileToken = token;
          notice.textContent = 'Verificação concluída.';
          if (waitingForCaptcha) {
            waitingForCaptcha = false;
            sendLogin(token);
          }
        },
        'expired-callback': () => {
          waitingForCaptcha = false;
          setBusy(false);
          showFeedback('A verificação expirou. Tente novamente.');
          resetTurnstile();
        },
        'error-callback': () => {
          waitingForCaptcha = false;
          setBusy(false);
          showFeedback('Não foi possível validar, tente de novo.');
          resetTurnstile();
          return true;
        },
        'timeout-callback': () => {
          waitingForCaptcha = false;
          setBusy(false);
          showFeedback('A verificação demorou demais. Tente novamente.');
          resetTurnstile();
        },
      });
    };

    if (window.turnstile) {
      render();
    } else if (!document.querySelector('script[data-turnstile-api]')) {
      const script = document.createElement('script');
      script.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
      script.async = true;
      script.defer = true;
      script.dataset.turnstileApi = 'true';
      script.onload = render;
      script.onerror = () => {
        setBusy(false);
        showFeedback('Não foi possível validar, tente de novo.');
      };
      document.head.append(script);
    } else {
      document.querySelector('script[data-turnstile-api]').addEventListener('load', render, { once: true });
    }
  };

  const sendLogin = async (token = '') => {
    const data = new FormData(form);
    if (captchaRequired) data.set('cf-turnstile-response', token);
    try {
      const response = await fetch(form.action || window.location.href, {
        method: 'POST',
        body: data,
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
        credentials: 'same-origin',
        redirect: 'follow',
      });
      if (response.status === 429) {
        const retryAfter = Math.max(1, Number(response.headers.get('Retry-After')) || 1);
        window.location.assign(`${form.dataset.blockedUrl}?retry_after=${retryAfter}`);
        return;
      }
      if (response.redirected) {
        window.location.assign(response.url);
        return;
      }
      const result = await response.json();
      showFeedback(result.detail || 'Não foi possível entrar. Tente novamente.');
      if (result.captcha_required) {
        resetTurnstile();
        loadTurnstile(result.turnstile_site_key);
      }
    } catch (error) {
      showFeedback('Não foi possível concluir o login. Verifique sua conexão e tente novamente.');
      resetTurnstile();
    } finally {
      waitingForCaptcha = false;
      setBusy(false);
    }
  };

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    showFeedback('');
    if (captchaRequired) {
      if (!siteKey || !window.turnstile || turnstileWidget === null) {
        setBusy(false);
        showFeedback('Não foi possível validar, tente de novo.');
        return;
      }
      if (turnstileToken) {
        sendLogin(turnstileToken);
        return;
      }
      waitingForCaptcha = true;
      showFeedback('Conclua a verificação para continuar.');
      window.turnstile.execute(turnstileWidget);
      return;
    }
    sendLogin();
  });

  if (captchaRequired && siteKey) loadTurnstile(siteKey);
})();
