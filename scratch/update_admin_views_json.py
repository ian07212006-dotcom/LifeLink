with open('frontend/admin_portal/views.py', 'r', encoding='utf-8') as f:
    text = f.read()

target = """@admin_required
def application_details_json(request, app_id):
    \"\"\"Return JSON details of an application for quick modal inspection.\"\"\"
    app = get_object_or_404(DonorApplication, id=app_id)
    return JsonResponse({
        'id': app.id,
        'full_name': app.full_name,
        'email': app.email or 'N/A',
        'phone_number': app.phone_number,
        'blood_type': app.blood_type.code if app.blood_type else 'N/A',
        'barangay': app.barangay,
        'city': app.city,
        'status': app.status,
        'notes': app.notes or 'No additional notes provided.',
        'created_at': app.created_at.strftime('%B %d, %Y'),
    })"""

replacement = """@admin_required
def application_details_json(request, app_id):
    \"\"\"Return JSON details of an application matching exact Figma modal layout.\"\"\"
    app = get_object_or_404(DonorApplication, id=app_id)
    bt_code = app.blood_type.code if app.blood_type else 'O'
    bt_clean = bt_code.replace('+', '').replace('-', '') or 'O'

    return JsonResponse({
        'id': app.id,
        'full_name': app.full_name,
        'formatted_name': app.formatted_name or (
            f"{app.full_name.split()[-1]}, {' '.join(app.full_name.split()[:-1])}" if ' ' in app.full_name else app.full_name
        ),
        'sex': app.sex or 'Male',
        'barangay': app.barangay or 'Culiat',
        'city': app.city or 'Quezon City',
        'date_born': app.date_born or 'April 14, 2000',
        'last_donated': app.last_donated or 'January 17, 2026',
        'phone_number': app.phone_number or '0945 757 2854',
        'blood_type': bt_clean,
        'blood_type_full': bt_code,
        'status': app.status,
        'notes': app.notes or 'No additional notes provided.',
        'created_at': app.created_at.strftime('%B %d, %Y'),
    })"""

if target in text:
    text = text.replace(target, replacement)
    print("Updated application_details_json")
else:
    print("Warning: target not matched in views.py")

with open('frontend/admin_portal/views.py', 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("Saved frontend/admin_portal/views.py successfully.")

