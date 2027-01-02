"""Injeta os assets das ilhas React (Vite) nos templates Django.

Produção: lê ``static/dist/.vite/manifest.json`` gerado por ``npm run build``.
Desenvolvimento: com ``TETRAGON_VITE_DEV=1`` aponta para o servidor HMR (``npm run dev``).
Se não houver build nem dev server, não emite nada e a página segue funcionando sem as ilhas.
"""
import json
import os
from pathlib import Path

from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django import template

register = template.Library()

MANIFEST = Path(__file__).resolve().parent.parent / 'static' / 'dist' / '.vite' / 'manifest.json'
DEV_URL = os.environ.get('TETRAGON_VITE_URL', 'http://localhost:5173')
ENTRY = 'src/main.jsx'


def _dev() -> bool:
    return os.environ.get('TETRAGON_VITE_DEV', '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _manifest():
    try:
        return json.loads(MANIFEST.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


@register.simple_tag
def vite_assets():
    if _dev():
        return format_html(
            '<script type="module">import RefreshRuntime from "{0}/@react-refresh";'
            'RefreshRuntime.injectIntoGlobalHook(window);window.$RefreshReg$=()=>{{}};'
            'window.$RefreshSig$=()=>(t)=>t;window.__vite_plugin_react_preamble_installed__=true;</script>'
            '<script type="module" src="{0}/@vite/client"></script>'
            '<script type="module" src="{0}/{1}"></script>',
            DEV_URL, ENTRY,
        )
    manifest = _manifest()
    entrada = manifest.get(ENTRY) if manifest else None
    if not entrada:
        return ''
    partes = [
        format_html('<link rel="stylesheet" href="{}">', static(f'dist/{css}'))
        for css in entrada.get('css', [])
    ]
    partes.append(format_html('<script type="module" src="{}"></script>', static(f'dist/{entrada["file"]}')))
    return mark_safe(''.join(partes))


@register.simple_tag
def vite_ativo():
    """'true' quando há build (ou dev server) para as ilhas; usado em data-ilhas no <body>."""
    if _dev():
        return 'true'
    manifest = _manifest()
    return 'true' if manifest and manifest.get(ENTRY) else 'false'


@register.simple_tag
def static_v(caminho):
    """URL estática com ?v=<mtime>, para o navegador não servir CSS/JS antigos após uma atualização."""
    url = static(caminho)
    try:
        arquivo = Path(__file__).resolve().parent.parent / 'static' / caminho
        return f'{url}?v={int(arquivo.stat().st_mtime)}'
    except OSError:
        return url
