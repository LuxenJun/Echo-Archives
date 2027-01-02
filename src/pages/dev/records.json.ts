import { getCollection } from 'astro:content';
import { devIndex } from '../../lib/content/devIndex';

export async function GET() {
  return Response.json(devIndex(await getCollection('posts'), await getCollection('works')));
}
