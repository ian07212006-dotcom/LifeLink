with open('backend/accounts/management/commands/init_admin.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Update Juancho Terih application seed
old_seed = """        # 1. Seed Donor Applications (Screen 1: Juancho Tech with Blood Type O-)
        if not DonorApplication.objects.filter(full_name='Juancho Tech').exists():
            DonorApplication.objects.create(
                full_name='Juancho Tech',
                email='juancho.tech@example.com',
                phone_number='0917-888-1234',
                blood_type=blood_o_neg or blood_o_pos,
                barangay='Libis',
                city='Quezon City',
                status=DonorApplication.ApplicationStatus.PENDING,
                notes='Registered volunteer donor. Completed online screening form.',
            )
            self.stdout.write(self.style.SUCCESS('Seeded donor application: Juancho Tech (Pending)'))"""

new_seed = """        # 1. Seed Donor Applications (Matching exact Figma frame: Juancho Terih)
        app_terih = DonorApplication.objects.filter(full_name='Juancho Terih').first()
        if not app_terih:
            DonorApplication.objects.create(
                full_name='Juancho Terih',
                formatted_name='Terih, Juancho Tu C.',
                sex='Male',
                barangay='Culiat',
                city='Quezon City',
                date_born='April 14, 2000',
                last_donated='January 17, 2026',
                phone_number='0945 757 2854',
                blood_type=blood_o_pos or blood_o_neg,
                email='juancho.terih@example.com',
                status=DonorApplication.ApplicationStatus.PENDING,
                notes='First-time donor applicant via Quezon City community blood drive.',
            )
            self.stdout.write(self.style.SUCCESS('Seeded donor application: Juancho Terih (Culiat)'))
        else:
            app_terih.formatted_name = 'Terih, Juancho Tu C.'
            app_terih.sex = 'Male'
            app_terih.barangay = 'Culiat'
            app_terih.date_born = 'April 14, 2000'
            app_terih.last_donated = 'January 17, 2026'
            app_terih.phone_number = '0945 757 2854'
            app_terih.status = DonorApplication.ApplicationStatus.PENDING
            app_terih.save()"""

if old_seed in text:
    text = text.replace(old_seed, new_seed)
    print("Replaced old_seed in init_admin.py")
else:
    print("Warning: old_seed not matched")

with open('backend/accounts/management/commands/init_admin.py', 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("Saved init_admin.py successfully.")

