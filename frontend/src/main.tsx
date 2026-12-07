import React, {useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';

type Doc={id:string;title:string;current_version:number;filename:string;chunks:number;created_at:string};
type Source={id:string;citation:string;title:string;version:number;page:number;text:string;score:number;filename:string};
type Result={answer:string;sources:Source[];mode:string;retrieval:string;citations:string[]};
type Health={retrieval:string;ollama_available:boolean};
async function api<T>(url:string,options?:RequestInit):Promise<T>{
 const r=await fetch(url,options);const data=await r.json();
 if(!r.ok)throw new Error(typeof data.detail==='string'?data.detail:'Please check your input and try again.');
 return data as T;
}
function App(){
 const [docs,setDocs]=useState<Doc[]>([]),[health,setHealth]=useState<Health>();
 const [question,setQuestion]=useState(''),[scope,setScope]=useState(''),[generation,setGeneration]=useState('extractive');
 const [result,setResult]=useState<Result>(),[answeredQuestion,setAnsweredQuestion]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const [busy,setBusy]=useState(''),[file,setFile]=useState<File|null>(null),[title,setTitle]=useState('');
 const [updating,setUpdating]=useState<Doc>(),[confirmDelete,setConfirmDelete]=useState<Doc>();
 const [history,setHistory]=useState<{title:string;rows:{version:number;filename:string;created_at:string}[]}>();
 const [openUpload,setOpenUpload]=useState(false);const input=useRef<HTMLInputElement>(null);
 const refresh=async()=>setDocs(await api<Doc[]>('/api/documents'));
 useEffect(()=>{Promise.all([refresh(),api<Health>('/api/health').then(setHealth)]).catch(e=>setError(e.message));},[]);
 const clearFeedback=()=>{setError('');setNotice('');};
 async function upload(e:React.FormEvent){
  e.preventDefault();if(!file)return;clearFeedback();setBusy('upload');
  try{
   const data=new FormData();data.append('file',file);data.append('title',title);
   if(updating){data.append('document_id',updating.id);data.append('expected_version',String(updating.current_version));}
   const res=await api<{status:string;version:number}>('/api/documents',{method:'POST',body:data});
   await refresh();setResult(undefined);setNotice(res.status==='duplicate'?'Already indexed. Duplicate content was not added.':res.status==='unchanged'?'No content changes. The existing version was kept.':`Document ${res.status} · version ${res.version} is ready to search.`);
   setFile(null);setTitle('');setUpdating(undefined);setOpenUpload(false);if(input.current)input.current.value='';
  }catch(e){setError((e as Error).message);}finally{setBusy('');}
 }
 async function ask(e:React.FormEvent){
  e.preventDefault();clearFeedback();setBusy('query');setResult(undefined);
  try{setResult(await api<Result>('/api/query',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question,document_id:scope||null,generation})}));setAnsweredQuestion(question);}
  catch(e){setError((e as Error).message);}finally{setBusy('');}
 }
 async function remove(){
  if(!confirmDelete)return;clearFeedback();setBusy('delete');
  try{await api(`/api/documents/${confirmDelete.id}`,{method:'DELETE'});if(scope===confirmDelete.id)setScope('');await refresh();setResult(undefined);setConfirmDelete(undefined);setHistory(undefined);setNotice('Document and all its revisions were deleted.');}
  catch(e){setError((e as Error).message);}finally{setBusy('');}
 }
 async function seeHistory(doc:Doc){try{setHistory({title:doc.title,rows:await api(`/api/documents/${doc.id}/history`)});}catch(e){setError((e as Error).message);}}
 function exportResult(){
  if(!result)return;const text=`# PassageFind research note\n\nQuestion: ${answeredQuestion}\n\nMode: ${result.mode}; retrieval: ${result.retrieval}\n\n${result.answer}\n\n`+result.sources.map(s=>`## [${s.citation}] ${s.title} · v${s.version} · page ${s.page}\n\n${s.text}\n\nSource: ${s.filename}; chunk: ${s.id}\n`).join('\n');
  const url=URL.createObjectURL(new Blob([text],{type:'text/markdown;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='passagefind-note.md';a.click();URL.revokeObjectURL(url);
 }
 const disabled=Boolean(busy);
 return <div className="app">
  <aside className="sidebar">
   <a className="brand" href="/" aria-label="PassageFind home"><span className="logo">K<span>·</span></span><span>PassageFind<small>YOUR DOCUMENT WORKSPACE</small></span></a>
   <div className="sidebar-heading"><span>LIBRARY</span><span className="count">{docs.length}</span></div>
   <button className="upload-toggle" onClick={()=>{setOpenUpload(true);setUpdating(undefined);setTitle('');setFile(null);}} disabled={disabled}>＋ Add a document</button>
   <div className="document-list">{docs.length===0?<p className="empty-library">Your library starts here.<br/>Add a PDF or TXT to get going.</p>:docs.map(d=><article className="document" key={d.id}>
    <span className="doc-icon">▤</span><div className="doc-content"><strong>{d.title}</strong><small>v{d.current_version} · {d.chunks} {d.chunks===1?'passage':'passages'}</small><div className="doc-actions">
     <button disabled={disabled} onClick={()=>{setUpdating(d);setTitle(d.title);setFile(null);setOpenUpload(true);}}>Update</button>
     <button disabled={disabled} onClick={()=>seeHistory(d)}>History</button>
     <button disabled={disabled} onClick={()=>setConfirmDelete(d)}>Delete</button>
    </div></div></article>)}</div>
   <div className="sidebar-footer"><span className="status-dot"/> Local workspace<small>Documents stay on this server.<br/>Designed for a single user.</small></div>
  </aside>
  <main>
   <header className="topbar"><span>WORKSPACE <span className="slash">/</span> Research desk</span><span className="badge">{health?.retrieval==='semantic'?'SEMANTIC SEARCH':health?'KEYWORD SEARCH':'CONNECTING'}</span></header>
   <section className="workspace">
    <div className="eyebrow">A LITTLE LESS SEARCHING. A LOT MORE CLARITY.</div>
    <h1>Your documents.<br/><em>Answers with a source.</em></h1>
    <p className="intro">Bring your knowledge together. Find the relevant passage,<br className="desktop-break"/> check its source, and keep moving.</p>
    {(error||notice)&&<div className={error?'feedback error':'feedback success'} role={error?'alert':'status'}>{error||notice}</div>}
    {openUpload&&<section className="upload-panel"><div className="panel-heading"><h2>{updating?`Update ${updating.title}`:'Add to your library'}</h2><button aria-label="Close upload" onClick={()=>setOpenUpload(false)} disabled={disabled}>×</button></div>
     <form onSubmit={upload}><label>Document title<input value={title} onChange={e=>setTitle(e.target.value)} maxLength={120} placeholder="e.g. Team handbook"/></label>
      <label className="file-label">PDF or UTF-8 TXT · up to 5 MB<input key={updating?.id||'new'} ref={input} type="file" accept=".pdf,.txt" required onChange={e=>setFile(e.target.files?.[0]||null)}/></label>
      <p className="helper">{updating?`Creates v${updating.current_version+1}. Only the latest version is searched; older versions remain in history.`:'Repeated content is detected automatically. Text-based PDFs only; OCR is not included.'}</p>
      <button className="primary" disabled={disabled||!file}>{busy==='upload'?'Indexing…':updating?'Save new version':'Add document'}</button>
     </form></section>}
    <form className="query-card" onSubmit={ask}>
     <label htmlFor="question">What would you like to find?</label>
     <textarea id="question" placeholder="How do I request annual leave?" value={question} onChange={e=>setQuestion(e.target.value)} required minLength={3} maxLength={1000}/>
     <div className="query-controls"><label className="select-label"><span>LOOK IN</span><select aria-label="Document scope" value={scope} onChange={e=>{setScope(e.target.value);setResult(undefined);}}><option value="">All documents</option>{docs.map(d=><option key={d.id} value={d.id}>{d.title} · v{d.current_version}</option>)}</select></label>
      <label className="select-label"><span>RESPONSE</span><select aria-label="Response mode" value={generation} onChange={e=>setGeneration(e.target.value)}><option value="extractive">Source excerpts</option><option value="ollama" disabled={!health?.ollama_available}>Local LLM {health?.ollama_available?'':'· not configured'}</option></select></label>
      <button className="primary search-button" disabled={disabled||!docs.length||question.trim().length<3}>{busy==='query'?'Searching…':'Find answers'} <span>↗</span></button>
     </div>
    </form>
    <p className="mode-note"><span>ⓘ</span> Source excerpts show original passages. LLM generation is optional and requires a local Ollama model.</p>
    {!result&&<div className="suggestions"><span>TRY A QUESTION</span>{['How do I request annual leave?','What is the expense reimbursement limit?'].map(q=><button key={q} onClick={()=>setQuestion(q)}>{q} ↗</button>)}</div>}
    {result&&<section className="results" aria-label="Search results"><div className="result-heading"><h2>{result.mode==='no_match'?'No matching evidence':result.mode==='ollama'?'AI-assisted answer':'From your documents'}</h2>{result.sources.length>0&&<button className="text-button" onClick={exportResult}>Export note ↓</button>}</div>
     <p className="answer">{result.answer}</p>{result.mode==='ollama'&&<p className="helper">Check the passages below. Valid citations do not guarantee that the generated answer is correct.</p>}
     {result.sources.map(s=><article className="source-card" key={s.id}><div className="source-heading"><span className="source-label">{s.citation}</span><strong>{s.title}</strong><span className="version">v{s.version} · page {s.page}</span></div><p>{s.text}</p><details><summary>Source details</summary><p>{s.filename} · retrieval similarity {s.score.toFixed(3)} (not a confidence score)</p><code>{s.id}</code></details></article>)}
    </section>}
    {!docs.length&&!openUpload&&<div className="welcome-card"><span className="welcome-icon">▤</span><div><h2>Start with one good document.</h2><p>Add a handbook, policy or project note. Sample documents are included in the download.</p><button className="text-button" onClick={()=>setOpenUpload(true)}>Add your first document →</button></div></div>}
    <footer className="workspace-footer"><span>PassageFind <b>0.1</b></span><span>Built for traceable answers, one source at a time.</span></footer>
   </section>
  </main>
  {confirmDelete&&<div className="modal-backdrop"><section className="modal" role="dialog" aria-modal="true" aria-labelledby="delete-title"><h2 id="delete-title">Delete {confirmDelete.title}?</h2><p>This removes the document, all revisions and source passages from this workspace. This cannot be undone.</p><div className="modal-actions"><button onClick={()=>setConfirmDelete(undefined)} disabled={disabled}>Cancel</button><button className="danger" onClick={remove} disabled={disabled}>{busy==='delete'?'Deleting…':'Delete document'}</button></div></section></div>}
  {history&&<div className="modal-backdrop"><section className="modal" role="dialog" aria-modal="true" aria-labelledby="history-title"><div className="panel-heading"><h2 id="history-title">{history.title} · history</h2><button onClick={()=>setHistory(undefined)} aria-label="Close history">×</button></div><p className="helper">Only the latest version is included in new searches.</p>{history.rows.map((r,i)=><div className="revision" key={r.version}><strong>Version {r.version} {i===0?'· current':''}</strong><span>{r.filename}</span><small>{new Date(r.created_at).toLocaleString()}</small></div>)}</section></div>}
 </div>;
}
createRoot(document.getElementById('root')!).render(<App/>);
