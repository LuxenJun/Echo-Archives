import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';

const source = {
  base: './content',
  generateId: ({ entry }: { entry: string }) => entry,
};

const posts = defineCollection({
  loader: glob({ ...source, pattern: ['dev/**/*.md', 'life/**/*.md'] }),
  schema: ({ image }) => z.object({
    slug: z.string().trim().min(1),
    title: z.string().trim().min(1),
    category: z.enum(['dev', 'life']),
    publishedAt: z.iso.datetime({ offset: true }),
    draft: z.boolean().default(true),
    project: z.string().trim().optional(),
    projectId: z.string().trim().regex(/^[\p{L}\p{N}_-]+$/u).optional(),
    summary: z.string().trim().optional(),
    cover: image().optional(),
    coverAlt: z.string().trim().optional(),
    coverCaption: z.string().trim().optional(),
    coverPosition: z.string().regex(/^(?:100|\d{1,2})% (?:100|\d{1,2})%$/).optional(),
    coverCredit: z.object({
      author: z.string().trim().min(1), source: z.url({ protocol: /^https?$/ }),
      license: z.string().trim().min(1), licenseUrl: z.url({ protocol: /^https?$/ }),
      changes: z.string().trim().optional(),
    }).optional(),
  }).refine(post => post.category !== 'life' || !post.cover || !!post.coverAlt, {
    message: '随笔封面图片必须填写 coverAlt',
  }),
});

const works = defineCollection({
  loader: glob({ ...source, pattern: 'works/**/*.md' }),
  schema: ({ image }) => z.object({
    slug: z.string().trim().min(1),
    title: z.string().trim().min(1),
    purpose: z.string().trim().min(1),
    summary: z.string().trim().min(1).optional(),
    updatedAt: z.iso.datetime({ offset: true }).optional(),
    featured: z.boolean().default(false),
    draft: z.boolean().default(true),
    cover: image().optional(),
    coverAlt: z.string().trim().optional(),
    coverKind: z.enum(['screenshot', 'design']).optional(),
    status: z.enum(['in-development', 'available', 'archived']).optional(),
  }).refine(work => !work.cover || !!work.coverAlt, { message: '封面图片必须填写 coverAlt' })
    .refine(work => !work.coverKind || !!work.cover, { message: '填写 coverKind 时必须提供封面图片' }),
});

export const collections = { posts, works };
