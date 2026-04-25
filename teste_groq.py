from dotenv import load_dotenv
import os
load_dotenv()

from groq import Groq

key = os.getenv("GROQ_API_KEY", "")
print(f"Key começa com: {key[:10]}...")
print(f"Key tem tamanho: {len(key)}")

client = Groq(api_key=key)

response = client.chat.completions.create(
    model="llama-3.3-70b-versatile",
    messages=[
        {"role": "user", "content": "Responda só 'funcionou' se você está ok"}
    ],
    max_tokens=20,
)

print("\nResposta:", response.choices[0].message.content)