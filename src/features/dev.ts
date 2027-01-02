import { devPage, listUrl, type DevRow } from '../lib/content/dev';

export function setupDev(root: HTMLElement) {
  const heading = root.querySelector('h1')!;
  const projects = root.querySelector<HTMLElement>('.projects')!;
  const records = root.querySelector('ul')!;
  const template = records.querySelector('li');
  const empty = root.querySelector<HTMLElement>('.empty')!;
  const pager = root.querySelector<HTMLElement>('.pager')!;
  const failure = root.querySelector<HTMLElement>('.failure')!;
  const retry = failure.querySelector('button')!;
  const older = root.querySelector('details');
  const status = root.querySelector<HTMLElement>('.status')!;
  let rows: DevRow[] | undefined;

  function record(row: DevRow) {
    const item = template!.cloneNode(true) as HTMLLIElement;
    item.dataset.slug = row.slug;
    const time = item.querySelector('time')!;
    time.dateTime = row.date;
    time.textContent = row.date.replaceAll('-', '.');
    const title = item.querySelector('h2 a') as HTMLAnchorElement;
    title.href = '/posts/' + encodeURIComponent(row.slug);
    title.textContent = row.title;
    const summary = item.querySelector('p')!;
    summary.textContent = row.summary;
    summary.hidden = !row.summary;
    const project = item.querySelector('.project')!;
    project.textContent = row.label;
    if (row.work) {
      const link = document.createElement('a');
      link.href = row.work;
      link.textContent = row.label;
      project.replaceChildren(link);
    }
    return item;
  }

  function render() {
    if (!rows) return;
    const url = new URL(location.href);
    const { projectId, page, total, items } = devPage(rows, url.searchParams);
    if (url.searchParams.has('page') && (url.searchParams.get('page') !== String(page) || url.searchParams.getAll('page').length > 1)) {
      if (page === 1) url.searchParams.delete('page');
      else url.searchParams.set('page', String(page));
      history.replaceState(history.state, '', url);
    }
    for (const link of projects.querySelectorAll('a')) {
      if ((link.dataset.project ?? null) === projectId) link.setAttribute('aria-current', 'true');
      else link.removeAttribute('aria-current');
    }
    projects.hidden = !rows.length;
    if (older) older.hidden = true;
    records.replaceChildren(...items.map(record));
    empty.hidden = items.length > 0;
    if (!items.length) {
      const filtered = projectId !== null;
      empty.querySelector('span')!.textContent = !filtered ? '还没有发布开发记录'
        : projectId === '' ? '还没有发布独立笔记' : '这个项目还没有开发记录';
      const clear = empty.querySelector('a')!;
      clear.textContent = filtered ? '查看全部记录' : '返回首页';
      clear.href = filtered ? listUrl(null) : '/';
    }
    pager.hidden = total <= 1;
    pager.querySelector('span')!.textContent = page + ' / ' + total;
    pager.querySelectorAll('a').forEach((link, index) => {
      const next = page + (index === 0 ? -1 : 1);
      if (next < 1 || next > total) {
        link.removeAttribute('href');
        link.setAttribute('aria-disabled', 'true');
      } else {
        link.href = listUrl(projectId, next);
        link.removeAttribute('aria-disabled');
      }
    });
    status.textContent = items.length ? '第 ' + page + ' 页，共 ' + total + ' 页，本页 ' + items.length + ' 篇' : empty.innerText;
  }

  function restore() {
    const saved = history.state?.devList;
    if (!saved || !rows) return;
    requestAnimationFrame(() => {
      if (saved.url !== location.href) return;
      const link = Array.from(root.querySelectorAll<HTMLAnchorElement>('a[href]')).find(a =>
        a.href === saved.href && a.closest('li')?.dataset.slug === saved.slug && a.getClientRects().length);
      link?.focus({ preventScroll: true });
      if (Math.abs(scrollY - saved.y) > 1) window.scrollTo(0, saved.y);
    });
  }

  root.addEventListener('click', event => {
    const link = event.target instanceof Element && event.target.closest<HTMLAnchorElement>('a[href]');
    if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const internal = link.pathname === '/dev/';
    if (!internal && !link.closest('.records')) return;
    const devList = { url: location.href, y: scrollY, href: link.href, slug: link.closest('li')?.dataset.slug };
    history.replaceState({ ...history.state, devList }, '');
    if (!internal || !rows) return;
    event.preventDefault();
    if (link.search === location.search) return;
    history.pushState(null, '', link.href);
    render();
    if (link.closest('.pager, .empty')) {
      heading.focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
  });
  window.addEventListener('popstate', () => { render(); restore(); });
  window.addEventListener('pageshow', event => { if (event.persisted) restore(); });

  async function load() {
    retry.disabled = true;
    try {
      const response = await fetch('/dev/records.json');
      if (!response.ok) throw new Error('索引读取失败');
      const data = await response.json();
      if (!Array.isArray(data) || Boolean(data.length) !== Boolean(template)) throw new Error('索引不匹配');
      rows = data;
      render();
      failure.hidden = true;
      restore();
    } catch {
      rows = undefined;
      failure.hidden = false;
    } finally {
      retry.disabled = false;
    }
  }
  retry.addEventListener('click', () => void load());
  void load();
}
