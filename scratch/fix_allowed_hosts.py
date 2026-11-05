with open('backend/lifelink/settings.py', 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace('ALLOWED_HOSTS = []', "ALLOWED_HOSTS = ['localhost', '127.0.0.1', 'testserver', '*']")

with open('backend/lifelink/settings.py', 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("Updated ALLOWED_HOSTS successfully.")

