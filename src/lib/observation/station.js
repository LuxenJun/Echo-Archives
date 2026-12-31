// B 的局部简模。正交相机朝向 -Z，X 向右，Y 向下。单位与原画像素一致。
export function makeStation(){
  const points=[], faces=[], rim=[], rail=[]
  let seed=4929
  function rnd(){seed=(Math.imul(1664525,seed)+1013904223)>>>0;return seed/4294967296}
  const mix=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t)
  const length=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]))
  const plus=(a,b)=>a.map((v,i)=>v+b[i])
  function point(p,l,k=6){points.push(...p,l*(.54+rnd()*.46),k)}
  function beam(a,b,l=180,r=.9,k=6){
    const n=Math.ceil(length(a,b)*.78)
    for(let i=0;i<=n;i++)point(mix(a,b,i/n).map(v=>v+r*(rnd()-.5)),l,k)
  }
  function quad(a,b,c,d,l=112,density=.095){
    faces.push(...a,...b,...c,...a,...c,...d)
    const n=Math.round(length(a,b)*length(b,c)*density+rnd()-.5)
    for(let i=0;i<n;i++){
      const t=rnd()
      point(mix(mix(a,b,t),mix(d,c,t),rnd()),l)
    }
  }
  function box(o,u,v,w,l=115){
    for(const [x,y,z] of [[u,v,w],[v,w,u],[w,u,v]]){
      for(const base of [o,plus(o,z)]){
        quad(base,plus(base,x),plus(plus(base,x),y),plus(base,y),l)
        beam(base,plus(base,x),195)
        beam(base,plus(base,y),155)
      }
    }
  }
  // 投影椭圆由原画碟缘人工取样拟合，碟深、背架、桥宽为试验值。
  const tau=2*Math.PI, c=Math.cos(.618),s=Math.sin(.618),ratio=65.1/271.8,m=Math.sqrt(1-ratio*ratio)
  function dish(t,r,depth=69*(1-r*r)){
    const x=271.8*r*Math.cos(t), y=271.8*r*Math.sin(t)
    return [1043+c*x+s*(ratio*y+m*depth),233.4-s*x+c*(ratio*y+m*depth),m*y-ratio*depth]
  }
  for(let i=0;i<120;i++){
    const a=tau*i/120,b=tau*(i+1)/120
    rim.push(dish(a,1))
    for(let j=0;j<16;j++){
      const r=j/16,q=(j+1)/16
      const p=dish(a,q),t=dish(b,q)
      quad(dish(a,r),p,t,dish(b,r),89+17*Math.cos(3*a),.078)
      if(j===15||j%4===3)beam(p,t,j===15?252:144)
      if(i%5===0)beam(dish(a,r),p,152)
    }
    if(i%4)continue
    const end=a+tau/30
    for(const [r,z] of [[1,11],[.79,63],[.44,118],[.17,138]]){
      const bottom=dish(a,r,z),next=dish(end,r,z)
      beam(bottom,next,220,2)
      beam(bottom,dish(a,r),151)
      if(r===.17)continue
      const [q,w]=r===1?[.79,63]:r===.79?[.44,118]:[.17,138]
      beam(bottom,dish(a,q,w),180,2)
      beam(next,dish(a,q,w),145)
    }
  }
  const feed=dish(0,0,-102)
  for(let i=0;i<4;i++){
    const t=tau*i/4+.25
    for(const d of [-.045,.045])beam(feed,dish(t+d,.67),244,2.4)
  }
  // 接收器和中央筒，沿碟面轴线布置。
  for(const [start,end,r] of [[-117,-90,.056],[12,71,.085]]){
    for(let i=0;i<28;i++){
      const a=tau*i/28,b=tau*(i+1)/28
      quad(dish(a,r,start),dish(b,r,start),dish(b,r,end),dish(a,r,end),168,.22)
      for(const z of [start,end])beam(dish(a,r,z),dish(b,r,z),250)
    }
  }
  box([1080,345,-70],[90,0,0],[0,105,0],[0,0,106])
  for(const z of [-55,15])beam([1123,415,z],dish(0,0,122),202,5)
  for(const z of [-52,50]){
    for(const x of [1092,1144,1202]){
      beam([x,327,z],[x-36,449,z],220,4)
      beam([x,327,z],[x+19,449,z],164,2)
    }
    for(const y of [328,357,395,430,449])beam([1076,y,z],[1225,y,z],192,2)
  }
  box([1176,303,-52],[56,0,0],[0,39,0],[0,0,104],123)
  // 桥面、工字梁和下弦斜撑。按原画上可见的桥面标高配准。
  const deck=(x,h=0,z=0)=>[x,705-.163*(x-900)+h+.19*z,90-(x-900)*.46+z]
  for(let x=385;x<=1120;x+=5)rail.push(deck(x,0,27))
  const along=[735,-735*.163,-735*.46]
  box(deck(385,0,-27),along,[0,15,0],[0,54*.19,54],92)
  for(const z of [-27,27]){
    for(const h of [-14,0,17,71])beam(deck(385,h,z),deck(1120,h,z),198,2)
    for(let i=0;i<30;i++){
      const x=385+i*24.5,next=x+24.5
      beam(deck(x,-14,z),deck(x,0,z),200)
      beam(deck(x,i%2?71:17,z),deck(next,i%2?17:71,z),159,3)
      if(i%2===0)beam(deck(x,17,z),deck(x,71,z),156)
    }
  }
  for(const x of [542,793,987])box(deck(x,71,-26),[36,-6,-16],[0,215,0],[0,10,52],77)
  box(deck(650,-44,-18),[80,-13,-37],[0,43,0],[0,7,36],132)
  for(let i=0;i<4;i++)box(deck(657+i*18,-40,19),[12,-2,-5],[0,12,0],[0,0,1],182)
  for(const x of [654,669]){
    const z=deck(x,0,22)[2]
    for(let dy=-1;dy<=1;dy++)beam([x-2,721+dy,z+1],[x+2,721+dy,z+1],270,.4,7)
  }
  return {points:new Float32Array(points),faces:new Float32Array(faces),rim,rail}
}
