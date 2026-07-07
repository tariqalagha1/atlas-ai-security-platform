import sys
print(f"Python: {sys.version}")
print(f"Executable: {sys.executable}")
try:
    import pydantic
    print(f"pydantic: OK ({pydantic.__version__})")
except Exception as e:
    print(f"pydantic: FAILED ({e})")
try:
    import fastapi
    print(f"fastapi: OK ({fastapi.__version__})")
except Exception as e:
    print(f"fastapi: FAILED ({e})")
try:
    import pytest
    print(f"pytest: OK ({pytest.__version__})")
except Exception as e:
    print(f"pytest: FAILED ({e})")
try:
    import httpx
    print(f"httpx: OK ({httpx.__version__})")
except Exception as e:
    print(f"httpx: FAILED ({e})")
