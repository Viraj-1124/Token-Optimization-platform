# TokenLab demo guide

## Start the app

Start the backend and frontend in separate PowerShell terminals:

```powershell
cd "C:\Users\rushi\OneDrive\Documents\Token Optimization platform\backend"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

```powershell
cd "C:\Users\rushi\OneDrive\Documents\Token Optimization platform\frontend"
npm install
npm run dev
```

Open `http://localhost:5173`. The Layer 3 **Demo example** menu loads a matching task, prompt, and context; the same prompt and context are shared with Layers 1 and 2.

## Example 1: Layer 1 prompt cleanup

Open Layer 1 and paste:

```text
Explain database indexes in three bullet points. Keep it concise.
Explain database indexes in three bullet points. Keep it concise.
```

Click **Analyze prompt**. Show the duplicate-sentence change, token counts, and constraint check. Explain that this is a deterministic rewrite and makes no model call.

## Example 2: Layer 2 context pruning

Open Layer 3 and choose **Summary + stale context**, then open Layer 2. Click **Optimize context**. The input includes a PostgreSQL decision, a Friday demo deadline, and an older MongoDB brainstorm. Show the retained context, compact memory, and measured token changes. Explain that the ranking is lexical and review the retained text before use.

## Example 3: Layer 3 skill selection and comparison

Choose **Coding + exact constraints** in Layer 3. Click **Select strategy** with **Contextual bandit** selected. Point out the task-specific skill, selected technique, expected and measured input-token savings, alternatives, and eligibility explanations. Switch the policy to **Fixed Layer 1 rules** or **Fixed Layer 1 + Layer 2** to compare its choices.

Click **Compare all policies** to run the same input through fixed Layer 1, fixed Layer 1+2, the adaptive policy, and each individual strategy arm. This measures deterministic input-token changes and a static constraint check; it does not generate responses.

## Example 4: Risk gate and no-op

- Choose **High-risk + safety gate**. The security terms disable exploration and narrow eligible strategies. Show that the original prompt and context remain available as a fallback.
- Choose **Short task + expected no-op**. The adaptive policy should keep the original inputs when measured savings are below its threshold.

## Demonstrate the learning loop

1. Compare several examples from the **same task/context bucket** using a stable dataset ID and unique sample IDs. For each sample, run the original and transformed inputs against the **same model, system instructions, and generation settings** in your external evaluator.
2. Record the evaluator's quality score, accuracy score, constraint result, model latency, and actual/baseline cost in the paired benchmark form. Do not enter estimates as measured results.
3. Repeat until an individual context-pruning or memory strategy has at least three benchmark feedback samples for that bucket. The adaptive policy then considers that arm; failures can gate it again.
4. Refresh the learning dashboard to show reward, success/failure rates, category performance, token savings, and exploration/exploitation counts.

For a real dataset, call `POST /api/adaptive/benchmark/compare` with multiple samples at `http://localhost:8000/docs`. The demo menu provides one interactive sample at a time; it is useful for presentation, but a versioned dataset is better for research comparisons.

## Be clear about what the demo measures

The current app does not call an LLM. Token savings and local optimizer latency are measured locally. Quality and accuracy require your paired evaluator; API cost requires actual pricing/call measurements or a configured model profile (input cost only). User ratings are subjective and update the bandit at reduced weight; they do not count as benchmark correctness.
