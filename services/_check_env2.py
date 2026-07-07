import sys
from pathlib import Path
print(f"Python: {sys.executable}")
print(f"Version: {sys.version}")

_services_dir = Path(__file__).resolve().parent
print(f"Services dir: {_services_dir}")

# Check venv
venv = _services_dir / ".venv" / "Scripts" / "python.exe"
print(f"Venv python: {venv}  (exists: {venv.exists()})")
