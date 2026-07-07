#!/usr/bin/env python
"""Verify all Python service/stub files are syntactically valid."""
import ast
import sys
import os

workspace = os.path.join(os.path.dirname(os.path.abspath(__file__)))
ok = 0
fail = 0
for root, dirs, files in os.walk(workspace):
    for f in files:
        if f == "main.py":
            fp = os.path.join(root, f)
            rel = os.path.relpath(fp, workspace)
            try:
                with open(fp, "r") as fh:
                    ast.parse(fh.read())
                print(f"  OK  {rel}")
                ok += 1
            except SyntaxError as e:
                print(f"  FAIL {rel}: {e}")
                fail += 1

print(f"\n{ok} passed, {fail} failed")
sys.exit(fail)
