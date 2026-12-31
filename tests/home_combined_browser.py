"""3.9 用临时内容组合首页，保存同视口截图、本地预览和交互记录。"""
import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from archive_browser import TITLES, YEAR, write_post
from navigation_browser import ROOT, SIZES
from scene_switch_browser import clearance, layout
from works_browser import serve


LONG = '从连续保存到重新打开，如何验证每次修改都写入正确的文件？' + 'MarkdownEditor' * 9
SAMPLE = '回声档案局'
SIZES_39 = [(1440, 1160)] + SIZES + [(1366, 520), (390, 540), (320, 320)]


def build(root, long=False):
    # 常规样例沿用第四版的历史日期，另用跨年样例验证完整年份和长标题。
    for i, day in enumerate(['12-28', '12-25', '12-19', '12-14', '12-09', '12-02']):
        title = LONG if long and not i else TITLES[i]
        write_post(root, f'item-{i:02}', 'life' if i % 2 else 'dev', f'{YEAR-1 if long else 2026}-{day}', title)
    folder = root / 'content/works'
    folder.mkdir(exist_ok=True)
    title = SAMPLE + ('ArchivePreview' * 8 if long else '')
    (folder / 'echo.md').write_text('\n'.join([
        '---', 'slug: echo', 'title: ' + title, 'purpose: 浏览开发记录和生活随笔。',
        'featured: true', 'draft: false', 'cover: ./cover.png', 'coverAlt: 回声档案局首页的接收站与更新索引',
        '---', '本地验收样例，用于核对首页推荐和返回位置。']), encoding='utf-8')
    subprocess.run(['node', str(ROOT / 'node_modules/astro/bin/astro.mjs'), 'build', '--silent'], cwd=root, check=True)


def offline(dist, dest):
    # 对复制出的页面解析根相对资源及路由。内联构建出的入口脚本，支持 file 协议直接打开。
    shutil.copytree(dist, dest, dirs_exist_ok=True)
    for source in dist.rglob('*.html'):
        rel = source.relative_to(dist)
        prefix = '../' * (len(rel.parts) - 1) or './'
        html = source.read_text(encoding='utf-8')

        def module(match):
            path = dist / match[1].lstrip('/')
            return '<script type="module">' + path.read_text(encoding='utf-8') + '</script>'

        def link(match):
            url = match[1]
            if url.startswith('/_astro/'):
                return match[0]
            path, _, frag = url.partition('#')
            target = path.strip('/')
            return 'href="' + prefix + (target + '/' if target else '') + 'index.html' + ('#' + frag if frag else '') + '"'

        html = re.sub(r'<script\b[^>]*\bsrc="(/_astro/[^"?]+\.js)"[^>]*></script>', module, html)
        html = re.sub(r'href="(/(?!/)[^"]*)"', link, html)
        html = html.replace('/_astro/', prefix + '_astro/')
        (dest / rel).write_text(html, encoding='utf-8')
    for css in (dest / '_astro').glob('*.css'):
        css.write_text(css.read_text(encoding='utf-8').replace('/_astro/', './'), encoding='utf-8')


def ready(page):
    page.evaluate('document.fonts.ready.then(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))))')


def verify(browser, root, base, out, report):
    page = browser.new_page(has_touch=True, reduced_motion='reduce')
    page.set_default_timeout(4500)
    page.on('pageerror', lambda exc: report['errors'].append(str(exc)))
    page.on('response', lambda res: report['errors'].append(res.url) if res.status >= 400 and 'favicon' not in res.url else None)
    action = page.locator('.hero .copy a')
    heading = page.locator('#archive')
    rows = page.locator('.results li:visible a')
    project = page.locator('.featured a')
    scan = page.locator('[data-mode=scan]')
    photo = page.locator('[data-mode=photo]')

    def capture(name, full=False):
        page.mouse.move(0, 0)
        ready(page)
        page.screenshot(path=out / (name + '.png'), full_page=full)

    def open_home(w, h, address=base):
        page.set_viewport_size(dict(width=w, height=h))
        page.goto(address, wait_until='networkidle')
        page.evaluate('window.scrollTo(0,0)')
        ready(page)

    def check_case(name, check):
        try:
            check()
            report['passed'].append(name)
        except Exception as exc:
            print('FAIL', name, str(exc)[:600], flush=True)
            report['failures'][name] = str(exc)[:900]
            capture('issue-' + name)

    def measure(w, h, long):
        open_home(w, h)
        key = f'{w}x{h}'
        expect(rows).to_have_count(6)
        expect(action).to_have_attribute('href', '#archive')
        expect(action).to_be_in_viewport(ratio=1)
        expect(page.locator('.results li:visible .category:visible')).to_have_count(6)
        expect(page.locator('.updates a')).to_have_attribute('href', '/works')
        if long:
            expect(rows.first.locator('strong')).to_have_text(LONG)
            expect(project.locator('h3')).to_have_text(SAMPLE + 'ArchivePreview' * 8)
        if (w, h) in [(1440, 940), (390, 844)]:
            expect(heading).to_be_in_viewport(ratio=1)
            expect(page.locator('.updates a')).to_be_in_viewport(ratio=1)
        first = layout(page)
        assert not first['overflow'] and clearance(first) > 3, (key, first)
        intact = page.locator('.results li:visible strong, .featured h3').evaluate_all('els => els.every(e => e.clientWidth+1>=e.scrollWidth && e.clientHeight+1>=e.scrollHeight)')
        assert intact, key
        geometry = page.evaluate('''() => ['.archive', '.results', '.featured', '.updates a', '#archive'].map(s=>{
            const {x,y,width,height}=document.querySelector(s).getBoundingClientRect(); return [x,y,width,height]})''')
        area, left, right, all_work, title = geometry
        if w >= 1024:
            assert left[0]+left[2] < right[0] and abs(right[1]+44-left[1]) < 2, geometry
        else:
            assert left[1]+left[3] <= right[1], geometry
        if w < 768:
            assert title[0]+title[2] <= all_work[0], geometry
        if not long:
            capture('photo-' + key)
            if (w,h) in [(1440,940),(390,844)]:
                project.locator('img').evaluate('el => {el.loading="eager";return el.decode()}')
                capture('full-' + key, True)
        original = page.locator('.archive').inner_text()
        scan.tap() if w < 768 else scan.click()
        expect(scan).to_have_attribute('aria-pressed','true')
        ready(page)
        assert 'station-scan.' in page.locator('.frame').evaluate('el=>getComputedStyle(el).backgroundImage')
        assert layout(page) == first and original == page.locator('.archive').inner_text(), key
        if not long and (w,h) in [(1440,1160),(1440,940),(390,844),(320,320),(1366,520)]:
            capture('scan-' + key)
        action.tap() if w < 768 else action.click()
        expect(heading).to_be_focused()
        expect(heading).to_be_in_viewport(ratio=1)
        y = heading.bounding_box()['y']
        assert y >= (64 if w >= 768 else 0)-1 and page.evaluate('scrollY') > 0, y
        if long:
            capture('long-' + key)
        page.evaluate('window.scrollTo(0, document.documentElement.scrollHeight)')
        ready(page)
        expect(project.locator('#work-action')).to_be_in_viewport(ratio=1)
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        report['layouts'].append(dict(size=key, long=long, rim=clearance(first), archiveTop=title[1],
                                      anchorY=y, bottom=page.evaluate('scrollY'), heroButton=first['targets'][1]))

    def journey(w,h):
        open_home(w,h)
        mobile = w < 768
        if mobile:
            menu = page.get_by_role('button', name='栏目菜单')
            menu.tap()
            expect(page.locator('#sections a:visible')).to_have_count(5)
            page.keyboard.press('Escape')
            expect(menu).to_be_focused()
        page.evaluate('window.scrollTo(0, 6)')
        before = layout(page)
        for b in (scan, photo, scan):
            b.tap() if mobile else b.click()
            expect(b).to_have_attribute('aria-pressed', 'true')
            assert layout(page) == before
        if mobile:
            action.tap()
        else:
            page.locator('.archive-link').click()
        expect(heading).to_be_focused()
        if not mobile:
            page.keyboard.press('Tab')
            expect(page.locator('.filters [value=all]')).to_be_focused()
            page.keyboard.press('ArrowRight')
            expect(rows).to_have_count(3)
            expect(page.locator('.results li.dev:visible')).to_have_count(3)
        for link, route in [(rows.last,'life' if mobile else 'dev'), (project,'works')]:
            link.scroll_into_view_if_needed()
            link.focus()
            ready(page)
            target = link.get_attribute('href')
            start = page.evaluate('scrollY')
            if mobile:
                link.tap()
            else:
                page.keyboard.press('Enter')
            expect(page.locator('article h1')).to_be_visible()
            assert urlsplit(page.url).path.rstrip('/') == target
            expect(page.locator('#sections [aria-current]')).to_have_attribute('href', '/' + route)
            page.go_back(wait_until='networkidle')
            ready(page)
            end = page.evaluate('scrollY')
            report['history'].append(dict(width=w, target=target, before=start, after=end, focused=link.evaluate('el=>el===document.activeElement')))
            expect(link).to_be_focused()
            assert abs(start-end) <= 1, report['history'][-1]
            expect(rows).to_have_count(6 if mobile else 3)
            capture(f'back-{w}-{route}')
        page.keyboard.press('Home')
        page.wait_for_function('scrollY===0')
        expect(action).to_be_in_viewport(ratio=1)

    def file_check():
        open_home(1440,940,(out / 'preview/index.html').resolve().as_uri())
        expect(rows).to_have_count(6)
        expect(scan).to_be_visible()
        assert 'station-b.' in page.locator('.frame').evaluate('el=>getComputedStyle(el).backgroundImage')
        scan.click()
        expect(scan).to_have_attribute('aria-pressed','true')
        action.click()
        expect(heading).to_be_focused()
        project.locator('img').evaluate('el=>el.decode()')
        rows.first.click()
        expect(page.locator('article h1')).to_have_text(TITLES[0])
        page.go_back(wait_until='networkidle')
        project.click()
        expect(page.locator('article h1')).to_have_text(SAMPLE)
        page.locator('.brand-link').click()
        expect(action).to_be_visible()

    for w,h in SIZES_39:
        check_case(f'normal-{w}-{h}', lambda: measure(w,h,False))
    for w,h in [(1440,940),(390,844)]:
        check_case(f'journey-{w}', lambda: journey(w,h))
    offline(root/'dist',out/'preview')
    check_case('offline',file_check)
    build(root,True)
    for w,h in [(1440,940),(1024,520),(768,1024),(390,540),(320,568),(568,320)]:
        check_case(f'long-{w}-{h}',lambda: measure(w,h,True))
    page.close()


def main(out):
    out.mkdir(exist_ok=True, parents=True)
    cache = ROOT / '.cache'
    cache.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=cache) as tmp, sync_playwright() as p:
        root = Path(tmp)
        shutil.copytree(ROOT/'src',root/'src')
        for filename in ['package.json','astro.config.mjs','tsconfig.json']:
            shutil.copyfile(ROOT/filename,root/filename)
        browser = p.chromium.launch(channel='chrome',headless=True)
        report = dict(chrome=browser.version, revision=subprocess.check_output(['git','rev-parse','--short','HEAD'],cwd=ROOT,text=True).strip(),
                      passed=[], failures={}, errors=[], layouts=[], history=[])
        try:
            # 只从空副本获取封面，后续加入正式内容也不会被复制进样例。
            (root / 'content').mkdir()
            subprocess.run(['node', str(ROOT / 'node_modules/astro/bin/astro.mjs'), 'build', '--silent'], cwd=root, check=True)
            with serve(root) as server:
                fresh = browser.new_page(viewport=dict(width=1280,height=720))
                fresh.goto(f'http://127.0.0.1:{server.server_port}/',wait_until='networkidle')
                expect(fresh.locator('.hero .copy a')).to_have_attribute('href','/about')
                expect(fresh.locator('.featured')).to_have_count(0)
                fresh.screenshot(path=out/'empty.png')
                folder = root/'content/works'
                folder.mkdir(parents=True)
                fresh.screenshot(path=folder/'cover.png')
                fresh.close()
            build(root)
            with serve(root) as server:
                verify(browser,root,f'http://127.0.0.1:{server.server_port}/',out,report)
        finally:
            browser.close()
            (out/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps({k:v for k,v in report.items() if k!='layouts'},ensure_ascii=False))
        assert not report['errors'] and not report['failures']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', required=True, type=Path)
    main(parser.parse_args().evidence)
