"""Common sense the AI doesn't get to overrule: what a message really needs from the user.

"work"     something to produce or study: only this is ever prepared automatically
"quick"    a small action (fill, sign, pay, bring): a plain reminder, nothing is written for it
"optional" only if the user is interested: waits under "Maybe" until they say yes
"none"     nothing to do
"""
import re

ASKS = ("work", "quick", "optional", "none")
# words that show there really is something to produce or study
MAKE = re.compile(r"\b(presentation|slides?|ppt|essay|report|worksheet|project|home ?work|class ?work|assignment|poster|notes|chapters?|"
                  r"tests?|quiz|exam|revision|revise|paragraph|composition|summary|lab|exercises?|research|write (?:about|a|an)|"
                  r"pages? \d+|pp?\.? ?\d+|questions? \d+|learn(?! more)|study|vocabulary|(?:text|work|note|copy)books?|solve|h\.?w)\b", re.I)
FORM = re.compile(r"google form|forms\.gle|docs\.google\.com/forms|\bfill(?:ing)?\s*(?:in|out|up)?\b[^.!?]{0,30}\bform\b|\bform\b[^.!?]{0,20}\bfill|"
                  r"\bsign[ -]?up\b|\bregist(?:er|ration)\b|\bconsent\b|\bpay(?:ment)?\b(?! (?:close |more |full |special |careful )?(?:attention|heed|respect))|\bfees?\b|\brsvp\b", re.I)
# "if you want" said about help or extras isn't a choice about the work itself
ASIDE = re.compile(r"\bif (?:you(?:'d| would)? )?(?:wish|want|like)\b(?!,? (?:to (?:ask|check|see me|know)|(?:any |some |more |extra |my |a |the )*(?:help|hints?|questions?|"
                   r"clarification|time|guidance|feedback|support|marks|credit)))", re.I)
OPTIONAL = re.compile(r"\b(?:who|that)\b[^.!?]{0,30}\b(?:wish(?:es)?|wants?|would like|(?:are|is) interested)\b|"
                      r"\binterested (?:students?|candidates?|ones|in)\b|\b(?:those|anyone|anybody) interested\b|\bif interested\b|\boptional\b|\bvolunteers?\b", re.I)


def judge(item, ask, kind):
    """(ask, task kind, may be prepared by itself) for a task the AI found in `item`."""
    text = f"{item.get('title', '')}\n{item.get('text', '')}"
    if ask not in ASKS:
        ask = "work" if kind not in ("other", "action") else "quick"
    if ask == "none":
        return "none", kind, False
    real, form = bool(MAKE.search(text)), bool(FORM.search(text))
    # "Do page 10. Add pictures if you want": the work itself is in another sentence, so it isn't optional
    firm = "\n".join(s for s in re.split(r"(?<=[.!?;])\s+|\n", text) if not ASIDE.search(s))
    if (OPTIONAL.search(text) or (ASIDE.search(text) and not MAKE.search(firm))) and (form or not real):
        ask = "optional"
    elif form and not real:
        ask = "quick"
    if ask != "work":
        return ask, "action", False
    return ask, kind, real          # "work" without any sign of it in the message: listed, but you press Prepare yourself
