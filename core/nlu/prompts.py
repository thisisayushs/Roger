"""NLU prompt text. Kept apart from the code so prompt variants are easy to diff and compare."""

INTENT_DESCRIPTIONS = {
    "search_flights": "the user wants to find flights or gives details of a trip to search (where, when, how many)",
    "book_flight": "the user picks one of the flights shown, or gives the passenger name to book it",
    "modify_booking": "the user wants to change an existing booking (date, time, cabin)",
    "cancel_booking": "the user wants to cancel an existing booking",
    "list_bookings": "the user asks which flights they have booked",
    "history_question": "the user asks a question about their past flights (counts, cities, spending)",
    "airport_info": "the user asks about facilities, shops, lounges, transport or services at an airport",
    "jetlag_plan": "the user wants help adjusting their sleep to avoid jet-lag",
    "affirm": "the user says yes or agrees to what the assistant proposed",
    "deny": "the user says no or rejects what the assistant proposed",
    "greeting": "the user says hello",
    "goodbye": "the user ends the conversation",
    "thanks": "the user thanks the assistant",
    "ask_capabilities": "the user asks what the assistant can do",
    "out_of_domain": "anything unrelated to flights, bookings, airports or jet-lag",
}

SLOT_DESCRIPTIONS = {
    "search_flights": {
        "origin": "departure city or airport, as the user said it",
        "destination": "arrival city or airport, as the user said it",
        "depart_date": "departure date, copied as the user said it (e.g. 'next Friday', '18 December')",
        "return_date": "return date if the user wants a return trip, as the user said it",
        "passengers": "number of travellers",
        "cabin": "economy, premium or business",
        "time_pref": "morning, afternoon or evening",
        "max_price": "maximum price per person, number only",
        "direct_only": "true if the user wants only direct flights",
    },
    "book_flight": {
        "flight_choice": "which shown flight the user picks, as they said it (e.g. 'the second one', 'LG1294', 'the 10:20 one', 'the cheapest')",
        "passenger_name": "full name of the passenger",
    },
}

SYSTEM_PROMPT = """You are the language understanding module of Roger, a flight assistant.
Read the user's message and return its intent and slot values as JSON.

Intents:
{intents}

Slots (extract only for these intents; copy values as the user wrote them, never invent or convert):
{slots}

Rules:
- Use exactly one intent from the list.
- Include only slots whose value appears in the user's message. Leave everything else out.
- A short answer such as "Friday" or "two" usually answers the assistant's last question; use the context to pick the slot and keep the current intent.
- Output only the JSON object, with no extra text.

Output format:
{{"intent": "<intent>", "slots": {{"<slot>": "<value>"}}}}"""

FEW_SHOT_EXAMPLES = [
    {
        "context": {"current_intent": None, "last_system_turn": "Hi, I'm Roger. How can I help?"},
        "user": "I need a flight from Milan to Zurich next Friday for two people",
        "output": {"intent": "search_flights", "slots": {"origin": "Milan", "destination": "Zurich", "depart_date": "next Friday", "passengers": "two"}},
    },
    {
        "context": {"current_intent": "search_flights", "last_system_turn": "When would you like to fly?"},
        "user": "the 18th, preferably in the morning",
        "output": {"intent": "search_flights", "slots": {"depart_date": "the 18th", "time_pref": "morning"}},
    },
    {
        "context": {"current_intent": "search_flights", "last_system_turn": "I found 3 flights: 1) LG1294 at 10:20 ... Which one would you like?"},
        "user": "The second one please, it's for Maria Bianchi",
        "output": {"intent": "book_flight", "slots": {"flight_choice": "the second one", "passenger_name": "Maria Bianchi"}},
    },
    {
        "context": {"current_intent": "book_flight", "last_system_turn": "Shall I book LG1294 for Maria Bianchi at 107 EUR?"},
        "user": "yes go ahead",
        "output": {"intent": "affirm", "slots": {}},
    },
    {
        "context": {"current_intent": "search_flights", "last_system_turn": "Here are the flights from Venice to London Heathrow."},
        "user": "actually make it business class and only direct ones",
        "output": {"intent": "search_flights", "slots": {"cabin": "business", "direct_only": "true"}},
    },
    {
        "context": {"current_intent": None, "last_system_turn": "Hi, I'm Roger. How can I help?"},
        "user": "where can I buy chocolate at Zurich airport?",
        "output": {"intent": "airport_info", "slots": {}},
    },
    {
        "context": {"current_intent": None, "last_system_turn": "Hi, I'm Roger. How can I help?"},
        "user": "what's the weather like in Rome?",
        "output": {"intent": "out_of_domain", "slots": {}},
    },
]
