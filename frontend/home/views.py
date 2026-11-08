from django.shortcuts import redirect, render


def home_page(request):
    """Home page intended ONLY for donors and requesters.

    Unauthenticated visitors are redirected to login.
    Administrators are redirected to the dedicated Admin Dashboard.
    Hospital personnel are redirected to the Hospital Dashboard.
    Regular users choose between Donate Blood and Request Blood here.
    """
    if not request.user.is_authenticated:
        return redirect('login')

    is_admin = bool(
        request.user.is_staff
        or request.user.is_superuser
        or (
            hasattr(request.user, 'account_profile')
            and request.user.account_profile.role == 'admin'
        )
    )
    if is_admin:
        return redirect('admin_dashboard')

    account = getattr(request.user, 'account_profile', None)
    if account is not None and account.role == 'hospital_personnel':
        return redirect('hospital_dashboard')

    return render(request, "home/home.html")