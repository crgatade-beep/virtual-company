"""Shared loaders for the VirtualCompany demo.

Everything is read from the repo's own files, so the web page, the CLI
simulation and the CrewAI runner all show the same company:
  roles/**/*.md      -> agents (id, codename, title, reports_to, ...)
  tasks/tasks.json   -> task list
  logs/work_log.xml  -> starting work feed
"""
from __future__ import annotations

import json
import random
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
ROLES_DIR = BASE_DIR / "roles"
TASKS_FILE = BASE_DIR / "tasks" / "tasks.json"
WORK_LOG_FILE = BASE_DIR / "logs" / "work_log.xml"

DEPT_BY_FOLDER = {"ceo": "Executive", "sales": "Sales", "ops": "Operations", "tech": "Technology"}
DEPT_BY_MANAGER = {"MGR-SALES": "Sales", "MGR-OPS": "Operations", "MGR-TECH": "Technology"}
LEVEL_ORDER = {"ceo": 0, "manager": 1, "staff": 2}

_HEADER = re.compile(r"^#\s*([A-Z0-9-]+)\s*[—-]+\s*(.+?)\s*$")


def _field(text: str, name: str) -> str:
    m = re.search(rf"^{name}:\s*(.+)$", text, re.MULTILINE)
    return m.group(1).strip() if m else ""


def load_agents() -> List[Dict]:
    """Return every agent described in roles/, CEO first, then managers, then staff."""
    agents: List[Dict] = []
    for path in sorted(ROLES_DIR.glob("*/*.md")):
        text = path.read_text(encoding="utf-8")
        first = text.splitlines()[0] if text else ""
        m = _HEADER.match(first)
        if not m:
            continue
        agent_id, rest = m.group(1), m.group(2).strip()
        codename = rest.strip('"') if rest.startswith('"') else ""
        title = _field(text, "Role") or rest
        if agent_id.startswith("CEO"):
            level, title = "ceo", rest
        elif agent_id.startswith("MGR"):
            level, title = "manager", rest
        else:
            level = "staff"
        reports_to = re.sub(r"\s*\(.*\)$", "", _field(text, "Reports to")) or "Owner"
        dept = DEPT_BY_MANAGER.get(agent_id) or DEPT_BY_FOLDER.get(path.parent.name) \
            or DEPT_BY_MANAGER.get(reports_to, "Executive")
        agents.append({
            "id": agent_id,
            "codename": codename,
            "title": title,
            "reports_to": reports_to,
            "dept": dept,
            "level": level,
            "specialization": _field(text, "Specialization"),
            "role_file": str(path.relative_to(BASE_DIR)).replace("\\", "/"),
        })
    agents.sort(key=lambda a: (LEVEL_ORDER[a["level"]], a["dept"], a["id"]))
    return agents


def load_skills() -> Dict[str, List[str]]:
    """Skill file names per department folder, e.g. {"Sales": ["cold_outreach", ...]}."""
    names = {"sales": "Sales", "ops": "Operations", "tech": "Technology", "executive": "Executive"}
    out: Dict[str, List[str]] = {}
    for path in sorted((BASE_DIR / "skills").glob("*/*.md")):
        out.setdefault(names.get(path.parent.name, path.parent.name), []).append(path.stem)
    return out


def load_tasks() -> List[Dict]:
    if not TASKS_FILE.exists():
        return []
    try:
        return json.loads(TASKS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def save_tasks(tasks: List[Dict]) -> None:
    TASKS_FILE.parent.mkdir(parents=True, exist_ok=True)
    TASKS_FILE.write_text(json.dumps(tasks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_work_log() -> List[Dict]:
    if not WORK_LOG_FILE.exists():
        return []
    try:
        root = ET.parse(WORK_LOG_FILE).getroot()
    except ET.ParseError:
        return []
    return [
        {
            "timestamp": (e.findtext("timestamp") or "").strip(),
            "agent": (e.findtext("agent") or "").strip(),
            "event": (e.findtext("event") or "").strip(),
        }
        for e in root.iter("entry")
    ]


# ---------------------------------------------------------------- simulation
# Same rules as the web page: pending -> in_progress -> review -> done.
# A task starts only when its dependencies are done; the assignee's manager
# reviews it (CEO tasks are signed off by the Owner).

PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}
NEXT_STATUS = {"pending": "in_progress", "in_progress": "review", "review": "done"}


def _ready(task: Dict, by_id: Dict[str, Dict]) -> bool:
    return all(by_id.get(d, {}).get("status") == "done" for d in task.get("dependencies", []))


def simulate(tasks: List[Dict], agents: List[Dict], steps: int = 0, seed: int = 7):
    """Yield (task, old_status, new_status, actor, message) until all tasks are done
    or `steps` moves have happened (0 = no limit). Works on the given list in place."""
    rng = random.Random(seed)
    boss = {a["id"]: a["reports_to"] for a in agents}
    by_id = {t["id"]: t for t in tasks}
    moved = 0
    while steps == 0 or moved < steps:
        movable = [t for t in tasks if t.get("status") in NEXT_STATUS and _ready(t, by_id)]
        if not movable:
            return
        movable.sort(key=lambda t: (PRIORITY_RANK.get(t.get("priority"), 3), t["id"]))
        task = movable[0] if rng.random() < 0.6 else rng.choice(movable)
        old = task["status"]
        new = NEXT_STATUS[old]
        task["status"] = new
        owner = task["assigned_to"]
        criteria = task.get("acceptance_criteria") or ["work completed"]
        if new == "in_progress":
            actor, msg = owner, f"started {task['id']}: {task['description']}"
        elif new == "review":
            actor = owner
            msg = f"submitted {task['id']} for review ({rng.choice(criteria)})"
        else:
            actor = boss.get(owner, "Owner")
            msg = f"approved {task['id']} from {owner}: {task['description']}"
        moved += 1
        yield task, old, new, actor, msg
