# InTell — Guest Request Routing for Hotels

**Live demo:** https://centerdata27.github.io/intell-guest-requests/

**How it works (code walkthrough):** https://centerdata27.github.io/intell-guest-requests/how-it-works.html

**Companion project:** [Playbook](https://github.com/centerdata27/playbook-service-desk), the AI-assisted IT service desk that InTell sends IT requests to

**Integration hub:** [Switchboard](https://github.com/centerdata27/switchboard-hotel-integrations) feeds InTell from the hotel's existing systems (PMS, work orders, devices), with duplicates already merged

Guests type anything ("the TV won't turn on", "necesito más toallas", "I smell smoke in the hallway") and InTell sends it to the right team. It checks for emergencies first, uses AI with a keyword backup to pick the department, urgency and language, asks a person when it isn't sure, and drops the request into the system that team already uses. Then it replies to the guest in their own language.

I built it from my work in hotel and hospital IT. Guest requests reach the hotel through phone calls, texts, front desk visits and emails, and someone has to work out who should handle each one. InTell does that step automatically and keeps a record of every request.

> The Halcyon is a made-up hotel. All requests in the demo are sample data. No real property, guest or company data is used.

## How Playbook, InTell and Switchboard work together

The three apps share one message bus, so a request can travel through all of them. On the live demos the bus runs in your browser (all three sites are on `centerdata27.github.io`, so they share local storage), and you can try the whole loop yourself with sample data:

1. **Guest asks in InTell.** Send "The TV won't turn on" on the [InTell demo](https://centerdata27.github.io/intell-guest-requests/). [Playbook](https://centerdata27.github.io/playbook-service-desk/) opens a ticket marked **via InTell**, and InTell shows that Playbook ticket number.
2. **IT fixes it in Playbook.** Resolve the ticket with a note. InTell marks the request done, and the guest gets a message in their own language: "Good news: your request has been taken care of."
3. **Switchboard feeds both.** Open the [Switchboard demo](https://centerdata27.github.io/switchboard-hotel-integrations/). Its merged incidents arrive as Playbook tickets (IT) or on InTell's team lanes (everything else). Running it again creates no duplicates, and each incident card shows its live status from Playbook.
4. **Playbook hands off to other teams.** Forward a ticket to Engineering, Housekeeping or Front Office, and it appears on that team's lane in InTell. Marking it done there closes it in Playbook.

| Event | Sent by | Meaning |
|---|---|---|
| `request.created` | InTell, Switchboard, Playbook (forwards) | A new request for a team: ref, room, summary, team, priority, language, source systems |
| `request.accepted` | Playbook | Playbook opened ticket `T-xxxx` for that ref |
| `request.status` | Playbook, InTell | Open, in progress or resolved, with the fix note |

Every app ignores a `ref` it has already seen, so repeated deliveries are safe. In production the browser bus would be replaced by webhooks or a message queue. The Python backends already speak HTTP to each other: InTell posts IT requests to `PLAYBOOK_API_URL`, and Switchboard posts to Playbook and to InTell's `/api/requests`.

A browser test (`tests/e2e_linked_apps.py` in the Switchboard repo) runs this loop end to end across all three apps: 16 checks.

## Features

- **Guest chat on any phone:** a room's QR code opens the chat with the room number filled in. Quick buttons for towels, tech, climate and concierge. Replies in English or Spanish
- **Emergency check first:** fire, smoke, flood, medical and similar phrases (English and Spanish) skip the AI, flag staff and fire an alert webhook right away
- **AI routing:** Claude reads the message and returns structured JSON: department, category, urgency, confidence, a one-line summary for staff, language and its reason
- **Keyword backup:** if there's no API key or the AI call fails, weighted keyword rules take over, so the guest always gets an answer
- **Confidence gate:** anything under 60% confidence goes to the front desk for a person to confirm
- **Connectors:** IT requests become **Playbook** tickets over HTTP (held for retry if Playbook is down). Housekeeping, engineering and front desk get the request on their queue
- **Operations console:** four department lanes, live counts of open, completed and emergency requests, and one-click status updates
- **Measured:** `eval.py` scores routing accuracy on labeled guest messages, with 14 automated tests

## How it works

```
guest message ──► emergency check ──► yes ──► alert staff now, front desk handles it
                        │
                        no
                        ▼
              AI classify (Claude) ──fails──► keyword rules
                        │                         │
                        └───────────┬─────────────┘
                                    ▼
                         confidence ≥ 0.6 ? ── no ──► front desk confirms
                                    │
                                   yes
                                    ▼
          deliver: IT → Playbook ticket · others → team queue · reply to guest
```

The step-by-step walkthrough with the real code is here: [how-it-works.html](https://centerdata27.github.io/intell-guest-requests/how-it-works.html).

## Plugs into the systems a hotel already has

InTell doesn't replace any system. Each department is a **connector**, a small function that hands the request to the tool that team already uses.

| Team | Where requests go today | How InTell delivers |
|---|---|---|
| IT | Playbook, ServiceNow, Jira Service Management | REST API (Playbook connector included) |
| Engineering | HotSOS-style work-order systems | Create a work order through its API |
| Housekeeping | Housekeeping apps, radios, the PMS | Task API or message to the team channel |
| Front desk | PMS, the front desk inbox, Teams | Queue on the console, PMS note, Teams message |
| Emergencies | Duty manager phone, security | Alert webhook (Slack, Teams, SMS gateway) |

A read-only PMS lookup can confirm that the guest is checked into the room they gave, and can raise the priority for VIP guests.

## Results

Rules mode on `backend/data/sample_messages.json` (43 messages, about a quarter in Spanish):

| Measure | Result |
|---|---|
| Routed to the right team | 43 / 43 |
| Emergencies caught | 4 / 4 |
| Sent to a person to confirm | 7 |

The keyword rules were tuned on this same set, so treat these numbers as a smoke test. Next step: a fresh held-out set of messages, and a side-by-side of rules vs AI mode.

## Run the backend

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

- Guest page: http://localhost:8000/?room=1204
- Staff dashboard: http://localhost:8000/dashboard
- API docs: http://localhost:8000/docs

Optional settings:

```bash
export ANTHROPIC_API_KEY=...                              # turn on AI routing
export PLAYBOOK_API_URL=https://.../api/tickets           # send IT requests to Playbook
export ALERT_WEBHOOK_URL=https://hooks.slack.com/...      # emergency alerts
```

Tests and accuracy:

```bash
pytest -q
python eval.py          # rules mode
python eval.py --ai     # AI mode (needs ANTHROPIC_API_KEY)
```

## Project layout

```
index.html            live demo (GitHub Pages), routing runs in the browser
how-it-works.html     code walkthrough
backend/
  app/main.py         FastAPI app: POST /api/requests, dashboard API, guest replies (EN/ES)
  app/router.py       emergency check → AI → keyword backup → confidence gate
  app/connectors.py   Playbook, team queues, emergency alert webhook
  app/store.py        SQLite storage
  app/static/         simple guest page and staff dashboard for the backend
  data/               labeled sample messages
  eval.py             routing accuracy report
  tests/              pytest suite
tools/build_how_it_works.py   rebuilds the walkthrough from the real code
```

The live demo uses the same keyword rules as the Python backend (exported to JSON), and both route all 43 sample messages the same way. The AI step and the Playbook connector run only in the backend.

## Roadmap

- Held-out evaluation set and rules vs AI comparison
- Status updates to the guest when the request is done
- PMS lookup to confirm the room and flag VIP guests
- Real work-order connector for engineering
- Splitting a message with two requests into two tickets

## About

Built by **Kevin Delacruz**, IT at a luxury hotel in New York and full-stack engineer. [LinkedIn](https://www.linkedin.com/in/kdela3) · [GitHub](https://github.com/centerdata27)

MIT License.
