from django.shortcuts import redirect, render


def front_page(request):
    """Public front page shown to visitors before they log in."""
    if request.user.is_authenticated:
        return redirect('register_as')
    return render(request, 'landing/front.html')
