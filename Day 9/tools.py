import csv
import logging
import os
import smtplib
from email.message import EmailMessage
import chromadb
import gspread
from dotenv import load_dotenv
from langchain.tools import tool
from langchain_groq import ChatGroq

load_dotenv()
log = logging.getLogger("team")
llm = ChatGroq(model="openai/gpt-oss-20b", temperature=0.2, max_retries=3)

MENU = {
    "dental checkup": 500,
    "teeth cleaning": 1000,
    "root canal": 4500,
    "tooth extraction": 1500,
}

HOURS = {
    "mon": "09:30-20:00",
    "tue": "09:30-20:00",
    "wed": "09:30-20:00",
    "thu": "09:30-20:00",
    "fri": "09:30-20:00",
    "sat": "09:30-18:00",
    "sun": "closed",
}

FAQS = {
    "location": "BrightSmile Dental Clinic is located on Main Road, Rajahmundry.",
    "parking": "Two-wheeler and four-wheeler parking is available right in front of the clinic.",
    "emergency": "Severe pain or dental emergencies are prioritized for same-day slots when available.",
    "payments": "We accept UPI, cash, and debit/credit cards at the front desk.",
    "discount": "Senior citizens get a 10% discount on general dental checkups.",
    "followup": "Routine follow-up checkups within 7 days of treatment have no extra consultation fee.",
    "sterilization": "All dental instruments follow strict autoclave sterilization protocols.",
    "kids": "Pediatric dental checkups and gentle cleanings are available for children.",
    "aligners": "Clear aligners and orthodontic consultations are available by appointment.",
    "x_ray": "Digital dental X-rays are available on-site during consultation if needed.",
    "insurance": "Itemized bills and treatment receipts are provided for insurance claims.",
    "cancellation": "Please inform the front desk at least 4 hours in advance to reschedule an appointment.",
}

os.makedirs("data", exist_ok=True)
client = chromadb.PersistentClient(path="data/chroma")
faq = client.get_or_create_collection(name="brightsmile_faq")
faq.upsert(ids=list(FAQS.keys()), documents=list(FAQS.values()))

gc = gspread.service_account(filename="credentials.json")
sheet = gc.open_by_key(os.environ["SHEET_ID"]).sheet1


@tool
def get_price(treatment: str) -> str:
    """Look up the price in Rs for a dental treatment."""
    key = treatment.strip().lower()
    if key in MENU:
        return f"{key}: Rs {MENU[key]}"
    return f"Unknown treatment '{treatment}'. Available: {', '.join(MENU.keys())}."


@tool
def is_open(day: str) -> str:
    """Check clinic working hours for a 3-letter day like mon, tue, wed, thu, fri, sat, sun."""
    key = day.strip().lower()[:3]
    if key not in HOURS:
        return f"Invalid day '{day}'. Use mon through sun."
    val = HOURS[key]
    return f"{key.title()}: closed" if val == "closed" else f"{key.title()}: open {val}"


@tool
def search_faq(query: str) -> str:
    """Search BrightSmile Dental Clinic FAQs for location, payments, discounts, and policies."""
    res = faq.query(query_texts=[query], n_results=3)
    docs = res.get("documents", [[]])[0]
    return "\n".join(docs) if docs else "No matching clinic FAQ found."


def save_appointment_csv(appt: dict, path: str = "data/appointments.csv") -> None:
    """Append one approved appointment to the CSV fallback file."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    is_new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        fieldnames = ["name", "treatment", "sessions", "date", "urgent", "total"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if is_new:
            writer.writeheader()
        writer.writerow(appt)


def save_appointment(appt: dict) -> None:
    """Append one approved appointment to Google Sheets; fall back to CSV if Sheets fails."""
    row = [
        appt["name"],
        appt["treatment"],
        appt["sessions"],
        appt["date"],
        appt["urgent"],
        appt["total"],
    ]
    try:
        sheet.append_row(row)
        log.info("sheets: row added for %s", appt["name"])
    except Exception:
        log.exception("Sheets failed; saved to CSV instead")
        save_appointment_csv(appt)


def send_email(to: str, subject: str, body: str) -> None:
    """Send an email via Gmail SMTP."""
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = os.environ["GMAIL_ADDRESS"], to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(os.environ["GMAIL_ADDRESS"], os.environ["GMAIL_APP_PASSWORD"])
            server.send_message(msg)
        log.info("gmail: sent '%s'", subject)
    except Exception:
        log.exception("Email failed")