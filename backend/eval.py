"""Measure how often InTell routes guest messages to the right department.

Usage:
  python eval.py            # rules mode (no API key needed)
  python eval.py --ai       # use Claude (needs ANTHROPIC_API_KEY)
"""

import argparse
import json
import os
import sys
from collections import Counter

from app.router import route

parser = argparse.ArgumentParser()
parser.add_argument("--ai", action="store_true", help="use the AI classifier")
parser.add_argument("--file", default=os.path.join("data", "sample_messages.json"))
args = parser.parse_args()

if args.ai and not os.getenv("ANTHROPIC_API_KEY"):
    sys.exit("Set ANTHROPIC_API_KEY to run with --ai")

samples = json.load(open(args.file, encoding="utf-8"))
correct, misses, by_dept, human = 0, [], Counter(), 0
emerg_total = emerg_caught = 0

for s in samples:
    d = route(s["message"], use_ai=args.ai)
    ok = d.department == s["department"]
    by_dept[(s["department"], ok)] += 1
    correct += ok
    human += d.needs_human
    if s.get("urgency") == "emergency":
        emerg_total += 1
        emerg_caught += d.urgency == "emergency"
    if not ok:
        misses.append((s["message"], s["department"], d.department, d.confidence))

n = len(samples)
print(f"\nInTell routing eval ({'AI' if args.ai else 'rules'} mode)")
print("=" * 44)
print(f"Overall accuracy:    {correct}/{n} = {correct / n:.0%}")
print(f"Emergencies caught:  {emerg_caught}/{emerg_total}")
print(f"Sent for human check:{human:>3}")
print("\nBy department:")
for dept in sorted({s['department'] for s in samples}):
    ok, bad = by_dept[(dept, True)], by_dept[(dept, False)]
    print(f"  {dept:<14} {ok}/{ok + bad}")
if misses:
    print("\nMisroutes:")
    for msg, want, got, conf in misses:
        print(f"  - \"{msg}\"  expected {want}, got {got} ({conf})")
