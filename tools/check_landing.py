"""Local Chromium check. Use a Python with Playwright and its Chromium installed.
No live analytics, video playback, server or Shopify requests. Optional preview directory.
"""
from pathlib import Path
import sys
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://stocklogic.test'
GUIDE = 'shopify-multi-location-bundle-inventory-setup.html'
EXPECTED = {
    'index.html': ['nav_install', 'hero_cta', 'pricing_free', 'pricing_growth', 'final_cta'],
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
    assert page.locator('iframe').count() == 0
    assert page.locator('h1').count() == 1
    assert page.locator('.poster').get_attribute('href') == 'https://youtu.be/GQB9lgsHEBI'
    assert page.locator('.faq a').get_attribute('href') == 'https://youtu.be/d12TPiIefSE'
    adjust = page.locator('#adjust')
    assert adjust.is_visible()
    for key, bags, sets in [('Enter', '10', '5 sets'), ('Space', '12', '6 sets')]:
        adjust.press(key)
        assert page.locator('#bags').inner_text() == bags
        assert page.locator('.stock strong').all_inner_texts() == [sets, '3 sets']
        assert sets in page.get_by_role('status').inner_text()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    if preview and width in (390, 1440):
        page.evaluate('window.scrollTo(0,0)')
        page.screenshot(path=preview / f'home-{width}.png', full_page=True)
        print(width, page.locator('h1,.actions,.example,#demo').evaluate_all(
            'els=>els.map(e=>[e.offsetLeft,e.offsetTop,e.offsetWidth,e.offsetHeight])'))
    page.locator('.watch').click()
    assert page.url.endswith('#demo')
    page.locator('.poster').press('Enter')
    assert page.locator('iframe[title]').get_attribute('src') == 'https://www.youtube-nocookie.com/embed/GQB9lgsHEBI?autoplay=1'
    page.locator('details:not([open]) summary').first.click()
    assert page.locator('details[open]').count() == 2
    page.get_by_text('Read the setup guide', exact=True).click()
    assert page.url == BASE + '/' + GUIDE


def main():
    preview = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if preview:
        preview.mkdir(parents=True, exist_ok=True)
    pages = sorted(ROOT.glob('*.html'))
    widths = (320, 390, 768, 851, 1440)
    errors: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chromium', headless=True)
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
        page = browser.new_page(offline=True, java_script_enabled=False)
        page.route('**/*', local_files)
        page.goto(BASE + '/')
        assert not page.locator('#adjust').is_visible() and page.locator('.poster').is_visible()
        assert page.locator('.actions .button').is_visible()
        browser.close()
    assert not errors, errors
    print('PASS:', len(pages), 'pages;', widths, 'px;', sum(map(len, EXPECTED.values())), 'CTA events; keyboard, demo, FAQ, guide, no-JS fallback')


if __name__ == '__main__':
    main()
