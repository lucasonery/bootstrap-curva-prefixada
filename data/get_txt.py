from pathlib import Path
import requests

url = "https://www.anbima.com.br/informacoes/merc-sec/arqs/ms260615.txt"

response = requests.get(url)
response.raise_for_status()

Path("data").mkdir(exist_ok=True)

with open("data/ms260615.txt", "w", encoding="ISO-8859-1") as file:
    file.write(response.text)

print("Arquivo salvo em data/ms260615.txt")