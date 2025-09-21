import requests

url = "http://127.0.0.1:5000/query"
data = {"question": "Show results of A23126511095 of Information Technology?"}  # or "deadline?", "title?", etc.

response = requests.post(url, json=data)
print(response.json())
