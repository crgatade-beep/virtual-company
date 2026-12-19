#!/usr/bin/env python3
"""VirtualCompany local orchestrator.

Usage (from the repo root):
  python -m company.main tree
  python -m company.main agents
  python -m company.main tasks list
  python -m company.main tasks add <ASSIGNED_TO> <description>
  python -m company.main tasks approve <TASK_ID>
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Dict

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from company.roster import load_agents, load_tasks, save_tasks  # noqa: E402


def company_tree() -> Dict[str, Dict]:
    """Org tree keyed by department: {dept: {agent_id: {...}}}."""
    tree: Dict[str, Dict] = {}
    for a in load_agents():
        tree.setdefault(a["dept"], {})[a["id"]] = {
            "title": a["title"],
            "reports_to": a["reports_to"],
            "role_file": a["role_file"],
        }
    return tree


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(__doc__)
        return 0
    command = args[0].lower()
    if command == "tree":
        print(json.dumps(company_tree(), indent=2, ensure_ascii=False))
        return 0
    if command == "agents":
        print(json.dumps(load_agents(), indent=2, ensure_ascii=False))
        return 0
    if command != "tasks" or len(args) < 2:
        print(__doc__)
        return 1

    mode = args[1].lower()
    tasks = load_tasks()
    if mode == "list":
        for t in tasks:
            mark = " (approved)" if t.get("approved") else ""
            print(f"{t['id']}  {t.get('status', 'pending'):<11} {t['assigned_to']:<9} {t['description']}{mark}")
        return 0
    if mode == "add":
        if len(args) < 4:
            print("Usage: python -m company.main tasks add <ASSIGNED_TO> <description>")
            return 1
        assigned_to = args[2].upper()
        known = {a["id"] for a in load_agents()}
        if assigned_to not in known:
            print(f"unknown agent {assigned_to}; pick one of: {', '.join(sorted(known))}")
            return 1
        numbers = [int(t["id"][1:]) for t in tasks if t.get("id", "")[1:].isdigit()]
        task_id = f"T{(max(numbers) if numbers else 0) + 1:03d}"
        tasks.append({
            "id": task_id,
            "assigned_to": assigned_to,
            "description": " ".join(args[3:]),
            "status": "pending",
            "priority": "medium",
            "created_at": dt.date.today().isoformat(),
            "dependencies": [],
            "acceptance_criteria": [],
        })
        save_tasks(tasks)
        print(f"added {task_id} -> {assigned_to}")
        return 0
    if mode == "approve":
        if len(args) < 3:
            print("Usage: python -m company.main tasks approve <TASK_ID>")
            return 1
        task_id = args[2].upper()
        for t in tasks:
            if t["id"] == task_id:
                t["approved"] = True
                save_tasks(tasks)
                print(f"approved {task_id}")
                return 0
        print(f"task {task_id} not found")
        return 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
