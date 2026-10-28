from django.shortcuts import render, redirect


def login_page(request):
    return render(request, 'accounts/login.html')


def signup_page(request):
    if request.method == 'POST':
        return redirect('password')
    return render(request, 'accounts/signup.html')


def password_page(request):
    return render(request, 'accounts/password.html')
