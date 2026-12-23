import { useEffect, useState, type PointerEvent } from "react";
import { request, type Frame } from "./api";
type Triple = [number, number, number];
type ROI = [number, number, number, number];
type Result = {source: Frame; mask: Frame; contours: Frame; boxes: {x:number;y:number;width:number;height:number;area:number}[]; pixel: {x:number;y:number;rgb:Triple;hsv:Triple}|null; matched_pixels:number;elapsed_ms:number};
export function Workbench({initial, close}: {initial?:Frame;close:()=>void}) {
  const [image,setImage]=useState<string|null>(null);
  const [name,setName]=useState("Goblin");
  const [low,setLow]=useState<Triple>([0,0,0]);
  const [high,setHigh]=useState<Triple>([179,255,255]);
  const [roi,setRoi]=useState<ROI|null>(null);
  const [pixel,setPixel]=useState<[number,number]|null>(null);
  const [area,setArea]=useState(10);
  const [result,setResult]=useState<Result|null>(null);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [loading,setLoading]=useState(false);
  const [drag,setDrag]=useState<[number,number]|null>(null);
  const [tool,setTool]=useState<"pixel"|"roi">("pixel");
  async function load(src:string,label:string) {
    setLoading(true);setError("");
    try {
      const img=new Image();img.src=src;await img.decode();
      if(img.naturalWidth*img.naturalHeight>4000000) throw new Error("Image exceeds four megapixels.");
      const canvas=document.createElement("canvas");canvas.width=img.naturalWidth;canvas.height=img.naturalHeight;
      canvas.getContext("2d")!.drawImage(img,0,0);
      const png=canvas.toDataURL("image/png");if(png.length>12000000) throw new Error("Encoded image too large.");
      setImage(png);setName(label);setRoi(null);setPixel(null);setResult(null);
    } catch(e){setError(String(e));} finally {setLoading(false);}
  }
  useEffect(()=>{if(initial) void load(initial.image,"Captured snapshot");},[]);
  useEffect(()=>{
    if(loading)return;
    const controller=new AbortController();setBusy(true);
    const timer=setTimeout(()=>{
      request<Result>("/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({image,low,high,roi,pixel,min_area:area}),signal:controller.signal})
        .then(r=>{if(!controller.signal.aborted){setResult(r);setError("");}})
        .catch(e=>{if(!controller.signal.aborted)setError(String(e));})
        .finally(()=>{if(!controller.signal.aborted)setBusy(false);});
    },150);
    return()=>{clearTimeout(timer);controller.abort();};
  },[image,low,high,roi,pixel,area,loading]);
  function point(e:PointerEvent<HTMLImageElement>):[number,number] {
    const b=e.currentTarget.getBoundingClientRect(), f=result!.source;
    return [Math.max(0,Math.min(f.width-1,Math.floor((e.clientX-b.left)*f.width/b.width))),Math.max(0,Math.min(f.height-1,Math.floor((e.clientY-b.top)*f.height/b.height)))];
  }
  return <div className="app"><header className="topbar"><div><h1>Vision Workbench</h1><div className="subbrand">Offline image diagnostics · {name}</div></div><button className="quiet" onClick={close}>Back to capture</button></header>
    <div className="workspace"><aside className="sidebar"><div className="section-head">Image source</div><button className="quiet full" disabled={loading} onClick={()=>{setImage(null);setName("Goblin");setRoi(null);setPixel(null);setResult(null);}}>Load goblin</button><label className="input-label">Import local image<input type="file" accept="image/png,image/jpeg,image/webp" disabled={loading} onChange={async e=>{const file=e.target.files?.[0];if(!file)return;const url=URL.createObjectURL(file);try{await load(url,file.name);}finally{URL.revokeObjectURL(url);}}}/></label>
    <div className="section-divider"/><div className="section-head">HSV threshold</div>{["Hue","Saturation","Value"].map((label,i)=><div key={label}><label className="input-label">{label} min <span>{low[i]}</span></label><input aria-label={label+" min"} type="range" min={0} max={i===0?179:255} value={low[i]} onChange={e=>setLow(v=>v.map((n,j)=>j===i?Math.min(+e.target.value,high[i]):n) as Triple)}/><label className="input-label">{label} max <span>{high[i]}</span></label><input aria-label={label+" max"} type="range" min={0} max={i===0?179:255} value={high[i]} onChange={e=>setHigh(v=>v.map((n,j)=>j===i?Math.max(+e.target.value,low[i]):n) as Triple)}/></div>)}
    <label className="input-label">Minimum contour area <input type="number" min={0} max={16000000} value={area} onChange={e=>setArea(Math.max(0,Math.min(16000000,Math.floor(+e.target.value))))}/></label><button className="quiet full" onClick={()=>{setLow([0,0,0]);setHigh([179,255,255]);setArea(10);setRoi(null);setPixel(null);}}>Reset analysis</button></aside>
    <main className="main"><div className="panel-head"><h2>Image analysis</h2><span>{busy||loading?"Processing…":"Ready"}</span></div><div className="segment"><button className={tool==="pixel"?"selected":""} onClick={()=>setTool("pixel")}>Inspect pixel</button><button className={tool==="roi"?"selected":""} onClick={()=>setTool("roi")}>Drag ROI</button><button onClick={()=>setRoi(null)}>Clear ROI</button></div>{error&&<div role="alert" className="notice error">{error}</div>}{result&&<div className="analysis-grid">{(["source","mask","contours"] as const).map(key=><section key={key}><h3>{key}</h3><div className="analysis-image"><div className="image-wrap"><img draggable={false} src={result[key].image} alt={key} onPointerDown={key==="source"?e=>{if(busy||loading)return;if(tool==="pixel")setPixel(point(e));else{setDrag(point(e));e.currentTarget.setPointerCapture(e.pointerId);}}:undefined} onPointerCancel={()=>setDrag(null)} onPointerUp={key==="source"?e=>{if(tool==="roi"&&drag){const p=point(e);setRoi([Math.min(drag[0],p[0]),Math.min(drag[1],p[1]),Math.abs(drag[0]-p[0])+1,Math.abs(drag[1]-p[1])+1]);setDrag(null);}}:undefined}/>{key==="source"&&roi&&<div className="roi-outline" style={{left:100*roi[0]/result.source.width+"%",top:100*roi[1]/result.source.height+"%",width:100*roi[2]/result.source.width+"%",height:100*roi[3]/result.source.height+"%"}}/>}</div></div></section>)}</div>}<p className="hint">HSV thresholds produce a binary mask. Contours are connected regions, not verified object identities. Click a source pixel or drag a region to restrict analysis.</p></main>
    <aside className="inspector"><div className="section-head">Diagnostics</div><div className="big-metric"><span>Matched pixels</span><strong>{result?.matched_pixels??"—"}</strong></div><dl><dt>Resolution</dt><dd>{result?`${result.source.width} × ${result.source.height}`:"—"}</dd><dt>Regions shown</dt><dd>{result?.boxes.length??"—"}</dd><dt>Backend time</dt><dd>{result?.elapsed_ms??"—"} ms</dd><dt>ROI</dt><dd>{roi?.join(", ")??"Full image"}</dd><dt>Pixel</dt><dd>{result?.pixel?`${result.pixel.x}, ${result.pixel.y}`:"—"}</dd><dt>RGB</dt><dd>{result?.pixel?.rgb.join(", ")??"—"}</dd><dt>HSV</dt><dd>{result?.pixel?.hsv.join(", ")??"—"}</dd></dl><p className="hint">OpenCV hue range: 0–179. Up to 200 contours displayed.</p></aside></div></div>;
}
