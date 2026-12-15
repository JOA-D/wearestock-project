from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import render, redirect
from .forms import SignUpForm
from stores.models import Store, Membership

def signup(request):
    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("dashboard:create_store")
    else:
        form = SignUpForm()
    return render(request, "accounts/signup.html", {"form": form})
