import type { CollectionEntry } from 'astro:content';
import { publishedPosts } from './latest';

type LifePost = Pick<CollectionEntry<'posts'>, 'data' | 'body' | 'filePath'>;

export const lifePageSize = 8;

export function lifeEntries<T extends LifePost>(posts: T[], now = Date.now()) {
  return publishedPosts(posts, now).filter(post => post.data.category === 'life');
}

export function lifePages(total: number) {
  return Math.max(1, Math.ceil(total / lifePageSize));
}

export function lifePageUrl(page: number) {
  return page <= 1 ? '/life/' : '/life/page/' + page + '/';
}

export function lifePageRows<T>(posts: T[], page: number) {
  const rows = posts.slice((page - 1) * lifePageSize, page * lifePageSize);
  return { featured: page === 1 ? rows.shift() : undefined, rows };
}

type LifeLink = { title: string; slug: string };
export interface LifeNeighbors { newer?: LifeLink; older?: LifeLink }

// 传入已按发布时间排序的公开文章。
export function lifeNeighbors(posts: LifePost[]): Map<string, LifeNeighbors> {
  const links = posts.filter(p => p.data.category === 'life').map(({ data }) => ({
    title: data.title, slug: data.slug,
  }));
  return new Map(links.map(({ slug }, i) => [slug, {
    newer: i ? links[i - 1] : undefined, older: links.at(i + 1),
  }]));
}
