import type { CollectionEntry } from 'astro:content';

type Post = Pick<CollectionEntry<'posts'>, 'data' | 'filePath' | 'body'>;

export function publishedPosts<T extends Post>(posts: T[], now = Date.now()) {
  const sources = new Map<string, string>();
  const published: T[] = [];
  for (const post of posts) {
    const { data, filePath, body } = post;
    const source = filePath ?? data.slug;
    const previous = sources.get(data.slug);
    if (previous) throw new Error(`短名称 ${data.slug} 重复（${previous}、${source}）`);
    sources.set(data.slug, source);
    const time = Date.parse(data.publishedAt);
    if (!Number.isFinite(time)) throw new Error(`${source} 的发布时间无效`);
    if (data.draft !== false || time > now) continue;
    if (!body?.trim()) throw new Error(`${source} 缺少正文`);
    if (!/^[\p{L}\p{N}_-]+$/u.test(data.slug)) throw new Error(`${source} 的短名称无法用作文章路径`);
    published.push(post);
  }
  return published.sort(({ data: a }, { data: b }) =>
    Date.parse(b.publishedAt) - Date.parse(a.publishedAt) || (a.slug < b.slug ? -1 : 1));
}

export function projectName(post: Post['data']) {
  if (post.category === 'dev') return post.project || post.projectId;
}

export function latestPublished(posts: Post[], now = Date.now()) {
  const latest = publishedPosts(posts, now)[0]?.data;
  if (!latest) return;
  return {
    date: latest.publishedAt.slice(0, 10),
    category: latest.category,
    project: projectName(latest),
  };
}
