import os
import time

from sahay import config  # noqa: F401  (loads .env and supplies default model names)
from sahay.llm import get_llm, model_names

if not os.getenv("GOOGLE_API_KEY"):
    print("GOOGLE_API_KEY is not set. Create a file named .env in this folder.")
    raise SystemExit(1)

print("Models to try:", model_names())

for name in model_names():
    for attempt in range(1, 4):
        try:
            reply = get_llm(name).invoke("Say hello in Malayalam, in one short sentence.")
            print(f"Worked with {name} on try {attempt}:")
            print(reply.content)
            raise SystemExit(0)
        except SystemExit:
            raise
        except Exception as error:
            print(f"{name}, try {attempt} failed: {str(error)[:300]}")
            time.sleep(5)

print("All models failed. Read the error messages above.")