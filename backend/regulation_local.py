"""Explicit local clauses from the architect's own PDF. No legal defaults.

Read -> candidate on native text -> scoped attestation -> remeasure every
variant. Neither the catalogue nor an OCR result can supply a numeric limit.
"""

from decimal import Decimal, InvalidOperation
from fractions import Fraction
import json
import re
from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from guide_rules import norm
from regulation_clauses import DETAILS
import regulation_catalog
import regulation_context
import regulation_tables
import regulation_zoning as zoning

# Pre-crosscheck receipts cannot be replayed after a change of screening policy.
BINDING_VERSION = regulation_catalog.REVISION + "/cross-page-1"
PLOT = ("city", "zone", "phase", "lot", "usage", "reference", "note")
# Exact, narrow vocabulary. Keep mixed definitions outside the numeric workflow.
LABELS = {
    "stair_width": ("Largeur minimale de volée", "Minimum flight width"),
    "stair_rise": ("Hauteur maximale de marche", "Maximum riser height"),
    "stair_going": ("Giron minimal", "Minimum going"),
    "window_width": ("Largeur brute minimale de baie de fenêtre", "Minimum rough window opening width"),
    "height": ("Hauteur totale maximale", "Maximum total height"),
    "coverage": ("Emprise maximale du RDC", "Maximum ground coverage"),
    "court_area": ("Surface minimale de cour", "Minimum courtyard area"),
    "court_span": ("Petit côté minimal de cour", "Minimum short side of courtyard"),
    "front_setback": ("Recul minimal sur rue", "Minimum street setback"),
    "back_setback": ("Recul minimal au fond", "Minimum rear setback"),
    "left_setback": ("Recul minimal à gauche", "Minimum left setback"),
    "right_setback": ("Recul minimal à droite", "Minimum right setback"),
}
RULES = {
    ("height", "maximum", "m"): ["height"],
    ("coverage", "maximum", "%"): ["coverage"],
    ("court", "minimum", "m²"): ["court_area"],
    ("court", "minimum", "m"): ["court_span"],
    ("setback", "minimum", "m"): [k for k in LABELS if k.endswith("_setback")],
}
MM = {"mm": 1, "cm": 10, "m": 1000}
RULES.update({(k, sense, unit): [k] for k, sense in DETAILS.items() for unit in MM})
UNITS = {
    "m2": "m²",
    "mètre": "m",
    "mètres": "m",
    "م": "m",
    "متر": "m",
    "أمتار": "m",
    "م²": "m²",
    "م2": "m²",
    "م٢": "m²",
    "متر مربع": "m²",
    "أمتار مربعة": "m²",
    "mètres carrés": "m²",
    "mètre carré": "m²",
    "٪": "%",
}
DECIMAL = re.compile(r"\d{1,5}(?:[.,٫]\d{1,3})?")


def _pack(key, payload):
    raw = json.dumps(
        dict(payload, version=BINDING_VERSION), ensure_ascii=False, separators=(",", ":")
    ).encode()
    return key.encrypt(raw).decode()


def _open(key, receipt):
    try:
        record = json.loads(key.decrypt(receipt.encode()))
        if record["version"] != BINDING_VERSION:
            raise ValueError
        return record
    except (ValueError, InvalidToken, KeyError) as exc:
        raise HTTPException(
            422, "Justificatif périmé ou étranger au projet. Relisez le PDF. / Reopen this project's PDF."
        ) from exc


def _scope_labels(text):
    # Only explicit labelled lines count. A multi-zone page is for manual review.
    found = {}
    for raw in text.splitlines():
        m = re.fullmatch(
            r"\s*(commune|zone|tranche|lot|جماعة|المنطقة|الشطر|القطعة)(?:\s*[:：]\s*| de | d[’\x27]|\s+)(.{1,80}?)\s*",
            raw,
            re.I,
        )
        if m and not re.search(r"[|│;؛\t]", raw):
            key = {
                "commune": "city",
                "tranche": "phase",
                "جماعة": "city",
                "المنطقة": "zone",
                "الشطر": "phase",
                "القطعة": "lot",
            }.get(m[1].lower(), m[1].lower())
            clean = norm if key == "city" else zoning.code
            found.setdefault(key, set()).add(clean(m[2].strip().rstrip(".")))
    return {k: sorted(values) for k, values in found.items()}


def _proof(page, proposal, key, context, row=None):
    warnings = context.screen(proposal)
    if warnings:
        if row is not None:
            row["warnings"].extend(warnings)
        known = page.setdefault("link_cautions", [])
        known.extend(msg for msg in warnings if msg not in known)
        return None
    proof = _pack(key, dict(proposal, document_pages=context.total))
    return proof if len(proof) <= 6000 else None


def _zoned_rows(page, scope, fingerprint, key, context):
    """Retain the original header, row and column alongside signed evidence."""
    text = page["text"]
    rows = regulation_tables.parse_tables(text, source=page["source"])
    if not rows:
        return []
    article = None
    for n, line in enumerate(text.splitlines()[:rows[0]["header_line"]-1], 1):
        marker = regulation_catalog.marker(line.strip())
        if marker:
            article = (n, marker[1]) if marker[0] == "article" else None
    for row in rows:
        if not article:
            row["warnings"].append("Article absent ou incertain.")
        if "zone" in scope and scope["zone"] != [zoning.code(row["zone"])]:
            row["warnings"].append("La ligne contredit la zone indiquée en dehors du tableau.")
        if row["warnings"]:
            continue
        row["nearby_article"] = article[1]
        cols = {k: row[k] for k in ("zone", "header", "header_line", "column")}
        proposal = dict(
            targets=[row["target"]], fingerprint=fingerprint, page=page["page"],
            acts=zoning.declared_act(text), line=row["line"], article=article[1], article_line=article[0],
            excerpt=row["excerpt"], scope=dict(scope, zone=[zoning.code(row["zone"])]),
            value=row["value"], unit=row["unit"], table=cols,
        )
        proof = _proof(page, proposal, key, context, row)
        if proof:
            row["local"] = dict(targets=proposal["targets"], unit=row["unit"], proof=proof)
    return rows


def decorate(batch, key, *, pdf=None):
    if batch["matches"]:
        return batch
    context = None
    for page in batch["pages"]:
        if page["source"] != "text":
            continue
        scope = _scope_labels(page["text"])
        text = page["text"]
        cautions = regulation_tables.page_cautions(text)
        cautions.extend(regulation_context.status_cautions(text))
        if cautions:
            page["link_cautions"] = cautions
            continue
        is_table = re.search(r"[|│\t]|[؛;](?= *[^\n\r ])", text)
        if not is_table and not page["prescriptions"]:
            continue
        if context is None:
            context = regulation_context.CrossCheck(batch, pdf)
        if is_table:
            page["zone_rows"] = _zoned_rows(page, scope, batch["fingerprint"], key, context)
            if not page["zone_rows"]:
                page["link_cautions"] = ["Tableau ou séparation incertaine. Vérifier les lignes et les unités."]
            continue
        for hint in page["prescriptions"]:
            if hint["warnings"] or not hint["nearby_article"] or hint["source"] != "text":
                continue
            unit = UNITS.get(hint["unit"].casefold(), hint["unit"].casefold())
            keys = RULES.get((hint["field"], hint.get("qualifier"), unit))
            if not keys:
                continue
            if hint["field"] == "setback":
                directions = {"sur rue": "front", "au fond": "back", "à gauche": "left", "à droite": "right"}
                specified = [
                    side + "_setback"
                    for label, side in directions.items()
                    if label in hint["excerpt"].casefold()
                ]
                if len(specified) > 1:
                    continue
                keys = specified or keys
            # A width or a depth is not necessarily the shortest dimension.
            if "court_span" in keys and not re.search(
                r"petit c[oô]t[ée]|dimension minimale|plus petite dimension", hint["excerpt"], re.I
            ):
                continue
            try:
                value = Decimal(hint["value"].replace(",", ".").replace("٫", "."))
            except (InvalidOperation, AttributeError):
                continue
            if not value.is_finite() or not 0 < value <= (100 if unit == "%" else 99999):
                continue
            if not DECIMAL.fullmatch(format(value, "f")):
                continue
            proposal = dict(
                targets=keys, acts=zoning.declared_act(text),
                fingerprint=batch["fingerprint"],
                page=page["page"],
                line=hint["line"],
                article=hint["nearby_article"],
                excerpt=hint["excerpt"],
                scope=scope,
                value=str(value),
                unit=unit,
            )
            proof = _proof(page, proposal, key, context)
            if proof:
                hint["local"] = dict(targets=keys, unit=unit, proof=proof)
    return batch


def bind(form, read_key, approval_key):
    item = _open(read_key, form.proof)
    if (
        not form.checked
        or form.target not in item["targets"]
        or not re.search(r"\b(?:19|20)\d{2}\b", form.edition)
    ):
        raise HTTPException(
            422, "Vérifiez la définition et l’année de l’édition. / Verify definition and edition year."
        )
    plot = {k: getattr(form.plot, k) for k in PLOT}
    if not all(plot.values()) or any(
        v != [(norm if k == "city" else zoning.code)(plot[k])] for k, v in item["scope"].items()
    ):
        raise HTTPException(
            422,
            "Parcelle incomplète, différente ou ambiguë sur la page. / Incomplete, conflicting or ambiguous parcel.",
        )
    if not DECIMAL.fullmatch(form.readback) or Decimal(
        form.readback.replace(",", ".").replace("٫", ".")
    ) != Decimal(item["value"]):
        raise HTTPException(
            422, "La valeur relue diffère de l’extrait. Vérifiez l’unité. / Check value and unit."
        )
    record = dict(item, plot=plot, edition=form.edition, target=form.target)
    review = getattr(form, "zoning", None)
    years = [int(y) for y in re.findall(r"\b(?:19|20)\d{2}\b", form.edition)]
    today = zoning.today_local()
    if any(y > today.year for y in years):
        raise HTTPException(422, "Édition future à vérifier. / Future edition.")
    quoted = zoning.declared_act(form.edition)
    acts = item.get("acts") or []
    if acts or quoted:
        if not review or any(a not in zoning.declared_act(review.act) for a in acts+quoted):
            raise HTTPException(422, "Vérifiez le numéro de l’acte cité. / Verify cited instrument.")
    if item.get("table") and not review:
        raise HTTPException(422, "Vérifiez le plan et la note avant de lier le tableau. / Review zoning first.")
    if review:
        zoning.verify(review, plot)
        if max(years) > int(review.checked_on[:4]):
            raise HTTPException(422, "Édition postérieure à la vérification. / Edition after review.")
        record["zoning"] = review.model_dump()
    receipt = _pack(approval_key, record)
    if len(receipt) > 6000:
        raise HTTPException(422, "Références trop longues. Abrégez les libellés. / Shorten the references.")
    return dict(record, receipt=receipt)


def resolve(receipts, territory, approval_key):
    records = []
    for token in receipts:
        item = _open(approval_key, token)
        if any(territory.get(k) != v for k, v in item["plot"].items()):
            raise HTTPException(
                422,
                "Parcelle modifiée. Retirez les règles liées et relisez leur source. / Parcel changed. Review linked rules.",
            )
        if item.get("zoning") != territory.get("zoning"):
            raise HTTPException(422, "Plan ou note modifiés. Relire les pièces. / Recheck changed zoning.")
        if item.get("zoning"):
            zoning.verify(item["zoning"], item["plot"])
        records.append(item)
    return records


def _detail(stack, key):
    """Limiting drawn dimension (exact millimetres, storey). No partial passes."""
    measures = []
    if key == "window_width":
        from residential_climate import _bays
        try:
            windows = [o for p in stack for o in p["openings"] if o["kind"] == "window"]
            if any(o["box"][0] >= o["box"][2] or o["box"][1] >= o["box"][3] for o in windows):
                return None
            bays, _, _ = _bays(stack, None)
            if not bays or len(bays) != len(windows):
                return None
            for bay in bays:
                length = bay["width_mm"]
                if type(length) is not int or length <= 0:
                    return None
                measures.append((Fraction(length), bay["level"]))
        except (IndexError, KeyError, TypeError, ValueError):
            return None
    else:
        for i, p in enumerate(stack):
            stairs = (p.get("level") or {}).get("stairs") or {}
            if stairs.get("up") is not (i < len(stack)-1):
                return None
            if not stairs["up"]:
                continue
            dimension = {"stair_rise": "floor_height_mm", "stair_width": "flight_width_mm",
                         "stair_going": "going_mm"}[key]
            length = stairs.get(dimension)
            count = stairs.get("risers") if key == "stair_rise" else 1
            if not all(type(n) is int and n > 0 for n in (length, count)):
                return None
            if key == "stair_rise" and length != p.get("height_mm"):
                return None
            measures.append((Fraction(length, count), p.get("label", "")))
    limit = min if DETAILS[key] == "minimum" else max
    return limit(measures, key=lambda m: m[0], default=None)


def compare(records, checks, ctx, plans, doc, paused, lang):
    """No mixing declared thresholds with signed evidence, no partial success on missing geometry."""
    from regulation_checks import _coverage, _section, _void, _rule, _number

    def t(fr, en):
        return fr if lang == "fr" else en

    def fmt(v):
        return _number(v).replace(".", ",") if lang == "fr" else _number(v)

    for item in records:
        key = item["target"]
        cap = Decimal(item["value"])
        unit = item["unit"]
        title = t(*LABELS[key])
        source = (
            f"{item['edition']} · {item['article']} · p. {item['page']} · l. {item['line']}"
            f" · PDF {item['fingerprint'][:16]}"
        )
        provenance = {
            k: item[k]
            for k in ("fingerprint", "article", "page", "line", "excerpt", "value", "unit", "edition", "plot")
        }

        provenance["document_pages"] = item["document_pages"]
        if item["document_pages"] > 1:
            source += t(f" · contrôle croisé sur {item['document_pages']} pages",
                        f" · cross-check across {item['document_pages']} pages")
        if item.get("table"):
            provenance["table"] = item["table"]
            source += f" · zone {item['table']['zone']} · col. {item['table']['column']}"
        if item.get("zoning"):
            provenance["zoning"] = item["zoning"]

        def add(status, detail, variant=None, blocking=False):
            row = dict(
                code="local_" + key,
                label=title,
                source=source,
                status=status,
                detail=detail,
                blocking=blocking,
                evidence=provenance,
            )
            if variant is not None:
                row["variant"] = variant
            if key=="height" and status=="checked":
                row["limit_mm"] = format(cap*1000, "f")
            checks.append(row)

        values = {
            (Decimal(r["value"]) * MM[r["unit"]] / MM[unit] if key in DETAILS else Decimal(r["value"]))
            for r in records if r["target"] == key
        }
        unclear = False
        if key == "height":
            limit, _, unclear = _rule(doc, "maximum", ctx["usage"])
            if limit is not None:
                values.add(Decimal(str(limit)))
        manual = (
            ctx.get("max_coverage_pct")
            if key == "coverage"
            else ctx.get("measurements", {}).get("max_height" if key == "height" else key)
        )
        if ctx.get("confirmed") and manual is not None:
            values.add(Decimal(str(manual)))
        if len(values) > 1:
            add(
                "warning",
                t("Seuils contradictoires. Relire les pièces.", "Conflicting thresholds. Review sources.")
                + " · "
                + " / ".join(fmt(n) for n in sorted(values))
                + " "
                + unit,
                blocking=True,
            )
            continue
        if paused or any(c["code"] == "usage" and c["blocking"] for c in checks):
            add(
                "warning",
                t(
                    "Comparaison suspendue. Vérifiez le lot et le périmètre.",
                    "Check parcel and scope before comparison.",
                ),
                blocking=True,
            )
            continue
        if not plans:
            add("missing", t("En attente des tracés.", "Awaiting plans."))
        for i, stack in enumerate(plans):
            actual = None
            denominator = Decimal(1)
            level = ""
            if key in DETAILS:
                measured = _detail(stack, key)
                if measured:
                    length, level = measured
                    actual = Decimal(length.numerator)
                    denominator = Decimal(length.denominator * MM[unit])
            elif key == "height":
                h = _section(stack)
                if h:
                    actual = Decimal(h+(ctx.get("ground_rise_mm") or 0)) / 1000
            elif key.startswith("court_"):
                void = _void(stack)
                if void and all(_coverage(p) for p in stack[void[0] :]):
                    _, w, d, _ = void
                    actual = Decimal(w * d) / 1000000 if key == "court_area" else Decimal(min(w, d)) / 1000
            elif stack:
                geom = _coverage(stack[0])
                if geom and key == "coverage":
                    actual, denominator = geom["built"] * 100, geom["plot"]
                elif geom and not stack[0].get("parcel"):
                    actual = geom[key] / 1000
            if actual is None or denominator <= 0:
                add(
                    "warning",
                    t("Mesure indisponible pour cette géométrie.", "Cannot measure this geometry."),
                    i,
                    True,
                )
                continue
            upwards = DETAILS[key] == "minimum" if key in DETAILS else key not in ("height", "coverage")
            fail = actual < cap * denominator if upwards else actual > cap * denominator
            sign = ("<" if fail else "≥") if upwards else (">" if fail else "≤")
            rounded = (actual / denominator).quantize(Decimal("0.000001"))
            label = ("≈ " if rounded * denominator != actual else "") + fmt(rounded)
            msg = f"{label} {unit} {sign} {fmt(cap)} {unit}"
            if level:
                msg += f" · {level}"
            if key == "window_width":
                msg += t(" · Largeur brute seule. Vitrage et ventilation à vérifier.",
                         " · Rough width only. Check glazing and ventilation.")
            if unclear:
                msg += t(
                    " · Le cahier présente une autre lecture à vérifier.", " · Check ambiguous specification."
                )
            add("warning" if fail or unclear else "checked", msg, i, fail)
