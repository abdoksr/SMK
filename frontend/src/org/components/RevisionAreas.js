import { formatArea } from "./StudioPlan";

const border = {borderColor:"var(--org-border)"};
const muted = {color:"var(--ink-muted)"};
const field = {...border,background:"var(--surface)",color:"var(--ink)"};

export function minimaPolicy(values) {
  const protected_minima = {};
  const invalid = [];
  for (const [number,raw] of Object.entries(values)) {
    const value = String(raw).trim().replace(",",".");
    if (!value) continue;
    if (!/^(?:\d+(?:\.\d{1,2})?|\.\d{1,2})$/.test(value) || Number(value)<=0 || Number(value)>10000) {
      invalid.push(Number(number));
    } else protected_minima[number] = Number(value);
  }
  return {protected_minima,invalid};
}

export function RevisionAreas({source, fr, protect, setProtect, minima, setMinima, invalid}) {
  const tr = (a,b) => fr ? a : b;
  return <fieldset className="min-w-0 space-y-2 rounded-lg border p-3" style={border}>
    <legend className="px-1 font-semibold">{tr("Protection des surfaces","Area protection")}</legend>
    <label className="flex items-start gap-2">
      <input type="checkbox" className="mt-1" data-testid="revision-protect" checked={protect}
        onChange={e=>setProtect(e.target.checked)}/>
      {tr("Préserver les surfaces du programme initial","Protect the original brief’s room areas")}
    </label>
    <p className="text-xs" style={muted}>{protect ?
      tr("Chaque pièce, même celle à modifier, reste à ±5 % de sa surface initiale. Décochez pour étudier des écarts plus importants.",
        "All rooms, including the one being edited, stay within 5% of the original targets. Untick to explore larger changes.") :
      tr("Les minimums saisis restent obligatoires. Toute proposition qui s’écarte du programme initial de plus de 5 % exige un accord distinct.",
        "Your minimums still apply. A change beyond 5% of the original brief requires separate approval.")}</p>
    <details>
      <summary data-testid="revision-min-open" className="cursor-pointer font-medium">
        {tr("Surfaces minimales par pièce","Minimum areas by room")} (m²)
      </summary>
      <div className="mt-3 grid min-w-0 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {source.cells.map(c=>{
          const initial=source.revision?.original_targets?.find(t=>t.number===c.number)?.requested ?? c.requested;
          return <label key={c.number} className="min-w-0 space-y-1">
            <span className="block break-words">{c.name}</span>
            <span className="block text-xs" style={muted}>{tr("Cible initiale","Original target")} · {formatArea(initial,fr)} m²</span>
            <input type="text" inputMode="decimal" data-testid={"revision-min-"+c.number}
              value={minima[c.number] ?? ""} aria-invalid={invalid.includes(c.number)} style={field} maxLength={12}
              placeholder={tr("Minimum facultatif","Optional minimum")} className="min-w-0 w-full rounded-lg border p-2"
              onChange={e=>setMinima({...minima,[c.number]:e.target.value})}/>
          </label>;
        })}
      </div>
    </details>
    {!!invalid.length && <p role="alert" className="text-xs" style={{color:"var(--danger)"}}>
      {tr("Précisez un minimum positif de 10 000 m² au plus, avec deux décimales maximum, pour ",
        "Enter a positive minimum up to 10,000 m² and up to two decimal places for ")}
      {source.cells.filter(c=>invalid.includes(c.number)).map(c=>c.name).join(", ")}.
    </p>}
  </fieldset>;
}

export function Tradeoffs({items, fr}) {
  if (!items?.length) return null;
  return <section className="space-y-1 border-l-2 pl-3" style={{borderColor:"var(--org-accent)"}} data-testid="revision-tradeoffs">
    <h4 className="font-semibold">{fr ? "Écarts par rapport au programme initial" : "Changes from the original brief"}</h4>
    <ul className="ml-4 list-disc break-words">
      {items.map((text,i)=><li key={i}>{text}</li>)}
    </ul>
  </section>;
}
