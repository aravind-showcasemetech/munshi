# Recording the demo video

Build with Google Gemini asks for a **1 to 2 minute demo video** of the working prototype. This is
the plan for one clean take on your laptop, with real Gemini Live replies, then captions in
Clipchamp, then the link on the landing page.

Record the real thing: every reply in the video must come from Gemini during the take. Trim
pauses between scenes, but never speed up or cut the wait between Send and Munshi's first word:
the "Reply in" chip on screen shows it anyway.

Target length 1:45. Hard limit 2:00.

## 1. Before you record (10 minutes)

1. **A clean demo shop.** Use `MUNSHI_STORE=memory` in `.env` and restart the server:
   ```bash
   uvicorn munshi.server:app --port 8080
   ```
   Every restart puts the made-up demo shop back: two customers called Ramesh (kirana wale, and
   a driver who owes ₹350 today), Kavita (₹1,200), Imran (₹350), paneer in stock.
2. **A clean browser.** Open Chrome as a Guest (profile menu, Guest), so no bookmarks,
   extensions or personal tabs show. Open two tabs:
   `http://localhost:8080/` and `http://localhost:8080/app?shop=demo`. Maximise the window and
   set zoom to 110% (Ctrl and +).
3. **Sound.** Wear wired earphones with a mic, or sit in a quiet room. Turn off notifications
   (Windows: Focus, or Do not disturb).
4. **Warm up once.** In the app, tap the mic, say "Aaj ka hisaab batao", tap Send, and wait
   for the answer. This changes nothing in the shop. Then reload the app tab so the chat is
   empty.
5. **Rehearse the lines below twice**, out loud, at the speed you would talk at a counter.

## 2. The script

Say the lines in your own words if you like; keep the facts (names, amounts, days) the same.
What Munshi says back will vary a little from take to take; that is fine.

| # | Time | On screen | You do and say | Expect | Caption to add later |
|---|---|---|---|---|---|
| 1 | 0:00 | Landing page tab, top | Nothing. Scroll down slowly to the marquees. | | India's small shops still run on memory, a notebook and WhatsApp. |
| 2 | 0:06 | App tab | Tap the mic. Say: **"Ramesh ne 500 ka saaman udhaar liya, Friday tak dega. Paneer khatam, site se hata do."** Tap Send. | Your words appear in the box as you speak. Munshi asks which Ramesh: kirana wale or driver. | One sentence: a credit, a reminder and a stock change. Two customers are called Ramesh, so Munshi asks. |
| 3 | 0:30 | App | Tap the mic. Say **"Kirana wale."** Send. | Munshi reads the changes back. "Waiting for your yes" lists the credit, the Friday reminder and paneer out of stock. | Read back first. Nothing is saved yet. |
| 4 | 0:45 | App | Tap the mic. Say **"Haan."** Send. | "Saved". Ramesh (kirana wale) ₹500 appears in the Khata tab. The chips show the reply time and the cost of the request. | Saved only after "haan": a rule in the code, not a request to the model. Reply time and AI cost are measured on every request. |
| 5 | 0:55 | Click **Shop website** (top right) | Scroll to paneer. | Paneer: Out of stock. | The shop's public page already shows paneer out of stock. |
| 6 | 1:05 | Back to the app tab | Tap the mic. Say: **"Imran ne 200 diye. Ramesh driver ko aaj yaad dilana."** Send. Then tap the mic, say **"Haan"**, Send. | Read-back: Imran paid ₹200, ₹150 still due; a reminder for Ramesh driver today. Then "Saved". | Part payments keep what is still due. |
| 7 | 1:25 | **Reminders** tab | Point at today's message. Do not send it. | Ramesh driver's message with "Send on WhatsApp". | Reminders go from the owner's own WhatsApp, in one tap. Munshi never messages customers itself. |
| 8 | 1:35 | App | Tap the mic. Say **"Aaj ka hisaab batao."** Send. Open the **Today** tab while Munshi speaks. | Collected today, still owed, due today, out of stock. | The day's numbers, read out at night. |
| 9 | 1:48 | Landing page tab | Scroll to the last section, "Bolo, aur ho gaya." | | Munshi, a voice clerk for every small shop. Built with the Gemini Live API and the Agent Development Kit. Team Showcaseme. |

If a take goes wrong (Munshi mishears a name, you stumble), say **"galti ho gayi"** or tap
Cancel, then stop the recording, restart the server and start again. Do not edit a wrong
answer into a right one.

**Optional, for the jury's noisy-counter question:** during scene 6, play a busy market
recording quietly from your phone near the laptop, and add the caption "Munshi only listens
between the tap and Send: shop noise in between never reaches the model."

## 3. Record (Windows)

Xbox Game Bar records one window with its sound, and is already on Windows 10 and 11.

1. Click the Chrome window. Press **Win + G**. In the Capture widget, turn the microphone on
   (so your voice is recorded with Munshi's).
2. Press **Win + Alt + R** to start. Do scenes 1 to 9. Press **Win + Alt + R** to stop.
3. The file is in `Videos\Captures`.

On a Mac: QuickTime Player, File, New Screen Recording, with the microphone selected under
Options. Munshi's voice is recorded through the mic, so use the laptop speakers, not
earphones, for that take.

## 4. Edit in Clipchamp (free on Windows 11)

1. Clipchamp, Create a new video, import the recording, drag it to the timeline.
2. Trim the start and end, and dead time between scenes (select, press S to split, delete).
   Keep every wait between Send and Munshi's reply.
3. Add the captions from the table: Text, a plain style, bottom of the frame, 3 to 5 seconds
   each, white on a dark band.
4. Check the length (under 2:00), then Export at 1080p.

## 5. Upload

YouTube, visibility **Unlisted** (or Public if you want it on LinkedIn too).

- Title: `Munshi: a voice clerk for small shops | Build with Gemini | Team Showcaseme`
- Description: one line on what Munshi does, "Built with the Gemini Live API and the Agent
  Development Kit on Google Cloud", and the repository link if the repository is public.

Paste the link in the Hack2skill prototype submission.

## 6. Put it on the landing page

The published demo is https://youtu.be/aesHbXrYzHI. The landing page plays it by default (a
"Two minutes at the counter" section, a "Demo" link in the menu, a "Watch the demo" link in the
hero), on your laptop and on Cloud Run, with no setting. Nothing loads from YouTube until a
visitor presses play.

To show a new take instead, set `MUNSHI_DEMO_VIDEO` in `.env`, or pass it when you deploy:

```bash
PROJECT=my-project LIVE_MODEL=<live model id> MODEL_LOCATION=<its region> DEMO_VIDEO=https://youtu.be/<video id> deploy/cloud-run.sh
```

A YouTube link in any usual shape works (`youtu.be/...`, `watch?v=...`, `shorts/...`), or an
https link to an `.mp4` or `.webm` file. `MUNSHI_DEMO_VIDEO=` (empty) hides the demo; anything
else that is not a video link is ignored and the server logs a warning.
