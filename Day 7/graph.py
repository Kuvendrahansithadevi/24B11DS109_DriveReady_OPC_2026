from typing import Literal
from typing_extensions import TypedDict
from pydantic import BaseModel, Field
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import interrupt
from tools import llm, TREATMENTS, save_appointment

class Appointment(BaseModel):
    """Patient message nundi extract chesina appointment details."""
    patient_name: str = Field(description="Patient's first name")
    treatment: Literal["dental checkup", "teeth cleaning", "root canal", "tooth extraction"] = Field(
        description="Requested dental treatment"
    )
    date: str = Field(description="Appointment date as mentioned by patient")
    time_slot: str = Field(description="Preferred time slot (e.g., 10 AM, evening)")
    is_urgent: bool = Field(description="True if patient mentions severe pain, swelling, or emergency")

class ClinicState(TypedDict, total=False):
    message: str
    appointment: dict
    approved: bool
    reply: str

extractor = llm.with_structured_output(Appointment)

# Node 1: Receptionist (Extracts details)
def receptionist(state: ClinicState) -> dict:
    appt = extractor.invoke(state["message"])
    return {
        "appointment": {
            **appt.model_dump(),
            "fee": TREATMENTS[appt.treatment]
        }
    }

# Node 2: Doctor / Admin Approval (Pauses graph)
def doctor_approval(state: ClinicState) -> dict:
    decision = interrupt({
        "question": "Approve this dental appointment?",
        "appointment": state["appointment"]
    })
    return {"approved": str(decision).strip().lower() in ("yes", "y")}

# Node 3: Scheduler / Operations (Saves only after 'yes')
def scheduler(state: ClinicState) -> dict:
    a = state["appointment"]
    save_appointment(a)
    return {
        "reply": f"Appointment Confirmed, {a['patient_name']}! {a['treatment'].title()} on {a['date']} at {a['time_slot']} (Est. Fee: Rs {a['fee']})."
    }

# Node 4: Decline
def decline(state: ClinicState) -> dict:
    return {
        "reply": "Sorry, that slot isn't available right now. Our front desk will call you shortly to reschedule."
    }

def after_approval(state: ClinicState) -> str:
    return "scheduler" if state["approved"] else "decline"

builder = StateGraph(ClinicState)
builder.add_node("receptionist", receptionist)
builder.add_node("doctor_approval", doctor_approval)
builder.add_node("scheduler", scheduler)
builder.add_node("decline", decline)

builder.add_edge(START, "receptionist")
builder.add_edge("receptionist", "doctor_approval")
builder.add_conditional_edges(
    "doctor_approval",
    after_approval,
    {"scheduler": "scheduler", "decline": "decline"}
)
builder.add_edge("scheduler", END)
builder.add_edge("decline", END)

graph = builder.compile(checkpointer=InMemorySaver())