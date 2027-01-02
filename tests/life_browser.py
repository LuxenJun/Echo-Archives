"""Run after astro build. All sample posts live in an isolated copy under .cache."""
import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from PIL import Image
from playwright.sync_api import expect, sync_playwright
from navigation_browser import ROOT, SIZES
from update_index_browser import check_output
from works_browser import serve

TITLES = ['夜班结束，灯还亮着', '雨后的站台', '走到河对岸，再慢慢回来', '周日，把桌面清空',
          '路口的风', '临时改道', '站台' * 28, '等一班车', '窗边']
DATES = ['12-25', '12-14', '11-30', '11-16', '11-09', '10-26', '10-18', '09-06', '08-02']
ALT = '山脚下的长廊和亮着灯的房间'
CAPTION = '夜深了，远处的光还在。'
SUMMARY = '我把电脑合上，楼道里的灯刚好暗了。\n隔着一条马路，还有一扇窗亮着。'
CREDIT = dict(author='ESO/N. Schafer', source='https://www.eso.org/public/images/potw2532a/',
              license='CC BY 4.0', licenseUrl='https://creativecommons.org/licenses/by/4.0/', changes='裁切、分色和明暗调整')


def build(root, cover, count):
    shutil.copytree(ROOT / 'src', root / 'src')
    for name in ('package.json', 'astro.config.mjs', 'tsconfig.json'):
        shutil.copyfile(ROOT / name, root / name)
    folder = root / 'content/life'
    folder.mkdir(parents=True)
    (root / 'content/dev').mkdir()
    source = ROOT.parent / 'docs/views/echo/04-return.webp'
    shutil.copyfile(source, folder / 'night.webp')
    with Image.open(source) as image:
        image.crop((1700, 0, 2300, 976)).save(folder / 'portrait.webp')

    def write(slug, title, body, date='2026-12-26', category='life', **kw):
        fields = dict(title=title, slug=slug, category=category, publishedAt=date + 'T09:00:00+08:00', draft=False)
        fields.update(kw)
        front = '\n'.join(k + ': ' + json.dumps(v, ensure_ascii=False) for k, v in fields.items())
        (root / 'content' / category / (slug + '.md')).write_text('---\n' + front + '\n---\n' + body, encoding='utf-8')

    for i in range(count):
        fields = {}
        body = '本地排版测试。'
        if i == 0:
            body = SUMMARY.replace('\n', '  \n') + '\n\n走到路口才发现，耳机里早就没有声音了。  \n我没有再点播放。剩下的那段路，只听得到风和自己的脚步。'
            if cover:
                fields.update(cover='./night.webp', coverAlt=ALT, coverCaption=CAPTION, coverPosition='80% 50%', coverCredit=CREDIT, summary=SUMMARY)
            else:
                body = '~~~txt\nignored-code\n~~~\n\n' + body
        if i == 1:
            body = ('用于滚动定位的测试段落。\n\n' * 12 + '![长廊竖幅](./portrait.webp "长廊，竖幅裁切。")\n\n'
                    + '![夜色横幅](./night.webp "山下的灯光。")\n\n'
                    + '摄影 [ESO/N. Schafer](' + CREDIT['source'] + ') · [CC BY 4.0](' + CREDIT['licenseUrl'] + ') · 裁切、分色和明暗调整。\n\n'
                    + '本地测试段落。\n\n' * 6)
        write('journal-' + str(i), TITLES[i], body, '2026-' + DATES[i], **fields)
    write('excluded-draft', 'excluded-draft', 'hidden', draft=True)
    write('excluded-future', 'excluded-future', 'hidden', date='2099-12-31')
    write('dev-control', '开发对照', '正文', category='dev')
    subprocess.run(['node', str(ROOT / 'node_modules/astro/bin/astro.mjs'), 'build', '--silent'],
                   cwd=root, env={**os.environ, 'ASTRO_TELEMETRY_DISABLED': '1'}, check=True)
    check_output(root / 'dist', ['excluded-draft', 'excluded-future'])


def verify(browser, base, out, art, cover, count):
    page = browser.new_page(viewport=dict(width=1440, height=960), has_touch=True, reduced_motion='reduce')
    page.set_default_timeout(4500)
    errors, requests = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda req: requests.append(req.url.replace(base, '')))
    first, second = base + '/life/', base + '/life/page/2/'
    links = page.locator('main a[href^="/posts/"]')
    lead = page.locator('.life-lead')
    pager = page.locator('.life-list nav')
    def go(url):
        page.goto(url, wait_until='networkidle')
    def resize(w, h):
        page.set_viewport_size(dict(width=w, height=h))
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (page.url, w)
    def urls():
        return links.evaluate_all('a => a.map(el => el.pathname)')
    go(first)
    expected = ['/posts/journal-' + str(i) + '/' for i in range(count)]
    assert urls() == expected[:8], urls()
    expect(lead.locator('img')).to_have_count(int(cover))
    expect(lead.locator('p')).to_contain_text('我把电脑合上')
    if count == 1:
        expect(pager).to_have_count(0)
        expect(page.locator('main ul')).to_have_count(0)
        lead.click()
        expect(page.locator('article h1')).to_have_text(TITLES[0])
        expect(page.locator('footer nav')).to_have_count(0)
        assert not errors, errors
        page.close()
        return {'single': True}
    result = dict(chrome=browser.version, first=urls(), cover=cover)
    page.screenshot(path=out / ('desktop.png' if cover else 'text.png'))
    if cover:
        expect(lead.locator('img')).to_have_css('object-position', '80% 50%')
        expect(page.locator('.photo-credit a').first).to_have_attribute('href', CREDIT['source'])
        for w, h in SIZES:
            resize(w, h)
            if w == 390:
                page.screenshot(path=out / 'mobile.png')
        result['sizes'] = SIZES
    resize(390, 844)
    expect(pager.locator('a').first).to_have_attribute('aria-disabled', 'true')
    pager.get_by_text('下一页').tap()
    expect(page).to_have_url(second)
    expect(page.locator('h1')).to_be_focused()
    expect(page.locator('#sections [aria-current]')).to_have_attribute('href', '/life')
    expect(lead).to_have_count(0)
    assert urls() == expected[8:]
    result['second'] = urls()
    expect(pager.locator('a').last).to_have_attribute('aria-disabled', 'true')
    if cover:
        page.screenshot(path=out / 'second.png')
    page.reload(wait_until='networkidle')
    assert urls() == expected[8:]
    links.first.tap()
    expect(page.locator('article h1')).to_have_text(TITLES[-1])
    expect(page.locator('footer a[data-list]')).to_have_attribute('href', '/life/page/2/')
    expect(page.locator('footer nav a')).to_have_count(1)
    expect(page.locator('footer nav a')).to_have_attribute('href', expected[7])
    page.go_back(wait_until='networkidle')
    expect(page).to_have_url(second)
    expect(links.first).to_be_focused()
    if not cover:
        assert not errors, errors
        page.close()
        return result
    pager.get_by_text('上一页').click()
    expect(lead).to_be_visible()
    links.last.focus()
    before = page.evaluate('scrollY')
    page.keyboard.press('Enter')
    expect(page.locator('article h1')).to_have_text(TITLES[7])
    page.go_back(wait_until='networkidle')
    expect(links.last).to_be_focused()
    after = page.evaluate('scrollY')
    assert before > 0 and abs(before-after) <= 1, (before, after)
    result['history'] = [before, after]
    for raw, target in [('abc', first), ('999', second), ('2', second)]:
        go(first + '?page=' + raw)
        expect(page).to_have_url(target)
    nojs = browser.new_page(java_script_enabled=False)
    nojs.goto(first)
    nojs.get_by_text('下一页').click()
    expect(nojs).to_have_url(second)
    nojs.get_by_text(TITLES[-1], exact=True).click()
    expect(nojs.locator('article h1')).to_have_text(TITLES[-1])
    nojs.close()
    shared = browser.new_page()
    shared.goto(second)
    expect(shared.locator('main strong')).to_have_text(TITLES[-1])
    shared.close()
    resize(1440, 1030)
    for selector in ('img','h2','div > span'):
        go(first)
        lead.locator(selector).click()
        expect(page.locator('article h1')).to_have_text(TITLES[0])
    expect(page.locator('footer nav a')).to_have_count(1)
    expect(page.locator('footer nav a')).to_have_attribute('href', expected[1])
    expect(page.locator('.photo-open')).to_be_visible()
    expect(page.locator('figcaption')).to_have_text(CAPTION)
    expect(page.locator('.photo-credit a').last).to_have_attribute('href', CREDIT['licenseUrl'])
    expect(page.locator('#sections [aria-current]')).to_have_attribute('href', '/life')
    width = page.locator('article').bounding_box()['width']
    assert abs(width - 764) <= 1
    page.screenshot(path=art / 'desktop.png')
    gaps = []
    for w, h in SIZES:
        resize(w, h)
        title = page.locator('article h1').bounding_box()
        gap = page.locator('article figure').bounding_box()['y'] - title['y'] - title['height']
        assert abs(gap - (24 if w < 768 else 43)) < 1, (w, gap)
        gaps.append([w, gap])
        if w == 390:
            page.screenshot(path=art / 'mobile.png')
    page.locator('.photo-open').tap()
    expect(page.locator('dialog p')).to_have_text(CAPTION)
    page.keyboard.press('Escape')
    expect(page.locator('.photo-open')).to_be_focused()
    page.locator('footer nav a').click()
    expect(page.locator('article h1')).to_have_text(TITLES[1])
    assert urls() == [expected[0], expected[2]], urls()
    report = dict(chrome=browser.version, width=width, sizes=SIZES, titleGaps=gaps, close=[], ratios=[])
    for w, h in [(1440, 960), (390, 844), (320, 568)]:
        resize(w, h)
        for index, mode in enumerate(['Escape', 'close', 'mask']):
            img = page.locator('.life-prose img').nth(index % 2)
            img.evaluate('el => el.scrollIntoView({block:"center"})')
            trigger = page.locator('.life-prose .photo-open').nth(index % 2)
            expect(trigger).to_be_visible()
            ratio = img.evaluate('el => [el.width/el.height, el.naturalWidth/el.naturalHeight]')
            assert abs(ratio[0]-ratio[1]) < .02, ratio
            trigger.focus()
            start = page.evaluate('scrollY')
            if mode == 'Escape':
                page.keyboard.press('Enter')
            else:
                trigger.tap()
            dialog = page.locator('dialog')
            expect(dialog).to_be_visible()
            expect(dialog.locator('button')).to_be_focused()
            expect(dialog.locator('p')).to_have_text(['长廊，竖幅裁切。','山下的灯光。'][index % 2])
            page.wait_for_function('document.querySelector("dialog img").naturalWidth > 0')
            box = dialog.locator('img').bounding_box()
            assert box['width'] <= w and box['height'] <= h
            if mode == 'Escape':
                page.screenshot(path=art / f'zoom-{w}.png')
                page.keyboard.press('Escape')
            elif mode == 'close':
                dialog.locator('button').tap()
            else:
                page.mouse.click(4, 10)
            expect(dialog).to_be_hidden()
            expect(trigger).to_be_focused()
            end = page.evaluate('scrollY')
            assert abs(start-end) <= 1, (w, mode, start, end)
            report['close'].append([w, mode, start, end])
            report['ratios'].append(ratio)
    go(base + expected[6])
    resize(320, 568)
    expect(page.locator('article h1')).to_have_text(TITLES[6])
    page.route('**/*', lambda r: r.abort() if r.request.resource_type == 'image' else r.continue_())
    go(first)
    expect(lead.locator('img')).to_have_count(0)
    lead.click()
    expect(page.locator('.photo-error')).to_contain_text(ALT)
    expect(page.locator('figcaption')).to_have_text(CAPTION)
    expect(page.locator('.photo-open')).to_have_count(0)
    page.screenshot(path=art / 'failure.png')
    go(base + expected[1])
    page.locator('.life-prose figure').first.scroll_into_view_if_needed()
    expect(page.locator('.life-prose .photo-error').first).to_contain_text('长廊竖幅')
    expect(page.locator('.life-prose figcaption').first).to_have_text('长廊，竖幅裁切。')
    page.unroute('**/*')
    go(base + '/posts/dev-control/')
    expect(page.locator('.dev-article')).to_be_visible()
    expect(page.locator('dialog')).to_have_count(0)
    assert not any(x in url for url in requests for x in ['station-', 'viewer.', '.bin', '/dev/records.json'])
    assert not errors, errors
    go(base + '/')
    page.locator('.results li.life a').first.click()
    expect(page.locator('article h1')).to_have_text(TITLES[0])
    expect(page.locator('footer a[data-list]')).to_have_attribute('href', '/life/')
    assert not errors, errors
    result.update(share=True, reload=True, nojs=True, keyboard=True, touch=True, query=True, errors=errors)
    report.update(credit=True, failure=True, boundaries=True, fromHome=True, devControl=True, errors=errors)
    page.close()
    direct = browser.new_page()
    direct.goto(base + expected[8])
    expect(direct.locator('footer a[data-list]')).to_have_attribute('href', '/life/')
    direct.close()
    (art / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--round', default='r01')
    args = parser.parse_args()
    out, art = [args.evidence.resolve() / part / args.round for part in ['6.1','6.2']]
    for path in [out, art, ROOT / '.cache']:
        path.mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        try:
            with serve(ROOT) as live:
                page = browser.new_page()
                page.goto(f'http://127.0.0.1:{live.server_port}/life/', wait_until='networkidle')
                if page.locator('.life-empty').count():
                    expect(page.locator('.life-empty a')).to_have_attribute('href', '/')
                    page.screenshot(path=out / 'empty.png')
                page.close()
            for cover, count in [(True,9), (False,9), (False,1)]:
                with TemporaryDirectory(dir=ROOT / '.cache') as folder:
                    root = Path(folder)
                    build(root, cover, count)
                    with serve(root) as server:
                        results.append(verify(browser, f'http://127.0.0.1:{server.server_port}', out, art, cover, count))
                    if cover:
                        preview = Path(mkdtemp(prefix='life06-', dir=ROOT / '.cache')) / 'preview'
                        shutil.copytree(root / 'dist', preview)
                        print('Preview:', preview, flush=True)
        finally:
            browser.close()
    (out / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(results)


if __name__ == '__main__':
    main()
