from flask import Flask, request, jsonify
from pymongo import MongoClient
from dotenv import load_dotenv
import os
import re
import pdfplumber
from pdf2image import convert_from_bytes
import pytesseract
from io import BytesIO

# Load environment variables
load_dotenv()
app = Flask(__name__)

# ----------------------
# MongoDB connection
# ----------------------
mongo_uri = os.getenv("MONGO_URI")
client = MongoClient(mongo_uri)
db = client.college_chatbot
collection = db.circulars

# ----------------------
# Function to extract metadata from PDF text (dynamic for any file)
# ----------------------
def extract_metadata(text, filename):
    metadata = {}
    lines = text.split("\n")
    
    # Determine category based on filename prefix
    category = filename.split("_")[0].lower() if "_" in filename else "general"
    metadata['category'] = category
    metadata['filename'] = filename
    metadata['content'] = text

    # ----------------------
    # Results PDFs
    # ----------------------
    if category == "results":
        year_match = re.search(r"(\d{4})", filename)
        metadata['year'] = year_match.group(1) if year_match else "Unknown"

        sem_match = re.search(r"sem(\d+)", filename, re.IGNORECASE)
        metadata['semester'] = f"Semester {sem_match.group(1)}" if sem_match else "Unknown"

        # Capture lines with numbers as student results (if text table exists)
        student_results = []
        for line in lines:
            if re.search(r"\d{1,3}", line):
                student_results.append(line.strip())
        metadata['student_results'] = student_results

        metadata['title'] = lines[0].strip() if lines else "Results PDF"
        metadata['recounting_fee'] = 0
        metadata['challenge_fee'] = 0
        metadata['deadline'] = "N/A"
        metadata['payment_info'] = "N/A"
        metadata['exam'] = "N/A"
        metadata['date'] = "N/A"

    # ----------------------
    # Circulars / Notifications / Fees
    # ----------------------
    else:
        # Title
        title_line = ""
        for line in lines:
            if "NOTIFICATION" in line.upper():
                title_line = line.strip()
                break
        metadata['title'] = title_line if title_line else "No Title Found"

        # Date
        date_match = re.search(r"Dt\s*[:\-]\s*(\d{2}-\d{2}-\d{4})", text)
        metadata['date'] = date_match.group(1) if date_match else "Unknown"

        # Semester & Exam
        semester_match = re.search(r"(I{1,3}/IV B\.Tech .*Semester)", text)
        exam_match = re.search(r"(April|May|June|July|August|September|October|November|December)[\-\s]\d{4}", text)
        metadata['semester'] = semester_match.group(1) if semester_match else "Unknown"
        metadata['exam'] = exam_match.group(0) if exam_match else "Unknown"

        # Fees
        recount_fee_match = re.search(r"Recounting.*Rs\.?\s*(\d+)", text)
        challenge_fee_match = re.search(r"Challenge.*Rs\.?\s*(\d+)", text)
        metadata['recounting_fee'] = int(recount_fee_match.group(1)) if recount_fee_match else 0
        metadata['challenge_fee'] = int(challenge_fee_match.group(1)) if challenge_fee_match else 0

        # Deadline
        deadline = "Unknown"
        for line in lines:
            match = re.search(r'before\s*([0-3]?\d[-/][0-1]?\d[-/]\d{4})', line, re.IGNORECASE)
            if match:
                deadline = match.group(1).strip(".,; ")
                break
        metadata['deadline'] = deadline

        # Payment info
        metadata['payment_info'] = "Pay the fee at the examination section in person or via online portal if available."

    return metadata

# ----------------------
# Extract text function (non-scanned → fallback OCR)
# ----------------------
def extract_text_from_pdf(file_bytes):
    text = ""

    # Try direct text extraction first
    try:
        with pdfplumber.open(BytesIO(file_bytes)) as pdf:
            for i, page in enumerate(pdf.pages, start=1):
                page_text = page.extract_text()
                if page_text:
                    text += f"--- Page {i} ---\n{page_text}\n"
    except Exception as e:
        print("⚠️ pdfplumber failed:", e)

    # Fallback OCR for scanned PDFs
    if not text.strip():
        try:
            poppler_path = r"C:\poppler\poppler-25.07.0\Library\bin"  # adjust for your system
            images = convert_from_bytes(file_bytes, poppler_path=poppler_path)
            for i, img in enumerate(images, start=1):
                page_text = pytesseract.image_to_string(img)
                if page_text.strip():
                    text += f"--- Page {i} ---\n{page_text}\n"
        except Exception as e:
            print("⚠️ OCR failed:", e)

    return text

# ----------------------
# PDF Upload API
# ----------------------
@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return "❌ No file uploaded", 400

    file = request.files['file']
    filename = file.filename
    if filename == "":
        return "❌ Empty filename", 400

    file_bytes = file.read()
    text = extract_text_from_pdf(file_bytes)

    if not text.strip():
        return "❌ Could not extract any text from PDF", 500

    data_to_store = extract_metadata(text, filename)
    collection.insert_one(data_to_store)

    return f"✅ File '{filename}' uploaded and processed successfully!"

# ----------------------
# Query API
# ----------------------
@app.route('/query', methods=['POST'])
def query():
    data = request.json
    if not data or "question" not in data:
        return jsonify({"error": "No question provided"}), 400

    question = data['question'].lower()

    # Optional: fetch latest document matching category keyword in question
    if "result" in question:
        doc = collection.find_one({"category": "results"}, sort=[("_id", -1)])
    else:
        doc = collection.find_one({}, sort=[("_id", -1)])  # latest PDF

    if not doc:
        return jsonify({"answer": "❌ No PDF found in database."})

    answer = "❌ Sorry, I could not understand your question. Try asking about deadline, fees, exam, title, or payment."

    if "deadline" in question:
        answer = f"The deadline is {doc.get('deadline','N/A')}."
    elif "recounting fee" in question:
        answer = f"Recounting fee is Rs. {doc.get('recounting_fee',0)}."
    elif "challenge fee" in question:
        answer = f"Challenge valuation fee is Rs. {doc.get('challenge_fee',0)}."
    elif "exam" in question or "semester" in question:
        answer = f"Semester: {doc.get('semester','N/A')}, Exam: {doc.get('exam','N/A')}."
    elif "title" in question or "notification" in question:
        answer = f"Title: {doc.get('title','N/A')}."
    elif "pay" in question or "payment" in question:
        answer = doc.get("payment_info", "Payment information not available.")
    elif "my result" in question or "results" in question:
        # Provide student results text
        student_results = doc.get("student_results", [])
        answer = "\n".join(student_results) if student_results else "Results not found."

    return jsonify({"answer": answer})

# ----------------------
# Run Flask app
# ----------------------
if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)
