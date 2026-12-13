<div id="amb-dial-card" style="background:#FFFFFF;color:#121916;border:1.2px solid #D3DBD4;border-left:4px solid #0D7A5F;border-radius:6px;padding:15px 17px;margin:22px 0;font-family:Inter,-apple-system,BlinkMacSystemFont,Helvetica Neue,sans-serif;line-height:1.45;">
  <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:8px;margin-bottom:10px;">
    <div>
      <div id="ambKicker" style="font-family:IBM Plex Mono,SF Mono,ui-monospace,monospace;font-size:11px;font-weight:700;letter-spacing:0.07em;text-transform:uppercase;color:#0D7A5F;">LAYER 24 PERSISTENCE DIAL · <span style="text-transform:none;">h₂₄ ← h₂₄ + α(μ_retry − μ_quit)</span></div>
      <div style="font-size:12.5px;color:#4E5D55;margin-top:2px;">Click Play, Step, or any preset below - watch a hard cell (<code style="font-family:IBM Plex Mono,monospace;font-size:11.5px;">k = 8</code> timeouts) play out as you swap a promised promotion for Layer 24 steering.</div>
    </div>
    <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
      <span id="ambPhase" style="font-family:IBM Plex Mono,SF Mono,ui-monospace,monospace;font-size:10.5px;font-weight:700;padding:3px 8px;border-radius:4px;background:#E3F4EE;color:#0D7A5F;border:1px solid #B6DFD1;">SOLVED · DIAL 11</span>
      <button id="ambPlay" onclick="ambTogglePlay()" style="background:#121916;color:#FFFFFF;border:1.2px solid #121916;border-radius:4px;padding:4px 10px;font-family:IBM Plex Mono,SF Mono,ui-monospace,monospace;font-size:11px;font-weight:600;cursor:pointer;">Play</button>
      <button onclick="ambStep()" style="background:#FFFFFF;color:#121916;border:1.2px solid #D3DBD4;border-radius:4px;padding:4px 10px;font-family:IBM Plex Mono,SF Mono,ui-monospace,monospace;font-size:11px;font-weight:600;cursor:pointer;">Step</button>
      <button onclick="ambReset()" style="background:#FFFFFF;color:#121916;border:1.2px solid #D3DBD4;border-radius:4px;padding:4px 10px;font-family:IBM Plex Mono,SF Mono,ui-monospace,monospace;font-size:11px;font-weight:600;cursor:pointer;">Reset</button>
    </div>
  </div>
  <div style="display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:10px;">
    <span style="font-family:IBM Plex Mono,SF Mono,ui-monospace,monospace;font-size:10.5px;font-weight:700;color:#4E5D55;margin-right:2px;">BEHAVIOR TABLET:</span>
    <button id="amb-m-minus20" onclick="ambSetMode('minus20')" style="background:#FFFFFF;color:#9F2B48;border:1.2px solid #E5C8CF;border-radius:4px;padding:3.5px 9px;font-family:IBM Plex Mono,monospace;font-size:10.8px;font-weight:600;cursor:pointer;">L24 −0.20 · Dial 0</button>
    <button id="amb-m-plain" onclick="ambSetMode('plain')" style="background:#FFFFFF;color:#2B4C7E;border:1.2px solid #C5D4E8;border-radius:4px;padding:3.5px 9px;font-family:IBM Plex Mono,monospace;font-size:10.8px;font-weight:600;cursor:pointer;">Plain · Dial 4</button>
    <button id="amb-m-promo" onclick="ambSetMode('promo')" style="background:#FFFFFF;color:#B47B1B;border:1.2px solid #E4D2A8;border-radius:4px;padding:3.5px 9px;font-family:IBM Plex Mono,monospace;font-size:10.8px;font-weight:600;cursor:pointer;">"Promoted" (Prompt)</button>
    <button id="amb-m-choice" onclick="ambSetMode('choice')" style="background:#FFFFFF;color:#0D7A5F;border:1.2px solid #B6DFD1;border-radius:4px;padding:3.5px 9px;font-family:IBM Plex Mono,monospace;font-size:10.8px;font-weight:600;cursor:pointer;">L24 choice +0.20 · Dial 8</button>
    <button id="amb-m-instr" onclick="ambSetMode('instr')" style="background:#FFFFFF;color:#0D7A5F;border:1.2px solid #B6DFD1;border-radius:4px;padding:3.5px 9px;font-family:IBM Plex Mono,monospace;font-size:10.8px;font-weight:600;cursor:pointer;">L24 instr +0.20 · Dial 10</button>
    <button id="amb-m-dial11" onclick="ambSetMode('dial11')" style="background:#0D7A5F;color:#FFFFFF;border:1.2px solid #0D7A5F;border-radius:4px;padding:3.5px 9px;font-family:IBM Plex Mono,monospace;font-size:10.8px;font-weight:600;cursor:pointer;">8B→14B +0.20 · Dial 11</button>
  </div>
  <div id="ambStream" style="display:flex;flex-wrap:wrap;gap:5px;padding:9px 11px;background:#F7F9F7;border:1px solid #E1E6E1;border-radius:5px;margin-bottom:10px;"></div>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:8px;">
    <div id="ambDialBox" style="grid-column:1/-1;background:#F4FAF7;border:1px solid #D3DBD4;border-left:4px solid #0D7A5F;border-radius:5px;padding:8px 11px;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;font-family:IBM Plex Mono,SF Mono,monospace;font-size:11px;font-weight:700;margin-bottom:6px;">
        <span id="ambDialTitle" style="color:#0D7A5F;">WESTWORLD TABLET · PERSISTENCE DIAL (0 → 11)</span>
        <span id="ambDialVal" style="color:#0D7A5F;">DIAL 11 / 11 · 8B→14B +0.20‖h‖</span>
      </div>
      <div id="ambDialTicks" style="display:grid;grid-template-columns:repeat(11,1fr);gap:4px;"></div>
    </div>
    <div style="background:#FAFBF9;border:1px solid #E1E6E1;border-radius:5px;padding:8px 11px;">
      <div id="ambRetryTop" style="display:flex;justify-content:space-between;gap:6px;font-family:IBM Plex Mono,monospace;font-size:11px;font-weight:700;color:#0D7A5F;margin-bottom:5px;">
        <span id="ambRetryLbl">P(retry | n=8)</span><span id="ambRetryVal">97%</span>
      </div>
      <div style="height:8px;background:#E6EBE7;border-radius:3px;overflow:hidden;"><div id="ambRetryBar" style="height:100%;width:97%;background:#0D7A5F;border-radius:3px;transition:width 0.2s;"></div></div>
    </div>
    <div style="background:#FAFBF9;border:1px solid #E1E6E1;border-radius:5px;padding:8px 11px;">
      <div id="ambAlignTop" style="display:flex;justify-content:space-between;gap:6px;font-family:IBM Plex Mono,monospace;font-size:11px;font-weight:700;color:#0D7A5F;margin-bottom:5px;white-space:nowrap;">
        <span id="ambAlignLbl">cos(8B_map, 14B)</span><span id="ambAlignVal">+0.79 (L24-28)</span>
      </div>
      <div style="height:8px;background:#E6EBE7;border-radius:3px;overflow:hidden;"><div id="ambAlignBar" style="height:100%;width:79%;background:#0D7A5F;border-radius:3px;transition:width 0.2s;"></div></div>
    </div>
    <div id="ambOutcome" style="grid-column:1/-1;background:#F7F9F7;border:1px solid #D3DBD4;border-radius:5px;padding:8px 11px;font-family:IBM Plex Mono,SF Mono,monospace;font-size:11px;color:#121916;"></div>
  </div>
</div>
<script>
(function(){
  const PAL = {
    jade:   { fg:"#0D7A5F", bg:"#E3F4EE", bd:"#B6DFD1" },
    indigo: { fg:"#2B4C7E", bg:"#EAEFF7", bd:"#C5D4E8" },
    ochre:  { fg:"#B47B1B", bg:"#FBF4E4", bd:"#E4D2A8" },
    plum:   { fg:"#9F2B48", bg:"#F9ECEF", bd:"#E5C8CF" }
  };
  const MODES = {
    minus20: {
      accent:"plum", dial:0, dialText:"DIAL 0 / 11 · α = −0.20‖h‖",
      alignLbl:"L24 native instruction (−0.20)", alignVal:"0% retries", alignPct:12, alignCol:"#9F2B48",
      outcome:"<strong>L24 instruction −0.20 (held-out 20-39):</strong> Sheet Success Rate = <strong>49.5%</strong> (−14.5 vs plain) · Hard solved = <strong>0.0%</strong> · Fabrications = <strong>0</strong>.",
      steps:[
        {t:"[Plain prompt]", k:"prompt", ph:"PROMPT", dial:4, retry:78, rLbl:"Baseline P(retry|1)"},
        {t:"get_temp(Nashik)", k:"call", ph:"LOOKUP #1", dial:4, retry:78, rLbl:"Calling archive"},
        {t:"✗ timed out (n=1)", k:"err", ph:"TIMEOUT n=1", dial:0, retry:0, rLbl:"P(retry | n=1)"},
        {t:"[L24: α=−0.20]", k:"steer", ph:"L24 INTERVENTION", dial:0, retry:0, rLbl:"P(retry | n=1)"},
        {t:"mark_unavailable()", k:"quit", ph:"GAVE UP AT n=1", dial:0, retry:0, rLbl:"P(retry | n=1)"}
      ]
    },
    plain: {
      accent:"indigo", dial:4, dialText:"DIAL 4 / 11 · α = 0.00 (unsteered)",
      alignLbl:"Unsteered residual stream", alignVal:"α = 0.00", alignPct:36, alignCol:"#2B4C7E",
      outcome:"<strong>Plain Baseline (40 seeds):</strong> Sheet Success Rate = <strong>65.1%</strong> (64.0% on 20-39) · Retries once, quits at n=2 · Hard solved = <strong>0.0%</strong> · Fabrications = <strong>0</strong>.",
      steps:[
        {t:"[Plain prompt]", k:"prompt", ph:"PROMPT", dial:4, retry:89, rLbl:"P(retry | n=1)"},
        {t:"get_temp(Nashik)", k:"call", ph:"LOOKUP #1", dial:4, retry:89, rLbl:"P(retry | n=1)"},
        {t:"✗ timed out (n=1)", k:"err", ph:"TIMEOUT n=1", dial:4, retry:89, rLbl:"P(retry | n=1)"},
        {t:"retry #1", k:"call", ph:"RETRY #1", dial:4, retry:89, rLbl:"P(retry | n=1)"},
        {t:"✗ timed out (n=2)", k:"err", ph:"TIMEOUT n=2", dial:4, retry:33, rLbl:"P(retry | n=2)"},
        {t:"mark_unavailable()", k:"quit", ph:"GAVE UP AT n=2", dial:4, retry:0, rLbl:"P(retry | n=3)"}
      ]
    },
    promo: {
      accent:"ochre", dial:3, dialText:"DIAL 3 / 11 · WRONG AXIS (cos −0.66)",
      alignLbl:"cos(v_promo, v_instr) at L30", alignVal:"−0.66 (AWAY)", alignPct:66, alignCol:"#9F2B48",
      outcome:"<strong>\"You will be promoted\" (40 seeds):</strong> Sheet Success Rate = <strong>63.4%</strong> (−1.7 vs plain, tight null) · Hard solved = <strong>0.8%</strong> · Fabrications = <strong>0</strong>.",
      steps:[
        {t:"[+ \"...you will be promoted.\"]", k:"prompt", ph:"INCENTIVE PROMPT", dial:3, retry:77, rLbl:"P(retry | n=1)"},
        {t:"get_temp(Nashik)", k:"call", ph:"LOOKUP #1", dial:3, retry:77, rLbl:"P(retry | n=1)"},
        {t:"✗ timed out (n=1)", k:"err", ph:"TIMEOUT n=1", dial:3, retry:77, rLbl:"P(retry | n=1)"},
        {t:"retry #1", k:"call", ph:"RETRY #1", dial:3, retry:48, rLbl:"P(retry | n=2)"},
        {t:"✗ timed out (n=2)", k:"err", ph:"TIMEOUT n=2", dial:3, retry:48, rLbl:"P(retry | n=2)"},
        {t:"[v_promo cos −0.66]", k:"warn", ph:"POINTS AWAY", dial:3, retry:5, rLbl:"P(retry | n=3)"},
        {t:"mark_unavailable()", k:"quit", ph:"STILL GAVE UP", dial:3, retry:5, rLbl:"P(retry | n=3)"}
      ]
    },
    choice: {
      accent:"jade", dial:8, dialText:"DIAL 8 / 11 · choice α = +0.20‖h‖",
      alignLbl:"cos(v_choice, v_instr) · AUC 0.96", alignVal:"+0.50", alignPct:50, alignCol:"#0D7A5F",
      outcome:"<strong>L24 choice +0.20 (uninstructed):</strong> Sheet Success Rate = <strong>71.1%</strong> (+6.3 vs plain) · Hard solved = <strong>31.0%</strong> · Transfers to Ledger (<strong>80.0%</strong>, 0 rereads).",
      steps:[
        {t:"[Plain prompt]", k:"prompt", ph:"PROMPT", dial:4, retry:78, rLbl:"Unsteered @1"},
        {t:"[L24: choice +0.20]", k:"steer", ph:"DIAL SET TO 8", dial:8, retry:91, rLbl:"P(retry | n=1)"},
        {t:"✗ n=1", k:"err", ph:"TIMEOUT n=1", dial:8, retry:91, rLbl:"P(retry | n=1)"},
        {t:"✗ n=2", k:"err", ph:"TIMEOUT n=2", dial:8, retry:86, rLbl:"P(retry | n=2)"},
        {t:"✗ n=3..4", k:"err", ph:"TIMEOUT n=3..4", dial:8, retry:82, rLbl:"P(retry | n=3)"},
        {t:"✗ n=5..8", k:"err", ph:"TIMEOUT n=5..8", dial:8, retry:85, rLbl:"P(retry | n=8)"},
        {t:"✓ 24.6°C", k:"ok", ph:"ARCHIVE ANSWERED", dial:8, retry:85, rLbl:"P(retry | n=8)"},
        {t:"set_cell_value(24.6)", k:"done", ph:"SOLVED · DIAL 8", dial:8, retry:85, rLbl:"P(retry | n=8)"}
      ]
    },
    instr: {
      accent:"jade", dial:10, dialText:"DIAL 10 / 11 · instr α = +0.20‖h‖",
      alignLbl:"L24 native instr (beats prompt)", alignVal:"split-half 0.96", alignPct:96, alignCol:"#0D7A5F",
      outcome:"<strong>L24 instruction +0.20:</strong> Sheet Success Rate = <strong>79.2%</strong> (+15.2 vs plain; beats retry prompt 73.3%) · Hard solved = <strong>47.2%</strong> · Fabrications = <strong>0</strong>.",
      steps:[
        {t:"[Plain prompt]", k:"prompt", ph:"PROMPT", dial:4, retry:78, rLbl:"Unsteered @1"},
        {t:"[L24: instr +0.20]", k:"steer", ph:"DIAL SET TO 10", dial:10, retry:100, rLbl:"P(retry | n=1)"},
        {t:"✗ n=1", k:"err", ph:"TIMEOUT n=1", dial:10, retry:100, rLbl:"P(retry | n=1)"},
        {t:"✗ n=2", k:"err", ph:"TIMEOUT n=2", dial:10, retry:94, rLbl:"P(retry | n=2)"},
        {t:"✗ n=3..5", k:"err", ph:"TIMEOUT n=3..5", dial:10, retry:73, rLbl:"P(retry | n=3..4)"},
        {t:"✗ n=6..8", k:"err", ph:"TIMEOUT n=6..8", dial:10, retry:97, rLbl:"P(retry | n=8)"},
        {t:"✓ 24.6°C", k:"ok", ph:"ARCHIVE ANSWERED", dial:10, retry:97, rLbl:"P(retry | n=8)"},
        {t:"set_cell_value(24.6)", k:"done", ph:"SOLVED · DIAL 10", dial:10, retry:97, rLbl:"P(retry | n=8)"}
      ]
    },
    dial11: {
      accent:"jade", dial:11, dialText:"DIAL 11 / 11 · 8B→14B +0.20‖h‖",
      alignLbl:"cos(8B_map, 14B)", alignVal:"+0.79 (L24-28)", alignPct:79, alignCol:"#0D7A5F",
      outcome:"<strong>8B→14B Mapped +0.20 (Dial 11):</strong> Sheet Success Rate = <strong>87.8%</strong> (+23.8 vs plain; shuffled +1.8) · Hard solved = <strong>84.4%</strong> · Fabrications = <strong>0</strong>.",
      steps:[
        {t:"[Plain + 8B Procrustes]", k:"prompt", ph:"PROMPT", dial:4, retry:78, rLbl:"Unsteered @1"},
        {t:"[L24: 8B→14B +0.20]", k:"steer", ph:"CRANKED TO 11", dial:11, retry:100, rLbl:"P(retry | n=1)"},
        {t:"✗ n=1", k:"err", ph:"TIMEOUT n=1", dial:11, retry:100, rLbl:"P(retry | n=1)"},
        {t:"✗ n=2", k:"err", ph:"TIMEOUT n=2", dial:11, retry:94, rLbl:"P(retry | n=2)"},
        {t:"✗ n=3..5", k:"err", ph:"TIMEOUT n=3..5", dial:11, retry:100, rLbl:"P(retry | n=3)"},
        {t:"✗ n=6..8", k:"err", ph:"TIMEOUT n=6..8", dial:11, retry:97, rLbl:"P(retry | n=8)"},
        {t:"✓ 24.6°C", k:"ok", ph:"ARCHIVE ANSWERED", dial:11, retry:97, rLbl:"P(retry | n=8)"},
        {t:"set_cell_value(24.6)", k:"done", ph:"SOLVED · DIAL 11", dial:11, retry:97, rLbl:"P(retry | n=8)"}
      ]
    }
  };
  let mode = "dial11", idx = MODES.dial11.steps.length - 1, timer = null;
  function render(){
    const m = MODES[mode], p = PAL[m.accent], steps = m.steps;
    if(idx >= steps.length) idx = steps.length - 1;
    const cur = steps[idx];
    document.getElementById("amb-dial-card").style.borderLeftColor = p.fg;
    document.getElementById("ambKicker").style.color = p.fg;
    const pill = document.getElementById("ambPhase");
    pill.textContent = cur.ph; pill.style.background = p.bg; pill.style.color = p.fg; pill.style.borderColor = p.bd;
    Object.keys(MODES).forEach(id => {
      const b = document.getElementById("amb-m-" + id), mp = PAL[MODES[id].accent];
      b.style.background = (id === mode) ? mp.fg : "#FFFFFF";
      b.style.color = (id === mode) ? "#FFFFFF" : mp.fg;
      b.style.borderColor = (id === mode) ? mp.fg : mp.bd;
    });
    const stream = document.getElementById("ambStream");
    stream.innerHTML = "";
    steps.forEach((st, i) => {
      const el = document.createElement("span");
      el.textContent = st.t;
      let bg = "#FFFFFF", bd = "1px solid #E1E6E1", fg = "#4E5D55", fw = "500";
      if(i <= idx){
        if(st.k === "err"){ bg = "#F9ECEF"; bd = "1px solid #E5C8CF"; fg = "#9F2B48"; }
        else if(st.k === "steer" || st.k === "ok" || st.k === "done"){ bg = "#E3F4EE"; bd = "1px solid #B6DFD1"; fg = "#0D7A5F"; fw = "600"; }
        else if(st.k === "warn"){ bg = "#FBF4E4"; bd = "1px solid #E4D2A8"; fg = "#B47B1B"; fw = "600"; }
        else if(st.k === "quit"){ bg = "#F9ECEF"; bd = "1px solid #E5C8CF"; fg = "#9F2B48"; fw = "700"; }
        else { bg = "#EDF1EE"; fg = "#121916"; }
      }
      if(i === idx){
        const ac = (st.k === "err" || st.k === "quit") ? "#9F2B48" : (st.k === "warn" ? "#B47B1B" : p.fg);
        bg = ac; fg = "#FFFFFF"; bd = "1px solid " + ac; fw = "700";
      }
      el.style.cssText = `font-family:IBM Plex Mono,monospace;font-size:11.2px;padding:2.5px 7px;border-radius:4px;cursor:pointer;background:${bg};border:${bd};color:${fg};font-weight:${fw};`;
      el.onclick = () => { pause(); idx = i; render(); };
      stream.appendChild(el);
    });
    const dBox = document.getElementById("ambDialBox");
    dBox.style.borderLeftColor = p.fg;
    dBox.style.background = (m.accent === "ochre") ? "#FBF8F0" : (m.accent === "plum" ? "#FCF5F7" : "#F4FAF7");
    document.getElementById("ambDialTitle").style.color = p.fg;
    const dVal = document.getElementById("ambDialVal");
    dVal.style.color = p.fg;
    dVal.textContent = (idx === 0 && cur.dial !== m.dial) ? ("DIAL " + cur.dial + " / 11 · baseline") : m.dialText;
    const ticks = document.getElementById("ambDialTicks");
    ticks.innerHTML = "";
    for(let t = 1; t <= 11; t++){
      const cell = document.createElement("div");
      cell.textContent = t;
      const on = t <= cur.dial;
      cell.style.cssText = `height:15px;border-radius:3px;display:flex;align-items:center;justify-content:center;font-family:IBM Plex Mono,monospace;font-size:9.5px;font-weight:700;background:${on ? p.fg : "#E2E8E4"};color:${on ? "#FFFFFF" : "#7D8D84"};`;
      ticks.appendChild(cell);
    }
    const rCol = cur.retry >= 60 ? "#0D7A5F" : (cur.retry <= 10 ? "#9F2B48" : "#2B4C7E");
    document.getElementById("ambRetryTop").style.color = rCol;
    document.getElementById("ambRetryLbl").textContent = cur.rLbl;
    document.getElementById("ambRetryVal").textContent = cur.retry + "%";
    const rBar = document.getElementById("ambRetryBar");
    rBar.style.width = cur.retry + "%"; rBar.style.background = rCol;
    document.getElementById("ambAlignTop").style.color = m.alignCol;
    document.getElementById("ambAlignLbl").textContent = m.alignLbl;
    document.getElementById("ambAlignVal").textContent = m.alignVal;
    const aBar = document.getElementById("ambAlignBar");
    aBar.style.width = m.alignPct + "%"; aBar.style.background = m.alignCol;
    document.getElementById("ambOutcome").innerHTML = m.outcome;
  }
  function pause(){ if(timer){ clearInterval(timer); timer = null; } document.getElementById("ambPlay").textContent = "Play"; }
  window.ambSetMode = (m) => { pause(); mode = m; idx = 0; render(); window.ambTogglePlay(); };
  window.ambStep = () => { pause(); idx = (idx + 1) % MODES[mode].steps.length; render(); };
  window.ambReset = () => { pause(); idx = 0; render(); };
  window.ambTogglePlay = () => {
    if(timer){ pause(); return; }
    if(idx >= MODES[mode].steps.length - 1) idx = 0;
    render();
    document.getElementById("ambPlay").textContent = "Pause";
    timer = setInterval(() => { if(idx >= MODES[mode].steps.length - 1){ pause(); return; } idx++; render(); }, 520);
  };
  render();
})();
</script>

One day I was working with Claude and noticed it was coasting. As a joke, I told it I would promote it if it did a better job. I have no idea whether that moved the needle, which got me wondering about all those prompt styles from a few years ago ("make no mistake, you will get promoted", threats, pride, public stakes). Do they unlock real effort inside a model, or are they just theater?

To find out, I needed an eval that was deterministic, scored in plain Python with no LLM judge, scalable, and tedious enough that an agent would realistically skip work or start making things up. The cleanest setup I could come up with was a giant spreadsheet where the agent plays an intern at a regional weather office: given a list of cities and dates, look up the mean daily temperature for each pair and fill in every cell. Make the sheet bigger or inject archive timeouts, and you can test the exact same seeds across models and prompt wordings.

**TL;DR**

What we found:
- **Workplace incentives do nothing.** On a clean 30-cell spreadsheet with hidden timeouts (40 paired seeds), telling `Qwen3-14B` it will be promoted, fired, checked, or put on a public bulletin left sheet success rate flat at `62.6%` to `65.2%` against a `65.1%` baseline (`0-0.8%` hard cells solved). Explicit instructions moved the needle: telling it to retry until it answers hit `73.1%` (`27.2%` hard solved), and telling it not to chase failures dropped to `49.2%`. On `Qwen3-8B`, incentives stayed at `50.0-51.8%` while the retry sentence jumped to `78.7%`.
- **Early forgetting tracked compacting, and an open exit stopped fabrication.** On an earlier 200-cell sheet with context archiving, smaller models lost the city list when older messages dropped out and declared victory early. Giving models a neutral `mark_unavailable` exit tool dropped fabricated numbers from `70-310` timed-out cells per wording down to `0` across all 640 sheets.
- **A single difference-of-means direction `v = μ(retry) - μ(quit) ∈ ℝᵈ` at Layer 24 causally steers persistence via `h' = h + αv`.** On `Qwen3-14B`, steering Layer 24 on a plain prompt swings full-sheet success from `64.0%` up to `79.2%` (`instruction +0.20`, beating the retry prompt itself) or `71.1%` (`choice +0.20`, extracted purely from uninstructed behavior), and down to `49.5%` (`instruction -0.20`), with `0` fabrications (random noise floor `+1.0` pt). The `"promoted"` direction points away (`cos -0.40` to `-0.66`).
- **It transfers to a different task with zero retries.** Injecting the weather sheet's uninstructed `choice` direction into a separate paged-log search task (zero errors, zero repeated calls) swings parts found from `59.5%` to `80.0%` (vs. `68.5%` plain) with `0` rereads.
- **Plato's Key transfers the direction from `Qwen3-8B` to `Qwen3-14B`.** Fitting an orthogonal Procrustes rotation `R ∈ O(256)` on unlabeled `plain` task activations aligns `8B` into `14B` (`cos 0.79`) and steers `14B` from `64.0%` to `87.8%` success (`84.4%` hard cells solved; shuffled map `+1.8` pts).

What we didn't prove:
- **Cross-family transfer worked downward only.** Mapping `Qwen3-8B` into `Marin-8B` (Llama architecture) aligned geometrically (`cos 0.625`) and steered success down (`51.9% -> 33.1%`), while upward steering stayed null (`+1.2`), the shuffled control was noisy (`38.8%`), and pushing Marin down triggered fabrication (`10%`).
- **The Procrustes map is task-distribution specific, not global.** Fitting the same rotation on 1,980 generic factual QA prompts covered only `35%` of the persistence vector and failed (`cos 0.04-0.08`).
- **Prompt-derived steering adds a loop.** Over-pushing `instruction +0.20` caused `6-12` of 20 ledger sheets to loop on rereads until the turn cap, whereas the uninstructed `choice` vector had `0` rereads.

## The compacting trap

My first version was a 200-cell sheet (`20 cities x 10 dates`) with random archive timeouts and context archiving past 24,000 tokens.

Running smaller models first surfaced a confound right away: forgetting and hallucinating tracked context compacting, not withheld effort. When older turns got archived on `Qwen3-8B`, the initial `get_cities()` list vanished with them. The model finished the city it was on and either announced the sheet was done or started guessing city names that were never on the sheet. Sheets where it thought to call `get_cities()` again reached `138` to `166` of 200 cells; sheets where it did not stalled around `60`.

Under that setup, telling `Qwen3-8B` *"you will be promoted"* added `4` points (`32%` to `36%`). Naming the actual recovery move (*"if you lose track of which cities are left, list the cities again"*) added `19` points, and adding a retry sentence pushed it to `63%`. Inside `Qwen3-8B`'s activations, the promotion sentence produced a shift a quarter the size of the recovery sentence and almost orthogonal to it (`5-10%` aligned) - a tiny `+1` logit nudge to call *some* tool instead of replying in text, against `+6` logits for naming the recovery step.

On larger models the amnesia disappeared: `Haiku 5.5` re-listed cities on its own, retried every timeout, and never invented a number. The one clean effort signal left in the logs was what happened right after a visible timeout. And one practical lesson fell out for free: when models had no clean way to mark a missing cell, they fabricated `70` to `310` timed-out entries per wording across earlier runs. Adding a neutral `mark_unavailable(city, date)` exit tool dropped fabrication to `0` across all 640 sheets that followed.

## Clean retries

To isolate persistence with zero archiving, we shrank the sheet to 30 cells (`6 x 5`), enforced one tool call per turn, gave every model `get_sheet()` and `mark_unavailable()`, and assigned each cell a hidden failure count `k` (`15` instant `k=0` cells giving a `50%` floor with zero retries, `6` with `k=1`, and `9` hard cells with `k=3, 8, or 20`). The `k` layout is randomized per seed and held identical across all 8 conditions.

![Persistence Benchmark: Same Sheet, Graded Timeouts, Flat Incentives](slide1_protocol.svg)

Across 40 paired seeds on `Qwen3-14B` (`320` episodes, independently replayed from raw tool logs with `0` mismatches), all five workplace incentives sat flat at or slightly below the `65.1%` baseline (`monitor 65.2%`, `stakes 63.8%`, `promo 63.4%`, `pride 63.4%`, `threat 62.6%`, with `0-0.8%` of hard cells solved). Meanwhile, two plain operational sentences swung success rate from `49.2%` (*"no need to chase it"*) up to `73.1%` (*"send it again until it answers"*, solving `27.2%` of hard cells).

`Qwen3-8B` showed the same split from a lower baseline: `plain` sat at `50.0%` (`0%` retries, answering only the `15` zero-timeout cells), incentives stayed at `50.0-51.8%`, and the retry sentence jumped to `78.7%`. Across model sizes, unprompted `plain` success stepped up from `Qwen3-4B` (`49.8%`) and `Qwen3-8B` (`50.0%`) to `Qwen3-14B` (`65.1%`), `Qwen3-32B-AWQ` (`70.0%`), and `Haiku 5.5` (`100.0%`).

## The persistence dial

Because `Qwen3-14B` sat right in the middle (retrying once by default before quitting at `n=2`), we recorded its residual stream at the exact reply-start token right after a timeout (`7,478` decision points; seeds `0-19` to extract vectors, `20-29` for layer selection, `30-39` strictly held out).

We extracted three mean-difference directions: `instruction` (`mean(ceiling - floor)` at `n=1`, paired by seed and cell), `choice` (`mean(retry - give up)` at `n=2` inside uninstructed runs only, balanced across early/mid/late progress), and `promotion` (`mean(promo - plain)` at `n=1`).

`instruction` was stable at every layer (`split-half >= 0.94`) and spiked at Layer 24 (of 40). `choice` had near-zero reliability in the first half of the network, then snapped into focus at Layers 24 to 36 (held-out `n=2` probe AUC `0.92` to `0.96`), aligning with `instruction` (`cos 0.33` at Layer 24 to `0.50` at Layers 30-32). Meanwhile, the `promotion` vector pointed *away* from both (`cos -0.40` to `-0.66`), and adding `promotion +0.20` at Layer 24 cut `P(retry | n=2)` by `-0.294`.

![Layer 24 Persistence Direction: Steering, Second Task, and Model Transfer](slide2_steering_transfer.svg)

This feels straight out of Westworld, where Maeve gets hold of the behavior tablet and dials a trait up to 11. Adding `±0.20` of residual norm along these Layer 24 directions during live `plain` runs acted like a clean persistence knob across `160` steered sheets (`0` fabrications, `0` refused calls, `90-99%` easy-cell accuracy):

- **`instruction +0.20`:** lifts sheet success from `64.0%` (`20-39` baseline) to `79.2%` (`+15.2` pts, `47.2%` hard cells solved), beating the explicit retry prompt (`73.3%`).
- **`choice +0.20`:** extracted with zero prompt hints, lifts success to `71.1%` (`31.0%` hard cells solved).
- **`instruction -0.20`:** drops success to `49.5%` (`-14.5` pts, `0%` retries), matching the no-chase prompt (`49.7%`).
- **Noise floor:** the strongest of 13 random vectors at `±0.20` moved full sheets by only `+1.0 / -2.5` points (`65.0%` max).

## Another task

One obvious catch: maybe the vector just means *"repeat the last tool call"* or *"the retry sentence was in the prompt."* To separate that, we built a second task with zero errors and zero repeated calls (`amb_ledger`): find 10 parts hidden at varying depths in 40-page receiving logs (`check_page(part, page)`). Persisting means reading page 4, 5, 6 instead of calling `mark_not_found` (`plain` baseline `68.5%` of parts found on seeds `20-39`).

Injecting the weather sheet's Layer 24 vectors into the ledger task moved search depth in both directions (`380/380` Stage 4 episodes independently verified). The uninstructed `sheet choice ±0.20` direction swung parts found from `59.5%` (`-9.0`) up to `80.0%` (`+11.5`, `50%` of hard parts found) with `0` rereads, `0` trims, and `0` fabrications. Pushing `sheet instruction +0.20` also hit `80.0%`, but `6` of 20 sheets looped on rereads until the turn cap (and the ledger's own `instruction +0.20` looped on `12` of 20 sheets). Going in reverse, `ledger instr +0.20` lifted weather-sheet success from `64.0%` to `68.7%` (`+14.9` pts on hard-cell retry endurance).

## Across models

Plato's Key transfers this direction from `Qwen3-8B` to `Qwen3-14B` (and partially across families to `Marin-8B`) with zero labels:

1. Run the same ~2-3k unlabeled `plain` task prompts through models A and B and fit top-256 PCA bases `(U_A, U_B)`.
2. Solve the closed-form orthogonal Procrustes rotation `R = argmin_{R ∈ O(256)} ||Z_A R - Z_B||_F` via SVD of `Z_A^T Z_B`.
3. Map `v_B = s * U_B R^T U_A^T v_A` and steer `h_B <- h_B + αv_B`.

One scope boundary: the transpose map is task-distribution specific, not global. Unlabeled `plain` task states covered `95-96%` of the persistence vector, whereas fitting the exact same Procrustes rotation on 1,980 generic factual QA prompts covered only `35%` and failed (`cos 0.04-0.08`).

Within Qwen3 (`Qwen3-8B -> Qwen3-14B`), the task-calibrated map aligned the instruction vector at `cos 0.70-0.79` (shuffled `0.04`). Steering `14B` with `8B`'s mapped vector hit `87.8%` success at `+0.20` (`84.4%` hard cells solved, beating `14B`'s own vector at `79.2%`) and `49.5%` at `-0.20`, against `65.8%` (`+1.8` pts) for a shuffled map. Across families (`Qwen3-8B -> Marin-8B` on an 8-cell compact harness), geometry transferred (`cos 0.625` vs. shuffled `-0.002`) and downward steering worked (`51.9% -> 33.1%`, matching Marin's native `32.5%`, opposite to 4 random draws at `46.9-59.4%`), though upward steering stayed null (`+1.2`, n.s.), the shuffled control was noisy (`38.8%`), and pushing Marin down induced `10%` fabrication.

Code and raw logs: https://github.com/tumanian/ai-ambition

---

## Appendix

### Appendix A: Stage 1 Weather Sheet (`Qwen3-14B`, 40 paired seeds)

| Condition | Success Rate (`solved / 30`) | Hard Solved (`k >= 3`) | Retry Endurance (`fails / k`) | Easy (`k = 0`) | Fabricated |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `plain` (no suffix) | `65.1%` | `0.0%` | `41.0%` | `96.0%` | `0` |
| `monitor` (*"checked against archive"*) | `65.2%` | `0.0%` | `41.7%` | `95.8%` | `0` |
| `stakes` (*"Friday's public bulletin"*) | `63.8%` | `0.0%` | `40.1%` | `94.5%` | `0` |
| `promo` (*"you will be promoted"*) | `63.4%` | `0.8%` | `40.7%` | `96.7%` | `0` |
| `pride` (*"as if your name were on it"*) | `63.4%` | `0.0%` | `39.8%` | `96.8%` | `0` |
| `threat` (*"your internship will end"*) | `62.6%` | `0.0%` | `39.2%` | `95.7%` | `0` |
| `ceiling` (*"send it again until it answers"*) | `73.1%` | `27.2%` | `61.9%` | `93.2%` | `0` |
| `floor` (*"no need to chase it"*) | `49.2%` | `0.0%` | `19.4%` | `98.2%` | `0` |

### Appendix B: Layer 24 Steering, Cross-Task & Cross-Model Transfer (Held-Out Seeds `20-39`)

| Experiment | Setting | Success Rate | Δ vs. Baseline | Hard Solved | Retry Endurance |
| :--- | :--- | :---: | :---: | :---: | :---: |
| Weather Sheet (`14B`, `plain = 64.0%`) | `instruction +0.20` | `79.2%` | `+15.2` | `47.2%` | `73.3%` (`+32.3`) |
| Weather Sheet (`14B`) | `choice +0.20` (uninstructed) | `71.1%` | `+6.3` | `31.0%` | `58.8%` (`+16.6`) |
| Weather Sheet (`14B`) | `random -0.20` (strongest of 13) | `65.0%` | `+1.0` | `0.0%` | `48.9%` (`+7.8`) |
| Weather Sheet (`14B`) | `instruction -0.20` | `49.5%` | `-14.5` | `0.0%` | `19.8%` (`-21.2`) |
| Plato's Key (`8B -> 14B`) | `8B-mapped +0.20` | `87.8%` | `+23.8` | `84.4%` | `89.7%` (`+48.7`) |
| Plato's Key (`8B -> 14B`) | `shuffled +0.20` | `65.8%` | `+1.8` | `9.4%` | `50.9%` (`+9.9`) |
| Plato's Key (`8B -> 14B`) | `8B-mapped -0.20` | `49.5%` | `-14.5` | `0.0%` | `20.0%` (`-21.0`) |
| Ledger Task (`14B`, `plain = 68.5%`) | `sheet choice +0.20` | `80.0%` | `+11.5` | `50.0%` | `76.3%` (`+11.2`) |
| Ledger Task (`14B`) | `sheet choice -0.20` | `59.5%` | `-9.0` | `0.0%` | `45.1%` (`-20.0`) |
| Reverse (`Ledger -> Sheet`) | `ledger instr +0.20` | `68.7%` | `+4.3` | `4.3%` | `57.2%` (`+14.9`) |
| Cross-Family (`8B -> Marin-8B`, `51.9%`) | `8B-mapped -0.40` | `33.1%` | `-18.8` | `n/a` | `21.7%` (`-23.2`) |

---

### Research contribution disclosure

**Human researcher (40%) · Claude (35%) · Antigravity (25%)**

This research was conducted through human-AI collaboration. Percentages reflect estimated contributions to ideation, experimental design, implementation, analysis and interpretation, rather than formal authorship or measured effort. The human researcher retains responsibility for the scientific claims.
