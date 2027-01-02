import sampleUrl from '../assets/station-samples.bin?url';

const width = 1536, height = 1024;

export async function loadScan(signal: AbortSignal) {
  const response = await fetch(sampleUrl, { signal });
  if (!response.ok || !response.body) throw new Error('点位请求失败');
  const stream = response.body.pipeThrough(new DecompressionStream('gzip'));
  const points = new DataView(await new Response(stream).arrayBuffer());
  signal.throwIfAborted();
  if (points.byteLength !== 250584 * 6) throw new Error('点位数据不完整');

  // 按扫描到达时间分桶，已汇聚的点由静态图层接管，逐帧只计算前沿。
  const groups = Array.from({ length: 3 }, () => document.createElement('canvas'));
  const layers = groups.map(canvas => {
    canvas.width = width;
    canvas.height = height;
    return canvas.getContext('2d')!;
  });
  const buckets = Array.from({ length: 100 }, () => [] as number[]);
  const palette = Array.from({ length: 32 }, (_, i) =>
    `rgb(${14+i*5},${30+i*6},${43+i*6.8})`);
  for (let i = 0; i < points.byteLength; i += 6) {
    const x = points.getUint16(i,true)/8, y = points.getUint16(i+2,true)/8;
    const kind = points.getUint8(i+5), level = points.getUint8(i+4) >> 3;
    const group = kind === 0 ? 2 : kind === 4 || kind === 2 || y > 670 ? 1 : 0;
    const ctx = layers[group];
    const size = kind === 5 ? 2 : 1 + level/40;
    ctx.fillStyle = kind === 5 ? '#ffcb59' : palette[level];
    ctx.fillRect(x-size/2, y-size/2, size, size);
    if (i % 24 === 0 || kind === 5) {
      const time = Math.floor(group*19 + 39*x/width);
      buckets[time].push(x, y, kind === 5 ? 1 : 0, Math.sin(i)*51, Math.cos(i*7)*28);
    }
  }
  return { groups, buckets };
}

export function scanFrame(ctx: CanvasRenderingContext2D, data: Awaited<ReturnType<typeof loadScan>>,
                          photo: HTMLImageElement, progress: number) {
  const t = progress * 100;
  ctx.fillStyle = '#09121c';
  ctx.fillRect(0,0,width,height);
  ctx.globalAlpha = Math.max(0, 1-t/48);
  ctx.drawImage(photo,0,0,width,height);
  ctx.globalAlpha = 1;
  data.groups.forEach((layer, index) => {
    const edge = (t-index*19-9)*width/39;
    const w = Math.min(width, Math.max(0, edge));
    if (w) ctx.drawImage(layer,0,0,w,height,0,0,w,height);
    if (edge > 0 && edge < width && index === 0) {
      const beam = ctx.createLinearGradient(edge-48,0,edge+3,0);
      beam.addColorStop(0,'#89d7ff00');
      beam.addColorStop(.96,'#89d7ff33');
      beam.addColorStop(1,'#cff2ff99');
      ctx.fillStyle = beam;
      ctx.fillRect(edge-48,0,51,height);
    }
  });
  for (let i = Math.max(0,Math.floor(t)-9); i <= Math.floor(t) && i < 100; i++) {
    const bucket = data.buckets[i];
    const phase = Math.min(1,(t-i)/10);
    const spread = (1-phase)**2;
    ctx.globalAlpha = Math.sin(Math.PI*phase)*.84;
    for (let j=0; j<bucket.length; j+=5) {
      ctx.fillStyle = bucket[j+2] ? '#ffcb59' : '#c0ebff';
      ctx.fillRect(bucket[j]+spread*bucket[j+3],bucket[j+1]+spread*bucket[j+4],1.6,1.6);
    }
  }
  ctx.globalAlpha = 1;
  // 底层保留已验收的点云静帧，最后一段消除采样绘制与静帧的微小色差。
  ctx.canvas.style.opacity = String(Math.min(1,(100-t)/14));
}
