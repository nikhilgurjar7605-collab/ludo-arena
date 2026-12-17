"""
Validate content.py after you edit it:   python check_content.py

Checks line counts per investor cell, unknown placeholders and risky characters.
"""
import re
import sys

import content
import engine

TARGET = {"INTRO": 10, "ACCEPT": 10, "NEGOTIATE": 10, "REJECT": 10, "IMPROVED": 5, "WALKAWAY": 5}
problems = 0


def bad(msg):
    global problems
    problems += 1
    print("  ✗", msg)


def check_line(where, line, allowed):
    for ph in re.findall(r"\{(\w*)\}", line):
        if ph not in allowed:
            bad(f"{where}: unknown placeholder {{{ph}}} in: {line}")
    if re.search(r"[<>&]", line):
        bad(f"{where}: contains < > or & (breaks Telegram HTML): {line}")


print("Investor lines (target count per cell in brackets)")
for table, target in TARGET.items():
    data = getattr(content, table)
    for role in content.ROLES:
        lines = data.get(role, [])
        status = "ok" if len(lines) >= target else "FEW"
        print(f"  {table:9s} {role:7s} {len(lines):3d} [{target}] {status}")
        allowed = {"startup", "amount", "equity"} if table in ("INTRO", "IMPROVED") else {"startup", "amount", "equity"}
        for line in lines:
            check_line(f"{table}/{role}", line, allowed)
        if table in ("INTRO", "IMPROVED"):
            for line in lines:
                if "{amount}" not in line or "{equity}" not in line:
                    bad(f"{table}/{role}: should contain {{amount}} and {{equity}}: {line}")

print("Action results")
for (group, opt, outcome), lines in content.RESULTS.items():
    for line in lines:
        check_line(f"RESULTS/{group}/{opt}/{outcome}", line, {"startup"})
for group, g in content.GROUPS.items():
    for key, _, _ in g["options"]:
        if not any(k[:2] == (group, key) for k in content.RESULTS):
            bad(f"no RESULTS for {group}/{key}")
print(f"  {len(content.RESULTS)} result groups, {len(content.EVENTS)} events")

for ev in content.EVENTS:
    check_line("EVENTS", ev["text"], {"startup"})
for key, lines in content.CRASH_CAUSES.items():
    for line in lines:
        check_line(f"CRASH/{key}", line, {"startup"})
for line in content.IPO_LINES + content.ACQUIRED_LINES:
    check_line("ENDINGS", line, {"startup"})

print("\nAll good ✅" if not problems else f"\n{problems} problem(s) found.")
sys.exit(1 if problems else 0)
