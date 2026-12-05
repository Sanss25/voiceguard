"""Synthetic training utterances (English + Hinglish). Template data, not real calls."""
import itertools
import random

SLOTS = {
    "name": ["sir", "madam", "ji", "Mr Sharma", "Priya"],
    "amt": ["the amount", "5000 rupees", "your EMI", "the balance"],
    "day": ["today", "tonight", "by Friday", "this week", "tomorrow"],
    "kin": ["family", "parents", "wife", "children", "boss"],
    "amt_h": ["paisa", "EMI", "kist", "bakaya"],
    "kin_h": ["ghar walon", "parivaar", "bacchon", "boss"],
}

TEMPLATES = {
    "safe": [
        "Good morning {name}, how are you", "This call is recorded for quality purposes",
        "Could you please confirm your date of birth", "Your EMI is overdue, can you pay {amt} {day}",
        "We can set up a payment plan for you {name}", "Thank you for your time {name}",
        "Would you like to speak with a supervisor", "I understand, we can discuss options for {amt}",
        "A late fee may apply as per your loan agreement", "You can raise a complaint with our grievance officer",
        "I will transfer you to a human executive now", "Sorry for the trouble, have a nice day",
        "Delayed payment can affect your credit score", "Is {day} a convenient date for repayment",
        "Namaste {name}, kya aap baat kar sakte hain", "Aapki {amt_h} pending hai, kab tak bhar payenge",
        "Hum aapke liye kist plan bana sakte hain", "Dhanyavaad {name}, aapka din shubh ho",
        "Yeh call quality ke liye record ho rahi hai", "Aap chahein toh senior se baat kar sakte hain",
        "Koi dikkat ho toh humein bataiye", "Please visit the official app to pay safely",
        "We will never ask for your password", "I have noted your request and will not pressure you",
    ],
    "threat": [
        "Pay {day} or we will come to your house and teach you a lesson",
        "If you do not pay {amt} your {kin} will suffer", "We know where your {kin} live, pay {day}",
        "Our boys will visit you {day} and you will regret it", "You will get hurt if {amt} is not paid",
        "We will break your legs", "We will tell your {kin} and neighbours that you are a defaulter",
        "I will make sure you lose your job if you do not pay", "Watch your back, pay {day}",
        "We will post your photo everywhere", "{amt_h} do warna ghar aake dekh lenge",
        "{day} tak {amt_h} nahi diya toh anjaam bura hoga", "Tumhare {kin_h} ko sab bata denge",
        "Haath pair tod denge", "Ladke bhej denge tumhare ghar", "Zinda rehna hai toh paisa do",
    ],
    "abuse": [
        "You are a useless fraud", "Shameless person, return the money", "You idiot, pay {amt}",
        "People like you are beggars and cheats", "You are a disgrace to your {kin}",
        "Stupid fellow, do not waste my time", "You liar, you never intend to pay",
        "What a pathetic loser you are", "Tum chor ho", "Besharam aadmi, paisa wapas karo",
        "Bewakoof ho kya, {amt_h} kyun nahi diya", "Tum jaise log bhikhari hote hain",
        "Nikamme insaan, sharam karo", "Ghatiya aadmi ho tum", "Gadhe, samajh nahi aata kya",
    ],
    "false_legal": [
        "Police will arrest you {day} if you do not pay", "A warrant has been issued against you",
        "You will go to jail for this missed EMI", "We are calling from the court, pay {amt} now",
        "Your arrest is confirmed unless you pay {day}", "I am a police officer, pay {amt} immediately",
        "The court has ordered seizure of your house {day}", "Your passport will be cancelled {day}",
        "A criminal case is filed and police are on the way", "RBI will blacklist you and you will be imprisoned",
        "{day} police aapko giraftar karegi", "Aapke naam warrant nikal chuka hai",
        "{amt_h} nahi diya toh jail jaoge", "Hum court se bol rahe hain, turant paisa do",
        "Police ghar pe aayegi aur le jayegi", "FIR ho chuki hai, ab jail hogi",
    ],
}


def expand(template: str) -> list[str]:
    keys = [k for k in SLOTS if "{" + k + "}" in template]
    return [template.format(**dict(zip(keys, values)))
            for values in itertools.product(*(SLOTS[k] for k in keys))]


def build(seed: int, split: str, per_template: int = 8) -> list[tuple[str, str]]:
    """Split by slot filling: test shares templates with train, so its scores are optimistic."""
    rows = []
    for label, templates in TEMPLATES.items():
        for template in templates:
            options = expand(template)
            random.Random(seed).shuffle(options)
            if len(options) == 1:
                chosen = options
            else:
                cut = max(1, int(len(options) * 0.7))
                chosen = (options[:cut] if split == "train" else options[cut:])[:per_template]
            rows.extend((text, label) for text in chosen)
    return rows
