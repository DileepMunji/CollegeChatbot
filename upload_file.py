import requests

url = "http://127.0.0.1:5000/upload"

# Change the filename to the PDF you uploaded
pdf_file = "uploads/results_2ndyear_sem2_2025.pdf"

with open(pdf_file, "rb") as f:
    files = {"file": f}
    response = requests.post(url, files=files)
    print(response.text)
