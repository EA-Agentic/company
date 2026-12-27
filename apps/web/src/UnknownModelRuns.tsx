import {useEffect, useRef, useState} from 'react';
import {ActionButton} from './Access';
import {api, type ReceiptModelCall, type UnknownModelRun} from './api';
import {formatModelAmount} from './budgetAmounts';

export default function UnknownModelRuns({workspaceId,onClosed}:{workspaceId:string;onClosed:()=>Promise<void>}){
  const [rows,setRows]=useState<UnknownModelRun[]>([]);
  const [cursor,setCursor]=useState<string|null>(null);
  const [selected,setSelected]=useState('');
  const [confirmed,setConfirmed]=useState(false);
  const [busy,setBusy]=useState(false);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState('');
  const requestId=useRef(crypto.randomUUID());
  const generation=useRef(0);
  async function load(after?:string){const ticket=++generation.current;setLoading(true);
    setConfirmed(false);setSelected('');
    try{const page=await api.unknownModelRuns(workspaceId,after);
      if(ticket!==generation.current)return;
      setRows(old=>after?[...old,...page.items]:page.items);setCursor(page.next_cursor);setError('');}
    catch(cause){if(ticket===generation.current){setRows([]);setCursor(null);setError(cause instanceof Error?cause.message:'Unknown runs could not be loaded.');}}
    finally{if(ticket===generation.current)setLoading(false);}}
  useEffect(()=>{void load();return()=>{generation.current++;};},[workspaceId]);
  async function close(row:UnknownModelRun){if(!confirmed||busy||selected!==row.run_id)return;
    setBusy(true);setError('');
    try{await api.closeUnknownModelRun(workspaceId,row.run_id,{request_id:requestId.current,
      expected_run_version:row.run_version,confirm_charge_full_reservation:true});
      setSelected('');setConfirmed(false);requestId.current=crypto.randomUUID();await Promise.all([load(),onClosed()]);}
    catch(cause){setError(cause instanceof Error?cause.message:'The reservation could not be closed. Refresh before retrying.');}
    finally{setBusy(false);}}
  return <section id="unknown-model-runs" tabIndex={-1} aria-label="Unknown model reservations">
    <h4>Unknown model requests</h4>
    <p>These requests may include other budget currencies. Check the provider receipt before charging a reservation. Refreshing does not retry the request.</p>
    {error&&<p role="alert">{error} <button type="button" onClick={()=>void load()}>Refresh</button></p>}
    {loading?<p role="status">Loading unresolved requests…</p>:error?null:rows.length===0?<p>No unknown requests found.</p>:<ul>{rows.map(row=><li key={row.run_id}>
      <code dir="ltr">{row.run_id}</code> · Run revision {row.run_version} · {new Date(row.created_at).toLocaleString()} · {row.reservation_state} ·
      {' '}<strong>{formatModelAmount(row.reserved_microcredits ?? row.reserved_microusd, row.currency)} declared maximum</strong>
      {row.first_usage_recorded&&' · first model usage recorded'}
      <details>
        <summary>Reconciliation details</summary>
        {row.model&&<p>{row.model.provider_kind==='nine_router'?'9Router':'OpenAI-compatible'} · {row.model.model_id}</p>}
        {row.model_calls?.length?<ul>{row.model_calls.map(call=><li key={call.sequence}>
          Call {call.sequence} · {call.state.replace('_',' ')} · Started <time dateTime={call.started_at}>{call.started_at}</time>
          {call.finished_at&&<> · Finished <time dateTime={call.finished_at}>{call.finished_at}</time></>}
          {call.input_tokens!==null&&call.output_tokens!==null&&
            <> · {call.input_tokens} input / {call.output_tokens} output tokens</>}
        </li>)}</ul>:<p>No call receipt is available.</p>}
        {row.reviewed_receipt&&<p>Reviewed evidence SHA-256 <code>{row.reviewed_receipt.evidence_sha256}</code></p>}
      </details>
      {row.charge_source?<span> · {row.charge_source==='operator_reviewed_usage'
        ? `${formatModelAmount(row.charged_microcredits ?? row.charged_microusd,row.currency)} charged from reviewed usage`
        : 'Maximum charged'} · outcome unknown</span>:<>
        {!!row.receipt_call_limit && (!row.receipt_has_call_fences || row.model_calls?.some(call=>call.state!=='not_sent')) &&
          <ReceiptForm key={`${workspaceId}:${row.run_version}`} workspaceId={workspaceId} run={row} busy={busy}
            save={async submit=>{
              setBusy(true);
              try {await submit();await Promise.all([load(),onClosed()]);}
              finally {setBusy(false);}
            }}/>}
        <label><input type="checkbox" checked={selected===row.run_id&&confirmed}
          onChange={event=>{setSelected(row.run_id);setConfirmed(event.target.checked);requestId.current=crypto.randomUUID();}}/>
          Charge the full declared maximum to this Workspace budget</label>
        <ActionButton permission="manage" type="button" disabled={busy||selected!==row.run_id||!confirmed}
          onClick={()=>void close(row)}>Close reservation</ActionButton>
      </>}
    </li>)}</ul>}
    {cursor&&!error&&<button type="button" disabled={busy||loading} onClick={()=>void load(cursor)}>Load more</button>}
    <button type="button" disabled={busy} onClick={()=>void load()}>Refresh unknown requests</button>
  </section>;
}

function ReceiptForm({workspaceId, run, busy, save}:{workspaceId:string;run:UnknownModelRun;busy:boolean;
  save:(submit:()=>Promise<unknown>)=>Promise<void>}) {
  const fenced = (run.model_calls ?? []).filter(call=>call.state!=='not_sent');
  const [count,setCount] = useState(run.receipt_has_call_fences ? fenced.length : 1);
  const [error,setError] = useState('');
  const request = useRef<{body:string; id:string}|null>(null);
  return <details>
    <summary>Settle from reviewed usage</summary>
    <form onSubmit={event=>{
      event.preventDefault();
      if(busy)return;
      const fields = new FormData(event.currentTarget);
      const calls:ReceiptModelCall[] = Array.from({length:count},(_, index)=>{
        const sequence = index+1;
        return {sequence,input_tokens:Number(fields.get(`input-${sequence}`)),output_tokens:Number(fields.get(`output-${sequence}`))};
      });
      const data = {expected_run_version:run.run_version,currency:run.currency ?? 'USD' as const,
        evidence_sha256:String(fields.get('digest')).trim().toLowerCase(),calls,confirm_reviewed_receipt:true as const};
      const body = JSON.stringify(data);
      if(request.current?.body!==body)request.current={body,id:crypto.randomUUID()};
      setError('');
      const request_id = request.current.id;
      void save(()=>api.reconcileUnknownModelRun(workspaceId,run.run_id,{...data,request_id})).catch(cause=>
        setError(cause instanceof Error ? cause.message : 'Reviewed usage could not be recorded.'));
    }}>
      <label>Evidence SHA-256 <input dir="ltr" spellCheck={false} name="digest" pattern="[0-9a-fA-F]{64}" required/></label>
      {!run.receipt_has_call_fences&&<label>Number of calls <select value={count} onChange={event=>setCount(Number(event.target.value))}>
        {Array.from({length:run.receipt_call_limit ?? 0},(_, index)=><option key={index+1}>{index+1}</option>)}
      </select></label>}
      {Array.from({length:count},(_, index)=>{
        const sequence=index+1;
        const call=fenced.find(item=>item.sequence===sequence);
        return <fieldset key={sequence}>
          <legend>Call {sequence}</legend>
          <label>Input tokens <input name={`input-${sequence}`} type="number" min={0} max={10000000}
            defaultValue={call?.input_tokens ?? undefined} readOnly={call?.state==='recorded'} required/></label>
          <label>Output tokens <input name={`output-${sequence}`} type="number" min={0} max={10000000}
            defaultValue={call?.output_tokens ?? undefined} readOnly={call?.state==='recorded'} required/></label>
        </fieldset>;
      })}
      <label><input type="checkbox" required/> I matched this receipt to every billed or uncertain call and authorize the charge at the Run's pinned rate.</label>
      <ActionButton permission="manage" type="submit" disabled={busy}>Record reviewed usage</ActionButton>
      {error&&<p role="alert">{error}</p>}
    </form>
  </details>;
}
