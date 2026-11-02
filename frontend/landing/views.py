from django.shortcuts import render


def front_page(request):
    """Public front page shown to visitors before they log in."""
    return render(request, 'landing/front.html')
