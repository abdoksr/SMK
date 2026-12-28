"""P16. Compare parcel evidence to generated plates, without changing geometry.

Only signed lot evidence or explicitly confirmed local measurements supply
numbers. The catalogue may suggest reviews, never prescribe a dimension.
'checked' is a single arithmetic comparison, never a decision on the project.
"""
from collections import Counter
from decimal import Decimal
from math import isfinite

from guide_rules import applies, norm


def _text(value):
    return " ".join(value.split())[:180] if isinstance(value, str) else ""


def _mm(value):
    """Keep exact decimal metres up to the comparison (no rounded passes)."""
    if type(value) in (float, int) and 0 < value <= 100000 and isfinite(value):
        return Decimal(str(value)) * 1000


def _number(mm):
    return format(Decimal(mm).normalize(), 'f')


def _section(stack):
    # Both stepped families include the rooftop plate.
    if len(stack) not in (4,5):
        return None
    top = 0
    for p in stack:
        h = p.get('height_mm')
        if type(h) is not int or h <= 0 or p.get('elevation_mm') != top:
            return None
        top += h
    return top


def _void(stack):
    start = next((i for i, p in enumerate(stack) if p.get('court_mm')), None)
    if start is None:
        return None
    rect = stack[start]['court_mm']
    if len(rect) != 4 or any(p.get('court_mm') != rect for p in stack[start:]):
        return None
    x, y, right, back = rect
    site_w = _mm(stack[start].get('width'))
    site_d = _mm(stack[start].get('depth'))
    if (site_w is None or site_d is None or not (0 <= x < right <= site_w and 0 <= y < back <= site_d)):
        return None
    if stack[start].get("parcel",{}).get("shoulder"):
        from parcel_geometry import Parcel
        polygon = Parcel(**stack[start]["parcel"])
        if back != site_d or (x != polygon.inset if polygon.left else right != polygon.core):
            return None
        return start, right-x, back-y, polygon.side
    if x and y and right < site_w and back < site_d:
        return start, right-x, back-y, 'center'
    if back != site_d or (x and right != site_w):
        return None
    return start, right-x, back-y, 'left' if not x else 'right'


_SETBACKS = {
    'front_setback': ('Recul côté rue', 'Street setback'),
    'back_setback': ('Recul au fond', 'Rear setback'),
    'left_setback': ('Recul à gauche', 'Left setback'),
    'right_setback': ('Recul à droite', 'Right setback'),
}


def _coverage(ground):
    """Measure the ground outline with holes, without inferring a legal definition.

    Origin on the street, x right and y into the lot. Both the plate and
    its void must agree with the drawn polygons before using any measures.
    """
    from shapely import Polygon, box, union_all, GEOSException
    try:
        width, depth = _mm(ground['width']), _mm(ground['depth'])
        if width is None or depth is None:
            return None
        plot = box(0, 0, float(width), float(depth))
        if ground.get("parcel"):
            from parcel_geometry import shell
            shell(ground)
            plot = Polygon(ground["plot_mm"])
        parts = [Polygon(cell['polygon']) for cell in ground['cells']]
        for key in ('walls','partitions'):
            parts.extend(Polygon(p) for p in ground['geometry'][key])
        parts.extend(box(*o['box']) for o in ground['openings'] if o['kind'] != 'open')
        if not parts or any(not p.is_valid or p.is_empty for p in parts):
            return None
        outline = union_all(parts)
        if (not plot.covers(outline) or not outline.area or not outline.is_valid
                or outline.area != sum(g.area for g in parts)):
            return None
        ground_mask = plot
        if ground.get("parcel"):
            expected, _ = shell(ground)
            if not expected.equals(outline):
                return None
            ground_mask = expected.union(box(*ground["court_mm"]))
        void = ground.get('court_mm')
        if void and (outline.intersection(box(*void)).area or
                     not outline.boundary.covers(box(*void).boundary.difference(ground_mask.boundary))):
            return None
        left, front, right, back = [Decimal(str(t)) for t in outline.bounds]
        return dict(front_setback=front, back_setback=depth-back,
                    left_setback=left, right_setback=width-right,
                    built=Decimal(str(outline.area)), plot=Decimal(str(plot.area)))
    except (ValueError, TypeError, KeyError, IndexError, GEOSException):
        return None


def _rule(doc, code, kind):
    """Return the unique typed rule, source pages and evidence ambiguity."""
    rows = [r for r in (doc or {}).get('rules', [])
            if r.get('code') == code and applies(r.get('kind'), kind)]
    if not rows:
        return None, '', False
    pages = ', '.join(str(i) for i in sorted({r['page'] for r in rows}))[:80]
    value = rows[0].get('number')
    uncertain = any(r.get('read') == 'ocr' or r.get('number') != value for r in rows)
    return None if uncertain else value, ' p. '+pages, uncertain


def assess(context, result, plans, doc, survey, lang='fr', *, local_rules=()):
    """Pure function. The input context contains unverified project declarations."""

    def t(fr, en):
        return fr if lang == 'fr' else en

    def m(mm):
        s = _number(Decimal(mm)/1000)
        return (s.replace('.', ',') if lang == 'fr' else s)+' m'

    checks = []
    def add(code, status, label, detail, source, variant=None, *, blocking=False):
        item = dict(code=code, status=status, label=label, detail=detail, source=source,
                    blocking=bool(blocking))
        if variant is not None:
            item['variant'] = variant
        checks.append(item)

    ctx = context or {}
    city, zone, lot, phase, usage, ref, note = (
        _text(ctx.get(k)) for k in ('city','zone','lot','phase','usage','reference','note'))
    if ctx.get('zoning'):
        from regulation_zoning import assessment
        assessment(ctx, lang, add)
    raw = ctx.get('measurements') or {}
    fields = ('court_width','court_depth','road_width','max_height',*_SETBACKS)
    coverage = ctx.get('max_coverage_pct')
    valid_pct = type(coverage) in (float, int) and 0 < coverage <= 100 and isfinite(coverage)
    dims = {k: _mm(raw.get(k)) for k in fields} if isinstance(raw, dict) else {}
    supplied = [k for k in fields if isinstance(raw, dict) and raw.get(k) is not None]
    missing = [name for name, v in ((t('commune','municipality'),city),(t('zone','zone'),zone),
              ('lot',lot),(t('tranche','phase'),phase),(t('type','type'),usage),
              (t('référence locale','local reference'),ref)) if not v]
    local = t('Dossier du lot','Parcel file')
    specs = t('Cahier du lotissement','Subdivision specifications')
    survey_name = t('Plan d’impact','Approved site plan')
    outside = any((c.get('climate') or {}).get('city') == 'Marrakech' for c in result.get('choices', [])) and (
        bool(city) and norm(city) not in ('marrakech','marrakesh','مراكش'))
    add('scope', 'warning' if outside else 'missing' if missing else 'review',
        t('Périmètre du projet','Project scope'),
        t('La commune saisie contredit Marrakech dans la demande.','Municipality differs from Marrakech in the brief.') if outside
        else t('À préciser · ','Missing · ')+', '.join(missing) if missing else
        t(f'{city} · {zone} · tranche {phase} · lot {lot} · {usage}. Vérifier le zonage sur le plan approuvé.',
          f'{city} · {zone} · phase {phase} · lot {lot} · {usage}. Verify zoning on the approved plan.'), ref or local, blocking=outside)
    if not note:
        add('note','missing',t('Note de renseignements urbanistiques','Planning information note'),
            t('Recouper le secteur et la version du règlement avec la note du terrain.',
              'Check the sector and planning rules edition against the parcel note.'), local)
    else:
        add('note','review',t('Note de renseignements urbanistiques','Planning information note'),
            t('Vérifier la zone et la validité de la note.','Check the zone and validity of the note.'),note)
    # A municipal reference outside the selected city must not confer authority.
    selected = ctx.get('source_ids') or []
    if selected:
        import regulation_catalog
        for row in regulation_catalog.items():
            if row['id'] not in selected:
                continue
            scope = row['scope']
            excluded = scope == 'Casablanca' and (outside or norm(city) not in ('casablanca','الدار البيضاء'))
            if excluded:
                msg = t('Portée limitée à Casablanca. Aucune cote transférée à ce terrain.',
                        'Casablanca only. No dimension transferred to this parcel.')
            elif scope == 'Guide':
                msg = t('Recommandations à distinguer des dispositions opposables.',
                        'Distinguish recommendations from binding requirements.')
            else:
                msg = t(f'{scope} · Vérifier la version, le champ et les exceptions avant usage.',
                        f'{scope} · Check the edition, scope and exceptions before use.')
            add('source_'+row['id'],'excluded' if excluded else 'review',row['title'],msg,row['reference'])

    selection = result.get('selected_lot') or {}
    number = selection.get('number') or lot
    matches = [r for r in (doc or {}).get('lots', []) if r['number'].upper() == number.upper()]
    blocked = any(r.get('status') == 'blocked' for r in result.get('rules', []))
    ambiguous = (len(matches)>1 or any({'duplicate','conflicting'} & set(r['flags']) for r in matches)
                 or (not selection and blocked))
    mismatch = ((lot and number.upper() != lot.upper())
                or (phase and selection.get('phase') and phase != selection['phase'])
                or (usage and selection.get('kind') and selection['kind'] != usage))
    valid_lot = bool(selection and len(matches)==1 and not (ambiguous or mismatch))
    if doc:
        label = t('Ligne du lot','Lot row')
        if ambiguous or mismatch or (number and not matches):
            add('lot','warning',label,t('Ligne absente, répétée ou incompatible avec la tranche, le lot ou le type. Comparaison suspendue.',
                                        'Missing, duplicate or inconsistent lot, phase or type. Comparison suspended.'),specs,blocking=ambiguous or mismatch)
        elif not valid_lot:
            add('lot','missing',label,t('Confirmer la ligne et le type sur le document.','Confirm the lot row and type on the document.'),specs)
        else:
            row = matches[0]
            review = bool(row['flags'] or not row.get('phase') or row.get('kind') != selection.get('kind'))
            add('lot','review' if review else 'checked',label,
                f"Lot {number} · {selection['kind']} · "+t('Relire les mentions et la tranche.','Check annotations and phase.')
                if review else t('Ligne unique confirmée dans le dialogue.','Unique row confirmed in the dialogue.'),
                specs+f" p. {row['page']}")
    comparison = result.get('impact_comparison') or {}
    collision = bool((survey or {}).get('conflicts') or comparison.get('status') == 'conflict')
    site = (survey or {}).get('fields') or {}
    if site.get('lot') and number and str(site['lot']).upper() != number.upper():
        collision = True
    if collision:
        add('impact','warning',survey_name,t('Cotes ou lot contradictoires. Relire le plan original.',
                                           'Conflicting measurements or lot. Review the original.'),local,blocking=True)
    elif comparison.get('status') != 'match':
        add('impact','missing',survey_name,t('Vérifier limites, cotes, cour et saillies sur le plan approuvé.',
                                           'Check boundaries, dimensions, court and projections on the approved plan.'),local)
    else:
        add('impact','review',survey_name,t('Libellés concordants. Vérifier l’original et son approbation.',
                                           'Matching labels. Verify the original and its approval.'),local)
    paused = bool(outside or collision or (doc and not valid_lot))
    confirmed = (ctx.get('confirmed') is True and not missing and not paused
                 and usage in ('R+2','R+2 C','R+3','R+3 C')
                 and (coverage is None or valid_pct)
                 and all(dims.get(k) is not None for k in supplied))
    tentative = dims if not confirmed else {}
    if (supplied or coverage is not None) and not confirmed:
        add('evidence','missing',t('Cotes saisies','Entered measurements'),
            t('Compléter le périmètre et confirmer les mesures sur la pièce de référence avant comparaison.',
              'Complete the scope and confirm the measurements against the original before comparison.'),ref or local)
    if not confirmed:
        dims = {}
    if not plans:
        add('geometry','missing',t('Géométrie','Geometry'),
            t('Aucun plan disponible à comparer.','No plan available for comparison.'),local)
    if any(c['role']=='retail' for stack in plans if stack for c in stack[0].get('cells',[])) or usage.endswith(' C'):
        add('mixed','review', t('Usage mixte','Mixed use'),
            t('Vérifier les accès, le départ de cour, la hauteur libre du commerce et l’ordonnancement des façades.',
              'Review access, courtyard base, shop headroom and approved facade design.'),local)
    for i, stack in enumerate(plans):
        height = _section(stack)
        if height is None:
            add('geometry','review',t('Coupe','Section'),t('Coupe de la construction non vérifiable.','No verifiable building section.'),local,i)
            continue
        shop = any(c['role']=='retail' for c in stack[0]['cells'])
        kind = f'R+{len(stack)-2}'+(' C' if shop else '')
        if (usage and usage != kind) or (selection and selection.get('kind') != kind):
            add('usage','warning',t('Usage dessiné','Drawn use'),
                t(f'{kind} dessiné. Vérifier le type du lot.',f'{kind} drawn. Check the lot type.'),local,i,blocking=True)
            continue
        if paused:
            continue
        requested = [k for k in _SETBACKS if k in supplied]
        if confirmed and (requested or coverage is not None):
            shape = _coverage(stack[0])
            if not shape:
                add('footprint','warning',t('Emprise au RDC','Ground footprint'),
                    t('Géométrie du RDC incohérente. Comparaison suspendue.',
                      'Inconsistent ground geometry. Comparison suspended.'),ref,i,blocking=True)
            else:
                for key in requested:
                    distance, threshold = shape[key],dims[key]
                    short = distance < threshold
                    add(key,'warning' if short else 'checked',t(*_SETBACKS[key]),
                        m(distance)+(' < ' if short else ' ≥ ')+m(threshold)
                        +t(' · RDC, vu depuis la rue.', ' · Ground floor seen from the street.'),
                        ref,i,blocking=short)
                if coverage is not None:
                    limit_pct = Decimal(str(coverage))
                    built, plot = shape['built'], shape['plot']
                    above = built*100 > limit_pct*plot
                    def local_num(v):
                        return _number(v).replace('.',',') if lang=='fr' else _number(v)
                    expr = local_num(built/1000000)+' m² / '+local_num(plot/1000000)+' m²'
                    # Show the exact ratio when short, otherwise keep the
                    # exact expression and put the approximation separately.
                    ratio_pct = built*100/plot
                    rounded = ratio_pct.quantize(Decimal('0.001'))
                    exact = rounded*plot == built*100
                    if exact:
                        expr += ' = '+local_num(rounded)+' %'
                    expr += (' > ' if above else ' ≤ ')+local_num(limit_pct)+' %'
                    if not exact:
                        expr += ' (≈ '+local_num(rounded)+' %'+t(' dessiné', ' drawn')+')'
                    add('coverage','warning' if above else 'checked',t('Emprise au RDC','Ground footprint'),
                        expr
                        +t(' · Murs inclus, cour ouverte au RDC déduite. Vérifier la définition locale.',
                           ' · Including walls and excluding the open ground court. Check the local definition.'),
                        ref,i,blocking=above)
        limit, page, unclear = _rule(doc, 'maximum', kind)
        ceiling = _mm(limit)
        rise = ctx.get("ground_rise_mm") or 0
        height += rise
        manual = dims.get('max_height')
        source = specs+page if page else ref or local
        title = t('Hauteur totale','Total height')
        contrary = manual is not None and ceiling is not None and ceiling != manual
        if unclear and manual is not None and height > manual:
            # A transcription reviewed against its own local reference is
            # independent of an unreadable or ambiguous subdivision clause.
            add('height','warning',title,
                m(height)+' > '+m(manual)+t(' · Plafond relu dépassé. Revoir aussi le cahier.',
                                             ' · Confirmed limit exceeded. Review the specifications as well.'),
                ref,i,blocking=True)
        elif unclear or contrary:
            add('height','warning',title,t('Plafond incertain ou contradictoire. Aucun seuil retenu.',
                                           'Conflicting or uncertain height limit. No limit applied.'),source,i,
                blocking=contrary)
        elif 'max_height' in supplied and not confirmed and (not ceiling or height <= ceiling):
            draft = tentative.get('max_height')
            exceeds = draft is not None and height > draft
            msg = m(height)+(' > '+m(draft) if exceeds else '')
            add('height','warning' if exceeds else 'missing',title,
                msg+t(' · Plafond saisi non confirmé. Vérifier la source.',
                      ' · Unconfirmed entered limit. Review the source.'),local,i)
        elif ceiling or manual:
            cap = ceiling or manual
            formula = ((m(rise)+' + ') if rise else '')+' + '.join(m(p['height_mm']) for p in stack)+f' = {m(height)}'
            add('height','checked' if height <= cap else 'warning', title,
                formula+(' ≤ ' if height <= cap else ' > ')+m(cap)+t('. Vérifier le niveau de référence.',
                                                                    '. Check the elevation datum.'),source,i,blocking=height>cap)
            checks[-1].update(limit_mm=_number(cap), measured_mm=height, remaining_mm=_number(cap-height))
        else:
            add('height','missing',title,m(height)+t(' dessinés. Plafond à documenter.',' drawn. Document the height limit.'),source,i)

        void = _void(stack)
        if not void:
            add('court','warning',t('Cour','Court'),t('Vide absent ou décalé entre niveaux.','Missing or misaligned court.'),
                local,i,blocking=True)
            continue
        start, width, depth, side = void
        measured = [dims.get('court_width'),dims.get('court_depth')]
        target = site.get('court') or [site.get('court_width'),site.get('court_depth')]
        detected = [_mm(v) for v in target]
        read_back = comparison.get('status') == 'match'
        verified = detected if read_back else [None,None]
        from_plan = any(verified)
        conflict = any(a and b and a!=b for a,b in zip(measured,detected))
        expected = [a or b for a,b in zip(measured,verified)]
        actual = [width,depth]
        mismatch = any(v is not None and v!=actual[j] for j,v in enumerate(expected))
        misplaced = site.get('side') and site.get('side') != side
        pending = not confirmed and any(k in supplied for k in ('court_width','court_depth'))
        status = ('warning' if misplaced or mismatch or conflict else
                  'checked' if all(expected) and not pending else 'missing')
        reference = ' × '.join(m(v) if v else '?' for v in expected)
        detail = f'{m(width)} × {m(depth)} · '+t('relevé ','reference ')+reference
        if conflict:
            detail += t('. Désaccord entre relevé et document.','. Measurements and drawing disagree.')
        if misplaced:
            detail += t('. Côté opposé à celui du plan.', '. Wrong side of the plot.')
        add('court',status,t('Cour','Court'),detail,survey_name if from_plan else ref or local,i,
            blocking=mismatch or (read_back and (misplaced or conflict)))
        if shop:
            level, page, unclear = _rule(doc,'start',kind)
            good = level is not None and not unclear
            msg = f"R+{start}"+(f" · R+{level}" if good else t(' · À vérifier',' · Check source'))
            add('court_start',('checked' if level==start else 'warning') if good else 'review',
                t('Départ de cour','Court base'),msg,specs+page if page else local,i,blocking=good and level!=start)
        road, page, unclear = _rule(doc,'road',kind)
        street = dims.get('road_width')
        if street or page:
            detail = t('Aucune saillie dessinée. Vérifier la voie et le plan d’impact.',
                       'No projections drawn. Verify the street and site plan.')
            choices = result.get('choices', [])
            climate = (choices[i].get('climate') or {}) if i < len(choices) else {}
            proposed = _mm(climate.get('road_m'))
            status = 'review'
            if street and proposed and street != proposed:
                status = 'warning'
                detail = t('Largeurs de voie contradictoires. ', 'Conflicting street widths. ')+detail
            elif unclear:
                detail = t('Règle de saillie incertaine. ', 'Unconfirmed projection rule. ')+detail
            elif street and road and all(_mm(v) for v in road) and street >= _mm(road[0]):
                projection = _mm(road[1 if street == _mm(road[0]) else 2])
                detail = t('Voie ','Road ')+m(street)+' → '+m(projection)+'. '+detail
            add('road',status,t('Saillies','Projections'),detail,specs+page if page else ref,i,blocking=status=='warning')

    if local_rules:
        from regulation_local import compare
        compare(local_rules, checks, ctx, plans, doc, paused, lang)
    counts = Counter(r['status'] for r in checks)
    return dict(checks=checks,counts=dict(counts),blocking=any(r['blocking'] for r in checks),
                status='warning' if counts['warning'] else 'missing' if counts['missing'] else 'review')
