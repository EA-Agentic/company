import { useMemo, useState } from 'react';
import { lineDiff } from './lineDiff';
export default function CodeDiff({original,replacement}: {original:string;replacement:string}) {
  const result=useMemo(()=>lineDiff(original,replacement),[original,replacement]);const [all,setAll]=useState(false);const [limit,setLimit]=useState(200);
  const changed=result.lines.map((line,i)=>line.kind!=='context'?i:-1).filter(i=>i>=0);
  const context=new Set<number>();for(const index of changed)for(let d=-3;d<=3;d++)context.add(index+d);
  const visible=result.lines.map((line,index)=>({line,index})).filter(({index})=>all||context.has(index));
  const shown=visible.slice(0,limit);
  return <section aria-label="Code diff"><p>{result.lines.filter(l=>l.kind==='add').length} added · {result.lines.filter(l=>l.kind==='remove').length} removed. Line numbers refer to original and proposed content.</p>
    <p>Original: {original.endsWith('\n')?'final newline':'no final newline'}{original.includes('\r\n')?' · CRLF':''} · Proposed: {replacement.endsWith('\n')?'final newline':'no final newline'}{replacement.includes('\r\n')?' · CRLF':''}</p>
    {result.grouped&&<p>Large file: the changed region is shown as a grouped replacement, not a minimal edit.</p>}
    {!changed.length&&<p>No text changes.</p>}
    <div dir="ltr" className="code-diff-scroll" role="region" tabIndex={0} aria-label="Scrollable code changes"><table className="code-diff"><thead><tr><th scope="col">Before</th><th scope="col">After</th><th scope="col">Change</th></tr></thead><tbody>{shown.map(({line,index},i)=><tr key={index} className={line.kind}><td>{line.before??'—'}</td><td>{line.after??'—'}</td><td><code>{i>0&&index>shown[i-1].index+1?'… unchanged lines omitted …\n':''}{line.kind==='add'?'+ ':line.kind==='remove'?'− ':'  '}{line.text||' '}</code></td></tr>)}</tbody></table></div>
    {visible.length>limit&&<p>{visible.length-limit} additional lines are not shown yet. <button type="button" onClick={()=>setLimit(v=>v+200)}>Show next 200 lines</button></p>}
    <button type="button" aria-expanded={all} onClick={()=>setAll(v=>!v)}>{all?'Show changes with context':'Include unchanged lines'}</button>
    <details><summary>Inspect complete original and replacement</summary><h4>Original</h4><pre>{original}</pre><h4>Replacement</h4><pre>{replacement}</pre></details>
  </section>;
}
