"""Template NLG (notebook 4): deterministic, fact-safe replies for every DM action.

Templates add grounding ("Milan to Zurich on Fri 11 Dec") and conversational
markers ("Great!", "Last step") as notebook 6 recommends. The LLM/hybrid NLG
rewords these texts but must keep every fact they contain.
"""

from __future__ import annotations

from datetime import date, datetime
from core.dm.rules import Action
from core.state import DialogueState
from core.tools.airports import get_airport

CAPABILITIES = (
    "I'm Roger, your flight assistant. I can find and book flights for you. "
    "Soon I'll also be able to change or cancel bookings, answer questions about your past flights, "
    "tell you about airports and plan your sleep to beat jet-lag."
)

QUESTIONS = {
    "destination": "Where would you like to fly to?",
    "origin": "Where will you be flying from?",
    "depart_date": "What date would you like to leave?",
    "passenger_name": "Last step: what's the full name of the passenger?",
}

SLOT_LABEL = {
    "origin": "departure airport", "destination": "destination", "depart_date": "departure date",
    "return_date": "return date", "passengers": "number of passengers", "cabin": "cabin",
    "time_pref": "time of day", "max_price": "budget", "direct_only": "direct-flight preference",
    "flight_choice": "flight", "passenger_name": "passenger name",
}

NOT_SUPPORTED = {
    "modify_booking": "changing a booking",
    "cancel_booking": "cancelling a booking",
    "list_bookings": "listing your bookings",
    "history_question": "questions about your flight history",
    "airport_info": "airport information",
    "jetlag_plan": "jet-lag planning",
}


def place(code: str | None) -> str:
    if not code:
        return "?"
    a = get_airport(code)
    return f"{a.city} ({a.iata})" if a else code


def day_label(d: date | str) -> str:
    if isinstance(d, str):
        d = date.fromisoformat(d[:10])
    return d.strftime("%a %-d %b")


def hhmm(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%H:%M")


def eur(x: float) -> str:
    return f"{x:,.0f} EUR" if x >= 100 else f"{x:,.2f} EUR"


def duration(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def flight_line(i: int, f: dict) -> str:
    stops = "direct" if not f.get("via") else f"1 stop in {get_airport(f['via']).city}"
    arr_day = ""
    if f["arrive_local"][:10] != f["depart_local"][:10]:
        arr_day = " (+1)" if (date.fromisoformat(f["arrive_local"][:10]) - date.fromisoformat(f["depart_local"][:10])).days == 1 else f" ({day_label(f['arrive_local'])})"
    price = eur(f["price_per_person_eur"]) + (" per person" if f["passengers"] > 1 else "")
    return (f"{i}. {hhmm(f['depart_local'])} → {hhmm(f['arrive_local'])}{arr_day}, "
            f"{f['airline']} {f['flight_no']}, {stops}, {duration(f['duration_min'])}, {price}")


def trip_summary(state: DialogueState) -> str:
    s = state.slots
    parts = [f"{place(s.get('origin'))} to {place(s.get('destination'))}"]
    if s.get("depart_date"):
        parts.append(f"on {day_label(s['depart_date'])}")
    return " ".join(parts)


def render(action: Action, state: DialogueState) -> str:
    name, args, data = action.name, action.args, action.data or {}

    if name == "greet":
        return "Hi, I'm Roger, your flight assistant. Where would you like to fly?"
    if name == "welcome":
        return "You're welcome! Anything else I can help you with?"
    if name == "goodbye":
        return "Have a great flight! Goodbye."
    if name == "capabilities":
        return CAPABILITIES + " Where would you like to go?"

    if name == "fallback":
        reason = args.get("reason")
        if reason == "nothing_to_confirm":
            text = "Sorry, I'm not sure what you're agreeing to. I can find and book flights for you."
        elif reason == "out_of_domain":
            text = "Sorry, I can only help with flights."
        else:
            text = "Sorry, I didn't quite get that. Could you rephrase?"
        resume = data.get("resume")
        if resume is not None and resume.name == "request_info":
            text += " " + QUESTIONS.get(resume.args["slot"], "")
        elif resume is not None:
            text += f" We were looking at flights from {trip_summary(state)}."
        return text.strip()

    if name == "not_supported_yet":
        what = NOT_SUPPORTED.get(args.get("intent"), "that")
        return f"I can't help with {what} yet, but it's coming soon. For now I can find and book flights."

    if name == "request_info":
        slot = args["slot"]
        if slot == "destination" and state.slots.get("origin"):
            return f"Sure, flying from {place(state.slots['origin'])}. Where would you like to go?"
        if slot == "origin" and state.slots.get("destination"):
            return f"Great, {place(state.slots['destination'])}! Where will you be flying from?"
        if slot == "depart_date":
            return f"Got it, {place(state.slots.get('origin'))} to {place(state.slots.get('destination'))}. What date would you like to leave?"
        if slot == "passenger_name" and (state.slots.get("passengers") or 1) > 1:
            return "Last step: what's the full name of the lead passenger?"
        if slot == "flight_choice":
            return "Which of these flights would you like? You can say the number, the flight number or the time."
        return QUESTIONS.get(slot, f"Could you tell me the {SLOT_LABEL.get(slot, slot)}?")

    if name == "disambiguate":
        options = data["options"]
        names = [f"{get_airport(c).name} ({c})" for c in options]
        listed = ", ".join(names[:-1]) + f" or {names[-1]}"
        city = get_airport(options[0]).city
        role = "from" if args["slot"] == "origin" else "to"
        return f"{city} has more than one airport. Would you like to fly {role} {listed}?"

    if name == "invalid_value":
        slot, reason, raw = args["slot"], args["reason"], data.get("raw")
        if reason == "unknown_airport":
            return f"Sorry, I don't know an airport for \"{raw}\". Could you give me a nearby city or the airport code?"
        if reason == "past_date":
            return "That date is in the past. Which upcoming date would you like?"
        if reason == "too_far":
            return "I can only search flights up to about 11 months ahead. Could you pick an earlier date?"
        if reason == "same_as_origin":
            return "The destination is the same as where you're flying from. Where would you like to go?"
        if reason == "before_departure":
            return "The return date is before the departure. When would you like to come back?"
        if reason == "no_match" and slot == "flight_choice":
            return "I couldn't match that to one of the flights shown. Could you say the number, like \"the first one\"?"
        if reason == "out_of_range" and slot == "passengers":
            return "I can book between 1 and 9 passengers at a time. How many are travelling?"
        return f"Sorry, I couldn't understand the {SLOT_LABEL.get(slot, slot)}. Could you say it another way?"

    if name == "present_results":
        options = data["options"]
        s = state.slots
        intro = f"Here are the best options from {trip_summary(state)}"
        pax = s.get("passengers") or 1
        cabin = s.get("cabin") or "economy"
        intro += f", {cabin}, {pax} passenger{'s' if pax > 1 else ''}:"
        lines = [flight_line(i + 1, f) for i, f in enumerate(options)]
        notes = []
        if data.get("relaxed"):
            dropped = ", ".join(SLOT_LABEL[k] for k in data["relaxed"])
            notes.append(f"There was nothing matching your {dropped}, so I relaxed it.")
        if data.get("total_found", 0) > len(options):
            notes.append(f"I found {data['total_found']} flights in total; these are the cheapest.")
        notes.append("Which one would you like to book?")
        return "\n".join([intro, *lines, "", " ".join(notes)])

    if name == "no_results":
        nearby = data.get("nearby") or []
        text = f"Sorry, there are no flights from {trip_summary(state)}."
        if nearby:
            alts = ", ".join(f"{day_label(n['date'])} (from {eur(n['cheapest_eur'])})" for n in nearby)
            text += f" I do have flights on {alts}. Would one of those dates work?"
        else:
            text += " Would you like to try another date or airport?"
        return text

    if name == "confirmation":
        f, who = data["flight"], data["passenger_name"]
        prefix = "Just to be sure before I book: " if data.get("reprompt") else "Great choice! "
        return (f"{prefix}{f['airline']} {f['flight_no']} from {place(f['origin'])} to {place(f['dest'])} "
                f"on {day_label(f['depart_local'])}, departing {hhmm(f['depart_local'])}, "
                f"{f['cabin']}, for {who}"
                f"{' and ' + str(f['passengers'] - 1) + ' more' if f['passengers'] > 1 else ''}. "
                f"The total is {eur(f['total_price_eur'])}. Shall I book it?")

    if name == "ask_change":
        return "No problem. What would you like to change: the flight, the date or the passenger name?"

    if name == "booked":
        b = data["booking"]
        text = (f"Done! You're booked on {b['airline']} {b['flight_no']} on {day_label(b['depart_local'])} "
                f"at {hhmm(b['depart_local'])}. Your booking reference is {b['ref']}.")
        follow = data.get("follow_up")
        if follow is not None:
            text += "\n\nNow for your return trip. " + render(follow, state)
        else:
            text += " Is there anything else I can do for you?"
        return text

    if name == "booking_failed":
        return "Sorry, that flight is no longer available. Would you like me to search again?"

    if name == "resume":
        return "Shall we continue?"

    return "Sorry, something went wrong on my side. Could you say that again?"

