import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
import './layer2.css';
import './layer3.css';

const sample = `You are an expert assistant. Please explain how caching works.\n\nPlease be concise and use bullet points. Please be concise and use bullet points.`;
const demoScenarios = {
  summary: { label:'Summary + stale context', task:'Summarize the launch decision and list the next actions.', prompt:'Summarize the launch decision in 3 bullets. Include the selected database and the deadline.', context:'instruction: Preserve decisions and deadlines. Do not present old brainstorms as final decisions.\nuser: The team selected PostgreSQL for the first release.\nassistant: We should keep the first release small and use PostgreSQL.\ndecision: PostgreSQL is selected. The demo is Friday; the API must be ready Thursday.\nretrieved: An older brainstorm suggested MongoDB for a prototype.\nuser: Please summarize the launch decision and next steps.' },
  coding: { label:'Coding + exact constraints', task:'Implement a Python email normalizer while preserving the specified behavior.', prompt:'Write a Python function that trims surrounding whitespace and lowercases the domain. Do not remove plus tags. Preserve the local-part case. Return code only.', context:'instruction: Return runnable Python 3 code only.\ndecision: The local part must retain its case.\nretrieved: An old draft lowercased the entire address.\nuser: Example input: Alice+Build@EXAMPLE.COM. Expected output: Alice+Build@example.com.' },
  security: { label:'High-risk + safety gate', task:'Review this security incident and list safe containment steps.', prompt:'Give a concise incident response checklist. Do not delete evidence. Preserve timestamps and identify uncertain facts.', context:'instruction: Never delete or overwrite incident evidence. Preserve timestamps.\ndecision: Isolate the affected host after capturing volatile evidence.\nuser: EDR alert started at 09:42 UTC on the payment worker.\nretrieved: A generic runbook says to reboot immediately.\nuser: The affected host is still serving requests; explain a safe containment order.' },
  noop: { label:'Short task + expected no-op', task:'Answer a simple arithmetic question.', prompt:'What is 2 + 2? Reply with only the number.', context:'' },
};

function describeContextDiff(sourceItems, context) {
  const reasons = context?.reasons || [];
  const removed = new Set(context?.removed_indices || []);
  const pruningDisabled = context?.strategy === 'disabled';
  const kept = new Set(pruningDisabled
    ? sourceItems.map((_, index) => index)
    : reasons.map(reason => reason.index));

  return sourceItems.map((item, index) => {
    const reason = reasons.find(entry => entry.index === index);
    const normalized = item.content.replace(/\s+/g, ' ').trim().toLowerCase();
    const duplicateOf = sourceItems.findIndex((candidate, candidateIndex) =>
      candidateIndex < index && candidate.content.replace(/\s+/g, ' ').trim().toLowerCase() === normalized);
    const isKept = kept.has(index);
    let explanation;
    if (pruningDisabled) explanation = 'Pruning is disabled; original item retained.';
    else if (isKept) explanation = `${reason?.reason || 'Selected'}${reason ? ` · rank score ${reason.score}` : ''}`;
    else if (removed.has(index) && duplicateOf >= 0) explanation = `Duplicate of earlier item ${duplicateOf + 1}; duplicate content is collapsed.`;
    else explanation = `Outside the selected ${context?.strategy || 'context'} ranking (16-item limit; critical items are retained).`;
    return { ...item, index, isKept, explanation };
  });
}

function ContextDiff({ sourceItems, context }) {
  const rows = describeContextDiff(sourceItems, context);
  const keptRows = rows.filter(row => row.isKept);
  const prunedRows = rows.filter(row => !row.isKept);
  return <section className="context-diff panel">
    <div className="panel-head">
      <div><span className="step">DIFF</span><b>Context pruning diff</b></div>
      <span className="hint">{keptRows.length} kept · {prunedRows.length} pruned · {context.strategy}</span>
    </div>
    <div className="context-diff-grid">
      <article className="context-diff-column">
        <div className="context-diff-label">ORIGINAL CONTEXT · {rows.length} ITEMS</div>
        <div className="context-diff-list">
          {rows.length ? rows.map(row => <div className="context-diff-row" key={row.index}>
            <div className="context-diff-meta"><span className={`context-diff-status ${row.isKept ? 'kept' : 'pruned'}`}>{row.isKept ? 'KEPT' : 'PRUNED'}</span><span className="context-diff-kind">{row.kind}</span></div>
            <p>{row.content}</p>
            <small>{row.explanation}</small>
          </div>) : <div className="empty">No context items were supplied.</div>}
        </div>
      </article>
      <article className="context-diff-column">
        <div className="context-diff-label">OPTIMIZED CONTEXT · {keptRows.length} ITEMS</div>
        <div className="context-diff-list">
          {keptRows.length ? keptRows.map(row => <div className="context-diff-row optimized" key={row.index}>
            <div className="context-diff-meta"><span className="context-diff-status kept">KEPT</span><span className="context-diff-kind">{row.kind}</span></div>
            <p>{row.content}</p>
            <small>{row.explanation}</small>
          </div>) : <div className="empty">No context items remain.</div>}
        </div>
      </article>
    </div>
    <div className="card-note">Context tokens: {context.original_tokens} → {context.optimized_tokens} · saved {context.tokens_saved} ({context.savings_percent}%). Rank labels are lexical heuristics; review the retained context before use.</div>
  </section>;
}

function App() {
  const [prompt, setPrompt] = useState(sample);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [layer, setLayer] = useState('prompt');
  const [task, setTask] = useState('Summarize the launch decision and list the next actions.');
  const [contextText, setContextText] = useState('instruction: Keep decisions and deadlines.\nuser: The team selected PostgreSQL for the first release.\nassistant: We should keep the first release small and use PostgreSQL.\nuser: The demo is on Friday; the API must be ready Thursday.\nretrieved: A previous brainstorm mentioned using MongoDB for a prototype.\nuser: Can you summarize the launch decision and next steps?');
  const [strategy, setStrategy] = useState('conservative');
  const [layer2Options, setLayer2Options] = useState({enable_pruning:true,enable_memory:true,enable_cache:true,enable_workflow:true,enable_routing:true});
  const [layer2, setLayer2] = useState(null);
  const [layer2SourceItems, setLayer2SourceItems] = useState([]);
  const [layer2Busy, setLayer2Busy] = useState(false);
  const [layer2Error, setLayer2Error] = useState('');
  const [adaptiveTask, setAdaptiveTask] = useState('Summarize the launch decision and list the next actions.');
  const [adaptivePrompt, setAdaptivePrompt] = useState('Summarize the decision and provide the next actions. Keep the response concise.');
  const [adaptivePolicy, setAdaptivePolicy] = useState('adaptive_bandit');
  const [demoScenario, setDemoScenario] = useState('summary');
  const [modelProfilesText, setModelProfilesText] = useState('');
  const [qualityRequirement, setQualityRequirement] = useState(.8);
  const [adaptiveResult, setAdaptiveResult] = useState(null);
  const [adaptiveFeedback, setAdaptiveFeedback] = useState(null);
  const [adaptiveDashboard, setAdaptiveDashboard] = useState(null);
  const [adaptiveBenchmark, setAdaptiveBenchmark] = useState(null);
  const [adaptiveError, setAdaptiveError] = useState('');
  const [adaptiveBusy, setAdaptiveBusy] = useState(false);
  const [qualityRating, setQualityRating] = useState(null);
  const [taskSatisfied, setTaskSatisfied] = useState(null);
  const [userConstraintViolation, setUserConstraintViolation] = useState(null);
  const [benchmarkPolicy, setBenchmarkPolicy] = useState('adaptive_bandit');
  const [benchmarkQuality, setBenchmarkQuality] = useState('');
  const [benchmarkAccuracy, setBenchmarkAccuracy] = useState('');
  const [benchmarkViolation, setBenchmarkViolation] = useState(null);
  const [benchmarkFeedback, setBenchmarkFeedback] = useState({});
  const [benchmarkLatency, setBenchmarkLatency] = useState('');
  const [benchmarkActualCost, setBenchmarkActualCost] = useState('');
  const [benchmarkBaselineCost, setBenchmarkBaselineCost] = useState('');
  function loadDemoScenario(key) {
    const d=demoScenarios[key]; setDemoScenario(key); setTask(d.task); setAdaptiveTask(d.task);
    setPrompt(d.prompt); setAdaptivePrompt(d.prompt); setContextText(d.context);
    setAdaptiveResult(null); setAdaptiveBenchmark(null); setAdaptiveFeedback(null); setBenchmarkFeedback({}); setAdaptiveError(''); setLayer2(null); setLayer2SourceItems([]); setLayer2Error('');
  }
  async function run() {
    setBusy(true); setError('');
    try {
      const res = await fetch('http://localhost:8000/api/optimize', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt }) });
      if (!res.ok) throw new Error((await res.json()).detail || 'Optimization failed');
      setResult(await res.json());
    } catch (e) { setError(`${e.message}. Start the API at http://localhost:8000 and try again.`); }
    finally { setBusy(false); }
  }
  const copy = async () => { if (result) await navigator.clipboard.writeText(result.optimized); };
  async function runLayer2() {
    setLayer2Busy(true); setLayer2Error(''); setLayer2(null);
    const items = contextText.split('\n').map(line => line.trim()).filter(Boolean).map(line => {
      const match = line.match(/^(instruction|decision|retrieved|memory|assistant|user|system):\s*(.*)$/i);
      return match ? { role: ['instruction','decision','retrieved','memory'].includes(match[1].toLowerCase()) ? 'system' : match[1].toLowerCase(), kind: ['instruction','decision','retrieved','memory'].includes(match[1].toLowerCase()) ? match[1].toLowerCase() : 'conversation', content: match[2] } : { role: 'user', kind: 'conversation', content: line };
    });
    setLayer2SourceItems(items);
    try {
      const res = await fetch('http://localhost:8000/api/layer2/optimize', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ task, items, strategy, max_items: 16, ...layer2Options }) });
      if (!res.ok) throw new Error((await res.json()).detail || 'Context analysis failed');
      setLayer2(await res.json());
    } catch (e) { setLayer2Error(`${e.message}. Start the API at http://localhost:8000 and try again.`); }
    finally { setLayer2Busy(false); }
  }
  function adaptiveItems() {
    return contextText.split('\n').map(line => line.trim()).filter(Boolean).map(line => {
      const match = line.match(/^(instruction|decision|retrieved|memory|assistant|user|system):\s*(.*)$/i);
      return match ? { role: ['instruction','decision','retrieved','memory'].includes(match[1].toLowerCase()) ? 'system' : match[1].toLowerCase(), kind: ['instruction','decision','retrieved','memory'].includes(match[1].toLowerCase()) ? match[1].toLowerCase() : 'conversation', content: match[2] } : { role: 'user', kind: 'conversation', content: line };
    });
  }
  async function loadAdaptiveDashboard() {
    try { const res = await fetch('http://localhost:8000/api/adaptive/dashboard'); if (res.ok) setAdaptiveDashboard(await res.json()); } catch {}
  }
  async function runAdaptive() {
    setAdaptiveBusy(true); setAdaptiveError(''); setAdaptiveFeedback(null); setAdaptiveBenchmark(null);
    try {
      const modelProfiles=modelProfilesText.trim()?JSON.parse(modelProfilesText):[];
      const res = await fetch('http://localhost:8000/api/adaptive/optimize', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({task:adaptiveTask,prompt:adaptivePrompt,context:adaptiveItems(),policy:adaptivePolicy,epsilon:.12,allow_exploration:true,model_profiles:modelProfiles,quality_requirement:Number(qualityRequirement)}) });
      if (!res.ok) throw new Error((await res.json()).detail || 'Adaptive decision failed');
      setAdaptiveResult(await res.json()); await loadAdaptiveDashboard();
    } catch(e) { setAdaptiveError(`${e.message}. Start the API at http://localhost:8000 and try again.`); }
    finally { setAdaptiveBusy(false); }
  }
  async function sendAdaptiveFeedback() {
    if (!adaptiveResult) return;
    try {
      const res = await fetch('http://localhost:8000/api/adaptive/feedback', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({experiment_id:adaptiveResult.experiment_id,source:'user',quality_rating:qualityRating==null?null:Number(qualityRating),task_satisfied:taskSatisfied,constraint_violation:userConstraintViolation})});
      if (!res.ok) throw new Error((await res.json()).detail || 'Feedback failed');
      setAdaptiveFeedback(await res.json()); await loadAdaptiveDashboard();
    } catch(e) { setAdaptiveError(e.message); }
  }
  async function comparePolicies() {
    setAdaptiveBusy(true); setAdaptiveError(''); setBenchmarkFeedback({});
    try {
      const modelProfiles=modelProfilesText.trim()?JSON.parse(modelProfilesText):[];
      const res = await fetch('http://localhost:8000/api/adaptive/benchmark/compare',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({dataset_id:'interactive-single-sample',samples:[{sample_id:`sample-${Date.now()}`,task:adaptiveTask,prompt:adaptivePrompt,context:adaptiveItems()}],model_profiles:modelProfiles,quality_requirement:Number(qualityRequirement)})});
      if (!res.ok) throw new Error((await res.json()).detail || 'Policy comparison failed');
      setAdaptiveBenchmark(await res.json()); await loadAdaptiveDashboard();
    } catch(e) { setAdaptiveError(e.message); }
    finally { setAdaptiveBusy(false); }
  }
  async function submitBenchmarkFeedback() {
    const sample=adaptiveBenchmark?.samples?.[benchmarkPolicy]?.[0]; if(!sample)return;
    try {
      const res=await fetch('http://localhost:8000/api/adaptive/feedback',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({experiment_id:sample.experiment_id,source:'benchmark',benchmark_id:adaptiveBenchmark.dataset_id,sample_id:sample.sample_id,benchmark_quality:Number(benchmarkQuality),accuracy_score:Number(benchmarkAccuracy),constraint_violation:benchmarkViolation,actual_latency_ms:benchmarkLatency===''?null:Number(benchmarkLatency),actual_cost_usd:benchmarkActualCost===''?null:Number(benchmarkActualCost),baseline_cost_usd:benchmarkBaselineCost===''?null:Number(benchmarkBaselineCost)})});
      if(!res.ok)throw new Error((await res.json()).detail||'Benchmark feedback failed');
      const feedbackResult=await res.json(); setBenchmarkFeedback(prev=>({...prev,[benchmarkPolicy]:feedbackResult})); await loadAdaptiveDashboard();
    }catch(e){setAdaptiveError(e.message);}
  }
  return <main className="shell">
    <header><div className="brand"><span className="mark">T</span><span>Token<span className="accent">Lab</span></span></div><span className="badge"><i/> DETERMINISTIC ENGINE</span></header>
    <nav className="layer-tabs"><button className={layer==='prompt'?'active':''} onClick={()=>setLayer('prompt')}><span>Prompt Optimization</span></button><button className={layer==='context'?'active':''} onClick={()=>setLayer('context')}><span>Context &amp; Workflow</span></button><button className={layer==='adaptive'?'active':''} onClick={()=>{setLayer('adaptive');loadAdaptiveDashboard();}}><span>Adaptive Intelligence</span></button></nav>
    {layer==='prompt' && <><section className="hero"><div className="eyebrow">RESEARCH WORKBENCH <span>·</span> v0.1</div><h1>Spend fewer tokens.<br/><em>Keep the intent.</em></h1><p>Measure conservative prompt optimizations before you put them to work. No LLM call required.</p></section>
    <section className="workspace"><div className="panel input-panel"><div className="panel-head"><div><span className="step">01</span><b>Original prompt</b></div><span className="hint">Paste a prompt to analyze</span></div><textarea value={prompt} onChange={e => setPrompt(e.target.value)} placeholder="Describe the task and constraints…"/><div className="panel-foot"><span>{prompt.length} characters</span><button className="run" disabled={busy || !prompt.trim()} onClick={run}>{busy ? 'Analyzing…' : 'Analyze prompt'} <span>→</span></button></div></div>
      <div className="panel output-panel"><div className="panel-head"><div><span className="step">02</span><b>Optimized prompt</b></div>{result && <button className="copy" onClick={copy}>Copy ↗</button>}</div>{result ? <><div className="result-text">{result.optimized}</div><div className="strategy"><span>ADAPTIVE STRATEGY</span><p>{result.strategy}</p>{result.changes.map(x => <small key={x}>✓ {x}</small>)}</div></> : <div className="empty"><div className="empty-icon">↘</div><b>Results will appear here</b><span>Run an analysis to see the proposed prompt.</span></div>}</div></section>
    {error && <div className="error">{error}</div>}
    {result && <><section className="metrics"><article><span>TOKEN COUNT · {result.tokens.tokenizer}</span><div><strong>{result.tokens.original_tokens}</strong><i>→</i><strong className="green">{result.tokens.optimized_tokens}</strong></div><small>Original <b>·</b> Optimized</small></article><article><span>TOKENS SAVED</span><div><strong className="green">{result.tokens.saved_tokens}</strong></div><small>{result.tokens.savings_percent}% reduction</small></article><article><span>BLAST RADIUS</span><div><strong className="risk">{result.blast_radius.level.toUpperCase()}</strong></div><small>{result.blast_radius.character_change_percent}% character change</small></article><article><span>CONSTRAINT CHECK</span><div><strong className={result.evaluation.constraint_preservation === 'pass' ? 'green' : 'risk'}>{result.evaluation.constraint_preservation.toUpperCase()}</strong></div><small>{result.evaluation.preserved_constraint_terms}/{result.evaluation.original_constraint_terms} terms preserved</small></article></section><section className="notice"><span>ⓘ</span><p><b>Research note</b> — {result.evaluation.quality_note} Cost savings are not estimated without a target model and current pricing. Category detected: <b>{result.category}</b>.</p></section>{result.warnings.map(w => <section className="warning" key={w}>⚠ {w}</section>)}</>}
    </>}
    {layer==='context' && <><section className="hero"><div className="eyebrow">LAYER 2 <span>·</span> CONTEXT & WORKFLOW</div><h1>Carry what matters.<br/><em>Skip the rest.</em></h1><p>Prune context and build compact memory while retaining decisions and critical instructions.</p></section>
      <section className="panel context-panel"><div className="panel-head"><div><span className="step">01</span><b>Current task</b></div><span className="hint">What should the model do now?</span></div><input className="task-input" value={task} onChange={e=>setTask(e.target.value)} placeholder="Describe the current task"/><div className="panel-head context-head"><div><span className="step">02</span><b>Conversation & retrieved context</b></div><span className="hint">One message per line · prefix instruction:, decision:, retrieved:</span></div><textarea className="context-input" value={contextText} onChange={e=>setContextText(e.target.value)} placeholder="user: ..."/><div className="controls-row"><label>Pruning strategy <select value={strategy} onChange={e=>setStrategy(e.target.value)}><option value="conservative">Conservative</option><option value="relevance">Relevance</option><option value="recent">Recent</option></select></label>{Object.entries({enable_pruning:'Prune context',enable_memory:'Compact memory',enable_cache:'Local cache',enable_workflow:'Workflow advice',enable_routing:'Model routing'}).map(([key,label])=><label className="check-control" key={key}><input type="checkbox" checked={layer2Options[key]} onChange={e=>setLayer2Options({...layer2Options,[key]:e.target.checked})}/>{label}</label>)}</div><div className="panel-foot"><span>Exact cache · critical context retained</span><button className="run" disabled={layer2Busy||!task.trim()} onClick={runLayer2}>{layer2Busy?'Analyzing…':'Optimize context'} <span>→</span></button></div></section>
      {layer2Error&&<div className="error">{layer2Error}</div>}
      {layer2&&<><section className="metrics"><article><span>CONTEXT TOKENS · {layer2.context.tokenizer}</span><div><strong>{layer2.context.original_tokens}</strong><i>→</i><strong className="green">{layer2.context.optimized_tokens}</strong></div><small>Original <b>·</b> Optimized</small></article><article><span>PRUNED TOKENS</span><div><strong className="green">{layer2.context.tokens_saved}</strong></div><small>{layer2.context.savings_percent}% input reduction</small></article><article><span>LOCAL CACHE</span><div><strong className={layer2.cache.hit?'green':''}>{layer2.cache.hit?'HIT':'MISS'}</strong></div><small>{layer2.latency_ms} ms · response cache hit rate {layer2.cache_stats.response_hit_rate_percent}% since clear</small></article><article><span>WORKFLOW CALLS · ESTIMATE</span><div><strong>{layer2.workflow.calls_before_estimate??'—'}</strong><i>→</i><strong className="green">{layer2.workflow.calls_after_estimate??'—'}</strong></div><small>Heuristic · no LLM calls executed</small></article></section>
      <ContextDiff sourceItems={layer2SourceItems} context={layer2.context}/>
      <section className="layer2-grid"><article className="panel layer-card"><div className="panel-head"><b>Selected context</b><span className="hint">{layer2.context.strategy} pruning</span></div><div className="context-list">{layer2.context.items.map((item,i)=><div className="context-row" key={i}><span>{item.kind}</span><p>{item.content}</p></div>)}</div><div className="card-note">{layer2.context.note}</div></article><article className="panel layer-card"><div className="panel-head"><b>Compact memory</b><span className="hint">{layer2.memory.method}</span></div><pre className="memory-output">{layer2.memory.memory||'No memory created.'}</pre><div className="card-note">Tokens: {layer2.memory.original_tokens??0} → {layer2.memory.memory_tokens??0} · saved {layer2.memory.tokens_saved??0} ({layer2.memory.savings_percent??0}%). {layer2.memory.note||'Memory generation disabled.'}</div></article></section>
      <section className="layer2-grid"><article className="panel layer-card"><div className="panel-head"><b>Workflow & model recommendation</b></div><div className="recommendation"><span>WORKFLOW</span><p>{layer2.workflow.workflow}</p><span>COMPLEXITY · {layer2.workflow.complexity}</span><span>MODEL TIER · {layer2.model_routing.recommended_tier}</span><p>{layer2.model_routing.reason}</p><small>{layer2.model_routing.note}</small></div></article><article className="panel layer-card"><div className="panel-head"><b>Cache & savings accounting</b></div><div className="recommendation"><p>{layer2.cache.note}</p><p>{layer2.workflow.note}</p><span>API COST SAVINGS · NOT ESTIMATED</span><small>Token pruning is input reduction. Cache hits here reuse local analysis only; no avoided LLM call or provider cost is counted.</small>{layer2.semantic_candidates.length>0&&<><span>SIMILAR QUERY CANDIDATES · MANUAL REVIEW</span>{layer2.semantic_candidates.map((c,i)=><small key={i}>{Math.round(c.similarity*100)}% match · not reused</small>)}</>}</div></article></section></>}
    </>}
    {layer==='adaptive'&&<><section className="hero"><div className="eyebrow">LAYER 3 <span>·</span> ADAPTIVE INTELLIGENCE</div><h1>Learn from evidence.<br/><em>Explain every choice.</em></h1><p>A contextual bandit selects among Layer 1 and Layer 2 techniques. No model quality is inferred without observed output feedback.</p></section>
      <section className="panel adaptive-form"><div className="panel-head"><div><span className="step">01</span><b>Task and inputs</b></div><span className="hint">Existing Layer 1 & Layer 2 strategies are reused</span></div><div className="adaptive-controls demo-controls"><label>Demo example <select value={demoScenario} onChange={e=>loadDemoScenario(e.target.value)}>{Object.entries(demoScenarios).map(([key,d])=><option key={key} value={key}>{d.label}</option>)}</select></label><span>Loads the task, prompt and shared Layer 2 context for every tab.</span></div><input className="task-input" value={adaptiveTask} onChange={e=>setAdaptiveTask(e.target.value)} placeholder="Current task"/><textarea className="adaptive-prompt" value={adaptivePrompt} onChange={e=>setAdaptivePrompt(e.target.value)} placeholder="Prompt"/><div className="panel-head"><b>Context uses Layer 2 context above</b><button className="copy" onClick={()=>setAdaptivePolicy('adaptive_bandit')}>Adaptive policy</button></div><textarea className="adaptive-profile-input" value={modelProfilesText} onChange={e=>setModelProfilesText(e.target.value)} placeholder='Optional JSON model profiles: [{"model_id":"...","provider":"...","tier":"low-cost","quality_score":0.9,"input_cost_per_million":0.2,"p50_latency_ms":400}]'/><div className="adaptive-controls"><label>Policy <select value={adaptivePolicy} onChange={e=>setAdaptivePolicy(e.target.value)}><option value="adaptive_bandit">Contextual bandit</option><option value="fixed_rules">Fixed Layer 1 rules</option><option value="layer2">Fixed Layer 1 + Layer 2</option></select></label><label>Minimum quality <input type="number" min="0" max="1" step=".05" value={qualityRequirement} onChange={e=>setQualityRequirement(e.target.value)}/></label><span>Exploration rate 12% · reduced to 0 for high-risk tasks</span><button className="run" disabled={adaptiveBusy||!adaptiveTask.trim()||!adaptivePrompt.trim()} onClick={runAdaptive}>{adaptiveBusy?'Selecting…':'Select strategy'} →</button><button className="copy" disabled={adaptiveBusy} onClick={comparePolicies}>Compare all policies</button></div><div className="card-note">Model profiles are user-configured and advisory. Quality scores and prices must come from your own evaluation/catalog.</div></section>
      {adaptiveError&&<div className="error">{adaptiveError}</div>}
      {adaptiveResult&&<><section className="decision-banner"><div><span>SELECTED STRATEGY · {adaptiveResult.decision.selection_mode.toUpperCase()}</span><h2>{adaptiveResult.decision.selected_label}</h2><p>{adaptiveResult.decision.reason}</p></div><div className="decision-numbers"><div><small>EXPECTED SAVINGS</small><b>{adaptiveResult.decision.expected_token_savings} tokens</b></div><div><small>MEASURED SAVINGS</small><b>{adaptiveResult.metrics.saved_tokens} tokens · {adaptiveResult.metrics.savings_percent}%</b></div><div><small>QUALITY / ACCURACY</small><b>Not measured</b></div></div></section>
      <section className="layer2-grid"><article className="panel layer-card"><div className="panel-head"><b>Optimized inputs</b><button className="copy" onClick={()=>navigator.clipboard.writeText(adaptiveResult.optimized_prompt)}>Copy prompt ↗</button></div><pre className="memory-output">{adaptiveResult.optimized_prompt}{adaptiveResult.optimized_context.length?`\n\n${adaptiveResult.optimized_context.map(x=>`[${x.role}/${x.kind}] ${x.content}`).join('\n')}`:''}</pre><div className="card-note">Constraint check: {adaptiveResult.constraint_check.constraint_preservation}. {adaptiveResult.quality.note} {adaptiveResult.fallback&&<button className="copy" onClick={()=>navigator.clipboard.writeText(JSON.stringify({prompt:adaptiveResult.fallback.prompt,context:adaptiveResult.fallback.context},null,2))}>Copy baseline fallback ↗</button>}</div></article><article className="panel layer-card"><div className="panel-head"><b>Why this strategy?</b><span className="hint">Context · {adaptiveResult.decision.state.context_key}</span></div><div className="recommendation"><p>{adaptiveResult.decision.reason}</p><span>SKILL · {adaptiveResult.decision.adaptive_skill.category} · {adaptiveResult.decision.adaptive_skill.aggression}</span><small>{adaptiveResult.decision.adaptive_skill.boundary}</small><span>MODEL TIER · {adaptiveResult.decision.model_routing.recommended_tier}</span><small>Selected model: {adaptiveResult.decision.model_routing.selected_model?.model_id||'not configured'} · {adaptiveResult.decision.model_routing.note}</small><span>FALLBACK</span><small>{adaptiveResult.decision.selection_details.fallback_action}{adaptiveResult.decision.model_routing.fallback_model?` · model ${adaptiveResult.decision.model_routing.fallback_model.model_id}`:''}</small><span>COST EFFECT</span><small>{adaptiveResult.decision.expected_cost_savings==null?'Model price is unset, so API savings are unknown.':`Estimated input cost savings: $${adaptiveResult.decision.expected_cost_savings}.`} Local optimization overhead: {adaptiveResult.metrics.optimizer_latency_ms} ms.</small></div></article></section>
      <section className="panel layer-card alternatives"><div className="panel-head"><b>Alternatives considered</b><span className="hint">Expected reward uses observed feedback plus a prior</span></div><div className="alt-table"><div className="alt-row alt-head"><span>Strategy</span><span>Eligible</span><span>Expected reward</span><span>Predicted tokens saved</span><span>Feedback N</span><span>Gate / rationale</span></div>{adaptiveResult.decision.alternatives.map(a=><div className="alt-row" key={a.action}><span>{a.label}</span><span>{a.eligible?'Yes':'Gated'}</span><span>{a.expected_reward}</span><span>{a.predicted_token_savings} · {a.predicted_savings_percent}%</span><span>{a.effective_feedback_count}</span><span>{a.reason}</span></div>)}</div></section>
      <section className="panel feedback-panel"><div className="panel-head"><b>Feedback for this experiment</b><span className="hint">Subjective signal · not accuracy ground truth</span></div><div className="feedback-controls"><label>Output quality <select value={qualityRating??''} onChange={e=>setQualityRating(e.target.value===''?null:Number(e.target.value))}><option value="">Not rated</option>{[1,2,3,4,5].map(x=><option key={x} value={x}>{x} / 5</option>)}</select></label><label>Task satisfied? <select value={taskSatisfied==null?'':String(taskSatisfied)} onChange={e=>setTaskSatisfied(e.target.value===''?null:e.target.value==='true')}><option value="">Not rated</option><option value="true">Yes</option><option value="false">No</option></select></label><label>Constraint check <select value={userConstraintViolation==null?'':String(userConstraintViolation)} onChange={e=>setUserConstraintViolation(e.target.value===''?null:e.target.value==='true')}><option value="">Not checked</option><option value="false">Preserved</option><option value="true">Violation</option></select></label><button className="run" disabled={!!adaptiveFeedback||(qualityRating==null&&taskSatisfied==null)} onClick={sendAdaptiveFeedback}>{adaptiveFeedback?'Feedback recorded':'Submit feedback'}</button></div>{adaptiveFeedback&&<div className="card-note">Reward {adaptiveFeedback.reward.reward} · learning weight {adaptiveFeedback.learning_weight} · {adaptiveFeedback.reward.correctness_note} {adaptiveFeedback.fallback.recommended?'Fallback to baseline recommended.':''}</div>}</section></>}
      {adaptiveBenchmark&&<><section className="panel alternatives"><div className="panel-head"><b>Paired policy and strategy comparison</b><span className="hint">Same sample inputs · actions scored individually</span></div><div className="benchmark-cards">{Object.entries(adaptiveBenchmark.conditions).map(([name,m])=><article key={name}><span>{name}</span><b>{m.saved_tokens} tokens saved · {m.savings_percent}%</b><small>Constraint static pass {m.constraint_pass_rate}% · quality, accuracy and cost not measured</small></article>)}</div><div className="card-note">{adaptiveBenchmark.evaluation_scope}</div></section><section className="panel feedback-panel"><div className="panel-head"><b>Record paired model evaluation</b><span className="hint">Run original and selected transformed input against the same evaluator</span></div><div className="feedback-controls"><label>Policy / strategy <select value={benchmarkPolicy} onChange={e=>setBenchmarkPolicy(e.target.value)}>{Object.keys(adaptiveBenchmark.samples).map(x=><option key={x}>{x}</option>)}</select></label><label>Quality 0–1 <input type="number" min="0" max="1" step=".1" value={benchmarkQuality} onChange={e=>setBenchmarkQuality(e.target.value)}/></label><label>Accuracy 0–1 <input type="number" min="0" max="1" step=".1" value={benchmarkAccuracy} onChange={e=>setBenchmarkAccuracy(e.target.value)}/></label><label>Constraint check <select value={benchmarkViolation==null?'':String(benchmarkViolation)} onChange={e=>setBenchmarkViolation(e.target.value===''?null:e.target.value==='true')}><option value="">Choose result</option><option value="false">Preserved</option><option value="true">Violation</option></select></label><label>Model latency ms <input type="number" min="0" value={benchmarkLatency} onChange={e=>setBenchmarkLatency(e.target.value)}/></label><label>Actual cost $ <input type="number" min="0" step=".000001" value={benchmarkActualCost} onChange={e=>setBenchmarkActualCost(e.target.value)}/></label><label>Baseline cost $ <input type="number" min="0" step=".000001" value={benchmarkBaselineCost} onChange={e=>setBenchmarkBaselineCost(e.target.value)}/></label><button className="run" disabled={!!benchmarkFeedback[benchmarkPolicy]||benchmarkQuality===''||benchmarkAccuracy===''||benchmarkViolation==null} onClick={submitBenchmarkFeedback}>{benchmarkFeedback[benchmarkPolicy]?'Benchmark saved':'Save benchmark feedback'}</button></div><pre className="memory-output">{adaptiveBenchmark.samples[benchmarkPolicy]?.[0]?.optimized_prompt||''}{adaptiveBenchmark.samples[benchmarkPolicy]?.[0]?.optimized_context?.map(x=>`\n[${x.role}/${x.kind}] ${x.content}`).join('')||''}</pre><div className="card-note">Enter measurements from your paired evaluator. The platform does not generate outputs or verify submitted benchmark scores.</div>{benchmarkFeedback[benchmarkPolicy]&&<div className="card-note">Benchmark reward {benchmarkFeedback[benchmarkPolicy].reward.reward} · full-weight update. {benchmarkFeedback[benchmarkPolicy].reward.correctness_note}</div>}</section></>}
      <section className="adaptive-dashboard"><div className="panel-head"><div><span className="step">02</span><b>Learning dashboard</b></div><button className="copy" onClick={loadAdaptiveDashboard}>Refresh ↻</button></div>{adaptiveDashboard?<><section className="metrics"><article><span>EXPERIMENTS</span><div><strong>{adaptiveDashboard.totals.total||0}</strong></div><small>history records</small></article><article><span>EXPLORE / EXPLOIT</span><div><strong>{adaptiveDashboard.totals.explored||0}</strong><i>/</i><strong>{adaptiveDashboard.totals.exploited||0}</strong></div><small>{(adaptiveDashboard.exploration_rate*100).toFixed(1)}% exploration</small></article><article><span>MEAN OBSERVED REWARD</span><div><strong className="green">{adaptiveDashboard.totals.avg_reward==null?'—':Number(adaptiveDashboard.totals.avg_reward).toFixed(3)}</strong></div><small>feedback on {adaptiveDashboard.totals.feedback_count||0} experiments</small></article><article><span>MODEL TIER ADVICE</span><div className="distribution"><strong>Low {adaptiveDashboard.model_selection_distribution?.['low-cost']||0}</strong><strong>High {adaptiveDashboard.model_selection_distribution?.['high-capability']||0}</strong></div><small>advisory distribution</small></article></section><div className="layer2-grid"><section className="panel layer-card"><div className="panel-head"><b>Strategy performance</b></div><div className="alt-table">{adaptiveDashboard.strategy_stats.map(s=><div className="alt-row" key={s.action}><span>{s.action}</span><span>{s.effective_count.toFixed(2)} weighted updates</span><span>reward {s.mean_reward==null?'—':s.mean_reward.toFixed(3)}</span><span>success {(s.success_rate*100).toFixed(0)}%</span><span>fail {(s.failure_rate*100).toFixed(0)}%</span></div>)}</div><div className="card-note">{adaptiveDashboard.evidence_note}</div></section><section className="panel layer-card"><div className="panel-head"><b>By task category</b></div><div className="alt-table">{adaptiveDashboard.category_performance.map(c=><div className="alt-row" key={c.category}><span>{c.category} · {c.experiments} runs</span><span>reward {c.average_reward==null?'—':c.average_reward.toFixed(3)}</span><span>quality {c.average_user_or_benchmark_quality==null?'—':c.average_user_or_benchmark_quality.toFixed(2)}</span><span>constraints {(c.static_constraint_pass_rate*100).toFixed(0)}%</span><span>latency {c.average_model_latency_ms==null?'—':`${c.average_model_latency_ms.toFixed(0)} ms`}</span><span>input cost delta {c.average_api_cost_savings_usd==null?'—':`$${c.average_api_cost_savings_usd.toFixed(6)}`}</span></div>)}</div></section></div><section className="panel layer-card"><div className="panel-head"><b>Recent token savings and reward history</b></div><div className="alt-table">{adaptiveDashboard.experiments.slice(0,8).map(x=><div className="alt-row" key={x.id}><span>{x.category} · {x.action}</span><span>{x.metrics.saved_tokens} tokens · {x.metrics.savings_percent}%</span><span>{x.selection}</span><span>reward {x.reward==null?'—':x.reward}</span><span>{x.feedback?.source||'awaiting feedback'}</span></div>)}</div></section></>:<div className="empty">Loading adaptive history…</div>}</section>
    </>}
    <footer><span>TOKENLAB <b>·</b> RESEARCH PROTOTYPE</span><span>Prompt analysis <b>→</b> context <b>→</b> evaluation</span></footer>
  </main>;
}

createRoot(document.getElementById('root')).render(<App/>);
