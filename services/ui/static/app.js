const CFG = {
  mdBase: "http://127.0.0.1:8000",
  mdWS: "ws://127.0.0.1:8000/ws",
  pricingBase: "http://127.0.0.1:8001",
  omsBase: "http://127.0.0.1:8002",
  btBase: "http://127.0.0.1:8003",
};

// Theme
function setChartJsTheme(){
  if (!window.Chart) return;
  Chart.defaults.color = getCSS('--text');        // axes/labels
  Chart.defaults.borderColor = getCSS('--border'); // grid/axes border
}

function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  localStorage.setItem('theme', theme);
  const t = document.getElementById('themeToggle');
  if (t) t.checked = (theme === 'dark');
  setCandleTheme();
  setBtTheme?.();
  setChartJsTheme();
}
function initTheme() {
  const saved = localStorage.getItem('theme') || 'dark';
  applyTheme(saved);
  const toggle = document.getElementById('themeToggle');
  if (toggle) {
    toggle.addEventListener('change', (e) => {
      applyTheme(e.target.checked ? 'dark' : 'light');
    });
  }
}

// Helpers
async function fetchJSON(url, opts = {}) {
  const r = await fetch(url, { ...opts, headers: {'Content-Type':'application/json', ...(opts.headers||{}) }});
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}
function getCSS(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

// Status lights
async function pingStatuses() {
  const set = (id, ok) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.classList.remove('status-ok','status-bad');
    el.classList.add(ok ? 'status-ok' : 'status-bad');
  };
  try { await fetchJSON(`${CFG.mdBase}/prices`); set('st-md', true); } catch { set('st-md', false); }
  try { await fetchJSON(`${CFG.pricingBase}/price/european`, {method:'POST', body: JSON.stringify({S0:1,K:1,r:0,sigma:0.2,T:1,call_put:'CALL',n_paths:2000,n_steps:5,antithetic:true,control_variate:false})}); set('st-pr', true); } catch { set('st-pr', false); }
  try { await fetchJSON(`${CFG.omsBase}/orders?limit=1`); set('st-om', true); } catch { set('st-om', false); }
  try { await fetchJSON(`${CFG.btBase}/backtests?limit=1`); set('st-bt', true); } catch { set('st-bt', false); }
}

// Symbols
async function initSymbols() {
  try {
    const prices = await fetchJSON(`${CFG.mdBase}/prices`);
    const syms = prices.map(p => p.symbol);
    fillSymbolSelectors(syms, prices);
  } catch {
    const syms = ["AAPL","MSFT","SPY"];
    const fake = syms.map(s => ({symbol:s, price:100, ts:Date.now()/1000}));
    fillSymbolSelectors(syms, fake);
  }
}
function fillSymbolSelectors(syms, prices) {
  const chartSel = document.getElementById('chartSymbol');
  const wsSel = document.getElementById('wsSymbols');
  const ordSel = document.getElementById('ordSymbol');
  if (!chartSel || !wsSel || !ordSel) return;

  chartSel.innerHTML = ''; wsSel.innerHTML=''; ordSel.innerHTML='';
  syms.forEach(s=>{
    const a=document.createElement('option'); a.value=s; a.textContent=s; chartSel.appendChild(a);
    const b=document.createElement('option'); b.value=s; b.textContent=s; wsSel.appendChild(b);
    const c=document.createElement('option'); c.value=s; c.textContent=s; ordSel.appendChild(c);
  });
  if (syms.length) chartSel.value = syms[0];
  renderQuotes(prices);
}

// Quotes panel
function renderQuotes(data) {
  const symSel = document.getElementById('chartSymbol');
  const symbol = symSel ? symSel.value : null;
  const row = data.find(x=>x.symbol===symbol);
  if (!row) return;
  const qs = document.getElementById('quoteSymbol');
  const qp = document.getElementById('quotePrice');
  if (qs) qs.textContent = symbol || '—';
  if (qp) qp.textContent = Number(row.price).toFixed(4);
}

// Lightweight Charts setup (with fallback)
let candleChart = null;
let candleSeries = null; // candlestick or area series (fallback)
let maSeries = null;
let supportsCandle = true;
let lastNCloses = [];
let curBar = null;

function setCandleTheme() {
  if (!candleChart) return;
  candleChart.applyOptions({
    layout: {
      background: { color: getCSS('--panel') },  // solid black panel
      textColor: getCSS('--text')
    },
    grid: {
      horzLines: { color: getCSS('--border') },  // very subtle grid
      vertLines: { color: getCSS('--border') },
    },
    crosshair: { mode: 1 },
    timeScale: { borderColor: getCSS('--border') },
    rightPriceScale: { borderColor: getCSS('--border') }
  });

  const up = getCSS('--candle-up');
  const down = getCSS('--candle-down');

  if (candleSeries && supportsCandle && typeof candleSeries.applyOptions === 'function') {
    candleSeries.applyOptions({
      upColor: up,
      downColor: down,
      borderDownColor: down,
      borderUpColor: up,
      wickDownColor: down,
      wickUpColor: up,
    });
  } else if (candleSeries && typeof candleSeries.applyOptions === 'function') {
    candleSeries.applyOptions({
      lineColor: getCSS('--accent'),
      topColor: `rgba(${getCSS('--accent-rgb')},0.18)`,
      bottomColor: `rgba(${getCSS('--accent-rgb')},0.03)`,
    });
  }

  if (maSeries && typeof maSeries.applyOptions === 'function') {
    maSeries.applyOptions({ color: getCSS('--accent'), lineWidth: 2 });
  }
}

function initCandle() {
  const el = document.getElementById('candleContainer');
  if (!el || !window.LightweightCharts || typeof LightweightCharts.createChart !== 'function') {
    console.warn('LightweightCharts not available; skipping candle chart');
    return;
  }
  el.innerHTML = '';
  // Avoid autoSize to ensure compatibility
  candleChart = LightweightCharts.createChart(el, {
    width: el.clientWidth,
    height: el.clientHeight,
  });

  // Try candlesticks, fallback to area
  if (typeof candleChart.addCandlestickSeries === 'function') {
    candleSeries = candleChart.addCandlestickSeries({
      upColor: getCSS('--candle-up'), downColor: getCSS('--candle-down'),
      borderDownColor: getCSS('--candle-down'), borderUpColor: getCSS('--candle-up'),
      wickDownColor: getCSS('--candle-down'), wickUpColor: getCSS('--candle-up'),
    });
    supportsCandle = true;
  } else if (typeof candleChart.addAreaSeries === 'function') {
    candleSeries = candleChart.addAreaSeries({
      topColor: 'rgba(45,126,247,0.3)',
      bottomColor: 'rgba(45,126,247,0.0)',
      lineColor: '#2d7ef7', lineWidth: 2,
    });
    supportsCandle = false;
  } else {
    console.warn('No candle/area series supported; chart disabled');
    candleChart = null;
    return;
  }

  if (typeof candleChart.addLineSeries === 'function') {
    maSeries = candleChart.addLineSeries({ color: getCSS('--accent'), lineWidth: 2 });
  }

  setCandleTheme();
  window.addEventListener('resize', () => {
    if (!candleChart) return;
    candleChart.applyOptions({ width: el.clientWidth, height: el.clientHeight });
  });

  // Reset on symbol change
  const sel = document.getElementById('chartSymbol');
  if (sel) {
    sel.addEventListener('change', () => {
      curBar = null; lastNCloses = [];
      if (maSeries && maSeries.setData) maSeries.setData([]);
      if (candleSeries && candleSeries.setData) candleSeries.setData([]);
      const qs = document.getElementById('quoteSymbol');
      if (qs) qs.textContent = sel.value || '—';
    });
  }
}

// Per-second aggregator
function onTick(price, tsSec) {
  if (!candleSeries) return;
  const t = Math.floor(tsSec);
  if (supportsCandle) {
    if (!curBar || t > curBar.time) {
      const newBar = { time: t, open: price, high: price, low: price, close: price };
      candleSeries.update(newBar);
      curBar = newBar;
    } else {
      curBar.high = Math.max(curBar.high, price);
      curBar.low  = Math.min(curBar.low, price);
      curBar.close = price;
      candleSeries.update(curBar);
    }
    lastNCloses.push(curBar.close);
  } else {
    // Area series fallback: just plot price as a line/area
    candleSeries.update({ time: t, value: price });
    lastNCloses.push(price);
  }
  if (lastNCloses.length > 60) lastNCloses.shift();

  if (maSeries && lastNCloses.length) {
    const sma = lastNCloses.reduce((a,b)=>a+b,0)/lastNCloses.length;
    const tForMa = supportsCandle && curBar ? curBar.time : t;
    maSeries.update({ time: tForMa, value: sma });
  }

  // Realized vol estimate
  if (lastNCloses.length > 2) {
    const logs = [];
    for (let i=1;i<lastNCloses.length;i++){
      logs.push(Math.log(lastNCloses[i]/lastNCloses[i-1]));
    }
    const m = logs.reduce((a,b)=>a+b,0)/logs.length;
    const varr = logs.reduce((a,b)=>a+(b-m)*(b-m),0)/(logs.length-1);
    const ann = Math.sqrt(varr) * 768;
    const qv = document.getElementById('quoteVol');
    if (qv) qv.textContent = (100*ann).toFixed(2) + '%';
  }
}

// WebSocket
let ws = null;
function connectWS() {
  if (ws) try { ws.close(); } catch {}
  ws = new WebSocket(CFG.mdWS);
  const status = document.getElementById('wsStatus');
  if (status) { status.className='badge rounded-pill bg-secondary'; status.textContent='Connecting...'; }
  ws.onopen = () => {
    if (status) { status.className='badge rounded-pill bg-success'; status.textContent='Connected'; }
    const selBox = document.getElementById('wsSymbols');
    if (selBox) {
      const sel = Array.from(selBox.selectedOptions).map(o=>o.value);
      if (sel.length > 0) ws.send(JSON.stringify({ type:'subscribe', symbols: sel }));
    }
  };
  ws.onclose = () => { if (status) { status.className='badge rounded-pill bg-secondary'; status.textContent='Disconnected'; } };
  ws.onerror = () => { if (status) { status.className='badge rounded-pill bg-danger'; status.textContent='Error'; } };
  ws.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.type === 'hello') return;
      if (msg.type === 'prices') {
        renderQuotes(msg.data);
        const sym = document.getElementById('chartSymbol')?.value;
        const row = msg.data.find(x=>x.symbol===sym);
        if (row) {
          onTick(Number(row.price), Number(row.ts));
          // change/pct
          if (lastNCloses.length > 1) {
            const prev = lastNCloses[lastNCloses.length-2];
            const chg = row.price - prev;
            const pct = (chg/prev)*100;
            const qc = document.getElementById('quoteChange');
            const qp = document.getElementById('quotePct');
            if (qc) { qc.textContent = (chg>=0?'+':'') + chg.toFixed(4); qc.style.color = chg>=0 ? getCSS('--accent') : getCSS('--danger'); }
            if (qp) qp.textContent = '(' + (pct>=0?'+':'') + pct.toFixed(2) + '%)';
          }
        }
      }
    } catch(e) { console.error('WS msg error', e); }
  };
}
function disconnectWS(){ if (ws) ws.close(); ws=null; }

// Orders/positions
async function refreshOrders() {
  try {
    const rows = await fetchJSON(`${CFG.omsBase}/orders?limit=50`);
    const tbody = document.querySelector('#ordTable tbody');
    if (!tbody) return;
    tbody.innerHTML = '';
    rows.forEach(o=>{
      const tr=document.createElement('tr');
      const dt=new Date(o.created_at||Date.now());
      tr.innerHTML=`<td>${dt.toLocaleTimeString()}</td><td>${o.symbol}</td><td>${o.side}</td><td>${o.qty}</td><td>${Number(o.price).toFixed(4)}</td>`;
      tbody.appendChild(tr);
    });
  } catch {}
}
async function refreshPositions() {
  try {
    const rows = await fetchJSON(`${CFG.omsBase}/positions`);
    const tbody = document.querySelector('#posTable tbody');
    if (!tbody) return;
    tbody.innerHTML='';
    rows.forEach(p=>{
      const tr=document.createElement('tr');
      tr.innerHTML=`<td>${p.symbol}</td><td>${Number(p.net_qty).toFixed(4)}</td><td>${Number(p.avg_price).toFixed(4)}</td>`;
      tbody.appendChild(tr);
    });
  } catch {}
}
async function placeOrder() {
  const symbol = document.getElementById('ordSymbol')?.value;
  const side = document.getElementById('ordSide')?.value;
  const qty = +document.getElementById('ordQty')?.value;
  const msg = document.getElementById('ordMsg');
  try {
    const res = await fetchJSON(`${CFG.omsBase}/orders`, { method:'POST', body: JSON.stringify({symbol, side, qty, type:'MARKET'}) });
    if (msg) msg.textContent = `Filled: ${res.side} ${res.qty} ${res.symbol} @ ${Number(res.price).toFixed(4)}`;
    showToast('Order filled', `${res.side} ${res.qty} ${res.symbol} @ ${Number(res.price).toFixed(4)}`);
    await refreshOrders(); await refreshPositions();
  } catch(e) {
    if (msg) msg.textContent = `Order error: ${e.message}`;
    showToast('Order rejected', e.message, true);
  }
}

// Pricing
function val(id){ const el=document.getElementById(id); return el ? el.value : ''; }
async function priceEuropean(){
  const body={S0:+val('euS0'),K:+val('euK'),r:+val('eur'),sigma:+val('eus'),T:+val('euT'),call_put:val('euType'),n_paths:+val('euN'),n_steps:+val('euSteps'),antithetic:true,control_variate:true};
  const el=document.getElementById('euRes');
  try { const r=await fetchJSON(`${CFG.pricingBase}/price/european`,{method:'POST',body:JSON.stringify(body)}); if(el) el.textContent=`Price ${r.price.toFixed(6)} CI95[${r.ci95[0].toFixed(6)}, ${r.ci95[1].toFixed(6)}]`; showToast('European priced', `Price ${r.price.toFixed(6)}`);} catch(e){ if(el) el.textContent='Error: '+e.message; showToast('Pricing error', e.message, true); }
}
async function priceAsian(){
  const body={S0:+val('asS0'),K:+val('asK'),r:+val('asr'),sigma:+val('ass'),T:+val('asT'),call_put:val('asType'),n_paths:+val('asN'),n_steps:+val('asSteps'),antithetic:true,control_variate:true};
  const el=document.getElementById('asRes');
  try { const r=await fetchJSON(`${CFG.pricingBase}/price/asian`,{method:'POST',body:JSON.stringify(body)}); if(el) el.textContent=`Price ${r.price.toFixed(6)} CI95[${r.ci95[0].toFixed(6)}, ${r.ci95[1].toFixed(6)}]`; showToast('Asian priced', `Price ${r.price.toFixed(6)}`);} catch(e){ if(el) el.textContent='Error: '+e.message; showToast('Pricing error', e.message, true); }
}
async function priceAmerican(){
  const body={S0:+val('amS0'),K:+val('amK'),r:+val('amr'),sigma:+val('ams'),T:+val('amT'),call_put:'PUT',n_paths:+val('amN'),n_steps:+val('amSteps'),basis_degree:+val('amDeg')};
  const el=document.getElementById('amRes');
  try { const r=await fetchJSON(`${CFG.pricingBase}/price/american`,{method:'POST',body:JSON.stringify(body)}); if(r.error){ if(el) el.textContent='Error: '+r.error; showToast('Pricing error', r.error, true);} else { if(el) el.textContent=`Price ${r.price.toFixed(6)} CI95[${r.ci95[0].toFixed(6)}, ${r.ci95[1].toFixed(6)}]`; showToast('American priced', `Price ${r.price.toFixed(6)}`);} } catch(e){ if(el) el.textContent='Error: '+e.message; showToast('Pricing error', e.message, true); }
}
async function priceBarrier(){
  const body={S0:+val('baS0'),K:+val('baK'),r:+val('bar'),sigma:+val('bas'),T:+val('baT'),call_put:val('baType'),barrier:+val('baB'),barrier_type:val('baKind'),n_paths:+val('baN'),n_steps:+val('baSteps'),antithetic:true};
  const el=document.getElementById('baRes');
  try { const r=await fetchJSON(`${CFG.pricingBase}/price/barrier`,{method:'POST',body:JSON.stringify(body)}); if(el) el.textContent=`Price ${r.price.toFixed(6)} CI95[${r.ci95[0].toFixed(6)}, ${r.ci95[1].toFixed(6)}]`; showToast('Barrier priced', `Price ${r.price.toFixed(6)}`);} catch(e){ if(el) el.textContent='Error: '+e.message; showToast('Pricing error', e.message, true); }
}

// Backtest
let btChart=null;
function initBtChart(){
  const ctx=document.getElementById('btChart');
  if (!ctx) return;
  btChart=new Chart(ctx,{
    type:'line',
    data:{ labels:[], datasets:[{ label:'Equity', data:[], borderColor:getCSS('--accent'), backgroundColor:`rgba(${getCSS('--accent-rgb')},0.15)`, pointRadius:0, tension:0.2 }]},
    options:{ responsive:true, animation:false, scales:{ x:{type:'category'}, y:{beginAtZero:false} } }
  });
}
function setBtTheme(){
  if (!btChart) return;
  btChart.data.datasets[0].borderColor = getCSS('--accent');
  btChart.data.datasets[0].backgroundColor = `rgba(${getCSS('--accent-rgb')},0.15)`;
  btChart.update('none');
}
function setBtSeries(times, values){
  if (!btChart) return;
  btChart.data.labels = times.map(t => new Date(t).toLocaleDateString());
  btChart.data.datasets[0].data = values;
  btChart.update();
}
async function runBacktest(){
  const body={symbol:document.getElementById('btSymbol')?.value||'AAPL',S0:+val('btS0'),mu:+val('btMu'),sigma:+val('btSigma'),n_bars:+val('btBars'),short_window:+val('btShort'),long_window:+val('btLong'),slippage_bps:1.0,fee_per_trade:0,units:+val('btUnits')};
  const msg=document.getElementById('btMsg'); if (msg) msg.textContent='Running...';
  try{ const r=await fetchJSON(`${CFG.btBase}/backtest/run`,{method:'POST',body:JSON.stringify(body)}); if (msg) msg.textContent=`Done. Final ${r.final_equity.toFixed(2)}; Trades ${r.n_trades}`; const det=await fetchJSON(`${CFG.btBase}/backtest/${r.id}`); const eq=det.equity||[]; setBtSeries(eq.map(x=>x.ts), eq.map(x=>x.equity)); const m=det.metrics||{}; const bm=document.getElementById('btMetrics'); if (bm) bm.innerHTML=`<div class="row"><div class="col small text-muted">Return</div><div class="col fw-semibold">${(100*(m.Return||0)).toFixed(2)}%</div><div class="col small text-muted">Sharpe</div><div class="col fw-semibold">${(m.Sharpe||0).toFixed(2)}</div></div><div class="row mt-1"><div class="col small text-muted">CAGR</div><div class="col fw-semibold">${(100*(m.CAGR||0)).toFixed(2)}%</div><div class="col small text-muted">Max DD</div><div class="col fw-semibold">${(100*(m.MaxDrawdown||0)).toFixed(2)}%</div></div>`; await refreshBacktests(); showToast('Backtest complete','Equity curve updated'); } catch(e){ if (msg) msg.textContent='Error: '+e.message; showToast('Backtest error', e.message, true); }
}
async function refreshBacktests(){
  try{ const rows=await fetchJSON(`${CFG.btBase}/backtests?limit=20`); const tbody=document.querySelector('#btTable tbody'); if (!tbody) return; tbody.innerHTML=''; rows.forEach(r=>{ const tr=document.createElement('tr'); tr.innerHTML=`<td>${new Date(r.created_at).toLocaleString()}</td><td>${r.symbol}</td><td>${(100*(r.metrics.Return||0)).toFixed(2)}%</td><td>${(r.metrics.Sharpe||0).toFixed(2)}</td><td>${(100*(r.metrics.CAGR||0)).toFixed(2)}%</td>`; tbody.appendChild(tr); }); } catch{}
}

// Toasts
function showToast(title, body, danger=false){
  const wrap=document.getElementById('toast'); if (!wrap) return;
  const div=document.createElement('div');
  div.className='toast align-items-center show mb-2';
  div.innerHTML=`<div class="d-flex"><div class="toast-body"><span class="${danger?'text-danger':'text-success'} fw-semibold">${title}:</span> ${body}</div><button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button></div>`;
  wrap.appendChild(div);
  setTimeout(()=>{ div.remove(); }, 4000);
}

// Init
document.addEventListener('DOMContentLoaded', async ()=>{
  initTheme();
  setChartJsTheme();
  initCandle();            // create chart first
  initBtChart();
  await initSymbols();
  await pingStatuses();

  document.getElementById('wsConnectBtn')?.addEventListener('click', connectWS);
  document.getElementById('wsDisconnectBtn')?.addEventListener('click', disconnectWS);

  document.getElementById('ordSubmit')?.addEventListener('click', placeOrder);
  document.getElementById('refreshPos')?.addEventListener('click', refreshPositions);
  document.getElementById('refreshOrd')?.addEventListener('click', refreshOrders);

  document.getElementById('euBtn')?.addEventListener('click', priceEuropean);
  document.getElementById('asBtn')?.addEventListener('click', priceAsian);
  document.getElementById('amBtn')?.addEventListener('click', priceAmerican);
  document.getElementById('baBtn')?.addEventListener('click', priceBarrier);

  document.getElementById('btRun')?.addEventListener('click', runBacktest);
  document.getElementById('btRefresh')?.addEventListener('click', refreshBacktests);

  refreshOrders(); refreshPositions(); refreshBacktests();
});