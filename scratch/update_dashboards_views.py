with open('frontend/dashboards/views.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Add admin redirection at the top of donor(request)
old_donor = """@login_required
def donor(request):
    \"\"\"Handle donor actions and provide the data for donor.html and modal.html.\"\"\"
    _expire_stale_requests()"""

new_donor = """@login_required
def donor(request):
    \"\"\"Handle donor actions and provide the data for donor.html and modal.html.\"\"\"
    if request.user.is_staff or request.user.is_superuser or (
        hasattr(request.user, 'account_profile') and request.user.account_profile.role == 'admin'
    ):
        return redirect('admin_dashboard')
    _expire_stale_requests()"""

old_requester = """@login_required
def requester(request):
    \"\"\"Handle requester cancellation and provide data for requester dashboard dialogs.\"\"\"
    _expire_stale_requests()"""

new_requester = """@login_required
def requester(request):
    \"\"\"Handle requester cancellation and provide data for requester dashboard dialogs.\"\"\"
    if request.user.is_staff or request.user.is_superuser or (
        hasattr(request.user, 'account_profile') and request.user.account_profile.role == 'admin'
    ):
        return redirect('admin_dashboard')
    _expire_stale_requests()"""

if old_donor in text:
    text = text.replace(old_donor, new_donor)
    print("Updated donor view")
else:
    print("Warning: old_donor not matched")

if old_requester in text:
    text = text.replace(old_requester, new_requester)
    print("Updated requester view")
else:
    print("Warning: old_requester not matched")

with open('frontend/dashboards/views.py', 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("Updated frontend/dashboards/views.py successfully.")

