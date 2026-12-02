import { app } from '../../scripts/app.js';
import { api } from '../../scripts/api.js';

const previews = new WeakMap();

function findOutputNode(graph, key) {
  const direct = graph.getNodeById(key);
  if (direct) return direct;
  const [first, ...rest] = key.split(':');
  if (!rest.length) return null;
  const subgraph = graph.subgraphs?.get(first) ?? graph.getNodeById(first)?.subgraph;
  return subgraph && findOutputNode(subgraph, rest.join(':'));
}

app.registerExtension({
  name: 'another-image-saver',
  onNodeOutputsUpdated(outputs) {
    const graph = app.rootGraph ?? app.graph;
    if (!graph) return;
    for (const [key, output] of Object.entries(outputs)) {
      if (output?.jeff_result) previews.get(findOutputNode(graph, key))?.(output);
    }
  },
  nodeCreated(node) {
    if (node.comfyClass !== 'JeffSavePreview') return;
    let token = null;
    const root = document.createElement('div');
    root.style.cssText = 'display:flex;flex-direction:column;height:100%;min-height:180px;background:#181818;color:#eee;font:12px sans-serif;box-sizing:border-box;padding:8px;gap:6px';
    const row = document.createElement('div');
    row.style.cssText = 'display:flex;gap:5px;flex-wrap:wrap';
    const pngStatus = document.createElement('div');
    const tiffStatus = document.createElement('div');
    const message = document.createElement('div');
    const destination = document.createElement('div');
    for (const el of [pngStatus,tiffStatus,message,destination]) el.style.cssText='overflow-wrap:anywhere;max-height:48px;overflow:auto;flex-shrink:0';
    const img = document.createElement('img');
    img.style.cssText='width:100%;height:100%;object-fit:contain;cursor:zoom-in';
    const frame = document.createElement('div');
    frame.style.cssText='flex:1;min-height:60px;overflow:hidden';
    frame.append(img);
    const value = name => node.widgets?.find(w => w.name === name)?.value;
    const controls = () => ({save_directory:value('save_directory'),subfolder:value('subfolder'),filename_prefix:value('filename_prefix'),png_metadata:value('png_metadata')});
    const updatePath = () => destination.textContent = `Folder: ${value('save_directory') || ''}${value('subfolder') ? '\\'+value('subfolder') : ''}`;
    async function post(path, body) {
      const response = await api.fetchApi(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      const data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || `HTTP ${response.status}`);
      return data;
    }
    const buttons = [];
    function button(label, callback) {
      const b = document.createElement('button'); b.textContent=label;
      b.style.cssText='background:#333;color:#eee;border:1px solid #666;border-radius:4px;padding:6px;cursor:pointer';
      b.onclick=callback; row.append(b); return b;
    }
    for (const [format,label,status] of [['PNG','Save current PNG',pngStatus],['TIFF','Save TIFF',tiffStatus]]) {
      const b = button(label,async()=>{
        if (!token || b.disabled) return;
        const savingToken=token; b.disabled=true; message.textContent='Saving…';
        try {
          const data=await post('/jeff-save/export',{token:savingToken,node:String(node.id),format,...controls()});
          if (token===savingToken) {status.textContent=`${format}: ${data.path}`;message.textContent=data.warning || '';}
        } catch(e) {if(token===savingToken) message.textContent=e.message;}
        finally {b.disabled=!token;}
      });
      b.disabled=true; buttons.push(b);
    }
    const browse=button('Browse…',async()=>{
      browse.disabled=true;
      try {
        const data=await post('/jeff-save/browse',{initial:value('save_directory')});
        if(data.path) {
          const w=node.widgets.find(w=>w.name==='save_directory');w.value=data.path;
          w.callback?.(data.path);updatePath();app.graph?.change();
        }
      }catch(e){message.textContent=e.message;}finally{browse.disabled=false;}
    });
    root.append(row,destination,pngStatus,tiffStatus,message,frame);
    const widget=node.addDOMWidget('jeff_preview','preview',root,{serialize:false,hideOnZoom:false,getMinHeight:()=>220});
    widget.computeSize=width=>[width,Math.max(220,node.size[1]-230)];
    const reset=()=>{token=null;img.removeAttribute('src');buttons.forEach(b=>b.disabled=true);pngStatus.textContent='PNG: unsaved';tiffStatus.textContent='TIFF: unsaved';message.textContent='Generate an image to preview.';updatePath();};
    const showResult = data => {
      const r=data.jeff_result?.at(-1);if(!r || r.token===token)return;
      token=r.token;img.src=api.apiURL(`/jeff-save/preview/${encodeURIComponent(token)}`);
      buttons.forEach(b=>b.disabled=false);
      pngStatus.textContent=r.png?.path ? `PNG: ${r.png.path}`:'PNG: unsaved';
      tiffStatus.textContent='TIFF: unsaved';
      message.textContent=r.error || r.png?.warning || (r.metadata_disabled?'Server workflow metadata saving is disabled.':'');updatePath();
    };
    previews.set(node, showResult);
    const oldExecuted=node.onExecuted;
    node.onExecuted=function(data){
      oldExecuted?.apply(this,arguments);
      showResult(data);
    };
    const oldConfigure=node.onConfigure;
    node.onConfigure=function(){oldConfigure?.apply(this,arguments);reset();};
    const oldResize=node.onResize;
    node.onResize=function(){oldResize?.apply(this,arguments);node.setDirtyCanvas(true,true);};
    img.onerror=()=>{buttons.forEach(b=>b.disabled=true);token=null;message.textContent='Preview expired or unavailable. Generate again.';};
    img.onclick=()=>{if(token) window.open(img.src,'_blank','noopener');};
    for(const name of ['save_directory','subfolder']) {
      const w=node.widgets.find(w=>w.name===name);const previous=w.callback;
      w.callback=function(){previous?.apply(this,arguments);updatePath();};
    }
    reset();node.setSize([Math.max(400,node.size[0]),Math.max(600,node.size[1])]);
  }
});
