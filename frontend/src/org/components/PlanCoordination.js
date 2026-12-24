const border = { borderColor: "var(--org-border)" };
const muted = { color: "var(--ink-muted)" };
const severity = {
  CRITICAL: ["Critique", "Critical"], HIGH: ["Élevée", "High"], MEDIUM: ["Moyenne", "Medium"],
  LOW: ["Faible", "Low"], INFORMATION: ["Information", "Information"],
};
const statuses = {
  DETECTED: ["Détecté", "Detected"], ASSIGNED: ["Attribué", "Assigned"],
  REPAIRING: ["Correction en cours", "Repair in progress"], RESOLVED: ["Corrigé et revérifié", "Fixed and rechecked"],
  RECHECK_FAILED: ["Échec du nouveau contrôle", "Recheck failed"], HOLD: ["En attente", "On hold"],
  HUMAN_REVIEW_REQUIRED: ["Avis de Khaoula requis", "Khaoula’s review needed"],
};
const outcomes = {
  VALID: ["Contrôles géométriques réussis", "Geometry checks passed"],
  REPAIRED: ["Esquisse corrigée et revérifiée", "Sketch repaired and rechecked"],
  MODEL_LIMIT: ["Limite du modèle de distribution", "Layout model limitation"],
  UNSUPPORTED: ["Configuration non prise en charge", "Unsupported configuration"],
  INFEASIBLE: ["Contraintes incompatibles", "Incompatible constraints"],
  BUDGET_EXHAUSTED: ["Limite de calcul atteinte", "Computation limit reached"],
  SEARCH_EXHAUSTED: ["Aucune solution dans les dispositions explorées", "No solution among the layouts explored"],
  REVIEW_REQUIRED: ["Vérification par Khaoula requise", "Khaoula’s review needed"],
};
const owners = {
  spatial_agent: ["Distribution", "Layout"], circulation_agent: ["Circulation", "Circulation"],
  openings_agent: ["Ouvertures", "Openings"], furniture_agent: ["Mobilier", "Furniture"],
  sanitary_agent: ["Sanitaires", "Sanitary fixtures"], architectural_quality_agent: ["Qualité architecturale", "Architectural quality"],
  diversity_agent: ["Variantes", "Diversity"], geometry_validator: ["Géométrie", "Geometry"],
  export_validator: ["Exports", "Exports"], central_coordinator: ["Coordination", "Coordination"],
};
const actions = {
  TRIAL: ["Correction à l’essai", "Trial change"], ADMISSIBLE: ["Solution admissible", "Feasible option"],
  ROLLBACK: ["Retour en arrière", "Rollback"], COMMIT: ["Solution retenue", "Selected option"],
};
const reasons = {
  CYCLE: ["Solution déjà explorée", "Option already explored"], LOCKED: ["Élément protégé", "Protected element"],
  REGRESSION: ["Nouveau conflit", "New conflict"], NO_PROGRESS: ["Conflit persistant", "Unresolved conflict"],
  INVALID: ["Proposition invalide", "Invalid proposal"], DEAD_END: ["Aucune suite trouvée", "No continuation found"],
};

const critical = t => t.severity === "CRITICAL" && t.status !== "RESOLVED";

// Only the selected drawing's tickets can veto it. Search diagnostics may
// contain unrelated problems from rejected attempts.
export function unresolvedCritical(coordination) {
  return Array.isArray(coordination?.tickets) && coordination.tickets.some(critical);
}

function Findings({ data, fr, searchOnly }) {
  const tr = (a,b) => fr ? a : b;
  const label = (labels, key) => labels[key]?.[fr ? 0 : 1] || key;
  const { tickets, outcome, summary, attempts, rollbacks, checked } = data;
  const events = data.events?.filter(event => typeof event.detail === "string" && event.detail.trim());
  const warn = !searchOnly && unresolvedCritical(data);
  return <div className="mt-2 space-y-2">
    {warn && <p role="alert" style={{color:"var(--danger)"}}>
      {tr("Conflit critique non résolu. Le dessin reste bloqué.", "Unresolved critical conflict. Drawing is blocked.")}
    </p>}
    {outcome && ((!warn && checked) || !["VALID","REPAIRED"].includes(outcome)) &&
      <p className="font-semibold" data-testid={searchOnly ? undefined : "design-coordination-outcome"}>
        {label(outcomes, outcome)}
      </p>}
    {summary && <p>{summary}</p>}
    {!!tickets.length && <ul className="space-y-2">
      {tickets.map(ticket => <li key={ticket.issue_id} className="space-y-1 border-l-2 pl-3"
        data-testid={searchOnly ? "design-search-ticket" : "design-coordination-ticket"}
        style={{borderColor:critical(ticket) ? "var(--danger)" : "var(--org-accent)"}}>
        <p><strong>{[ticket.location,label(statuses,ticket.status)].filter(Boolean).join(" · ")}</strong></p>
        <p>{ticket.description}</p>
        {ticket.status === "RESOLVED" && ticket.resolution && <p>{ticket.resolution}</p>}
        {ticket.status !== "RESOLVED" && ticket.proposed_action && <p>
          {tr("Piste à examiner", "Suggested change")} · {ticket.proposed_action}
        </p>}
        <p style={muted}>{[ticket.issue_id,label(owners,ticket.owner),label(severity,ticket.severity),
          ticket.attempt > 0 && tr("Essai ", "Attempt ")+ticket.attempt].filter(Boolean).join(" · ")}</p>
      </li>)}
    </ul>}
    {Number.isInteger(attempts) && Number.isInteger(rollbacks) && <p className="flex flex-wrap gap-x-3" style={muted}>
      <span>{tr("Essais", "Attempts")} · {attempts}</span>
      <span>{tr("Retours en arrière", "Rollbacks")} · {rollbacks}</span>
    </p>}
    {!!events?.length && <details>
      <summary className="cursor-pointer font-medium">{tr("Journal des décisions", "Decision log")}</summary>
      <ol className="mt-2 space-y-2">{events.map((event,i) => {
        // A commit is recorded after comparing all candidates. Its selected
        // attempt can precede the most recent trial.
        const attempt = event.action === "COMMIT" ? event.accepted_attempt : event.attempt;
        return <li key={i} data-testid={searchOnly ? "design-search-event" : "design-coordination-event"}>
          <strong>{[Number.isInteger(attempt) && attempt > 0 && tr("Essai ", "Attempt ")+attempt,
            label(actions,event.action), label(reasons,event.reason)].filter(Boolean).join(" · ")}</strong>
          <p>{event.detail}</p>
        </li>;
      })}</ol>
    </details>}
  </div>;
}

export default function PlanCoordination({ fr, data, search, index }) {
  const tr = (a,b) => fr ? a : b;
  const primary = Array.isArray(data?.tickets) ? data : null;
  const hasSearch = Array.isArray(search?.tickets) && (search.summary || search.tickets.length);
  if (!primary && !hasSearch) return null;
  const tickets = primary?.tickets.filter(t => t.severity !== "INFORMATION");
  const repaired = tickets?.filter(t => t.status === "RESOLVED").length;
  const information = primary ? primary.tickets.length - tickets.length : 0;
  return <details className="min-w-0 break-words rounded-lg border p-3 text-xs" style={border}
    data-testid="design-coordination">
    <summary className="cursor-pointer font-medium" data-testid="design-coordination-open">
      {tr("Analyse et corrections automatiques", "Analysis and automatic corrections")}
      {primary && Number.isInteger(index) && " · "+tr("Variante ", "Option ")+(index+1)}
      {tickets && <span className="mt-1 flex flex-wrap gap-x-3 font-normal" style={unresolvedCritical(data) ? {color:"var(--danger)"} : muted}
        data-testid="design-coordination-summary" aria-live="polite">
        <span>{tr("Conflits détectés", "Conflicts found")} · {tickets.length}</span>
        <span>{tr("Corrigés", "Fixed")} · {repaired}</span>
        <span>{tr("À examiner", "To review")} · {tickets.length-repaired}</span>
        {information > 0 && <span>{tr("Informations", "Information")} · {information}</span>}
      </span>}
    </summary>
    {primary && <Findings data={primary} fr={fr}/>}
    {!!hasSearch && <details className="mt-2 border-t pt-2" style={border} data-testid="design-coordination-search">
      <summary className="cursor-pointer font-medium">{tr("Recherche et choix écartés", "Search and rejected alternatives")}</summary>
      <Findings data={search} fr={fr} searchOnly/>
    </details>}
    <p className="mt-2" style={muted}>{tr("La validation architecturale revient à Khaoula.",
      "Khaoula makes the final architectural decision.")}</p>
  </details>;
}
