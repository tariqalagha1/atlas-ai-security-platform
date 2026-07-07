# ── YAML syntax check for CI/CD workflows ──
import yaml
import sys
from pathlib import Path

workspace = Path(r"C:\Users\admin\workspaces\atlas-platform")
workflows = list((workspace / ".github" / "workflows").glob("*.yml"))

ok = 0
fail = 0
for f in sorted(workflows):
    try:
        with open(f) as fh:
            yaml.safe_load(fh)
        print(f"  OK  .github/workflows/{f.name}")
        ok += 1
    except yaml.YAMLError as e:
        print(f"  FAIL .github/workflows/{f.name}: {e}")
        fail += 1

print(f"\n{ok} passed, {fail} failed")
sys.exit(fail)
