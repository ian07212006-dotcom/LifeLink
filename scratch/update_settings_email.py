path = 'backend/lifelink/settings.py'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace(
    "_EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', 'cuasitojahred0610@gmail.com')",
    "_EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', 'lifelink2110@gmail.com')"
)
text = text.replace(
    "DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', _EMAIL_HOST_USER)",
    "DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', f'LifeLink <{_EMAIL_HOST_USER}>')"
)

with open(path, 'w', encoding='utf-8') as f:
    f.write(text)
print("Updated settings.py successfully.")

