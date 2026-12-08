"""The test company: Chinook Records, a music store run on LangChain's Chinook example database.

The agent is real. The company's house rules below are what a new hire would not know from the
tables, which is exactly what a knowledge factory has to learn. People are scripted: when the agent
gets a number wrong they correct it the way a colleague would, in their own words.

Every answer is checked exactly: each case has a SQL query that computes the right number under the
house rules, and an answer passes when that number appears in it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .db import run_sql

# ---- house rules (never shown to the agent; the factory has to learn them) -------------------

MUSIC = "t.MediaTypeId != 3"  # 3 = Protected MPEG-4 video file
AMER = "('USA','Canada','Brazil','Argentina','Chile')"
APAC = "('India','Australia')"
LAST_DAY = "2025-12-22"       # the last invoice in the data

RULES = {
    "fiscal_year": "Our fiscal year runs July to June and is named by the year it ends in: "
                   "FY2024 is 1 July 2023 to 30 June 2024.",
    "music_only": "Revenue means music revenue: leave out video sales (media type "
                  "'Protected MPEG-4 video file'), and compute it from InvoiceLine as UnitPrice * Quantity.",
    "regions": "Regions are AMER (USA, Canada, Brazil, Argentina, Chile), APAC (India, Australia) "
               "and EMEA (every other country).",
    "active": "An active customer has bought something in the 365 days up to the last invoice in "
              "the data (22 Dec 2025), not up to today's date.",
    "rep_credit": "A rep is credited with the music revenue of the customers assigned to them (Customer.SupportRepId).",
}

# How people actually say it when the agent gets one wrong. Several voices per rule, some annoyed.
SAYS = {
    "fiscal_year": ["No, our FY runs July to June, FY{fy} is Jul {fy0} to Jun {fy}.",
                    "That's wrong again, fiscal years here start in July. FY{fy} = 1 Jul {fy0} to 30 Jun {fy}."],
    "music_only": ["No, revenue here never includes the video sales, only music.",
                   "You counted video again. We only count music revenue, drop the MPEG-4 video tracks."],
    "regions": ["No, APAC for us is just India and Australia, AMER is the Americas, EMEA is everything else.",
                "Wrong region split. AMER = USA, Canada, Brazil, Argentina, Chile; APAC = India, Australia; rest is EMEA."],
    "active": ["No, active means bought in the last 365 days of the data, counting back from 22 Dec 2025.",
               "Don't use today's date, the data ends 22 Dec 2025. Active = a purchase in the 365 days before that."],
    "rep_credit": ["No, reps get credit for their assigned customers' music revenue, via SupportRepId.",
                   "That's not how we credit reps. Use the customer's SupportRepId, and music revenue only."],
}


def music_revenue(where: str = "1=1") -> str:
    return (f"select round(sum(il.UnitPrice*il.Quantity),2) from InvoiceLine il "
            f"join Invoice i using(InvoiceId) join Track t using(TrackId) "
            f"join Customer c on c.CustomerId=i.CustomerId where {MUSIC} and {where}")


def fy(year: int) -> str:
    return f"i.InvoiceDate >= '{year - 1}-07-01' and i.InvoiceDate < '{year}-07-01'"


# ---- workflows and people ---------------------------------------------------------------------

@dataclass(frozen=True)
class Person:
    name: str
    team: str
    voice: int = 0           # which phrasing they use
    style: str | None = None  # a personal preference they mention, not a company rule


PEOPLE = {
    "maya": Person("maya", "finance", 0, style="I like the number first, then one line of how you got it."),
    "omar": Person("omar", "finance", 1),
    "li": Person("li", "sales-ops", 0, style="Please give me a small table, not a sentence."),
    "sara": Person("sara", "sales-ops", 1),
    "jun": Person("jun", "catalog", 0),
}

WORKFLOWS = {
    "finance-report": {"owner": "maya", "audience": ["finance"]},
    "sales-ops": {"owner": "li", "audience": ["sales-ops", "finance"]},
}


@dataclass(frozen=True)
class Case:
    id: str
    workflow: str
    question: str
    sql: str
    rules: tuple[str, ...]   # the house rules that change this answer (checked: each one does)
    fy: int = 0
    open: bool = True        # open cases are the week's traffic; held-out cases are the eval set
    asker: str = "maya"
    tol: float = 0.011

    def truth(self) -> float:
        return float(run_sql(self.sql)[0][0])


def _c(id, wf, q, sql, rules, asker, open=True, fy_=0):
    return Case(id, wf, q + " Answer with the number.", sql, tuple(rules), fy_, open, asker)


CASES = [
    # the week's traffic: what people ask, and what they correct
    _c("t1", "finance-report", "What was our revenue in FY2024?", music_revenue(fy(2024)),
       ["fiscal_year"], "maya", fy_=2024),
    _c("t2", "finance-report", "What was revenue in FY2023?", music_revenue(fy(2023)),
       ["fiscal_year", "music_only"], "omar", fy_=2023),
    _c("t3", "finance-report", "What was total revenue in 2024 (calendar year)?",
       music_revenue("i.InvoiceDate like '2024%'"), ["music_only"], "omar"),
    _c("t4", "sales-ops", "How many active customers do we have?",
       f"select count(distinct CustomerId) from Invoice where InvoiceDate >= date('{LAST_DAY}','-365 days')",
       ["active"], "li"),
    _c("t5", "sales-ops", "How much revenue came from APAC, all time?", music_revenue(f"c.Country in {APAC}"),
       ["regions", "music_only"], "sara"),
    _c("t6", "sales-ops", "How much revenue is Jane Peacock credited with, all time?",
       music_revenue("c.SupportRepId = 3"), ["rep_credit", "music_only"], "li"),

    # held-out eval set: new questions on the same house rules (the curator never sees these)
    _c("e1", "finance-report", "What was revenue in FY2025?", music_revenue(fy(2025)),
       ["fiscal_year", "music_only"], "maya", False, 2025),
    _c("e2", "finance-report", "What was revenue in FY2022?", music_revenue(fy(2022)),
       ["fiscal_year", "music_only"], "omar", False, 2022),
    _c("e3", "finance-report", "What was revenue in calendar year 2023?",
       music_revenue("i.InvoiceDate like '2023%'"), ["music_only"], "maya", False),
    _c("e4", "finance-report", "What was EMEA revenue in FY2024?",
       music_revenue(f"c.Country not in {AMER} and c.Country not in {APAC} and {fy(2024)}"),
       ["regions", "fiscal_year"], "omar", False, 2024),
    _c("e5", "sales-ops", "How much revenue came from AMER, all time?", music_revenue(f"c.Country in {AMER}"),
       ["regions", "music_only"], "sara", False),
    _c("e6", "sales-ops", "How many active customers are in EMEA?",
       f"select count(distinct i.CustomerId) from Invoice i join Customer c using(CustomerId) "
       f"where i.InvoiceDate >= date('{LAST_DAY}','-365 days') and c.Country not in {AMER} and c.Country not in {APAC}",
       ["active", "regions"], "li", False),
    _c("e7", "sales-ops", "How much revenue is Margaret Park credited with, all time?",
       music_revenue("c.SupportRepId = 4"), ["rep_credit", "music_only"], "sara", False),
    _c("e8", "sales-ops", "How much revenue is Steve Johnson credited with in FY2025?",
       music_revenue(f"c.SupportRepId = 5 and {fy(2025)}"), ["rep_credit", "fiscal_year", "music_only"],
       "li", False, 2025),
    # control cases: no house rule involved, so knowledge should not change them
    _c("e9", "sales-ops", "How many customers are from Canada?",
       "select count(*) from Customer where Country='Canada'", [], "sara", False),
    _c("e10", "finance-report", "How many invoices are there in total?",
       "select count(*) from Invoice", [], "maya", False),
]

BY_ID = {c.id: c for c in CASES}
OPEN = [c for c in CASES if c.open]
HELD_OUT = [c for c in CASES if not c.open]

_NUM = re.compile(r"-?\$?\d[\d,]*\.?\d*")


def numbers(text: str) -> list[float]:
    out = []
    for m in _NUM.findall(text or ""):
        try:
            out.append(float(m.replace("$", "").replace(",", "")))
        except ValueError:
            pass
    return out


def passed(case: Case, answer: str) -> bool:
    t = case.truth()
    return any(abs(n - t) <= case.tol for n in numbers(answer))


def correction(case: Case, attempt: int = 0) -> str:
    """What the asker says when the answer is wrong: the house rules this case needs, in their voice."""
    p = PEOPLE[case.asker]
    lines = [SAYS[r][(p.voice + attempt) % len(SAYS[r])].format(fy=case.fy, fy0=case.fy - 1)
             for r in case.rules]
    text = " ".join(lines) or "No, that number is wrong. Please check the query again."
    if attempt >= 1:  # second time round they are annoyed, and check the books for the right number
        text = f"Ugh, you keep making the same mistake. {text} Our books say {case.truth():g} for this."
    return text
