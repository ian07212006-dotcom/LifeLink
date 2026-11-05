path = 'frontend/accounts/views.py'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace(
    "from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'cuasitojahred0610@gmail.com')",
    "from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'LifeLink <lifelink2110@gmail.com>')"
)

with open(path, 'w', encoding='utf-8') as f:
    f.write(text)
print("Updated views.py successfully.")

