import logging
import os
from typing import Literal, Optional
from pydantic import BaseModel, Field
from langchain.agents import create_agent
from langgraph.types import interrupt
from tools import llm, MENU, get_price, is_open, search_faq, save_appointment, send_email

log = logging.getLogger("team")


class Appointment(BaseModel):
    name: str = Field(description="Patient's first name")
    treatment: Literal[
        "dental checkup", "teeth cleaning", "root canal", "tooth extraction"
    ] = Field(description="Menu item")
    sessions: int = Field(description="How many sessions", ge=1)
    date: str = Field(description="Appointment date as the patient said it")
    urgent: bool = Field(description="True if the patient asked for urgent care")


class AppointmentCheck(BaseModel):
    complete: bool = Field(
        description="True only if name, treatment, sessions and date are ALL given"
    )
    appointment: Optional[Appointment] = Field(
        default=None, description="Fill only when complete is true"
    )


SALES_PROMPT = """You are Front Desk & Support for BrightSmile Dental Clinic.
Use get_price, is_open and search_faq; never guess. If the patient wants an appointment,
make sure you have name, treatment, sessions, date and urgent; ask for anything missing.
When an appointment is complete, tell them the total and that the doctor/owner will confirm it. Under 60 words."""

sales_agent = create_agent(
    model=llm, tools=[get_price, is_open, search_faq], system_prompt=SALES_PROMPT
)
checker = llm.with_structured_output(AppointmentCheck, method="json_schema")


def sales(state: dict) -> dict:
    result = sales_agent.invoke({"messages": [{"role": "user", "content": state["message"]}]})
    update = {
        "reply": result["messages"][-1].content,
        "done": state.get("done", []) + ["sales"],
    }
    try:
        check = checker.invoke(state["message"])
        if check and check.complete and check.appointment:
            a = check.appointment.model_dump()
            a["total"] = MENU[a["treatment"]] * a["sessions"]
            update["appointment"] = a
    except Exception as e:
        log.warning("sales checker fallback: %s", e)
    log.info("sales: appointment=%s", update.get("appointment"))
    return update


def marketing(state: dict) -> dict:
    post = llm.invoke(
        [
            (
                "system",
                "You write short, warm promotional posts for BrightSmile Dental Clinic. "
                "Under 40 words. Never invent prices, discounts or offers the owner didn't give.",
            ),
            ("human", state["message"]),
        ]
    ).content
    log.info("marketing: draft post written")
    return {
        "post": post,
        "reply": "Draft post for you to review:\n" + post,
        "done": state.get("done", []) + ["marketing"],
    }


def owner_approval(state: dict) -> dict:
    decision = interrupt(
        {"question": "Approve this appointment?", "appointment": state["appointment"]}
    )
    approved = str(decision).strip().lower() in ("yes", "y")
    log.info("owner_approval: approved=%s", approved)
    return {"approved": approved}


def operations(state: dict) -> dict:
    a = state["appointment"]
    save_appointment(a)
    invoice = (
        f"INVOICE · BrightSmile Dental Clinic\n"
        f"{a['name']} · {a['sessions']} x {a['treatment']}"
        f"{' (urgent)' if a['urgent'] else ''} · date {a['date']}\n"
        f"Total: Rs {a['total']}"
    )
    send_email(
        os.environ["OWNER_EMAIL"],
        f"Invoice: {a['name']} · Rs {a['total']}",
        invoice,
    )
    log.info("operations: saved and invoiced Rs %s", a["total"])
    return {
        "invoice": invoice,
        "reply": f"Confirmed, {a['name']}!\n{invoice}",
        "done": state.get("done", []) + ["operations"],
    }


def decline(state: dict) -> dict:
    log.info("decline: owner said no")
    return {
        "reply": "Sorry, we can't confirm this slot right now. The clinic will contact you shortly."
    }