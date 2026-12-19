#!/usr/bin/env python3
"""VirtualCompany — real AI run with CrewAI on a local Ollama model.

Every agent in roles/ becomes a CrewAI agent (its role file is the backstory)
and works on the open tasks from tasks/tasks.json, CEO first.

Setup (once):
  1. Install Ollama: https://ollama.com  then:  ollama pull deepseek-r1:1.5b
  2. pip install -r requirements.txt
Run:
  python company_run.py            # full crew run
  python company_run.py tree       # org tree only (no AI needed)
Env:
  VC_MODEL     Ollama model name   (default deepseek-r1:1.5b)
  VC_MAX_TASKS how many tasks to run (default 5)
"""
from __future__ import annotations

import json
import os
import sys

from company.roster import BASE_DIR, load_agents, load_tasks

MODEL = os.environ.get("VC_MODEL", "deepseek-r1:1.5b")
MAX_TASKS = int(os.environ.get("VC_MAX_TASKS", "5"))
LEVEL_RANK = {"ceo": 0, "manager": 1, "staff": 2}


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "tree":
        from company.main import company_tree
        print(json.dumps(company_tree(), indent=2, ensure_ascii=False))
        return 0

    try:
        from crewai import Agent, Crew, Process, Task
    except ImportError:
        print("CrewAI is not installed. Run:  pip install -r requirements.txt")
        print("No AI needed? Try:  python company_sim.py run")
        return 1

    # CrewAI talks to Ollama through its OpenAI-compatible endpoint.
    os.environ.setdefault("OPENAI_API_KEY", "ollama")  # placeholder, not a real key
    os.environ.setdefault("OPENAI_BASE_URL", "http://localhost:11434/v1")
    llm = f"ollama/{MODEL}"

    roster = load_agents()
    agents = {}
    for a in roster:
        backstory = (BASE_DIR / a["role_file"]).read_text(encoding="utf-8")
        agents[a["id"]] = Agent(
            role=a["title"],
            goal=f"Deliver {a['dept']} results for VirtualCompany and report to {a['reports_to']}.",
            backstory=backstory,
            llm=llm,
            verbose=False,
            allow_delegation=a["level"] != "staff",
        )
    print(f"Loaded {len(agents)} agents on model {MODEL}.")

    level = {a["id"]: LEVEL_RANK[a["level"]] for a in roster}
    open_tasks = [t for t in load_tasks() if t.get("status") != "done" and t["assigned_to"] in agents]
    open_tasks.sort(key=lambda t: (level[t["assigned_to"]], t["id"]))
    tasks = [
        Task(
            description=f"{t['assigned_to']}: {t['description']}",
            agent=agents[t["assigned_to"]],
            expected_output="Meets: " + "; ".join(t.get("acceptance_criteria") or ["a short, concrete result"]),
        )
        for t in open_tasks[:MAX_TASKS]
    ]
    print(f"Prepared {len(tasks)} tasks.")
    crew = Crew(agents=list(agents.values()), tasks=tasks, process=Process.sequential, verbose=False)
    print("\n=== Crew run starting (make sure `ollama serve` is running) ===\n")
    try:
        result = crew.kickoff()
    except Exception as exc:  # most common: Ollama not running / model not pulled
        print(f"Crew run failed: {exc}")
        print(f"Check:  ollama serve   and   ollama pull {MODEL}")
        return 1
    print("\n=== Crew run finished ===\n")
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
