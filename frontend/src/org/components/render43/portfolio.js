import {describe} from "./directions";

const escape=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
// Only flattened stills and a user-entered title leave the browser. The original
// brief, project identifiers, 3D coordinates and directions are not included.
export function portfolio(shots,title,fr) {
  if(!Array.isArray(shots)||!shots.length||shots.length>6)throw Error("count");
  const tr=(a,b)=>fr?a:b;
  const name=escape(title.trim().slice(0,72)||tr("Étude résidentielle","Residential concept"));
  const print=shots.map(({url,label,style,external},i)=>{
    if(!/^data:image\/jpeg;base64,[a-zA-Z0-9+/=]+$/.test(url))throw Error("image");
    const id=i+1;
    const shot=shots[i],original=shots.indexOf(shot.source);
    if(shot.ai&&(original<0||original>=i||!shot.review?.pass))throw Error("pair");
    const link=shot.ai?tr("Finition IA · original p. ","AI finish · original p. ")+(original+1)+
      tr(" · contours perdus / ajoutés "," · missing / added edges ")+shot.review.missing+" % / "+shot.review.added+" %":"";
    return '<section id="v'+id+'"><header><b>SMK</b><span>STUDIO MADAJI KHAOULA</span><em>'+
      name+'</em></header><main><img alt="'+escape(label)+'" src="'+url+'"></main><footer><div><h1>'+
      escape(label)+'</h1><p>'+escape(shot.ai?link:external?tr("Image importée · Association manuelle","Imported image · Manually linked"):describe(style,fr))+'</p><small>'+
      tr("Vue d’intention · Site illustratif · Hors exécution","Concept image · Illustrative setting · Not for construction")+
      '</small></div><nav><a href="#v'+(i||shots.length)+'" aria-label="'+tr("Précédente","Previous")+
      '">‹</a> 0'+id+' / 0'+shots.length+' <a href="#v'+(id%shots.length+1)+'" aria-label="'+tr("Suivante","Next")+'">›</a></nav></footer></section>';
  }).join("");
  return '<!doctype html><html lang="'+tr("fr","en")+'"><meta charset="utf-8">'+
    '<meta name="viewport" content="width=device-width,initial-scale=1">'+
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'; base-uri \'none\'">'+
    '<title>SMK · '+name+'</title><style>'+
    '*{box-sizing:border-box}html{scroll-snap-type:y proximity;background:#dfdfd8;color:#213b3d;font:14px Arial,sans-serif}body,p,h1{margin:0}'+
    'section{padding:3vh 4vw;display:flex;flex-direction:column;background:#fcfbf7;margin:auto auto 2vh;max-width:1700px;min-height:100vh;min-height:100svh;scroll-snap-align:start}'+
    'header,footer{display:flex;align-items:center;gap:16px;justify-content:space-between}header{font-size:.77rem;letter-spacing:1.6px;border-bottom:1px solid #546462;padding-bottom:1em}'+
    'header span{flex:1}em{font:normal 1rem Georgia,serif;letter-spacing:0}b{font-size:1.35rem}nav{white-space:nowrap;letter-spacing:1px}a{color:#234041;text-decoration:none;padding:6px 12px;font-size:1.65rem;vertical-align:middle}'+
    'main{display:grid;place-items:center;flex:auto;padding:2vh 0}img{display:block;width:100%;height:auto;max-height:70vh;object-fit:contain}'+
    'footer{border-top:1px solid #546462;padding-top:1em}h1{font:normal 1.65rem Georgia,serif}p{margin:.5em 0;color:#76432e}small{color:#536664}div,em{overflow-wrap:anywhere;min-width:0}'+
    '@media(max-width:650px){header span{display:none}footer{display:block}nav{text-align:right}section{min-height:0}h1{font-size:1.3rem}}'+
    '@page{size:A4 landscape;margin:0}@media print{body{background:white}section{height:209mm;min-height:0;width:297mm;padding:9mm 15mm;margin:0;break-after:page}section:last-child{break-after:auto}header{padding-bottom:2mm}main{padding:2mm 0}img{max-height:148mm}footer{padding-top:2mm}nav a{display:none}h1{font-size:15pt}p{font-size:9pt}}'+
    '</style><body>'+print+'</body></html>';
}
