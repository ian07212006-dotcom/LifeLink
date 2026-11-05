path = 'backend/accounts/management/commands/init_admin.py'
with open(path, 'r', encoding='utf-8') as f:
    code = f.read()

# Replace line 70-71 calling _seed_reference_records
if 'self._seed_reference_records()' in code:
    code = code.replace(
        '        # Seed sample records if not present to match the Figma reference screens\n        self._seed_reference_records()',
        '        # No fake demo records seeded automatically'
    )
    # Also clear the body of _seed_reference_records or make it pass
    idx = code.find('def _seed_reference_records(self):')
    if idx != -1:
        code = code[:idx] + 'def _seed_reference_records(self):\n        pass\n'

with open(path, 'w', encoding='utf-8') as f:
    f.write(code)

print("init_admin.py updated so it won't re-seed fake accounts.")

