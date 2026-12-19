# Virtual Company

A simulated company: CEO + 3 managers + 7 staff, 25 skill guides, and a task board.
The pixel office page shows them working through the tasks; the same simulation
runs in the terminal, and an optional AI mode runs the agents on a local Ollama model.

## Live demo

https://crgatade-beep.github.io/virtual-company

Press **Start day**: agents sit at their desks, type, use tools (their skills), send tasks
for review, and managers approve them. Idle agents walk to the lounge for a break.

- **Bubbles** over heads show live status: Typing, Using tool, Waiting review, Needs approval.
  Click an orange **Needs approval** bubble to approve it yourself.
- **+ Agent** hires a new team member in the browser (with an onboarding task).
- **Layout** switches between the office and the org chart.
- **Settings**: speed, bubbles, idle walking, and "I approve CEO tasks myself".
- Click any agent to chat in the terminal (`help`, `status`, `tasks`, `team`, `report`, `role`).

## Live shop map

`shop.html` is a 2D map of a real shop with an anonymous pixel person for every
person the CCTV cameras see, plus people per zone and minutes staffed today.
On GitHub Pages it plays a demo; live dots come only from `shop/tracker.py` on the
shop PC. Setup: [shop/README.md](shop/README.md).

## What's in the repo

| Path | What it is |
|------|------------|
| `index.html` | The web app (GitHub Pages). Built from `web/template.html`. |
| `web/template.html` | Page source. Edit this, not `index.html`. |
| `shop.html`, `shop/` | Live shop map page, CCTV tracker, example map |
| `build_pixel.py` | Puts roles, tasks and logs into the page: `python build_pixel.py` |
| `company/roster.py` | Shared loaders + simulation rules used by everything below |
| `company_sim.py` | Terminal simulation, no AI needed |
| `company_run.py` | Real AI run with CrewAI + local Ollama |
| `company/main.py` | Small CLI to list/add/approve tasks |
| `roles/` | One file per agent (id, codename, role, reports to) |
| `skills/` | 25 skill guides (sales, ops, tech, executive) |
| `tasks/tasks.json` | Task list with priority, due date, dependencies |
| `logs/`, `budgets/`, `company/*.md` | Sample logs, scorecards, policies, risk register |

## Run locally

Needs Python 3.9+. Run everything from the repo folder.

```bash
# web app: just open index.html in a browser

# terminal simulation (no install needed)
python company_sim.py org          # org chart
python company_sim.py tasks        # task board
python company_sim.py run          # simulate a full day
python company_sim.py run --steps 5

# task CLI (changes tasks/tasks.json)
python -m company.main tasks list
python -m company.main tasks add S-03 "Qualify 10 inbound leads"
python -m company.main tasks approve T013

# after changing roles/ or tasks/, rebuild the page
python build_pixel.py
```

### Optional: real AI agents (local, free)

```bash
# 1. install Ollama from https://ollama.com, then
ollama pull deepseek-r1:1.5b
# 2. install CrewAI
pip install -r requirements.txt
# 3. run (Ollama must be running)
python company_run.py
```

Settings: `VC_MODEL` (Ollama model, default `deepseek-r1:1.5b`), `VC_MAX_TASKS` (default 5).
No API key is needed; nothing leaves your computer.
