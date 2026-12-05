# HACCP Temperature Log App for Restaurants (React Native + FastAPI)

**TempCheck** is an open-source **digital temperature log app** for restaurant kitchens. Staff log fridge, freezer and hot-holding temperatures on their phone. If a reading is out of the safe range, the app asks for a **corrective action**, books a **re-check**, and **alerts the manager**. Every check ends up in one log that you can export for a **health inspection**.

> Open-source demo by Muhammad Madni. All sample data (the "Harbor Street Bistro" restaurant, staff names, readings) is **fictional**. SMS alerts are **simulated** in the demo; connect the included n8n workflow to send real SMS or Slack messages.

![Demo video thumbnail](docs/tempcheck-thumbnail.jpg)

Demo video (27 s, real run of the app): [`docs/tempcheck-demo.mp4`](docs/tempcheck-demo.mp4)

## The problem

Many kitchens still use **paper fridge temperature log sheets**. They get filled in late or from memory, a warm fridge isn't noticed until the next check, and nobody writes down what was done about it. Inspectors want to see both the reading and the corrective action.

## What TempCheck does

- **Mobile app for kitchen staff** (React Native / Expo: iOS, Android and web). Tap a unit, type the temperature, save.
- **Checks every reading against its safe limit** (FDA Food Code defaults: cold holding at or below 41°F, frozen at or below 0°F, hot holding at or above 135°F).
- **Out of range? The app asks what was done** (moved food, discarded, adjusted thermostat, reheated, called an engineer) and books a re-check (30 minutes by default).
- **Manager alert**: a webhook goes to n8n, which sends an SMS (Twilio) and a Slack message. In the demo the alert is shown as a simulated SMS on the dashboard.
- **Live manager dashboard**: checks done today, open alerts, corrective actions and today's log, updated every second.
- **Inspector-ready CSV export**: time, unit, temperature, limit, status, who logged it, re-check flag and corrective action.

## How it works

```
Staff phone (React Native app)
   │  POST /api/readings {unit, temp, staff}
   ▼
FastAPI + SQLite ── checks the limit ──► out of range?
   │                                        ├─ creates an alert
   │                                        ├─ webhook ► n8n ► SMS + Slack to the manager
   │                                        └─ app asks for a corrective action ► re-check booked
   ▼
Manager dashboard (/)  ·  Inspector CSV (/api/report.csv)
```

| Path | What it is |
|---|---|
| `app/` | React Native (Expo) mobile app: `App.js` |
| `backend/main.py` | FastAPI API: limits, alerts, corrective actions, re-checks, CSV |
| `backend/dashboard.html` | Manager dashboard (plain HTML/JS, polls the API) |
| `backend/test_main.py` | 8 automated tests (pytest) |
| `backend/seed.py` | Resets the demo database with two fictional morning checks |
| `n8n/temperature-alert-workflow.json` | n8n workflow: webhook ► Twilio SMS + Slack (template) |
| `docs/` | Demo video and thumbnail |

## Run it

```bash
# 1. API + dashboard
pip install -r requirements.txt
cd backend
python seed.py                    # fictional demo data
uvicorn main:app --port 8000      # dashboard at http://localhost:8000/

# 2. Mobile app (in another terminal)
cd app
npm install
npx expo start                    # open on your phone with Expo Go
# or build the web version, which the API serves at http://localhost:8000/app/
npm run build:web
```

On a real phone, point the app at your API with `EXPO_PUBLIC_API_URL=http://<your-computer-ip>:8000`.

**Manager alerts**: import `n8n/temperature-alert-workflow.json` into n8n, add your Twilio and Slack credentials, set `TWILIO_FROM` and `MANAGER_PHONE`, then start the API with `ALERT_WEBHOOK_URL=https://<your-n8n>/webhook/tempcheck-alert`.

**Settings** (environment variables): `RECHECK_MINUTES` (default 30), `BUSINESS_NAME`, `TEMPCHECK_DB`. Units and limits are in `UNITS` in `backend/main.py`. UK kitchens can switch to Celsius limits (for example chilled food at 8°C legal maximum, 5°C recommended).

## Tests

```bash
cd backend && python -m pytest -q
# 8 passed
```

The tests cover in-range and out-of-range readings for cold, frozen and hot units, the boundary value, the manager alert, corrective action and re-check, no duplicate alerts, the daily completion counter, the inspector CSV, and input validation.

## Ideas for a production version

Scheduled check reminders (opening / mid-shift / closing), Bluetooth probe thermometers, photo of the thermometer, multiple locations, sign-in per staff member, PDF reports, Supabase or Firebase backend.

## Author

Built by **Muhammad Madni**, freelance AI automation, web and mobile app developer.

- Portfolio: [madniautomates.com](https://madniautomates.com)
- LinkedIn: [Muhammad Madni](https://www.linkedin.com/in/muhammad-madni-215929371/)
- GitHub: [@Madni0](https://github.com/Madni0)

Need a food safety app, a kitchen checklist app or another custom mobile app for your business? Get in touch through the portfolio.

## License

MIT (see [LICENSE](LICENSE)).
