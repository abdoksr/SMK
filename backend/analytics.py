from decimal import Decimal
from typing import Annotated, Literal
from xml.sax.saxutils import escape

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from datetime import datetime, date
import io

from db import db, serialize_list
from auth import get_current_user
from money import compute_tva, money
from expenses import NO_RECEIPT, settlement
from routes import _num, _enrich_factures, _enrich_projects, _enrich_invest, get_settings
from config import COMPANY_NAME

analytics_router = APIRouter(prefix="/api", tags=["analytics"])
protect = Depends(get_current_user)

MONTHS_FR = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]
MONTHS_FR_FULL = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août",
                  "Septembre", "Octobre", "Novembre", "Décembre"]


def _month_of(s):
    try:
        return int(s[5:7])
    except (TypeError, ValueError, IndexError):
        return None


def _year_of(s):
    try:
        return int(s[0:4])
    except (TypeError, ValueError, IndexError):
        return None


def _category(row):
    raw = row.get("categorie")
    return raw.strip() if isinstance(raw, str) and raw.strip() else "Sans catégorie"


def _report_amount(value, *, rate=False):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise ValueError
        return amount if rate else money(amount)
    except (ValueError, ArithmeticError):
        raise HTTPException(422, "Vérifiez les montants et la TVA dans Finance.") from None


def _report_cost(item):
    """Use the invoice-by-invoice VAT rounding applied by the Finance portal."""
    ht = _report_amount(item.get("montant_ht"))
    tax = _report_amount(item.get("tva_pct", 20), rate=True)
    return ht, money(compute_tva(ht, tax)[1])


async def _load_all():
    """Aggregation must include the entire ledger, independent of table page sizes."""
    factures = serialize_list(await db.factures.find({}, {
        "numero": 1, "client_id": 1, "project_id": 1, "date_emission": 1,
        "date_echeance": 1, "montant_ht": 1, "tva_pct": 1,
    }).to_list(None))
    depenses = serialize_list(await db.depenses.find({}, {
        "date": 1, "date_reglement": 1, "montant_ht": 1, "tva_pct": 1, "statut_paiement": 1, "categorie": 1, "fournisseur": 1,
    }).to_list(None))
    paiements = serialize_list(await db.paiements.find({}, {"facture_id": 1, "montant": 1, "date": 1}).to_list(None))
    # Normalize only the returned copies of historical entries, never the database.
    for rows in (factures, depenses):
        for row in rows:
            row["montant_ht"] = float(_report_amount(row.get("montant_ht")))
            row["tva_pct"] = float(_report_amount(row.get("tva_pct", 20), rate=True))
    for d in depenses:
        d["categorie"] = _category(d)
        d["_paid_at"] = settlement(d)
        d["_tva"], d["_ttc"] = compute_tva(d["montant_ht"], d["tva_pct"])
    for p in paiements:
        p["montant"] = float(_report_amount(p.get("montant")))
    invest = _enrich_invest(serialize_list(await db.investissements.find({}, {
        "valeur_ht": 1, "duree_annees": 1, "date_acquisition": 1,
    }).to_list(None)))
    return await _enrich_factures(factures, paiements), depenses, paiements, invest


# ----------------------------- Dashboard -----------------------------
@analytics_router.get("/dashboard")
async def dashboard(user=protect):
    factures, depenses, paiements, investments = await _load_all()
    projects = await _enrich_projects(serialize_list(await db.projects.find().to_list(12)))
    now = date.today()
    year = now.year
    q = (now.month - 1) // 3

    def fac_ht(f):
        return _num(f["montant_ht"])

    ca_mois = sum(fac_ht(f) for f in factures if _year_of(f["date_emission"]) == year and _month_of(f["date_emission"]) == now.month)
    ca_trim = sum(fac_ht(f) for f in factures if _year_of(f["date_emission"]) == year and ((_month_of(f["date_emission"]) or 1) - 1) // 3 == q)
    ca_annee = sum(fac_ht(f) for f in factures if _year_of(f["date_emission"]) == year)
    dep_annee = sum(d["_ttc"] for d in depenses if _year_of(d["date"]) == year)
    benefice_net = float(_annual_result(year, factures, depenses, investments)["resultat_net"])

    total_encaisse = sum(_num(p["montant"]) for p in paiements)
    total_dep_payee = sum(d["_ttc"] for d in depenses if d.get("statut_paiement") == "Payée")
    tresorerie = round(total_encaisse - total_dep_payee, 2)

    a_encaisser = round(sum(f["solde_du"] for f in factures if f["solde_du"] > 0), 2)
    a_payer = round(sum(d["_ttc"] for d in depenses if d.get("statut_paiement") == "Impayée"), 2)
    factures_retard = sum(1 for f in factures if f["en_retard"])
    marge_nette = round((benefice_net / ca_annee * 100.0), 1) if ca_annee > 0 else 0.0

    ca_dep = []
    for m in range(1, 13):
        mca = sum(fac_ht(f) for f in factures if _year_of(f["date_emission"]) == year and _month_of(f["date_emission"]) == m)
        mdep = sum(d["montant_ht"] for d in depenses if _year_of(d["date"]) == year and _month_of(d["date"]) == m)
        ca_dep.append({"mois": MONTHS_FR[m - 1], "ca": round(mca, 2), "depenses": round(mdep, 2)})

    tres = []
    cumul = 0.0
    for m in range(1, 13):
        entrees = sum(_num(p["montant"]) for p in paiements if _year_of(p["date"]) == year and _month_of(p["date"]) == m)
        sorties = sum(d["_ttc"] for d in depenses if d["_paid_at"] and _year_of(d["_paid_at"]) == year and _month_of(d["_paid_at"]) == m)
        cumul += entrees - sorties
        tres.append({"mois": MONTHS_FR[m - 1], "tresorerie": round(cumul, 2)})

    cats = {}
    for d in depenses:
        if _year_of(d["date"]) == year:
            cats[d["categorie"]] = cats.get(d["categorie"], 0) + d["_ttc"]
    dep_cat = [{"name": k, "value": round(v, 2)} for k, v in cats.items()]

    marge_proj = [{"nom": p["nom"], "marge": p["marge"]} for p in projects][:12]

    return {
        "kpi": {
            "ca_mois": round(ca_mois, 2), "ca_trimestre": round(ca_trim, 2), "ca_annee": round(ca_annee, 2),
            "benefice_net": benefice_net, "tresorerie": tresorerie, "depenses_annee": round(dep_annee, 2),
            "a_encaisser": a_encaisser, "a_payer": a_payer, "factures_retard": factures_retard,
            "marge_nette": marge_nette,
        },
        "ca_depenses": ca_dep, "tresorerie_evolution": tres,
        "depenses_categorie": dep_cat, "marge_projet": marge_proj,
        "annee": year,
    }


# ----------------------------- Trésorerie -----------------------------
@analytics_router.get("/tresorerie")
async def tresorerie(annee: int = None, croissance_entrees: float = 0.0, croissance_sorties: float = 0.0,
                     user=protect, mois: Annotated[int | None, Query(ge=1, le=12)] = None):
    _, depenses, paiements, _ = await _load_all()
    year = annee or date.today().year

    mensuel = []
    cumul = 0.0
    for m in range(1, 13):
        entrees = sum(_num(p["montant"]) for p in paiements if _year_of(p["date"]) == year and _month_of(p["date"]) == m)
        sorties = sum(d["_ttc"] for d in depenses if d["_paid_at"] and _year_of(d["_paid_at"]) == year and _month_of(d["_paid_at"]) == m)
        net = entrees - sorties
        cumul += net
        mensuel.append({"mois": MONTHS_FR_FULL[m - 1], "entrees": round(entrees, 2), "sorties": round(sorties, 2),
                        "net": round(net, 2), "cumul": round(cumul, 2)})

    now = date.today()
    import calendar
    month = mois or now.month
    ndays = calendar.monthrange(year, month)[1]
    quotidien = []
    dcumul = 0.0
    for jour in range(1, ndays + 1):
        ds = f"{year:04d}-{month:02d}-{jour:02d}"
        e = sum(_num(p["montant"]) for p in paiements if p["date"] == ds)
        s = sum(d["_ttc"] for d in depenses if d["_paid_at"] == ds)
        dcumul += e - s
        quotidien.append({"jour": ds, "entrees": round(e, 2), "sorties": round(s, 2), "net": round(e - s, 2)})

    last3_e = sum(m["entrees"] for m in mensuel[max(0, now.month - 3):now.month]) / 3.0 if now.month >= 1 else 0
    last3_s = sum(m["sorties"] for m in mensuel[max(0, now.month - 3):now.month]) / 3.0 if now.month >= 1 else 0
    base_cumul = cumul
    previsions = []
    alerte = False
    pe, ps = last3_e, last3_s
    pcumul = base_cumul
    for i in range(1, 13):
        pe = pe * (1 + croissance_entrees / 100.0)
        ps = ps * (1 + croissance_sorties / 100.0)
        pnet = pe - ps
        pcumul += pnet
        if pcumul < 0:
            alerte = True
        previsions.append({"mois": f"M+{i}", "entrees_prev": round(pe, 2), "sorties_prev": round(ps, 2),
                           "net_prev": round(pnet, 2), "cumul_prev": round(pcumul, 2)})

    return {"mensuel": mensuel, "quotidien": quotidien, "previsions": previsions,
            "alerte_negative": alerte, "moyenne_entrees": round(last3_e, 2), "moyenne_sorties": round(last3_s, 2),
            "annee": year, "mois_courant": MONTHS_FR_FULL[month - 1]}


# ----------------------------- Comptabilité -----------------------------
# Preserve the existing management groups. Unmapped categories are shown by
# name, without assigning accounting codes or assuming tax deductibility.
_EXTERNAL = {"Fournisseurs", "Logiciels", "Marketing", "Déplacements"}


def _annual_result(year, factures, depenses, invest):
    ca = sum((money(f["montant_ht"]) for f in factures if _year_of(f["date_emission"]) == year), Decimal(0))
    by_cat = {}
    for row in depenses:
        if _year_of(row["date"]) == year:
            key = _category(row)
            by_cat[key] = by_cat.get(key, Decimal(0)) + money(row["montant_ht"])
    total = sum(by_cat.values(), Decimal(0))
    personnel = by_cat.get("Salaires", Decimal(0))
    externes = sum((by_cat.get(key, Decimal(0)) for key in _EXTERNAL), Decimal(0))
    diverses = by_cat.get("Charges diverses", Decimal(0))
    dotations = sum((money(i["amort_annuel"]) for i in invest
                     if i["statut"] == "En cours d'amortissement"), Decimal(0))
    return {
        "chiffre_affaires": ca, "charges_externes": externes,
        "charges_personnel": personnel, "charges_diverses": diverses,
        "charges_autres": total - personnel - externes - diverses,
        "depenses_par_categorie": [{"categorie": k, "ht": by_cat[k]} for k in sorted(by_cat, key=str.casefold)],
        "depenses_ht": total, "dotations_amortissements": dotations, "resultat_net": ca - total - dotations,
    }


async def _compute_compta(year):
    factures, depenses, paiements, invest = await _load_all()
    recettes = []
    dep_journal = []
    for m in range(1, 13):
        r = sum(money(p["montant"]) for p in paiements if _year_of(p["date"]) == year and _month_of(p["date"]) == m)
        d = sum(money(x["_ttc"]) for x in depenses if _year_of(x["date"]) == year and _month_of(x["date"]) == m)
        recettes.append({"mois": MONTHS_FR_FULL[m - 1], "montant": r})
        dep_journal.append({"mois": MONTHS_FR_FULL[m - 1], "montant": d})

    tresorerie = sum(money(p["montant"]) for p in paiements) - sum(
        money(x["_ttc"]) for x in depenses if x.get("statut_paiement") == "Payée")
    creances = sum(money(f["solde_du"]) for f in factures if f["solde_du"] > 0)
    immob_nettes = sum(money(i["vnc"]) for i in invest)
    dettes = sum(money(x["_ttc"]) for x in depenses if x.get("statut_paiement") == "Impayée")
    actif = tresorerie + creances + immob_nettes
    return {
        "annee": year, "recettes": recettes, "depenses_journal": dep_journal,
        "resultat": _annual_result(year, factures, depenses, invest),
        "bilan": {
            "actif": {"tresorerie": tresorerie, "creances_clients": creances, "immobilisations_nettes": immob_nettes,
                      "total": actif},
            "passif": {"dettes_fournisseurs": dettes, "capitaux_propres_resultat": actif - dettes, "total": actif},
        },
    }


@analytics_router.get("/comptabilite")
async def comptabilite(annee: int = None, user=protect):
    return await _compute_compta(annee or date.today().year)


# ----------------------------- Fiscalité -----------------------------
def calc_is(resultat, s):
    """Use the studio's existing settings and round once, after all brackets."""
    resultat = money(resultat)
    if resultat <= 0:
        return Decimal(0)
    t1 = money(s["is_tranche1_max"])
    t2 = money(s["is_tranche2_max"])
    tax = min(resultat, t1) * Decimal(str(s["is_tranche1_taux"])) / 100
    if resultat > t1:
        tax += (min(resultat, t2) - t1) * Decimal(str(s["is_tranche2_taux"])) / 100
    if resultat > t2:
        tax += (resultat - t2) * Decimal(str(s["is_tranche3_taux"])) / 100
    return money(tax)


@analytics_router.get("/fiscalite")
async def fiscalite(annee: int = None, user=protect):
    year = annee or date.today().year
    factures, depenses, _, invest = await _load_all()
    s = await get_settings()

    tva_rows = []
    tot_col = tot_ded = Decimal(0)
    for m in range(1, 13):
        collectee = sum(money(f["montant_tva"]) for f in factures if _year_of(f["date_emission"]) == year and _month_of(f["date_emission"]) == m)
        deductible = sum(money(x["_tva"]) for x in depenses if _year_of(x["date"]) == year and _month_of(x["date"]) == m)
        tot_col += collectee
        tot_ded += deductible
        tva_rows.append({"mois": MONTHS_FR_FULL[m - 1], "collectee": collectee,
                         "deductible": deductible, "due": collectee - deductible})

    resultat = _annual_result(year, factures, depenses, invest)["resultat_net"]
    is_montant = calc_is(resultat, s)

    masse = _num(s.get("masse_salariale_annuelle", 0))
    charges_sociales = {
        "masse_salariale": round(masse, 2),
        "cnss_salariale": round(masse * s["cnss_salariale"] / 100.0, 2),
        "cnss_patronale": round(masse * s["cnss_patronale"] / 100.0, 2),
        "amo_patronale": round(masse * s["amo_patronale"] / 100.0, 2),
        "taxe_formation": round(masse * s["taxe_formation"] / 100.0, 2),
    }
    charges_sociales["total_patronal"] = round(
        charges_sociales["cnss_patronale"] + charges_sociales["amo_patronale"] + charges_sociales["taxe_formation"], 2)

    return {
        "annee": year,
        "tva": {"rows": tva_rows, "total_collectee": round(tot_col, 2), "total_deductible": round(tot_ded, 2),
                "total_due": round(tot_col - tot_ded, 2)},
        "is": {"resultat_net": resultat, "montant": is_montant, "taux_effectif": round(is_montant / resultat * 100, 2) if resultat > 0 else 0.0},
        "charges_sociales": charges_sociales,
        "settings": s,
    }


# ----------------------------- Créances & Dettes -----------------------------
@analytics_router.get("/creances-dettes")
async def creances_dettes(user=protect):
    factures, depenses, _, _ = await _load_all()
    creances = [{"numero": f["numero"], "client_nom": f["client_nom"], "montant_ttc": f["montant_ttc"],
                 "encaisse": f["montant_encaisse"], "solde_du": f["solde_du"], "jours_retard": f["jours_retard"],
                 "date_echeance": f.get("date_echeance"), "statut": f["statut"]}
                for f in factures if f["solde_du"] > 0]
    creances.sort(key=lambda x: -x["jours_retard"])
    dettes = [{"date": d["date"], "fournisseur": d.get("fournisseur", ""), "categorie": d["categorie"],
               "montant_ttc": compute_tva(_num(d["montant_ht"]), _num(d.get("tva_pct", 20)))[1]}
              for d in depenses if d.get("statut_paiement") == "Impayée"]
    return {"creances": creances, "dettes": dettes,
            "total_creances": round(sum(c["solde_du"] for c in creances), 2),
            "total_dettes": round(sum(d["montant_ttc"] for d in dettes), 2)}


# ----------------------------- Budget comparaison -----------------------------
@analytics_router.get("/budget-comparaison/{annee}")
async def budget_comparaison(annee: int, user=protect):
    from routes import read_budget
    budget = await read_budget(annee, user)
    factures, depenses, _, _ = await _load_all()
    ca_reel = sum(_num(f["montant_ht"]) for f in factures if _year_of(f["date_emission"]) == annee)
    # The existing expense envelope is compared to TTC. The actual margin
    # compares two HT amounts, consistent with the project report.
    charges = [d for d in depenses if _year_of(d["date"]) == annee]
    dep_reel = sum(d["_ttc"] for d in charges)
    dep_reel_ht = sum(d["montant_ht"] for d in charges)
    ca_budget = sum(sum(v) for v in budget.get("ca", {}).values())
    dep_budget = sum(sum(v) for v in budget.get("depenses", {}).values())
    return {
        "ca": {"budget": round(ca_budget, 2), "reel": round(ca_reel, 2), "ecart": round(ca_reel - ca_budget, 2),
               "ecart_pct": round((ca_reel - ca_budget) / ca_budget * 100, 1) if ca_budget else 0},
        "depenses": {"budget": round(dep_budget, 2), "reel": round(dep_reel, 2), "ecart": round(dep_reel - dep_budget, 2),
                     "ecart_pct": round((dep_reel - dep_budget) / dep_budget * 100, 1) if dep_budget else 0},
        "depenses_ht": round(dep_reel_ht, 2),
        "benefice": {"budget": round(ca_budget - dep_budget, 2), "reel": round(ca_reel - dep_reel_ht, 2)},
    }


# ----------------------------- Rapports -----------------------------
Period = Literal["mensuel", "trimestriel", "annuel"]
ReportYear = Annotated[int | None, Query(ge=1, le=9999)]
ReportMonth = Annotated[int | None, Query(ge=1, le=12)]


async def _rapport_data(periode, annee, mois, project_id=None):
    """Dates apply independently to invoices, receipts and expenses.

    A payment belongs to its invoice's project even when billed in another month.
    As in the original report, outstanding balances include all dates. Use the
    complete ledger rather than the limited result sets of the CRUD screens.
    """
    query = {}
    project_name = "Tout le cabinet"
    if project_id == "unassigned":
        project_name = "Sans projet"
        query = {"project_id": {"$in": [None, ""]}}
    elif project_id:
        if not ObjectId.is_valid(project_id):
            raise HTTPException(422, "Identifiant de projet invalide.")
        project = await db.projects.find_one({"_id": ObjectId(project_id)}, {"nom": 1})
        if not project:
            raise HTTPException(404, "Projet de facturation introuvable.")
        project_id = str(project["_id"])
        query = {"project_id": project_id}
        project_name = project["nom"]

    def in_period(day):
        if _year_of(day) != annee:
            return False
        if periode == "annuel":
            return True
        month = _month_of(day)
        if periode == "mensuel":
            return month == mois
        return bool(month and (month - 1) // 3 == (mois - 1) // 3)

    balances = {}
    ca = billed = receipts = Decimal(0)
    count = 0
    async for invoice in db.factures.find(query, {"date_emission": 1, "montant_ht": 1, "tva_pct": 1}):
        ht, ttc = _report_cost(invoice)
        balances[str(invoice["_id"])] = ttc
        if in_period(invoice.get("date_emission")):
            ca += ht
            billed += ttc
            count += 1

    payments = {"facture_id": {"$in": list(balances)}} if project_id else {}
    async for payment in db.paiements.find(payments, {"date": 1, "facture_id": 1, "montant": 1}):
        amount = _report_amount(payment.get("montant"))
        invoice_id = payment.get("facture_id")
        if invoice_id in balances:
            balances[invoice_id] -= amount
        if in_period(payment.get("date")):
            receipts += amount
    # Match studio_finance.ledger: keep every positive balance, including a single centime.
    outstanding = sum(v for v in balances.values() if v > 0)

    # Charges, outstanding expenses and actual bank movements have different
    # time axes. A December invoice paid in January must not hit cash twice.
    categories = {}
    unassigned = Decimal(0)
    fallback_count = 0
    async for expense in db.depenses.find(query, NO_RECEIPT):
        charged = in_period(expense.get("date"))
        if not charged and not in_period(expense.get("date_reglement")):
            continue
        paid_at = settlement(expense)
        disbursed = paid_at and in_period(paid_at)
        if not charged and not disbursed:
            continue
        ht, ttc = _report_cost(expense)
        category = _category(expense)
        item = categories.setdefault(category, dict(categorie=category, nombre=0,
            ht=Decimal(0), payees=Decimal(0), impayees=Decimal(0), ttc=Decimal(0)))
        if charged:
            item["nombre"] += 1
            item["ht"] += ht
            item["ttc"] += ttc
            if not paid_at:
                item["impayees"] += ttc
            if not expense.get("project_id"):
                unassigned += ttc
        if disbursed:
            item["payees"] += ttc
            if not expense.get("date_reglement"):
                fallback_count += 1

    def total(key):
        return sum((item[key] for item in categories.values()), Decimal(0))

    paid = total("payees")
    return {
        "periode": periode, "annee": annee, "mois": mois,
        "project_id": project_id, "project_name": project_name,
        "chiffre_affaires": round(ca, 2), "facture_ttc": billed,
        "depenses": total("ttc"), "depenses_ht": round(total("ht"), 2),
        "depenses_payees": paid, "depenses_impayees": total("impayees"),
        "depenses_sans_projet": unassigned, "reglements_sans_date": fallback_count,
        "depenses_par_categorie": [categories[name] for name in sorted(categories, key=str.casefold)],
        "benefice": round(ca - total("ht"), 2), "encaisse": round(receipts, 2),
        "solde_periode": round(receipts - paid, 2),
        "nb_factures": count, "a_encaisser": round(outstanding, 2),
    }


@analytics_router.get("/rapports")
async def rapports(periode: Period = "mensuel", annee: ReportYear = None, mois: ReportMonth = None,
                   project_id: str | None = None, user=protect):
    now = date.today()
    return await _rapport_data(periode, annee or now.year, mois or now.month, project_id)


def _fmt(v):
    return f"{v:,.2f}".replace(",", " ").replace(".", ",") + " DH"


@analytics_router.get("/rapports/pdf")
async def rapport_pdf(periode: Period = "mensuel", annee: ReportYear = None, mois: ReportMonth = None,
                      project_id: str | None = None, user=protect):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

    now = date.today()
    annee = annee or now.year
    mois = mois or now.month
    data = await _rapport_data(periode, annee, mois, project_id)
    label = {"mensuel": f"{MONTHS_FR_FULL[mois - 1]} {annee}",
             "trimestriel": f"T{(mois - 1) // 3 + 1} {annee}",
             "annuel": f"Année {annee}"}[periode]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=16 * mm, bottomMargin=16 * mm,
                            leftMargin=15 * mm, rightMargin=15 * mm)
    styles = getSampleStyleSheet()
    burgundy = colors.HexColor("#451119")
    title = ParagraphStyle("title", parent=styles["Heading1"], textColor=burgundy)
    sub = ParagraphStyle("sub", parent=styles["Normal"], textColor=colors.HexColor("#475569"))
    small = ParagraphStyle("small", parent=styles["Normal"], fontSize=9)

    def table(rows, widths):
        result = Table(rows, colWidths=[width * mm for width in widths], repeatRows=1)
        result.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), burgundy),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAF7F1")]),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        return result

    rows = [
        ["Indicateur", "Valeur"],
        ["Factures émises", str(data["nb_factures"])],
        ["Facturé HT", _fmt(data["chiffre_affaires"])],
        ["Facturé TTC", _fmt(data["facture_ttc"])],
        ["Dépenses HT", _fmt(data["depenses_ht"])],
        ["Facturé HT - dépenses HT", _fmt(data["benefice"])],
        ["Encaissements", _fmt(data["encaisse"])],
        ["Décaissements TTC", _fmt(data["depenses_payees"])],
        ["Encaissements - décaissements", _fmt(data["solde_periode"])],
        ["Reste à encaisser (toutes dates)", _fmt(data["a_encaisser"])],
    ]
    breakdown = [["Catégorie", "Nb", "Décaissé TTC", "Impayé TTC", "Engagé TTC"]]
    for row in data["depenses_par_categorie"]:
        breakdown.append([Paragraph(escape(row["categorie"]), small), str(row["nombre"]),
                          _fmt(row["payees"]), _fmt(row["impayees"]), _fmt(row["ttc"])])
    breakdown.append(["Total", str(sum(row["nombre"] for row in data["depenses_par_categorie"])),
                      _fmt(data["depenses_payees"]), _fmt(data["depenses_impayees"]), _fmt(data["depenses"])])
    elems = [Paragraph(f"{escape(COMPANY_NAME)} — Rapport financier", title),
             Paragraph(f"{label} · {escape(data['project_name'])}", sub), Spacer(1, 14),
             table(rows, [115, 60]), Paragraph("Dépenses par catégorie", styles["Heading2"]),
             table(breakdown, [54, 17, 34, 34, 36]), Spacer(1, 8)]
    if not project_id:
        elems.append(Paragraph("Dont dépenses sans projet : " + _fmt(data["depenses_sans_projet"]), sub))
    if data["reglements_sans_date"]:
        elems.append(Paragraph(f'{data["reglements_sans_date"]} règlement(s) sans date distincte. '
                               "La date de la dépense a été utilisée.", sub))
    elems += [Paragraph("Les flux suivent les dates d’encaissement et de règlement. Le nombre, "
                        "les engagements et leur part encore impayée suivent la date de la dépense. "
                        "Les décaissements peuvent concerner une autre période d’engagement.", sub),
              Spacer(1, 10), Paragraph(f"Généré le {now.strftime('%d/%m/%Y')} · Dirham marocain (DH)", sub)]
    doc.build(elems)
    buf.seek(0)
    fname = f"rapport_{periode}_{annee}_{mois}.pdf"
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f"attachment; filename={fname}"})
