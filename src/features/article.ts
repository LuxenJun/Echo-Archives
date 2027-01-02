import { listUrl } from '../lib/content/dev';

function setupContents(root: HTMLElement, toc: HTMLElement) {
  const button = root.querySelector<HTMLButtonElement>('[aria-controls="article-toc"]')!;
  const mobile = matchMedia('(width < 768px)');
  function expand(open: boolean) {
    button.hidden = !mobile.matches;
    toc.hidden = mobile.matches && !open;
    button.setAttribute('aria-expanded', String(!toc.hidden));
  }
  expand(false);
  mobile.addEventListener('change', () => expand(false));
  button.addEventListener('click', () => expand(Boolean(toc.hidden)));
  root.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !event.defaultPrevented && mobile.matches && !toc.hidden) {
      expand(false);
      button.focus();
    }
  });

  const entries = Array.from(toc.querySelectorAll('a')).flatMap(link => {
    let id: string;
    try { id = decodeURIComponent(link.hash.slice(1)); }
    catch { id = link.hash.slice(1); }
    const heading = document.getElementById(id);
    if (!heading || !root.contains(heading)) return [];
    heading.tabIndex = -1;
    link.addEventListener('click', event => {
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      expand(false);
      heading.focus({ preventScroll: true });
      // 交给浏览器处理原生锚点与历史，重复点击相同锚点时也更新高亮。
      schedule();
    });
    return [{ link, heading }];
  });
  if (!entries.length) return;
  const aside = toc.closest('aside')!;
  let active: HTMLAnchorElement | undefined;
  let frame = 0;
  function update() {
    frame = 0;
    const offset = parseFloat(getComputedStyle(entries[0].heading).scrollMarginTop) + 2;
    const atEnd = scrollY > 0 && scrollY + innerHeight >= document.documentElement.scrollHeight - 2;
    let selected = entries[0];
    for (const entry of entries) {
      if (entry.heading.getBoundingClientRect().top <= offset) selected = entry;
      else break;
    }
    if (atEnd) {
      // 靠近文末的几个标题可能无法滚到顶栏下方，优先保留当前可见的锚点。
      selected = entries.find(({ heading }) => heading.matches(':target') &&
        heading.getBoundingClientRect().top >= offset - 4) ?? entries[entries.length - 1];
    }
    if (active === selected.link) return;
    active?.removeAttribute('aria-current');
    active = selected.link;
    active.setAttribute('aria-current', 'location');
    if (aside.scrollHeight > aside.clientHeight && aside.clientHeight) {
      const item = active.getBoundingClientRect();
      const bounds = aside.getBoundingClientRect();
      if (item.top < bounds.top) aside.scrollTop += item.top - bounds.top;
      else if (item.bottom > bounds.bottom) aside.scrollTop += item.bottom - bounds.bottom;
    }
  }
  function schedule() {
    if (!frame) frame = requestAnimationFrame(update);
  }
  window.addEventListener('scroll', schedule, { passive: true });
  window.addEventListener('resize', schedule);
  window.addEventListener('hashchange', schedule);
  window.addEventListener('pageshow', schedule);
  schedule();
}

function wrap(element: HTMLElement, className: string) {
  const box = document.createElement('div');
  box.className = className;
  element.before(box);
  box.append(element);
  return box;
}

function setupCode(pre: HTMLPreElement) {
  const code = pre.querySelector('code');
  if (!code) return;
  const box = wrap(pre, 'code-block');
  pre.tabIndex = 0;
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = '复制代码';
  const status = document.createElement('span');
  status.setAttribute('role', 'status');
  box.prepend(status, button);
  let timer: number | undefined;
  button.addEventListener('click', async () => {
    window.clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(code.textContent ?? '');
      status.textContent = '已复制';
    } catch {
      status.textContent = '复制失败，请手动复制';
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection?.removeAllRanges();
      selection?.addRange(range);
    }
    timer = window.setTimeout(() => { status.textContent = ''; }, 3500);
  });
}

export function setupArticle(root: HTMLElement) {
  if (document.referrer) {
    const source = new URL(document.referrer);
    if (source.origin === location.origin && ['/dev/', '/dev'].includes(source.pathname)) {
      const query = source.searchParams;
      const project = query.get('project') || (query.get('notes') === '1' ? '' : null);
      const page = Number(query.get('page'));
      for (const a of root.querySelectorAll<HTMLAnchorElement>('a[data-return]')) {
        a.href = listUrl(project, Number.isSafeInteger(page) ? page : 1);
      }
    }
  }
  root.querySelectorAll<HTMLPreElement>('.prose pre').forEach(setupCode);
  for (const table of root.querySelectorAll<HTMLTableElement>('.prose table')) {
    const box = wrap(table, 'table-scroll');
    box.tabIndex = 0;
    box.setAttribute('role', 'region');
    box.setAttribute('aria-label', table.caption?.innerText || '文章表格');
  }
  const toc = root.querySelector<HTMLElement>('#article-toc');
  if (toc) setupContents(root, toc);
}
