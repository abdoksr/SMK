"""Read the Finance ledger using the explicit studio identity link only."""
from collections import defaultdict
from decimal import Decimal
from fastapi import HTTPException
from routes import compute_tva
import project_sync


def authorize(user):
    if not project_sync.enabled(user):
        raise HTTPException(403, "Liaison Finance non configurée")


def amount(row):
    try:
        _, total = compute_tva(float(row["montant_ht"]), float(row["tva_pct"]))
        if not Decimal(str(total)).is_finite():
            raise ValueError
        return Decimal(str(total))
    except (ValueError, KeyError, TypeError, ArithmeticError):
        raise HTTPException(422, "Montant ou TVA à vérifier dans Finance")


async def ledger(finance, user, pid=None, month=None):
    authorize(user)
    project = None
    if pid:
        project = await finance.projects.find_one({"org_project_key": user["id"] + ":" + pid})
        if not project:
            raise HTTPException(409, "Projet non lié à Finance")
    project_id = str(project["_id"]) if project else None
    query = {"project_id": project_id} if project else {}
    lines, categories = [], defaultdict(Decimal)
    billed = received = paid = unpaid = outstanding = credit = Decimal(0)

    def include(day):
        return not month or day.startswith(month + "-")

    invoices = {str(i["_id"]): i async for i in finance.factures.find(query)}
    balances = {}
    for key, row in invoices.items():
        total = balances[key] = amount(row)
        if include(row["date_emission"]):
            billed += total
            lines.append((row["date_emission"], "invoice", row.get("numero"), total, key))
    receipts = {"facture_id": {"$in": list(invoices)}} if project else {}
    async for row in finance.paiements.find(receipts):
        key = row.get("facture_id")
        value = Decimal(str(row["montant"]))
        if not value.is_finite():
            raise HTTPException(422, "Paiement à vérifier")
        if key in balances:
            balances[key] -= value
        if include(row["date"]):
            received += value
            lines.append((row["date"], "receipt", invoices.get(key, {}).get("numero"), value, key))
    for balance in balances.values():
        outstanding += max(balance, 0)
        credit += max(-balance, 0)
    async for row in finance.depenses.find(query):
        if not include(row["date"]):
            continue
        value = amount(row)
        if row["statut_paiement"] == "Payée":
            paid += value
            categories[row["categorie"]] += value
            kind = "paid"
        elif row["statut_paiement"] == "Impayée":
            unpaid += value
            kind = "unpaid"
        else:
            raise HTTPException(422, "Statut de dépense à vérifier")
        lines.append((row["date"], kind, row["categorie"], value, None))
    return dict(project_id=project_id, billed=billed, received=received, paid=paid, unpaid=unpaid,
                net=received-paid, outstanding=outstanding, credit=credit, categories=dict(categories),
                lines=sorted(lines, key=lambda x: x[0], reverse=True) if pid else [])
