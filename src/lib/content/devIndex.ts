import type { CollectionEntry } from 'astro:content';
import { projectName, publishedPosts } from './latest';
import { publicWorks } from './works';
import type { DevRow } from './dev';

// 从 Astro 渲染后的段落提取纯文本，跳过示例代码和图片。
export function excerpt(html = '') {
  const entities: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };
  const prose = html.replace(/<!--[\s\S]*?-->|<(pre|script|style|code)\b[^>]*>[\s\S]*?<\/\1>/gi, ' ');
  for (const [, paragraph] of prose.matchAll(/<p(?:\s[^>]*)?>([\s\S]*?)<\/p>/gi)) {
    const text = paragraph.replace(/<br\s*\/?>/gi, ' ').replace(/<(?:[^>"']|"[^"]*"|'[^']*')*>/g, '')
      .replace(/&([a-z]+|#x[\da-f]+|#\d+);/gi, (full, entity: string) => {
        if (entity[0] !== '#') return Object.hasOwn(entities, entity) ? entities[entity] : full;
        const point = Number(entity.slice(1).replace(/^x/i, '0x'));
        return point <= 0x10ffff ? String.fromCodePoint(point) : full;
      }).replace(/\s+/g, ' ').trim();
    if (text) return Array.from(text).slice(0, 140).join('');
  }
  return '';
}

type Post = Pick<CollectionEntry<'posts'>, 'data' | 'body' | 'filePath' | 'rendered'>;

export function devIndex(posts: Post[], works: CollectionEntry<'works'>[], now = Date.now()): DevRow[] {
  const names = new Map(publicWorks(works, now).map(({ data }) => [data.slug, data.title]));
  const labels = new Map<string, string>();
  const records = publishedPosts(posts, now).filter(post => post.data.category === 'dev');
  const identified = records.map(post => {
    const { project, projectId } = post.data;
    const id = projectId ?? project?.toLowerCase() ?? '';
    if (id && project && !labels.has(id)) labels.set(id, project);
    return { post, id };
  });
  return identified.map(({ post: { data, rendered }, id }) => {
    const work = names.get(id);
    return {
      slug: data.slug, title: data.title, date: data.publishedAt.slice(0, 10),
      summary: data.summary || excerpt(rendered?.html), projectId: id,
      label: work ?? labels.get(id) ?? projectName(data) ?? '独立笔记',
      ...(work && { work: '/works/' + encodeURIComponent(id) }),
    };
  });
}
