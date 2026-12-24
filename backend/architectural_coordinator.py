"""SMK apartment coordinator. Pure proposal search, one verified commit per drawing.

Spatial (plan_solver/CP-SAT), openings, sanitary and furnishing agents only
return options. The coordinator owns the working copies and the final choice.
No global history, client geometry, autonomous approval or network access.
"""
from copy import deepcopy
from dataclasses import dataclass
from math import isfinite
import os
from time import monotonic

from shapely.errors import GEOSException

from coordination_checks import advice, contract, inspect_plan, owner
from repair_agents import proposals
from joint_repairs import simultaneous

# Address the cause before its downstream symptoms. Structural failures
# require a new layout from the outer solver, never a cosmetic local repair.
ORDER = ("WC_CLEARANCE", "SWING_COLLISION", "COLLISION", "OBJECT_OUTSIDE", "WINDOW_BLOCKED",
         "SHOWER_WINDOW", "DOOR_SWING", "FRIDGE_MISSING", "DINING_FIT", "UNREACHABLE",
         "PASSAGE_BLOCKED", "PRIVATE_ROUTE", "BED_WINDOW", "STORAGE_ACCESS")
STRUCTURAL = {"SYMBOL_MISMATCH", "INVALID_MODEL", "INVALID_POLYGON", "OUTSIDE", "OVERLAP", "COVERAGE",
              "AREA_TOLERANCE", "AREA_MISMATCH", "WALL_POSITION", "TOTAL_AREA", "DUPLICATE_WALL",
              "OPENING_POSITION", "PARTITION_THICKNESS", "LOCKED", "DOOR_WIDTH"}
_ERRORS = (ValueError, KeyError, TypeError, ArithmeticError, StopIteration, IndexError, GEOSException)


@dataclass(frozen=True)
class Budget:
    """Per-drawing work bound. The clock is checked between atomic operations."""
    attempts: int = 16
    depth: int = 4
    seconds: float = 10.0

    def __post_init__(self):
        if not (type(self.attempts) is int and 0 <= self.attempts <= 128
                and type(self.depth) is int and 0 <= self.depth <= 8
                and isfinite(self.seconds) and 0 <= self.seconds <= 120):
            raise ValueError("Invalid architectural coordination budget")

    @classmethod
    def configured(cls):
        return cls(int(os.getenv("SMK_REPAIR_ATTEMPTS", "16")), int(os.getenv("SMK_REPAIR_DEPTH", "4")),
                   float(os.getenv("SMK_REPAIR_SECONDS", "10")))


@dataclass
class Result:
    plan: dict | None
    analysis: dict
    issues: list
    checks: list


def _revision(plan):
    from architecture_engine import digest
    return digest([plan.get(k) for k in ("envelope", "cells", "objects", "openings", "geometry", "dimensions")])


def _ticket(issue, index, status="ASSIGNED", attempt=0):
    code = issue["id"]
    severity = {"critical": "CRITICAL", "warning": "MEDIUM", "info": "INFORMATION"}.get(
        issue.get("severity"), "HIGH")
    if code in {"FOLDING_DETAIL", "ENTRANCE_VIEW"}:
        severity = "INFORMATION" if code == "FOLDING_DETAIL" else "LOW"
    if severity == "MEDIUM" and code in {"SHOWER_WINDOW", "FITTING_ACCESS", "APPROACH_SWING"}:
        severity = "HIGH"
    location = issue.get("location", "Plan")
    parts = location.split(" / ", 1)
    item = dict(issue_id=f"SMK-C{index:03d}", category=code, severity=severity, owner=owner(code),
                location=location, conflict_with=issue.get("conflict_with", parts[-1] if len(parts) > 1 else code),
                description=issue["message"], proposed_action=issue.get("suggestion", ""),
                attempt=attempt, status=status, history=["DETECTED", "ASSIGNED"])
    if status != "ASSIGNED":
        item["history"].append(status)
    for key in ("opening_index", "object_index", "cell_number", "overlap_mm2", "clearance_mm"):
        if key in issue:
            item[key] = issue[key]
    return item


def _key(issue):
    return (issue["id"], issue["location"], issue.get("opening_index", 0), issue.get("object_index", 0))


def _blocking(issues):
    return [e for e in issues if e["severity"] == "critical"]


def _analyse(plan, rules, lang, apartment, via):
    issues, checks = inspect_plan(plan, rules, lang, apartment=apartment, via_living=via)
    # Run the complementary comfort checks once the physical model is sound.
    if not _blocking(issues):
        known = {_key(e) for e in issues}
        for finding in advice(plan, lang):
            if _key(finding) not in known:
                issues.append(finding)
                known.add(_key(finding))
    return issues, checks


def _reason(code):
    return {
        "CAPACITY": "INFEASIBLE", "KITCHEN_CONFLICT": "INFEASIBLE",
        "PARTITION_EXCESS": "MODEL_LIMIT", "SCOPE": "UNSUPPORTED", "TYPOLOGY": "UNSUPPORTED",
        "UNITS": "UNSUPPORTED", "DIMENSIONS": "UNSUPPORTED", "MISSING": "REVIEW_REQUIRED",
        "LIVING_CONSENT": "REVIEW_REQUIRED", "BUDGET": "BUDGET_EXHAUSTED",
        "LAYOUT": "SEARCH_EXHAUSTED",
    }.get(code, "REVIEW_REQUIRED")


def diagnosis(issues, lang, attempts=0):
    code = issues[0]["id"] if issues else "LAYOUT"
    out = _reason(code)
    tickets = [_ticket(e, i+1, "HUMAN_REVIEW_REQUIRED") for i, e in enumerate(issues)]
    data = dict(version=1, outcome=out, checked=False, attempts=attempts, rollbacks=0, budget_exhausted=False,
                events=[], tickets=tickets)
    if code == "PARTITION_EXCESS":
        data["balance_mm2"] = issues[0]["balance_mm2"]
        data["alternatives"] = issues[0].get("trials", [])
        data["summary"] = ("Limite des distributions à deux bandes. Les ajustements sont à étudier avec "
                           "Khaoula. Le programme reste inchangé." if lang == "fr" else
                           "Two-band layout limit. Review alternative inputs with Khaoula. The brief is unchanged.")
    return data


def _priority(issue):
    code = issue["id"]
    return ORDER.index(code) if code in ORDER else len(ORDER)


def _effort(before, after):
    """Prefer fewer touched components, then less displacement at equal quality."""
    touched, shift = 0, 0
    for key in ("objects", "openings"):
        touched += abs(len(before[key])-len(after[key]))
        for old, new in zip(before[key], after[key]):
            if old != new:
                touched += 1
                a = old["box"] if key == "openings" else old["polygon"][0]
                b = new["box"] if key == "openings" else new["polygon"][0]
                shift += sum(abs(x-y) for x, y in zip(a[:2], b[:2]))
    return touched, shift


def coordinate(source, rules=(), lang="fr", *, locked_rooms=(), fixed_openings=(),
               via_living=False, apartment=True, budget=None, propose=proposals, observer=None,
               check_only=False, optimise_privacy=False):
    """Find a fully valid revision, preserving the parent on every failed edge.

    A proposal must remove at least one original conflict and introduce no
    critical one. A locally admissible step is provisional until its remaining
    conflicts have solutions. The optional observer only receives private
    copies for offline proof generation, never an editable shared reference.
    Try the normal search first. When it has no complete path, revisit
    stalled states with atomic two-object proposals under the same budget.
    A custom proposal provider remains the only provider when supplied.
    """
    budget = budget or Budget.configured()
    deadline = monotonic() + budget.seconds
    initial = deepcopy(source)
    initial.pop("coordination", None)
    locks = set(locked_rooms) | set((initial.get("revision") or {}).get("locked_rooms", ()))

    def tr(fr, en):
        return fr if lang == "fr" else en

    journal, tickets = [], []
    report = dict(version=1, outcome="SEARCH_EXHAUSTED", checked=False, tickets=tickets, events=journal,
                  attempts=0, rollbacks=0, regressions=0, loops=0, solutions=0, budget_exhausted=False)
    try:
        origin = _revision(initial)
        issues, checks = _analyse(initial, rules, lang, apartment, via_living)
    except _ERRORS:
        issues = [dict(id="INVALID_MODEL", severity="critical", location="Plan",
                       message=tr("Géométrie illisible.", "Unreadable geometry."),
                       suggestion=tr("Contrôler les données.", "Check input data."))]
        return Result(None, diagnosis(issues, lang), issues, [])

    report.update(source_revision=origin, model_revision=origin,
                  limits=dict(attempts=budget.attempts, depth=budget.depth, seconds=budget.seconds))
    critical = sorted(_blocking(issues), key=_priority)
    by_key = {}
    for issue in critical:
        ticket = _ticket(issue, len(tickets)+1)
        tickets.append(ticket)
        by_key[_key(issue)] = ticket
    seen = {origin}
    best = None
    problem = None

    def emit(action, detail, **fields):
        journal.append(dict(action=action, detail=detail, attempt=report["attempts"], **fields))

    def stop():
        if report["attempts"] >= budget.attempts or monotonic() >= deadline:
            report["budget_exhausted"] = True
            return True
        return False

    # Keep the immutable working snapshots only until this drawing finishes.
    # The stack is bounded by the original trial count plus the root.
    stalled = []

    def search(parent, revision, blocking, path, *, joint=False, followup=False):
        nonlocal best
        if len(path) >= budget.depth:
            report["budget_exhausted"] = True
            return False
        any_solution = False
        pending = {_key(i) for i in blocking}
        for target in sorted(blocking, key=_priority):
            if target["id"] not in ORDER or stop():
                break
            ticket = by_key[_key(target)]
            request = dict(ticket, lang=lang, status="REPAIRING", attempt=report["attempts"]+1)
            stream = iter((simultaneous if joint else propose)(deepcopy(parent), request))
            for _ in range(6):
                if stop():
                    return any_solution
                try:
                    description, candidate = next(stream)
                except StopIteration:
                    break
                except _ERRORS:
                    # A failed CAD transformation also consumes one trial.
                    report["attempts"] += 1
                    emit("ROLLBACK", tr("Proposition invalide.", "Invalid proposal."), reason="INVALID",
                         issue_id=ticket["issue_id"], restored=revision)
                    report["rollbacks"] += 1
                    break
                # Generating joint poses is itself a bounded atomic operation.
                # Do not start an audit if the clock ran out while proposing.
                if joint and stop():
                    return any_solution
                report["attempts"] += 1
                attempt = report["attempts"]
                ticket.update(status="REPAIRING", attempt=attempt)
                ticket["history"].append("REPAIRING")
                failed, new_issues, child = None, [], None
                try:
                    child = _revision(candidate)
                    if child in seen:
                        report["loops"] += 1
                        failed = "CYCLE"
                    elif contract(candidate, locks, fixed_openings) != protected:
                        failed = "LOCKED"
                    else:
                        seen.add(child)
                        found, verified = _analyse(candidate, rules, lang, apartment, via_living)
                        remaining = _blocking(found)
                        keys = {_key(e) for e in remaining}
                        new_issues = [e for e in remaining if _key(e) not in pending]
                        if new_issues:
                            failed = "REGRESSION"
                            report["regressions"] += 1
                        elif not keys < pending:
                            failed = "NO_PROGRESS"
                except _ERRORS:
                    failed = "INVALID"
                meta = dict(issue_id=ticket["issue_id"], parent=revision, revision=child, depth=len(path)+1)
                change = {}
                if joint and failed != "INVALID":
                    change = dict(method="JOINT", object_indices=[
                        i for i, (a, b) in enumerate(zip(parent["objects"], candidate["objects"]), 1) if a != b])
                    meta.update(change)
                if not failed:
                    resolved = tuple(sorted(pending-keys))
                    step = (description, attempt, resolved, child, change)
                    branch = path+[step]
                    if not remaining:
                        # A complete solution is retained while later alternatives
                        # are explored. The last trial never wins by default.
                        report["solutions"] += 1
                        cost = (sum(e["id"] in {"APPROACH_SWING", "FITTING_ACCESS"} for e in found),
                                len(found), len(branch), *_effort(initial, candidate), attempt)
                        if best is None or cost < best[0]:
                            best = (cost, deepcopy(candidate), branch, found, verified)
                        emit("ADMISSIBLE", description, **meta)
                        any_solution = True
                        continue
                    emit("TRIAL", description, **meta)
                    if search(candidate, child, remaining, branch, followup=joint or followup):
                        any_solution = True
                        continue
                    failed = "DEAD_END"
                ticket["status"] = "RECHECK_FAILED"
                report["rollbacks"] += 1
                ticket["history"].append("RECHECK_FAILED")
                causes = [_ticket(e, len(tickets)+i+1, "RECHECK_FAILED", attempt)
                          for i, e in enumerate(new_issues)]
                for cause in causes:
                    cause["issue_id"] = f"T{attempt}-" + cause["issue_id"]
                emit("ROLLBACK", description+" "+tr("Essai annulé.", "Trial reverted."),
                     reason=failed, conflicts=causes, restored=revision, **meta)
            # Explore ordering alternatives only when this choice found no
            # complete continuation. Multiple symptoms may share one cause.
            if any_solution:
                break
        if not joint and not any_solution and propose is proposals:
            if followup:
                # In the second pass complete both rooms before backtracking.
                return not stop() and search(parent, revision, blocking, path, joint=True)
            stalled.append((parent, revision, blocking, path))
        return any_solution

    if not critical:
        best = ((), initial, [], issues, checks)
    elif check_only:
        problem = "REVIEW_REQUIRED"
    elif apartment and not any(e["id"] in STRUCTURAL for e in critical):
        try:
            protected = contract(initial, locks, fixed_openings)
            search(initial, origin, critical, [])
            while stalled and not best and not stop():
                # A fresh parent copy avoids legitimising either of the two
                # invalid intermediate states. All global gates still apply.
                state = stalled.pop()
                if state[3]:
                    emit("TRIAL", tr("Reprise d’une branche avec des déplacements simultanés.",
                                     "Retrying a branch with joint moves."), revision=state[1])
                search(*state, joint=True)
        except _ERRORS:
            problem = "INVALID_MODEL"

    if best:
        _, chosen, path, findings, checked = best
        if path:
            # Commit gate: audit anew from the saved winner, after all backtracking.
            findings, checked = _analyse(chosen, rules, lang, apartment, via_living)
            if _blocking(findings) or contract(chosen, locks, fixed_openings) != protected:
                best = None
                problem = "RECHECK_FAILED"
        if best:
            for description, attempt, resolved, revision, change in path:
                for key in resolved:
                    if by_key[key]["history"][-1] != "REPAIRING":
                        by_key[key]["history"].append("REPAIRING")
                    by_key[key]["history"].append("RESOLVED")
                    by_key[key].update(status="RESOLVED", resolution=description, attempt=attempt)
                emit("COMMIT", description, revision=revision, accepted_attempt=attempt, **change)
            if path:
                report["selection"] = dict(
                    use_warnings=best[0][0], findings=best[0][1], actions=best[0][2],
                    components=best[0][3], displacement_mm=best[0][4], trial=best[0][5])
                report["summary"] = tr(
                    "Choix après contrôle de l’usage, des alertes et du nombre d’éléments modifiés. "
                    "Programme et emprise conservés.",
                    "Selected by usability, findings and number of changes. Brief and footprint preserved.")
            # Only newly generated apartments may receive a comfort adjustment.
            # The P8 winner remains untouched on a failed or interrupted trial.
            if (optimise_privacy and not check_only and not locks and not fixed_openings
                    and not via_living and not report["budget_exhausted"] and monotonic() < deadline):
                from habitat_quality import improvements
                from plan_circulation import walkable
                for trial, decision in improvements(chosen, tr, deadline):
                    if monotonic() >= deadline:
                        break
                    if contract(trial) != contract(chosen):
                        continue
                    try:
                        observed, verified = _analyse(trial, rules, lang, apartment, via_living)
                        if (_blocking(observed) or not {_key(e) for e in observed} <= {_key(e) for e in findings}
                                or walkable(chosen) != walkable(trial)):
                            continue
                    except _ERRORS:
                        continue
                    report["privacy_adjustment"] = dict(decision, previous_revision=_revision(chosen),
                                                        revision=_revision(trial), checked=True)
                    chosen, findings, checked = trial, observed, verified
                    break
            report.update(checked=True, outcome="REPAIRED" if path else "VALID", model_revision=_revision(chosen))
            for finding in findings:
                tickets.append(_ticket(finding, len(tickets)+1, "HUMAN_REVIEW_REQUIRED"))
            if report["budget_exhausted"]:
                report["summary"] = tr("Budget atteint. Meilleure solution vérifiée conservée.",
                                       "Budget reached. Best verified option retained.")
            chosen["coordination"] = report
            if observer:
                observer(deepcopy(initial), deepcopy(chosen), deepcopy(report))
            return Result(chosen, report, findings, checked)

    if report["budget_exhausted"]:
        report["outcome"] = "BUDGET_EXHAUSTED"
        report["summary"] = tr("Budget de correction atteint. Faisabilité indéterminée.",
                               "Repair budget reached. Feasibility unknown.")
    elif problem:
        report["outcome"] = "REVIEW_REQUIRED"
    for t in tickets:
        t["status"] = "HUMAN_REVIEW_REQUIRED" if t["attempt"] else "HOLD"
        t["history"].append(t["status"])
    return Result(None, report, issues, checks)


def assemble(drawing, rules, lang, seats, *, apartment, via_living=False, budget=None, observer=None):
    """Initial furnishing precedes conflict detection. Installing the requested
    table is a design task, not a repair. The initial WC door is still intact.
    """
    from furnishing import improve, refit
    from wc_clearance import USE

    draft = deepcopy(drawing)
    if apartment:
        draft.update(dining_seats=seats or 4, furnishing=True)
        if any(c["role"] == "wc" for c in draft["cells"]):
            draft["wc_clearance_mm"] = USE
        refit(draft)
    elif seats:
        draft.update(dining_seats=seats)
        improve(draft)
    return coordinate(draft, rules, lang, apartment=apartment, via_living=via_living,
                      budget=budget, observer=observer, optimise_privacy=apartment and budget is None)


def selection(candidates, balanced, apartment, rejected, lang):
    """Use P6/P7 allocation and access metrics, expose rejected searches separately."""
    import plan_diversity
    from plan_circulation import walkable
    selected = plan_diversity.select(candidates, balanced, apartment=apartment)
    search = dict(version=1, outcome="VALID", checked=True, attempts=0, rollbacks=0, tickets=[], events=[],
                  eligible=len(candidates), selected=len(selected))
    for i, data in enumerate(rejected, 1):
        search["attempts"] += data["attempts"]
        search["rollbacks"] += data["rollbacks"]
        search["tickets"].extend(dict(t, issue_id=f"R{i}-"+t["issue_id"]) for t in data["tickets"])
        for event in data["events"]:
            copy = dict(event, rejected_candidate=i)
            if "issue_id" in event:
                copy["issue_id"] = f"R{i}-" + event["issue_id"]
            if event.get("conflicts"):
                copy["conflicts"] = [dict(t, issue_id=f"R{i}-" + t["issue_id"]) for t in event["conflicts"]]
            search["events"].append(copy)
    search["auto_corrections"] = sum(e["action"] == "COMMIT" for p in selected
                                      for e in p["coordination"]["events"])
    search["resolved_tickets"] = sum(t["status"] == "RESOLVED" for p in selected
                                     for t in p["coordination"]["tickets"])
    if apartment:
        search["networks"] = len({walkable(plan) for plan in selected})
        search["allocations"] = len({plan_diversity.Allocation(plan).key for plan in selected})
        if search["networks"] < len(selected):
            fr = lang == "fr"
            item = dict(id="REPEATED_ROUTES", location="Variantes" if fr else "Options", severity="warning",
                        message="Certaines variantes partagent les mêmes accès." if fr else "Some options share access routes.",
                        suggestion="Comparer leurs surfaces." if fr else "Compare their areas.")
            search["tickets"].append(_ticket(item, len(search["tickets"])+1, "HUMAN_REVIEW_REQUIRED"))
    if rejected:
        search["summary"] = (f"{len(rejected)} proposition(s) non retenue(s). Ces constats concernent les essais écartés."
                             if lang == "fr" else f"{len(rejected)} rejected proposal(s). These findings apply to discarded trials.")
    return selected, search
