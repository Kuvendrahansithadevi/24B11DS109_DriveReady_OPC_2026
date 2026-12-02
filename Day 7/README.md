# Task 7: Human-in-the-Loop Approval Graph & Local VS Code Setup in LangGraph

## 1. Project Overview & Business Domain
- **Objective:** Transition from a stateless Google Colab prototype to a local **Visual Studio Code** project (`my-ai-workforce`) featuring a four-node **LangGraph** (`StateGraph`) workflow with `InMemorySaver` checkpointing, Pydantic structured extraction, and a human-in-the-loop (`interrupt()`) owner approval gate before persisting records.
- **Selected Domain:** **BrightSmile Dental Clinic** (Main Road, Rajahmundry) — extracting structured appointment details from patient messages, pausing execution for Doctor/Owner confirmation (`yes` / `no`), and logging approved bookings to `data/appointments.csv`.
- **Execution Environment:** Visual Studio Code (`Python 3`, `.venv` virtual environment, local terminal CLI).

---

## 2. Graph Architecture & Approval Flow
```text
                    ┌───────────┐
                    │ __start__ │
                    └─────┬─────┘
                          ▼
                    ┌───────────┐
                    │   sales   │  (ChatGroq + with_structured_output(Appointment))
                    └─────┬─────┘
                          ▼
                    ┌────────────────┐
                    │ owner_approval │  (interrupt() — pauses for Doctor/Owner input)
                    └───────┬────────┘
                ┌───────────┴───────────┐
                ▼ (approved == True)    ▼ (approved == False)
        ┌───────────────┐       ┌───────────────┐
        │  operations   │       │    decline    │
        │ (save CSV &   │       │ (polite       │
        │  confirm)     │       │  rejection)   │
        └───────┬───────┘       └───────┬───────┘
                └───────────┬───────────┘
                            ▼
                    ┌───────────┐
                    │  __end__  │
                    └───────────┘
```

---

## 3. Tech Stack & Configuration
| Component | Library / Service | Details |
| :--- | :--- | :--- |
| **Graph Orchestration** | `langgraph` (`StateGraph`, `START`, `END`) | 4-node typed state workflow with conditional branching and `Command(resume=...)` |
| **Persistence & Checkpointing** | `langgraph.checkpoint.memory` (`InMemorySaver`) | Per-appointment `thread_id` persistence required to pause at `interrupt()` and resume |
| **Structured Extraction** | `pydantic` (`BaseModel`, `Field`) + `llm.with_structured_output(Appointment)` | Enforces `Literal` treatment menu, `sessions >= 1`, and `urgent` boolean flag |
| **LLM & Environment** | `langchain-groq` (`openai/gpt-oss-20b`), `python-dotenv` | Reads `GROQ_API_KEY` securely from local `.env` (excluded from Git via `.gitignore`) |
| **Storage & CLI Runner** | Python `csv` (`data/appointments.csv`), `uuid` | Appends approved bookings locally and isolates each customer session by `thread_id` |

---

## 4. State Schema, Role Split & Approval Nodes

### A. Role Split (Front Desk vs. Operations)
- **`sales` (Front Desk / Intake):** Interacts with incoming patient messages to extract a validated `Appointment` hand-off payload and compute the total fee from `MENU`.
- **`operations` (Clinic Admin / Records):** Executes only after explicit Doctor/Owner approval (`yes` / `y`) to persist the confirmed appointment to `data/appointments.csv` and return the booking confirmation.

### B. Graph State (`ClinicState`) & Hand-off Model (`Appointment`)
- **`ClinicState` (`TypedDict`):** Tracks `message: str`, `appointment: dict`, `approved: bool`, and `reply: str`.
- **`Appointment` (`BaseModel`):** Validates the structured hand-off between `sales` and downstream nodes:
  - `name` (`str`): Patient's first name.
  - `treatment` (`Literal["dental checkup", "teeth cleaning", "root canal", "tooth extraction"]`): Allowed BrightSmile clinic service.
  - `sessions` (`int`, `ge=1`): Number of sessions requested.
  - `date` (`str`): Preferred appointment date as stated by the patient.
  - `urgent` (`bool`): `True` if the patient indicates urgent care or pain.

### C. Nodes & Conditional Routing
| Node / Edge | Role & Behavior |
| :--- | :--- |
| `sales` | Runs `extractor.invoke(state["message"])` and calculates `total = MENU[appt.treatment] * appt.sessions`. |
| `owner_approval` | Pauses execution with `interrupt({"question": "Approve this appointment?", "appointment": state["appointment"]})` and sets `approved` to `True` only for `"yes"` or `"y"`. |
| `after_approval` | Conditional edge function returning `"operations"` when `state["approved"]` is `True`, otherwise `"decline"`. |
| `operations` | Calls `save_appointment(a)` to append the row to `data/appointments.csv` and returns the confirmation reply. |
| `decline` | Leaves `data/appointments.csv` untouched and returns a polite message stating the clinic front desk will follow up shortly. |

---

## 5. Approval Flow & Validation Tests

### Owner Approval & Rejection Paths (`app.py` CLI)
| Input Message | Owner Decision | Graph Path & Observed Outcome |
| :--- | :---: | :--- |
| `"I'm Hansitha, 2 urgent teeth cleaning sessions for 24 Dec"` | `yes` | `sales -> owner_approval -> operations`; appended 1 row (`Rs 2000`) to `data/appointments.csv` and confirmed the booking. |
| `"I'm Ravi, 1 root canal for 26 Dec"` | `no` | `sales -> owner_approval -> decline`; returned polite rejection message and left `data/appointments.csv` unchanged. |
| `"3 eye checkups for Friday"` | *(Not reached)* | Blocked at `sales` by Pydantic `Literal` validation before interrupting the owner; caught cleanly by the CLI exception handler. |

### Project File Layout (`Day 7/`)
| File | Responsibility |
| :--- | :--- |
| `tools.py` | Loads `.env` (`GROQ_API_KEY`), initializes `ChatGroq`, defines BrightSmile `MENU` fees, and implements `save_appointment()`. |
| `graph.py` | Defines `Appointment`, `ClinicState`, all 4 nodes (`sales`, `owner_approval`, `operations`, `decline`), conditional edges, and `InMemorySaver`. |
| `app.py` | Interactive terminal loop creating a unique `uuid4()` `thread_id` per request and resuming interrupted threads with `Command(resume=answer)`. |
| `requirements.txt` & `.gitignore` | Pins project dependencies (`langgraph`, `langchain-groq`, `python-dotenv`, `pydantic`) and excludes `.env`, `.venv/`, `__pycache__/`, and `data/`. |

---

## 6. "Your 50%" Hands-On Work & Observations
1. **Local VS Code Setup & Secret Hygiene:** Initialized the local project directory with `.venv`, `requirements.txt`, `.env`, and `.gitignore`, and verified on GitHub that `.env` and `.venv/` are excluded from the repository.
2. **Role Split & Pydantic Hand-off:** Separated front-desk extraction (`sales`) from record persistence (`operations`) using the `Appointment` Pydantic schema so unvalidated or unapproved requests never modify `data/appointments.csv`.
3. **Break It on Purpose (`save_appointment` above `interrupt()`):**
   - **What happened:** Moving `save_appointment(state["appointment"])` above `interrupt()` inside `owner_approval` and approving once (`yes`) wrote **2 duplicate rows** to `data/appointments.csv` for a single appointment.
   - **Why it happened:** Invoking `Command(resume="yes")` causes LangGraph to **replay the interrupted node from the beginning** to supply the `interrupt()` return value—executing `save_appointment()` once before pausing and a second time upon resume (followed by `operations`).
   - **Fix:** Moved `save_appointment()` back into `operations` after approval so side effects execute strictly once after confirmation.

---

## 7. How to Run
1. Open the `Day 7` folder in **Visual Studio Code**, create a virtual environment (`python -m venv .venv`), and activate it (`.venv\Scripts\activate` on Windows).
2. Add your `GROQ_API_KEY` inside `.env` and install dependencies via `pip install -r requirements.txt`.
3. Run `python app.py` in the terminal and test both `yes` and `no` approval decisions as well as out-of-menu inputs.
