path = 'frontend/accounts/static/accounts/style.css'
with open(path, 'r', encoding='utf-8') as f:
    css = f.read()

# 1. Update .login rule
old_login = """.login {
    padding: 34px 18px 25px;
    font-family: Arial, sans-serif;
}"""

new_login = """.login {
    margin: max(30px, calc(50vh - 220px)) auto auto;
    padding: 34px 18px 25px;
    font-family: Arial, sans-serif;
}"""

if old_login in css:
    css = css.replace(old_login, new_login)
    print("Replaced .login rule.")
else:
    print("Warning: old_login not found.")

# 2. Update .card.change-pwd margin
old_pwd_margin = "margin: 60px auto auto;"
new_pwd_margin = "margin: max(24px, calc(50vh - 230px)) auto auto;"
if old_pwd_margin in css:
    css = css.replace(old_pwd_margin, new_pwd_margin)
    print("Updated .card.change-pwd margin.")

# 3. Update @media (max-height: 860px) for .login
old_media_login = """.login {
        padding: 26px 18px 20px;
    }"""

new_media_login = """.card.login {
        margin-top: max(24px, calc(50vh - 220px));
        margin-bottom: auto;
        padding: 26px 18px 20px;
    }"""

if old_media_login in css:
    css = css.replace(old_media_login, new_media_login)
    print("Updated media query for .card.login.")
else:
    print("Warning: old_media_login not found.")

with open(path, 'w', encoding='utf-8') as f:
    f.write(css)

print("CSS updated successfully.")

