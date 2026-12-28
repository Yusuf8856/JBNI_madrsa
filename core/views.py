from django.contrib import messages
from django.shortcuts import redirect, render
from .forms import InquiryForm
from .models import Notice, Program


def home(request):
    programs = Program.objects.filter(is_active=True)
    notices = Notice.objects.filter(is_published=True)[:3]
    return render(request, "core/home.html", {"programs": programs, "notices": notices})


def about(request):
    return render(request, "core/about.html")


def programs(request):
    items = Program.objects.filter(is_active=True)
    return render(request, "core/programs.html", {"programs": items})


def admissions(request):
    return render(request, "core/admissions.html")


def contact(request):
    form = InquiryForm(data=request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Thank you. Your inquiry has been received.")
        return redirect("contact")
    return render(request, "core/contact.html", {"form": form})
