# Text for the submission form

**Title:** AI Payment Reminder Agent

**Use case:** #9, AI Payment Reminder Agent

**One-line pitch:** An agent that decides who to remind, how, and when to stop and ask you.

**Short description:**
Small shops lose cash when they miss follow-ups. This agent checks each invoice, the payment history and the customer's replies. It chooses a gentle reminder, a firm reminder, to wait, or to hand the case to the owner, and shows why. It drafts messages in English, Tamil or Tanglish with a UPI link and QR code. It reads a reply (promise, dispute, "already paid"), changes its plan and drafts an answer. It stops after unanswered reminders. It reports what it did, grades payment habits and makes an account statement with a UPI QR code. Clear rules control the money. AI is optional. Nothing is sent without the owner.

**Problem:** Follow-ups are missed, and one hard message for all hurts good customers.

**Solution:** A decision for each invoice, a reason you can read, a ready draft, and a list of what needs the owner.

**How the agent works:** observe -> decide -> draft -> owner approves -> read the reply -> remember -> plan the next step.

**AI part:** With a free Groq or Gemini key, the AI writes drafts, reads replies and investigates an invoice with read-only tools. Code checks every answer. Without a key, templates and keyword rules do this work.

**Tools:** Python (standard library), HTML, CSS, JavaScript, qrcode-generator (MIT), optional Groq or Google Gemini API, AI coding help from Claude.

**GitHub repository link:**

**Demo video link:**
