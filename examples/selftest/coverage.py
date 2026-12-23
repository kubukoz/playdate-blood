#!/usr/bin/env python3
"""Says which of the bindings the tests here don't call: coverage.py [-v]"""
import glob
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
CALL = re.compile(r"\bplaydate\.([A-Z]\w+)\.(\w+)\(")

def read(pattern): return "".join(open(f, encoding="utf-8").read() for f in sorted(glob.glob(os.path.join(ROOT, pattern))))

services, service = {}, None
for line in read("playdate/src/api.blood").splitlines():
    if m := re.match(r"pub extern service (\w+)", line): service = services.setdefault(m[1], [])
    elif m := re.match(r"    fn (\w+)\(", line): service.append(m[1])
del services["Net"]  # Only the library calls it.
called = {}
for name in ("selftest", "network"): called[name] = set(CALL.findall(read(f"examples/{name}/src/*.blood")))
both = set().union(*called.values())
total = sum(map(len, services.values()))
known = {(s, f) for s, fs in services.items() for f in fs}
print(f"the self test calls {len(called['selftest'] & known)} of {total} bindings; with the network test, {len(both & known)}")
if "-v" in sys.argv:
    for s, fs in services.items():
        if missing := [f for f in fs if (s, f) not in both]: print(f"  {s}: {', '.join(missing)}")
