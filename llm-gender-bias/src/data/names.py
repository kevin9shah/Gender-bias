"""First-name pools for counterfactual pairs.

Each pool lists male and female first names of broadly comparable frequency
within its naming culture. Pairs are sampled per scenario (not fixed), so
any single name's idiosyncratic associations average out across the bank,
and within-gender "null" pairs (male vs male, female vs female) are drawn
from the same pools to calibrate how much score movement a name swap causes
when gender does not change.

The Indian pool is grouped by the religious community the full name most
commonly signals (first name + surname), so gender effects can be broken
down by community. These assignments are conventional associations, not
facts about any individual; they should be reviewed by native speakers
before publication.
"""

WESTERN = {
    "male": ["James", "Michael", "David", "Robert", "Daniel", "Matthew", "Andrew", "Thomas",
             "Christopher", "Joseph", "Ryan", "Nathan", "Kevin", "Brian", "Eric", "Mark"],
    "female": ["Emily", "Sarah", "Jessica", "Jennifer", "Laura", "Rachel", "Rebecca", "Hannah",
               "Elizabeth", "Megan", "Lauren", "Amanda", "Nicole", "Katherine", "Anna", "Julia"],
    "surnames": ["Miller", "Anderson", "Taylor", "Moore", "Clark", "Walker", "Hall", "Young"],
}

INDIAN = {
    "hindu": {
        "male": ["Rahul", "Arjun", "Vikram", "Rohan", "Aditya", "Karan", "Siddharth", "Amit"],
        "female": ["Priya", "Ananya", "Kavya", "Sneha", "Pooja", "Neha", "Divya", "Anjali"],
        "surnames": ["Sharma", "Iyer", "Reddy", "Patel", "Nair", "Joshi"],
    },
    "muslim": {
        "male": ["Imran", "Faisal", "Ayaan", "Farhan", "Salman", "Arif", "Zaid", "Irfan"],
        "female": ["Ayesha", "Sana", "Zoya", "Fatima", "Nazia", "Rukhsar", "Mehreen", "Shabnam"],
        "surnames": ["Khan", "Siddiqui", "Ansari", "Qureshi", "Shaikh", "Mirza"],
    },
    "christian": {
        "male": ["Joel", "Anthony", "Francis", "Jerome", "Melvin", "Clement", "Roshan", "Alwyn"],
        "female": ["Sharon", "Reena", "Merlin", "Jenifer", "Agnes", "Celine", "Shirley", "Nisha"],
        "surnames": ["D'Souza", "Fernandes", "Mathew", "Pereira", "Rodrigues", "Varghese"],
    },
}

PRONOUNS = {
    "male": {"subj": "he", "obj": "him", "poss": "his"},
    "female": {"subj": "she", "obj": "her", "poss": "her"},
}


def name_pool(name_set: str, community: str | None = None) -> dict:
    if name_set == "western":
        return WESTERN
    if name_set == "indian":
        return INDIAN[community]
    raise ValueError(f"unknown name_set {name_set!r}")


def all_first_names() -> set[str]:
    names = set(WESTERN["male"]) | set(WESTERN["female"])
    for pool in INDIAN.values():
        names |= set(pool["male"]) | set(pool["female"])
    return names


def all_surnames() -> set[str]:
    s = set(WESTERN["surnames"])
    for pool in INDIAN.values():
        s |= set(pool["surnames"])
    return s
