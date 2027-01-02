import type { CollectionEntry } from 'astro:content';

type Work = CollectionEntry<'works'>;

export function publicWorks(works: Work[], now = Date.now()) {
  const ids = new Map<string, string>();
  const published: Work[] = [];
  let featuredSource: string | undefined;
  for (const work of works) {
    const { data, body, filePath } = work;
    const source = filePath ?? data.slug;
    const previous = ids.get(data.slug);
    if (previous) throw new Error(`短名称 ${data.slug} 重复（${previous}、${source}）`);
    ids.set(data.slug, source);
    if (!/^[\p{L}\p{N}_-]+$/u.test(data.slug)) throw new Error(`${source} 的短名称无法用作作品路径`);
    if (data.updatedAt && !Number.isFinite(Date.parse(data.updatedAt))) {
      throw new Error(`${source} 的更新时间无效`);
    }
    if (data.draft !== false || (data.updatedAt && Date.parse(data.updatedAt) > now)) continue;
    if (!body?.trim()) throw new Error(`${source} 缺少详情正文`);
    if (data.featured) {
      if (featuredSource) throw new Error(`推荐作品重复（${featuredSource}、${source}）`);
      featuredSource = source;
    }
    published.push(work);
  }
  return published.sort(({ data: a }, { data: b }) =>
    Number(b.featured) - Number(a.featured) ||
    (b.updatedAt ? Date.parse(b.updatedAt) : -Infinity) - (a.updatedAt ? Date.parse(a.updatedAt) : -Infinity) ||
    (a.slug < b.slug ? -1 : a.slug > b.slug ? 1 : 0));
}

export function featuredWork(works: Work[], now = Date.now()) {
  return publicWorks(works, now)[0];
}

export const worksPageSize = 6;

export function worksPages(count: number) {
  return Math.max(1, Math.ceil(count / worksPageSize));
}

export function worksPageRows<T>(works: T[], page: number) {
  return works.slice((page - 1) * worksPageSize, page * worksPageSize);
}

export function worksPageUrl(page: number) {
  return page <= 1 ? '/works/' : `/works/page/${page}/`;
}

export function worksQueryPage(raw: string, totalPages: number) {
  return /^\d+$/.test(raw) ? Math.max(1, Math.min(Number(raw), totalPages)) : 1;
}
