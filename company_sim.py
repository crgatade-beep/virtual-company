#!/usr/bin/env python3
"""VirtualCompany — lightweight simulated company runtime (no AI needed).

Usage:
  python company_sim.py org                # org chart
  python company_sim.py tree               # org as JSON
  python company_sim.py tasks              # task board from tasks/tasks.json
  python company_sim.py run [--steps N]    # simulate a work day, print the feed

The simulation works on a copy of the tasks; your files are not changed.
Same rules as the web page (index.html).
"""
from __future__ import annotations

import copy
import json
import sys

from company.roster import load_agents, load_tasks, simulate

STATUS_ORDER = ["pending", "in_progress", "review", "done"]


def print_org(agents) -> None:
    for ceo in (a for a in agents if a["level"] == "ceo"):
        print(f"{ceo['id']}  {ceo['title']}  (reports to {ceo['reports_to']})")
        for mgr in (a for a in agents if a["reports_to"] == ceo["id"]):
            print(f"  {mgr['id']}  {mgr['title']}")
            for emp in (a for a in agents if a["reports_to"] == mgr["id"]):
                name = f' "{emp["codename"]}"' if emp["codename"] else ""
                print(f"    {emp['id']}{name}  {emp['title']}")


def print_tasks(tasks) -> None:
    for status in STATUS_ORDER:
        group = [t for t in tasks if t.get("status", "pending") == status]
        print(f"\n{status.upper()} ({len(group)})")
        for t in group:
            print(f"  {t['id']}  {t['assigned_to']:<9} [{t.get('priority', '-')}] {t['description']}")


def run(agents, tasks, steps: int) -> None:
    work = copy.deepcopy(tasks)
    print(f"Day starts: {len(work)} tasks, {sum(t.get('status') == 'done' for t in work)} done")
    hour, minute = 9, 0
    for _task, _old, _new, actor, msg in simulate(work, agents, steps=steps):
        print(f"{hour:02d}:{minute:02d}  {actor:<9} {msg}")
        minute += 15
        if minute == 60:
            hour, minute = hour + 1, 0
    done = sum(t.get("status") == "done" for t in work)
    print(f"\nCEO-01 daily report: {done}/{len(work)} tasks done.")
    blocked = [t["id"] for t in work if t.get("status") != "done"]
    if blocked:
        print("Still open: " + ", ".join(blocked))


def main() -> int:
    args = sys.argv[1:]
    agents = load_agents()
    tasks = load_tasks()
    cmd = args[0] if args else "org"
    if cmd == "org":
        print_org(agents)
    elif cmd == "tree":
        print(json.dumps(agents, indent=2, ensure_ascii=False))
    elif cmd == "tasks":
        print_tasks(tasks)
    elif cmd in ("run", "workflow"):
        steps = 0
        if "--steps" in args:
            try:
                steps = int(args[args.index("--steps") + 1])
            except (IndexError, ValueError):
                print("Usage: python company_sim.py run [--steps N]")
                return 1
        run(agents, tasks, steps)
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
