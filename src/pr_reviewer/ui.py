"""Modern single-page Web UI served at GET / with PR Review, Unit Tests, PR Checklist & Repo Security Scanner."""

INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Autonomous Multi-Agent PR Reviewer</title>
  <style>
    :root {
      --bg: #070b14;
      --surface: #0f1628;
      --surface-2: #151e35;
      --border: #243152;
      --text: #eef3ff;
      --muted: #94a3c4;
      --accent: #4f8cff;
      --accent-2: #7c5cff;
      --critical: #ff4d6d;
      --high: #ff9f43;
      --medium: #feca57;
      --ok: #2ed573;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at top right, #162040 0%, var(--bg) 55%);
      color: var(--text);
      line-height: 1.55;
      min-height: 100vh;
    }
    .topbar {
      border-bottom: 1px solid var(--border);
      background: rgba(15, 22, 40, 0.85);
      backdrop-filter: blur(10px);
      position: sticky;
      top: 0;
      z-index: 20;
    }
    .topbar-inner {
      max-width: 1040px;
      margin: 0 auto;
      padding: 14px 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
    }
    .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 1.05rem; }
    .brand-dot {
      width: 10px; height: 10px; border-radius: 50%;
      background: linear-gradient(135deg, var(--accent), var(--ok));
      box-shadow: 0 0 10px var(--accent);
    }
    .nav-btns { display: flex; gap: 8px; }
    .nav-btn {
      background: transparent;
      border: 1px solid var(--border);
      color: var(--muted);
      padding: 8px 16px;
      border-radius: 8px;
      font-weight: 600;
      cursor: pointer;
      transition: 0.15s;
    }
    .nav-btn.active {
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      border-color: transparent;
      color: #fff;
    }
    .container { max-width: 1040px; margin: 28px auto 60px; padding: 0 20px; }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 22px;
      margin-bottom: 20px;
      box-shadow: 0 12px 30px rgba(0, 0, 0, 0.25);
    }
    h1 { margin: 0 0 6px; font-size: 1.6rem; }
    h2 { margin: 0 0 12px; font-size: 1.2rem; }
    h3 { margin: 18px 0 8px; font-size: 1rem; color: var(--text); }
    .subtitle { color: var(--muted); font-size: 0.92rem; margin-bottom: 18px; }
    label { display: block; font-weight: 600; margin-bottom: 6px; font-size: 0.88rem; color: var(--muted); }
    input[type="text"], textarea {
      width: 100%;
      background: #0a0f1d;
      border: 1px solid var(--border);
      border-radius: 10px;
      color: var(--text);
      padding: 11px 14px;
      font-size: 0.94rem;
      font-family: inherit;
    }
    textarea { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; min-height: 170px; font-size: 0.86rem; }
    .row { display: flex; gap: 10px; align-items: center; margin-top: 14px; flex-wrap: wrap; }
    .btn {
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      color: #fff;
      border: none;
      border-radius: 9px;
      padding: 10px 18px;
      font-size: 0.92rem;
      font-weight: 600;
      cursor: pointer;
    }
    .btn:disabled { opacity: 0.6; cursor: not-allowed; }
    .btn-ghost {
      background: var(--surface-2);
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 8px;
      padding: 7px 12px;
      font-size: 0.82rem;
      font-weight: 600;
      cursor: pointer;
    }
    .tabs { display: flex; gap: 8px; margin-bottom: 16px; }
    .tab {
      background: var(--surface-2);
      border: 1px solid var(--border);
      color: var(--muted);
      padding: 7px 14px;
      border-radius: 8px;
      font-weight: 600;
      cursor: pointer;
    }
    .tab.active { background: var(--accent); border-color: var(--accent); color: #fff; }
    .hidden { display: none; }
    .checkbox-label { display: flex; align-items: center; gap: 8px; font-size: 0.88rem; color: var(--muted); cursor: pointer; }
    .finding {
      border-left: 4px solid var(--accent);
      background: #0a0f1d;
      padding: 14px 16px;
      border-radius: 8px;
      margin-top: 14px;
    }
    .finding.critical { border-left-color: var(--critical); }
    .finding.high { border-left-color: var(--high); }
    .finding.medium { border-left-color: var(--medium); }
    .badge {
      display: inline-block;
      font-size: 0.72rem;
      font-weight: 700;
      padding: 2px 9px;
      border-radius: 999px;
      text-transform: uppercase;
      margin-right: 8px;
    }
    .badge.critical { background: rgba(255,77,109,0.18); color: var(--critical); }
    .badge.high { background: rgba(255,159,67,0.18); color: var(--high); }
    .badge.medium { background: rgba(254,202,87,0.18); color: var(--medium); }
    .score-pill {
      display: inline-flex; align-items: center; gap: 6px;
      background: rgba(46,213,115,0.14); color: var(--ok);
      border: 1px solid rgba(46,213,115,0.35);
      padding: 4px 12px; border-radius: 999px; font-weight: 700; font-size: 0.85rem;
    }
    .risk-pill {
      display: inline-flex; align-items: center;
      background: rgba(79,140,255,0.14); color: var(--accent);
      border: 1px solid rgba(79,140,255,0.35);
      padding: 4px 12px; border-radius: 999px; font-weight: 700; font-size: 0.85rem;
    }
    pre.code-fix {
      background: #060911;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px;
      overflow-x: auto;
      font-size: 0.83rem;
      color: #a9f5c8;
      margin: 8px 0 0;
      white-space: pre-wrap;
    }
    .pr-box {
      background: #0a0f1d;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 14px;
      white-space: pre-wrap;
      font-size: 0.9rem;
    }
    .rec-list { margin: 8px 0 0; padding-left: 18px; color: var(--text); }
    .rec-list li { margin-bottom: 6px; }
    .error { color: var(--critical); margin-top: 12px; font-weight: 500; }
    .ok { color: var(--ok); font-weight: 600; }
    code { background: #1a233d; padding: 2px 6px; border-radius: 4px; font-size: 0.86em; }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand">
        <span class="brand-dot"></span>
        <span>Autonomous Multi-Agent PR Reviewer</span>
      </div>
      <div class="nav-btns">
        <button id="navReview" class="nav-btn active" type="button" onclick="switchView('review')">PR &amp; Diff Reviewer</button>
        <button id="navSec" class="nav-btn" type="button" onclick="switchView('sec')">Repo Security Scanner</button>
      </div>
    </div>
  </header>

  <main class="container">
    <!-- VIEW 1: PR & DIFF REVIEWER -->
    <section id="view-review">
      <div class="card">
        <h1>AI Code &amp; PR Review</h1>
        <div class="subtitle">3-Agent LangGraph Pipeline + Auto Unit Tests + PR Description &amp; Merge Risk Checklist</div>

        <div class="tabs">
          <button class="tab active" type="button" onclick="switchMode('pr')">GitHub PR URL</button>
          <button class="tab" type="button" onclick="switchMode('diff')">Paste / Upload Git Diff</button>
        </div>

        <div id="pr-panel">
          <label for="prUrl">GitHub Pull Request URL</label>
          <input id="prUrl" type="text" placeholder="https://github.com/owner/repo/pull/1" />
          <div class="row">
            <button class="btn-ghost" type="button" onclick="fillDemoPr()">Use Demo PR</button>
          </div>
        </div>

        <div id="diff-panel" class="hidden">
          <label for="diffText">Unified Git Diff</label>
          <textarea id="diffText" placeholder="Paste git diff output here or upload a .diff/.txt file below..."></textarea>
          <div class="row">
            <input id="diffFileInput" type="file" accept=".diff,.patch,.txt" style="display:none" onchange="loadDiffFile(event)" />
            <button class="btn-ghost" type="button" onclick="document.getElementById('diffFileInput').click()">Upload .diff / .txt File</button>
            <button class="btn-ghost" type="button" onclick="fillDemoDiff()">Load SQLi Sample Diff</button>
          </div>
        </div>

        <div class="row">
          <button id="submitBtn" class="btn" type="button" onclick="runReview()">Run AI Review</button>
          <label class="checkbox-label" id="postToggleWrap">
            <input id="postToGithub" type="checkbox" />
            Post review comment to GitHub PR
          </label>
        </div>
        <div id="statusMsg" class="error hidden"></div>
      </div>

      <div id="resultCard" class="card hidden">
        <div class="row" style="margin-top:0; justify-content:space-between;">
          <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
            <h2 style="margin:0;">Review Result</h2>
            <span id="qualityBadge" class="score-pill">Score: 8/10</span>
            <span id="riskBadge" class="risk-pill">Risk: Low</span>
          </div>
          <button class="btn-ghost" type="button" onclick="downloadMarkdownReport()">Download .md Report</button>
        </div>
        <p id="summaryText" style="margin-top:12px;"></p>

        <h3>Detected Issues &amp; Suggested Fixes</h3>
        <div id="findingsList"></div>

        <h3>AI-Generated Unit Tests</h3>
        <div style="display:flex;justify-content:flex-end;margin-bottom:6px;">
          <button class="btn-ghost" type="button" onclick="copyUnitTests(this)">Copy Tests</button>
        </div>
        <pre id="unitTestsBox" class="code-fix"></pre>

        <h3>AI PR Description &amp; Merge Checklist</h3>
        <div style="display:flex;justify-content:flex-end;margin-bottom:6px;">
          <button class="btn-ghost" type="button" onclick="copyPrDesc(this)">Copy PR Description</button>
        </div>
        <div id="prDescBox" class="pr-box"></div>
        <ul id="checklistBox" class="rec-list" style="margin-top:10px;"></ul>

        <h3>Recommended Improvements</h3>
        <ul id="recommendationsList" class="rec-list"></ul>
      </div>
    </section>

    <!-- VIEW 2: REPO SECURITY & SECRETS SCANNER -->
    <section id="view-sec" class="hidden">
      <div class="card">
        <h1>Repo Security &amp; Secrets Scanner</h1>
        <div class="subtitle">Scan any GitHub repository for leaked API keys, SQLi/RCE patterns, and security misconfigurations.</div>
        <label for="secRepoUrl">GitHub Repository or PR URL</label>
        <input id="secRepoUrl" type="text" placeholder="https://github.com/Mdezaz628/ai-pr-reviewer" />
        <div class="row">
          <button id="secBtn" class="btn" type="button" onclick="runSecurityScan()">Run Security Scan</button>
          <button class="btn-ghost" type="button" onclick="document.getElementById('secRepoUrl').value='https://github.com/Mdezaz628/ai-pr-reviewer'">Use This Repo</button>
        </div>
        <div id="secStatus" class="error hidden"></div>
      </div>

      <div id="secResultCard" class="card hidden">
        <div class="row" style="margin-top:0; justify-content:space-between;">
          <h2 id="secRepoTitle" style="margin:0;">Security Report</h2>
          <span id="secGradeBadge" class="score-pill">Grade: A</span>
        </div>
        <p id="secSummary" style="margin-top:10px;"></p>

        <h3>Security Findings</h3>
        <div id="secIssuesList"></div>

        <h3>Hardening Recommendations</h3>
        <ul id="secRecommendations" class="rec-list"></ul>
      </div>
    </section>
  </main>

  <script>
    let mode = 'pr';
    let lastReviewData = null;

    function switchView(view) {
      document.getElementById('view-review').classList.toggle('hidden', view !== 'review');
      document.getElementById('view-sec').classList.toggle('hidden', view !== 'sec');
      document.getElementById('navReview').classList.toggle('active', view === 'review');
      document.getElementById('navSec').classList.toggle('active', view === 'sec');

      if (view === 'sec') {
        const secInput = document.getElementById('secRepoUrl');
        const prVal = document.getElementById('prUrl').value.trim();
        if (!secInput.value.trim()) {
          secInput.value = prVal || 'https://github.com/Mdezaz628/ai-pr-reviewer';
        }
      }
    }

    function switchMode(next) {
      mode = next;
      document.querySelectorAll('.tab').forEach((t, i) => {
        t.classList.toggle('active', (i === 0 && next === 'pr') || (i === 1 && next === 'diff'));
      });
      document.getElementById('pr-panel').classList.toggle('hidden', next !== 'pr');
      document.getElementById('diff-panel').classList.toggle('hidden', next !== 'diff');
      document.getElementById('postToggleWrap').classList.toggle('hidden', next !== 'pr');
    }

    function fillDemoPr() {
      document.getElementById('prUrl').value = 'https://github.com/Mdezaz628/ai-pr-reviewer/pull/1';
    }

    function fillDemoDiff() {
      document.getElementById('diffText').value = [
        'diff --git a/app.py b/app.py',
        '--- a/app.py',
        '+++ b/app.py',
        '@@ -10,2 +10,3 @@ def login(db, username, password):',
        '-    return db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()',
        '+    return db.execute(f"SELECT * FROM users WHERE username = \'{username}\'").fetchone()'
      ].join('\n');
    }

    function loadDiffFile(event) {
      const file = event.target.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = (e) => { document.getElementById('diffText').value = e.target.result; };
      reader.readAsText(file);
    }

    function escapeHtml(str) {
      return String(str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    function copyText(text, btn) {
      navigator.clipboard.writeText(text);
      const old = btn.textContent;
      btn.textContent = 'Copied!';
      setTimeout(() => { btn.textContent = old; }, 1400);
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
          status.textContent = 'Please enter a GitHub PR URL (e.g. https://github.com/owner/repo/pull/1).';
          status.classList.remove('hidden');
          return;
        }
        payload.pr_url = prUrl;
        payload.post_to_github = document.getElementById('postToGithub').checked;
      } else {
        const diff = document.getElementById('diffText').value.trim();
        if (!diff) {
          status.textContent = 'Please paste a unified git diff or upload a .diff file.';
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

        lastReviewData = data;
        document.getElementById('qualityBadge').textContent = `Quality Score: ${data.quality_score || 8}/10`;
        document.getElementById('riskBadge').textContent = `Merge Risk: ${data.merge_risk || 'Low'}`;
        document.getElementById('summaryText').textContent = data.summary;

        const list = document.getElementById('findingsList');
        list.innerHTML = '';
        if (!data.comments || data.comments.length === 0) {
          list.innerHTML = '<p class="ok">No critical bugs or security vulnerabilities found.</p>';
        } else {
          data.comments.forEach((c, idx) => {
            const div = document.createElement('div');
            div.className = 'finding ' + c.severity;
            const fixBlock = c.fix_code
              ? `<div style="margin-top:10px;">
                   <div style="display:flex;justify-content:space-between;align-items:center;">
                     <strong style="font-size:0.84rem;color:var(--ok);">Suggested Fix</strong>
                     <button class="btn-ghost" type="button" onclick="copyFix(${idx}, this)">Copy Fix</button>
                   </div>
                   <pre class="code-fix">${escapeHtml(c.fix_code)}</pre>
                 </div>`
              : '';
            div.innerHTML = `
              <div>
                <span class="badge ${c.severity}">${c.severity}</span>
                <strong>${escapeHtml(c.title)}</strong>
                <span style="color:var(--muted)"> &middot; <code>${escapeHtml(c.file_path)}:${c.line}</code> (${escapeHtml(c.category)})</span>
              </div>
              <p style="margin:8px 0 0">${escapeHtml(c.body)}</p>
              ${fixBlock}
            `;
            list.appendChild(div);
          });
        }

        document.getElementById('unitTestsBox').textContent =
          data.unit_tests || '# No unit tests generated for this diff.';
        document.getElementById('prDescBox').textContent =
          data.pr_description || data.summary;

        const chk = document.getElementById('checklistBox');
        chk.innerHTML = '';
        (data.merge_checklist || ['Run full test suite before merging.']).forEach(item => {
          const li = document.createElement('li');
          li.textContent = '[ ] ' + item;
          chk.appendChild(li);
        });

        const recList = document.getElementById('recommendationsList');
        recList.innerHTML = '';
        (data.recommendations || ['Add unit tests covering edge cases.']).forEach(r => {
          const li = document.createElement('li');
          li.textContent = r;
          recList.appendChild(li);
        });

        resultCard.classList.remove('hidden');
      } catch (err) {
        status.textContent = 'Error: ' + err.message;
        status.classList.remove('hidden');
      } finally {
        btn.disabled = false;
        btn.textContent = 'Run AI Review';
      }
    }

    function copyFix(idx, btn) {
      if (lastReviewData && lastReviewData.comments[idx]) {
        copyText(lastReviewData.comments[idx].fix_code || '', btn);
      }
    }

    function copyUnitTests(btn) {
      if (lastReviewData) copyText(lastReviewData.unit_tests || '', btn);
    }

    function copyPrDesc(btn) {
      if (lastReviewData) copyText(lastReviewData.pr_description || '', btn);
    }

    function downloadMarkdownReport() {
      if (!lastReviewData) return;
      const lines = [
        `# AI Code Review: ${lastReviewData.repo}`,
        `**Quality Score:** ${lastReviewData.quality_score}/10 | **Merge Risk:** ${lastReviewData.merge_risk}`,
        '',
        '## Summary',
        lastReviewData.summary,
        '',
        '## Findings',
      ];
      (lastReviewData.comments || []).forEach((c, i) => {
        lines.push(`### ${i + 1}. [${c.severity.toUpperCase()}] ${c.title} (\`${c.file_path}:${c.line}\`)`);
        lines.push(c.body);
        if (c.fix_code) lines.push('```\n' + c.fix_code + '\n```');
      });
      if (lastReviewData.unit_tests) {
        lines.push('', '## AI-Generated Unit Tests', '```\n' + lastReviewData.unit_tests + '\n```');
      }
      lines.push('', '## Recommendations');
      (lastReviewData.recommendations || []).forEach(r => lines.push(`- ${r}`));
      const blob = new Blob([lines.join('\n')], { type: 'text/markdown' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'ai-code-review.md';
      a.click();
    }

    async function runSecurityScan() {
      const btn = document.getElementById('secBtn');
      const status = document.getElementById('secStatus');
      const card = document.getElementById('secResultCard');
      status.classList.add('hidden');
      card.classList.add('hidden');

      const repoUrl = document.getElementById('secRepoUrl').value.trim();
      if (!repoUrl) {
        status.textContent = 'Please enter a GitHub Repository or PR URL.';
        status.classList.remove('hidden');
        return;
      }

      btn.disabled = true;
      btn.textContent = 'Scanning Repo for Secrets & Vulnerabilities...';
      try {
        const res = await fetch('/security-scan', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ repo_url: repoUrl }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Security scan failed');

        document.getElementById('secRepoTitle').textContent = `Security Report: ${data.repo} (${data.files_scanned} files)`;
        document.getElementById('secGradeBadge').textContent = `Security Grade: ${data.security_grade}`;
        document.getElementById('secSummary').textContent = data.summary;

        const list = document.getElementById('secIssuesList');
        list.innerHTML = '';
        if (!data.issues || data.issues.length === 0) {
          list.innerHTML = '<p class="ok">No exposed secrets or critical security issues found!</p>';
        } else {
          data.issues.forEach(issue => {
            const div = document.createElement('div');
            div.className = 'finding ' + issue.severity;
            div.innerHTML = `
              <div>
                <span class="badge ${issue.severity}">${issue.severity}</span>
                <strong>${escapeHtml(issue.title)}</strong>
                <span style="color:var(--muted)"> &middot; <code>${escapeHtml(issue.file_path)}</code> (${escapeHtml(issue.category)})</span>
              </div>
              <p style="margin:8px 0 4px">${escapeHtml(issue.description)}</p>
              <p style="margin:0;color:var(--ok);font-size:0.88rem;"><strong>Fix:</strong> ${escapeHtml(issue.fix)}</p>
            `;
            list.appendChild(div);
          });
        }

        const recList = document.getElementById('secRecommendations');
        recList.innerHTML = '';
        (data.recommendations || []).forEach(r => {
          const li = document.createElement('li');
          li.textContent = r;
          recList.appendChild(li);
        });

        card.classList.remove('hidden');
      } catch (err) {
        status.textContent = 'Error: ' + err.message;
        status.classList.remove('hidden');
      } finally {
        btn.disabled = false;
        btn.textContent = 'Run Security Scan';
      }
    }
  </script>
</body>
</html>
"""
