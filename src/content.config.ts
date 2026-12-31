import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';

const posts = defineCollection({
  loader: glob({
    base: './content',
    pattern: ['dev/**/*.md', 'life/**/*.md'],
    // 保留文件身份，让两篇同名文章都能进入短名称检查。
    generateId: ({ entry }) => entry,
  }),
  schema: z.object({
    slug: z.string().trim().min(1),
    title: z.string().trim().min(1),
    category: z.enum(['dev', 'life']),
    publishedAt: z.iso.datetime({ offset: true }),
    draft: z.boolean().default(true),
    project: z.string().trim().optional(),
  }),
});

export const collections = { posts };
