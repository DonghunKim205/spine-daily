// ==UserScript==
// @name         Spine Daily 10 · 도서관 로그인 확인
// @namespace    spine-daily
// @version      1.0
// @description  가톨릭대 도서관 상단의 로그인/로그아웃 글자를 보고 Spine Daily 10 앱의 로그인 버튼 색을 바꿉니다. 아이디·비밀번호는 읽지도 저장하지도 않습니다.
// @match        https://donghunkim205.github.io/spine-daily/*
// @match        https://lib.cuk.ac.kr/*
// @grant        GM.xmlHttpRequest
// @grant        GM.getValue
// @grant        GM.setValue
// @connect      lib.cuk.ac.kr
// @run-at       document-idle
// ==/UserScript==
(async () => {
  const LIB = 'https://lib.cuk.ac.kr/', EVERY = 10 * 60 * 1000;
  // 상단 메뉴 글자로 판단: "로그아웃"이 있으면 로그인된 상태, "로그인"만 있으면 로그아웃 상태
  function judge(doc) {
    const t = [...doc.querySelectorAll('a,button,span,li')].map(e => (e.textContent || '').replace(/\s+/g, '')).filter(x => x && x.length < 12);
    if (t.includes('로그아웃') || t.some(x => /^logout$/i.test(x))) return true;
    if (t.includes('로그인') || t.some(x => /^login$/i.test(x))) return false;
    return null;
  }
  if (location.hostname.endsWith('lib.cuk.ac.kr')) {          // 도서관 화면을 직접 열었을 때
    const run = async () => { const r = judge(document); if (r !== null) await GM.setValue('lib', { on: r, t: Date.now() }); };
    run(); setTimeout(run, 2500); setTimeout(run, 7000);
    return;
  }
  const xhr = () => new Promise(res => {
    try { GM.xmlHttpRequest({ method: 'GET', url: LIB + '?sd=' + Date.now(), timeout: 15000,
      onload: r => res(r.responseText || ''), onerror: () => res(''), ontimeout: () => res('') }); } catch (e) { res(''); }
  });
  async function check() {
    let v = null;
    const html = await xhr();
    if (html) { const r = judge(new DOMParser().parseFromString(html, 'text/html')); if (r !== null) v = { on: r, t: Date.now(), via: 'check' }; }
    if (v && v.on) await GM.setValue('xhrOk', true);
    const seen = await GM.getValue('lib', null), xhrOk = await GM.getValue('xhrOk', false);
    // 백그라운드 확인에 로그인 쿠키가 안 실리는 기기라면, 도서관 화면에서 직접 본 결과를 씀
    if (seen && (!v || (!xhrOk && !v.on && seen.on && Date.now() - seen.t < 3 * 3600 * 1000))) v = { on: seen.on, t: seen.t, via: 'page' };
    window.postMessage({ sdLib: 1, on: v ? v.on : null, t: v ? v.t : 0, via: v ? v.via : '' }, location.origin);
  }
  window.addEventListener('message', e => { if (e.source === window && e.data && e.data.sdLibAsk) check(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) check(); });
  check(); setInterval(() => { if (!document.hidden) check(); }, EVERY);
})();
