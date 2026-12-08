---
title: Galmee Football
emoji: ⚽
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
---

# Galmee football proxy

Small cached API used by the Football tab in the Bookkeeping Ledger app.

## Deploy on Hugging Face Spaces (free)
1. Create a new Space -> SDK **Docker** -> blank.
2. Upload `app.py`, `requirements.txt`, `Dockerfile`, `README.md`.
3. Wait for "Running". Your URL is `https://<username>-<space-name>.hf.space`.
4. Open `<your URL>/api/schedule?league=eng.1` in a browser. You should see JSON.
5. In the app: Events -> Football -> "Football server" box -> paste the URL -> Save.

Also runs on any VPS: `pip install -r requirements.txt && uvicorn app:app --host 0.0.0.0 --port 7860`.

Leagues: eth.1, eng.1, uefa.champions, ger.1, esp.1, ita.1.
