"""Single-page Web UI served at GET / for 1-click PR and diff reviews."""

INDEX_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Autonomous Multi-Agent PR Reviewer</title>
  <style>
    :root {
      --bg: #0b1020;
      --card: #131a2e;
      --border: #25304d;
      --text: #e6ecf8;
      --muted: #93a3c4;
      --accent: #4f8cff;
      --critical: #ff4d6d;
      --high: #ff9f43;
      --medium: #feca57;
      --ok: #2ed573;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    .container {
      max-width: 860px;
      margin: 40px auto;
      padding: 0 20px;
    }
    h1 { margin: 0 0 6px; font-size: 1.75rem; }
    .subtitle { color: var(--muted); margin-bottom: 24px; font-size: 0.95rem; }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 20px;
      margin-bottom: 20px;
    }
    label { display: block; font-weight: 600; margin-bottom: 6px; font-size: 0.9rem; }
    input[type="text"], textarea {
      width: 100%;
      background: #0d1324;
      border: 1px solid var(--border);
      border-radius: 8px;
      color: var(--text);
      padding: 10px 12px;
      font-size: 0.95rem;
      font-family: inherit;
    }
    textarea { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; min-height: 150px; }
    .row { display: flex; gap: 12px; align-items: center; margin-top: 14px; flex-wrap: wrap; }
    .checkbox-label { display: flex; align-items: center; gap: 8px; font-weight: 400; color: var(--muted); cursor: pointer; }
    button {
      background: var(--accent);
      color: #fff;
      border: none;
      border-radius: 8px;
      padding: 10px 20px;
      font-size: 0.95rem;
      font-weight: 600;
      cursor: pointer;
    }
    button:disabled { opacity: 0.6; cursor: not-allowed; }
    .tabs { display: flex; gap: 8px; margin-bottom: 16px; }
    .tab {
      background: transparent;
      border: 1px solid var(--border);
      color: var(--muted);
      padding: 7px 14px;
    }
    .tab.active { background: var(--accent); border-color: var(--accent); color: #fff; }
    .hidden { display: none; }
    .finding {
      border-left: 4px solid var(--accent);
      background: #0d1324;
      padding: 12px 14px;
      border-radius: 6px;
      margin-top: 12px;
    }
    .finding.critical { border-left-color: var(--critical); }
    .finding.high { border-left-color: var(--high); }
    .finding.medium { border-left-color: var(--medium); }
    .badge {
      display: inline-block;
      font-size: 0.72rem;
      font-weight: 700;
      padding: 2px 8px;
      border-radius: 999px;
      text-transform: uppercase;
      margin-right: 8px;
    }
    .badge.critical { background: rgba(255,77,109,0.2); color: var(--critical); }
    .badge.high { background: rgba(255,159,67,0.2); color: var(--high); }
    .badge.medium { background: rgba(254,202,87,0.2); color: var(--medium); }
    .error { color: var(--critical); margin-top: 12px; }
    .ok { color: var(--ok); }
    code { background: #1c2540; padding: 2px 5px; border-radius: 4px; font-size: 0.88em; }
  </style>
</head>
<body>
  <div class="container">
    <h1>Autonomous Multi-Agent PR Reviewer</h1>
    <div class="subtitle">Powered by LangGraph + Gemini + Qdrant + Tree-sitter</div>

    <div class="card">
      <div class="tabs">
        <button class="tab active" type="button" onclick="switchMode('pr')">GitHub PR URL</button>
        <button class="tab" type="button" onclick="switchMode('diff')">Paste Git Diff</button>
      </div>

      <div id="pr-panel">
        <label for="prUrl">GitHub Pull Request URL</label>
        <input id="prUrl" type="text" placeholder="https://github.com/owner/repo/pull/1" />
      </div>

      <div id="diff-panel" class="hidden">
        <label for="diffText">Unified Git Diff</label>
        <textarea id="diffText" placeholder="diff --git a/app.py b/app.py&#10;--- a/app.py&#10;+++ b/app.py&#10;@@ -1,1 +1,2 @@&#10;+eval(user_input)"></textarea>
      </div>

      <div class="row">
        <button id="submitBtn" type="button" onclick="runReview()">Run AI Review</button>
        <label class="checkbox-label" id="postToggleWrap">
          <input id="postToGithub" type="checkbox" />
          Post comment directly to GitHub PR
        </label>
      </div>
      <div id="statusMsg" class="error hidden"></div>
    </div>

    <div id="resultCard" class="card hidden">
      <h2 style="margin-top:0">Review Result</h2>
      <p id="summaryText"></p>
      <div id="findingsList"></div>
    </div>
  </div>

  <script>
    let mode = 'pr';
    function switchMode(next) {
      mode = next;
      document.querySelectorAll('.tab').forEach((t, i) => {
        t.classList.toggle('active', (i === 0 && next === 'pr') || (i === 1 && next === 'diff'));
      });
      document.getElementById('pr-panel').classList.toggle('hidden', next !== 'pr');
      document.getElementById('diff-panel').classList.toggle('hidden', next !== 'diff');
      document.getElementById('postToggleWrap').classList.toggle('hidden', next !== 'pr');
    }

    async function runReview() {
      const btn = document.getElementById('submitBtn');
      const status = document.getElementById('statusMsg');
      const resultCard = document.getElementById('resultCard');
      status.classList.add('hidden');
      resultCard.classList.add('hidden');

      const payload = { repo: 'manual/diff' };
      if (mode === 'pr') {
        const prUrl = document.getElementById('prUrl').value.trim();
        if (!prUrl) {
          status.textContent = 'Please enter a GitHub PR URL.';
          status.classList.remove('hidden');
          return;
        }
        payload.pr_url = prUrl;
        payload.post_to_github = document.getElementById('postToGithub').checked;
      } else {
        const diff = document.getElementById('diffText').value.trim();
        if (!diff) {
          status.textContent = 'Please paste a unified git diff.';
          status.classList.remove('hidden');
          return;
        }
        payload.diff = diff;
      }

      btn.disabled = true;
      btn.textContent = 'Analyzing with 3 AI Agents...';
      try {
        const res = await fetch('/review', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Review failed');

        document.getElementById('summaryText').textContent = data.summary;
        const list = document.getElementById('findingsList');
        list.innerHTML = '';
        if (!data.comments || data.comments.length === 0) {
          list.innerHTML = '<p class="ok">No high-confidence bugs or security issues found.</p>';
        } else {
          data.comments.forEach(c => {
            const div = document.createElement('div');
            div.className = 'finding ' + c.severity;
            div.innerHTML = `
              <div>
                <span class="badge ${c.severity}">${c.severity}</span>
                <strong>${c.title}</strong>
                <span style="color:var(--muted)"> · <code>${c.file_path}:${c.line}</code> (${c.category})</span>
              </div>
              <p style="margin:8px 0 0">${c.body}</p>
            `;
            list.appendChild(div);
          });
        }
        resultCard.classList.remove('hidden');
      } catch (err) {
        status.textContent = 'Error: ' + err.message;
        status.classList.remove('hidden');
      } finally {
        btn.disabled = false;
        btn.textContent = 'Run AI Review';
      }
    }
  </script>
</body>
</html>
"""
