import uuid
from langgraph.types import Command
from graph import graph

while True:
    msg = input("\nPatient (or 'quit'): ").strip()
    if msg.lower() == "quit":
        break
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}  # one thread per appointment
    try:
        result = graph.invoke({"message": msg}, config)
        if "__interrupt__" in result:
            appt = result["__interrupt__"][0].value["appointment"]
            print(
                f"OWNER, approve? {appt['name']} · {appt['sessions']} x {appt['treatment']} · "
                f"{appt['date']} · urgent={appt['urgent']} · Rs {appt['total']}"
            )
            answer = input("yes / no: ")
            result = graph.invoke(Command(resume=answer), config)
        print("Bot:", result["reply"])
    except Exception as e:
        print(
            "Bot: Sorry, I couldn't read that request. Please send name, treatment, sessions and date."
        )
        print("   (error:", e, ")")