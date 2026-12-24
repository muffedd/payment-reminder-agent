# Demo video script

## Short version (90 seconds, use this if time is short)
Do "Before you record" first.

| Time | Do | Say |
|---|---|---|
| 0:00 | **Today**, before the run | "Small shops sell on credit and forget to follow up. The money gets stuck." |
| 0:10 | Press **Run agent** (press **Skip animation** after a few seconds) | "This agent reads each customer's history and decides, with a reason." |
| 0:30 | Point at **What the agent did** | "75,200 rupees to collect. 5 messages ready, 2 need me, 4 it did not disturb." |
| 0:40 | On **Meena Traders**, press **Review draft**, then **Approve draft** | "A good payer, so a gentle Tamil message. I approve. The app sends nothing." |
| 0:55 | **Invoices** > **Selvi Tailors INV-004** > chip **Amount is wrong** > **Read reply** | "A dispute. It stops chasing and gives it to me." |
| 1:10 | **Today** > **Bharathi Agencies** card > **Statement and QR** | "One statement, 9,000 rupees, with a UPI QR code." |
| 1:25 | Stay on the statement | "Rules control the money. AI is optional." |

## Before you record
1. In the app folder, run `python server.py`. Open http://127.0.0.1:8000. Make the browser full screen.
2. Practise all steps one time. Nobody has seen this screen in a real browser yet.
3. Go to **Settings** > **Reset demo data** > **Yes**.
4. Check that **Today** (left side) is 24 December 2026.
5. Record with **Win + G** (Game Bar, turn the microphone on) or OBS.

### With a free Groq key (better)
- In PowerShell: `$env:GROQ_API_KEY="your-key"`, then `python check_ai.py`.
- Continue only if it says **OK**. If it does not, record with no key.
- Start `python server.py` in the same window.
- Press **Run agent** one time before you record. The first AI drafts can be slow.
- Do not show the key in the video.

### Optional: your own UPI ID
- **Settings** > **UPI ID for payments** > your ID > **Save settings**. Then the QR is real.
- The video then shows your UPI ID. Use it only if that is OK for you.
- With `demo@upi`, do **not** scan the QR. The payee is not real.

## Full version (about 3 minutes)

| Time | Do | Say |
|---|---|---|
| 0:00 | **Today** screen, before the run | "Small shops sell on credit. They forget to follow up, or send the same hard message to all. The money gets stuck." |
| 0:12 | Press **Run agent** (you can press **Skip animation**) | "This agent reads each customer's history and decides, one by one. You can see every check." |
| 0:28 | Point at **What the agent did** | "A report: 75,200 rupees to collect, 5 messages ready, 2 need me, 4 not messaged. I can copy it." |
| 0:40 | Point at **Do these first**, then **Not messaged, and why** | "It tells me what to do first. Ravi Hardware is 44 days late, so call. It also knows when to keep quiet." |
| 0:55 | On **Meena Traders**, press **Review draft** | "12 days late, but usually a good payer, so it stays gentle. The message is in Tamil, with the exact amount." |
| 1:10 | Press **Approve draft** | "I approve. The app sends nothing. I can copy it or open it in WhatsApp. It will not remind again for 3 days." |
| 1:20 | **Invoices** > **Kavin Electricals INV-003** > chip **I will pay on Friday** > **Read reply** | "The customer promises Friday. The agent changes to wait, and drafts an answer in Tanglish." |
| 1:35 | **Invoices** > **Selvi Tailors INV-004** > chip **Amount is wrong** > **Read reply** | "A dispute. It does not chase. It gives this one to me." |
| 1:47 | **Today** > **Bharathi Agencies** card > **See the combined message** | "Two bills, one message, 9,000 rupees. The customer does not get two messages." |
| 1:58 | On the same card, press **Statement and QR**. Point at the grade, the statement and the QR | "Grade B: usually 12 days late. One statement, one QR code for 9,000 rupees. I can print it." |
| 2:18 | **Plan** | "The next 14 days if nobody pays. After 3 reminders with no answer, it stops and asks me. No spam." |
| 2:35 | **Invoices** > **Import CSV** > choose `samples/invoices_sample.csv` > **Replace all invoices** > **Import file** > **Yes** > **Today** > **Run agent** | "I can load my own list. The agent decides again." |
| 2:52 | Point at **What the agent did** | "Rules control the money. AI is optional, and the code checks it." |

## What you should see
- First run: ₹75,200 to collect, 5 messages ready, 2 need your decision, 4 not messaged.
- Bharathi Agencies statement: ₹9,000 (INV-008 ₹6,000 and INV-012 ₹3,000).
- After the CSV: 7 invoices, ₹82,100 to collect, 4 messages to approve, 1 needs your decision (Green Leaf Cafe, ₹45,000). Lakshmi Textiles gets one message for 2 bills.

## AI step (only with a key)
- Add after 1:35 (full version): on a Kavin or Selvi page, press **Let the AI agent investigate**.
- Say: "The AI picks what to read, then suggests an action. My rules can say no."
- The AI's words change each time. Read the screen, do not guess.
- To keep the time, cut the CSV part to 10 seconds.

## With no key
- Say: "Today it runs on rules and templates. With a free key, AI writes and reads the messages."
- Do not say that the AI is working.

## Upload
- Upload to Google Drive. Right-click > **Share** > General access > **Anyone with the link** > Viewer.
- Or upload to YouTube as **Unlisted**.

## Check before you submit (deadline 6:00 PM IST, 24 Dec)
- [ ] The video plays from the link in a private window.
- [ ] The GitHub repo opens in a private window.
- [ ] No API key in the repo or the video.
- [ ] Text from `docs/FORM_TEXT.md` is in the form, with both links.
- [ ] You can explain the app (read `docs/HOW_IT_WORKS.md`).
