
/* ================= 手機版 ================= */
(function(){
  const TABS = {home:['sec-ctl','sec-tiles','sec-bars','sec-alloc'], bt:['sec-bt'], etf:['sec-inst','sec-etf','sec-glb'], calc:['sec-div','sec-gold'], more:['sec-reb','sec-fit','sec-src','sec-warn']};
  const tabOf = {};
  [...document.querySelector('.wrap').children].forEach(el => {
    let t = 'more';
    if (el.tagName === 'HEADER') t = 'home';
    else for (const k in TABS) if (TABS[k].some(id => el.id === id || el.querySelector('#' + id))) { t = k; break; }
    el.dataset.tab = t;
  });
  for (const k in TABS) TABS[k].forEach(id => tabOf[id] = k);
  let curTab = 'home';
  function setTab(t, keepScroll){
    curTab = t;
    document.querySelectorAll('[data-tab]').forEach(el => el.classList.toggle('on', el.dataset.tab === t));
    document.querySelectorAll('#mnav button').forEach(b => { if (b.dataset.t === t) b.setAttribute('aria-current','page'); else b.removeAttribute('aria-current'); });
    tip.style.display = 'none';
    if (!keepScroll) window.scrollTo(0, 0);
    fitLabels(); drawBT();
  }
  function tabFor(el){ const host = el.closest('[data-tab]'); return host ? host.dataset.tab : null; }
  $('mnav').addEventListener('click', e => { const b = e.target.closest('button'); if (b) setTab(b.dataset.t); });

  /* 頂端列：標題、指引、設定、輸出；第二列是方案切換 */
  const bar = document.querySelector('#topbar .in');
  const title = document.createElement('span'); title.id = 'mTitle'; title.textContent = '台股資產配置';
  const setBtn = document.createElement('button'); setBtn.type = 'button'; setBtn.className = 'btn'; setBtn.id = 'btnSet'; setBtn.textContent = '設定';
  const themeG = $('themeGroup'), fontG = $('fsDown').parentElement, resetB = $('btnReset');
  $('setTheme').appendChild(themeG); $('setFont').appendChild(fontG); $('setReset').appendChild(resetB);
  bar.querySelector('.tb-spacer').remove();
  bar.insertBefore(title, bar.firstChild); bar.insertBefore(setBtn, $('allExp'));
  $('allExp').firstElementChild.textContent = '⬇ 輸出';
  const row = document.createElement('div'); row.id = 'schemeRow';
  const segHost = $('schemeSeg').parentElement; row.appendChild($('schemeSeg')); segHost.remove();
  $('topbar').appendChild(row);
  setBtn.addEventListener('click', () => $('setSheet').classList.add('open'));
  $('setClose').addEventListener('click', () => $('setSheet').classList.remove('open'));
  document.querySelectorAll('.sheet').forEach(sh => sh.addEventListener('click', e => { if (e.target === sh) sh.classList.remove('open'); }));

  /* 表格改為卡片 */
  const STACK = {instTable:'', etfTable:'', goldTable:'', fitTable:'', btSum:'kv', btReb:'kv', btRecent:'kv'};
  function labelTables(){
    document.querySelectorAll('table').forEach(t => {
      const inGuide = !!t.closest('.guide');
      if (!(t.id in STACK) && !inGuide) return;
      t.classList.add('stack'); if (STACK[t.id]) t.classList.add(STACK[t.id]);
      const heads = [...t.querySelectorAll('thead th')].map(h => h.textContent.trim());
      t.querySelectorAll('tbody tr').forEach(tr => { [...tr.children].forEach((td,i) => td.dataset.label = heads[i] || ''); tr.classList.toggle('sel-row', !!tr.querySelector('td.sel')); });
    });
  }
  const FOLD = {instTable:1, etfTable:1};
  function foldTables(){ for (const id in FOLD){ const t = $(id); t.classList.add('fold');
    if (!t.parentElement.previousElementSibling || !t.parentElement.previousElementSibling.classList.contains('fold-hint')){ const h = document.createElement('p'); h.className = 'fold-hint'; h.textContent = '點一下卡片可展開詳細內容。'; t.parentElement.parentElement.insertBefore(h, t.parentElement); } } }
  document.addEventListener('click', e => { const tr = e.target.closest && e.target.closest('table.fold tbody tr'); if (tr && !e.target.closest('a')) tr.classList.toggle('open'); });
  const _renderAlloc = renderAlloc;
  renderAlloc = function(){ _renderAlloc(); [...document.querySelectorAll('#allocTable tbody tr')].forEach((tr,i) => { if (ASSETS[i]) tr.firstElementChild.innerHTML = `<i class="sw" style="background:var(--s${ASSETS[i].k})"></i>${ASSETS[i].short}`; }); document.querySelectorAll('#allocTable tbody tr').forEach(tr => { const td = tr.lastElementChild; if (td && /–/.test(td.textContent)) td.textContent = td.textContent.replace(/%\s*–\s*/,'–'); }); const hs = document.querySelectorAll('#allocTable thead th'); if (hs.length > 2){ hs[hs.length-2].textContent = '金額'; hs[hs.length-1].textContent = '再平衡區間'; } };
  const _pngBT = pngBT;
  pngBT = function(){ const b = $('btChart'); b.style.width = '900px'; drawBT(); _pngBT(); b.style.width = ''; drawBT(); };
  /* 回測的年度表與下跌期間表：縮短表頭與期間名稱，讓四欄數字在手機上完整顯示 */
  const _renderBT = renderBT;
  renderBT = function(){ _renderBT();
    ['btYear','btDD'].forEach(id => { const t = $(id);
      t.querySelectorAll('thead th').forEach((th,i) => { if (i === 0) return; const x = th.textContent.trim(); th.textContent = x.indexOf('0050') >= 0 ? '0050' : x.replace('方案 ',''); });
      t.querySelectorAll('tbody tr').forEach(tr => { const td = tr.firstElementChild, x = td.textContent.trim();
        const m = x.match(/^(.*?)（(.*)）$/);
        if (id === 'btYear') td.innerHTML = m ? esc(m[1].replace(' 年','')) + ' <small>' + esc(m[2]) + '</small>' : esc(x.replace(' 年',''));
        else { const p = x.match(/^(\d{4}(?:–\d{4})? 年)\s*(.*)$/), rest = p ? p[2].replace(/（/g,'・').replace(/）/g,'').replace(/^・/,'').trim() : ''; td.innerHTML = p ? esc(p[1]) + (rest ? '<small>' + esc(rest) + '</small>' : '') : esc(x); }
      });
    });
  };
  /* 配息試算改為條列式後，頻率欄用較短的寫法，讓每個標的維持兩行 */
  const _renderDivShell = renderDivShell;
  renderDivShell = function(){ _renderDivShell(); document.querySelectorAll('#divTable tbody td:nth-child(6)').forEach(td => { if (td.textContent.indexOf('假設') >= 0) td.textContent = '假設值'; }); };
  const _renderAll = renderAll;
  renderAll = function(){ _renderAll(); labelTables(); };
  renderAlloc(); renderBT(); renderDivShell(); renderDiv(); labelTables(); foldTables();

  /* 點一下看數值 */
  let tapSeq = 0;
  document.addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('.block');
    // 部分手機瀏覽器在點擊後會補送 mouseleave 把提示框關掉，所以點擊後短時間內再顯示一次
    const seq = ++tapSeq, again = fn => { fn(); [80, 300].forEach(ms => setTimeout(() => { if (seq === tapSeq) fn(); }, ms)); };
    if (b){ const x = e.clientX, y = e.clientY; again(() => showTip(b, x, y)); return; }
    if (e.target.id === 'btHit'){ const x = e.clientX, y = e.clientY; again(() => { const h = $('btHit'); if (h) h.dispatchEvent(new MouseEvent('mousemove', {clientX:x, clientY:y, bubbles:true})); }); return; }
    if (!e.target.closest || !e.target.closest('#tip')) tip.style.display = 'none';
  });
  window.addEventListener('scroll', () => { if (tourI < 0){ tapSeq++; tip.style.display = 'none'; } }, {passive:true});

  /* 輸出：手機版只留 CSV、JSON、Markdown、PNG；不能存檔時改為複製 */
  document.querySelectorAll('.menu button[data-f="xls"],.menu button[data-f="pdf"]').forEach(b => b.remove());
  document.querySelectorAll('.guide table tbody tr').forEach(tr => { const c = tr.firstElementChild.textContent.trim(); if (c === 'Excel' || c === 'PDF') tr.remove(); });
  let DL = null; const FRAMED = (() => { try { return window.self !== window.top; } catch(e){ return true; } })();
  try { if (window.claude && claude.use) claude.use('downloads').then(d => { DL = d; }).catch(() => {}); } catch(e){}
  let toastT = 0;
  function toast(msg){ const t = $('toast'); t.textContent = msg; t.style.display = 'block'; clearTimeout(toastT); toastT = setTimeout(() => t.style.display = 'none', 2600); }
  function copySheet(text){ $('copyText').value = text.replace(/^﻿/, ''); $('copySheet').classList.add('open'); }
  $('copyClose').addEventListener('click', () => $('copySheet').classList.remove('open'));
  $('copyBtn').addEventListener('click', () => { const ta = $('copyText');
    const fb = () => { ta.focus(); ta.select(); toast('已選取全部內容，請長按後選「複製」'); };
    try { navigator.clipboard.writeText(ta.value).then(() => toast('已複製到剪貼簿'), fb); } catch(e){ fb(); } });
  const _download = download;
  download = function(name, mime, content){
    const isText = typeof content === 'string';
    if (DL){ DL.save({filename:name, data:content}).then(() => toast('已儲存 ' + name)).catch(err => { if (err && err.code === 'declined') return; if (isText) copySheet(content); else toast('這個環境無法存圖，請改用瀏覽器開啟'); }); return; }
    if (FRAMED){ if (isText) copySheet(content); else toast('這個環境無法存圖，請改用瀏覽器開啟'); return; }
    _download(name, mime, content); toast('已下載 ' + name);
  };

  /* 指引：跳到區塊前先切分頁 */
  $('guide').addEventListener('click', e => { const go = e.target.closest('[data-go]'); if (go){ const el = $(go.dataset.go); const t = el && tabFor(el); if (t) setTab(t, true); } }, true);

  /* 逐步導覽（手機版步驟） */
  TOUR.length = 0;
  [['#topbar .in','頂端列','「指引」可以隨時再開這份說明；「設定」可換背景顏色與字型大小；「輸出」可一次輸出全部資料。',1],
   ['#schemeRow','切換方案','點選方案 A、B 或 C，所有分頁的內容都會切換到該方案。這一列會固定在畫面上方。',1],
   ['#mnav','底部分頁','內容分成五個分頁：總覽、回測、標的、試算、更多。點一下就能切換。',1],
   ['#sec-ctl','填金額','輸入打算配置的新台幣金額，配置明細與配息試算會換算成實際金額。台積電權重用來估算集中度。'],
   ['#sec-tiles','關鍵指標','摘要目前方案的股票比重、台幣與美元資產，以及台積電估計占比。超過 20% 會出現黃色警示。'],
   ['#sec-bars','三方案配置比較','每條橫條是一個方案的 100%，色塊越寬權重越高。點一下色塊可看金額。'],
   ['#sec-bt','回測','先看最大回撤能不能接受，再看年化報酬。點一下走勢圖可看各月數值，往下還有各年度報酬與八段下跌期間。'],
   ['#sec-inst','標的','每一類資產可用的 ETF。藍色邊框的卡片代表目前方案適用；往下有各檔 ETF 的費用與持股。'],
   ['#sec-div','試算','依投入金額估算目前方案每年可領的配息，殖利率可以直接改。往下是黃金存摺與黃金 ETF 的稅務比較。'],
   ['#sec-bt .exp','輸出這個區塊','有數據的區塊右上角都有「輸出」，可存成 CSV、JSON 或 Markdown；配置比較圖與回測走勢圖可存成 PNG。導覽到此結束。']
  ].forEach(x => TOUR.push(x));
  showTour = function(i){
    $('toast').style.display = 'none';
    tourI = i; const t = TOUR[i]; let el = document.querySelector(t[0]); if (!el) return endTour();
    const tb = tabFor(el); if (tb && tb !== curTab) setTab(tb, true);
    $('tourT').textContent = t[1]; $('tourX').textContent = t[2]; $('tourN').textContent = (i+1) + ' / ' + TOUR.length;
    $('tourPrev').disabled = i === 0; $('tourNext').textContent = i === TOUR.length-1 ? '完成' : '下一步';
    $('tourBlock').style.display = 'block';
    if (!t[3]){ const r = el.getBoundingClientRect(); window.scrollTo(0, window.scrollY + r.top - $('topbar').offsetHeight - 10); }
    placeTour();
  };
  const _end = endTour; endTour = function(){ _end(); };
  const _openGuide = openGuide; openGuide = function(){ $('setSheet').classList.remove('open'); _openGuide(); };
  $('btnGuide').textContent = '指引';

  // 每次開啟網址都從「總覽」開始，不記住上次停留的分頁
  try { sessionStorage.removeItem('twalloc.tab'); } catch(e){}
  if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
  setTab('home');
  window.addEventListener('pageshow', e => { if (e.persisted) setTab('home'); });
  window.addEventListener('resize', () => { fitLabels(); });
})();
