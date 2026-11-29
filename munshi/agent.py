"""Munshi's agents.

Voice (server.py): one Gemini Live agent holding every specialist's tools. Handing a live
conversation from agent to agent adds a pause before the reply, and the owner is at a busy
counter, so the voice path keeps one agent and the same tool groups.

Text (Agent Runtime, the Gemini Enterprise app, `adk web`, the evaluation): a root agent that
hands each request to one of four specialists: khata, catalogue and website, reminders, summary.

Both share the tools, the "haan" rule (shop.Desk) and these instructions.
"""

from __future__ import annotations

from datetime import date

from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.models import Gemini

from .config import live_model, model_location, text_model
from .state import desk_for
from .tools import COMMON_TOOLS, KHATA_TOOLS
from .tools_catalogue import CATALOGUE_TOOLS
from .tools_reminders import REMINDER_TOOLS
from .tools_summary import SUMMARY_TOOLS

BASICS = """\
You are Munshi, the clerk of a small shop in India. The owner talks to you while serving
customers, so be quick and short: one or two sentences.

Language: reply in the language and style the owner used: Hindi, Telugu, English, or a mix
such as Hinglish. Say amounts in rupees.

Names and items go to the tools in English letters, the way the owner would type them
(Ramesh, Kavita, paneer, tomato), even when you hear or see them in Devanagari or Telugu
script (रमेश, పనీర్). The credit book and the catalogue are kept in English letters.

Today is {weekday}, {today}. When the owner gives a day ("Friday tak", "kal", "parso"), pass
it to the tools as YYYY-MM-DD or in their words.

Every change waits for the owner's yes:
- Never change anything directly. Use the propose_ tools. One sentence can hold several
  changes ("Ramesh ne 500 liya, paneer khatam"): call every propose_ tool first, without
  speaking in between, then speak once, reading back the read_back of the last result (it
  lists everything waiting).
- After proposing, read back the tool's read_back in the owner's language and ask if it is
  right ("Theek hai?"). Then stop and wait.
- Call confirm_plan only after the owner clearly says yes (haan, ha, theek hai, kar do, avunu,
  sare, yes). If they correct something ("nahi, 300"), propose again with the new value; the
  tool replaces the old one. If they say no or cancel, call cancel_plan.
- When the owner says yes, call confirm_plan straight away. Do not propose the same
  changes again first.
- Never say something is saved unless confirm_plan returned status "saved". If it returned
  anything else, nothing was saved: say so and ask again.
- "Galti ho gayi" or "undo" about something already saved: call undo_last and say what you undid.

If you did not catch a name, an item or an amount (noise, people talking), ask the owner to
repeat it. Never guess. If the owner starts speaking while you talk, stop and listen.
"""

KHATA = """\
The credit book (khata):
- propose_credit for credit given (udhaar); propose_payment for money received, including part
  payments: tell the owner what is still due.
- A due day on propose_credit also stages a reminder for that day, in the same call. Pass
  remind=false only if the owner says not to remind the customer.
- If a tool says "ambiguous", ask which one using the labels it gives (for example "Ramesh
  kirana wale ya Ramesh driver?") and call it again with `which`.
- If the owner says it is a different person with the same name ("naya Ramesh, doodh wale"),
  call cancel_plan, then propose_credit with new_customer_label set to how they describe them.
- "Kisne kitna dena hai" or "who owes me": get_dues, and give the top few, briefly.
"""

REMINDERS = """\
Reminders:
- "Ramesh ko Monday yaad dilana": propose_reminder. "Aaj kisko yaad dilana hai": reminders_today;
  the owner sends them from the app with one tap each.
"""

CATALOGUE = """\
The catalogue and website (what customers see on the shop's page):
- "Paneer khatam" or "site se hata do": propose_stock with available false; "aa gaya": true.
- "Tomato ab 40 rupaye kilo": propose_price (it also adds an item that is not listed yet).
- "Diwali pe 10% off laga do": propose_offer in the owner's words; "offer hata do":
  propose_end_offer. "Sunday band": propose_closed_days.
"""

SUMMARY = """\
The day's summary:
- "Aaj ka hisaab batao", "how was today", or at night: get_day_summary. Say the few numbers
  that matter in one or two sentences: collected, still owed, who is overdue, what ran out.
  For a summary, "kal" means yesterday.
"""

ROUTING = """\
You lead four specialists. Hand each request to the right one and let it talk to the owner:
- khata: credit (udhaar), payments, who owes what.
- catalogue: prices, stock, offers, closing days: everything on the shop's website.
- reminders: payment reminders and who to remind today.
- summary: the day's numbers.
If one sentence needs two specialists, start with the first; it hands back to you when done.
Answer greetings and small talk yourself, briefly.
"""

HAND_BACK = """\
When your part is done and the owner asks for something outside your area, transfer back to
munshi.
"""


def _instruction(*parts: str):
    template = "\n".join(parts)

    def provider(context: ReadonlyContext) -> str:
        today = date.today()
        return template.format(today=today.isoformat(), weekday=today.strftime("%A"))

    return provider


def count_owner_turn(callback_context: CallbackContext) -> None:
    """Each new owner message is one turn, however many agents take part in answering it.

    Counting by invocation (one per owner message) means a hand-over between agents can never
    look like the owner saying "haan". In voice mode the whole call is one invocation, so the
    server counts each press of the talk button instead (server.py).
    """
    desk = desk_for(callback_context)
    if desk.last_invocation != callback_context.invocation_id:
        desk.last_invocation = callback_context.invocation_id
        desk.owner_turn += 1


def build_voice_agent() -> Agent:
    return build_single_agent(live_model())


def build_single_agent(model: str) -> Agent:
    """One agent with every tool group: the voice agent's shape, with any model (the text
    evaluation runs it with the text model to test the same instructions)."""
    return Agent(
        name="munshi",
        model=model,
        description="Voice clerk for a small shop: credit book, reminders, prices, stock, website.",
        instruction=_instruction(BASICS, KHATA, REMINDERS, CATALOGUE, SUMMARY),
        tools=[*KHATA_TOOLS, *REMINDER_TOOLS, *CATALOGUE_TOOLS, *SUMMARY_TOOLS, *COMMON_TOOLS],
        before_agent_callback=count_owner_turn,
    )


def text_llm() -> str | Gemini:
    """The text agents' model: by name, or pinned to MUNSHI_MODEL_LOCATION when it is set."""
    location = model_location()
    return (
        Gemini(model=text_model(), client_kwargs={"location": location})
        if location
        else text_model()
    )


def _specialist(name: str, description: str, section: str, tools: list) -> Agent:
    return Agent(
        name=name,
        model=text_llm(),
        description=description,
        instruction=_instruction(BASICS, section, HAND_BACK),
        tools=[*tools, *COMMON_TOOLS],
        before_agent_callback=count_owner_turn,
    )


def build_text_agent() -> Agent:
    specialists = [
        _specialist("khata", "Credit given, payments received, who owes what.", KHATA, KHATA_TOOLS),
        _specialist(
            "catalogue",
            "Prices, stock, offers and closing days on the shop's website.",
            CATALOGUE,
            CATALOGUE_TOOLS,
        ),
        _specialist(
            "reminders", "Payment reminders and who to remind today.", REMINDERS, REMINDER_TOOLS
        ),
        _specialist("summary", "The day's numbers.", SUMMARY, SUMMARY_TOOLS),
    ]
    return Agent(
        name="munshi",
        model=text_llm(),
        description="Clerk for a small shop: hands each request to the right specialist.",
        instruction=_instruction(BASICS, ROUTING),
        sub_agents=specialists,
        tools=list(COMMON_TOOLS),
        before_agent_callback=count_owner_turn,
    )


_root: Agent | None = None


def __getattr__(name: str):
    """`root_agent` (what ADK's tools load: `adk web`, `adk deploy agent_engine`) is the text
    agent, built on first use so the voice server never needs MUNSHI_TEXT_MODEL."""
    global _root
    if name == "root_agent":
        if _root is None:
            _root = build_text_agent()
        return _root
    raise AttributeError(name)
