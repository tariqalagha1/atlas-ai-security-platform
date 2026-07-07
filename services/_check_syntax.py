import sys, os
sys.path.insert(0, '.')

# Verify all security files can at least be compiled
for f in ['security/__init__.py', 'security/schemas.py', 'security/engine.py', 'security/routes.py', 'security/main.py']:
    path = os.path.join(os.path.dirname(__file__), f)
    with open(path) as fh:
        compile(fh.read(), path, 'exec')
    print(f'OK: {f}')

print('\nAll Python files syntax OK')
