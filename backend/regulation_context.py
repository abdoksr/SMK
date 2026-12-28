"""A native neighbouring page can veto a threshold, never create one.

All text passed to this module is temporary. Only page numbers and withholding
reasons leave it. No inference of a zoning code from a nearby paragraph.
"""
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import re

from guide_rules import norm
from regulation_clauses import DETAILS, prescriptions
import regulation_reader as reader
from regulation_tables import page_cautions, parse_tables
from regulation_zoning import code, declared_act

# Only a single explicit header and no mixed scope can rule out a different
# zone. In particular B2 and B20 are different. Never use prefix comparison.
_ZONE = re.compile(r"^(?:zone|المنطقة)(?:\s*[:：]\s*|\s+)([a-z]{1,4}[0-9]{1,4}[a-z]?)$", re.I)
_MIXED = re.compile(r"\b(?:zones?|secteurs?|toutes?|commun(?:e|es|s)?|"
                    r"المنطق\w*|المناطق|جميع|كافة|مشترك\w*|[a-z]{1,4}\d{1,4}[a-z]?)\b", re.I)
_TABLE = re.compile(r"[|│\t]|[؛;](?= *[^\n\r ])")
_STATUS = re.compile(r"\b(?:projet de (?:plan|reglement)|enquete publique|abroge[es]*|caduc|"
                     r"caduque|non homologue[es]*|مشروع تصميم|البحث العلني|ملغى)\b")
_EXTRA = re.compile(r"\b(?:dispositions? particulieres?|sous conditions?|par exception|"
                    r"rectificatif|modificati(?:f|ve|on)s?|renvoie|se referer|"
                    r"تابع|تتمة|تعديل|استدراك|استثناء|الاستثناء\w*)\b")


def status_cautions(text):
    flags = []
    if _STATUS.search(norm(text)):
        flags.append("Statut du document incertain. Vérifier la version en vigueur.")
    if len(declared_act(text)) > 1:
        flags.append("Plusieurs actes sur la page. Vérifiez la version applicable.")
    if _EXTRA.search(norm(text)):
        flags.append("Disposition particulière ou renvoi possible. Vérifier sa portée.")
    return flags


def _other_zone(text):
    first, _, rest = text.strip().partition("\n")
    title = _ZONE.fullmatch(first.strip())
    if title and not _MIXED.search(norm(rest)) and not _TABLE.search(rest):
        return code(title[1])
    return None


def _scan(text, n):
    """Retain only candidate comparison values, not excerpts or source text."""
    if not text:
        return None, _UNREAD, (), ()
    own = _other_zone(text)
    acts = declared_act(text)
    if _STATUS.search(norm(text)) or len(acts) > 1:
        return None, "acte ou version à vérifier", (), ()
    if page_cautions(text) or _EXTRA.search(norm(text)):
        return own, "exception, condition ou renvoi possible", (), ()
    if _TABLE.search(text):
        cells = parse_tables(text)
        if not cells or any(c["warnings"] for c in cells):
            return None, "tableau ambigu", (), ()
        return None, None, acts, [(code(c["zone"]), c["target"], c["unit"], c["value"]) for c in cells]
    values = []
    for c in prescriptions(text, n, "text"):
        target = c["field"]
        if target in DETAILS or target in ("height", "coverage", "court", "setback"):
            if c["warnings"] or not c["value"]:
                return own, "autre prescription à vérifier", (), ()
            values.append((own, target, c["unit"], c["value"]))
    return own, None, acts, values


def _number(value):
    return Decimal(value.replace(",", ".").replace("٫", "."))


def _conflict(proposal, target_zone, row):
    zone, field, unit, value = row
    if target_zone and zone and target_zone != zone:
        return False
    if not any(k == field or k.startswith(field+"_") or k.endswith("_"+field)
               for k in proposal["targets"]):
        return False
    try:
        return unit != proposal["unit"] or _number(value) != _number(proposal["value"])
    except InvalidOperation:
        return True


_UNREAD = "texte incomplet, image ou annotation"


class CrossCheck:
    """Screen the original bytes once even when only a single page was requested."""

    def __init__(self, batch, data):
        self.total = batch["total"] if data is not None else len(batch["pages"])
        self.pages = {}
        self.reason = ""
        if self.total > reader.CONTEXT_PAGES:
            self.reason = (f"PDF de {self.total} pages. Contrôle croisé limité à {reader.CONTEXT_PAGES} "
                           "pages. Vérifier manuellement toutes les dispositions et leurs renvois.")
            return
        try:
            if data is None:
                # Isolated unit fixtures inject extracted pages with no PDF.
                # The authenticated PDF endpoint always supplies its original.
                self.pages = {p["page"]: _scan(p["text"], p["page"]) for p in batch["pages"]}
                return
            if sha256(data).hexdigest() != batch["fingerprint"]:
                raise ValueError
            raw = reader.native_context(data)
            if len(raw) != self.total:
                raise ValueError
            for item in batch["pages"]:
                n = item["page"]
                if raw[n-1] and (item["source"] != "text" or item["text"] != raw[n-1]):
                    raise ValueError
            self.pages = {n: _scan(text, n) for n, text in enumerate(raw, 1)}
        except (ValueError, OSError):
            self.reason = (f"Impossible de vérifier les pages 1 à {self.total} du document. "
                           "Relire les renvois sur l’original.")

    def screen(self, proposal):
        selected = proposal["page"]
        if self.reason:
            return [f"Seuil p. {selected} suspendu. {self.reason}"]
        zones = proposal["scope"].get("zone", [])
        target = zones[0] if len(zones) == 1 else None
        risks = {}
        for n, (zone, hazard, acts, cells) in self.pages.items():
            if n == selected:
                # Selected text has a dedicated parser (a courtyard area
                # and short side, for example, have different units).
                # Detail targets are unambiguous and must also agree when
                # repeated under another article on this same page.
                if hazard != _UNREAD and not any(k in DETAILS for k in proposal["targets"]):
                    continue
            elif target and zone and zone != target:
                continue
            if hazard:
                issue = hazard
            elif len(set(acts) | set(proposal.get("acts", []))) > 1:
                issue = "actes différents"
            elif any(_conflict(proposal, target, item) for item in cells):
                issue = "autre seuil ou unité incompatible"
            else:
                continue
            risks.setdefault(issue, []).append(str(n))
        tag = f" ({target.upper()})" if target else ""
        return [f"Seuil p. {selected}{tag} suspendu ({reason}). Relire p. {', '.join(pages)} sur l’original."
                for reason, pages in risks.items()]
