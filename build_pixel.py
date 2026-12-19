#!/usr/bin/env python3
"""Build index.html (the GitHub Pages site) from web/template.html.

Reads roles/, tasks/tasks.json and logs/work_log.xml, puts them into the page
as JSON, and writes index.html. Run it after changing any of those files:

  python build_pixel.py
"""
from __future__ import annotations

import json

from company.roster import BASE_DIR, load_agents, load_skills, load_tasks, load_work_log

TEMPLATE = BASE_DIR / "web" / "template.html"
OUT = BASE_DIR / "index.html"
MARK = "/*__COMPANY_DATA__*/"


def main() -> int:
    data = {"agents": load_agents(), "tasks": load_tasks(), "work_log": load_work_log(),
            "skills": load_skills()}
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8")
    if MARK not in html:
        raise SystemExit(f"{TEMPLATE} has no {MARK} placeholder")
    OUT.write_text(html.replace(MARK, payload), encoding="utf-8")
    print(f"wrote {OUT.name}: {len(data['agents'])} agents, {len(data['tasks'])} tasks, "
          f"{len(data['work_log'])} log entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
