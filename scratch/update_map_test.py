with open('backend/lifelink/urls.py', 'r', encoding='utf-8') as f:
    text = f.read()

target = """def map_test(request):"""
replacement = """def map_test(request):
    if request.user.is_authenticated:
        is_admin = bool(
            request.user.is_staff
            or request.user.is_superuser
            or (
                hasattr(request.user, 'account_profile')
                and request.user.account_profile.role == 'admin'
            )
        )
        if is_admin:
            from django.shortcuts import redirect
            return redirect('admin_dashboard')"""

if target in text:
    text = text.replace(target, replacement)
    print("Updated map_test with admin redirect")

with open('backend/lifelink/urls.py', 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("Updated backend/lifelink/urls.py successfully.")

