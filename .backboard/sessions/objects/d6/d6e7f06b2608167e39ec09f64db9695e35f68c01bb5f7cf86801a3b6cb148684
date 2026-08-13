# Debate Arena

Debate Arena is a Flask single-page web app that runs a five-step, multi-agent debate using the Backboard API.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export BACKBOARD_API_KEY="your_api_key_here"
python app.py
```

Open <http://127.0.0.1:5000>.

On first debate run, the app creates three Backboard assistants and stores their IDs in `agents.json` for reuse:

- Pro: argues for the motion with web search enabled per debate turn.
- Con: argues against the motion with web search enabled per debate turn, using a different model from Pro.
- Judge: neutrally scores the transcript and declares a winner.

## API

```bash
curl -s http://127.0.0.1:5000/api/debate \
  -H 'Content-Type: application/json' \
  -d '{"motion":"AI will do more good than harm for humanity"}'
```

The JSON response contains `motion`, all four debate speeches, `judge_verdict`, and agent/model metadata.
