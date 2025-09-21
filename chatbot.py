import requests

print("💬 College PDF Chatbot (type 'exit' to quit)")
selected_pdf = input("Enter PDF filename to query (e.g., results_2ndyear_sem2_2025.pdf): ").strip()

while True:
    user_question = input("You: ")
    if user_question.lower() in ["exit", "quit"]:
        print("👋 Goodbye!")
        break

    try:
        response = requests.post(
            "http://127.0.0.1:5000/query",
            json={"question": user_question}
        )
        answer = response.json().get("answer")
        print("Bot:", answer)
    except Exception as e:
        print("❌ Error:", e)
