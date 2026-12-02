# Task 8: Multi-Agent Supervisor Team & Human-in-the-Loop Approval in VS Code

## 1. Project Overview & Business Domain
- **Objective:** Upgrade the Day 7 four-node approval graph into a multi-agent **LangGraph** (`StateGraph`) supervisor team with dedicated `sales` (Front Desk & Support) and `marketing` (Clinic Promotions) workers, `owner_approval` (`interrupt()`) gating, `operations` record logging (`data/appointments.csv`), `InMemorySaver` checkpointing, and file + console logging (`team.log`).
- **Selected Domain:** **BrightSmile Dental Clinic** (Main Road, Rajahmundry) — answering patient FAQs via persistent ChromaDB (`data/chroma`, `brightsmile_faq`), checking clinic hours and treatment fees, collecting complete appointment details for owner approval (`yes` / `no`), drafting owner-requested promotional posts (`Owner:...`), and recording confirmed appointments.
- **Execution Environment:** Visual Studio Code (`Python 3`, `.venv` virtual environment, local terminal CLI).

---

## 2. Graph Architecture & Team Flow
```text
                    ┌───────────┐
                    │ __start__ │
                    └─────┬─────┘
                          ▼
                    ┌───────────┐
         ┌─────────►│supervisor │◄─────────┐
         │          └─────┬─────┘          │
         │   ┌────────────┼────────────┐   │
         │   ▼ (sales)  ▼ (marketing)  ▼ (operations)
         │ ┌───────┐  ┌─────────┐  ┌──────────────┐
         │ │ sales │  │marketing│  │owner_approval│
         │ └───┬───┘  └────┬────┘  └──────┬───────┘
         │     │           │         ┌────┴────┐
         │     │           │   (yes) ▼         ▼ (no)
         │     │           │     ┌──────────┐┌───────┐
         │     │           │     │operations││decline│
         │     │           │     └────┬─────┘└───┬───┘
         │     │           │          │          │
         └─────┴───────────┴──────────┴──────────┘
                           │
                           ▼ (FINISH)
                       ┌───────┐
                       │__end__│
                       └───────┘
```

---

## 3. Tech Stack & Configuration
| Component | Library / Service | Details |
| :--- | :--- | :--- |
| **Graph Orchestration** | `langgraph` (`StateGraph`, `START`, `END`) | Supervisor-routed cyclic team graph with `InMemorySaver` and `Command(resume=...)` |
| **Specialist Agent & Tools** | `langchain.agents` (`create_agent`), `langchain.tools` (`@tool`) | `sales_agent` equipped with `get_price`, `is_open`, and `search_faq` |
| **Structured Outputs** | `pydantic` (`BaseModel`, `Field`) + `llm.with_structured_output(..., method="json_schema")` | Enforces `Appointment`, `AppointmentCheck`, and supervisor `Decision` schemas |
| **Vector Store & Persistence** | `chromadb` (`PersistentClient`), Python `csv` | Persistent `brightsmile_faq` collection in `data/chroma` and approved bookings in `data/appointments.csv` |
| **LLM & Observability** | `langchain-groq` (`openai/gpt-oss-20b`), `python-dotenv`, `logging` | Loads `GROQ_API_KEY` from `.env` and writes step/routing logs to `team.log` |

---

## 4. State Schema, Role Cards & Supervisor Routing

### A. Role Cards (BrightSmile Dental Clinic)
- **`sales` (Front Desk & Support):**
  - *Job:* Answer clinic FAQs, check timings/prices, and gather complete appointment details from patients.
  - *Tools:* `get_price`, `is_open`, `search_faq`.
  - *Reads / Writes:* Reads `message`, `done`; writes `reply`, `done`, and `appointment` (when `name`, `treatment`, `sessions`, and `date` are complete).
  - *Approval & Never:* No owner approval for Q&A; complete appointments route through `supervisor` to `owner_approval`. Never guesses facts, gives medical prescriptions, or writes CSV directly.
- **`marketing` (Clinic Promotions):**
  - *Job:* Draft short, warm promotional posts when requested by the clinic owner (`Owner:...`).
  - *Tools:* `llm.invoke`.
  - *Reads / Writes:* Reads `message`, `done`; writes `post`, `reply`, `done`.
  - *Approval & Never:* Returns a draft for owner review without touching appointments or CSV. Never invents prices, discounts, or offers.
- **`operations` (Clinic Admin & Records):**
  - *Job:* Persist approved appointments to `data/appointments.csv` and generate the booking invoice/confirmation.
  - *Tools:* `save_appointment` (after `owner_approval` sets `approved = True`).
  - *Reads / Writes:* Reads `appointment`, `approved`, `done`; writes `invoice`, `reply`, `done` (and appends one CSV row).
  - *Approval & Never:* Always runs after `owner_approval` (`yes` / `y`). Never records unapproved or incomplete bookings.

### B. `TeamState` Contract (Who Writes, Who Reads)
- `message` (`str`): Written by `app.py` on invoke; read by `supervisor`, `sales`, `marketing`.
- `reply` (`str`): Written by `sales`, `marketing`, `operations`, `decline`; read by `app.py`.
- `appointment` (`dict`): Written by `sales` when an appointment is complete; read by `supervisor`, `owner_approval`, `operations`, `app.py`.
- `approved` (`bool`): Written by `owner_approval`; read by `supervisor`, `after_approval`.
- `invoice` (`str`): Written by `operations`; read by `operations` / state inspection.
- `post` (`str`): Written by `marketing`; read by `marketing` / state inspection.
- `done` (`list`): Written by `sales`, `marketing`, `operations`; read by `supervisor`.
- `next` (`str`): Written by `supervisor`; read by `route`.

### C. Nodes, Code Rules & Routing
| Node / Edge | Role & Behavior |
| :--- | :--- |
| `supervisor` | Applies deterministic guardrails (`"approved" in state` -> `FINISH`; `"marketing" in done` -> `FINISH`; `"sales" in done and not state.get("appointment")` -> `FINISH`) before calling `decider` (`Decision`). |
| `route` | Maps `state["next"]` to `"sales"`, `"marketing"`, `"owner_approval"` (for `"operations"`), or `END` (for `"FINISH"`). |
| `sales` | Runs `sales_agent`, appends `"sales"` to `done`, and runs `checker` (`method="json_schema"`) to populate `appointment` with `total = MENU[treatment] * sessions`. |
| `marketing` | Generates a short promotional post (< 40 words) and appends `"marketing"` to `done`. |
| `owner_approval` | Pauses with `interrupt(...)` for owner confirmation (`"yes"` / `"y"`) and sets `approved`. |
| `operations` / `decline` | `operations` saves to `data/appointments.csv` and builds the invoice on approval; `decline` returns a polite non-confirmation reply. |

---

## 5. Multi-Agent Sign-Off Tests & Debugging Notes

### Sign-Off Scenarios (`app.py`)
| Test Prompt | Owner Decision | Observed Flow & Result |
| :--- | :---: | :--- |
| `"Do you open on Sunday?"` | *(None)* | `supervisor -> sales -> supervisor -> FINISH`; answered Sunday closure without approval. |
| `"I'm Hansitha, 2 urgent teeth cleaning sessions for 24 Dec"` | `yes` | `supervisor -> sales -> supervisor -> owner_approval -> operations -> supervisor -> FINISH`; wrote 1 row (`Rs 2000`) to `data/appointments.csv` and returned invoice. |
| `"I'm Hansitha, 2 urgent teeth cleaning sessions for 24 Dec"` | `no` | `supervisor -> sales -> supervisor -> owner_approval -> decline -> supervisor -> FINISH`; returned decline reply and kept `data/appointments.csv` unchanged. |
| `"Owner: write a post about morning checkups"` | *(None)* | `supervisor -> marketing -> supervisor -> FINISH`; returned a short draft post for owner review. |

### Debugging & "Break It on Purpose" Observations
1. **Groq Structured Output & Field Alignment:** Using `method="json_schema"` on `AppointmentCheck` with a `try/except` fallback prevented `400 tool_use_failed` errors on non-booking queries, and aligning `check.appointment` (`a["sessions"]`) with `TeamState` ensured complete appointments reached `owner_approval`.
2. **Removing Supervisor Code Rules (`recursion_limit=6`):** Without the `if / elif` completion guards in `supervisor()`, the LLM decider re-routed to `sales` repeatedly (`supervisor -> sales` loop), hitting `429` rate-limit retries and raising `GraphRecursionError` once `recursion_limit=6` was reached, all captured in `team.log`. Restoring the code rules and setting `recursion_limit=15` resolved the loop.

---

## 6. Project Structure & How to Run
```text
Day 8/
├── tools.py            # ChatGroq, MENU, HOURS, FAQS, ChromaDB collection, @tool functions, CSV save
├── agents.py           # Appointment/AppointmentCheck schemas, sales, marketing, approval, operations, decline
├── team.py             # TeamState, Decision, supervisor with code rules, conditional routing, checkpointer
├── app.py              # CLI runner with per-thread IDs, interrupt resume, and team.log logging
└── README.md           # Task 8 documentation
```

### Run in VS Code
1. Activate `.venv` and ensure `GROQ_API_KEY` is set in `.env` (with `.env`, `.venv/`, `data/`, and `team.log` listed in `.gitignore`).
2. Run `python app.py` in the terminal and test patient questions, bookings (`yes` / `no`), and `Owner:` prompts.
3. Review `team.log` for routing steps and reasons, then upload the Day 8 files to GitHub while keeping `.env` and `team.log` out of the repository.
