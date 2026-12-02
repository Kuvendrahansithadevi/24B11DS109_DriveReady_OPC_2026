import csv
import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq

load_dotenv()  # .env nundi GROQ_API_KEY read chestundi
llm = ChatGroq(model="openai/gpt-oss-20b", temperature=0.2, max_retries=3)

# Dental treatments & consultation fees (Rs)
TREATMENTS = {
    "dental checkup": 500,
    "teeth cleaning": 1200,
    "root canal": 4500,
    "tooth extraction": 1500
}

def save_appointment(appt: dict, path: str = "data/appointments.csv") -> None:
    """Approved appointment ni CSV file lo save chestundi."""
    os.makedirs("data", exist_ok=True)
    is_new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        fieldnames = ["patient_name", "treatment", "date", "time_slot", "is_urgent", "fee"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if is_new:
            writer.writeheader()
        writer.writerow(appt)