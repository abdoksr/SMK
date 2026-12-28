"""Parcel and edition cross-checks. A reference is never a zoning decision.

Snapshot of the Marrakech agency register. Do not derive a validity period,
a zone or a threshold from the approval date. No parcel leaves the project.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo
import re
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from guide_rules import norm

REGISTER = "https://aum.docurbainonline.com/documents.php"
SNAPSHOT = "2026-12-28"
_CITY = {"marrakech", "marrakesh", "مراكش"}
_MECHOUAR = {"mechouar kasbah", "mechouar el kasbah", "mechouar el kasba", "المشور القصبة"}
# Short descriptions, agency map IDs, instrument, approval date and BO date
# when printed in the agency record. Each record links to its own source.
_INDEX = (
    ("77", "Marrakech Ouest et M’Hamid Sud", "2.26.155", "2026-03-24", "7496", "2026-04-02"),
    ("65", "Guéliz Est", "2.24.184", "2024-04-03", "", ""),
    ("55", "Ancien quartier industriel", "2.23.266", "2023-04-19", "", ""),
    ("64", "Médina et Méchouar intra-muros", "2.22.1014", "2023-01-05", "", ""),
    ("52", "Sidi Youssef Ben Ali", "2.21.998", "2021-12-17", "7049", "2021-12-20"),
    ("59", "Méchouar Kasbah extra-muros", "2.22.1015", "2023-01-05", "", ""),
)
PLANS = {
    ident: dict(plan=ident, label=label, act=act, approved_on=approved, bulletin=bo,
                published_on=published, snapshot=SNAPSHOT,
                city="Mechouar Kasbah" if ident == "59" else "Marrakech",
                url=f"https://aum.docurbainonline.com/consultation.php?document={ident}")
    for ident, label, act, approved, bo, published in _INDEX
}
Code = Annotated[str, StringConstraints(min_length=1, max_length=100)]
Day = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]


class Zoning(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    plan: Code
    act: Code
    approved_on: Day
    note_date: Day
    checked_on: Day
    expires_on: Day | None = None
    note_zone: Code
    note_lot: Code
    confirmed: bool = Field(strict=True)


def _fail(fr, en):
    raise HTTPException(422, fr + " / " + en)


def code(value):
    # No punctuation deletion or transliteration in cadastral identifiers.
    return " ".join(value.strip().casefold().split())


def instruments(raw):
    return set(re.findall(r"(?<![\d.])2[.-]\d{2}[.-]\d{1,5}(?!\d|[.-]\d)", raw))


def declared_act(text):
    # Under-identified or multiple instruments must not supply an automatic match.
    return sorted({n.replace("-", ".") for n in instruments(text)})


def today_local():
    return datetime.now(ZoneInfo("Africa/Casablanca")).date()


def verify(zoning, plot, today=None):
    """Cross-check independently retyped note data and the reference register."""
    data = Zoning.model_validate(zoning)
    today = today or today_local()
    if not data.confirmed or not all(plot.get(k) for k in (
        "city", "lot", "zone", "phase", "usage", "reference", "note"
    )):
        _fail("Complétez la parcelle et vérifiez les documents.", "Review the complete parcel file.")
    if code(data.note_zone) != code(plot["zone"]) or code(data.note_lot) != code(plot["lot"]):
        _fail("La zone ou le lot de la note diffère de la parcelle.", "The zone or lot differs from the note.")
    try:
        approved, issued, checked = map(date.fromisoformat, (data.approved_on, data.note_date, data.checked_on))
        expiry = date.fromisoformat(data.expires_on) if data.expires_on else None
    except ValueError:
        _fail("Une date est invalide.", "Invalid date.")
    if not approved <= issued <= checked <= today:
        _fail("Vérifiez les dates du plan, de la note et de la relecture, dans cet ordre.",
              "Check the approval, note and review dates in that order.")
    if expiry and expiry < today:
        _fail("La date de fin indiquée sur la note est dépassée.", "The stated expiry date has passed.")
    ref = PLANS.get(data.plan)
    if not ref and data.plan != "other":
        _fail("Plan absent du répertoire.", "Plan not in directory.")
    if ref:
        if norm(plot["city"]) not in (_MECHOUAR if data.plan == "59" else _CITY):
            _fail("Le plan sélectionné et la commune diffèrent.", "Plan and municipality differ.")
        if data.act != ref["act"] or data.approved_on != ref["approved_on"]:
            _fail("Numéro ou date en désaccord avec la fiche de l’agence.", "Agency record mismatch.")
        if ref["published_on"] and data.note_date < ref["published_on"]:
            _fail("La note précède le bulletin indiqué par l’agence. Demandez une vérification.",
                  "Note predates the listed bulletin. Check with the agency.")
        if any(n.replace("-", ".") != data.act for n in instruments(plot["reference"]+" "+plot["note"])):
            _fail("Les références citent un autre acte. Vérifiez les versions.", "Different instrument cited.")
    elif any(n.replace("-", ".") in {p["act"] for p in PLANS.values()}
             for n in instruments(data.act+" "+plot["reference"]+" "+plot["note"])):
        _fail("Utilisez la fiche du plan répertorié.", "Use the registered plan.")
    elif len(declared_act(data.act+" "+plot["reference"]+" "+plot["note"])) > 1:
        _fail("Plusieurs actes cités. Vérifiez les versions.", "Multiple instruments cited.")
    elif len(data.act) < 3 or not re.search(r"\d", data.act):
        _fail("Renseignez la référence numérotée de l’acte.", "Enter the instrument number.")
    return ref


def assessment(ctx, lang, add):
    z = ctx.get("zoning")
    if not z:
        return
    ref = verify(z, ctx)
    fr = lang == "fr"
    text = (f"{z['act']} · {z['approved_on']} · {z['note_zone']} · "
            f"{z['note_lot']} · " + ("note du " if fr else "note dated ") + z["note_date"])
    if ref:
        text += " · " + ref["label"] + (" · Répertoire du " if fr else " · Directory dated ") + SNAPSHOT
    else:
        text += " · " + ("Acte déclaré hors répertoire" if fr else "Self-reported instrument")
    text += " · " + ("Périmètre et actualité à confirmer auprès de l’agence." if fr else
                    "Confirm perimeter and current validity with the agency.")
    add("zoning", "review", "Plan et note du lot" if fr else "Plan and parcel note",
        text, ref["url"] if ref else ctx["reference"])
