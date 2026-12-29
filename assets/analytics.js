// Basic opt-in: no Google script, requests or queued interactions until consent.
(() => {
  const id = 'G-PCQF8J158C';
  const key = 'stocklogic.analytics.v1';
  const blocked = () => navigator.globalPrivacyControl || navigator.doNotTrack === '1' || window.doNotTrack === '1';
  const disabled = `ga-disable-${id}`;
  let active = false;
  let loaded = false;
  const used = new Set();
  function gtag() { window.dataLayer.push(arguments); }
  function allowed() { return active && !blocked() && !window[disabled]; }
  const examples = new Set();
  let scenario;
  window.trackSetExample = name => {
    scenario = undefined;
    if (!allowed() || !['split_stock', 'separate_sale', 'transfer_boxes'].includes(name)) return;
    scenario = name;
    if (examples.has(name)) return;
    examples.add(name);
    gtag('event', 'set_example', {scenario});
  };
  window.trackStockLogicAppStoreClick = (location, element) => {
    if (!allowed()) return;
    gtag('event', 'app_store_click', {app: 'stocklogic', location,
      page_path: window.location.pathname, cta_text: element.textContent.trim(),
      ...(scenario ? {scenario} : {})});
  };
  window.trackCalculatorUse = mode => {
    if (!allowed() || used.has(mode) || !['packs', 'sets'].includes(mode)) return;
    used.add(mode);
    gtag('event', 'calculator_use', {mode});
  };
  for (const link of document.querySelectorAll('a[href^="https://apps.shopify.com/stocklogic"]:not([onclick])')) {
    if (link.pathname !== '/stocklogic') continue;
    const slot = link.id === 'install' ? 'calculator_cta' : link.closest('header') ? 'nav_install' : 'guide_inline';
    link.addEventListener('click', () => window.trackStockLogicAppStoreClick(slot, link));
  }
  function start() {
    if (active || blocked()) return;
    active = true;
    window[disabled] = false;
    window.dataLayer = window.dataLayer || [];
    window.gtag = gtag;
    if (loaded) {
      gtag('consent', 'update', {analytics_storage: 'granted'});
      return;
    }
    loaded = true;
    gtag('consent', 'default', {analytics_storage: 'denied', ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied'});
    gtag('consent', 'update', {analytics_storage: 'granted'});
    gtag('js', new Date());
    const page = new URL(location.pathname, location.origin);
    const query = new URLSearchParams(location.search);
    for (const [name, values] of Object.entries({utm_source: ['youtube'], utm_medium: ['video'],
      utm_campaign: ['shopify_multipacks', 'stocklogic_gift_sets', 'stocklogic_split_stock']})) {
      if (query.getAll(name).length === 1 && values.includes(query.get(name))) page.searchParams.set(name, query.get(name));
    }
    gtag('config', id, {page_location: page.href, page_referrer: document.referrer ? new URL(document.referrer).origin : '',
      cookie_domain: 'none', cookie_prefix: 'stocklogic', allow_google_signals: false, allow_ad_personalization_signals: false});
    // Google serves a changing, property-specific tag rather than a versioned file.
    const script = document.createElement('script');
    script.async = true;
    script.referrerPolicy = 'no-referrer';
    script.src = `https://www.googletagmanager.com/gtag/js?id=${id}`;
    document.head.append(script);
  }
  function stop() {
    scenario = undefined;
    examples.clear();
    window[disabled] = true;
    if (active) gtag('consent', 'update', {analytics_storage: 'denied'});
    active = false;
    try {
      for (const cookie of document.cookie.split(';')) {
        const name = cookie.trim().split('=')[0];
        if (/^stocklogic_+ga(?:_PCQF8J158C)?$/.test(name)) document.cookie = `${name}=; Path=/; Max-Age=0; Secure; SameSite=Lax`;
      }
    } catch { /* Storage is disabled. */ }
  }
  const panel = document.createElement('section');
  panel.id = 'analytics-choice';
  panel.setAttribute('aria-label', 'Website analytics');
  // Static markup only. No URL, storage or calculator values are interpolated.
  panel.innerHTML = `<button type="button" aria-expanded="false" aria-controls="analytics-options">Analytics settings</button>
    <div id="analytics-options" hidden><p>Allow Google Analytics cookies to measure visits, stock examples you try, calculator use and clicks to Shopify? We don’t send the numbers you enter. <a href="/privacy.html#website-analytics">Details</a></p>
    <button type="button">Allow analytics</button> <button type="button">Decline analytics</button></div>`;
  document.body.append(panel);
  const [toggle, yes, no] = panel.querySelectorAll('button');
  const options = panel.lastElementChild;
  function show(open) {
    options.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    toggle.textContent = `Analytics settings: ${allowed() ? 'on' : 'off'}`;
  }
  toggle.onclick = () => show(options.hidden);
  function apply(value) {
    if (blocked()) value = 'off';
    if (value === 'on') start(); else stop();
    panel.hidden = blocked();
    show(!value);
  }
  function choose(value) {
    try { localStorage.setItem(key, value); } catch { /* Use this page only. */ }
    apply(value);
    toggle.focus();
  }
  yes.onclick = () => choose('on');
  no.onclick = () => choose('off');
  function restore() {
    let value;
    try { value = localStorage.getItem(key); } catch { /* Ask on this page. */ }
    apply(value === 'on' || value === 'off' ? value : null);
    if (!value && !panel.hidden) {
      const top = document.querySelector('header, .skip');
      if (top) top.after(panel); else document.body.prepend(panel);
    }
  }
  window.addEventListener('storage', e => { if (!e.key || e.key === key) restore(); });
  window.addEventListener('pageshow', e => { if (e.persisted) restore(); });
  restore();
})();
