with open('backend/accounts/models.py', 'r', encoding='utf-8') as f:
    content = f.read()

model_code = """

class PasswordResetCode(models.Model):
    \"\"\"Stores single-use 6-digit verification codes for password reset.\"\"\"

    email = models.EmailField(db_index=True)
    code_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    attempts = models.IntegerField(default=0)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        status = 'used' if self.is_used else 'active'
        return f'Reset code for {self.email} ({status})'
"""

if 'class PasswordResetCode' not in content:
    with open('backend/accounts/models.py', 'w', encoding='utf-8') as f:
        f.write(content.rstrip() + '\n' + model_code)
    print('PasswordResetCode model added successfully.')
else:
    print('PasswordResetCode model already exists.')

