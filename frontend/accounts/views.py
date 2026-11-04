from django.contrib.auth import authenticate, login, logout
from django.shortcuts import redirect, render


SESSION_KEY = 'signup_draft'
ACCOUNT_ROLES = ('donor', 'requester')


def _dashboard_for(user):
    """Donors and requesters land on different pages after signing in."""
    account = getattr(user, 'account_profile', None)
    if account is not None and account.role == 'donor':
        return 'donor_dashboard'
    return 'requester_dashboard'


def _build_signup_draft(post):
    """Map the signup page fields onto the POST /api/register/ JSON contract."""
    role = post.get('role', '')
    if role not in ACCOUNT_ROLES:
        return None

    name_parts = [
        post.get('first_name', '').strip(),
        post.get('middle_initial', '').strip(),
        post.get('surname', '').strip(),
    ]
    draft = {
        'full_name': ' '.join(part for part in name_parts if part),
        'email': post.get('email', '').strip(),
        'phone_number': post.get('phone', '').strip(),
        # Barangay Area is a free-text field stored on AccountProfile for both roles.
        'barangay': post.get('barangay', '').strip(),
        'role': role,
    }
    if role == 'donor':
        # The blood type value is the id returned by GET /api/lookups/.
        draft['blood_type_id'] = post.get('blood_type', '').strip()
    else:
        # The signup form no longer asks for the requester type, so requesters
        # default to registering as the patient themselves.
        draft['requester_type'] = 'patient'
    return draft


def login_page(request):
    if request.GET.get('registered'):
        # The signup draft is no longer needed once the account exists.
        request.session.pop(SESSION_KEY, None)

    context = {
        'registered': bool(request.GET.get('registered')),
        'error': '',
        'username': '',
    }
    if request.method == 'POST':
        # Registering stores the email in Django's username field, so that is
        # what the "Username" box on the login page expects.
        context['username'] = request.POST.get('username', '').strip()
        user = authenticate(
            request,
            username=context['username'],
            password=request.POST.get('password', ''),
        )
        if user is None:
            context['error'] = 'Incorrect username or password.'
            return render(request, 'accounts/login.html', context)
        login(request, user)
        if not request.POST.get('remember'):
            # Without "Remember Me" the session ends when the browser closes.
            request.session.set_expiry(0)
            # Everyone lands on the home page and chooses Request or Donate there.
        return redirect('home_page')

    return render(request, 'accounts/login.html', context)


def signup_page(request):
    if request.method == 'POST':
        draft = _build_signup_draft(request.POST)
        if draft is None:
            return redirect('signup')
        request.session[SESSION_KEY] = draft
        # The password is set on the next page and posted to /api/register/.
        return redirect('password')
    request.session.pop(SESSION_KEY, None)
    return render(request, 'accounts/signup.html')


def password_page(request):
    draft = request.session.get(SESSION_KEY)
    if not draft:
        # Only reachable after the signup step has collected the account fields.
        return redirect('signup')
    return render(request, 'accounts/password.html', {'signup_draft': draft})


def logout_page(request):
    """End the session so users can switch between requester and donor accounts."""
    logout(request)
    return redirect('login')
