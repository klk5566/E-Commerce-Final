"""
cold_start.py — Cold Start Handler
Detects new users and manages a 3-question onboarding flow to bootstrap
their preference profile before any behaviour data exists.

Flow:
  1. Agent calls `needs_cold_start(username)` → True if new user
  2. Agent returns the first question as a special "cold_start" type response
  3. User answers → `process_cold_start_answer()` saves prefs & advances state
  4. After 3 answers, profile is bootstrapped and normal recs begin
"""

import json
import os
import sqlite3

MEMORY_FILE    = "user_memory.json"
CS_STATE_FILE  = "cold_start_state.json"   # tracks per-user onboarding progress
DB             = "database.db"

# ─────────────────────────────────────────────────────────────────────────────
#  THE 3 ONBOARDING QUESTIONS
# ─────────────────────────────────────────────────────────────────────────────

QUESTIONS = [
    {
        "id":       "gender",
        "question": "Welcome! To personalise your experience, quick question —\n**Who are you shopping for?**",
        "options":  ["👩 Women", "👨 Men", "👧 Kids", "🛍️ Everyone"],
        "key":      "gender",
        "map":      {"👩 Women": "women", "👨 Men": "men",
                     "👧 Kids": "kids",  "🛍️ Everyone": None},
    },
    {
        "id":       "style",
        "question": "What's your go-to style vibe?",
        "options":  ["😎 Casual everyday", "💼 Smart & formal",
                     "🎉 Party & festive",  "🏃 Sports & active"],
        "key":      "style",
        "map":      {"😎 Casual everyday":  "casual",
                     "💼 Smart & formal":   "formal",
                     "🎉 Party & festive":  "festive",
                     "🏃 Sports & active":  "sports"},
    },
    {
        "id":       "budget",
        "question": "What's your usual budget per item?",
        "options":  ["💸 Under ₹300", "💰 ₹300–₹600",
                     "💎 ₹600–₹1000",  "🏷️ No limit"],
        "key":      "max_price",
        "map":      {"💸 Under ₹300":   300,
                     "💰 ₹300–₹600":    600,
                     "💎 ₹600–₹1000":  1000,
                     "🏷️ No limit":     None},
    },
]

TOTAL_QUESTIONS = len(QUESTIONS)


# ─────────────────────────────────────────────────────────────────────────────
#  STATE HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _load_cs_state() -> dict:
    try:
        with open(CS_STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def _save_cs_state(data: dict):
    try:
        with open(CS_STATE_FILE, "w") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def _load_memory() -> dict:
    try:
        with open(MEMORY_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def _save_memory(data: dict):
    try:
        with open(MEMORY_FILE, "w") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def _get_behaviour_count(username: str) -> int:
    try:
        conn = sqlite3.connect(DB)
        cur  = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM behaviour WHERE user=?", (username,))
        count = cur.fetchone()[0]
        conn.close()
        return count
    except Exception:
        return 0


# ─────────────────────────────────────────────────────────────────────────────
#  PUBLIC API
# ─────────────────────────────────────────────────────────────────────────────

def needs_cold_start(username: str) -> bool:
    """
    Returns True if this user has no behaviour data AND
    hasn't completed or started the cold-start flow yet.
    """
    if username == "guest":
        return False

    behaviour_count = _get_behaviour_count(username)
    if behaviour_count > 0:
        return False

    # Check memory — if they already have preferences, skip
    memory = _load_memory().get(username, {})
    if memory.get("cold_start_done"):
        return False

    return True


def get_current_question(username: str) -> dict | None:
    """
    Returns the current unanswered question for this user,
    or None if onboarding is complete.
    """
    state = _load_cs_state().get(username, {})
    step  = state.get("step", 0)

    if step >= TOTAL_QUESTIONS:
        return None

    return QUESTIONS[step]


def is_in_cold_start(username: str) -> bool:
    """True if this user is mid-onboarding (started but not finished)."""
    state = _load_cs_state().get(username, {})
    step  = state.get("step", 0)
    return 0 < step < TOTAL_QUESTIONS


def start_cold_start(username: str) -> dict:
    """
    Initialises the onboarding flow and returns the first question payload.
    """
    state = _load_cs_state()
    state[username] = {"step": 0, "answers": {}}
    _save_cs_state(state)

    q = QUESTIONS[0]
    return _question_payload(q, step=0)


def process_cold_start_answer(username: str, answer_text: str) -> dict:
    """
    Processes the user's answer to the current question.
    Returns:
      - next question payload  (if more questions remain)
      - completion payload     (if onboarding is done)
      - None                   (if user is not in cold start flow)
    """
    state   = _load_cs_state()
    u_state = state.get(username)

    if not u_state:
        return None

    step = u_state.get("step", 0)
    if step >= TOTAL_QUESTIONS:
        return None

    q = QUESTIONS[step]

    # Match the answer to one of the options (exact or substring)
    matched_option = None
    for opt in q["options"]:
        if answer_text.strip() == opt or answer_text.strip() in opt or opt in answer_text.strip():
            matched_option = opt
            break

    # Fallback: use the first option if nothing matched
    if matched_option is None:
        matched_option = q["options"][0]

    mapped_value = q["map"].get(matched_option)

    # Save to answers
    u_state["answers"][q["key"]] = mapped_value
    u_state["step"] = step + 1
    state[username] = u_state
    _save_cs_state(state)

    # ── If done ──────────────────────────────────────────────────────────────
    if u_state["step"] >= TOTAL_QUESTIONS:
        _commit_answers_to_memory(username, u_state["answers"])
        return _completion_payload(username, u_state["answers"])

    # ── Next question ─────────────────────────────────────────────────────────
    next_q = QUESTIONS[u_state["step"]]
    return _question_payload(next_q, step=u_state["step"])


def mark_cold_start_done(username: str):
    """Mark onboarding complete in memory."""
    memory = _load_memory()
    mem    = memory.setdefault(username, {})
    mem["cold_start_done"] = True
    _save_memory(memory)


# ─────────────────────────────────────────────────────────────────────────────
#  INTERNAL
# ─────────────────────────────────────────────────────────────────────────────

def _commit_answers_to_memory(username: str, answers: dict):
    """Write onboarding answers into user_memory.json."""
    memory = _load_memory()
    mem    = memory.setdefault(username, {})

    if answers.get("gender"):
        mem["gender"] = answers["gender"]
    if answers.get("style"):
        mem["style"] = answers["style"]
    if answers.get("max_price"):
        mem["max_price"] = answers["max_price"]

    mem["cold_start_done"] = True
    _save_memory(memory)


def _question_payload(q: dict, step: int) -> dict:
    """Returns the agent response dict for a cold-start question."""
    progress  = step + 1
    progress_bar = "●" * progress + "○" * (TOTAL_QUESTIONS - progress)

    return {
        "type":          "cold_start_question",
        "step":          step,
        "total":         TOTAL_QUESTIONS,
        "progress_bar":  progress_bar,
        "question":      q["question"],
        "options":       q["options"],
        "question_id":   q["id"],
    }


def _completion_payload(username: str, answers: dict) -> dict:
    """Returns the completion message with bootstrapped profile summary."""
    parts = []
    if answers.get("gender"):
        parts.append(f"shopping for **{answers['gender']}**")
    if answers.get("style"):
        parts.append(f"**{answers['style']}** style")
    if answers.get("max_price"):
        parts.append(f"budget up to **₹{answers['max_price']}**")

    summary = ", ".join(parts) if parts else "your preferences"

    return {
        "type":    "cold_start_done",
        "message": (
            f"✅ Perfect! I've noted {summary}.\n\n"
            f"Your personalised feed is ready — I'll explain *why* I recommend "
            f"each product so you're always in control. Let's shop! 🛍️"
        ),
        "answers": answers,
    }