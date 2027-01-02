"""Build a local-only 5.1 fixture site and verify the static output in Chrome."""
import argparse
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from playwright.sync_api import expect, sync_playwright
from navigation_browser import ROOT
from update_index_browser import check_output
from works_browser import serve


SAMPLES = [
    ('连续保存时，旧内容为什么会覆盖新内容？', '把两次写盘的完成顺序倒过来，看看最后留下的是哪一版。'),
    ('为什么给编辑器留了三栏', '文件树和大纲各占一边，写作时能不能让正文更宽一点？'),
    ('滚动一篇长文时，时间花在哪里？', '从输入到重新绘制，分开测量解析和界面更新。'),
    ('把第一次代码评审写成一页清单', '给项目组新同学的一份练习。'),
    ('暗色背景上，哪些文字还看得清？', '选中态和键盘焦点同时出现时，检查两者的轮廓。'),
    ('关闭文件夹后把焦点交给谁', '用键盘重复打开和关闭文件树，记录下一次按键会移到哪里。'),
    ('从文件名恢复上次的阅读位置', '比较绝对滚动距离和段落标识在窗口变窄时的表现。'),
    ('输入法还在组词，先别刷新这一行', '在拼音输入过程中观察组合事件与光标位置。'),
    ('换行符与磁盘中的字节数', '对照两份内容相同的文档，检查行尾差异。'),
    ('给命令面板加上键盘导航', '检查每次关闭面板后编辑器的选区。'),
    ('打开一个空文件夹', '文件树为空时保留打开文档入口。'),
    ('窗口缩到多窄才收起侧栏', '在不同宽度下测量正文剩余空间。'),
    ('第一次打开本地文档', '记录从选择文件到显示首段内容的过程。'),
    ('一次窄屏排版实验', '让长项目名和标题自然换行。'),
]


def fixture(root):
    for folder in ('dev', 'life', 'works'):
        (root / 'content' / folder).mkdir(parents=True)

    def entry(folder, slug, fields, body):
        path = root / 'content' / folder / (slug + '.md')
        front = {'slug': slug, 'draft': False, **fields}
        header = '\n'.join(k + ': ' + json.dumps(v, ensure_ascii=False) for k, v in front.items())
        path.write_text('---\n' + header + '\n---\n' + body, encoding='utf-8')

    for i, (title, summary) in enumerate(SAMPLES):
        data = dict(title=title, category='dev', publishedAt=f'2026-12-{28-i:02}T09:00:00+08:00')
        if i == 4:
            data.update(project='回声档案局', projectId='echo')
        elif i == 13:
            data.update(project='移动端排版', projectId='layout', title=title + ' Markdown' * 38)
        elif i != 3:
            data.update(project='RsMark')
            if i != 12:
                data['projectId'] = 'rsmark'
        if i != 1:
            data['summary'] = summary
        entry('dev', 'sample-' + str(i), data, '~~~js\n// ignore-code\n~~~\n\n' + summary + '\n\n仅供本地复核的示例正文。')
    for slug, attrs in [('hidden-draft', {'draft': True}), ('hidden-future', {'publishedAt': '2099-01-01T00:00:00Z'}),
                        ('life-only', {'category': 'life', 'publishedAt': '2026-12-01T00:00:00Z'})]:
        data = dict(title=slug, category='dev', publishedAt='2026-12-30T00:00:00Z', project=slug)
        data.update(attrs)
        entry(data['category'], slug, data, slug)
    for slug, title in [('rsmark', 'RsMark'), ('echo', 'hidden-work')]:
        entry('works', slug, dict(title=title, purpose='本地预览', draft=slug == 'echo'), '作品详情预览')


def run(browser, base, output):
    report = dict(chrome=browser.version, errors=[], sizes=[])
    page = browser.new_page(viewport={'width': 1440, 'height': 940}, has_touch=True, reduced_motion='reduce')
    page.set_default_timeout(4000)
    page.on('pageerror', lambda error: report['errors'].append(str(error)))
    urls = []
    page.on('request', lambda r: urls.append(r.url))
    dev = base + '/dev/'
    second = dev + '?project=rsmark&page=2'
    rows = page.locator('.records li')
    projects = page.locator('.projects')
    pager = page.locator('.pager')
    selected = projects.locator('[aria-current]')
    def choose(label):
        return projects.get_by_role('link', name=label, exact=True)

    page.goto(dev, wait_until='networkidle')
    expect(rows).to_have_count(10)
    expect(selected).to_have_text('全部')
    expect(rows.nth(1).locator('p')).to_have_text(SAMPLES[1][1])
    expect(rows.nth(4).locator('.project a')).to_have_count(0)
    assert not any(k in url for url in urls for k in ['viewer.', 'station-', 'parallax-', '.bin'])
    report['listRequests'] = [u.replace(base, '') for u in urls]
    page.screenshot(path=output / 'desktop.png')
    for w, h in [(1440, 960), (1024, 768), (768, 1024), (568, 320), (390, 844), (320, 568)]:
        page.set_viewport_size(dict(width=w, height=h))
        if w == 1440:
            page.screenshot(path=output / 'reference-size.png')
        if w == 390:
            page.screenshot(path=output / 'mobile.png')
        choose('移动端排版').tap()
        expect(rows).to_have_count(1)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert rows.locator('h2').evaluate('el => el.scrollHeight <= el.clientHeight + 1')
        choose('全部').tap()
        report['sizes'].append([w, h])
    page.set_viewport_size(dict(width=390, height=844))
    choose('RsMark').tap()
    expect(rows).to_have_count(10)
    expect(pager.locator('a').first).to_have_attribute('aria-disabled', 'true')
    pager.get_by_text('下一页').tap()
    expect(page).to_have_url(second)
    expect(page.locator('h1')).to_be_focused()
    expect(rows).to_have_count(1)
    expect(rows.locator('h2')).to_have_text(SAMPLES[12][0])
    expect(pager.locator('a').last).to_have_attribute('aria-disabled', 'true')
    page.screenshot(path=output / 'second.png')
    page.reload(wait_until='networkidle')
    expect(rows).to_have_count(1)
    rows.locator('h2 a').tap()
    expect(page.locator('article h1')).to_have_text(SAMPLES[12][0])
    page.go_back(wait_until='networkidle')
    expect(page).to_have_url(second)
    expect(rows.locator('h2 a')).to_be_focused()
    expect(selected).to_have_text('RsMark')
    choose('独立笔记').tap()
    expect(page).to_have_url(dev + '?notes=1')
    expect(rows.locator('h2')).to_have_text(SAMPLES[3][0])
    expect(pager).to_be_hidden()
    page.go_back()
    expect(page).to_have_url(second)
    page.go_forward()
    expect(selected).to_have_text('独立笔记')
    page.goto(dev + '?project=rsmark', wait_until='networkidle')
    for target in ['h2 a', '.project a']:
        link = rows.nth(8).locator(target)
        link.focus()
        y = page.evaluate('scrollY')
        assert y > 0
        page.keyboard.press('Enter')
        expect(page.locator('article h1')).to_have_text(SAMPLES[10][0] if target == 'h2 a' else 'RsMark')
        page.go_back(wait_until='networkidle')
        expect(link).to_be_focused()
        after = page.evaluate('scrollY')
        report[target] = [y, after]
        assert abs(y - after) <= 1, report
    for raw, expected in [('abc', '?project=rsmark'), ('999', '?project=rsmark&page=2')]:
        page.goto(dev + '?project=rsmark&page=' + raw, wait_until='networkidle')
        expect(page).to_have_url(dev + expected)
    page.goto(dev + '?project=gone', wait_until='networkidle')
    expect(rows).to_have_count(0)
    page.get_by_role('link', name='查看全部记录').tap()
    expect(rows).to_have_count(10)
    page.route('**/dev/records.json', lambda route: route.fulfill(status=503))
    page.goto(second, wait_until='networkidle')
    expect(page.locator('.failure')).to_be_visible()
    expect(rows).to_have_count(10)
    expect(pager).to_be_hidden()
    expect(page).to_have_url(second)
    page.screenshot(path=output / 'failure.png')
    page.unroute('**/dev/records.json')
    page.get_by_text('重试').click()
    expect(rows).to_have_count(1)
    expect(selected).to_have_text('RsMark')
    page.set_viewport_size(dict(width=1440, height=940))
    page.goto(base + '/', wait_until='networkidle')
    expect(page.locator('.updates time')).to_have_attribute('datetime', '2026-12-28')
    expect(page.locator('.updates .project')).to_have_text('RsMark')
    page.close()
    shared = browser.new_page()
    shared.goto(second, wait_until='networkidle')
    expect(shared.locator('.records li h2')).to_have_text(SAMPLES[12][0])
    shared.close()
    nojs = browser.new_page(java_script_enabled=False)
    nojs.goto(second)
    expect(nojs.locator('.records li')).to_have_count(10)
    nojs.locator('summary').click()
    expect(nojs.locator('details a')).to_have_count(4)
    nojs.locator('details a').nth(2).click()
    expect(nojs.locator('article h1')).to_have_text(SAMPLES[12][0])
    nojs.close()
    assert not report['errors'], report
    report.update(shared=True, reload=True, notes=True, history=True, keyboard=True, touch=True,
                  noScript=True, retry503=True, invalidPages=True, publishedOnly=True, homeName=True)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', type=Path, required=True)
    out = parser.parse_args().evidence.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cache = ROOT / '.cache'
    cache.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=cache) as folder:
        root = Path(folder)
        shutil.copytree(ROOT / 'src', root / 'src')
        for name in ('astro.config.mjs', 'package.json', 'tsconfig.json'):
            shutil.copyfile(ROOT / name, root / name)
        fixture(root)
        subprocess.run(['node', str(ROOT / 'node_modules/astro/bin/astro.mjs'), 'build', '--silent'], cwd=root, check=True)
        dist = root / 'dist'
        check_output(dist, ['hidden-draft', 'hidden-future', 'hidden-work'])
        raw = (dist / 'dev/records.json').read_text(encoding='utf-8')
        assert len(json.loads(raw)) == 14 and all(x not in raw for x in ['life-only', 'ignore-code', '示例正文'])
        with sync_playwright() as pw, serve(root) as server:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            try:
                report = run(browser, f'http://127.0.0.1:{server.server_port}', out)
                with serve(ROOT) as live:
                    page = browser.new_page()
                    page.goto(f'http://127.0.0.1:{live.server_port}/dev/', wait_until='networkidle')
                    if not json.loads((ROOT / 'dist/dev/records.json').read_text(encoding='utf-8')):
                        expect(page.get_by_text('还没有发布开发记录', exact=True).first).to_be_visible()
                        page.screenshot(path=out / 'empty.png')
                        report['empty'] = True
            finally:
                browser.close()
        preview = Path(mkdtemp(prefix='dev51-', dir=cache)) / 'preview'
        shutil.copytree(dist, preview)
        print('Preview:', preview, flush=True)
        (out / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(report)


if __name__ == '__main__':
    main()
