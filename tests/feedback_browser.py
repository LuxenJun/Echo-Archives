"""Run after home_combined_browser.py with --preview pointing to its preview folder."""
import argparse
import json
import shutil
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from navigation_browser import StaticHandler


DESKTOP = [
    '#sections a[aria-current]', '#sections a[href*="dev"]', '.brand-link', '.archive-link',
    '.copy a', '[data-mode=photo]', '[data-mode=scan]', '.updates a',
    '.filters label:first-child', '.filters label:nth-child(2)',
    '.results li:first-child a', '.results li:nth-child(2) a', '.card',
]


def prepare_preview(source, dest):
    shutil.copytree(source, dest, dirs_exist_ok=True)
    # 离线版的 --station 由 _astro 下的外部样式表解析，标注的 data-src 仍相对页面。
    index = dest / 'index.html'
    html = index.read_text(encoding='utf-8')
    html = html.replace('--station:url(&quot;./_astro/', '--station:url(&quot;./')
    index.write_text(html, encoding='utf-8')


def scene_image(page, mode='photo'):
    expect(page.locator('.scene')).to_have_css('opacity', '1')
    return page.locator('.frame').evaluate('''async (el, mode) => {
        const background = getComputedStyle(el).backgroundImage;
        const src = mode === 'photo' ? document.querySelector('.facilities').dataset.src
                                     : document.querySelector('.view-tools').dataset.scan;
        const image = new Image();
        image.src = new URL(src, document.baseURI).href;
        if (background !== 'url("' + image.src + '")') throw Error(background);
        await image.decode();
        return {src, width: image.naturalWidth, height: image.naturalHeight};
    }''', mode)


def state(control):
    # 读取实际着色的底板、标题和焦点框，等当前过渡完成后对比。
    return control.evaluate('''async el => {
        const rect = el.getBoundingClientRect();
        const box = [rect.x, rect.y, rect.width, rect.height];
        await Promise.all(el.getAnimations({subtree:true}).map(a => a.finished));
        const style = getComputedStyle(el);
        const title = getComputedStyle(el.querySelector('strong, h3') || el);
        const plate = getComputedStyle(el, '::before');
        const category = el.querySelector('.category');
        return {box, background:style.backgroundColor, plate:plate.backgroundColor,
                color:style.color, title:title.color, underline:title.textDecorationLine,
                outline:style.outlineWidth, category:category && getComputedStyle(category).color};
    }''')


def mouse_check(page, selector, output):
    control = page.locator(selector)
    control.evaluate("el => el.scrollIntoView({block:'center'})")
    page.mouse.move(1, 1)
    rest = state(control)
    control.hover()
    hover = state(control)
    assert hover != rest, (selector, 'hover', rest)
    if selector == '.results li:nth-child(2) a':
        page.screenshot(path=output / 'article-hover.png')
    page.mouse.down()
    pressed = state(control)
    assert pressed != hover and pressed != rest, (selector, 'press', pressed, hover)
    if selector == '.copy a':
        page.screenshot(path=output / 'hero-pressed.png')
    page.mouse.move(1, 1)
    page.mouse.up()
    reset = state(control)
    assert reset == rest, (selector, 'reset', reset, rest)
    assert rest['box'] == hover['box'] == pressed['box'], selector
    return dict(rest=rest, hover=hover, pressed=pressed, reset=reset)


def keyboard_check(page, output):
    page.reload(wait_until='networkidle')
    checked = []
    # 最后一项反向退回站内，避免 Tab 将焦点交给浏览器地址栏。
    stops = page.locator('a:visible, button:visible, label:has(input:checked):visible').all()
    assert len(stops) == 19
    for index, control in enumerate(stops):
        page.keyboard.press('Tab')
        expect(control).to_have_css('outline-width', '2px')
        expect(control).to_have_css('outline-style', 'solid')
        assert control.evaluate("el => el.contains(document.activeElement)")
        if index:
            expect(stops[index - 1]).to_have_css('outline-style', 'none')
        checked.append(control.inner_text().strip())
        if control.evaluate("el => el.matches('[aria-current]')"):
            page.screenshot(path=output / 'focus.png')
    page.keyboard.press('Shift+Tab')
    assert stops[-2].evaluate("el => el.contains(document.activeElement)")
    expect(stops[-2]).to_have_css('outline-width', '2px')
    expect(stops[-1]).to_have_css('outline-style', 'none')
    return checked


def keyboard_switch(page):
    photo = page.locator('[data-mode=photo]')
    scan = page.locator('[data-mode=scan]')
    status = page.locator('.switch [role=status]')
    pending = []
    page.route('**/station-scan.*', lambda route: pending.append(route), times=1)
    photo.focus()
    page.keyboard.press('Tab')
    expect(scan).to_be_focused()
    baseline = state(scan)
    page.keyboard.down('Space')
    pressed = state(scan)
    assert pressed['background'] != baseline['background'] and pressed['box'] == baseline['box']
    page.keyboard.up('Space')
    expect(status).to_contain_text('加载')
    assert state(scan) == baseline
    page.keyboard.press('Shift+Tab')
    page.keyboard.press('Enter')
    pending.pop().continue_()
    page.wait_for_load_state('networkidle')
    expect(status).to_be_empty()
    expect(photo).to_have_attribute('aria-pressed', 'true')
    expect(photo).to_be_focused()

    page.route('**/station-scan.*', lambda route: route.abort(), times=1)
    page.keyboard.press('Tab')
    page.keyboard.press('Enter')
    expect(status).to_contain_text('失败')
    expect(photo).to_have_attribute('aria-pressed', 'true')
    assert state(scan) == baseline
    page.keyboard.press('Enter')
    expect(scan).to_have_attribute('aria-pressed', 'true')
    expect(status).to_be_empty()
    expect(scan).to_be_focused()
    return scene_image(page, 'scan')


def main(output, preview):
    output.mkdir(parents=True, exist_ok=True)
    prepare_preview(preview, output / 'preview')
    server = ThreadingHTTPServer(
        ('127.0.0.1', 0),
        partial(StaticHandler, directory=str(output / 'preview')),
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    report = {}
    errors = []
    url = f'http://127.0.0.1:{server.server_port}/'

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome', headless=True)
        try:
            report['chrome'] = browser.version

            def home(width, height, **options):
                page = browser.new_page(viewport=dict(width=width, height=height), **options)
                page.set_default_timeout(4500)
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(url, wait_until='networkidle')
                page.evaluate("document.addEventListener('dragstart', event => event.preventDefault())")
                return page

            page = home(1440, 940)
            report['desktopPhoto'] = scene_image(page)
            report['mouse'] = {selector: mouse_check(page, selector, output) for selector in DESKTOP}
            report['keyboard'] = keyboard_check(page, output)
            report['scanAfterCancelFailureRetry'] = keyboard_switch(page)
            page.goto((output / 'preview/index.html').resolve().as_uri(), wait_until='networkidle')
            report['offlinePhoto'] = scene_image(page)
            page.close()

            mobile = home(390, 844, has_touch=True, is_mobile=True)
            report['mobilePhoto'] = scene_image(mobile)
            toggle = mobile.locator('#site-nav button')
            initial = state(toggle)
            toggle.tap()
            expect(toggle).to_have_attribute('aria-expanded', 'true')
            mobile.screenshot(path=output / 'menu.png')
            assert mobile.evaluate("!document.elementFromPoint(310, 450).closest('a,button,nav')")
            mobile.touchscreen.tap(310, 450)
            expect(toggle).to_have_attribute('aria-expanded', 'false')
            expect(mobile).to_have_url(url)
            assert state(toggle) == initial
            scan = mobile.locator('[data-mode=scan]')
            photo = mobile.locator('[data-mode=photo]')
            baseline = [state(scan), state(photo)]
            for _ in range(2):
                scan.tap()
                expect(scan).to_have_attribute('aria-pressed', 'true')
                report['mobileScan'] = scene_image(mobile, 'scan')
                photo.tap()
                expect(photo).to_have_attribute('aria-pressed', 'true')
                assert scene_image(mobile) == report['mobilePhoto']
                assert [state(scan), state(photo)] == baseline
            action = mobile.locator('.copy a')
            action.tap()
            expect(mobile.locator('#archive')).to_be_focused()
            assert action.evaluate("el => getComputedStyle(el,'::before').backgroundColor") == 'rgb(255, 203, 89)'
            mobile.screenshot(path=output / 'touch-reset.png')
            # 单独看点击后原页面的样式，详情跳转与后退由组合测试覆盖。
            mobile.evaluate('''document.querySelectorAll('.results a, .card').forEach(link =>
                link.addEventListener('click', event => event.preventDefault()))''')
            for selector in ['.results li:first-child a', '.results li:nth-child(2) a', '.card']:
                link = mobile.locator(selector)
                link.scroll_into_view_if_needed()
                before = state(link)
                link.tap()
                mobile.wait_for_function("s => !document.querySelector(s).matches(':active')", arg=selector)
                assert state(link) == before, selector
            report['touch'] = ['menu', 'outside tap', 'scan/photo twice', 'archive', 'two rows', 'card']
            mobile.close()

            reduced = home(1440, 940, reduced_motion='reduce')
            for selector in DESKTOP:
                control = reduced.locator(selector)
                control.hover()
                assert control.evaluate('''el => [el, ...el.children].every(node =>
                    ['::before', null].every(p => getComputedStyle(node,p).transitionDuration === '0s'))'''), selector
            report['reduced'] = len(DESKTOP)
            reduced.close()
            assert not errors, errors
        finally:
            browser.close()
            server.shutdown()
            thread.join(timeout=2)

    (output / 'results.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8'
    )
    print('PASS', browser.version, len(DESKTOP), 'mouse and reduced motion checks,',
          len(report['keyboard']), 'keyboard stops, touch checks')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', required=True, type=Path)
    parser.add_argument('--preview', required=True, type=Path)
    args = parser.parse_args()
    main(args.evidence, args.preview)
