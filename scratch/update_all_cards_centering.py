path = 'frontend/accounts/static/accounts/style.css'
with open(path, 'r', encoding='utf-8') as f:
    css = f.read()

# 1. Update base .card margin
old_card_margin = "margin: 90px auto auto;"
new_card_margin = "margin: max(24px, calc(50vh - 220px)) auto auto;"
if old_card_margin in css:
    css = css.replace(old_card_margin, new_card_margin)
    print("Updated base .card margin.")
else:
    print("Warning: old_card_margin not found.")

# 2. Update .signup margin
old_signup = """.signup {
    height: auto;
    min-height: 600px;
}"""

new_signup = """.signup {
    height: auto;
    min-height: 600px;
    margin: max(24px, calc(50vh - 220px)) auto 40px;
}"""

if old_signup in css:
    css = css.replace(old_signup, new_signup)
    print("Updated .signup rule.")
else:
    print("Warning: old_signup not found.")

# 3. Update .login margin
old_login_rule = """margin: max(30px, calc(50vh - 220px)) auto auto;"""
new_login_rule = """margin: max(24px, calc(50vh - 220px)) auto auto;"""
if old_login_rule in css:
    css = css.replace(old_login_rule, new_login_rule)
    print("Updated .login margin.")

# 4. Update .card.change-pwd margin
old_change_pwd = "margin: max(24px, calc(50vh - 230px)) auto auto;"
new_change_pwd = "margin: max(24px, calc(50vh - 220px)) auto 30px;"
if old_change_pwd in css:
    css = css.replace(old_change_pwd, new_change_pwd)
    print("Updated .card.change-pwd margin.")

# 5. Update media query block @media (max-height: 860px)
old_media_block = """@media (max-height: 860px) {
    .card {
        margin-top: clamp(16px, 4vh, 46px);
        margin-bottom: clamp(12px, 3vh, 32px);
        padding: 20px;
    }

    .card.login {
        margin-top: max(24px, calc(50vh - 220px));
        margin-bottom: auto;
        padding: 26px 18px 20px;
    }"""

new_media_block = """@media (max-height: 860px) {
    .card {
        margin-top: max(20px, calc(50vh - 220px));
        margin-bottom: clamp(12px, 3vh, 32px);
        padding: 20px;
    }

    .card.login {
        margin-top: max(20px, calc(50vh - 220px));
        margin-bottom: auto;
        padding: 26px 18px 20px;
    }

    .card.signup {
        margin-top: max(20px, calc(50vh - 220px));
        margin-bottom: 30px;
    }

    .card.password {
        margin-top: max(20px, calc(50vh - 220px));
        margin-bottom: auto;
    }"""

if old_media_block in css:
    css = css.replace(old_media_block, new_media_block)
    print("Updated @media (max-height: 860px) block.")
else:
    print("Warning: old_media_block not found.")

# 6. Update change-pwd in media query if exists
old_media_pwd = """@media (max-height: 860px) {
    .card.change-pwd {
        margin-top: clamp(16px, 3vh, 36px);
        margin-bottom: clamp(12px, 2vh, 24px);
        padding: 22px 20px 20px;
    }
}"""

new_media_pwd = """@media (max-height: 860px) {
    .card.change-pwd {
        margin-top: max(20px, calc(50vh - 220px));
        margin-bottom: clamp(16px, 2vh, 28px);
        padding: 22px 20px 20px;
    }
}"""

if old_media_pwd in css:
    css = css.replace(old_media_pwd, new_media_pwd)
    print("Updated media query for .card.change-pwd.")

with open(path, 'w', encoding='utf-8') as f:
    f.write(css)

print("CSS updated successfully.")

