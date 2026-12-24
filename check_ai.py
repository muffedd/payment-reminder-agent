"""Run `python check_ai.py` before the demo to see if your AI key works."""
import llm

print("Provider:", llm.provider())
works, reason = llm.check()
print(("OK. " if works else "NOT WORKING. ") + reason)
if not works:
    print("The app still works without AI: it uses templates and keyword rules.")
