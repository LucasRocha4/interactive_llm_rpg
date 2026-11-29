from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import RegisterForm


def home(request):
    return render(request, 'app/home.html')


@login_required
def hub(request):
    return render(request, 'app/hub.html')


def register(request):
    form = RegisterForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Conta criada. Entre para continuar.')
        return redirect('login')
    return render(request, 'accounts/register.html', {'form': form})
