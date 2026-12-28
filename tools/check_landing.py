"""Local Chromium check. Use a Python with Playwright and its Chromium installed.
No live analytics, video playback, server or Shopify requests. Optional preview directory.
"""
from hashlib import sha256
from pathlib import Path
import sys
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://stocklogic.test'
GUIDE = 'shopify-multi-location-bundle-inventory-setup.html'
CALCULATOR = 'shopify-inventory-calculator.html'
EXPECTED = {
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
    assert page.locator('link[rel=stylesheet]').get_attribute('href') == f'/assets/home.css?v={version}'
    assert page.locator('.pack-example').evaluate('img => img.width <= img.parentElement.clientWidth')
    assert page.locator('iframe').count() == 0
    assert page.locator('h1').count() == 1
    assert page.locator('#demo a').evaluate_all('links => links.map(a => a.href)') == ['https://youtu.be/zA3AAIkdPB8'] * 2
    assert '60-second' in page.locator('.watch').inner_text()
    assert '60-second' in page.locator('.poster').get_attribute('aria-label')
    poster = page.locator('.poster img')
    assert poster.get_attribute('src') == '/assets/stocklogic-overview.png'
    assert page.locator('meta[property="og:image"]').get_attribute('content') == 'https://stocklogic.amertech.online' + poster.get_attribute('src')
    assert poster.evaluate('async img => {await img.decode(); return img.naturalWidth === 1600 && img.naturalHeight === 900}')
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
    for key, bags, sets in [('Enter', '10', '5 sets'), ('Space', '12', '6 sets')]:
        adjust.press(key)
        assert page.locator('#bags').inner_text() == bags
        assert page.locator('#try-sets').evaluate('a=>a.hash') == ('#gift-sets' if bags == '12' else '#gift-sets-after-sale')
        assert page.locator('.stock strong').all_inner_texts() == [sets, '3 sets']
        assert sets in page.get_by_role('status').inner_text()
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
    page.locator('.poster').press('Enter')
    assert page.locator('iframe[title*="multipacks"]').get_attribute('src') == 'https://www.youtube-nocookie.com/embed/zA3AAIkdPB8?autoplay=1'
    page.locator('details:not([open]) summary').first.click()
    assert page.locator('details[open]').count() == 2
    assert page.get_by_text('Your store must be eligible', exact=False).is_visible()
    page.get_by_text('Read the setup guide', exact=True).click()
    assert page.url == BASE + '/' + GUIDE


def check_calculator(page, width, preview):
    url = BASE + '/' + CALCULATOR
    for sold, expected in [(False, '6'), (True, '5')]:
        page.goto(BASE + '/')
        if sold:
            page.locator('#adjust').click()
        page.locator('.example a').press('Enter')
        assert page.url == url + ('#gift-sets-after-sale' if sold else '#gift-sets')
        assert page.locator('[aria-pressed=true]').inner_text() == 'Gift sets by location'
        assert not page.locator('#packs').is_visible()
        assert page.locator('#sets .line strong').all_inner_texts() == [f'Shop · {expected} sets', 'Warehouse · 3 sets']
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.locator('#sets a').click()
        assert page.url == BASE + '/' + GUIDE + '#how-to-set-up-bundle-inventory-across-shopify-locations'
        assert page.locator(':target').is_visible()
    page.goto(BASE + '/')
    page.locator('#multipacks a[href*="calculator"]').click()
    assert page.url == url and page.locator('#packs').is_visible()
    packs = page.locator('#packs')
    results = packs.locator('.line strong')
    remaining = packs.get_by_role('status')
    assert results.all_inner_texts() == ['12-pack × 83', '24-pack × 41', '100-pack × 10']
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
    assert page.evaluate('dataLayer.length') == 2  # js/config only; no input or simulated sale events


def main():
    preview = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if preview:
        preview.mkdir(parents=True, exist_ok=True)
    pages = sorted(ROOT.glob('*.html'))
    widths = (320, 390, 768, 851, 1440)
    errors: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chromium', headless=True, chromium_sandbox=True)
        page = browser.new_page(offline=True)
        page.set_default_timeout(4000)
        page.route('**/*', local_files)
        page.on('pageerror', lambda e: errors.append(str(e)))
        for path in pages:
            url = BASE + ('/' if path.name == 'index.html' else '/' + path.name)
            page.goto(url)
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
        for w in widths:
            page.set_viewport_size(dict(width=w, height=900))
            page.goto(BASE + '/')
            check_home(page, w, preview)
            check_calculator(page, w, preview)
        page = browser.new_page(offline=True, java_script_enabled=False)
        page.route('**/*', local_files)
        page.goto(BASE + '/blog.html')
        page.get_by_role('link', name='Component Impact').click()
        assert page.url == BASE + '/#pricing' and page.locator('#pricing').is_visible()
        assert not page.locator('#adjust').is_visible() and page.locator('.poster').is_visible()
        assert page.locator('.poster').get_attribute('href') == 'https://youtu.be/zA3AAIkdPB8'
        assert page.locator('.actions .button').is_visible()
        page.locator('.pack-link').click()
        assert page.url.endswith('#multipacks') and page.locator('#multipacks picture img').is_visible()
        page.get_by_text('Try your own numbers').click()
        assert page.url == BASE + '/' + CALCULATOR and 'divide available units' in page.locator('body').inner_text()
        assert not page.locator('#calculator').is_visible()
        browser.close()
    assert not errors, errors
    print('PASS:', len(pages), 'pages;', widths, 'px;', sum(map(len, EXPECTED.values())), 'CTA events; keyboard, demo, FAQ, guide, packs, sets, no-JS fallback')


if __name__ == '__main__':
    main()
