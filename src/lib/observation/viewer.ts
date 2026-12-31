import * as THREE from 'three';
import { makeStation } from './station.js';
import samples from '../../assets/station-samples.bin?url';

export async function openViewer(canvas: HTMLCanvasElement, signal: AbortSignal) {
  const context = canvas.getContext('webgl2', { antialias: true });
  if (!context) throw new Error('WebGL 2');
  const response = await fetch(samples, { signal });
  if (!response.ok || !response.body) throw new Error('样本加载失败');
  const stream = response.body.pipeThrough(new DecompressionStream('gzip'));
  const data = new DataView(await new Response(stream).arrayBuffer());
  if (data.byteLength !== 250584 * 6) throw new Error('点位数据不完整');
  signal.throwIfAborted();

  // 2.5 B 保留山谷和机房的正面采样，天线与桥段由独立几何体代替。
  const positions: number[] = [], colors: number[] = [];
  for (let i = 0; i < data.byteLength; i += 6) {
    const x = data.getUint16(i, true) / 8, y = data.getUint16(i + 2, true) / 8;
    const k = data.getUint8(i + 5);
    if (k === 3 || k === 4 || (k === 5 && x > 640 && x < 740 && y > 680)) continue;
    const l = (data.getUint8(i + 4) / 255) ** 2;
    positions.push(x - 930, 526 - y, -1000);
    if (k === 5) colors.push(1, .54, .08);
    else colors.push(.21*l, .42*l, .59*l);
  }
  const model = makeStation();
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x091119);
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 4000);
  camera.position.z = 1800;
  const group = new THREE.Group();
  scene.add(group);

  function cloud(xyz: number[], rgb: number[]) {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(xyz, 3));
    geometry.setAttribute('color', new THREE.Float32BufferAttribute(rgb, 3));
    return new THREE.Points(geometry, new THREE.PointsMaterial({ vertexColors: true, sizeAttenuation: false }));
  }
  const ground = cloud(positions, colors);
  scene.add(ground);
  const xyz: number[] = [], rgb: number[] = [];
  for (let i = 0; i < model.points.length; i += 5) {
    const p = model.points;
    xyz.push(p[i]-930, 526-p[i+1], p[i+2]);
    const l = (p[i+3] / 200) ** 2;
    if (p[i+4] === 7) rgb.push(1, .6, .1);
    else rgb.push(.42*l, .79*l, l);
  }
  const body = cloud(xyz, rgb);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(model.faces, 3));
  geometry.scale(1, -1, 1).translate(-930, 526, 0);
  geometry.computeVertexNormals();
  const surface = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({
    color: 0x365466, side: THREE.DoubleSide, flatShading: true,
    polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 2,
  }));
  group.add(surface, body);
  const light = new THREE.DirectionalLight(0xe6f7ff, 2.4);
  light.position.set(-2, 4, 3);
  scene.add(light, new THREE.HemisphereLight(0xc5e7ff, 0x52677a, 1.3));
  const renderer = new THREE.WebGLRenderer({ canvas, context, antialias: true });
  signal.addEventListener('abort', () => {
    for (const object of [ground, body, surface]) {
      object.geometry.dispose();
      object.material.dispose();
    }
    renderer.dispose();
  }, { once: true });

  return (degrees: number, isolated: boolean, pins: HTMLElement[]) => {
    const width = canvas.clientWidth, height = canvas.clientHeight;
    if (!width || !height) return;
    const dpr = Math.min(devicePixelRatio, 2);
    if (canvas.width !== Math.floor(width*dpr) || canvas.height !== Math.floor(height*dpr)) {
      renderer.setPixelRatio(dpr);
      renderer.setSize(width, height, false);
    }
    const scale = Math.min(width/(isolated ? 1360 : 1536), height/1120);
    const cx = isolated ? 0 : -162;
    camera.left = cx - width/(2*scale);
    camera.right = cx + width/(2*scale);
    camera.top = height/(2*scale);
    camera.bottom = -camera.top;
    camera.updateProjectionMatrix();
    group.rotation.y = THREE.MathUtils.degToRad(degrees);
    ground.visible = !isolated;
    ground.material.size = Math.max(1, scale*1.6);
    body.material.size = Math.max(1.15, scale*2.1);
    renderer.render(scene, camera);
    // 支座和车体坐标与模型使用相同的旋转中心。
    const anchors = [[1123, 390, 36], [690, 715, 205]];
    pins.forEach((pin, i) => {
      const [x,y,z] = anchors[i];
      const p = new THREE.Vector3(x-930, 526-y, z).applyMatrix4(group.matrixWorld).project(camera);
      pin.style.left = (1+p.x)*50 + '%';
      pin.style.top = (1-p.y)*50 + '%';
    });
  };
}
