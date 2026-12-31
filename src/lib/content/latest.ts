import type { CollectionEntry } from 'astro:content';

type Post = Pick<CollectionEntry<'posts'>, 'data' | 'filePath' | 'body'>;

export function latestPublished(posts: Post[], now = Date.now()) {
  const sources = new Map<string, string>();
  let latest: Post['data'] | undefined;
  let newestTime = -Infinity;
  for (const { data, filePath, body } of posts) {
    const source = filePath ?? data.slug;
    const previous = sources.get(data.slug);
    if (previous) throw new Error(`短名称 ${data.slug} 重复（${previous}、${source}）`);
    sources.set(data.slug, source);
    const time = Date.parse(data.publishedAt);
    if (!Number.isFinite(time)) throw new Error(`${source} 的发布时间无效`);
    if (data.draft !== false || time > now) continue;
    if (!body?.trim()) throw new Error(`${source} 缺少正文`);
    if (!latest || time > newestTime || (time === newestTime && data.slug < latest.slug)) {
      latest = data;
      newestTime = time;
    }
  }
  if (!latest) return;
  return {
    date: latest.publishedAt.slice(0, 10),
    category: latest.category,
    project: latest.category === 'dev' ? latest.project : undefined,
  };
}
