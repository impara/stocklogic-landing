"""Local Chromium check. Use a Python with Playwright and its Chromium installed.
Local video playback only. No live analytics, server or Shopify requests. Optional preview directory.
"""
from hashlib import sha256
from pathlib import Path
import sys
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from seo_index import BASE_URL, discover_pages

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://stocklogic.test'
GUIDE = 'shopify-multi-location-bundle-inventory-setup.html'
CALCULATOR = 'shopify-inventory-calculator.html'
EXPECTED = {
    'resources.html': ['nav_install'],
    'shopify-perfume-decant-shared-inventory.html': ['nav_install', 'guide_inline'],
    'stocklogic-shopify-community-merchant-fixed-variant-pair-bundles.html': ['nav_install'],
    'stocklogic-shopify-community-merchant-shopify-bundles-incorrect-component-inventory.html': ['nav_install'],
    'blog.html': ['nav_install', 'hero_cta'],
    'blog-bundle-inventory.html': ['nav_install', 'hero_cta'],
    'blog-bundles-app-vs-third-party.html': ['nav_install', 'hero_cta', 'pricing_free'],
    'blog-loop-safe-inventory.html': ['nav_install', 'hero_cta'],
    'blog-prevent-overselling.html': ['nav_install', 'hero_cta'],
    CALCULATOR: ['calculator_cta'],
    'index.html': ['nav_install', 'hero_cta', 'multipacks_cta', 'pricing_free', 'pricing_growth', 'final_cta'],
    GUIDE: ['nav_install', 'guide_inline', 'footer_install'],
}


def local_files(route):
    url = urlsplit(route.request.url)
    path = (ROOT / (url.path.lstrip('/') or 'index.html')).resolve()
    if url.hostname == 'stocklogic.test' and path.is_relative_to(ROOT) and path.is_file():
        route.fulfill(path=path)
    else:
        route.abort()


def uses(page):
    return page.evaluate("(window.dataLayer || []).filter(x=>x[0]==='event' && x[1]==='calculator_use').map(x=>Array.from(x))")


def check_consent(page):
    url = BASE + '/' + CALCULATOR + '?utm_source=youtube&utm_medium=video&utm_campaign=shopify_multipacks&extra=PRIVATE'
    page.goto(url)
    page.locator('.sale').first.click()
    page.locator('[aria-controls=sets]').click()
    page.locator('[data-example=split_stock]').click()
    page.locator('#example-action').click()
    assert not page.locator('script[src*=googletagmanager]').count() and page.evaluate('!window.dataLayer')
    page.set_viewport_size(dict(width=320,height=780))
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.get_by_role('button', name='Decline analytics').click()
    page.reload()
    page.evaluate("document.querySelector('#install').addEventListener('click',e=>e.preventDefault())")
    page.locator('#install').click()
    page.locator('[aria-controls=sets]').click()
    page.locator('[data-example=separate_sale]').click()
    page.locator('[aria-controls=packs]').click()
    assert page.evaluate('!window.dataLayer') and not page.locator('script[src*=googletagmanager]').count()
    page.get_by_text('Analytics settings: off').click()
    page.get_by_text('Allow analytics', exact=True).click()
    assert page.evaluate("dataLayer[0][2].analytics_storage==='denied' && dataLayer[1][2].analytics_storage==='granted'")
    assert page.evaluate('dataLayer[3][2].page_location') == url.split('&extra')[0]
    assert not uses(page)
    page.locator('#units').fill('bad')
    assert not uses(page)
    page.locator('#units').fill('123456')
    assert uses(page) == [['event', 'calculator_use', {'mode':'packs'}]]
    page.evaluate("document.cookie='stocklogic_ga=example; Path=/; Secure'")
    page.get_by_text('Analytics settings: on').click()
    page.get_by_text('Decline analytics').click()
    page.locator('[aria-controls=sets]').click()
    page.locator('#shop-a').fill('7')
    page.locator('[data-example=transfer_boxes]').click()
    page.locator('#install').click()
    assert page.evaluate("window['ga-disable-G-PCQF8J158C'] && !document.cookie.includes('stocklogic_ga=') && dataLayer.filter(x=>x[0]==='event').length===1")
    page.get_by_text('Analytics settings: off').click()
    page.get_by_text('Allow analytics', exact=True).click()
    assert page.locator('script[src*=googletagmanager]').count() == 1
    for key, value in [('doNotTrack', "'1'"), ('globalPrivacyControl', 'true')]:
        protected = page.context.new_page()
        protected.route('**/*', local_files)
        protected.add_init_script(f'Object.defineProperty(navigator,"{key}",{{value:{value}}})')
        protected.goto(url)
        protected.locator('[aria-controls=sets]').click()
        protected.locator('[data-example=split_stock]').click()
        assert protected.evaluate('!window.dataLayer') and not protected.locator('script[src*=googletagmanager]').count()
        protected.close()


def check_clicks(page, name):
    # Exercise the actual handlers without leaving this page or sending test traffic.
    page.evaluate("document.addEventListener('click', e => e.preventDefault(), true)")
    links = page.locator('a[href^="https://apps.shopify.com/stocklogic"]')
    assert links.count() == len(EXPECTED[name])
    for link, label in zip(links.all(), EXPECTED[name]):
        url = link.get_attribute('href')
        assert url.split('?')[0] == 'https://apps.shopify.com/stocklogic'
        if name == GUIDE:
            assert url.endswith('?utm_source=seo&utm_medium=page&utm_campaign=' + Path(GUIDE).stem)
        n = page.evaluate('dataLayer.length')
        link.click()
        assert page.evaluate('n => dataLayer.slice(n).map(x => Array.from(x))', n) == [
            ['event', 'app_store_click', dict(app='stocklogic', location=label,
              page_path=urlsplit(page.url).path, cta_text=link.text_content().strip())]
        ], label


def check_home(page, width, preview):
    # A cached pre-Multipacks stylesheet leaves the 1344px illustration at full width.
    version = sha256((ROOT / 'assets/home.css').read_bytes()).hexdigest()[:12]
    assert page.locator('link[rel=stylesheet][href^="/assets/home.css"]').get_attribute('href') == f'/assets/home.css?v={version}'
    assert page.locator('.pack-example').evaluate('img => img.width <= img.parentElement.clientWidth')
    assert page.locator('iframe').count() == 0
    assert page.locator('h1').count() == 1
    assert page.locator('#demo div a').get_attribute('href') == '/' + CALCULATOR + '#gift-sets-after-sale'
    assert '49-second' in page.locator('.watch').inner_text()
    video = page.locator('#demo video[controls][playsinline][preload=none]')
    assert video.get_attribute('poster') == '/assets/stocklogic-gift-sets.png'
    assert page.locator('meta[property="og:image"]').get_attribute('content') == 'https://stocklogic.amertech.online' + video.get_attribute('poster')
    assert video.evaluate('async v => {const img=new Image(); img.src=v.poster; await img.decode(); return img.naturalWidth===1600 && img.naturalHeight===900 && !v.autoplay}')
    page.locator('#pricing a[href="#impact"]').press('Enter')
    assert page.url.endswith('#impact')
    impact = page.locator('#impact a[href="/assets/component-impact.png"] img')
    impact.scroll_into_view_if_needed()
    assert impact.evaluate('async i => {await i.decode();return i.src===i.closest("a").href && i.naturalWidth===1600 && i.naturalHeight===900 && !!i.alt}')
    assert page.locator('.faq a').get_attribute('href') == '/' + GUIDE
    assert 'Activity Log' not in page.locator('body').text_content()
    page.locator('.pack-link').press('Enter')
    assert page.url.endswith('#multipacks')
    assert 'six 2-packs or four 3-packs' in page.locator('#multipacks').inner_text()
    assert 'single Shopify-managed shipping location' in page.locator('#multipacks').inner_text()
    assert 'single active Shopify-managed shipping location' in page.locator('.faq').inner_text()
    starter, pro = page.locator('#pricing article').all_inner_texts()
    assert all(t in starter for t in ('Starter', '$0', 'Three shared slots', 'one slot for all',
                                       'stock buffer', 'Sync Log by location'))
    assert all(t in pro for t in ('$19', 'USD / month', '7-day free trial', 'Everything in Starter',
                                  'unlimited slots', 'Component Impact', 'by location'))
    assert 'Component Impact' not in starter
    for section, stem in [('#multipacks', 'multipacks'), ('#how', 'sync-log')]:
        image = page.locator(section + ' picture img')
        image.scroll_into_view_if_needed()
        image.evaluate('i => i.decode()')
        size = 'mobile' if width <= 560 else 'desktop'
        assert image.evaluate('i => i.currentSrc') == f'{BASE}/assets/{stem}-{size}.webp'
        assert image.evaluate('i => i.alt && i.naturalWidth && Math.abs(i.clientHeight - i.clientWidth * i.naturalHeight / i.naturalWidth) < 1')
        assert image.evaluate('i => i.closest("a").href') == f'{BASE}/assets/{stem}-desktop.webp'
    assert page.locator('.pack-example').evaluate('async i => {await i.decode(); return i.naturalWidth === 1344}')
    adjust = page.locator('#adjust')
    assert adjust.is_visible()
    assert '6 sets on paper, 0 ready' in page.get_by_role('status').inner_text()
    for key, boxes, sets in [('Enter', ['1 box', '7 boxes'], '1 set'), ('Space', ['0 boxes', '8 boxes'], '0 sets')]:
        adjust.press(key)
        assert page.locator('.stock span').all_inner_texts() == boxes
        assert page.locator('.stock strong').all_inner_texts() == [sets, '0 sets']
        assert page.evaluate("dataLayer.filter(x=>x[1]==='set_example').map(x=>x[2])") == [{'scenario':'split_stock'}]
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    if preview and width in (390, 1440):
        page.locator('#multipacks').screenshot(path=preview / f'multipacks-{width}.png')
        page.locator('#how').screenshot(path=preview / f'bundle-sync-{width}.png')
        page.evaluate('window.scrollTo(0,0)')
        page.screenshot(path=preview / f'home-{width}.png', full_page=True)
        print(width, page.locator('h1,.actions,.example,#demo').evaluate_all(
            'els=>els.map(e=>[e.offsetLeft,e.offsetTop,e.offsetWidth,e.offsetHeight])'))
    page.locator('.watch').click()
    assert page.url.endswith('#demo')
    assert video.evaluate('''async v => {
        v.muted = true;
        await v.play();
        return v.currentSrc.endsWith('/assets/stocklogic-v2.mp4') && Math.abs(v.duration-48.6)<0.01 && v.videoWidth===1920 && v.videoHeight===1080;
    }''')
    page.wait_for_function('''() => {const v=document.querySelector('video');return v.currentTime>0.15 && v.textTracks[0].cues?.length===11}''')
    assert video.evaluate('v=>{v.pause();const t=v.textTracks[0];return t.language==="en" && t.kind==="captions" && t.cues[4].text.includes("pack sizes") }')
    page.locator('details:not([open]) summary').first.click()
    assert page.locator('details[open]').count() == 2
    assert page.get_by_text('Your store must be eligible', exact=False).is_visible()
    page.get_by_text('Read the setup guide', exact=True).click()
    assert page.url == BASE + '/' + GUIDE


def check_calculator(page, width, preview):
    url = BASE + '/' + CALCULATOR
    page.goto(BASE + '/' + GUIDE)
    assert 'only 9 sets are ready to pack' in page.locator('main').inner_text()
    page.get_by_role('link', name='Try these counts in the bundle calculator').click()
    assert page.url == url + '#gift-sets'
    counts = page.locator('#sets .line strong')
    assert counts.all_inner_texts() == ['Shop · 6 sets', 'Warehouse · 3 sets']
    page.get_by_label('Shop · B in stock').fill('6')
    page.get_by_label('Warehouse · B').fill('5')
    assert counts.all_inner_texts() == ['Shop · 6 sets', 'Warehouse · 5 sets']
    for moved, expected in [(False, '0 sets'), (True, '1 set')]:
        page.goto(BASE + '/')
        if moved:
            page.locator('#adjust').click()
        page.locator('.example a').press('Enter')
        assert page.url == url + ('#split-stock-moved' if moved else '#split-stock')
        assert page.locator('[aria-controls=sets][aria-pressed=true]').is_visible()
        assert not page.locator('#packs').is_visible()
        assert counts.all_inner_texts() == ['Shop · ' + expected, 'Warehouse · 0 sets']
        assert not uses(page) and page.evaluate("!dataLayer.some(x=>x[1]==='set_example')")
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.locator('#sets a').click()
        assert page.url == BASE + '/' + GUIDE + '#how-to-set-up-bundle-inventory-across-shopify-locations'
        assert page.locator(':target').is_visible()
    campaign = url + '?utm_source=youtube&utm_medium=video&utm_campaign=stocklogic_split_stock'
    page.goto(campaign + '&extra=PRIVATE#split-stock')
    assert page.evaluate('dataLayer[3][2].page_location') == campaign
    assert not uses(page) and counts.all_inner_texts() == ['Shop · 0 sets','Warehouse · 0 sets']
    page.evaluate("document.querySelector('#install').addEventListener('click', e=>e.preventDefault())")
    action = page.locator('#example-action')
    for name, before, after in [('split_stock',[12,0,0,8],[12,1,0,7]),
                                ('separate_sale',[12,8,10,3],[10,8,10,3]),
                                ('transfer_boxes',[12,8,10,3],[12,6,10,5])]:
        page.locator(f'[data-example={name}]').press('Enter')
        steps = [before, after] if name == 'split_stock' else [after, before, after]
        for i, stock in enumerate(steps):
            if i:
                action.press('Space')
            assert page.locator('#sets input').evaluate_all('es=>es.map(e=>Number(e.value))') == [2,1,*stock]
            assert counts.all_inner_texts() == [f"{place} · {n} set"+('s' if n!=1 else '') for place,n in
                [('Shop',min(stock[0]//2,stock[1])),('Warehouse',min(stock[2]//2,stock[3]))]]
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.locator('#install').click()
        assert page.evaluate('dataLayer.at(-1)[2].scenario') == name
    assert page.evaluate("dataLayer.filter(x=>x[1]==='set_example').map(x=>x[2])") == [
        {'scenario':s} for s in ('split_stock','separate_sale','transfer_boxes')]
    assert uses(page) == [['event','calculator_use',{'mode':'sets'}]]
    page.locator('#shop-a').fill('987654')
    assert not action.is_visible() and not page.locator('#example-note').is_visible()
    page.locator('#install').click()
    assert page.evaluate("!('scenario' in dataLayer.at(-1)[2]) && !JSON.stringify(dataLayer).includes('987654')")
    page.locator('[data-example=separate_sale]').click()
    page.locator('#restore-stock').press('Enter')
    assert page.locator('#shop-a').input_value() == '987654' and not action.is_visible()
    assert page.evaluate("!JSON.stringify(dataLayer).includes('987654')")
    page.goto(BASE + '/')
    page.locator('#multipacks a[href*="calculator"]').click()
    assert page.url == url + '#golf-balls' and page.locator('#packs').is_visible()
    packs = page.locator('#packs')
    results = packs.locator('.line strong')
    remaining = packs.get_by_role('status')
    tutorial = url + '?utm_source=youtube&utm_medium=video&utm_campaign=shopify_multipacks'
    for entry in [page.url, tutorial]:
        if entry == tutorial:
            page.goto(entry)
        assert page.url == entry and '12 golf balls' in page.locator('#pack-example').inner_text()
        assert packs.locator('input').evaluate_all('es=>es.map(e=>e.value)') == ['12','2','3','']
        assert results.all_inner_texts() == ['2-pack × 6', '3-pack × 4']
        packs.get_by_role('button', name='Sell one 3-pack').press('Enter')
        assert remaining.inner_text() == '9 units left'
        assert results.all_inner_texts() == ['2-pack × 4', '3-pack × 3']
        assert '1 left over' in packs.locator('small').first.inner_text()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert uses(page) == [['event', 'calculator_use', {'mode':'packs'}]]
        if preview and width in (390, 1440) and entry == tutorial:
            page.screenshot(path=preview / f'tutorial-{width}.png', full_page=True)
        page.locator('#undo').click()
        assert remaining.inner_text() == '12 units left'
        packs.locator('#units').fill('37')
        assert results.all_inner_texts() == ['2-pack × 18','3-pack × 12']
        assert page.locator('a[href^="mailto:"]').get_attribute('href') == 'mailto:info@amertech.online?subject=StockLogic%20calculator%3A%20one%20stock%20question'
        check_clicks(page, CALCULATOR)
    page.goto(tutorial + '&extra=1#gift-sets-after-sale')
    assert page.locator('#sets .line strong').all_inner_texts() == ['Shop · 5 sets','Warehouse · 3 sets']
    assert not uses(page)
    page.goto(url + '?utm_campaign=unrelated')
    assert remaining.inner_text() == '1,000 units left'
    page.goto(url)
    assert results.all_inner_texts() == ['12-pack × 83', '24-pack × 41', '100-pack × 10']
    assert 'Sell one 100-pack' in page.locator('#pack-example').inner_text()
    packs.get_by_role('button', name='Sell one 100-pack').click()
    assert remaining.inner_text() == '900 units left'
    assert results.all_inner_texts() == ['12-pack × 75', '24-pack × 37', '100-pack × 9']
    page.locator('#undo').click()
    packs.get_by_role('button', name='Sell one 24-pack').press('Enter')
    assert remaining.inner_text() == '976 units left'
    assert results.all_inner_texts() == ['12-pack × 81', '24-pack × 40', '100-pack × 9']
    assert [s.split()[0] for s in packs.locator('small').all_inner_texts()] == ['4', '16', '76']
    if preview and width in (390, 1440):
        page.screenshot(path=preview / f'packs-{width}.png', full_page=True)
    packs.get_by_role('button', name='Sell one 100-pack').click()
    assert remaining.inner_text() == '876 units left'
    page.locator('#undo').click()
    assert remaining.inner_text() == '1,000 units left'
    units, first, second, third = packs.locator('input').all()
    for bad in ['', '1.2', '-1', '1e3', '1000000000']:
        units.fill(bad)
        assert results.count() == 0 and 'whole units' in remaining.inner_text()
    units.fill('12')
    assert packs.locator('.sale:disabled').count() == 2
    packs.locator('.sale').first.click()
    assert remaining.inner_text() == '0 units left' and packs.locator('.sale:disabled').count() == 3
    for bad in ['1', '2.5', '2001', '24']:
        first.fill(bad)
        assert results.count() == 0
    first.fill('2')
    second.fill('2000')
    third.fill('')
    assert results.all_inner_texts() == ['2-pack × 6', '2000-pack × 0']
    first.fill('')
    second.fill('')
    assert results.count() == 0
    page.get_by_role('button', name='Gift sets by location').press('Space')
    sets = page.locator('#sets')
    lines = sets.locator('.line strong')
    assert not packs.is_visible() and lines.all_inner_texts() == ['Shop · 6 sets', 'Warehouse · 3 sets']
    assert 'Item A limits' in sets.inner_text() and 'Item B limits' in sets.inner_text()
    if preview and width in (390, 1440):
        page.screenshot(path=preview / f'sets-{width}.png', full_page=True)
    sets.get_by_label('Shop · A in stock').fill('10')
    assert lines.all_inner_texts() == ['Shop · 5 sets', 'Warehouse · 3 sets']
    sets.get_by_label('B per set').fill('0')
    assert lines.count() == 0 and 'at least one' in sets.inner_text()
    sets.get_by_label('B per set').fill('2')
    sets.get_by_label('Shop · A in stock').fill('8')
    assert 'Both items limit' in sets.inner_text() and lines.all_inner_texts() == ['Shop · 4 sets', 'Warehouse · 1 set']
    sets.get_by_label('Warehouse · B').fill('0')
    assert lines.all_inner_texts() == ['Shop · 4 sets', 'Warehouse · 0 sets']
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert uses(page) == [['event', 'calculator_use', {'mode': mode}] for mode in ('packs', 'sets')]


def main():
    preview = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if preview:
        preview.mkdir(parents=True, exist_ok=True)
    pages = sorted(ROOT.glob('*.html'))
    public = {p.path: p.loc for p in discover_pages()}
    assert len(public) == 13
    inbound = {urlsplit(loc).path: set() for loc in public.values()}
    widths = (320, 390, 768, 851, 1440)
    errors: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chromium', headless=True, chromium_sandbox=True)
        page = browser.new_context(offline=True, service_workers='block').new_page()
        page.set_default_timeout(12000)
        page.route('**/*', local_files)
        page.on('pageerror', lambda e: errors.append(str(e)))
        check_consent(page)
        for path in pages:
            print('Page:', path.name, flush=True)
            url = BASE + ('/' if path.name == 'index.html' else '/' + path.name)
            page.goto(url)
            if path.name in ('index.html', CALCULATOR):
                version = sha256((ROOT / 'assets/analytics.js').read_bytes()).hexdigest()[:12]
                assert page.locator('script[src^="/assets/analytics.js"]').get_attribute('src') == f'/assets/analytics.js?v={version}'
            if path in public:
                assert page.locator('script[src*=googletagmanager]').count() == 1, path
                assert page.locator('a[href^="https://apps.shopify.com/stocklogic"]').count() == len(EXPECTED.get(path.name, [])), path
                assert page.locator('link[rel=canonical]').get_attribute('href') == public[path], path
                assert page.locator('h1').count() == 1, path
                for href in page.locator('a[href]').evaluate_all('links => links.map(a => a.href)'):
                    link = urlsplit(href)
                    if link.hostname in (urlsplit(BASE).hostname, urlsplit(BASE_URL).hostname) and (link.path == '/' or link.path.endswith('.html')):
                        assert link.path in inbound, (path, href)
                        if path.name != 'resources.html' and public[path] != BASE_URL + link.path:
                            inbound[link.path].add(path.name)
            assert page.locator('link[rel=icon]').get_attribute('href') == '/assets/stocklogic-icon.svg'
            assert page.locator('a[href="/"] img[alt^=StockLogic]').count() == 1, path
            page.evaluate('Promise.all(Array.from(document.images, i => {i.loading="eager";return i.decode()}))')
            for w in widths:
                page.set_viewport_size(dict(width=w, height=900))
                extra = page.evaluate('document.documentElement.scrollWidth - innerWidth')
                if extra > 0:
                    errors.append(f'{path.name} at {w}px: {extra}px overflow')
            if path.name in EXPECTED:
                check_clicks(page, path.name)
        assert all(inbound.values()), [url for url, sources in inbound.items() if not sources]
        for w in widths:
            print('Journeys:', w, flush=True)
            page.set_viewport_size(dict(width=w, height=900))
            page.goto(BASE + '/')
            check_home(page, w, preview)
            check_calculator(page, w, preview)
        page = browser.new_page(offline=True, java_script_enabled=False)
        page.route('**/*', local_files)
        page.goto(BASE + '/blog.html')
        page.get_by_role('link', name='Component Impact').click()
        assert page.url == BASE + '/#pricing' and page.locator('#pricing').is_visible()
        assert not page.locator('#adjust').is_visible() and page.locator('video[controls]').is_visible()
        assert page.locator('video source').get_attribute('src') == '/assets/stocklogic-v2.mp4'
        assert page.locator('.actions .button').is_visible()
        page.locator('.pack-link').click()
        assert page.url.endswith('#multipacks') and page.locator('#multipacks picture img').is_visible()
        page.get_by_text('Try selling a 3-pack').click()
        assert page.url == BASE + '/' + CALCULATOR + '#golf-balls' and 'divide available units' in page.locator('body').inner_text()
        assert not page.locator('#calculator').is_visible()
        browser.close()
    assert not errors, errors
    print('PASS:', len(pages), 'pages;', widths, 'px;', sum(map(len, EXPECTED.values())), 'CTA events; keyboard, demo, FAQ, guide, packs, sets, no-JS fallback')


if __name__ == '__main__':
    main()
