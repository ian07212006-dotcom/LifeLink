with open('backend/accounts/models.py', 'r', encoding='utf-8') as f:
    text = f.read()

target = """    full_name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    phone_number = models.CharField(max_length=30)"""

replacement = """    full_name = models.CharField(max_length=150)
    formatted_name = models.CharField(max_length=150, blank=True)
    sex = models.CharField(max_length=20, default='Male')
    date_born = models.CharField(max_length=50, default='April 14, 2000')
    last_donated = models.CharField(max_length=50, default='January 17, 2026')
    email = models.EmailField(blank=True)
    phone_number = models.CharField(max_length=30)"""

if target in text:
    text = text.replace(target, replacement)
    print("Updated DonorApplication fields in models.py")

with open('backend/accounts/models.py', 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("Saved models.py successfully.")

