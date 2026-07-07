from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render


def web_login(request):
    error = None
    if request.method == "POST":
        email = request.POST.get("email", "")
        password = request.POST.get("password", "")
        user = authenticate(request, username=email, password=password)
        if user is not None:
            login(request, user)
            return redirect("dashboard")
        error = "Invalid email or password."
    return render(request, "dashboard/login.html", {"error": error})


@login_required
def web_logout(request):
    logout(request)
    return redirect("web_login")
