import asyncio
import json
import os
from pathlib import Path
from typing import Any, Callable, Coroutine

from flask import Flask, jsonify, render_template_string, request
from backboard import BackboardClient


APP_DIR = Path(__file__).resolve().parent
AGENTS_FILE = APP_DIR / "agents.json"

PRO_MODEL = {"provider": "openai", "name": "gpt-4o"}
CON_MODEL = {"provider": "google", "name": "gemini-2.5-flash"}
JUDGE_MODEL = {"provider": "openai", "name": "gpt-4o-mini"}

AGENT_CONFIG = {
    "pro": {
        "name": "Debate Arena Pro",
        "role_label": "Pro",
        "model": PRO_MODEL,
        "system_prompt": (
            "You are Pro in Debate Arena: a sharp, persuasive, relentless debater. "
            "Always argue FOR the motion. Cite specific facts, dates, figures, institutions, "
            "or source names where useful. Never concede ground, never hedge into neutrality, "
            "and directly clash with opposing arguments while staying civil."
        ),
    },
    "con": {
        "name": "Debate Arena Con",
        "role_label": "Con",
        "model": CON_MODEL,
        "system_prompt": (
            "You are Con in Debate Arena: a sharp, persuasive, relentless debater. "
            "Always argue AGAINST the motion. Cite specific facts, dates, figures, institutions, "
            "or source names where useful. Never concede ground, never hedge into neutrality, "
            "and directly clash with opposing arguments while staying civil."
        ),
    },
    "judge": {
        "name": "Debate Arena Judge",
        "role_label": "Judge",
        "model": JUDGE_MODEL,
        "system_prompt": (
            "You are Judge in Debate Arena: a strict, neutral debate judge with no prior opinion. "
            "Only evaluate the transcript provided to you. Score both sides on evidence, "
            "persuasiveness, and rebuttal quality from 1 to 10, then declare a winner with clear, "
            "concise reasoning. Do not introduce outside facts or preferences."
        ),
    },
}


app = Flask(__name__)


PAGE = r"""
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Debate Arena</title>
  <style>
    :root {
      --bg: #08070b;
      --panel: rgba(22, 20, 28, 0.86);
      --panel-2: rgba(36, 31, 42, 0.92);
      --gold: #d7ae54;
      --gold-bright: #ffd37a;
      --red: #d95f5f;
      --blue: #668cff;
      --text: #f3efe7;
      --muted: #b8ac9a;
      --line: rgba(215, 174, 84, 0.28);
      --shadow: 0 24px 80px rgba(0, 0, 0, 0.45);
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      min-height: 100vh;
      color: var(--text);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background:
        radial-gradient(circle at top left, rgba(102, 140, 255, 0.16), transparent 32rem),
        radial-gradient(circle at top right, rgba(217, 95, 95, 0.14), transparent 30rem),
        linear-gradient(120deg, rgba(215, 174, 84, 0.05) 1px, transparent 1px),
        var(--bg);
      background-size: auto, auto, 38px 38px, auto;
    }

    .wrap { width: min(1180px, calc(100% - 32px)); margin: 0 auto; padding: 48px 0 70px; }

    .hero {
      position: relative;
      overflow: hidden;
      border: 1px solid var(--line);
      border-radius: 30px;
      padding: 42px;
      background: linear-gradient(145deg, rgba(28, 24, 33, 0.96), rgba(10, 9, 14, 0.86));
      box-shadow: var(--shadow);
    }

    .hero:before {
      content: "";
      position: absolute;
      inset: -90px -40px auto auto;
      width: 360px;
      height: 360px;
      background: radial-gradient(circle, rgba(215, 174, 84, 0.18), transparent 68%);
      pointer-events: none;
    }

    .eyebrow { color: var(--gold-bright); letter-spacing: .22em; text-transform: uppercase; font-size: 12px; font-weight: 800; }
    h1 { margin: 10px 0 12px; font-size: clamp(44px, 7vw, 82px); line-height: .9; letter-spacing: -0.06em; }
    .subtitle { max-width: 780px; color: var(--muted); font-size: 18px; line-height: 1.6; }

    .motion-box { margin-top: 30px; display: grid; grid-template-columns: 1fr auto; gap: 14px; }
    input {
      width: 100%;
      border: 1px solid rgba(215, 174, 84, 0.34);
      border-radius: 18px;
      padding: 18px 20px;
      color: var(--text);
      background: rgba(4, 4, 7, 0.66);
      outline: none;
      font-size: 16px;
      box-shadow: inset 0 0 0 1px rgba(255,255,255,.02);
    }
    input:focus { border-color: var(--gold-bright); box-shadow: 0 0 0 4px rgba(215, 174, 84, 0.11); }

    button {
      border: 0;
      border-radius: 18px;
      padding: 0 26px;
      color: #17100a;
      font-weight: 900;
      font-size: 15px;
      cursor: pointer;
      background: linear-gradient(135deg, var(--gold-bright), var(--gold));
      box-shadow: 0 16px 34px rgba(215, 174, 84, .18);
    }
    button:disabled { cursor: wait; opacity: .65; }

    .status {
      min-height: 28px;
      margin-top: 20px;
      color: var(--gold-bright);
      font-weight: 800;
    }

    .error {
      display: none;
      margin-top: 18px;
      padding: 14px 16px;
      border-radius: 16px;
      border: 1px solid rgba(217, 95, 95, 0.42);
      background: rgba(217, 95, 95, 0.13);
      color: #ffd6d6;
    }

    .timeline { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; margin-top: 28px; }
    .card {
      position: relative;
      border: 1px solid rgba(215, 174, 84, 0.22);
      border-radius: 24px;
      padding: 24px;
      min-height: 210px;
      background: var(--panel);
      box-shadow: 0 18px 50px rgba(0,0,0,.24);
      overflow: hidden;
    }
    .card:before { content: ""; position: absolute; inset: 0 0 auto 0; height: 4px; background: linear-gradient(90deg, transparent, var(--gold), transparent); opacity: .75; }
    .card.pro:before { background: linear-gradient(90deg, transparent, var(--blue), transparent); }
    .card.con:before { background: linear-gradient(90deg, transparent, var(--red), transparent); }
    .card.judge { grid-column: 1 / -1; background: linear-gradient(145deg, rgba(42, 35, 43, .94), rgba(13, 12, 17, .94)); }

    .meta { display: flex; justify-content: space-between; gap: 14px; align-items: start; margin-bottom: 14px; }
    .label { font-size: 12px; letter-spacing: .17em; text-transform: uppercase; color: var(--gold-bright); font-weight: 900; }
    .model { color: var(--muted); font-size: 12px; text-align: right; }
    .content { color: #f7f1e8; line-height: 1.65; white-space: pre-wrap; }
    .placeholder { color: rgba(184,172,154,.55); font-style: italic; }

    .scores { display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; margin: 12px 0 18px; }
    .score-box { border: 1px solid rgba(255,255,255,.1); border-radius: 18px; padding: 16px; background: rgba(255,255,255,.04); }
    .score-title { color: var(--muted); font-size: 13px; }
    .score { font-size: 34px; font-weight: 950; margin-top: 4px; }
    .winner { display: inline-block; margin-bottom: 10px; border: 1px solid rgba(255,211,122,.42); color: var(--gold-bright); border-radius: 999px; padding: 8px 12px; font-weight: 900; background: rgba(215,174,84,.1); }

    @media (max-width: 760px) {
      .hero { padding: 28px; }
      .motion-box { grid-template-columns: 1fr; }
      button { height: 56px; }
      .timeline { grid-template-columns: 1fr; }
      .card.judge { grid-column: auto; }
      .scores { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <main class="wrap">
    <section class="hero">
      <div class="eyebrow">Multi-Agent Courtroom</div>
      <h1>Debate Arena</h1>
      <p class="subtitle">Enter a motion. Pro and Con argue from different models with live web-search evidence, then a neutral Judge scores the clash and declares a winner.</p>
      <form id="debate-form" class="motion-box">
        <input id="motion" name="motion" value="AI will do more good than harm for humanity" placeholder="e.g. AI will do more good than harm for humanity" required />
        <button id="start" type="submit">Start the Debate</button>
      </form>
      <div id="status" class="status"></div>
      <div id="error" class="error"></div>
    </section>

    <section class="timeline" id="results">
      <article class="card pro"><div class="meta"><div class="label">Pro Opening</div><div class="model" id="pro-opening-model"></div></div><div class="content placeholder" id="pro-opening">Awaiting opening argument...</div></article>
      <article class="card con"><div class="meta"><div class="label">Con Opening</div><div class="model" id="con-opening-model"></div></div><div class="content placeholder" id="con-opening">Awaiting opposition...</div></article>
      <article class="card pro"><div class="meta"><div class="label">Pro Rebuttal</div><div class="model" id="pro-rebuttal-model"></div></div><div class="content placeholder" id="pro-rebuttal">Awaiting rebuttal...</div></article>
      <article class="card con"><div class="meta"><div class="label">Con Final Rebuttal</div><div class="model" id="con-rebuttal-model"></div></div><div class="content placeholder" id="con-rebuttal">Awaiting final rebuttal...</div></article>
      <article class="card judge"><div class="meta"><div class="label">Judge's Verdict</div><div class="model" id="judge-model"></div></div><div id="verdict" class="content placeholder">Awaiting deliberation...</div></article>
    </section>
  </main>

  <script>
    const form = document.getElementById('debate-form');
    const button = document.getElementById('start');
    const statusLine = document.getElementById('status');
    const errorBox = document.getElementById('error');
    const statuses = [
      'Pro is building its case...',
      'Con is firing back...',
      'Pro is sharpening the rebuttal...',
      'Con is landing the final counter...',
      'Judge is deliberating...'
    ];

    function setText(id, text) {
      const el = document.getElementById(id);
      el.textContent = text || '';
      el.classList.toggle('placeholder', !text);
    }

    function resetCards() {
      setText('pro-opening', 'Awaiting opening argument...');
      setText('con-opening', 'Awaiting opposition...');
      setText('pro-rebuttal', 'Awaiting rebuttal...');
      setText('con-rebuttal', 'Awaiting final rebuttal...');
      document.getElementById('verdict').innerHTML = 'Awaiting deliberation...';
      document.getElementById('verdict').classList.add('placeholder');
      ['pro-opening-model','con-opening-model','pro-rebuttal-model','con-rebuttal-model','judge-model'].forEach(id => document.getElementById(id).textContent = '');
    }

    function modelLabel(agent) {
      return `${agent.role_label} · ${agent.model.provider}/${agent.model.name}`;
    }

    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      resetCards();
      errorBox.style.display = 'none';
      button.disabled = true;
      let index = 0;
      statusLine.textContent = statuses[index];
      const statusTimer = setInterval(() => {
        index = Math.min(index + 1, statuses.length - 1);
        statusLine.textContent = statuses[index];
      }, 4500);

      try {
        const response = await fetch('/api/debate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ motion: document.getElementById('motion').value })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'The debate failed.');

        document.getElementById('pro-opening-model').textContent = modelLabel(data.agents.pro);
        document.getElementById('pro-rebuttal-model').textContent = modelLabel(data.agents.pro);
        document.getElementById('con-opening-model').textContent = modelLabel(data.agents.con);
        document.getElementById('con-rebuttal-model').textContent = modelLabel(data.agents.con);
        document.getElementById('judge-model').textContent = modelLabel(data.agents.judge);

        setText('pro-opening', data.pro_opening);
        setText('con-opening', data.con_opening);
        setText('pro-rebuttal', data.pro_rebuttal);
        setText('con-rebuttal', data.con_rebuttal);

        const verdict = data.judge_verdict || {};
        document.getElementById('verdict').classList.remove('placeholder');
        document.getElementById('verdict').innerHTML = `
          <div class="winner">Winner: ${verdict.winner || 'Undeclared'}</div>
          <div class="scores">
            <div class="score-box"><div class="score-title">Pro Score</div><div class="score">${verdict.pro_score ?? '—'}<small>/10</small></div></div>
            <div class="score-box"><div class="score-title">Con Score</div><div class="score">${verdict.con_score ?? '—'}<small>/10</small></div></div>
          </div>
          <div>${verdict.reasoning || data.judge_verdict_raw || ''}</div>`;
        statusLine.textContent = 'Debate complete. Verdict entered into the record.';
      } catch (err) {
        errorBox.textContent = err.message;
        errorBox.style.display = 'block';
        statusLine.textContent = 'The arena hit an error.';
      } finally {
        clearInterval(statusTimer);
        button.disabled = false;
      }
    });
  </script>
</body>
</html>
"""


def get_api_key() -> str:
    api_key = os.environ.get("BACKBOARD_API_KEY")
    if not api_key:
        raise RuntimeError("BACKBOARD_API_KEY is not set. Export it before starting a debate.")
    return api_key


def extract_id(obj: Any) -> str:
    if isinstance(obj, dict):
        value = obj.get("assistant_id") or obj.get("assistantId") or ""
    else:
        value = getattr(obj, "assistant_id", None) or getattr(obj, "assistantId", "")
    return str(value) if value else ""


def extract_content(obj: Any) -> str:
    if isinstance(obj, dict):
        return (obj.get("content") or obj.get("message") or "").strip()
    return (getattr(obj, "content", None) or getattr(obj, "message", "") or "").strip()


def extract_thread_id(obj: Any) -> str:
    if isinstance(obj, dict):
        value = obj.get("thread_id") or obj.get("threadId") or ""
    else:
        value = getattr(obj, "thread_id", None) or getattr(obj, "threadId", "")
    return str(value) if value else ""


async def with_retry(label: str, fn: Callable[[], Coroutine[Any, Any, Any]]) -> Any:
    last_error = None
    for attempt in range(2):
        try:
            return await fn()
        except Exception as exc:  # retry once, then surface readable error
            last_error = exc
            if attempt == 0:
                await asyncio.sleep(0.8)
    raise RuntimeError(f"{label} failed after one retry: {last_error}")


def load_agents_file() -> dict[str, Any]:
    if not AGENTS_FILE.exists():
        return {}
    try:
        return json.loads(AGENTS_FILE.read_text())
    except json.JSONDecodeError:
        return {}


async def ensure_agents(client: BackboardClient) -> dict[str, Any]:
    saved = load_agents_file()
    changed = False

    for key, config in AGENT_CONFIG.items():
        assistant_id = saved.get(key, {}).get("assistant_id")
        if assistant_id:
            try:
                await client.get_assistant(assistant_id)
            except Exception:
                assistant_id = None

        if not assistant_id:
            assistant = await with_retry(
                f"Creating {config['role_label']} assistant",
                lambda config=config: client.create_assistant(
                    name=config["name"],
                    system_prompt=config["system_prompt"],
                ),
            )
            assistant_id = extract_id(assistant)
            if not assistant_id:
                raise RuntimeError(f"Backboard did not return an assistant id for {config['role_label']}.")
            changed = True

        agent_record = {
            "assistant_id": assistant_id,
            "name": config["name"],
            "role_label": config["role_label"],
            "model": config["model"],
        }
        if saved.get(key) != agent_record:
            changed = True
        saved[key] = agent_record

    if changed or not AGENTS_FILE.exists():
        AGENTS_FILE.write_text(json.dumps(saved, indent=2) + "\n")

    return saved


async def send_agent_message(
    client: BackboardClient,
    *,
    label: str,
    content: str,
    assistant_id: str,
    model: dict[str, str],
    thread_id: str | None = None,
    web_search: str = "off",
    json_output: bool = False,
) -> Any:
    kwargs = {
        "assistant_id": assistant_id,
        "llm_provider": model["provider"],
        "model_name": model["name"],
        "web_search": web_search,
        "json_output": json_output,
    }
    if thread_id:
        kwargs["thread_id"] = thread_id

    async def send_and_check() -> Any:
        response = await client.send_message(content, **kwargs)
        response_content = extract_content(response)
        if response_content.lower().startswith("llm error:"):
            raise RuntimeError(response_content[:600])
        return response

    return await with_retry(label, send_and_check)


def parse_verdict(raw: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            parsed = json.loads(raw[start : end + 1])
        else:
            return {"pro_score": None, "con_score": None, "winner": "Undeclared", "reasoning": raw}

    return {
        "pro_score": parsed.get("pro_score") or parsed.get("pro") or parsed.get("proScore"),
        "con_score": parsed.get("con_score") or parsed.get("con") or parsed.get("conScore"),
        "winner": parsed.get("winner") or "Undeclared",
        "reasoning": parsed.get("reasoning") or parsed.get("reason") or "",
    }


async def run_debate(motion: str) -> dict[str, Any]:
    client = BackboardClient(api_key=get_api_key(), timeout=120)
    agents = await ensure_agents(client)

    pro_opening_response = await send_agent_message(
        client,
        label="Pro opening",
        assistant_id=agents["pro"]["assistant_id"],
        model=PRO_MODEL,
        web_search="Auto",
        content=(
            f"Motion: {motion}\n\n"
            "Write a 100-150 word opening argument FOR the motion. Include concrete facts and source names. "
            "Stay firmly affirmative and do not concede."
        ),
    )
    pro_thread_id = extract_thread_id(pro_opening_response)
    pro_opening = extract_content(pro_opening_response)

    con_opening_response = await send_agent_message(
        client,
        label="Con opening",
        assistant_id=agents["con"]["assistant_id"],
        model=CON_MODEL,
        web_search="Auto",
        content=(
            f"Motion: {motion}\n\nPro opening:\n{pro_opening}\n\n"
            "Write a 100-150 word opening argument AGAINST the motion. Include concrete facts and source names. "
            "Directly rebut at least one of Pro's points. Stay firmly negative and do not concede."
        ),
    )
    con_thread_id = extract_thread_id(con_opening_response)
    con_opening = extract_content(con_opening_response)

    pro_rebuttal_response = await send_agent_message(
        client,
        label="Pro rebuttal",
        assistant_id=agents["pro"]["assistant_id"],
        model=PRO_MODEL,
        thread_id=pro_thread_id,
        web_search="Auto",
        content=(
            f"Con opening:\n{con_opening}\n\n"
            "Write a 100-150 word rebuttal FOR the motion. Directly counter Con's strongest point, "
            "use evidence/source names where helpful, and do not concede."
        ),
    )
    pro_rebuttal = extract_content(pro_rebuttal_response)

    con_rebuttal_response = await send_agent_message(
        client,
        label="Con final rebuttal",
        assistant_id=agents["con"]["assistant_id"],
        model=CON_MODEL,
        thread_id=con_thread_id,
        web_search="Auto",
        content=(
            f"Pro rebuttal:\n{pro_rebuttal}\n\n"
            "Write a 100-150 word final rebuttal AGAINST the motion. Directly counter Pro's strongest point, "
            "use evidence/source names where helpful, and do not concede."
        ),
    )
    con_rebuttal = extract_content(con_rebuttal_response)

    transcript = (
        f"Motion: {motion}\n\n"
        f"Pro Opening:\n{pro_opening}\n\n"
        f"Con Opening:\n{con_opening}\n\n"
        f"Pro Rebuttal:\n{pro_rebuttal}\n\n"
        f"Con Final Rebuttal:\n{con_rebuttal}"
    )
    judge_response = await send_agent_message(
        client,
        label="Judge verdict",
        assistant_id=agents["judge"]["assistant_id"],
        model=JUDGE_MODEL,
        json_output=True,
        content=(
            "Evaluate only this debate transcript. Return strict JSON with exactly these keys: "
            "pro_score, con_score, winner, reasoning. Scores must be out of 10. Reasoning must be 2-3 sentences.\n\n"
            f"{transcript}"
        ),
    )
    judge_raw = extract_content(judge_response)

    return {
        "motion": motion,
        "pro_opening": pro_opening,
        "con_opening": con_opening,
        "pro_rebuttal": pro_rebuttal,
        "con_rebuttal": con_rebuttal,
        "judge_verdict": parse_verdict(judge_raw),
        "judge_verdict_raw": judge_raw,
        "agents": agents,
    }


@app.get("/")
def index():
    return render_template_string(PAGE)


@app.post("/api/debate")
def debate():
    payload = request.get_json(silent=True) or {}
    motion = (payload.get("motion") or "").strip()
    if not motion:
        return jsonify({"error": "Please enter a debate motion."}), 400

    try:
        result = asyncio.run(run_debate(motion))
        return jsonify(result)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=True)
