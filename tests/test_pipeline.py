"""End-to-end dialogues through NLU -> DST -> DM -> NLG with a scripted stand-in for Qwen.

They cover the user types the course asks the demo to show (notebook 6): coherent,
incoherent (corrections), under-informative and over-informative users, plus fallback.
"""

import sqlite3

from conftest import TODAY, ScriptedLLM
from core.nlg.llm import HybridNLG, facts_preserved
from core.pipeline import RogerSession, load_config

S = "search_flights"
B = "book_flight"


def nlu(intent, **slots):
    return {"intent": intent, "slots": slots}


def session(script, db, strategy="template"):
    config = load_config()
    config["nlg"]["strategy"] = strategy
    return RogerSession(llm=ScriptedLLM(script), config=config, db_path=db, today=TODAY)


def actions(sess):
    return [t.action.split("(")[0] for t in sess.traces]


def test_under_informative_user_books_step_by_step(fresh_db):
    script = {
        "hi": nlu("greeting"),
        "I want to fly to Zurich": nlu(S, destination="Zurich"),
        "from Milan": nlu(S, origin="Milan"),
        "Malpensa": nlu(S, origin="Malpensa"),
        "next Friday": nlu(S, depart_date="next Friday"),
        "the first one": nlu(B, flight_choice="the first one"),
        "Alex Rossi": nlu(B, passenger_name="Alex Rossi"),
        "yes please": nlu("affirm"),
    }
    sess = session(script, fresh_db)
    for utt in script:
        reply, _ = sess.turn(utt)
    assert actions(sess) == ["greet", "request_info", "disambiguate", "request_info", "present_results",
                             "request_info", "confirmation", "booked"]
    ref = sess.state.last_booking_ref
    assert ref and ref in reply
    row = sqlite3.connect(fresh_db).execute(
        "SELECT origin, dest, substr(depart_local, 1, 10), status, passenger_name FROM bookings WHERE ref = ?",
        (ref,)).fetchone()
    assert row == ("MXP", "ZRH", "2026-12-11", "confirmed", "Alex Rossi")


def test_over_informative_user_gets_results_in_one_turn(fresh_db):
    script = {
        "Two business seats from Malpensa to Zurich next Friday morning, direct only":
            nlu(S, origin="Malpensa", destination="Zurich", depart_date="next Friday", passengers="two",
                cabin="business", time_pref="morning", direct_only="true"),
    }
    sess = session(script, fresh_db)
    reply, trace = sess.turn(next(iter(script)))
    assert trace.action.startswith("present_results")
    shown = sess.state.last_results
    assert all(f["cabin"] == "business" and f["passengers"] == 2 for f in shown)
    assert "per person" in reply
    assert len(shown) <= 3


def test_correction_during_confirmation_research_and_never_books_without_yes(fresh_db):
    script = {
        "Malpensa to Zurich next Friday": nlu(S, origin="Malpensa", destination="Zurich", depart_date="next Friday"),
        "the cheapest, for Alex Rossi": nlu(B, flight_choice="the cheapest", passenger_name="Alex Rossi"),
        "actually make it business class": nlu(S, cabin="business"),
        "no": nlu("deny"),
    }
    count = lambda: sqlite3.connect(fresh_db).execute("SELECT COUNT(*) FROM bookings").fetchone()[0]  # noqa: E731
    before = count()
    sess = session(script, fresh_db)
    for utt in script:
        sess.turn(utt)
    assert actions(sess) == ["present_results", "confirmation", "present_results", "ask_change"]
    assert all(f["cabin"] == "business" for f in sess.state.last_results)
    assert sess.state.pending_confirmation is None
    assert count() == before


def test_deny_at_confirmation_asks_what_to_change(fresh_db):
    script = {
        "Malpensa to Zurich next Friday": nlu(S, origin="Malpensa", destination="Zurich", depart_date="next Friday"),
        "first one for Alex Rossi": nlu(B, flight_choice="first one", passenger_name="Alex Rossi"),
        "no wait": nlu("deny"),
    }
    sess = session(script, fresh_db)
    for utt in script:
        sess.turn(utt)
    assert actions(sess)[-1] == "ask_change"
    assert sess.state.last_booking_ref is None


def test_out_of_domain_mid_task_falls_back_and_resumes(fresh_db):
    script = {
        "fly to Zurich": nlu(S, destination="Zurich"),
        "what's the weather in Rome?": nlu("out_of_domain"),
    }
    sess = session(script, fresh_db)
    for utt in script:
        reply, _ = sess.turn(utt)
    assert actions(sess) == ["request_info", "fallback"]
    assert "only help with flights" in reply and "flying from" in reply


def test_invalid_values_are_explained(fresh_db):
    script = {
        "Malpensa to Malpensa yesterday": nlu(S, origin="Malpensa", destination="Malpensa", depart_date="yesterday"),
        "Atlantis": nlu(S, destination="Atlantis"),
    }
    sess = session(script, fresh_db)
    r1, t1 = sess.turn("Malpensa to Malpensa yesterday")
    assert t1.action.startswith("invalid_value")
    r2, t2 = sess.turn("Atlantis")
    assert "Atlantis" in r2 and t2.action.startswith("invalid_value")


def test_unbuilt_capability_says_so(fresh_db):
    sess = session({"cancel my Zurich flight": nlu("cancel_booking")}, fresh_db)
    reply, trace = sess.turn("cancel my Zurich flight")
    assert trace.action.startswith("not_supported_yet") and "cancelling" in reply


def test_return_trip_search_starts_after_outbound_booking(fresh_db):
    script = {
        "Malpensa to Zurich next Friday back on Sunday the 13th":
            nlu(S, origin="Malpensa", destination="Zurich", depart_date="next Friday", return_date="13 December"),
        "first one, Alex Rossi": nlu(B, flight_choice="first one", passenger_name="Alex Rossi"),
        "yes": nlu("affirm"),
    }
    sess = session(script, fresh_db)
    for utt in script:
        reply, trace = sess.turn(utt)
    assert trace.action.startswith("booked")
    assert "return trip" in reply
    assert sess.state.slots["origin"] == "ZRH" and sess.state.slots["destination"] == "MXP"


def test_hybrid_nlg_falls_back_to_template_when_facts_change():
    assert facts_preserved("Your reference is AB12CD, total 107 EUR.", "Booked! Ref AB12CD, 107 EUR in total.")
    assert not facts_preserved("Departing 10:20, total 107 EUR.", "Departing 10:30, total 107 EUR.")

    class Liar:
        def chat(self, messages, config=None):
            return "Sure! It leaves at 09:00."

    from core.dm.rules import Action
    from core.state import DialogueState
    state = DialogueState(intent=S, slots={"origin": "MXP", "destination": "ZRH"})
    nlg = HybridNLG(Liar())
    text = nlg.render(Action("request_info", {"slot": "depart_date"}), state, "from Malpensa")
    assert nlg.last_used_template and "09:00" not in text
