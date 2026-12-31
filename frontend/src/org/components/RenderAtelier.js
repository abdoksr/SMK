import {Component,lazy,Suspense,useState} from "react";
import {Aperture} from "lucide-react";

const Studio=lazy(()=>import(/* webpackChunkName: "smk-perspective" */ "./render43/Studio"));

class Isolate extends Component {
  state={failed:false};
  static getDerivedStateFromError(){return {failed:true};}
  render(){
    return this.state.failed?<p role="status" className="p-3 text-xs">
      {this.props.fr?"Rendu indisponible. Rechargez la page ou ouvrez le volume 3D classique.":
        "Rendering unavailable. Reload or use the standard 3D volume."}
    </p>:this.props.children;
  }
}

export default function RenderAtelier({model,fr,canExport}){
  const [active,toggle]=useState(false),[visited,visit]=useState(false);
  return <details onToggle={e=>{
    if(e.currentTarget!==e.target)return;
    const open=e.currentTarget.open;
    toggle(open);
    if(open)visit(true);
  }} className="min-w-0 rounded-lg border p-3" style={{borderColor:"var(--org-border)"}}>
    <summary className="cursor-pointer text-xs font-semibold" data-testid="levels-render">
      <Aperture className="mx-1 inline" size={15}/>
      {fr?"Rendu 3D · Intérieurs, jardin et visite":"3D rendering · Interiors, garden and tour"}
    </summary>
    {visited&&<Isolate fr={fr}><Suspense fallback={<p role="status" className="py-3 text-xs">{fr?"Chargement du rendu…":"Loading renderer…"}</p>}>
      <Studio {...{model,active,fr,canExport}}/>
    </Suspense></Isolate>}
  </details>;
}
