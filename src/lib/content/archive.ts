import type { CollectionEntry } from 'astro:content';

type Article = Pick<CollectionEntry<'posts'>, 'data'>;

// 已按首次发布时间排序。每类保留六篇，混排和分类视图共用同一条链接。
export function archiveRows(posts: Article[], year: number) {
  const count = { dev: 0, life: 0 };
  return posts.filter(({ data }) => ++count[data.category] <= 6).map(({ data }, index) => {
    const { title, category, slug, publishedAt } = data;
    const date = publishedAt.slice(0, 10);
    const display = date.startsWith(year + '-') ? date.slice(5) : date;
    return { title, category, slug, date, display: display.replaceAll('-', '.'), mixed: index < 6 };
  });
}
