import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

const sample = `You are an expert assistant. Please explain how caching works.\n\nPlease be concise and use bullet points. Please be concise and use bullet points.`;

function App() {
  const [prompt, setPrompt] = useState(sample);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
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
  return <main className="shell">
    <header><div className="brand"><span className="mark">T</span><span>Token<span className="accent">Lab</span></span></div><span className="badge"><i/> DETERMINISTIC ENGINE</span></header>
    <section className="hero"><div className="eyebrow">RESEARCH WORKBENCH <span>·</span> v0.1</div><h1>Spend fewer tokens.<br/><em>Keep the intent.</em></h1><p>Measure conservative prompt optimizations before you put them to work. No LLM call required.</p></section>
    <section className="workspace"><div className="panel input-panel"><div className="panel-head"><div><span className="step">01</span><b>Original prompt</b></div><span className="hint">Paste a prompt to analyze</span></div><textarea value={prompt} onChange={e => setPrompt(e.target.value)} placeholder="Describe the task and constraints…"/><div className="panel-foot"><span>{prompt.length} characters</span><button className="run" disabled={busy || !prompt.trim()} onClick={run}>{busy ? 'Analyzing…' : 'Analyze prompt'} <span>→</span></button></div></div>
      <div className="panel output-panel"><div className="panel-head"><div><span className="step">02</span><b>Optimized prompt</b></div>{result && <button className="copy" onClick={copy}>Copy ↗</button>}</div>{result ? <><div className="result-text">{result.optimized}</div><div className="strategy"><span>ADAPTIVE STRATEGY</span><p>{result.strategy}</p>{result.changes.map(x => <small key={x}>✓ {x}</small>)}</div></> : <div className="empty"><div className="empty-icon">↘</div><b>Results will appear here</b><span>Run an analysis to see the proposed prompt.</span></div>}</div></section>
    {error && <div className="error">{error}</div>}
    {result && <><section className="metrics"><article><span>TOKEN COUNT · {result.tokens.tokenizer}</span><div><strong>{result.tokens.original_tokens}</strong><i>→</i><strong className="green">{result.tokens.optimized_tokens}</strong></div><small>Original <b>·</b> Optimized</small></article><article><span>TOKENS SAVED</span><div><strong className="green">{result.tokens.saved_tokens}</strong></div><small>{result.tokens.savings_percent}% reduction</small></article><article><span>BLAST RADIUS</span><div><strong className="risk">{result.blast_radius.level.toUpperCase()}</strong></div><small>{result.blast_radius.character_change_percent}% character change</small></article><article><span>CONSTRAINT CHECK</span><div><strong className={result.evaluation.constraint_preservation === 'pass' ? 'green' : 'risk'}>{result.evaluation.constraint_preservation.toUpperCase()}</strong></div><small>{result.evaluation.preserved_constraint_terms}/{result.evaluation.original_constraint_terms} terms preserved</small></article></section><section className="notice"><span>ⓘ</span><p><b>Research note</b> — {result.evaluation.quality_note} Cost savings are not estimated without a target model and current pricing. Category detected: <b>{result.category}</b>.</p></section>{result.warnings.map(w => <section className="warning" key={w}>⚠ {w}</section>)}</>}
    <footer><span>TOKENLAB <b>·</b> RESEARCH PROTOTYPE</span><span>Prompt analysis <b>→</b> rules <b>→</b> evaluation</span></footer>
  </main>;
}

createRoot(document.getElementById('root')).render(<App/>);
