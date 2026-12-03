/* physics-kit: dependency-free semantic physics diagram renderer. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.PhysicsKit = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';
  const COLORS = {
    ink: '#243247', muted: '#718096', blue: '#2f73c8', paleBlue: '#e8f2ff',
    red: '#d94c4c', green: '#2c9674', wire: '#384b61', paper: '#ffffff',
    metal: '#cbd5e1', wood: '#d6a66b', block: '#76a7e8', ray: '#de7b36'
  };
  const COMMON = ['center', 'left', 'right', 'top', 'bottom'];
  const MANIFEST = {
    name: 'physics-kit', version: '1.1.0', coordinateSystem: 'SVG: origin top-left; x rightward; y downward; angles in degrees',
    units: { distance: 'SVG user units (normally interpreted as px)', angle: 'degrees', mass: 'display-only unless a scene solver uses it' },
    components: [
      { id:'ground', category:'environment', label:'地面', params:{length:{type:'number',default:720,min:80,max:1600},hatch:{type:'boolean',default:true}}, anchors:['center','left','right','top','bottom'], defaultSize:[720,24], z:2, render:'drawGround' },
      { id:'ceiling', category:'environment', label:'天花板/支架', params:{length:{type:'number',default:620,min:80,max:1600},thickness:{type:'number',default:8,min:2,max:30}}, anchors:['center','left','right','top','bottom','pointAt'], defaultSize:[620,8], z:2, render:'drawCeiling' },
      { id:'wall', category:'environment', label:'墙', params:{height:{type:'number',default:360,min:50,max:1200},thickness:{type:'number',default:10,min:2,max:40}}, anchors:['center','left','right','top','bottom'], defaultSize:[10,360], z:2, render:'drawWall' },
      { id:'incline', category:'mechanics', label:'斜面', params:{length:{type:'number',default:470,min:80,max:1000},angle:{type:'number',default:28,min:0,max:70},thickness:{type:'number',default:24,min:4,max:80}}, anchors:['base','top','center','left','right','bottom','surfaceAt'], defaultSize:[470,230], z:10, render:'drawIncline' },
      { id:'block', category:'mechanics', label:'物块', params:{width:{type:'number',default:64,min:16,max:180},height:{type:'number',default:48,min:16,max:160},mass:{type:'number',default:2,min:0,max:1000},angle:{type:'number',default:0,min:-90,max:90},label:{type:'string',default:''}}, anchors:['center','left','right','top','bottom','topLeft','topRight','bottomLeft','bottomRight'], defaultSize:[64,48], z:30, render:'drawBlock' },
      { id:'ball', category:'mechanics', label:'小球', params:{radius:{type:'number',default:22,min:6,max:80},label:{type:'string',default:''}}, anchors:['center','left','right','top','bottom'], defaultSize:[44,44], z:30, render:'drawBall' },
      { id:'pulley', category:'mechanics', label:'滑轮', params:{radius:{type:'number',default:40,min:10,max:80},fixed:{type:'boolean',default:true},rimWidth:{type:'number',default:5,min:1,max:12}}, anchors:['center','left','right','top','bottom','axle','mount','topTangent','bottomTangent','leftTangent','rightTangent'], defaultSize:[80,80], z:24, render:'drawPulley' },
      { id:'rope', category:'mechanics', label:'绳子', params:{strokeWidth:{type:'number',default:3,min:1,max:8},color:{type:'string',default:'#384b61'}}, anchors:['start','end'], defaultSize:[100,2], z:8, render:'drawRope' },
      { id:'spring', category:'mechanics', label:'弹簧', params:{length:{type:'number',default:100,min:30,max:280},coils:{type:'number',default:8,min:3,max:20},amplitude:{type:'number',default:10,min:3,max:24},orientation:{type:'string',default:'vertical'}}, anchors:['center','left','right','top','bottom','start','end'], defaultSize:[24,100], z:12, render:'drawSpring' },
      { id:'force-arrow', category:'annotation', label:'力箭头', params:{dx:{type:'number',default:0,min:-300,max:300},dy:{type:'number',default:-70,min:-300,max:300},label:{type:'string',default:'F'},color:{type:'string',default:'#d94c4c'}}, anchors:['start','end','center'], defaultSize:[10,70], z:45, render:'drawForceArrow' },
      { id:'dimension', category:'annotation', label:'尺寸标注', params:{dx:{type:'number',default:120,min:-600,max:600},dy:{type:'number',default:0,min:-600,max:600},label:{type:'string',default:'d'}}, anchors:['start','end','center'], defaultSize:[120,20], z:44, render:'drawDimension' },
      { id:'angle-arc', category:'annotation', label:'角度弧', params:{radius:{type:'number',default:34,min:8,max:100},startAngle:{type:'number',default:0,min:-360,max:360},endAngle:{type:'number',default:30,min:-360,max:360},label:{type:'string',default:'θ'}}, anchors:['center','start','end'], defaultSize:[70,70], z:44, render:'drawAngleArc' },
      { id:'battery', category:'electricity', label:'电池', params:{length:{type:'number',default:54,min:24,max:120},orientation:{type:'string',default:'vertical'},label:{type:'string',default:''}}, anchors:['center','left','right','top','bottom','positive','negative','terminal1','terminal2'], defaultSize:[26,54], z:30, render:'drawBattery' },
      { id:'resistor', category:'electricity', label:'电阻', params:{length:{type:'number',default:64,min:28,max:140},height:{type:'number',default:22,min:10,max:45},orientation:{type:'string',default:'horizontal'},label:{type:'string',default:'R'}}, anchors:['center','left','right','top','bottom','terminal1','terminal2'], defaultSize:[64,22], z:30, render:'drawResistor' },
      { id:'lamp', category:'electricity', label:'小灯泡', params:{radius:{type:'number',default:20,min:8,max:45},orientation:{type:'string',default:'horizontal'},label:{type:'string',default:''}}, anchors:['center','left','right','top','bottom','terminal1','terminal2'], defaultSize:[40,40], z:30, render:'drawLamp' },
      { id:'switch', category:'electricity', label:'开关', params:{length:{type:'number',default:52,min:24,max:110},closed:{type:'boolean',default:false},orientation:{type:'string',default:'horizontal'},label:{type:'string',default:'S'}}, anchors:['center','left','right','top','bottom','terminal1','terminal2'], defaultSize:[52,24], z:30, render:'drawSwitch' },
      { id:'lens', category:'optics', label:'凸透镜', params:{height:{type:'number',default:150,min:45,max:280},bulge:{type:'number',default:24,min:8,max:55},focalLength:{type:'number',default:70,min:20,max:240}}, anchors:['center','left','right','top','bottom','focusLeft','focusRight','opticalCenter'], defaultSize:[48,150], z:25, render:'drawLens' },
      { id:'mirror', category:'optics', label:'平面镜', params:{height:{type:'number',default:140,min:40,max:280},hatchSide:{type:'string',default:'right'}}, anchors:['center','left','right','top','bottom'], defaultSize:[12,140], z:25, render:'drawMirror' },
      { id:'ray', category:'optics', label:'光线', params:{x2:{type:'number',default:100,min:-1000,max:1000},y2:{type:'number',default:0,min:-1000,max:1000},color:{type:'string',default:'#de7b36'},dashed:{type:'boolean',default:false}}, anchors:['start','end','center'], defaultSize:[100,2], z:6, render:'drawRay' },
      { id:'text', category:'annotation', label:'文字', params:{text:{type:'string',default:'标签'},fontSize:{type:'number',default:18,min:8,max:48},color:{type:'string',default:'#243247'},anchor:{type:'string',default:'middle'}}, anchors:['center','left','right','top','bottom'], defaultSize:[80,24], z:50, render:'drawText' },
      { id:'object-arrow', category:'optics', label:'物/像箭头', params:{height:{type:'number',default:80,min:15,max:180},inverted:{type:'boolean',default:false},label:{type:'string',default:''},color:{type:'string',default:'#2f73c8'}}, anchors:['base','tip','center','left','right','top','bottom'], defaultSize:[4,80], z:30, render:'drawObjectArrow' },
      { id:'screen', category:'optics', label:'光屏', params:{height:{type:'number',default:130,min:40,max:260}}, anchors:['center','left','right','top','bottom'], defaultSize:[8,130], z:24, render:'drawScreen' }
    ]
  };

  // Expanded reusable SVG primitives for common middle-school physics contexts.
  const EXTRA_DEFS = [
    ['lever','mechanics','杠杆/杆',260,24,['leftEnd','rightEnd','midpoint']],
    ['pivot','mechanics','支点/支架',52,48,['apex','baseLeft','baseRight']],
    ['person','mechanics','人体模型',86,138,['head','shoulder','hip','hand','leftFoot','rightFoot']],
    ['wheel','mechanics','轮/轮轴',92,92,['axle','rimLeft','rimRight']],
    ['car','mechanics','汽车/车辆',156,78,['front','rear','wheelFront','wheelRear']],
    ['boat','mechanics','船/轮船',170,94,['bow','stern','waterline']],
    ['balloon','mechanics','热气球/飞艇',110,160,['envelope','basket']],
    ['submarine','mechanics','潜水艇',170,78,['bow','stern','top']],
    ['vessel','fluids','液体容器',110,136,['rimLeft','rimRight','liquidSurface','bottom']],
    ['u-tube','fluids','U 形管/连通器',150,130,['leftMouth','rightMouth','leftLevel','rightLevel','bottom']],
    ['teapot','fluids','茶壶/虹吸杯',150,105,['spout','mouth','liquidSurface']],
    ['pipe','fluids','管道/水路',170,38,['inlet','outlet']],
    ['valve','fluids','阀门',90,58,['inlet','outlet','handle']],
    ['piston','fluids','活塞/气缸',110,130,['rodTop','pistonHead','chamber']],
    ['pump','fluids','抽水机',120,150,['handle','inlet','outlet']],
    ['suction-cup','fluids','吸盘挂钩',100,110,['wallContact','hook']],
    ['manometer','fluids','U 形压强计',130,132,['probe','leftLevel','rightLevel']],
    ['hydrometer','fluids','密度计',76,140,['tip','bulb','stemTop']],
    ['meter','electricity','指针仪表',88,88,['terminal1','terminal2','needleTip']],
    ['rheostat','electricity','滑动变阻器',150,62,['terminal1','terminal2','slider']],
    ['relay','electricity','电磁继电器',150,100,['coil1','coil2','contact1','contact2']],
    ['electromagnet','electricity','电磁铁',132,84,['north','south','terminal1','terminal2']],
    ['magnet','electricity','磁体/N-S 极',128,62,['north','south']],
    ['motor','electricity','电动机',110,100,['terminal1','terminal2','shaft']],
    ['generator','electricity','发电机',116,112,['terminal1','terminal2','shaft']],
    ['speaker','electricity','扬声器',124,96,['coil','cone']],
    ['microphone','electricity','动圈式话筒',94,116,['diaphragm','coil']],
    ['bell','electricity','电铃',112,90,['coil','striker']],
    ['outlet','electricity','三孔插座',90,100,['live','neutral','earth']],
    ['breaker','electricity','空气开关/漏保',112,92,['input','output','toggle']],
    ['plug','electricity','三脚插头',92,100,['live','neutral','earth','cable']],
    ['eye','optics','眼睛',128,76,['opticalCenter','retina','front']],
    ['prism','optics','三棱镜',108,92,['apex','leftBase','rightBase']],
    ['aperture','optics','小孔/光阑',90,130,['hole','leftFace','rightFace']],
    ['camera','optics','照相机/投影仪',142,98,['lens','imagePlane','objectSide']],
    ['thermometer','thermal','温度计',52,142,['bulb','top','mercuryTop']],
    ['beaker','lab','烧杯',100,120,['rimLeft','rimRight','liquidSurface','bottom']],
    ['burner','lab','酒精灯/加热器',82,116,['flameTip','wick','base']],
    ['ice','thermal','冰块',84,76,['top','bottom']],
    ['steam','thermal','蒸汽/白气',96,95,['source','top']],
    ['flame','thermal','火焰',66,94,['tip','base']],
    ['waveform','sound','示波器波形',190,112,['origin','peak','trough']],
    ['wave','sound','声波/波形',180,78,['start','end','crest']],
    ['ruler','lab','刻度尺',190,44,['start','end','midpoint']],
    ['stopwatch','lab','秒表',90,100,['button','center']],
    ['balance','lab','托盘天平',160,126,['beamCenter','leftPan','rightPan']],
    ['spring-scale','lab','弹簧测力计',76,150,['hook','topRing','pointer']],
    ['tripod','lab','铁架台/支架',112,150,['base','rodTop','clamp']],
    ['graduated-cylinder','lab','量筒',72,144,['rim','liquidSurface','bottom']],
    ['calorimeter','lab','量热杯/保温杯',100,124,['rim','liquidSurface','bottom']],
    ['engine-cylinder','thermal','内燃机气缸',104,136,['piston','sparkPlug','chamber']],
    ['turbine','energy','涡轮/叶轮',118,118,['shaft','rim']],
    ['solar-panel','energy','太阳能板',148,92,['terminal1','terminal2','center']],
    ['water-wheel','energy','水车',124,124,['axle','rim','paddleTop']],
    ['gear','mechanics','齿轮',112,112,['axle','toothTop']],
    ['flow-box','energy','能量转化模块',130,72,['input','output']],
    ['wind-turbine','energy','风力发电机',120,154,['hub','base']],
    ['safety-belt','mechanics','安全带/座椅',118,138,['shoulder','hip','anchor']],
    ['retort-stand','lab','铁架台夹具',108,160,['clamp','base','rodTop']],
    ['spring-block','mechanics','弹簧连接物块',142,98,['springEnd','blockCenter']],
    ['fan','energy','风扇/螺旋桨',110,110,['hub','bladeTip']],
    ['headrest','mechanics','汽车头枕',92,110,['contact','mount']],
    ['lamp-house','electricity','灯泡实物结构',90,100,['terminal1','terminal2','filament']]
  ].map(([id,category,label,w,h,anchors])=>{
    const params={
      width:{type:'number',default:w,min:18,max:420},
      height:{type:'number',default:h,min:18,max:420},
      label:{type:'string',default:''}
    };
    if(id==='lever'){params.length={type:'number',default:240,min:40,max:500};params.thickness={type:'number',default:10,min:3,max:35};params.angle={type:'number',default:0,min:-90,max:90};}
    if(id==='person')params.pose={type:'string',default:'standing',enum:['standing','walk','sit-up','head-tilt']};
    if(['vessel','u-tube','teapot','manometer','beaker','graduated-cylinder','calorimeter'].includes(id))params.level={type:'number',default:0.55,min:0,max:1};
    if(id==='u-tube'||id==='manometer')params.diff={type:'number',default:id==='manometer'?14:0,min:-80,max:80};
    if(id==='breaker'||id==='engine-cylinder')params.state={type:'string',default:'normal'};
    if(id==='waveform'||id==='wave'){params.amplitude={type:'number',default:22,min:2,max:50};params.frequency={type:'number',default:2,min:1,max:8};}
    return {id,category,label,params,anchors:['center','left','right','top','bottom',...anchors],defaultSize:[w,h],z:28,render:'draw'+id.split(/[-]/).map(s=>s[0].toUpperCase()+s.slice(1)).join('')};
  });
  MANIFEST.components.push(...EXTRA_DEFS);
  const META = Object.fromEntries(MANIFEST.components.map(c => [c.id, c]));

  const n = (v, d=0) => Number.isFinite(Number(v)) ? Number(v) : d;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
  const fmt = v => Number(n(v).toFixed(2));
  const pt = (x,y) => [fmt(x),fmt(y)];
  const rotatePoint = (p, ox, oy, deg) => {
    const a = n(deg) * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), dx=p[0]-ox, dy=p[1]-oy;
    return pt(ox + dx*c - dy*s, oy + dx*s + dy*c);
  };
  const rotateVector = (dx,dy,deg) => {
    const a=n(deg)*Math.PI/180,c=Math.cos(a),s=Math.sin(a); return pt(dx*c-dy*s,dx*s+dy*c);
  };
  function commonAnchors(x,y,w,h) { return {center:pt(x,y),left:pt(x-w/2,y),right:pt(x+w/2,y),top:pt(x,y-h/2),bottom:pt(x,y+h/2)}; }
  function anchorsRect(x,y,w,h,angle=0) {
    const local = {center:[x,y],left:[x-w/2,y],right:[x+w/2,y],top:[x,y-h/2],bottom:[x,y+h/2],topLeft:[x-w/2,y-h/2],topRight:[x+w/2,y-h/2],bottomLeft:[x-w/2,y+h/2],bottomRight:[x+w/2,y+h/2]};
    const out={}; for(const [k,v] of Object.entries(local)) out[k]=rotatePoint(v,x,y,angle); return out;
  }
  function baseResult(svg, anchors, bounds) { return {svg, anchors, bounds:bounds||null}; }
  function drawCeiling({x=0,y=0,length=620,thickness=8}) {
    x=n(x); y=n(y); length=n(length,620); thickness=n(thickness,8); const l=x-length/2,r=x+length/2;
    const hatches=Array.from({length:Math.max(4,Math.floor(length/22))},(_,i)=>{const xx=l+i*length/Math.max(4,Math.floor(length/22)-1);return `<path d="M ${fmt(xx)} ${fmt(y)} l -8 9"/>`;}).join('');
    const a={center:pt(x,y),left:pt(l,y),right:pt(r,y),top:pt(x,y-thickness/2),bottom:pt(x,y+thickness/2),pointAt:pt(x,y)};
    return baseResult(`<g class="component ceiling" stroke="${COLORS.ink}" stroke-width="2" stroke-linecap="round"><line x1="${fmt(l)}" y1="${fmt(y)}" x2="${fmt(r)}" y2="${fmt(y)}"/><g stroke="${COLORS.muted}" stroke-width="1.2">${hatches}</g></g>`,a,{x:l,y:y-2,width:length,height:12});
  }
  function drawGround({x=0,y=0,length=720,hatch=true}) {
    x=n(x);y=n(y);length=n(length,720);const l=x-length/2,r=x+length/2;
    let hs=''; if(hatch){for(let xx=l;xx<r;xx+=16)hs+=`<path d="M ${fmt(xx)} ${fmt(y)} l -9 10"/>`;}
    return baseResult(`<g class="component ground" stroke="${COLORS.ink}" stroke-width="2" stroke-linecap="round"><line x1="${fmt(l)}" y1="${fmt(y)}" x2="${fmt(r)}" y2="${fmt(y)}"/><g stroke="${COLORS.muted}" stroke-width="1.1">${hs}</g></g>`,{center:pt(x,y),left:pt(l,y),right:pt(r,y),top:pt(x,y),bottom:pt(x,y+10)},{x:l,y:y-2,width:length,height:12});
  }
  function drawWall({x=0,y=0,height=360,thickness=10}) {
    x=n(x);y=n(y);height=n(height,360);thickness=n(thickness,10);const t=y-height/2,b=y+height/2;
    let hs='';for(let yy=t;yy<b;yy+=16)hs+=`<path d="M ${fmt(x)} ${fmt(yy)} l ${thickness} -8"/>`;
    return baseResult(`<g class="component wall" stroke="${COLORS.ink}" stroke-width="2" stroke-linecap="round"><line x1="${fmt(x)}" y1="${fmt(t)}" x2="${fmt(x)}" y2="${fmt(b)}"/><g stroke="${COLORS.muted}" stroke-width="1.1">${hs}</g></g>`,{center:pt(x,y),left:pt(x-thickness/2,y),right:pt(x+thickness/2,y),top:pt(x,t),bottom:pt(x,b)},{x:x-thickness,y:t,width:thickness+10,height:height});
  }
  function drawPulley({x=0,y=0,radius=40,fixed=true,rimWidth=5}) {
    x=n(x);y=n(y);const r=n(radius,40),rw=n(rimWidth,5);
    const bracket=fixed?`<path d="M ${fmt(x-r*.28)} ${fmt(y-r-12)} L ${fmt(x-r*.28)} ${fmt(y-r-3)} L ${fmt(x+r*.28)} ${fmt(y-r-3)} L ${fmt(x+r*.28)} ${fmt(y-r-12)}" fill="none" stroke="${COLORS.ink}" stroke-width="2.4" stroke-linejoin="round"/><line x1="${fmt(x-r*.42)}" y1="${fmt(y-r-12)}" x2="${fmt(x+r*.42)}" y2="${fmt(y-r-12)}" stroke="${COLORS.ink}" stroke-width="2.4"/>`:'';
    const a={center:pt(x,y),left:pt(x-r,y),right:pt(x+r,y),top:pt(x,y-r),bottom:pt(x,y+r),axle:pt(x,y),mount:pt(x,y-r-12),topTangent:pt(x,y-r),bottomTangent:pt(x,y+r),leftTangent:pt(x-r,y),rightTangent:pt(x+r,y)};
    return baseResult(`<g class="component pulley">${bracket}<circle cx="${fmt(x)}" cy="${fmt(y)}" r="${fmt(r)}" fill="#f8fafc" stroke="${COLORS.ink}" stroke-width="${fmt(rw)}"/><circle cx="${fmt(x)}" cy="${fmt(y)}" r="${fmt(r*.72)}" fill="none" stroke="#9aa8b8" stroke-width="1.5"/><circle cx="${fmt(x)}" cy="${fmt(y)}" r="${fmt(r*.19)}" fill="${COLORS.metal}" stroke="${COLORS.ink}" stroke-width="1.5"/><circle cx="${fmt(x)}" cy="${fmt(y)}" r="2.4" fill="${COLORS.ink}"/></g>`,a,{x:x-r,y:y-r-16,width:2*r,height:2*r+16});
  }
  function drawBlock({x=0,y=0,width=64,height=48,mass=2,angle=0,label='',fill=COLORS.block}) {
    x=n(x);y=n(y);const w=n(width,64),h=n(height,48),a=n(angle,0);const labels=label||((mass!==undefined&&mass!==null&&mass!==''&&mass!==' ')?`${mass} kg`:'');
    const lbl=labels?`<text x="${fmt(x)}" y="${fmt(y+5)}" text-anchor="middle" font-size="13" font-weight="600" fill="#17365d">${esc(labels)}</text>`:'';
    return baseResult(`<g class="component block" transform="rotate(${fmt(a)} ${fmt(x)} ${fmt(y)})"><rect x="${fmt(x-w/2)}" y="${fmt(y-h/2)}" width="${fmt(w)}" height="${fmt(h)}" rx="3" fill="${esc(fill)}" stroke="${COLORS.ink}" stroke-width="2"/><path d="M ${fmt(x-w/2+4)} ${fmt(y-h/2+5)} H ${fmt(x+w/2-4)}" stroke="#ffffff" stroke-opacity=".65" stroke-width="2"/>${lbl}</g>`,anchorsRect(x,y,w,h,a),{x:x-w/2,y:y-h/2,width:w,height:h});
  }
  function drawBall({x=0,y=0,radius=22,label=''}) {
    x=n(x);y=n(y);const r=n(radius,22);const txt=label?`<text x="${fmt(x)}" y="${fmt(y+5)}" text-anchor="middle" font-size="13" font-weight="600" fill="#17365d">${esc(label)}</text>`:'';
    return baseResult(`<g class="component ball"><circle cx="${fmt(x)}" cy="${fmt(y)}" r="${fmt(r)}" fill="#8ab7ec" stroke="${COLORS.ink}" stroke-width="2"/><ellipse cx="${fmt(x-r*.3)}" cy="${fmt(y-r*.35)}" rx="${fmt(r*.25)}" ry="${fmt(r*.16)}" fill="#ffffff" opacity=".6"/>${txt}</g>`,{center:pt(x,y),left:pt(x-r,y),right:pt(x+r,y),top:pt(x,y-r),bottom:pt(x,y+r)},{x:x-r,y:y-r,width:2*r,height:2*r});
  }
  function drawIncline({x=0,y=0,length=470,angle=28,thickness=24}) {
    x=n(x);y=n(y);const L=n(length,470),ang=n(angle,28)*Math.PI/180,t=n(thickness,24);const dx=Math.cos(ang),dy=-Math.sin(ang),nx=Math.sin(ang),ny=Math.cos(ang);const tip=[x+L*dx,y+L*dy],baseLow=[x+nx*t,y+ny*t],tipLow=[tip[0]+nx*t,tip[1]+ny*t];
    const surfaceAt=f=>pt(x+L*f*dx,y+L*f*dy);
    return baseResult(`<g class="component incline"><path d="M ${fmt(x)} ${fmt(y)} L ${fmt(tip[0])} ${fmt(tip[1])} L ${fmt(tipLow[0])} ${fmt(tipLow[1])} L ${fmt(baseLow[0])} ${fmt(baseLow[1])} Z" fill="#dce6ef" stroke="${COLORS.ink}" stroke-width="2" stroke-linejoin="round"/><line x1="${fmt(x)}" y1="${fmt(y)}" x2="${fmt(tip[0])}" y2="${fmt(tip[1])}" stroke="#718096" stroke-width="2.2"/><g stroke="#a8b6c6" stroke-width="1">${Array.from({length:Math.max(3,Math.floor(L/28))},(_,i)=>{const f=(i+1)/(Math.max(3,Math.floor(L/28))+1),p=surfaceAt(f);return `<line x1="${fmt(p[0])}" y1="${fmt(p[1])}" x2="${fmt(p[0]+nx*t*.8)}" y2="${fmt(p[1]+ny*t*.8)}"/>`;}).join('')}</g></g>`,{base:pt(x,y),left:pt(x,y),top:pt(tip[0],tip[1]),right:pt(tip[0],tip[1]),bottom:pt((x+tip[0])/2,(baseLow[1]+tipLow[1])/2),center:pt((x+tip[0])/2,(y+tip[1])/2),surfaceAt:surfaceAt(0.5),_surface:surfaceAt(0.5)},{x:Math.min(x,tipLow[0]),y:Math.min(y,tipLow[1]),width:Math.abs(tipLow[0]-x),height:Math.abs(tipLow[1]-y)});
  }
  function drawRope({path='',points=[],strokeWidth=3,color=COLORS.wire}) {
    let d=path;if(!d&&points.length)d='M '+points.map(p=>`${fmt(p[0])} ${fmt(p[1])}`).join(' L ');
    const start=points[0]||[0,0],end=points[points.length-1]||[0,0];
    return baseResult(`<path class="component rope" d="${esc(d)}" fill="none" stroke="${esc(color)}" stroke-width="${fmt(strokeWidth)}" stroke-linecap="round" stroke-linejoin="round"/>`,{start:pt(start[0],start[1]),end:pt(end[0],end[1])},null);
  }
  function drawSpring({x=0,y=0,length=100,coils=8,amplitude=10,orientation='vertical'}) {
    x=n(x);y=n(y);const L=n(length,100),c=Math.max(3,Math.round(n(coils,8))),a=n(amplitude,10),vertical=orientation!=='horizontal';
    const pts=[];const count=c*2;for(let i=0;i<=count;i++){const t=i/count;const offset=(i===0||i===count)?0:(i%2? -a:a);pts.push(vertical?[x+offset,y-L/2+t*L]:[x-L/2+t*L,y+offset]);}
    const d='M '+pts.map(p=>`${fmt(p[0])} ${fmt(p[1])}`).join(' L ');const anchors=vertical?{center:pt(x,y),top:pt(x,y-L/2),bottom:pt(x,y+L/2),start:pt(x,y-L/2),end:pt(x,y+L/2),left:pt(x-a,y),right:pt(x+a,y)}:{center:pt(x,y),left:pt(x-L/2,y),right:pt(x+L/2,y),start:pt(x-L/2,y),end:pt(x+L/2,y),top:pt(x,y-a),bottom:pt(x,y+a)};
    return baseResult(`<g class="component spring" fill="none" stroke="${COLORS.ink}" stroke-width="2.2" stroke-linejoin="round"><path d="${d}"/><circle cx="${fmt(pts[0][0])}" cy="${fmt(pts[0][1])}" r="2.8" fill="${COLORS.ink}"/><circle cx="${fmt(pts[pts.length-1][0])}" cy="${fmt(pts[pts.length-1][1])}" r="2.8" fill="${COLORS.ink}"/></g>`,anchors,vertical?{x:x-a,y:y-L/2,width:2*a,height:L}:{x:x-L/2,y:y-a,width:L,height:2*a});
  }
  function arrowSvg(x1,y1,x2,y2,color=COLORS.red,width=2.8,head=9,dashed=false) {
    const dx=x2-x1,dy=y2-y1,len=Math.hypot(dx,dy)||1,ux=dx/len,uy=dy/len,bx=x2-ux*head,by=y2-uy*head,px=-uy*head*.48,py=ux*head*.48;
    const dash=dashed?' stroke-dasharray="6 5"':'';
    return `<g stroke="${esc(color)}" stroke-width="${fmt(width)}" stroke-linecap="round" stroke-linejoin="round" fill="none"><path d="M ${fmt(x1)} ${fmt(y1)} L ${fmt(bx)} ${fmt(by)}"${dash}/><path d="M ${fmt(bx+px)} ${fmt(by+py)} L ${fmt(x2)} ${fmt(y2)} L ${fmt(bx-px)} ${fmt(by-py)}" fill="${esc(color)}" stroke="${esc(color)}"/></g>`;
  }
  function drawForceArrow({x=0,y=0,dx=0,dy=-70,label='F',color=COLORS.red}) {
    x=n(x);y=n(y);dx=n(dx);dy=n(dy);const ex=x+dx,ey=y+dy;const tx=ex+(Math.abs(dx)<3?7:(dx>0?7:-7)),ty=ey+(dy<0?-7:16);
    return baseResult(`${arrowSvg(x,y,ex,ey,color,2.8,9)}<text x="${fmt(tx)}" y="${fmt(ty)}" font-size="16" font-weight="700" fill="${esc(color)}" text-anchor="${Math.abs(dx)<3?'start':'middle'}">${esc(label)}</text>`,{start:pt(x,y),end:pt(ex,ey),center:pt((x+ex)/2,(y+ey)/2)},{x:Math.min(x,ex)-8,y:Math.min(y,ey)-18,width:Math.abs(dx)+24,height:Math.abs(dy)+28});
  }
  function drawDimension({x=0,y=0,dx=120,dy=0,label='d'}) {
    x=n(x);y=n(y);const ex=x+n(dx),ey=y+n(dy),midX=(x+ex)/2,midY=(y+ey)/2;
    return baseResult(`<g class="component dimension" fill="none" stroke="${COLORS.muted}" stroke-width="1.5"><path d="M ${fmt(x)} ${fmt(y)} L ${fmt(ex)} ${fmt(ey)} M ${fmt(x-5)} ${fmt(y-5)} L ${fmt(x+5)} ${fmt(y+5)} M ${fmt(ex-5)} ${fmt(ey-5)} L ${fmt(ex+5)} ${fmt(ey+5)}"/></g><text x="${fmt(midX)}" y="${fmt(midY-7)}" fill="${COLORS.ink}" font-size="14" text-anchor="middle">${esc(label)}</text>`,{start:pt(x,y),end:pt(ex,ey),center:pt(midX,midY)},null);
  }
  function drawAngleArc({x=0,y=0,radius=34,startAngle=0,endAngle=30,label='θ'}) {
    x=n(x);y=n(y);const r=n(radius,34),a1=n(startAngle)*Math.PI/180,a2=n(endAngle)*Math.PI/180;const p1=pt(x+r*Math.cos(a1),y-r*Math.sin(a1)),p2=pt(x+r*Math.cos(a2),y-r*Math.sin(a2));const delta=n(endAngle)-n(startAngle),large=Math.abs(delta)>180?1:0,sweep=delta<0?0:1;const mid=(a1+a2)/2,lx=x+r*1.25*Math.cos(mid),ly=y-r*1.25*Math.sin(mid);
    return baseResult(`<g class="component angle-arc" fill="none" stroke="${COLORS.muted}" stroke-width="1.6"><path d="M ${fmt(p1[0])} ${fmt(p1[1])} A ${fmt(r)} ${fmt(r)} 0 ${large} ${sweep} ${fmt(p2[0])} ${fmt(p2[1])}"/><path d="M ${fmt(x)} ${fmt(y)} L ${fmt(p1[0])} ${fmt(p1[1])} M ${fmt(x)} ${fmt(y)} L ${fmt(p2[0])} ${fmt(p2[1])}" stroke-dasharray="4 4"/></g><text x="${fmt(lx)}" y="${fmt(ly)}" font-size="14" fill="${COLORS.ink}" text-anchor="middle">${esc(label)}</text>`,{center:pt(x,y),start:p1,end:p2},null);
  }
  function orientAnchors(x,y,len,angle=0) {
    const v=rotateVector(len/2,0,angle),w=rotateVector(0,len/2,angle);return {center:pt(x,y),left:pt(x-v[0],y-v[1]),right:pt(x+v[0],y+v[1]),top:pt(x-w[0],y-w[1]),bottom:pt(x+w[0],y+w[1])};
  }
  function drawBattery({x=0,y=0,length=54,orientation='vertical',label=''}) {
    x=n(x);y=n(y);const L=n(length,54),vertical=orientation!=='horizontal',ang=vertical?0:90;const short=L*.48,long=L*.74,gap=8;const pts=vertical?{a:[x,y-L/2+gap],b:[x,y-L/2+gap+short],c:[x,y+L/2-gap],d:[x,y+L/2-gap-short]}: {a:[x-L/2+gap,y],b:[x-L/2+gap+short,y],c:[x+L/2-gap,y],d:[x+L/2-gap-short,y]};
    // The long plate is the positive terminal.
    const longP=vertical?`M ${fmt(x-long*.5)} ${fmt(y-L*.12)} H ${fmt(x+long*.5)}`:`M ${fmt(x-L*.12)} ${fmt(y-long*.5)} V ${fmt(y+long*.5)}`;
    const shortP=vertical?`M ${fmt(x-short*.5)} ${fmt(y+L*.17)} H ${fmt(x+short*.5)}`:`M ${fmt(x+L*.17)} ${fmt(y-short*.5)} V ${fmt(y+short*.5)}`;
    let a=vertical?{center:pt(x,y),left:pt(x-10,y),right:pt(x+10,y),top:pt(x,y-L/2),bottom:pt(x,y+L/2),positive:pt(x,y-L/2),negative:pt(x,y+L/2),terminal1:pt(x,y-L/2),terminal2:pt(x,y+L/2)}:{center:pt(x,y),left:pt(x-L/2,y),right:pt(x+L/2,y),top:pt(x,y-10),bottom:pt(x,y+10),positive:pt(x-L/2,y),negative:pt(x+L/2,y),terminal1:pt(x-L/2,y),terminal2:pt(x+L/2,y)};
    const leads=vertical?`<path d="M ${fmt(x)} ${fmt(y-L/2)} V ${fmt(y-L*.12)} M ${fmt(x)} ${fmt(y+L/2)} V ${fmt(y+L*.17)}"/>`:`<path d="M ${fmt(x-L/2)} ${fmt(y)} H ${fmt(x-L*.12)} M ${fmt(x+L/2)} ${fmt(y)} H ${fmt(x+L*.17)}"/>`;
    const plus=vertical?`<text x="${fmt(x+long*.6)}" y="${fmt(y-L*.1)}" font-size="13" fill="${COLORS.ink}">+</text>`:`<text x="${fmt(x-L*.09)}" y="${fmt(y-long*.6)}" font-size="13" fill="${COLORS.ink}">+</text>`;
    const lbl=label?`<text x="${fmt(x+13)}" y="${fmt(y+4)}" font-size="12" fill="${COLORS.ink}">${esc(label)}</text>`:'';
    return baseResult(`<g class="component battery" stroke="${COLORS.ink}" stroke-width="2.8" stroke-linecap="round" fill="none">${leads}${longP}${shortP}</g>${plus}${lbl}`,a,null);
  }
  function drawResistor({x=0,y=0,length=64,height=22,orientation='horizontal',label='R'}) {
    x=n(x);y=n(y);const L=n(length,64),h=n(height,22),vertical=orientation==='vertical';const pts=[];const steps=8;for(let i=0;i<=steps;i++){const xx=-L/2+i*L/steps;let yy=(i===0||i===steps)?0:(i%2? -h/2:h/2);pts.push([xx,yy]);}const d='M '+pts.map(p=>`${fmt(p[0])} ${fmt(p[1])}`).join(' L ');const tr=`translate(${fmt(x)} ${fmt(y)}) rotate(${vertical?90:0})`;
    const a=vertical?{center:pt(x,y),left:pt(x-h/2,y),right:pt(x+h/2,y),top:pt(x,y-(L/2+12)),bottom:pt(x,y+(L/2+12)),terminal1:pt(x,y-(L/2+12)),terminal2:pt(x,y+(L/2+12))}:{center:pt(x,y),left:pt(x-(L/2+12),y),right:pt(x+(L/2+12),y),top:pt(x,y-h/2),bottom:pt(x,y+h/2),terminal1:pt(x-(L/2+12),y),terminal2:pt(x+(L/2+12),y)};
    return baseResult(`<g class="component resistor"><g transform="${tr}" fill="none" stroke="${COLORS.ink}" stroke-width="2.2" stroke-linejoin="round"><path d="M ${fmt(-L/2-12)} 0 H ${fmt(-L/2)}"/><path d="${d}"/><path d="M ${fmt(L/2)} 0 H ${fmt(L/2+12)}"/></g>${label?`<text x="${fmt(x)}" y="${fmt(y-h/2-8)}" font-size="13" fill="${COLORS.ink}" text-anchor="middle">${esc(label)}</text>`:''}</g>`,a,null);
  }
  function drawLamp({x=0,y=0,radius=20,orientation='horizontal',label=''}) {
    x=n(x);y=n(y);const r=n(radius,20),vertical=orientation==='vertical';const txt=label?`<text x="${fmt(x)}" y="${fmt(y+r+18)}" font-size="13" fill="${COLORS.ink}" text-anchor="middle">${esc(label)}</text>`:'';
    const leads=vertical?`<line x1="${fmt(x)}" y1="${fmt(y-r-10)}" x2="${fmt(x)}" y2="${fmt(y-r)}"/><line x1="${fmt(x)}" y1="${fmt(y+r)}" x2="${fmt(x)}" y2="${fmt(y+r+10)}"/>`:`<line x1="${fmt(x-r-10)}" y1="${fmt(y)}" x2="${fmt(x-r)}" y2="${fmt(y)}"/><line x1="${fmt(x+r)}" y1="${fmt(y)}" x2="${fmt(x+r+10)}" y2="${fmt(y)}"/>`;
    const a=vertical?{center:pt(x,y),left:pt(x-r,y),right:pt(x+r,y),top:pt(x,y-r-10),bottom:pt(x,y+r+10),terminal1:pt(x,y-r-10),terminal2:pt(x,y+r+10)}:{center:pt(x,y),left:pt(x-r-10,y),right:pt(x+r+10,y),top:pt(x,y-r),bottom:pt(x,y+r),terminal1:pt(x-r-10,y),terminal2:pt(x+r+10,y)};
    return baseResult(`<g class="component lamp" stroke="${COLORS.ink}" stroke-width="2" fill="#fff8df"><circle cx="${fmt(x)}" cy="${fmt(y)}" r="${fmt(r)}"/><path d="M ${fmt(x-r*.48)} ${fmt(y-r*.48)} L ${fmt(x+r*.48)} ${fmt(y+r*.48)} M ${fmt(x+r*.48)} ${fmt(y-r*.48)} L ${fmt(x-r*.48)} ${fmt(y+r*.48)}" fill="none"/>${leads}</g>${txt}`,a,null);
  }
  function drawSwitch({x=0,y=0,length=52,closed=false,orientation='horizontal',label='S'}) {
    x=n(x);y=n(y);const L=n(length,52),vertical=orientation==='vertical';const a=vertical?{center:pt(x,y),left:pt(x-11,y),right:pt(x+11,y),top:pt(x,y-(L/2+12)),bottom:pt(x,y+(L/2+12)),terminal1:pt(x,y-(L/2+12)),terminal2:pt(x,y+(L/2+12))}:{center:pt(x,y),left:pt(x-(L/2+12),y),right:pt(x+(L/2+12),y),top:pt(x,y-12),bottom:pt(x,y+12),terminal1:pt(x-(L/2+12),y),terminal2:pt(x+(L/2+12),y)};
    const t=`translate(${fmt(x)} ${fmt(y)}) rotate(${vertical?90:0})`;const tip=closed?L/2-2:-L/2+14;
    return baseResult(`<g class="component switch"><g transform="${t}" stroke="${COLORS.ink}" stroke-width="2.2" fill="none" stroke-linecap="round"><path d="M ${fmt(-L/2-12)} 0 H ${fmt(-L/2)} M ${fmt(L/2)} 0 H ${fmt(L/2+12)}"/><circle cx="${fmt(-L/2)}" cy="0" r="3" fill="${COLORS.ink}"/><circle cx="${fmt(L/2)}" cy="0" r="3" fill="${COLORS.ink}"/><path d="M ${fmt(-L/2)} 0 L ${fmt(tip)} 0"/></g>${label?`<text x="${fmt(x)}" y="${fmt(y-16)}" font-size="13" fill="${COLORS.ink}" text-anchor="middle">${esc(label)}</text>`:''}</g>`,a,null);
  }
  function drawLens({x=0,y=0,height=150,bulge=24,focalLength=70}) {
    x=n(x);y=n(y);const h=n(height,150),b=n(bulge,24),f=n(focalLength,70);const d=`M ${fmt(x)} ${fmt(y-h/2)} C ${fmt(x-b)} ${fmt(y-h*.28)} ${fmt(x-b)} ${fmt(y+h*.28)} ${fmt(x)} ${fmt(y+h/2)} C ${fmt(x+b)} ${fmt(y+h*.28)} ${fmt(x+b)} ${fmt(y-h*.28)} ${fmt(x)} ${fmt(y-h/2)} Z`;
    return baseResult(`<g class="component lens"><path d="${d}" fill="#b8e4f3" fill-opacity=".58" stroke="#3b879e" stroke-width="2.2"/><line x1="${fmt(x)}" y1="${fmt(y-h/2+8)}" x2="${fmt(x)}" y2="${fmt(y+h/2-8)}" stroke="#3b879e" stroke-width="1.1" stroke-dasharray="4 4"/></g>`,{center:pt(x,y),left:pt(x-b,y),right:pt(x+b,y),top:pt(x,y-h/2),bottom:pt(x,y+h/2),focusLeft:pt(x-f,y),focusRight:pt(x+f,y),opticalCenter:pt(x,y)}, {x:x-b,y:y-h/2,width:2*b,height:h});
  }
  function drawMirror({x=0,y=0,height=140,hatchSide='right'}) {
    x=n(x);y=n(y);const h=n(height,140),t=y-h/2,b=y+h/2,sign=hatchSide==='left'?-1:1;let hs='';for(let yy=t;yy<b;yy+=13)hs+=`<line x1="${fmt(x)}" y1="${fmt(yy)}" x2="${fmt(x+sign*9)}" y2="${fmt(yy+7)}"/>`;
    return baseResult(`<g class="component mirror"><line x1="${fmt(x)}" y1="${fmt(t)}" x2="${fmt(x)}" y2="${fmt(b)}" stroke="#3b879e" stroke-width="4"/><g stroke="${COLORS.muted}" stroke-width="1.3">${hs}</g></g>`,{center:pt(x,y),left:pt(x-2,y),right:pt(x+2,y),top:pt(x,t),bottom:pt(x,b)},null);
  }
  function drawRay({x=0,y=0,x2=100,y2=0,color=COLORS.ray,dashed=false}) {
    x=n(x);y=n(y);x2=n(x2,100);y2=n(y2);return baseResult(`<g class="component ray">${arrowSvg(x,y,x2,y2,color,2.1,7,dashed)}</g>`,{start:pt(x,y),end:pt(x2,y2),center:pt((x+x2)/2,(y+y2)/2)},null);
  }
  function drawText({x=0,y=0,text='标签',fontSize=18,color=COLORS.ink,anchor='middle'}) {
    x=n(x);y=n(y);const a={center:pt(x,y),left:pt(x,y),right:pt(x,y),top:pt(x,y-fontSize/2),bottom:pt(x,y+fontSize/2)};
    return baseResult(`<text class="component text" x="${fmt(x)}" y="${fmt(y)}" text-anchor="${esc(anchor)}" dominant-baseline="middle" font-size="${fmt(fontSize)}" fill="${esc(color)}">${esc(text)}</text>`,a,null);
  }
  function drawObjectArrow({x=0,y=0,height=80,inverted=false,label='',color=COLORS.blue}) {
    x=n(x);y=n(y);const h=n(height,80),tipY=y+(inverted? h:-h),w=9;
    const line=`<line x1="${fmt(x)}" y1="${fmt(y)}" x2="${fmt(x)}" y2="${fmt(tipY)}" stroke="${esc(color)}" stroke-width="3"/>`;
    const head=inverted?`<path d="M ${fmt(x)} ${fmt(tipY)} l ${fmt(-w/2)} ${fmt(-w)} h ${fmt(w)} Z" fill="${esc(color)}"/>`:`<path d="M ${fmt(x)} ${fmt(tipY)} l ${fmt(-w/2)} ${fmt(w)} h ${fmt(w)} Z" fill="${esc(color)}"/>`;
    const labelY=tipY+(inverted?18:-12);const lbl=label?`<text x="${fmt(x+10)}" y="${fmt(labelY)}" font-size="14" fill="${esc(color)}">${esc(label)}</text>`:'';
    return baseResult(`<g class="component object-arrow">${line}${head}<line x1="${fmt(x-12)}" y1="${fmt(y)}" x2="${fmt(x+12)}" y2="${fmt(y)}" stroke="${COLORS.ink}" stroke-width="1.5"/>${lbl}</g>`,{base:pt(x,y),tip:pt(x,tipY),center:pt(x,(y+tipY)/2),left:pt(x-6,(y+tipY)/2),right:pt(x+6,(y+tipY)/2),top:pt(x,Math.min(y,tipY)),bottom:pt(x,Math.max(y,tipY))},{x:x-13,y:Math.min(y,tipY),width:26,height:h});
  }
  function drawScreen({x=0,y=0,height=130}) {
    x=n(x);y=n(y);const h=n(height,130);return baseResult(`<g class="component screen"><rect x="${fmt(x-4)}" y="${fmt(y-h/2)}" width="8" height="${fmt(h)}" rx="2" fill="#edf2f7" stroke="${COLORS.ink}" stroke-width="1.5"/><path d="M ${fmt(x-1)} ${fmt(y-h/2+5)} V ${fmt(y+h/2-5)}" stroke="#94a3b8" stroke-width="1"/></g>`,{center:pt(x,y),left:pt(x-4,y),right:pt(x+4,y),top:pt(x,y-h/2),bottom:pt(x,y+h/2)},null);
  }

  const EXTRA_DEFAULTS = Object.fromEntries(EXTRA_DEFS.map(d=>[d.id,Object.fromEntries(Object.entries(d.params).map(([k,v])=>[k,v.default]))]));
  const EXTRA_IDS = new Set(EXTRA_DEFS.map(d=>d.id));
  function drawExtraComponent(type, input={}) {
    const p=Object.assign({},EXTRA_DEFAULTS[type]||{},input||{}), x=n(p.x), y=n(p.y), w=n(p.width,100), h=n(p.height,80), angle=n(p.angle), label=String(p.label||'');
    const ink=COLORS.ink, muted=COLORS.muted, blue=COLORS.blue, red=COLORS.red, green=COLORS.green, water='#77c9ed', pale='#e8f2ff';
    const X=v=>fmt(x+v), Y=v=>fmt(y+v), text=(xx,yy,t,sz=12,color=ink,anchor='middle',weight=500)=>`<text x="${fmt(xx)}" y="${fmt(yy)}" font-size="${sz}" fill="${color}" text-anchor="${anchor}" font-weight="${weight}">${esc(t)}</text>`;
    const line=(x1,y1,x2,y2,stroke=ink,sw=2,dash='')=>`<line x1="${fmt(x1)}" y1="${fmt(y1)}" x2="${fmt(x2)}" y2="${fmt(y2)}" stroke="${stroke}" stroke-width="${sw}" ${dash?`stroke-dasharray="${dash}"`:''} stroke-linecap="round"/>`;
    const path=(d,stroke=ink,sw=2,fill='none',extra='')=>`<path d="${d}" stroke="${stroke}" stroke-width="${sw}" fill="${fill}" stroke-linecap="round" stroke-linejoin="round" ${extra}/>`;
    const rect=(xx,yy,ww,hh,fill='#fff',stroke=ink,rx=3,sw=2)=>`<rect x="${fmt(xx)}" y="${fmt(yy)}" width="${fmt(ww)}" height="${fmt(hh)}" rx="${rx}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`;
    const circle=(xx,yy,r,fill='#fff',stroke=ink,sw=2)=>`<circle cx="${fmt(xx)}" cy="${fmt(yy)}" r="${fmt(r)}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`;
    let body='', extraAnchors={};
    const left=x-w/2,right=x+w/2,top=y-h/2,bottom=y+h/2;
    switch(type) {
      case 'lever': {
        const L=n(p.length,w),th=n(p.thickness,Math.max(7,h*.38)),rad=angle*Math.PI/180;
        const rot=(u,v)=>[x+u*Math.cos(rad)-v*Math.sin(rad),y+u*Math.sin(rad)+v*Math.cos(rad)];
        const a=rot(-L/2,-th/2),b=rot(L/2,-th/2),c=rot(L/2,th/2),d=rot(-L/2,th/2),e=rot(-L/2,0),f=rot(L/2,0);
        body=`<polygon points="${[a,b,c,d].map(q=>q.map(fmt).join(',')).join(' ')}" fill="#d6a66b" stroke="${ink}" stroke-width="2"/>${line(e[0],e[1],f[0],f[1],'#9a6d35',1)}`;
        extraAnchors={leftEnd:pt(...e),rightEnd:pt(...f),midpoint:pt(x,y)};break;
      }
      case 'pivot': {
        const apex=[x,y-h*.38],bl=[x-w*.48,y+h*.42],br=[x+w*.48,y+h*.42];
        body=`<polygon points="${apex.join(',')} ${bl.join(',')} ${br.join(',')}" fill="#dbe3ec" stroke="${ink}" stroke-width="2"/><line x1="${X(-w*.5)}" y1="${Y(h*.43)}" x2="${X(w*.5)}" y2="${Y(h*.43)}" stroke="${ink}" stroke-width="2.5"/>`;
        extraAnchors={apex:pt(...apex),baseLeft:pt(...bl),baseRight:pt(...br)};break;
      }
      case 'person': {
        const pose=String(p.pose||'standing'), headR=h*.095, hy=y-h*.34, shoulderY=y-h*.16, hipY=y+h*.08, footY=y+h*.47;
        body+=circle(x,hy,headR,'#f4cfad',ink,1.7);
        if(pose==='sit-up') {
          body+=path(`M ${X(-w*.02)} ${Y(-h*.23)} L ${X(w*.22)} ${Y(-h*.02)} L ${X(w*.38)} ${Y(h*.12)}`,blue,5)+path(`M ${X(w*.22)} ${Y(-h*.02)} L ${X(w*.38)} ${Y(h*.12)} L ${X(w*.46)} ${Y(h*.38)}`,blue,5)+path(`M ${X(w*.13)} ${Y(h*.02)} L ${X(-w*.10)} ${Y(h*.20)} L ${X(-w*.36)} ${Y(h*.38)}`,ink,4);
          extraAnchors={head:pt(x,hy),shoulder:pt(x+w*.10,y-h*.06),hip:pt(x+w*.35,y+h*.12),hand:pt(x-w*.20,y),leftFoot:pt(x-w*.36,y+h*.38),rightFoot:pt(x+w*.46,y+h*.38)};
        } else if(pose==='walk') {
          body+=path(`M ${X(0)} ${Y(-h*.23)} L ${X(w*.02)} ${Y(h*.03)} L ${X(-w*.25)} ${Y(h*.28)} L ${X(-w*.42)} ${Y(h*.43)}`,blue,5)+path(`M ${X(w*.02)} ${Y(h*.03)} L ${X(w*.30)} ${Y(h*.24)} L ${X(w*.42)} ${Y(h*.43)}`,blue,5)+path(`M ${X(0)} ${Y(-h*.16)} L ${X(-w*.24)} ${Y(-h*.01)} L ${X(-w*.36)} ${Y(h*.13)}`,ink,4)+path(`M ${X(0)} ${Y(-h*.16)} L ${X(w*.24)} ${Y(-h*.02)} L ${X(w*.36)} ${Y(-h*.14)}`,ink,4);
          extraAnchors={head:pt(x,hy),shoulder:pt(x,shoulderY),hip:pt(x,hipY),hand:pt(x+w*.36,y-h*.14),leftFoot:pt(x-w*.42,y+h*.43),rightFoot:pt(x+w*.42,y+h*.43)};
        } else if(pose==='head-tilt') {
          body+=path(`M ${X(-w*.02)} ${Y(-h*.22)} L ${X(w*.10)} ${Y(h*.03)} L ${X(w*.05)} ${Y(h*.27)}`,blue,5)+path(`M ${X(w*.10)} ${Y(-h*.05)} L ${X(w*.35)} ${Y(h*.02)}`,ink,4)+path(`M ${X(w*.10)} ${Y(h*.27)} L ${X(-w*.18)} ${Y(h*.43)}`,blue,4)+path(`M ${X(w*.10)} ${Y(h*.27)} L ${X(w*.30)} ${Y(h*.43)}`,blue,4);
          extraAnchors={head:pt(x,hy),shoulder:pt(x+w*.03,shoulderY),hip:pt(x+w*.08,hipY),hand:pt(x+w*.35,y-h*.03),leftFoot:pt(x-w*.18,y+h*.43),rightFoot:pt(x+w*.30,y+h*.43)};
        } else {
          body+=path(`M ${X(0)} ${Y(-h*.22)} L ${X(0)} ${Y(h*.12)}`,blue,5)+path(`M ${X(0)} ${Y(-h*.13)} L ${X(-w*.28)} ${Y(h*.04)} L ${X(-w*.30)} ${Y(h*.20)}`,ink,4)+path(`M ${X(0)} ${Y(-h*.13)} L ${X(w*.27)} ${Y(h*.02)} L ${X(w*.32)} ${Y(h*.17)}`,ink,4)+path(`M ${X(0)} ${Y(h*.12)} L ${X(-w*.20)} ${Y(h*.43)}`,blue,5)+path(`M ${X(0)} ${Y(h*.12)} L ${X(w*.22)} ${Y(h*.43)}`,blue,5);
          extraAnchors={head:pt(x,hy),shoulder:pt(x,shoulderY),hip:pt(x,hipY),hand:pt(x+w*.32,y+h*.17),leftFoot:pt(x-w*.20,y+h*.43),rightFoot:pt(x+w*.22,y+h*.43)};
        }
        break;
      }
      case 'wheel': {
        const r=Math.min(w,h)*.42;body+=circle(x,y,r,'#f8fafc',ink,3)+circle(x,y,r*.19,'#e2e8f0',ink,2);
        for(let i=0;i<8;i++){const a=i*Math.PI/4;body+=line(x+Math.cos(a)*r*.18,y+Math.sin(a)*r*.18,x+Math.cos(a)*r*.88,y+Math.sin(a)*r*.88,muted,1.8);}
        extraAnchors={axle:pt(x,y),rimLeft:pt(x-r,y),rimRight:pt(x+r,y)};break;
      }
      case 'car': {
        body+=`<path d="M ${X(-w*.46)} ${Y(h*.14)} L ${X(-w*.38)} ${Y(-h*.08)} Q ${X(-w*.34)} ${Y(-h*.18)} ${X(-w*.20)} ${Y(-h*.18)} L ${X(w*.12)} ${Y(-h*.18)} Q ${X(w*.25)} ${Y(-h*.18)} ${X(w*.34)} ${Y(-h*.03)} L ${X(w*.43)} ${Y(h*.02)} L ${X(w*.46)} ${Y(h*.19)} L ${X(-w*.46)} ${Y(h*.19)} Z" fill="#8fb7e8" stroke="${ink}" stroke-width="2"/>`;
        body+=rect(x-w*.17,y-h*.16,w*.25,h*.12,'#dff3ff',ink,2,1.2)+circle(x-w*.28,y+h*.20,h*.105,'#334155',ink,1)+circle(x+w*.29,y+h*.20,h*.105,'#334155',ink,1);
        extraAnchors={front:pt(x+w*.46,y),rear:pt(x-w*.46,y),wheelFront:pt(x+w*.29,y+h*.2),wheelRear:pt(x-w*.28,y+h*.2)};break;
      }
      case 'boat': {
        body+=`<path d="M ${X(-w*.47)} ${Y(h*.12)} L ${X(w*.45)} ${Y(h*.12)} L ${X(w*.30)} ${Y(h*.34)} Q ${X(0)} ${Y(h*.48)} ${X(-w*.32)} ${Y(h*.32)} Z" fill="#8fb7e8" stroke="${ink}" stroke-width="2"/>${line(x-w*.34,y-h*.04,x+w*.28,y-h*.04,ink,2)}${line(x-w*.04,y-h*.36,x-w*.04,y-h*.04,ink,2)}<path d="M ${X(-w*.01)} ${Y(-h*.34)} L ${X(w*.23)} ${Y(-h*.08)} L ${X(-w*.01)} ${Y(-h*.08)} Z" fill="#e5edf6" stroke="${ink}" stroke-width="1.5"/>${path(`M ${X(-w*.48)} ${Y(h*.43)} q ${fmt(w*.12)} ${fmt(-h*.08)} ${fmt(w*.24)} 0 t ${fmt(w*.24)} 0 t ${fmt(w*.24)} 0`,blue,1.8)}`;
        extraAnchors={bow:pt(x+w*.45,y+h*.12),stern:pt(x-w*.47,y+h*.12),waterline:pt(x,y+h*.40)};break;
      }
      case 'balloon': {
        body+=`<ellipse cx="${X(0)}" cy="${Y(-h*.16)}" rx="${fmt(w*.37)}" ry="${fmt(h*.32)}" fill="#f7b6b6" stroke="${ink}" stroke-width="2"/>${path(`M ${X(-w*.13)} ${Y(h*.12)} L ${X(-w*.07)} ${Y(h*.28)} M ${X(w*.13)} ${Y(h*.12)} L ${X(w*.07)} ${Y(h*.28)}`,ink,1.7)}${rect(x-w*.13,y+h*.27,w*.26,h*.14,'#d6a66b',ink,2,1.5)}`;
        extraAnchors={envelope:pt(x,y-h*.16),basket:pt(x,y+h*.34)};break;
      }
      case 'submarine': {
        body+=`<rect x="${X(-w*.46)}" y="${Y(-h*.17)}" width="${fmt(w*.92)}" height="${fmt(h*.34)}" rx="${fmt(h*.17)}" fill="#e2c27e" stroke="${ink}" stroke-width="2"/>${rect(x-w*.10,y-h*.29,w*.20,h*.14,'#e2c27e',ink,2,1.5)}${line(x-w*.22,y-h*.10,x-w*.22,y+h*.10,ink,1.4)}${line(x+w*.12,y-h*.10,x+w*.12,y+h*.10,ink,1.4)}${circle(x-w*.24,y,3,'#dbeafe',ink,1)}${circle(x+w*.24,y,3,'#dbeafe',ink,1)}`;
        extraAnchors={bow:pt(x+w*.46,y),stern:pt(x-w*.46,y),top:pt(x,y-h*.29)};break;
      }
      case 'vessel': case 'beaker': case 'graduated-cylinder': case 'calorimeter': {
        const narrow=type==='graduated-cylinder',vw=narrow?w*.62:w*.82,vh=h*.84,vleft=x-vw/2,vright=x+vw/2,vtop=y-vh/2+3,vbottom=y+vh/2;
        const level=clamp(n(p.level,.55),.05,.95),surface=vbottom-vh*level;
        body+=`<path d="M ${fmt(vleft)} ${fmt(vtop)} L ${fmt(vleft+vw*.08)} ${fmt(vbottom)} L ${fmt(vright-vw*.08)} ${fmt(vbottom)} L ${fmt(vright)} ${fmt(vtop)}" fill="#ffffff" stroke="${ink}" stroke-width="2"/>`;
        body+=`<path d="M ${fmt(vleft+vw*.09)} ${fmt(surface)} L ${fmt(vleft+vw*.12)} ${fmt(vbottom-2)} L ${fmt(vright-vw*.12)} ${fmt(vbottom-2)} L ${fmt(vright-vw*.09)} ${fmt(surface)} Z" fill="${water}" opacity=".72" stroke="none"/>${line(vleft,vtop,vright,vtop,ink,2)}`;
        if(type==='graduated-cylinder'||type==='beaker') for(let i=1;i<9;i++){let yy=vtop+(vbottom-vtop)*i/9;body+=line(vright-vw*.24,yy,vright-vw*.06,yy,muted,1);}
        if(type==='calorimeter')body+=`<path d="M ${fmt(vleft+8)} ${fmt(vtop+4)} L ${fmt(vleft+14)} ${fmt(vbottom-4)} M ${fmt(vright-8)} ${fmt(vtop+4)} L ${fmt(vright-14)} ${fmt(vbottom-4)}" stroke="#cbd5e1" stroke-width="3"/>`;
        extraAnchors={rimLeft:pt(vleft,vtop),rimRight:pt(vright,vtop),liquidSurface:pt(x,surface),bottom:pt(x,vbottom)};break;
      }
      case 'u-tube': case 'manometer': {
        const diff=type==='manometer'?n(p.diff,14):0, xl=x-w*.30,xr=x+w*.30,yt=y-h*.34,yb=y+h*.38,r=w*.10,lev=y+h*.04;
        body+=path(`M ${fmt(xl)} ${fmt(yt)} V ${fmt(yb-r)} Q ${fmt(xl)} ${fmt(yb)} ${fmt(xl+r)} ${fmt(yb)} L ${fmt(xr-r)} ${fmt(yb)} Q ${fmt(xr)} ${fmt(yb)} ${fmt(xr)} ${fmt(yb-r)} V ${fmt(yt)}`,ink,7,'none');
        const ly=lev-diff/2,ry=lev+diff/2;
        body+=path(`M ${fmt(xl)} ${fmt(ly)} V ${fmt(yb-r)} Q ${fmt(xl)} ${fmt(yb)} ${fmt(xl+r)} ${fmt(yb)} L ${fmt(xr-r)} ${fmt(yb)} Q ${fmt(xr)} ${fmt(yb)} ${fmt(xr)} ${fmt(yb-r)} V ${fmt(ry)}`,water,4,'none');
        body+=line(xl-w*.06,ly,xl+w*.02,ly,blue,1.5)+line(xr-w*.02,ry,xr+w*.06,ry,blue,1.5);
        if(type==='manometer')body+=`<path d="M ${X(0)} ${Y(h*.34)} L ${X(0)} ${Y(h*.46)} L ${X(w*.18)} ${Y(h*.46)}" fill="none" stroke="${ink}" stroke-width="2"/><circle cx="${X(w*.18)}" cy="${Y(h*.46)}" r="4" fill="#94a3b8" stroke="${ink}"/>`;
        extraAnchors={leftMouth:pt(xl,yt),rightMouth:pt(xr,yt),leftLevel:pt(xl,ly),rightLevel:pt(xr,ry),bottom:pt(x,yb),probe:pt(x+w*.18,y+h*.46)};break;
      }
      case 'teapot': {
        body+=`<ellipse cx="${X(-w*.08)}" cy="${Y(h*.06)}" rx="${fmt(w*.28)}" ry="${fmt(h*.31)}" fill="#e8eef5" stroke="${ink}" stroke-width="2"/><path d="M ${X(w*.12)} ${Y(-h*.02)} Q ${X(w*.39)} ${Y(-h*.12)} ${X(w*.45)} ${Y(-h*.31)} L ${X(w*.49)} ${Y(-h*.30)} L ${X(w*.39)} ${Y(h*.03)} Z" fill="#e8eef5" stroke="${ink}" stroke-width="2"/><path d="M ${X(-w*.33)} ${Y(-h*.07)} C ${X(-w*.58)} ${Y(-h*.08)} ${X(-w*.56)} ${Y(h*.27)} ${X(-w*.29)} ${Y(h*.26)}" fill="none" stroke="${ink}" stroke-width="4"/><path d="M ${X(-w*.19)} ${Y(-h*.28)} L ${X(w*.04)} ${Y(-h*.28)} L ${X(w*.08)} ${Y(-h*.22)} L ${X(-w*.23)} ${Y(-h*.22)} Z" fill="#cbd5e1" stroke="${ink}" stroke-width="1.5"/><path d="M ${X(-w*.29)} ${Y(h*.06)} Q ${X(-w*.08)} ${Y(h*.13)} ${X(w*.14)} ${Y(h*.06)}" stroke="${water}" stroke-width="3" fill="none"/>`;
        extraAnchors={spout:pt(x+w*.47,y-h*.25),mouth:pt(x,y-h*.28),liquidSurface:pt(x-w*.07,y+h*.06)};break;
      }
      case 'pipe': {
        body+=line(x-w*.46,y,x+w*.46,y,'#94a3b8',w*.18)+line(x-w*.46,y,x+w*.46,y,ink,1.7)+line(x-w*.46,y-h*.20,x-w*.46,y+h*.20,ink,2)+line(x+w*.46,y-h*.20,x+w*.46,y+h*.20,ink,2);
        body+=`<path d="M ${X(-w*.24)} ${Y(-h*.20)} L ${X(-w*.08)} ${Y(0)} L ${X(-w*.24)} ${Y(h*.20)}" fill="none" stroke="${blue}" stroke-width="2.5"/>`;
        extraAnchors={inlet:pt(x-w*.46,y),outlet:pt(x+w*.46,y)};break;
      }
      case 'valve': {
        body+=line(x-w*.46,y,x+w*.46,y,'#94a3b8',7)+line(x-w*.46,y,x+w*.46,y,ink,1.5)+`<path d="M ${X(-w*.18)} ${Y(-h*.22)} L ${X(0)} ${Y(0)} L ${X(-w*.18)} ${Y(h*.22)} Z M ${X(w*.18)} ${Y(-h*.22)} L ${X(0)} ${Y(0)} L ${X(w*.18)} ${Y(h*.22)} Z" fill="#e2e8f0" stroke="${ink}" stroke-width="1.5"/>${line(x,y-h*.03,x,y-h*.40,ink,2)}${line(x-w*.14,y-h*.40,x+w*.14,y-h*.40,ink,4)}`;
        extraAnchors={inlet:pt(x-w*.46,y),outlet:pt(x+w*.46,y),handle:pt(x,y-h*.40)};break;
      }
      case 'piston': case 'pump': {
        const cylW=w*.58,cylH=h*.55,cx=x-w*.02,cy=y+h*.10;
        body+=rect(cx-cylW/2,cy-cylH/2,cylW,cylH,'#eff6ff',ink,5,2)+rect(cx-cylW*.48,cy-cylH*.06,cylW*.96,cylH*.12,'#94a3b8',ink,1,1.5)+line(cx,cy-cylH*.06,cx,top+h*.04,ink,4);
        body+=line(cx-w*.22,top+h*.04,cx+w*.22,top+h*.04,ink,4);
        if(type==='pump')body+=line(cx+cylW*.5,cy+h*.14,x+w*.43,cy+h*.14,blue,5)+`<path d="M ${X(w*.28)} ${Y(cy+h*.14-y)} l ${fmt(w*.10)} ${fmt(-h*.08)} l 0 ${fmt(h*.16)} Z" fill="${water}" stroke="${blue}" stroke-width="1.2"/>`;
        extraAnchors={rodTop:pt(cx,top+h*.04),pistonHead:pt(cx,cy-cylH*.06),chamber:pt(cx,cy),handle:pt(cx,top+h*.04),inlet:pt(x-w*.43,cy+h*.14),outlet:pt(x+w*.43,cy-h*.14)};break;
      }
      case 'suction-cup': {
        body+=line(x-w*.40,y-h*.44,x-w*.40,y+h*.44,'#cbd5e1',5)+line(x-w*.42,y-h*.44,x-w*.42,y+h*.44,ink,1.5)+`<path d="M ${X(-w*.37)} ${Y(-h*.16)} Q ${X(-w*.12)} ${Y(-h*.16)} ${X(-w*.10)} ${Y(h*.04)} Q ${X(-w*.10)} ${Y(h*.18)} ${X(-w*.26)} ${Y(h*.18)}" fill="#b5c6d9" stroke="${ink}" stroke-width="2"/><path d="M ${X(-w*.12)} ${Y(h*.03)} Q ${X(w*.18)} ${Y(h*.04)} ${X(w*.18)} ${Y(h*.25)} L ${X(w*.30)} ${Y(h*.25)}" fill="none" stroke="${ink}" stroke-width="4"/>`;
        extraAnchors={wallContact:pt(x-w*.40,y),hook:pt(x+w*.30,y+h*.25)};break;
      }
      case 'hydrometer': {
        body+=line(x,y-h*.43,x,y+h*.16,'#8aa9c5',8)+line(x,y-h*.43,x,y+h*.14,ink,1.3)+circle(x,y+h*.28,w*.14,'#b5c6d9',ink,1.5)+line(x-w*.16,y+h*.37,x+w*.16,y+h*.37,ink,1.3);
        for(let i=0;i<6;i++)body+=line(x+w*.03,y-h*.34+i*h*.06,x+w*.13,y-h*.34+i*h*.06,muted,1);
        extraAnchors={tip:pt(x,y-h*.43),bulb:pt(x,y+h*.28),stemTop:pt(x,y-h*.43)};break;
      }
      case 'meter': {
        const r=Math.min(w,h)*.39;body+=circle(x,y,r,'#fff',ink,2)+path(`M ${fmt(x-r*.75)} ${fmt(y+r*.35)} A ${fmt(r*.82)} ${fmt(r*.82)} 0 0 1 ${fmt(x+r*.75)} ${fmt(y+r*.35)}`,muted,1.4);
        for(let i=0;i<=8;i++){const a=Math.PI*(.9+i*1.2/8);body+=line(x+Math.cos(a)*r*.68,y+Math.sin(a)*r*.68,x+Math.cos(a)*r*.82,y+Math.sin(a)*r*.82,muted,1.2);}
        const na=-Math.PI*.28;body+=line(x,y,x+Math.cos(na)*r*.58,y+Math.sin(na)*r*.58,red,2.5)+circle(x,y,3,ink,ink,1)+text(x,y+r*.30,label||'A',13,ink,'middle',700)+line(x-r*.55,y+r*.73,x-r*.3,y+r*.73,ink,2)+line(x+r*.3,y+r*.73,x+r*.55,y+r*.73,ink,2);
        extraAnchors={terminal1:pt(x-r*.45,y+r*.65),terminal2:pt(x+r*.45,y+r*.65),needleTip:pt(x+Math.cos(na)*r*.58,y+Math.sin(na)*r*.58)};break;
      }
      case 'rheostat': {
        body+=line(x-w*.46,y,x-w*.30,y,ink,2)+rect(x-w*.30,y-h*.14,w*.60,h*.28,'#e2e8f0',ink,2,1.7)+line(x+w*.30,y,x+w*.46,y,ink,2)+line(x-w*.04,y-h*.42,x+w*.18,y-h*.09,red,2)+`<path d="M ${X(w*.08)} ${Y(-h*.20)} l ${fmt(w*.15)} ${fmt(h*.02)} l ${fmt(-w*.05)} ${fmt(h*.12)} Z" fill="${red}"/>`;
        extraAnchors={terminal1:pt(x-w*.46,y),terminal2:pt(x+w*.46,y),slider:pt(x+w*.1,y-h*.25)};break;
      }
      case 'relay': {
        body+=rect(x-w*.46,y+h*.06,w*.44,h*.31,'#e8f2ff',ink,3,1.6);
        for(let i=0;i<5;i++){const xx=x-w*.42+i*w*.078;body+=path(`M ${fmt(xx)} ${Y(h*.08)} q ${fmt(w*.035)} ${fmt(-h*.12)} ${fmt(w*.07)} 0 q ${fmt(-w*.035)} ${fmt(h*.12)} ${fmt(-w*.07)} 0`,blue,1.7);}
        body+=line(x+w*.06,y-h*.20,x+w*.40,y-h*.38,ink,3)+circle(x+w*.42,y-h*.39,3,red,ink,1)+line(x+w*.12,y+h*.12,x+w*.43,y+h*.12,ink,2)+circle(x+w*.12,y+h*.12,3,'#fff',ink,1)+circle(x+w*.43,y+h*.12,3,'#fff',ink,1);
        extraAnchors={coil1:pt(x-w*.46,y+h*.22),coil2:pt(x-w*.02,y+h*.22),contact1:pt(x+w*.12,y+h*.12),contact2:pt(x+w*.43,y+h*.12)};break;
      }
      case 'electromagnet': {
        body+=rect(x-w*.30,y-h*.23,w*.60,h*.46,'#94a3b8',ink,2,1.7);
        for(let i=0;i<7;i++){const xx=x-w*.27+i*w*.09;body+=path(`M ${fmt(xx)} ${Y(-h*.25)} C ${fmt(xx-w*.045)} ${Y(-h*.10)} ${fmt(xx+w*.045)} ${Y(h*.10)} ${fmt(xx)} ${Y(h*.25)}`,red,2.6);}
        body+=line(x-w*.30,y-h*.23,x-w*.45,y-h*.34,ink,1.7)+line(x+w*.30,y+h*.23,x+w*.45,y+h*.34,ink,1.7)+text(x,y-h*.32,'N',12,red,'middle',700)+text(x,y+h*.43,'S',12,blue,'middle',700);
        extraAnchors={north:pt(x,y-h*.32),south:pt(x,y+h*.43),terminal1:pt(x-w*.45,y-h*.34),terminal2:pt(x+w*.45,y+h*.34)};break;
      }
      case 'magnet': {
        body+=rect(x-w*.43,y-h*.20,w*.86,h*.40,'#fff',ink,3,1.5)+rect(x-w*.43,y-h*.20,w*.43,h*.40,'#e76b6b',red,3,1)+rect(x,y-h*.20,w*.43,h*.40,'#83b5ee',blue,3,1)+text(x-w*.22,y+4,'N',15,'#fff','middle',800)+text(x+w*.22,y+4,'S',15,'#fff','middle',800);
        extraAnchors={north:pt(x-w*.43,y),south:pt(x+w*.43,y)};break;
      }
      case 'motor': case 'generator': {
        const r=Math.min(w,h)*.32;body+=circle(x,y,r,'#f8fafc',ink,2)+text(x,y+5,type==='motor'?'M':'G',22,blue,'middle',700)+line(x+r,y,x+w*.46,y,ink,4)+circle(x-w*.18,y+h*.37,3,ink,ink,1)+circle(x+w*.18,y+h*.37,3,ink,ink,1)+line(x-w*.18,y+h*.37,x-w*.18,y+h*.24,ink,1.5)+line(x+w*.18,y+h*.37,x+w*.18,y+h*.24,ink,1.5);
        if(type==='generator')body+=path(`M ${X(w*.22)} ${Y(-h*.28)} L ${X(w*.40)} ${Y(-h*.35)} L ${X(w*.43)} ${Y(-h*.20)}`,ink,3);
        extraAnchors={terminal1:pt(x-w*.18,y+h*.37),terminal2:pt(x+w*.18,y+h*.37),shaft:pt(x+w*.46,y)};break;
      }
      case 'speaker': {
        body+=rect(x-w*.44,y-h*.28,w*.17,h*.56,'#d1d9e4',ink,3,1.6)+`<path d="M ${X(-w*.27)} ${Y(-h*.18)} L ${X(w*.10)} ${Y(-h*.40)} L ${X(w*.20)} ${Y(h*.40)} L ${X(-w*.27)} ${Y(h*.18)} Z" fill="#b8c7d9" stroke="${ink}" stroke-width="2"/>`;
        body+=path(`M ${X(w*.26)} ${Y(-h*.25)} Q ${X(w*.47)} ${Y(0)} ${X(w*.26)} ${Y(h*.25)} M ${X(w*.34)} ${Y(-h*.35)} Q ${X(w*.63)} ${Y(0)} ${X(w*.34)} ${Y(h*.35)}`,blue,2);
        extraAnchors={coil:pt(x-w*.32,y),cone:pt(x+w*.15,y)};break;
      }
      case 'microphone': {
        body+=`<rect x="${X(-w*.17)}" y="${Y(-h*.39)}" width="${fmt(w*.34)}" height="${fmt(h*.48)}" rx="${fmt(w*.16)}" fill="#d8e1ec" stroke="${ink}" stroke-width="2"/>${line(x,y+h*.09,x,y+h*.32,ink,5)}${path(`M ${X(-w*.23)} ${Y(h*.23)} Q ${X(0)} ${Y(h*.47)} ${X(w*.23)} ${Y(h*.23)}`,ink,2)}${path(`M ${X(-w*.29)} ${Y(-h*.18)} q ${fmt(-w*.11)} ${fmt(h*.12)} 0 ${fmt(h*.24)} M ${X(w*.29)} ${Y(-h*.18)} q ${fmt(w*.11)} ${fmt(h*.12)} 0 ${fmt(h*.24)}`,blue,1.7)}`;
        extraAnchors={diaphragm:pt(x,y-h*.28),coil:pt(x,y+h*.25)};break;
      }
      case 'bell': {
        body+=`<path d="M ${X(-w*.31)} ${Y(h*.16)} Q ${X(-w*.25)} ${Y(-h*.05)} ${X(-w*.22)} ${Y(-h*.25)} Q ${X(0)} ${Y(-h*.48)} ${X(w*.22)} ${Y(-h*.25)} Q ${X(w*.25)} ${Y(-h*.05)} ${X(w*.31)} ${Y(h*.16)} Z" fill="#e7d6ad" stroke="${ink}" stroke-width="2"/>${line(x-w*.33,y+h*.17,x+w*.33,y+h*.17,ink,3)}${line(x,y+h*.17,x+w*.10,y+h*.42,red,2.5)}${circle(x+w*.10,y+h*.43,4,red,ink,1)}`;
        extraAnchors={coil:pt(x,y),striker:pt(x+w*.10,y+h*.43)};break;
      }
      case 'outlet': {
        body+=rect(x-w*.36,y-h*.43,w*.72,h*.86,'#f8fafc',ink,8,2)+circle(x-w*.15,y-h*.05,4,'#fff',ink,1.5)+circle(x+w*.15,y-h*.05,4,'#fff',ink,1.5)+`<path d="M ${X(-w*.08)} ${Y(h*.18)} L ${X(0)} ${Y(h*.08)} L ${X(w*.08)} ${Y(h*.18)} Z" fill="#fff" stroke="${ink}" stroke-width="1.5"/>`;
        extraAnchors={live:pt(x+w*.15,y-h*.05),neutral:pt(x-w*.15,y-h*.05),earth:pt(x,y+h*.16)};break;
      }
      case 'breaker': {
        body+=rect(x-w*.36,y-h*.43,w*.72,h*.86,'#e8eef5',ink,5,2)+rect(x-w*.18,y-h*.21,w*.36,h*.33,'#fff',muted,3,1.4)+line(x,y-h*.08,x+w*.16,y-h*.28,blue,4)+circle(x-w*.24,y+h*.28,3,red,ink,1)+circle(x+w*.24,y+h*.28,3,green,ink,1)+text(x,y+h*.19,String(p.state||'ON').toUpperCase(),9,muted,'middle',700);
        extraAnchors={input:pt(x-w*.36,y),output:pt(x+w*.36,y),toggle:pt(x+w*.16,y-h*.28)};break;
      }
      case 'plug': {
        body+=`<path d="M ${X(-w*.30)} ${Y(-h*.02)} Q ${X(-w*.30)} ${Y(-h*.34)} ${X(0)} ${Y(-h*.34)} Q ${X(w*.30)} ${Y(-h*.34)} ${X(w*.30)} ${Y(-h*.02)} L ${X(w*.24)} ${Y(h*.20)} L ${X(-w*.24)} ${Y(h*.20)} Z" fill="#dbe5ef" stroke="${ink}" stroke-width="2"/>${line(x-w*.13,y-h*.25,x-w*.13,y-h*.44,'#b8c1cb',5)+line(x+w*.13,y-h*.25,x+w*.13,y-h*.44,'#b8c1cb',5)+line(x,y-h*.24,x,y-h*.39,'#caa96b',4)+path(`M ${X(0)} ${Y(h*.20)} Q ${X(w*.10)} ${Y(h*.43)} ${X(w*.24)} ${Y(h*.45)}`,ink,4)}`;
        extraAnchors={live:pt(x-w*.13,y-h*.44),neutral:pt(x+w*.13,y-h*.44),earth:pt(x,y-h*.39),cable:pt(x+w*.24,y+h*.45)};break;
      }
      case 'eye': {
        body+=`<path d="M ${X(-w*.48)} ${Y(0)} Q ${X(0)} ${Y(-h*.48)} ${X(w*.48)} ${Y(0)} Q ${X(0)} ${Y(h*.48)} ${X(-w*.48)} ${Y(0)} Z" fill="#f8fafc" stroke="${ink}" stroke-width="2"/>${circle(x,y, h*.19,'#94c5db',ink,1.3)}${circle(x,y,h*.09,'#243247',ink,1)}${line(x+w*.28,y-h*.18,x+w*.40,y-h*.28,blue,1.5)}`;
        extraAnchors={opticalCenter:pt(x,y),retina:pt(x-w*.42,y),front:pt(x+w*.48,y)};break;
      }
      case 'prism': {
        const a=[x,y-h*.42],b=[x-w*.43,y+h*.34],c=[x+w*.43,y+h*.34];body+=`<polygon points="${a.join(',')} ${b.join(',')} ${c.join(',')}" fill="#c9e7f5" fill-opacity=".75" stroke="${ink}" stroke-width="2"/>`;
        extraAnchors={apex:pt(...a),leftBase:pt(...b),rightBase:pt(...c)};break;
      }
      case 'aperture': {
        body+=rect(x-w*.40,y-h*.43,w*.80,h*.86,'#64748b',ink,2,1.6)+rect(x-w*.08,y-h*.06,w*.16,h*.12,'#fff','#fff',0,0)+line(x-w*.46,y-h*.32,x-w*.08,y-h*.04,red,1.5)+line(x-w*.46,y+h*.32,x-w*.08,y+h*.04,red,1.5)+line(x+w*.08,y-h*.04,x+w*.46,y-h*.32,red,1.5)+line(x+w*.08,y+h*.04,x+w*.46,y+h*.32,red,1.5);
        extraAnchors={hole:pt(x,y),leftFace:pt(x-w*.40,y),rightFace:pt(x+w*.40,y)};break;
      }
      case 'camera': {
        body+=rect(x-w*.44,y-h*.30,w*.88,h*.60,'#dbe5ef',ink,5,2)+circle(x+w*.02,y,Math.min(w,h)*.21,'#94c5db',ink,2)+circle(x+w*.02,y,Math.min(w,h)*.10,'#243247',ink,1)+rect(x-w*.28,y-h*.41,w*.22,h*.10,'#94a3b8',ink,2,1.2)+line(x-w*.42,y-h*.43,x+w*.42,y-h*.43,muted,1.2);
        extraAnchors={lens:pt(x+w*.22,y),imagePlane:pt(x-w*.30,y),objectSide:pt(x-w*.44,y)};break;
      }
      case 'thermometer': {
        body+=rect(x-w*.15,y-h*.41,w*.30,h*.76,'#fff',ink,9,1.6)+rect(x-w*.055,y+h*.01,w*.11,h*.31,red,red,4,0)+circle(x,y+h*.34,w*.14,'#e76b6b',red,1)+line(x-w*.03,y-h*.22,x+w*.03,y-h*.22,muted,1.2);
        for(let i=0;i<6;i++)body+=line(x+w*.02,y-h*.28+i*h*.08,x+w*.11,y-h*.28+i*h*.08,muted,1);
        extraAnchors={bulb:pt(x,y+h*.34),top:pt(x,y-h*.41),mercuryTop:pt(x,y+h*.01)};break;
      }
      case 'burner': {
        body+=rect(x-w*.25,y+h*.20,w*.50,h*.20,'#cbd5e1',ink,4,1.5)+rect(x-w*.14,y-h*.02,w*.28,h*.25,'#9ca3af',ink,3,1.4)+`<path d="M ${X(0)} ${Y(-h*.08)} C ${X(-w*.28)} ${Y(-h*.23)} ${X(-w*.10)} ${Y(-h*.42)} ${X(0)} ${Y(-h*.48)} C ${X(w*.04)} ${Y(-h*.30)} ${X(w*.27)} ${Y(-h*.22)} ${X(0)} ${Y(-h*.08)} Z" fill="#f59e0b" stroke="#e36a38" stroke-width="1.5"/>`;
        extraAnchors={flameTip:pt(x,y-h*.48),wick:pt(x,y-h*.02),base:pt(x,y+h*.40)};break;
      }
      case 'ice': {
        body+=`<polygon points="${X(-w*.35)},${Y(-h*.30)} ${X(w*.02)},${Y(-h*.45)} ${X(w*.38)},${Y(-h*.25)} ${X(w*.31)},${Y(h*.25)} ${X(-w*.04)},${Y(h*.42)} ${X(-w*.40)},${Y(h*.18)}" fill="#d8effa" stroke="#6ba8cb" stroke-width="2"/><path d="M ${X(-w*.35)} ${Y(-h*.30)} L ${X(-w*.04)} ${Y(h*.04)} L ${X(w*.38)} ${Y(-h*.25)} M ${X(-w*.04)} ${Y(h*.04)} L ${X(w*.31)} ${Y(h*.25)}" fill="none" stroke="#8ac6e5" stroke-width="1.4"/>`;
        extraAnchors={top:pt(x,y-h*.42),bottom:pt(x,y+h*.42)};break;
      }
      case 'steam': {
        for(let i=0;i<3;i++){const xx=x+(i-1)*w*.22;body+=path(`M ${fmt(xx)} ${Y(h*.36)} C ${fmt(xx-w*.12)} ${Y(h*.18)} ${fmt(xx+w*.12)} ${Y(h*.02)} ${fmt(xx)} ${Y(-h*.12)} C ${fmt(xx-w*.10)} ${Y(-h*.25)} ${fmt(xx+w*.08)} ${Y(-h*.36)} ${fmt(xx)} ${Y(-h*.44)}`,muted,2.2);}
        extraAnchors={source:pt(x,y+h*.36),top:pt(x,y-h*.44)};break;
      }
      case 'flame': {
        body+=`<path d="M ${X(0)} ${Y(-h*.47)} C ${X(w*.24)} ${Y(-h*.18)} ${X(w*.36)} ${Y(h*.02)} ${X(w*.22)} ${Y(h*.29)} Q ${X(0)} ${Y(h*.47)} ${X(-w*.22)} ${Y(h*.29)} C ${X(-w*.38)} ${Y(h*.06)} ${X(-w*.12)} ${Y(-h*.10)} ${X(-w*.12)} ${Y(-h*.22)} Q ${X(-w*.02)} ${Y(-h*.12)} ${X(0)} ${Y(-h*.47)} Z" fill="#f59e0b" stroke="#e36a38" stroke-width="1.5"/><path d="M ${X(0)} ${Y(-h*.08)} Q ${X(w*.17)} ${Y(h*.15)} ${X(0)} ${Y(h*.31)} Q ${X(-w*.15)} ${Y(h*.13)} ${X(0)} ${Y(-h*.08)} Z" fill="#fde68a"/>`;
        extraAnchors={tip:pt(x,y-h*.47),base:pt(x,y+h*.40)};break;
      }
      case 'waveform': case 'wave': {
        const amp=n(p.amplitude,22),freq=clamp(n(p.frequency,2),1,8),left=x-w*.46,right=x+w*.46;
        if(type==='waveform')body+=line(left,y,right,y,muted,1.3)+line(x,y-h*.40,x,y+h*.40,muted,1.3);
        let d='';for(let i=0;i<=150;i++){const xx=left+(right-left)*i/150,yy=y-Math.sin(i/150*freq*2*Math.PI)*Math.min(amp,h*.38);d+=(i?' L ':'M ')+`${fmt(xx)} ${fmt(yy)}`;}
        body+=path(d,type==='waveform'?blue:red,2.4);
        if(type==='wave')body+=`<path d="M ${X(w*.35)} ${Y(-h*.20)} L ${X(w*.46)} ${Y(0)} L ${X(w*.35)} ${Y(h*.20)}" fill="none" stroke="${red}" stroke-width="2"/>`;
        extraAnchors={origin:pt(x,y),peak:pt(x-w*.25,y-amp),trough:pt(x+w*.25,y+amp),start:pt(left,y),end:pt(right,y),crest:pt(x-w*.25,y-amp)};break;
      }
      case 'ruler': {
        body+=rect(x-w*.47,y-h*.28,w*.94,h*.48,'#f3d7a4','#8f6f40',2,1.4);
        for(let i=0;i<=20;i++){const xx=x-w*.44+w*.88*i/20,thick=i%5===0?h*.23:(i%2===0?h*.15:h*.09);body+=line(xx,y-h*.27,xx,y-h*.27+thick,'#8f6f40',i%5===0?1.5:1);}
        extraAnchors={start:pt(x-w*.47,y),end:pt(x+w*.47,y),midpoint:pt(x,y)};break;
      }
      case 'stopwatch': {
        const r=Math.min(w,h)*.36;body+=circle(x,y+h*.03,r,'#f8fafc',ink,2)+rect(x-w*.10,y-h*.44,w*.20,h*.10,'#cbd5e1',ink,2,1.3)+line(x,y+h*.03,x+w*.18,y-h*.13,red,2)+circle(x,y+h*.03,3,ink,ink,1)+line(x-w*.20,y-h*.38,x-w*.31,y-h*.29,ink,2);
        extraAnchors={button:pt(x,y-h*.44),center:pt(x,y+h*.03)};break;
      }
      case 'balance': {
        body+=line(x,y-h*.28,x,y+h*.31,ink,4)+line(x-w*.22,y+h*.32,x+w*.22,y+h*.32,ink,4)+line(x-w*.42,y-h*.20,x+w*.42,y-h*.20,'#8b6f47',5)+circle(x,y-h*.20,4,'#e2c27e',ink,1.3);
        for(const side of [-1,1]){const px=x+side*w*.32;body+=line(px,y-h*.18,px,y+h*.09,muted,1.6)+path(`M ${fmt(px-w*.13)} ${Y(h*.10)} Q ${fmt(px)} ${Y(h*.28)} ${fmt(px+w*.13)} ${Y(h*.10)}`,ink,1.7);}
        extraAnchors={beamCenter:pt(x,y-h*.20),leftPan:pt(x-w*.32,y+h*.14),rightPan:pt(x+w*.32,y+h*.14)};break;
      }
      case 'spring-scale': {
        body+=rect(x-w*.25,y-h*.38,w*.50,h*.64,'#f8fafc',ink,4,1.7)+line(x,y-h*.44,x,y-h*.38,ink,3)+line(x,y-h*.33,x,y+h*.12,blue,2)+circle(x,y+h*.13,3,red,ink,1)+path(`M ${X(0)} ${Y(h*.26)} q ${fmt(-w*.17)} ${fmt(h*.06)} 0 ${fmt(h*.14)} q ${fmt(w*.17)} ${fmt(-h*.06)} 0 ${fmt(-h*.14)}`,ink,1.8);
        for(let i=0;i<7;i++)body+=line(x-w*.17,y-h*.25+i*h*.06,x-w*.05,y-h*.25+i*h*.06,muted,1);
        extraAnchors={hook:pt(x,y+h*.40),topRing:pt(x,y-h*.44),pointer:pt(x,y+h*.13)};break;
      }
      case 'tripod': case 'retort-stand': {
        body+=line(x-w*.22,y+h*.40,x-w*.22,y-h*.42,ink,4)+line(x-w*.38,y+h*.40,x+w*.16,y+h*.40,ink,4)+line(x-w*.22,y-h*.12,x+w*.32,y-h*.12,ink,3)+circle(x+w*.32,y-h*.12,4,'#cbd5e1',ink,1.2);
        if(type==='tripod')body+=line(x-w*.22,y+h*.40,x-w*.40,y+h*.47,ink,2)+line(x-w*.22,y+h*.40,x,y+h*.47,ink,2);
        else body+=line(x+w*.30,y-h*.12,x+w*.30,y+h*.03,ink,3);
        extraAnchors={clamp:pt(x+w*.32,y-h*.12),base:pt(x-w*.05,y+h*.40),rodTop:pt(x-w*.22,y-h*.42)};break;
      }
      case 'engine-cylinder': {
        body+=rect(x-w*.30,y-h*.38,w*.60,h*.72,'#e2e8f0',ink,3,2)+rect(x-w*.34,y-h*.03,w*.68,h*.12,'#9ca3af',ink,1,1.4)+line(x,y-h*.03,x,y-h*.30,ink,4)+line(x+w*.16,y-h*.41,x+w*.16,y-h*.25,red,2)+circle(x+w*.16,y-h*.42,3,red,ink,1);
        extraAnchors={piston:pt(x,y-h*.03),sparkPlug:pt(x+w*.16,y-h*.42),chamber:pt(x,y+h*.16)};break;
      }
      case 'turbine': case 'water-wheel': case 'fan': case 'gear': {
        const r=Math.min(w,h)*.36;body+=circle(x,y,r,'#f1f5f9',ink,2);
        const count=type==='gear'?12:(type==='fan'?4:8);
        for(let i=0;i<count;i++){const a=2*Math.PI*i/count;if(type==='gear'){const x1=x+Math.cos(a)*r*.62,y1=y+Math.sin(a)*r*.62,x2=x+Math.cos(a)*r*1.14,y2=y+Math.sin(a)*r*1.14;body+=line(x1,y1,x2,y2,ink,4);}else{const u=x+Math.cos(a)*r*.15,v=y+Math.sin(a)*r*.15,xx=x+Math.cos(a)*r*.90,yy=y+Math.sin(a)*r*.90;body+=line(u,v,xx,yy,type==='water-wheel'?'#9a6d35':blue,type==='fan'?7:3);}}
        body+=circle(x,y,r*.15,'#cbd5e1',ink,1.5);
        if(type==='water-wheel')body+=path(`M ${X(-w*.47)} ${Y(h*.25)} q ${fmt(w*.15)} ${fmt(-h*.1)} ${fmt(w*.30)} 0 t ${fmt(w*.30)} 0`,blue,2);
        extraAnchors={axle:pt(x,y),shaft:pt(x+w*.46,y),rim:pt(x+r,y),paddleTop:pt(x,y-r),hub:pt(x,y),bladeTip:pt(x,y-r),toothTop:pt(x,y-r*1.14)};break;
      }
      case 'solar-panel': {
        body+=`<polygon points="${X(-w*.44)},${Y(-h*.28)} ${X(w*.35)},${Y(-h*.40)} ${X(w*.44)},${Y(h*.22)} ${X(-w*.35)},${Y(h*.34)}" fill="#3e719b" stroke="${ink}" stroke-width="2"/>`;
        for(let i=1;i<5;i++){const xx=x-w*.44+w*.88*i/5;body+=line(xx,y-h*.29,xx+w*.09,y+h*.29,'#c7e6ff',1);}
        for(let i=1;i<3;i++)body+=line(x-w*.40,y-h*.28+h*.60*i/3,x+w*.40,y-h*.28+h*.60*i/3,'#c7e6ff',1);
        body+=line(x-w*.15,y+h*.35,x-w*.22,y+h*.46,ink,2)+line(x+w*.15,y+h*.32,x+w*.22,y+h*.46,ink,2);
        extraAnchors={terminal1:pt(x-w*.15,y+h*.35),terminal2:pt(x+w*.15,y+h*.32),center:pt(x,y)};break;
      }
      case 'flow-box': {
        body+=rect(x-w*.32,y-h*.28,w*.64,h*.56,'#f8fafc',ink,5,1.7)+text(x,y+5,label||'能量转化',13,ink,'middle',700)+line(x-w*.48,y,x-w*.33,y,blue,2.5)+`<path d="M ${X(-w*.39)} ${Y(-h*.08)} L ${X(-w*.32)} ${Y(0)} L ${X(-w*.39)} ${Y(h*.08)}" fill="none" stroke="${blue}" stroke-width="2"/>`+line(x+w*.33,y,x+w*.48,y,green,2.5)+`<path d="M ${X(w*.40)} ${Y(-h*.08)} L ${X(w*.48)} ${Y(0)} L ${X(w*.40)} ${Y(h*.08)}" fill="none" stroke="${green}" stroke-width="2"/>`;
        extraAnchors={input:pt(x-w*.48,y),output:pt(x+w*.48,y)};break;
      }
      case 'wind-turbine': {
        body+=line(x,y+h*.12,x,y+h*.45,ink,5)+circle(x,y-h*.12,w*.06,'#cbd5e1',ink,1.5);
        for(let i=0;i<3;i++){const a=-Math.PI/2+i*2*Math.PI/3;const x2=x+Math.cos(a)*w*.40,y2=y-h*.12+Math.sin(a)*h*.35;body+=`<path d="M ${X(0)} ${Y(-h*.12)} Q ${fmt(x+Math.cos(a+.3)*w*.20)} ${fmt(y-h*.12+Math.sin(a+.3)*h*.18)} ${fmt(x2)} ${fmt(y2)} Q ${fmt(x+Math.cos(a-.25)*w*.13)} ${fmt(y-h*.12+Math.sin(a-.25)*h*.12)} ${X(0)} ${Y(-h*.12)} Z" fill="#cbd5e1" stroke="${ink}" stroke-width="1.3"/>`;}
        extraAnchors={hub:pt(x,y-h*.12),base:pt(x,y+h*.45)};break;
      }
      case 'safety-belt': {
        body+=rect(x-w*.35,y-h*.38,w*.70,h*.80,'#eef2f7',ink,5,2)+path(`M ${X(-w*.24)} ${Y(-h*.28)} L ${X(w*.19)} ${Y(h*.22)}`,red,5)+path(`M ${X(w*.21)} ${Y(-h*.27)} L ${X(-w*.14)} ${Y(h*.24)}`,red,5)+rect(x-w*.08,y+h*.11,w*.16,h*.17,'#cbd5e1',ink,2,1.3)+circle(x,y-h*.25,h*.07,'#f4cfad',ink,1.2);
        extraAnchors={shoulder:pt(x-w*.22,y-h*.27),hip:pt(x+w*.13,y+h*.23),anchor:pt(x,y+h*.38)};break;
      }
      case 'spring-block': {
        const springEnd=x-w*.12, blockX=x+w*.22;body+=path(`M ${X(-w*.45)} ${Y(0)} L ${fmt(springEnd)} ${fmt(y)}`,ink,2)+path(`M ${fmt(springEnd)} ${Y(0)} ${Array.from({length:7},(_,i)=>`L ${fmt(springEnd+(i+1)*w*.033)} ${fmt(y+(i%2? -1:1)*h*.12)}`).join(' ')} L ${fmt(blockX-w*.13)} ${Y(0)}`,blue,2)+rect(blockX-w*.13,y-h*.18,w*.26,h*.36,'#8fb7e8',ink,3,1.5);
        extraAnchors={springEnd:pt(springEnd,y),blockCenter:pt(blockX,y)};break;
      }
      case 'headrest': {
        body+=rect(x-w*.32,y-h*.34,w*.64,h*.32,'#bfc9d5',ink,8,2)+line(x,y-h*.02,x,y+h*.42,ink,5)+line(x-w*.23,y+h*.42,x+w*.23,y+h*.42,ink,4)+circle(x,y+h*.12,h*.12,'#f4cfad',ink,1.2);
        extraAnchors={contact:pt(x,y-h*.10),mount:pt(x,y+h*.42)};break;
      }
      case 'lamp-house': {
        body+=`<path d="M ${X(-w*.22)} ${Y(-h*.28)} Q ${X(-w*.38)} ${Y(-h*.03)} ${X(-w*.20)} ${Y(h*.12)} L ${X(-w*.12)} ${Y(h*.25)} L ${X(w*.12)} ${Y(h*.25)} L ${X(w*.20)} ${Y(h*.12)} Q ${X(w*.38)} ${Y(-h*.03)} ${X(w*.22)} ${Y(-h*.28)} Q ${X(0)} ${Y(-h*.44)} ${X(-w*.22)} ${Y(-h*.28)} Z" fill="#fff2b8" stroke="${ink}" stroke-width="2"/>${path(`M ${X(-w*.10)} ${Y(-h*.02)} L ${X(w*.10)} ${Y(h*.06)} M ${X(-w*.10)} ${Y(h*.06)} L ${X(w*.10)} ${Y(-h*.02)}`,red,1.6)}${line(x-w*.12,y+h*.26,x-w*.10,y+h*.43,ink,3)+line(x+w*.12,y+h*.26,x+w*.10,y+h*.43,ink,3)}`;
        extraAnchors={terminal1:pt(x-w*.10,y+h*.43),terminal2:pt(x+w*.10,y+h*.43),filament:pt(x,y)};break;
      }
      default: {
        body+=rect(x-w/2,y-h/2,w,h,'#f8fafc',ink,6,2)+text(x,y+5,label||type,14,ink,'middle',600);
      }
    }
    if(label && !['meter','flow-box','lamp-house'].includes(type)) body+=text(x,y+h*.55,label,Math.max(10,Math.min(14,w/10)),ink,'middle',600);
    const anchors=Object.assign(commonAnchors(x,y,w,h),extraAnchors);
    return baseResult(`<g class="component extra-${esc(type)}">${body}</g>`,anchors,{x:left,y:top,width:w,height:h});
  }

  const RENDERERS = {
    ground:drawGround, ceiling:drawCeiling, wall:drawWall, incline:drawIncline, block:drawBlock, ball:drawBall,
    pulley:drawPulley, rope:drawRope, spring:drawSpring, 'force-arrow':drawForceArrow, dimension:drawDimension,
    'angle-arc':drawAngleArc, battery:drawBattery, resistor:drawResistor, lamp:drawLamp, switch:drawSwitch,
    lens:drawLens, mirror:drawMirror, ray:drawRay, text:drawText, 'object-arrow':drawObjectArrow, screen:drawScreen,
    ...Object.fromEntries(EXTRA_DEFS.map(d=>[d.id, opts=>drawExtraComponent(d.id, opts)]))
  };

  function defaultsFor(type) {
    const meta=META[type]; if(!meta) throw new Error(`Unknown physics component type: ${type}`);
    const d={};for(const [k,v] of Object.entries(meta.params||{}))d[k]=v.default;return d;
  }
  function paramsFor(type,node) {
    const p=Object.assign({},defaultsFor(type),node.params||{});
    for(const [k,v] of Object.entries(node)) if(!['id','type','params','placement','place','attach','hangingFrom','restingOn','at','drop','opticalImageOf','imageOf','lens','layout','z','labelAvoid','connector'].includes(k)) p[k]=v;
    return p;
  }
  function renderComponent(type, options={}) {
    const p=Object.assign(defaultsFor(type),options||{});p.x=n(p.x);p.y=n(p.y);
    return RENDERERS[type](p);
  }
  function parseRef(ref) {
    if(typeof ref==='object'&&ref) return {node:ref.node||ref.id,anchor:ref.anchor||'center',relation:ref.relation,at:ref.at};
    const s=String(ref||'');const i=s.lastIndexOf('.');return i<0?{node:s,anchor:'center'}:{node:s.slice(0,i),anchor:s.slice(i+1)};
  }
  function getNodeAnchor(nodeId,anchor,rendered) {
    const rr=rendered[nodeId]; if(!rr)throw new Error(`Anchor refers to missing or unplaced node '${nodeId}'`);
    const key=anchor||'center'; if(rr.anchors[key])return rr.anchors[key];
    if(key==='surfaceAt' && rr.anchors._surface)return rr.anchors._surface;
    throw new Error(`Node '${nodeId}' (type ${rr.type}) has no anchor '${key}'. Available: ${Object.keys(rr.anchors).filter(k=>!k.startsWith('_')).join(', ')}`);
  }
  function numericParam(node,k,def){const p=paramsFor(node.type,node);return n(p[k],def);}
  function guessDims(node) {
    const p=paramsFor(node.type,node),t=node.type;
    if(t==='ceiling'||t==='ground')return [n(p.length,620),8];
    if(t==='wall')return [10,n(p.height,360)];
    if(t==='pulley'||t==='ball')return [2*n(p.radius,40),2*n(p.radius,40)];
    if(t==='block')return [n(p.width,64),n(p.height,48)];
    if(t==='incline')return [n(p.length,470)*Math.cos(n(p.angle,28)*Math.PI/180),n(p.length,470)*Math.sin(n(p.angle,28)*Math.PI/180)+n(p.thickness,24)];
    if(t==='lens'||t==='mirror'||t==='screen')return [10,n(p.height,140)];
    if(t==='battery')return p.orientation==='horizontal'?[n(p.length,54),24]:[24,n(p.length,54)];
    if(t==='resistor')return p.orientation==='vertical'?[n(p.height,22),n(p.length,64)]:[n(p.length,64),n(p.height,22)];
    if(t==='lamp')return [2*n(p.radius,20),2*n(p.radius,20)];
    if(t==='switch')return p.orientation==='vertical'?[24,n(p.length,52)]:[n(p.length,52),24];
    if(t==='object-arrow')return [20,n(p.height,80)];
    if(t==='spring')return p.orientation==='horizontal'?[n(p.length,100),20]:[20,n(p.length,100)];
    if(EXTRA_IDS.has(t)) { const d=META[t]; return [n(p.width,d.defaultSize[0]),n(p.height,d.defaultSize[1])]; }
    return [80,30];
  }
  function pointOnSupport(node, pos, at) {
    const p=paramsFor(node.type,node),f=clamp(n(at,0.5),0,1);
    if(node.type==='incline') {const L=n(p.length,470),a=n(p.angle,28)*Math.PI/180;return pt(pos.x+L*f*Math.cos(a),pos.y-L*f*Math.sin(a));}
    if(['ceiling','ground'].includes(node.type))return pt(pos.x+(f-.5)*n(p.length,620),pos.y);
    if(node.type==='wall')return pt(pos.x,pos.y+(f-.5)*n(p.height,360));
    return pt(pos.x+(f-.5)*guessDims(node)[0],pos.y);
  }
  function localAnchor(type, params, anchor) {
    const r=RENDERERS[type](Object.assign({},defaultsFor(type),params||{},{x:0,y:0}));
    return r.anchors[anchor||'center']||[0,0];
  }
  function assignPlace(node, pos, positions) {
    const pl=node.placement||node.place; if(!pl)return false;
    if(pl.relativeTo) {
      const base=positions[pl.relativeTo];if(!base)return false;
      const rel=pl.relation||'rightOf',gap=n(pl.gap,80);let x=base.x,y=base.y;
      const bp=positions[pl.relativeTo];
      if(rel==='leftOf')x=bp.x-gap;else if(rel==='rightOf')x=bp.x+gap;else if(rel==='above')y=bp.y-gap;else if(rel==='below')y=bp.y+gap;
      if(pl.align==='axis'||pl.align==='center') { if(rel==='leftOf'||rel==='rightOf')y=bp.y; else x=bp.x; }
      const [w,h]=guessDims(node);const anchor=pl.anchor||'base',local=localAnchor(node.type,paramsFor(node.type,node),anchor);
      positions[node.id]={x:x-local[0],y:y-local[1]};return true;
    }
    const [w,h]=guessDims(node),region=pl.region||'center',margin=n(pl.margin,54),align=pl.align||'center';let x=1000/2,y=600/2;
    // canvas dimensions are injected by the caller.
    const W=positions.__canvas.width,H=positions.__canvas.height;
    if(node.type==='ceiling') {x=W/2;y=margin+12;}
    else if(node.type==='ground') {x=W/2;y=H-margin;}
    else if(node.type==='wall') {x=margin+10;y=H/2;}
    else if(node.type==='incline') {
      const p=paramsFor(node.type,node),L=n(p.length,470),a=n(p.angle,28)*Math.PI/180;
      x=(W-L*Math.cos(a))/2-margin*.1;y=H-margin;
    } else {
      if(region==='top'){y=margin+h/2;} else if(region==='bottom'){y=H-margin-h/2;} else if(region==='left'){x=margin+w/2;} else if(region==='right'){x=W-margin-w/2;} else if(region==='upper-left'){x=margin+w/2;y=margin+h/2;} else if(region==='upper-right'){x=W-margin-w/2;y=margin+h/2;} else if(region==='lower-left'){x=margin+w/2;y=H-margin-h/2;} else if(region==='lower-right'){x=W-margin-w/2;y=H-margin-h/2;}
      if(align==='left')x=margin+w/2; else if(align==='right')x=W-margin-w/2; else if(align==='top')y=margin+h/2; else if(align==='bottom')y=H-margin-h/2;
    }
    positions[node.id]={x,y};return true;
  }
  function placeScene(scene) {
    const W=n(scene.canvas&&scene.canvas.width,1000),H=n(scene.canvas&&scene.canvas.height,600);
    const positions={__canvas:{width:W,height:H}},nodeById=Object.fromEntries((scene.nodes||[]).map(v=>[v.id,v]));
    // Root/region placements first; unplaced nodes use a semantic region, never a scene coordinate.
    for(const node of scene.nodes||[]) {
      if(node.placement||node.place) assignPlace(node,positions,positions);
      else if(node.type==='ceiling') assignPlace(Object.assign({placement:{region:'top'}},node),positions,positions);
      else if(node.type==='ground') assignPlace(Object.assign({placement:{region:'bottom'}},node),positions,positions);
      else if(node.type==='incline') assignPlace(Object.assign({placement:{region:'bottom'}},node),positions,positions);
      else if(node.type==='lens') assignPlace(Object.assign({placement:{region:'center'}},node),positions,positions);
    }
    // Circuit diagrams are a semantic layout group; component centers are computed from their side roles.
    for(const circuit of scene.circuits||[]) {
      const boxW=Math.min(W*n(circuit.widthRatio,.66),n(circuit.maxWidth,700)),boxH=Math.min(H*n(circuit.heightRatio,.56),n(circuit.maxHeight,300));
      const cx=W/2,cy=H/2,left=cx-boxW/2,right=cx+boxW/2,top=cy-boxH/2,bottom=cy+boxH/2;
      for(const m0 of circuit.members||[]) {
        const m=typeof m0==='string'?{node:m0}:m0,id=m.node||m.id,node=nodeById[id];if(!node)continue;
        const side=m.side||'top';const offset=n(m.offset,0);let x=cx,y=cy;
        if(side==='left'){x=left;y=cy+offset;}
        else if(side==='right'){x=right;y=cy+offset;}
        else if(side==='top'){x=cx+offset;y=top;}
        else if(side==='bottom'){x=cx+offset;y=bottom;}
        if(!positions[id])positions[id]={x,y};else positions[id]={x,y};
        if(['left','right'].includes(side)&&['battery','resistor','switch','lamp'].includes(node.type)) node.__orientation='vertical';
        if(['top','bottom'].includes(side)&&['battery','resistor','switch','lamp'].includes(node.type)) node.__orientation='horizontal';
      }
    }
    const getRendered=(id)=>{const node=nodeById[id],p=positions[id];if(!node||!p)return null;const pars=paramsFor(node.type,node);if(node.__orientation)pars.orientation=node.__orientation;return Object.assign({type:node.type},RENDERERS[node.type](Object.assign({},pars,p)));};
    const renderedNow=()=>{const o={};for(const id of Object.keys(nodeById)){const r=getRendered(id);if(r)o[id]=r;}return o;};
    // Resolve explicit relative positions, attachments, hanging and surface contacts until stable.
    for(let pass=0;pass<4;pass++) {
      for(const node of scene.nodes||[]) {
        const id=node.id;
        const pl=node.placement||node.place;
        if(pl&&pl.relativeTo) {assignPlace(node,positions,positions);continue;}
        if(node.attach) {
          const a=node.attach,to=nodeById[a.to],tp=positions[a.to];if(!to||!tp)continue;
          const target=pointOnSupport(to,tp,a.at);
          const anchor=a.attachAnchor||a.anchor||(node.type==='pulley'?'top':'center');
          const pars=paramsFor(node.type,node);if(node.__orientation)pars.orientation=node.__orientation;
          const la=localAnchor(node.type,pars,anchor);
          positions[id]={x:target[0]-la[0],y:target[1]-la[1]};
        }
      }
      const rr=renderedNow();
      for(const node of scene.nodes||[]) {
        const id=node.id;
        let hang=node.hangingFrom;
        if(hang) {
          const ref=typeof hang==='string'?parseRef(hang):{node:hang.node,anchor:hang.anchor||'center'};
          const parent=rr[ref.node];if(!parent)continue;
          const pa=parent.anchors[ref.anchor]||parent.anchors.center;
          const drop=n(typeof hang==='object'?hang.drop:node.drop,120);
          const childAnchor=(typeof hang==='object'&&hang.attachAnchor)||node.attachAnchor||'top';
          const cp=paramsFor(node.type,node);if(node.__orientation)cp.orientation=node.__orientation;
          const la=localAnchor(node.type,cp,childAnchor);
          positions[id]={x:pa[0]-la[0],y:pa[1]+drop-la[1]};
        }
        const rest=node.restingOn;
        if(rest) {
          const r=typeof rest==='string'?{node:rest,at:node.at}:rest;const parent=nodeById[r.node],pp=positions[r.node];if(!parent||!pp||parent.type!=='incline')continue;
          const p=paramsFor('incline',parent),L=n(p.length,470),ang=n(p.angle,28)*Math.PI/180,f=clamp(n(r.at,.55),0,1),sx=pp.x+L*f*Math.cos(ang),sy=pp.y-L*f*Math.sin(ang);
          const bpar=paramsFor(node.type,node);const h=n(bpar.height,48),w=n(bpar.width,64),rot=-n(p.angle,28);const la=localAnchor(node.type,Object.assign({},bpar,{angle:rot}), 'center');
          // Place the center just above the ramp surface along the ramp's outward normal.
          const nx=-Math.sin(ang),ny=-Math.cos(ang);positions[id]={x:sx+nx*(h/2+1),y:sy+ny*(h/2+1)};node.__angle=rot;
        }
      }
    }
    // Lens imaging relation: image position/size is solved using the thin-lens equation.
    for(const optic of scene.optics||[]) {
      if(optic.type!=='convex-lens')continue;
      const lensNode=nodeById[optic.lens],objNode=nodeById[optic.object],imgNode=nodeById[optic.image];if(!lensNode||!objNode||!imgNode||!positions[optic.lens]||!positions[optic.object])continue;
      const lensPos=positions[optic.lens],objPos=positions[optic.object],lp=paramsFor('lens',lensNode),op=paramsFor('object-arrow',objNode),f=n(optic.focalLength, n(lp.focalLength,70)),u=Math.abs(lensPos.x-objPos.x),den=u-f;
      const v=Math.abs(den)<1e-6?W*2:f*u/den;
      const vx=lensPos.x+v, imageH=Math.abs(n(op.height,80)*v/(u||1));
      positions[optic.image]={x:vx,y:lensPos.y};imgNode.__imageParams={height:clamp(imageH,10,H*.8),inverted:v>0};optic.__computed={u,v,f};
    }
    // Provide stable fallback placement for any decorative nodes still unplaced, using an auto-grid.
    let free=(scene.nodes||[]).filter(nd=>!positions[nd.id]&&!nd.__skip);if(free.length){const cols=Math.ceil(Math.sqrt(free.length)),rows=Math.ceil(free.length/cols);free.forEach((nd,i)=>positions[nd.id]={x:W*(i%cols+1)/(cols+1),y:H*(Math.floor(i/cols)+1)/(rows+1)});}
    // Render final anchors; all public anchors are absolute canvas coordinates.
    const rendered={};for(const node of scene.nodes||[]){const p=positions[node.id];if(!p)continue;let pars=paramsFor(node.type,node);if(node.__orientation)pars.orientation=node.__orientation;if(node.__angle!==undefined&&node.type==='block')pars.angle=node.__angle;if(node.__imageParams)pars=Object.assign(pars,node.__imageParams);const rr=RENDERERS[node.type](Object.assign({},pars,p));rendered[node.id]=Object.assign({id:node.id,type:node.type,z:n(node.z,META[node.type]?META[node.type].z:20),params:pars},rr);}
    return {width:W,height:H,positions,rendered,nodeById};
  }
  function refPoint(ref, layout) {
    const p=parseRef(ref),node=layout.rendered[p.node];if(!node)throw new Error(`Missing reference '${typeof ref==='string'?ref:JSON.stringify(ref)}'`);
    const key=p.anchor||'center';if(node.anchors[key])return node.anchors[key];throw new Error(`Missing anchor '${p.node}.${key}'`);
  }
  function renderPulleyRope(rope, layout) {
    const rnode=layout.rendered[rope.pulley];if(!rnode)throw new Error(`Rope '${rope.id}' refers to missing pulley '${rope.pulley}'`);
    const c=rnode.anchors.center,params=rnode.params,r=n(params.radius,40),wrap=rope.wrap||'top',sweep=wrap==='bottom'?0:1;
    const left=[c[0]-r,c[1]],right=[c[0]+r,c[1]];let start,end,d;
    if(rope.leftEnd&&rope.rightEnd) {
      start=refPoint(rope.leftEnd,layout);end=refPoint(rope.rightEnd,layout);
      const ltx=[c[0]-r,c[1]],rtx=[c[0]+r,c[1]];
      d=`M ${fmt(start[0])} ${fmt(start[1])} L ${fmt(ltx[0])} ${fmt(ltx[1])} A ${fmt(r)} ${fmt(r)} 0 0 ${sweep} ${fmt(rtx[0])} ${fmt(rtx[1])} L ${fmt(end[0])} ${fmt(end[1])}`;
    } else {
      const ceiling=rope.fixedEnd&&layout.rendered[rope.fixedEnd.node||rope.fixedEnd];
      const lineY=ceiling?(ceiling.anchors.bottom||ceiling.anchors.center)[1]:Math.max(12,c[1]-r*2.2);
      const xL=c[0]-r,xR=c[0]+r;
      const fixedSide=rope.fixedSide||'left';
      if(fixedSide==='right') { start=[xR,lineY];end=[xL,lineY];d=`M ${fmt(start[0])} ${fmt(start[1])} L ${fmt(xR)} ${fmt(c[1])} A ${fmt(r)} ${fmt(r)} 0 0 ${sweep} ${fmt(xL)} ${fmt(c[1])}`; }
      else { start=[xL,lineY];end=[xR,lineY];d=`M ${fmt(start[0])} ${fmt(start[1])} L ${fmt(xL)} ${fmt(c[1])} A ${fmt(r)} ${fmt(r)} 0 0 ${sweep} ${fmt(xR)} ${fmt(c[1])}`; }
      if(rope.freeEnd) { const ep=refPoint(rope.freeEnd,layout);d+=` L ${fmt(ep[0])} ${fmt(ep[1])}`;end=ep; }
      else if(rope.freeEndDrop) {const ep=[fixedSide==='right'?xL:xR,lineY+n(rope.freeEndDrop,18)];d+=` L ${fmt(ep[0])} ${fmt(ep[1])}`;end=ep;}
      else { const ep=[fixedSide==='right'?xL:xR,lineY];d+=` L ${fmt(ep[0])} ${fmt(ep[1])}`;end=ep; }
    }
    return {svg:`<path class="rope-route" d="${d}" fill="none" stroke="${esc(rope.color||COLORS.wire)}" stroke-width="${fmt(n(rope.strokeWidth,3))}" stroke-linecap="round" stroke-linejoin="round"/>`,start,end};
  }
  function routeConnection(conn, layout) {
    const a=refPoint(conn.from,layout),b=refPoint(conn.to,layout);const pa=parseRef(conn.from),pb=parseRef(conn.to);
    let pts;
    if(conn.route==='direct')pts=[a,b];
    else if(conn.route==='via'&&Array.isArray(conn.via))pts=[a,...conn.via,b];
    else {
      const fromSide=pa.anchor,toSide=pb.anchor;
      if((['left','right','terminal1','terminal2'].includes(fromSide)&&['top','bottom'].includes(toSide))||(['top','bottom'].includes(fromSide)&&['left','right','terminal1','terminal2'].includes(toSide))) pts=[a,[a[0],b[1]],b];
      else pts=[a,[b[0],a[1]],b];
    }
    return `<path class="wire-route" d="M ${pts.map(p=>`${fmt(p[0])} ${fmt(p[1])}`).join(' L ')}" fill="none" stroke="${esc(conn.color||COLORS.wire)}" stroke-width="${fmt(n(conn.strokeWidth,2.5))}" stroke-linecap="round" stroke-linejoin="round"/>`;
  }
  function renderOptics(optic, layout) {
    const L=layout.rendered[optic.lens],O=layout.rendered[optic.object],I=layout.rendered[optic.image];if(!L||!O||!I)return '';
    const lc=L.anchors.center,ot=O.anchors.tip,it=I.anchors.tip,f=n(optic.focalLength,L.params.focalLength||70),W=layout.width;
    const parts=[];
    parts.push(`<line x1="0" y1="${fmt(lc[1])}" x2="${fmt(W)}" y2="${fmt(lc[1])}" stroke="#a5b4c4" stroke-width="1.3" stroke-dasharray="6 5"/>`);
    parts.push(`<g fill="#3b879e"><circle cx="${fmt(lc[0]-f)}" cy="${fmt(lc[1])}" r="3.5"/><circle cx="${fmt(lc[0]+f)}" cy="${fmt(lc[1])}" r="3.5"/></g>`);
    parts.push(`<text x="${fmt(lc[0]-f)}" y="${fmt(lc[1]+18)}" font-size="12" text-anchor="middle" fill="#3b879e">F</text><text x="${fmt(lc[0]+f)}" y="${fmt(lc[1]+18)}" font-size="12" text-anchor="middle" fill="#3b879e">F</text>`);
    const rayTypes=optic.rays||['parallel','center'];
    if(rayTypes.includes('parallel')) {
      const ix=lc[0],iy=ot[1];parts.push(`<path d="M ${fmt(ot[0])} ${fmt(ot[1])} L ${fmt(ix)} ${fmt(iy)} L ${fmt(it[0])} ${fmt(it[1])}" fill="none" stroke="${COLORS.ray}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><path d="M ${fmt(it[0]-6)} ${fmt(it[1]-2)} L ${fmt(it[0])} ${fmt(it[1])} L ${fmt(it[0]-2)} ${fmt(it[1]-6)}" fill="none" stroke="${COLORS.ray}" stroke-width="2"/>`);
    }
    if(rayTypes.includes('center')) parts.push(`<path d="M ${fmt(ot[0])} ${fmt(ot[1])} L ${fmt(lc[0])} ${fmt(lc[1])} L ${fmt(it[0])} ${fmt(it[1])}" fill="none" stroke="${COLORS.blue}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`);
    return `<g class="optical-layout">${parts.join('')}</g>`;
  }
  function renderForce(force, layout) {
    const on=layout.rendered[force.on];if(!on)return '';
    const anchor=force.anchor||((force.type==='gravity')?'center':'center');const start=on.anchors[anchor]||on.anchors.center;let dx=n(force.dx,0),dy=n(force.dy,0),len=n(force.length,58);
    if(force.vector){dx=n(force.vector[0]);dy=n(force.vector[1]);}
    else if(force.type==='gravity'){dx=0;dy=len;}
    else if(force.type==='tension'||force.type==='normal-up'){dx=0;dy=-len;}
    else if(force.type==='normal'){const ramp=layout.rendered[force.relativeTo];if(ramp&&ramp.params){const a=n(ramp.params.angle,28)*Math.PI/180;dx=-Math.sin(a)*len;dy=-Math.cos(a)*len;}else{dx=-len*.7;dy=-len*.7;}}
    else if(force.type==='friction'){dx=n(force.direction,-1)*len;dy=0;}
    else if(force.type==='applied'){dx=len;dy=-len*.4;}
    if(!dx&&!dy)dy=-len;
    const ex=start[0]+dx,ey=start[1]+dy,color=force.color||(force.type==='gravity'?COLORS.red:COLORS.green),label=force.label||({gravity:'G',tension:'T',normal:'N',friction:'f',applied:'F'}[force.type]||'F');
    const tx=ex+(Math.abs(dx)<4?9:(dx>0?7:-7)),ty=ey+(dy>0?17:-8);
    return `<g class="force-vector">${arrowSvg(start[0],start[1],ex,ey,color,2.8,9)}<text x="${fmt(tx)}" y="${fmt(ty)}" font-size="16" font-weight="700" fill="${esc(color)}">${esc(label)}</text></g>`;
  }
  function renderLeverDiagram(diagram,layout) {
    const lever=layout.rendered[diagram.lever],pivot=layout.rendered[diagram.pivot]; if(!lever||!pivot)return '';
    const O=pivot.anchors.apex||pivot.anchors.center,parts=[];
    for(const f of diagram.forces||[]) {
      const P=refPoint(f.at,layout),v=f.vector||[0,-60],vx=n(v[0]),vy=n(v[1]),den=vx*vx+vy*vy||1;
      const scale=Math.sqrt(den),ex=P[0]+vx/scale*n(f.length,66),ey=P[1]+vy/scale*n(f.length,66);
      const dot=((O[0]-P[0])*vx+(O[1]-P[1])*vy)/den,q=[P[0]+dot*vx,P[1]+dot*vy];
      if(diagram.showArms!==false) {
        parts.push(`<line x1="${fmt(O[0])}" y1="${fmt(O[1])}" x2="${fmt(q[0])}" y2="${fmt(q[1])}" stroke="${esc(f.armColor||'#64748b')}" stroke-width="1.8" stroke-dasharray="5 5"/>`);
        const dx=q[0]-O[0],dy=q[1]-O[1],len=Math.sqrt(dx*dx+dy*dy)||1,ux=dx/len,uy=dy/len,px=-uy*5,py=ux*5;
        parts.push(`<path d="M ${fmt(q[0]+px)} ${fmt(q[1]+py)} L ${fmt(q[0]-px)} ${fmt(q[1]-py)}" stroke="#64748b" stroke-width="1.6" fill="none"/>`);
        parts.push(`<text x="${fmt((O[0]+q[0])/2)}" y="${fmt((O[1]+q[1])/2-7)}" font-size="13" fill="#475569" text-anchor="middle">l${esc(String(f.label||'').replace(/[^0-9₁₂]/g,''))}</text>`);
      }
      parts.push(arrowSvg(P[0],P[1],ex,ey,f.color||COLORS.red,2.8,9));
      parts.push(`<text x="${fmt(ex+7)}" y="${fmt(ey-7)}" font-size="15" font-weight="700" fill="${esc(f.color||COLORS.red)}">${esc(f.label||'F')}</text>`);
    }
    return parts.join('');
  }
  function renderConnectors(scene,layout) {
    return (scene.connectors||[]).map(c=>routeConnection({from:c.from,to:c.to,route:c.route||'direct',color:c.color||COLORS.muted,strokeWidth:c.strokeWidth||2,via:c.via},layout)).join('');
  }
  function renderScene(scene, options={}) {
    const layout=placeScene(scene),W=layout.width,H=layout.height;let layers=[];
    layers.push(`<rect width="${W}" height="${H}" fill="${esc(scene.background||'#ffffff')}"/>`);
    // Wires, ropes and rays sit behind the components.
    const behind=[];
    for(const c of scene.connections||[]) {try{behind.push(routeConnection(c,layout));}catch(e){if(options.strict)throw e;}}
    for(const r of scene.ropes||[]) {try{behind.push(renderPulleyRope(r,layout).svg);}catch(e){if(options.strict)throw e;}}
    behind.push(renderConnectors(scene,layout));
    for(const optic of scene.optics||[]) behind.push(renderOptics(optic,layout));
    if(behind.length)layers.push(`<g class="connections">${behind.join('')}</g>`);
    const nodes=Object.values(layout.rendered).sort((a,b)=>a.z-b.z);
    layers.push(`<g class="scene-components">${nodes.map(r=>`<g data-node="${esc(r.id)}">${r.svg}</g>`).join('')}</g>`);
    if(scene.forces&&scene.forces.length)layers.push(`<g class="scene-forces">${scene.forces.map(f=>renderForce(f,layout)).join('')}</g>`);
    if(scene.leverDiagrams&&scene.leverDiagrams.length)layers.push(`<g class="lever-diagrams">${scene.leverDiagrams.map(d=>renderLeverDiagram(d,layout)).join('')}</g>`);
    if(scene.annotations&&scene.annotations.length) {
      layers.push(`<g class="scene-annotations">${scene.annotations.map(a=>{const p=a.anchor?refPoint(a.anchor,layout):(a.place?null:[W/2,24]);const x=p?p[0]+n(a.offsetX):W/2,y=p?p[1]+n(a.offsetY):24;return drawText({x,y,text:a.text||'',fontSize:n(a.fontSize,14),color:a.color||COLORS.ink,anchor:a.anchorText||'middle'}).svg;}).join('')}</g>`);
    }
    return {svg:`<svg xmlns="${NS}" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${esc(scene.title||scene.id||'Physics scene')}"><style>text{font-family:Arial,'Noto Sans SC','Microsoft YaHei',sans-serif}.component{vector-effect:non-scaling-stroke}.wire-route,.rope-route{vector-effect:non-scaling-stroke}</style>${layers.join('')}</svg>`,layout};
  }

  const SCENES = {
    'fixed-pulley': {
      id:'fixed-pulley',title:'定滑轮：两端悬挂物块',description:'滑轮固定在支架中点；两个物块分别由左右切点悬挂。',canvas:{width:1000,height:600},
      nodes:[
        {id:'ceiling',type:'ceiling',length:660,placement:{region:'top',align:'center',margin:58}},
        {id:'P',type:'pulley',radius:42,fixed:true,attach:{to:'ceiling',at:.5,attachAnchor:'mount'}},
        {id:'A',type:'block',mass:4,width:72,height:52,hangingFrom:{node:'P',anchor:'left',drop:178,attachAnchor:'top'}},
        {id:'B',type:'block',mass:2,width:72,height:52,hangingFrom:{node:'P',anchor:'right',drop:132,attachAnchor:'top'}}
      ],
      ropes:[{id:'r1',type:'pulley-wrap',pulley:'P',wrap:'top',leftEnd:'A.top',rightEnd:'B.top'}],
      forces:[{on:'A',type:'gravity',anchor:'bottom',label:'G₁',length:60},{on:'B',type:'gravity',anchor:'bottom',label:'G₂',length:52}],
      annotations:[{text:'定滑轮（改变力的方向）',fontSize:18,place:'top'}]
    },
    'movable-pulley': {
      id:'movable-pulley',title:'动滑轮：承重与自由端',description:'绳一端固定在支架，绕过动滑轮下侧；负载挂在滑轮轴上。',canvas:{width:1000,height:600},
      nodes:[
        {id:'ceiling',type:'ceiling',length:660,placement:{region:'top',align:'center',margin:58}},
        {id:'P',type:'pulley',radius:45,fixed:false,placement:{region:'center',align:'center',margin:120}},
        {id:'A',type:'block',mass:6,width:82,height:54,hangingFrom:{node:'P',anchor:'axle',drop:86,attachAnchor:'top'}},
        {id:'endLabel',type:'text',text:'自由端 F',fontSize:16,color:'#2c9674',placement:{relativeTo:'P',relation:'rightOf',gap:100,align:'axis'}}
      ],
      ropes:[{id:'r1',type:'pulley-wrap',pulley:'P',wrap:'bottom',fixedEnd:{node:'ceiling'},fixedSide:'left',freeEndDrop:22}],
      connectors:[{from:'P.axle',to:'A.top',route:'direct',color:'#718096',strokeWidth:2.5}],
      forces:[{on:'A',type:'gravity',anchor:'bottom',label:'G',length:62}],
      annotations:[{text:'动滑轮由两段绳共同承重',fontSize:18,place:'top'}]
    },
    'incline-block': {
      id:'incline-block',title:'斜面物块：接触约束与受力',description:'物块沿斜面角度旋转，并由斜面表面参数自动定位。',canvas:{width:1000,height:600},
      nodes:[
        {id:'ground',type:'ground',length:850,placement:{region:'bottom',margin:38}},
        {id:'ramp',type:'incline',length:490,angle:29,thickness:26,placement:{region:'bottom',align:'center',margin:70}},
        {id:'A',type:'block',mass:3,width:70,height:48,restingOn:{node:'ramp',at:.54}},
        {id:'theta',type:'angle-arc',radius:58,startAngle:0,endAngle:29,label:'29°',placement:{relativeTo:'ramp',relation:'leftOf',gap:0,align:'axis'}}
      ],
      forces:[{on:'A',type:'gravity',anchor:'center',label:'G',length:66},{on:'A',type:'normal',relativeTo:'ramp',anchor:'center',label:'N',length:62},{on:'A',type:'friction',direction:-1,anchor:'center',label:'f',length:45}],
      annotations:[{text:'斜面接触由 restingOn 约束计算',fontSize:16,place:'top'}]
    },
    'series-circuit': {
      id:'series-circuit',title:'串联电路：语义布局与自动接线',description:'元件仅声明电路分组和边位，布局器计算符号位置、朝向与导线。',canvas:{width:1000,height:600},
      nodes:[
        {id:'E',type:'battery',length:60,label:'',placement:{region:'center'}},
        {id:'R1',type:'resistor',length:74,height:24,label:'R₁'},
        {id:'L1',type:'lamp',radius:22,label:'L'},
        {id:'S1',type:'switch',length:54,closed:false,label:'S'}
      ],
      circuits:[{id:'main',type:'series',widthRatio:.64,heightRatio:.52,members:[{node:'E',side:'left'},{node:'R1',side:'top'},{node:'L1',side:'right'},{node:'S1',side:'bottom'}]}],
      connections:[{from:'E.top',to:'R1.left'},{from:'R1.right',to:'L1.top'},{from:'L1.bottom',to:'S1.right'},{from:'S1.left',to:'E.bottom'}],
      annotations:[{text:'串联电路',fontSize:20,place:'top'}]
    },
    'convex-lens': {
      id:'convex-lens',title:'凸透镜成像：薄透镜公式自动布局',description:'物距、焦距决定像的位置与大小；两条典型光线由物像锚点生成。',canvas:{width:1000,height:600},
      nodes:[
        {id:'L',type:'lens',height:190,bulge:28,focalLength:72,placement:{region:'center',align:'center'}},
        {id:'O',type:'object-arrow',height:76,label:'物体',placement:{relativeTo:'L',relation:'leftOf',gap:205,align:'axis'}},
        {id:'I',type:'object-arrow',height:40,label:'像',color:'#2c9674'}
      ],
      optics:[{id:'optical-rays',type:'convex-lens',lens:'L',object:'O',image:'I',focalLength:72,rays:['parallel','center']}],
      annotations:[{text:'凸透镜成像（实像倒立）',fontSize:18,place:'top'}]
    }
  };

  const EXTRA_SCENE_DEFS = [
    // 1. Levers and human-body levers
    ['lever-principle','杠杆原理与力臂','力学与运动','支点、动力和阻力；虚线力臂由支点到力的作用线自动作垂线。',['lever','pivot'],'lever'],
    ['bottle-opener','开瓶器：省力杠杆','力学与运动','瓶盖边缘作为阻力作用处，手柄端施力；示意力臂关系。',['lever','pivot','person'],'lever'],
    ['fishing-rod','钓鱼竿：费力杠杆','力学与运动','手部支承点附近作支点，杆梢提拉鱼线。',['lever','pivot','person'],'lever'],
    ['wheelbarrow','独轮车：省力杠杆','力学与运动','车轮附近为支点，货物重力为阻力，手柄抬力为动力。',['lever','pivot','wheel'],'lever'],
    ['guillotine','大铡刀：杠杆应用','力学与运动','刀柄施力绕铰链转动，刀刃切割物体。',['lever','pivot','block'],'lever'],
    ['pedal-bin','垃圾桶脚踏板','力学与运动','脚踏板绕支点转动，并通过连杆抬起桶盖。',['lever','pivot','person'],'lever'],
    ['sit-up-lever','仰卧起坐：人体杠杆','力学与运动','臀部附近为转动支点，躯干抬起对应肌肉拉力。',['lever','pivot',{id:'student',type:'person',params:{pose:'sit-up',width:92,height:118}}],'lever'],
    ['walking-foot-pivot','行走：脚掌前端支点','力学与运动','蹬地阶段脚掌前端作为瞬时支点。',['lever','pivot',{id:'walker',type:'person',params:{pose:'walk',width:78,height:130}}],'lever'],
    ['head-tilt-lever','抬头：颈关节杠杆','力学与运动','颈部关节为支点，头部重力与颈部肌肉力形成力矩。',['lever','pivot',{id:'head',type:'person',params:{pose:'head-tilt',width:86,height:128}}],'lever'],
    // 2. Pulley groups and lifting equipment
    ['tower-crane','塔式起重机与配重','力学与运动','起重臂、塔身、配重、端部滑轮和吊重的语义示意。',[{id:'boom',type:'lever',params:{length:520,thickness:12}},{id:'mast',type:'retort-stand',params:{width:110,height:260}},{id:'counterweight',type:'block',params:{width:76,height:56,mass:'配重',label:'配重'}},{id:'tipPulley',type:'pulley',params:{radius:30,fixed:true}},{id:'load',type:'block',params:{width:70,height:54,mass:4,label:'吊重'}}],'crane'],
    ['mobile-crane','汽车吊伸缩臂与滑轮组','力学与运动','汽车底盘、伸缩吊臂、端部滑轮和吊重的语义示意。',[{id:'truck',type:'car'},{id:'boom',type:'lever',params:{length:440,thickness:12,angle:-12}},{id:'tipPulley',type:'pulley',params:{radius:28,fixed:true}},{id:'load',type:'block',params:{width:72,height:54,mass:4,label:'吊重'}}],'crane'],
    ['flagpole-pulley','旗杆顶部定滑轮','力学与运动','旗杆顶端定滑轮改变拉力方向，旗帜沿杆升降。',[{id:'pole',type:'retort-stand',params:{width:72,height:390}},{id:'P',type:'pulley',params:{radius:28,fixed:true}},{id:'flag',type:'block',params:{width:60,height:44,mass:'旗帜',label:'旗帜'}}],'pulley'],
    // 3. Communicating vessels and liquid pressure
    ['communicating-vessels','U 形管：静止液面相平','力学与运动','同种液体静止时，两侧液面处于同一高度。',['u-tube','text'],'fluid'],
    ['teapot-vessels','茶壶：壶身与壶嘴连通','力学与运动','壶嘴和壶身的液面受连通器规律约束。',['teapot','text'],'fluid'],
    ['ship-lock','船闸：分级调节水位','力学与运动','上游、闸室、下游通过闸门分阶段连通。',['vessel','valve','pipe'],'fluid'],
    ['boiler-level-gauge','锅炉水位计','力学与运动','外部玻璃水位计与锅炉水腔连通，显示液面高度。',['vessel','pipe','vessel'],'fluid'],
    ['sewer-trap','下水道回水弯（水封）','力学与运动','弯管中保留液体形成水封，阻挡异味气体。',['u-tube','pipe'],'fluid'],
    ['automatic-waterer','自动喂水器/乳牛饮水槽','力学与运动','容器水位变化与浮子/阀门配合控制补水。',['vessel','valve','ball'],'fluid'],
    ['level-tool','液体找平器','力学与运动','连通软管中的液体表面用于对齐不同位置高度。',['u-tube','text'],'fluid'],
    // 4. Atmospheric pressure and fluid devices
    ['torricelli-experiment','托里拆利实验','力学与运动','水银柱高度反映大气压强；上方为近似真空区。',['vessel','pipe','text'],'fluid'],
    ['inverted-cup','覆杯实验','力学与运动','大气压托住倒置杯中的水和纸片。',['vessel','text','force-arrow'],'fluid'],
    ['suction-hook','吸盘挂钩：大气压力与重力','力学与运动','吸盘压紧墙面，挂钩所受重力竖直向下。',['suction-cup','block'],'suction'],
    ['piston-pump','活塞式抽水机','力学与运动','活塞往复与单向阀配合，使水逐段上升。',['pump','valve','vessel'],'fluid'],
    ['centrifugal-pump','离心式抽水机','力学与运动','叶轮转动使液体获得动能并从出口排出。',['water-wheel','pipe','vessel'],'fluid'],
    ['drinking-straw','吸管喝饮料','力学与运动','吸管内压强降低，饮料在大气压作用下上升。',['vessel','pipe','person'],'fluid'],
    ['infusion-bottle','吊瓶输液','力学与运动','液面高度提供静液压，滴速受管路与调节夹影响。',['vessel','pipe','valve'],'fluid'],
    ['pressure-cooker','高压锅：气压与沸点','力学与运动','密闭容器内压强升高，使液体沸点升高。',['vessel','valve','thermometer'],'thermal-lab'],
    // 5. Inertia and motion in daily life
    ['sudden-braking','汽车急刹：惯性前倾','力学与运动','车辆减速时乘员相对车厢向前倾，惯性方向与速度方向一致。',['car','person'],'inertia'],
    ['seatbelt-principle','安全带：减缓乘员前冲','力学与运动','安全带限制乘员相对车身继续前冲并延长作用时间。',['car','safety-belt','person'],'inertia'],
    ['airbag-headrest','安全气囊与头枕','力学与运动','碰撞缓冲与头枕支撑降低头颈部相对运动。',['car','headrest','safety-belt'],'inertia'],
    ['long-jump-inertia','跳远助跑与惯性','力学与运动','助跑积累的速度有助于起跳后继续向前运动。',['person','block'],'inertia'],
    ['hammer-head-fit','锤头套紧：撞击与惯性','力学与运动','手柄撞击地面时，锤头由于惯性相对运动而更紧密地套合。',['lever','block'],'inertia'],
    // 6. Buoyancy and floating/sinking
    ['float-sink-conditions','漂浮、悬浮与沉底','力学与运动','通过浮力和重力箭头比较表示三种状态的受力差异。',['vessel','block'],'buoyancy'],
    ['hot-air-balloon','热气球/飞艇浮沉','力学与运动','浮力与总重变化决定上升、悬浮或下降趋势。',['balloon','flow-box'],'buoyancy'],
    ['floating-object','漂浮：浮力等于重力','力学与运动','漂浮时物体静止，浮力与重力大小相等、方向相反。',['vessel','block'],'floating'],
    ['suspended-object','悬浮：浮力等于重力','力学与运动','悬浮时物体浸没且静止，浮力与重力平衡。',['vessel','block'],'suspended'],
    ['sinking-object','下沉：重力大于浮力','力学与运动','下沉时重力大于浮力，合力方向向下。',['vessel','block'],'sinking'],
    ['submarine-ballast','潜水艇水舱调节','力学与运动','水舱进水增大总重，排水则降低总重。',['submarine','vessel'],'buoyancy'],
    ['ship-buoyancy','轮船：空心法增大排水体积','力学与运动','船体排开足够多的水后，浮力可与重力平衡。',['boat','vessel'],'buoyancy'],
    ['hydrometer-principle','密度计与液体密度','力学与运动','同一密度计在不同密度液体中的浸入深度不同。',['hydrometer','vessel'],'fluid'],
    // 7. Simple machines, work, and power
    ['mountain-road','盘山公路：斜面省力','力学与运动','延长路程、减小坡度可降低所需牵引力。',['incline','car'],'incline'],
    ['screw-thread','螺丝钉螺纹：绕斜面','力学与运动','螺纹可视作缠绕在圆柱上的斜面。',['gear','lever'],'machine'],
    ['wheelchair-ramp','无障碍坡道','力学与运动','延长坡道、降低倾角可减小推行力。',['incline','person'],'incline'],
    ['wheel-and-axle','轮轴模型','力学与运动','大轮施力与小轴负载通过力矩联系。',['wheel','lever'],'machine'],
    ['steering-wheel','汽车方向盘','力学与运动','较大的转动半径可增大力矩。',['wheel','person'],'machine'],
    ['door-handle','门把手与转轴','力学与运动','远离门轴施力通常更容易转动门。',['lever','pivot'],'lever'],
    ['wrench-torque','扳手与力矩','力学与运动','扳手有效长度和施力方向影响力矩。',['lever','pivot'],'lever'],
    ['winch-drum','卷扬机：轮轴与滑轮','力学与运动','卷筒收绳配合滑轮组提升重物。',['wheel','pulley','block'],'machine'],
    // 8. Pressure and cutting/contact area
    ['solid-pressure-block','柱体/立方体对地面的压强','力学与运动','压力相同情况下，受力面积越小压强越大。',['block','ground'],'pressure'],
    ['backpack-straps','书包宽背带','力学与运动','宽背带增大接触面积，减小肩部压强。',['person','block'],'pressure'],
    ['knife-edge','菜刀磨刃：减小受力面积','力学与运动','刀刃变锋利后，接触面积减小、压强增大。',['lever','block'],'pressure'],
    ['railway-sleepers','铁轨下铺枕木','力学与运动','枕木增大与地面接触面积，减小地基压强。',['wheel','block','ground'],'pressure'],
    ['thumbtack','图钉尖端与按帽','力学与运动','按帽面积大、尖端面积小，形成不同压强。',['block','lever'],'pressure'],
    // 9. Circuit diagrams and physical components
    ['parallel-circuit','并联电路','电与磁','两条支路分别接入电源，元件两端电压相同。',['battery','resistor','lamp'],'parallel'],
    ['flashlight-circuit','手电筒内部电路','电与磁','电池、开关和灯泡构成简单闭合回路。',['battery','switch','lamp'],'flashlight'],
    ['fuel-gauge','水量表/油量表：浮子变阻','电与磁','浮子带动滑片改变电阻，从而改变仪表读数。',['vessel','rheostat','meter'],'sensor'],
    ['resistor-box','电阻箱内部结构','电与磁','通过开关选择不同电阻段，组合得到目标阻值。',['resistor','switch','resistor'],'circuit'],
    ['ammeter-voltmeter','电流表串联、电压表并联','电与磁','电流表串联测电流，电压表并联测电压。',['battery','resistor','meter','meter'],'meter-circuit'],
    // 10. Household circuits and electrical safety
    ['household-wiring','家庭电路：火线、零线、地线','电与磁','火线与零线供电，保护接地用于降低触电风险。',['outlet','plug','lamp-house'],'household'],
    ['lamp-holder','螺口灯泡的安全接法','电与磁','开关应接在火线一侧，螺口外壳接零线一侧。',['lamp-house','switch','battery'],'household'],
    ['leakage-breaker','漏电保护器动作原理','电与磁','检测火线与零线电流差，异常时切断电源。',['breaker','person','outlet'],'household'],
    ['overload-breaker','空气开关：过载与短路','电与磁','电流超过保护阈值时，开关机构断开回路。',['breaker','battery','resistor'],'household'],
    ['three-pin-plug','三脚插头内部连接','电与磁','火线、零线、保护地线分别连接到对应插脚。',['plug','outlet'],'household'],
    // 11. Electromagnetic relays and automatic control
    ['relay-control','电磁继电器：控制电路与工作电路','电与磁','控制线圈吸引衔铁，使触点改变工作电路通断。',['battery','relay','lamp-house'],'relay'],
    ['water-level-alarm','水位自动报警器','电与磁','水位接触探针后闭合控制回路，驱动电铃报警。',['vessel','electromagnet','bell'],'relay'],
    ['greenhouse-alarm','温度自动报警器','电与磁','温控元件达到设定状态后接通报警电路。',['thermometer','relay','bell'],'relay'],
    ['burglar-alarm','防盗报警：踏板触发','电与磁','踏板动作改变开关状态，继电器驱动报警器。',['lever','switch','bell'],'relay'],
    ['electric-bell-cycle','电铃的反复振动','电与磁','电磁铁吸引衔铁、锤击铃体，触点断开后循环复位。',['bell','electromagnet','switch'],'relay'],
    // 12. Motor, loudspeaker, microphone
    ['motor-force','通电导体在磁场中受力','电与磁','磁场、导体和电流方向共同决定受力方向。',['magnet','motor','battery'],'motor'],
    ['motor-commutator','直流电动机与换向器','电与磁','线圈转过半周后换向，使转动力矩方向保持一致。',['motor','magnet','battery'],'motor'],
    ['loudspeaker-principle','扬声器：电信号转声音','电与磁','音频电流改变线圈受力，带动纸盆往复振动。',['speaker','motor'],'sound'],
    ['dynamic-microphone','动圈式话筒：声转电','电与磁','声波带动线圈切割磁感线，产生感应电流。',['microphone','magnet'],'sound'],
    // 13. Induction and generation
    ['induction-rod','导体棒切割磁感线','电与磁','导体运动切割磁感线产生感应电流。',['magnet','lever','meter'],'induction'],
    ['hand-crank-generator','手摇发电机','电与磁','机械转动转化为电能，可驱动小灯泡。',['generator','lamp-house','person'],'induction'],
    ['jogging-light','节能夜跑灯','电与磁','磁体往复运动在线圈中产生感应电流点亮 LED。',['magnet','electromagnet','lamp-house'],'induction'],
    // 14. Optics and optical instruments
    ['pinhole-camera','小孔成像：倒立实像','光、热与声','物体上下两端的光线通过小孔交叉到达屏幕。',['aperture','object-arrow','screen'],'pinhole'],
    ['plane-mirror-image','平面镜成像：等大虚像','光、热与声','像与物关于镜面对称，虚像位置以虚线表示。',['mirror','object-arrow','ray'],'mirror'],
    ['reflection-refraction','光的反射与折射','光、热与声','显示入射光、反射光、折射光与法线。',['prism','ray','angle-arc'],'optics'],
    ['lens-three-rays','凸透镜三条特殊光线','光、热与声','平行主光轴、过光心、过焦点的典型作图规则。',['lens','object-arrow','screen'],'lens'],
    ['tree-shadow-pinhole','树荫下圆形光斑','光、热与声','树叶间小孔形成太阳的缩小像。',['aperture','object-arrow','screen'],'pinhole'],
    ['eye-glasses','眼睛与近视/远视矫正','光、热与声','用凹透镜或凸透镜调整光线会聚位置。',['eye','lens','ray'],'eye'],
    ['camera-projector','照相机/投影仪/放大镜','光、热与声','物距变化决定像距、像的大小和正倒。',['camera','lens','screen'],'lens'],
    ['fiber-optics','光纤通信：全反射','光、热与声','光线在光纤芯层与包层界面内多次反射传播。',['ray','pipe','ray'],'fiber'],
    // 15. Phase change and thermal phenomena
    ['melting-curve','晶体熔化/凝固温度曲线','光、热与声','温度随时间变化，熔化过程中出现平台。',['waveform','thermometer'],'graph'],
    ['boiling-curve','水沸腾实验温度曲线','光、热与声','持续吸热但沸腾期间水温近似保持不变。',['waveform','beaker','burner'],'thermal-lab'],
    ['molecular-motion','分子热运动','光、热与声','不同位置的小球与随机轨迹表示无规则热运动。',['ball','ball','ball','wave'],'molecules'],
    ['white-vapor','白气现象：液化小水滴','光、热与声','热水蒸气遇冷液化形成可见小水滴，方向受密度与气流影响。',['vessel','steam','ice'],'thermal-lab'],
    ['fridge-cycle','冰箱制冷循环','光、热与声','制冷剂在蒸发器汽化吸热、冷凝器液化放热。',['flow-box','flow-box','flow-box','pipe'],'energy-flow'],
    ['rubbing-blowing-warmth','搓手做功与哈气取暖','光、热与声','摩擦做功与热传递是改变内能的两种方式。',['person','flame','steam'],'thermal'],
    // 16. Heat engines and internal energy
    ['four-stroke-engine','四冲程内燃机','光、热与声','吸气、压缩、做功、排气四个冲程依次发生。',['engine-cylinder','engine-cylinder','engine-cylinder','engine-cylinder'],'four-stroke'],
    ['engine-energy-flow','热机效率与能量流向','光、热与声','燃料内能转为有用机械功，另有废气和散热损失。',['flow-box','flow-box','flow-box'],'energy-flow'],
    ['steam-turbine','蒸汽轮机推动叶片','光、热与声','高温高压蒸汽推动涡轮叶片转动并输出机械能。',['steam','turbine','generator'],'energy-flow'],
    ['reentry-heating','火箭/返回舱摩擦生热','光、热与声','高速运动与空气相互作用导致表面剧烈加热。',['car','flame','thermometer'],'thermal'],
    // 17. Sound
    ['oscilloscope-tones','音调、响度、音色波形对比','光、热与声','频率影响音调，振幅影响响度，波形反映音色差异。',['waveform','waveform','waveform'],'waveforms'],
    ['sound-wave-medium','声波在介质中传播','光、热与声','疏密相间的纵波通过介质传递振动和能量。',['wave','speaker'],'sound'],
    ['sonar-ranging','回声测距/声呐/倒车雷达','光、热与声','通过发射与接收回声的往返时间估计距离。',['speaker','car','wave'],'sonar'],
    ['ultrasound-cleaner','超声波清洗与碎石','光、热与声','高频振动使液体产生强烈扰动，或用于医疗碎石。',['vessel','wave','speaker'],'sound'],
    ['string-pitch','弦乐器：弦长与张力影响音调','光、热与声','弦更短或张力更大时，振动频率通常更高。',['lever','wave','waveform'],'sound'],
    // 18. Measuring instruments
    ['lab-balance','托盘天平：调平与称量','实验操作','通过横梁平衡比较物体质量。',['balance','block'],'lab'],
    ['measuring-cylinder','量筒：读取液体体积','实验操作','视线应与液体凹液面最低点水平。',['graduated-cylinder','eye'],'lab'],
    ['thermometer-types','实验室温度计与体温计','实验操作','根据量程、分度值与结构选择正确读数方式。',['thermometer','thermometer'],'lab'],
    ['ruler-reading','刻度尺估读','实验操作','读数包含准确刻度与估读位，读数前先认清零刻度。',['ruler','block'],'lab'],
    ['stopwatch-reading','秒表计时','实验操作','启动、停止和复位后读取时间。',['stopwatch','text'],'lab'],
    ['spring-scale-reading','弹簧测力计调零与读数','实验操作','沿受力方向使用测力计，读数时视线垂直刻度盘。',['spring-scale','block'],'lab'],
    ['electrical-meter-reading','电流表与电压表量程接线','实验操作','电流表串联、电压表并联，均需选择合适量程。',['meter','meter','battery'],'meter-circuit'],
    // 19. Required inquiry experiments
    ['boiling-experiment-apparatus','水沸腾实验装置','实验操作','酒精灯加热烧杯，温度计测水温并记录时间。',['burner','beaker','thermometer','tripod'],'thermal-lab'],
    ['friction-experiment','滑动摩擦力探究','实验操作','弹簧测力计匀速拉动物块，比对木板、棉布与毛巾表面。',['spring-scale','block','ruler'],'lab'],
    ['liquid-pressure-probe','液体压强探究','实验操作','U 形压强计探头的深度、方向和液体密度影响压强。',['manometer','vessel','ruler'],'fluid'],
    ['buoyancy-weighing','称重法测浮力','实验操作','测量金属块空气中重力及浸没液体后的示数差。',['spring-scale','block','vessel'],'lab'],
    ['lever-balance-experiment','杠杆平衡条件探究','实验操作','改变动力、阻力和力臂，观察杠杆平衡。',['lever','pivot','block'],'lever'],
    ['optics-bench-experiment','凸透镜光具座实验','实验操作','蜡烛、凸透镜与光屏沿同一光轴布置。',['object-arrow','lens','screen'],'lens'],
    ['ohm-law-experiment','伏安法测电阻/欧姆定律','实验操作','电流表串联，电压表并联，滑动变阻器调节电流。',['battery','rheostat','meter','meter','resistor'],'meter-circuit'],
    ['bulb-power-experiment','测量小灯泡电功率','实验操作','调节滑动变阻器，测量小灯泡两端电压和通过电流。',['battery','rheostat','lamp','meter','meter'],'meter-circuit'],
    ['voltage-resistance-inquiry','探究电流与电压、电阻关系','实验操作','保持变量控制条件，改变电压或电阻并记录电流。',['battery','rheostat','resistor','meter'],'circuit'],
    // 20. Energy conversions and interdisciplinary energy
    ['energy-flow-diagram','能量流向：有用功与损失','能量与工程实践','输入能量分流为有用输出与散失能量。',['flow-box','flow-box','flow-box'],'energy-flow'],
    ['nuclear-fusion','链式反应与核聚变示意','能量与工程实践','用能量模块表示核反应前后能量释放，不涉及真实比例。',['flow-box','ball','flow-box'],'energy-flow'],
    ['solar-hat','太阳能凉帽：光伏驱动风扇','能量与工程实践','光能经太阳能电池转为电能，再转为风扇的机械能。',['solar-panel','motor','fan'],'energy-flow'],
    ['hydropower-station','水电站：水能转化为电能','能量与工程实践','高处水流推动水轮机，再带动发电机。',['vessel','water-wheel','generator'],'energy-flow'],
    ['electric-car-energy','电动汽车与能量回收','能量与工程实践','电池电能驱动车轮，制动时部分机械能可回收到电池。',['battery','car','motor'],'energy-flow'],
    // 21. Cross-disciplinary engineering practice
    ['dragon-bone-waterwheel','龙骨水车：链传动与杠杆','能量与工程实践','人力经轮轴与链传动提升水流，体现机械能传递。',['person','water-wheel','vessel'],'energy-flow'],
    ['piston-pump-engineering','简易活塞式抽水机工程模型','能量与工程实践','摇柄带动活塞往复，单向阀控制吸水和排水方向。',['lever','pump','valve'],'fluid'],
    ['siphon-cup','虹吸现象：公道杯/鱼菜共生','能量与工程实践','连续充液的弯管在出口较低时产生虹吸流动。',['teapot','pipe','vessel'],'fluid'],
    ['night-running-light-engineering','节能夜跑灯综合模型','能量与工程实践','运动带来磁体与线圈相对运动，感应电流点亮灯。',['person','magnet','electromagnet','lamp-house'],'induction']
  ].map(([id,title,category,description,parts,mode])=>({id,title,category,description,parts,mode}));

  function sceneNodeFromSpec(spec,index,mode,rootId) {
    const source=typeof spec==='string'?{type:spec}:spec;
    const type=source.type,id=source.id||(`${type}${index?index+1:''}`),params=Object.assign({},source.params||{});
    const node=Object.assign({id,type},params);
    if(source.label!==undefined)node.label=source.label;
    if(source.params)node.params=source.params;
    if(source.placement)node.placement=source.placement;
    else if(mode==='lever' && type==='lever')node.placement={region:'center'};
    else if(mode==='lever' && type==='pivot')node.placement={relativeTo:rootId,relation:'below',gap:0,align:'axis',anchor:'apex'};
    else if(mode==='lever' && type==='person')node.placement={relativeTo:rootId,relation:index%2?'leftOf':'rightOf',gap:235,align:'axis'};
    else if(index===0)node.placement={region:source.region||'center'};
    else {
      const relations=[['leftOf',235],['rightOf',235],['above',145],['below',145],['leftOf',350],['rightOf',350]];
      const [relation,gap]=relations[(index-1)%relations.length];
      node.placement={relativeTo:rootId,relation,gap,align:'axis'};
    }
    return node;
  }
  function makeExpandedScene(def,seq) {
    const mode=def.mode||'generic',parts=def.parts||[],rootSpec=typeof parts[0]==='string'?{type:parts[0]}:parts[0],rootId=rootSpec.id||rootSpec.type;
    const nodes=parts.map((part,i)=>sceneNodeFromSpec(part,i,mode,rootId));
    const scene={id:def.id,title:def.title,category:def.category,description:def.description,canvas:{width:1000,height:600},nodes,annotations:[{text:def.title,fontSize:17,place:'top'}]};
    if(mode==='lever' && nodes.some(v=>v.type==='lever') && nodes.some(v=>v.type==='pivot')) {
      const hasHuman=nodes.some(v=>v.type==='person');
      scene.leverDiagrams=[{lever:nodes.find(v=>v.type==='lever').id,pivot:nodes.find(v=>v.type==='pivot').id,forces:[
        {at:`${nodes.find(v=>v.type==='lever').id}.leftEnd`,vector:[0,-68],label:'F₁',color:'#d94c4c'},
        {at:`${nodes.find(v=>v.type==='lever').id}.rightEnd`,vector:[0,62],label:'F₂',color:'#2c9674'}
      ],showArms:true}];
      if(hasHuman) scene.annotations.push({text:'人体姿态为教学示意；力臂按作用线几何投影计算',fontSize:12,place:'bottom'});
    }
    if(mode==='crane') {
      const pulley=nodes.find(v=>v.type==='pulley'),blocks=nodes.filter(v=>v.type==='block'),bar=nodes.find(v=>v.type==='lever'),mast=nodes.find(v=>v.type==='retort-stand'),truck=nodes.find(v=>v.type==='car');
      if(bar)bar.placement={region:truck?'upper-right':'top',margin:truck?110:92};
      if(mast&&bar)mast.placement={relativeTo:bar.id,relation:'below',gap:0,align:'axis',anchor:'rodTop'};
      if(truck)truck.placement={region:'bottom',margin:76};
      if(blocks[0])blocks[0].placement={relativeTo:bar?bar.id:(truck?truck.id:pulley.id),relation:'leftOf',gap:235,align:'axis'};
      if(pulley&&bar)pulley.attach={to:bar.id,at:.94,attachAnchor:'mount'};
      if(pulley&&blocks.length>1)blocks[1].hangingFrom={node:pulley.id,anchor:'right',drop:156,attachAnchor:'top'};
      else if(pulley&&blocks[0])blocks[0].hangingFrom={node:pulley.id,anchor:'right',drop:156,attachAnchor:'top'};
      if(pulley&&(blocks.length>1||blocks[0]))scene.ropes=[{id:'lifting-rope',type:'pulley-wrap',pulley:pulley.id,wrap:'top',fixedSide:'left',freeEnd:`${(blocks.length>1?blocks[1]:blocks[0]).id}.top`}];
    }
    if(mode==='pulley') {
      const pulley=nodes.find(v=>v.type==='pulley'),block=nodes.find(v=>v.type==='block');
      let support=nodes.find(v=>v.type==='ceiling');
      if(!support){support={id:'supportBeam',type:'ceiling',length:360,placement:{region:'top',margin:72}};nodes.push(support);}
      if(pulley) {pulley.attach={to:support.id,at:.70,attachAnchor:'mount'};pulley.fixed=true;}
      const pole=nodes.find(v=>v.type==='retort-stand');if(pole)pole.placement={region:'left',margin:45};
      if(block&&pulley)block.hangingFrom={node:pulley.id,anchor:'right',drop:150,attachAnchor:'top'};
      if(pulley&&block)scene.ropes=[{id:'pulley-line',type:'pulley-wrap',pulley:pulley.id,wrap:'top',fixedEnd:{node:support.id},fixedSide:'left',freeEnd:`${block.id}.top`}];
    }
    if(mode==='parallel') {
      const battery=nodes.find(v=>v.type==='battery'),resistor=nodes.find(v=>v.type==='resistor'),lamp=nodes.find(v=>v.type==='lamp');
      if(battery && resistor && lamp) {
        battery.placement={region:'left'}; battery.orientation='vertical';
        resistor.placement={region:'upper-right'}; resistor.orientation='horizontal';
        lamp.placement={region:'lower-right'}; lamp.orientation='horizontal';
        scene.connections=[{from:`${battery.id}.top`,to:`${resistor.id}.left`,route:'orthogonal'},{from:`${battery.id}.top`,to:`${lamp.id}.left`,route:'orthogonal'},{from:`${resistor.id}.right`,to:`${battery.id}.bottom`,route:'orthogonal'},{from:`${lamp.id}.right`,to:`${battery.id}.bottom`,route:'orthogonal'}];
      }
    }
    if(mode==='flashlight') {
      const battery=nodes.find(v=>v.type==='battery'),lamp=nodes.find(v=>v.type==='lamp'),sw=nodes.find(v=>v.type==='switch');
      if(battery&&lamp&&sw) {
        battery.placement={region:'left'};battery.orientation='vertical';
        sw.placement={region:'top'};sw.orientation='horizontal';
        lamp.placement={region:'right'};lamp.orientation='horizontal';
        scene.connections=[{from:`${battery.id}.top`,to:`${sw.id}.terminal1`},{from:`${sw.id}.terminal2`,to:`${lamp.id}.terminal1`},{from:`${lamp.id}.terminal2`,to:`${battery.id}.bottom`}];
      }
    }
    if(mode==='circuit' || mode==='meter-circuit' || mode==='household') {
      const battery=nodes.find(v=>v.type==='battery'),resistor=nodes.find(v=>v.type==='resistor'),lamp=nodes.find(v=>v.type==='lamp'),switchN=nodes.find(v=>v.type==='switch');
      if(battery && resistor && lamp && switchN) {
        scene.circuits=[{id:'main',type:'series',widthRatio:.64,heightRatio:.50,members:[{node:battery.id,side:'left'},{node:resistor.id,side:'top'},{node:lamp.id,side:'right'},{node:switchN.id,side:'bottom'}]}];
        scene.connections=[{from:`${battery.id}.top`,to:`${resistor.id}.left`},{from:`${resistor.id}.right`,to:`${lamp.id}.top`},{from:`${lamp.id}.bottom`,to:`${switchN.id}.right`},{from:`${switchN.id}.left`,to:`${battery.id}.bottom`}];
      } else if(battery && resistor && lamp) {
        scene.circuits=[{id:'main',type:'series',widthRatio:.64,heightRatio:.50,members:[{node:battery.id,side:'left'},{node:resistor.id,side:'top'},{node:lamp.id,side:'right'}]}];
        scene.connections=[{from:`${battery.id}.top`,to:`${resistor.id}.left`},{from:`${resistor.id}.right`,to:`${lamp.id}.top`},{from:`${lamp.id}.bottom`,to:`${battery.id}.bottom`}];
      }
    }
    if(['floating','suspended','sinking'].includes(mode)) {
      const target=nodes.find(v=>v.type==='block')||nodes[0];
      scene.forces=[{on:target.id,type:'gravity',anchor:'center',label:'G',length:mode==='sinking'?68:58,color:'#d94c4c'},
        {on:target.id,type:'normal-up',anchor:'center',label:'F浮',length:mode==='sinking'?38:58,color:'#2c9674'}];
    }
    if(mode==='buoyancy') {
      const target=nodes.find(v=>['boat','balloon','submarine','block'].includes(v.type))||nodes[0];
      const sinking=def.id==='float-sink-conditions',balloon=def.id==='hot-air-balloon';
      scene.forces=[{on:target.id,type:'gravity',anchor:'center',label:'G',length:sinking?62:58,color:'#d94c4c'},
        {on:target.id,type:'normal-up',anchor:'center',label:'F浮',length:sinking?42:(balloon?72:58),color:'#2c9674'}];
    }
    if(mode==='suction') {
      const cup=nodes.find(v=>v.type==='suction-cup');
      if(cup)scene.forces=[{on:cup.id,anchor:'wallContact',vector:[-62,0],label:'F大气',color:'#2f73c8'},{on:cup.id,anchor:'hook',type:'gravity',label:'G',length:58,color:'#d94c4c'}];
    }
    if(mode==='pressure') {
      const solid=nodes.find(v=>['block','lever','person'].includes(v.type));
      if(solid)scene.forces=[{on:solid.id,anchor:'bottom',type:'gravity',label:'F压',length:55,color:'#d94c4c'}];
    }
    if(mode==='inertia') {
      const car=nodes.find(v=>v.type==='car'),person=nodes.find(v=>v.type==='person');
      if(car)scene.forces=[{on:car.id,type:'applied',anchor:'center',label:'v',length:58,color:'#2f73c8'}];
      if(person)scene.forces=(scene.forces||[]).concat([{on:person.id,vector:[48,0],anchor:'center',label:'惯性趋势',color:'#d94c4c'}]);
    }
    if(mode==='lens') {
      const lens=nodes.find(v=>v.type==='lens'),objects=nodes.filter(v=>v.type==='object-arrow'),screen=nodes.find(v=>v.type==='screen');
      if(lens&&objects.length) {
        const obj=objects[0];obj.placement={relativeTo:lens.id,relation:'leftOf',gap:230,align:'axis'};
        let image=objects[1];
        if(!image){image={id:'image',type:'object-arrow',height:42,label:'像',placement:{relativeTo:lens.id,relation:'rightOf',gap:200,align:'axis'}};nodes.push(image);}
        scene.optics=[{id:'thin-lens-rays',type:'convex-lens',lens:lens.id,object:obj.id,image:image.id,focalLength:lens.focalLength||70,rays:['parallel','center']}];
        if(screen)screen.placement={relativeTo:lens.id,relation:'rightOf',gap:210,align:'axis'};
      }
    }
    if(mode==='pinhole') {
      const aperture=nodes.find(v=>v.type==='aperture'),obj=nodes.find(v=>v.type==='object-arrow'),screen=nodes.find(v=>v.type==='screen');
      if(aperture&&obj&&screen) {
        obj.placement={relativeTo:aperture.id,relation:'leftOf',gap:220,align:'axis'};
        screen.placement={relativeTo:aperture.id,relation:'rightOf',gap:220,align:'axis'};
        scene.connectors=[{from:`${obj.id}.tip`,to:`${aperture.id}.hole`,route:'direct',color:'#de7b36',strokeWidth:2},{from:`${aperture.id}.hole`,to:`${screen.id}.center`,route:'direct',color:'#2f73c8',strokeWidth:2}];
      }
    }
    if(mode==='energy-flow') {
      const flows=nodes.filter(v=>v.type==='flow-box');
      if(flows.length>=2) {
        flows[0].placement={region:'left'};
        for(let i=1;i<flows.length;i++)flows[i].placement={relativeTo:flows[i-1].id,relation:'rightOf',gap:190,align:'axis'};
        scene.connectors=[];
        for(let i=0;i<flows.length-1;i++)scene.connectors.push({from:`${flows[i].id}.output`,to:`${flows[i+1].id}.input`,route:'direct',color:'#2c9674',strokeWidth:2.5});
      }
    }
    if(mode==='thermal-lab' || mode==='lab') {
      const beaker=nodes.find(v=>['beaker','vessel','graduated-cylinder'].includes(v.type)),burner=nodes.find(v=>v.type==='burner'),thermo=nodes.find(v=>v.type==='thermometer');
      if(beaker&&burner)burner.placement={relativeTo:beaker.id,relation:'below',gap:115,align:'axis'};
      if(beaker&&thermo)thermo.placement={relativeTo:beaker.id,relation:'leftOf',gap:95,align:'axis'};
    }
    if(mode==='waveforms') {
      nodes.forEach((node,i)=>{if(node.type==='waveform'){node.placement={region:i===0?'upper-left':i===1?'center':'lower-right'};node.frequency=[1,2,3][i%3];node.amplitude=[12,24,18][i%3];}});
    }
    if(mode==='molecules') {
      nodes.forEach((node,i)=>{if(node.type==='ball'){node.placement={region:['upper-left','upper-right','lower-left'][i%3]};node.radius=10;node.label='';}});
    }
    if(mode==='four-stroke') nodes.forEach((node,i)=>{node.placement={region:['upper-left','upper-right','lower-left','lower-right'][i%4]};node.state=['吸气','压缩','做功','排气'][i%4];node.label=node.state;});
    return scene;
  }
  for(let i=0;i<EXTRA_SCENE_DEFS.length;i++) {
    const def=EXTRA_SCENE_DEFS[i]; SCENES[def.id]=makeExpandedScene(def,i);
  }
  for(const id of ['fixed-pulley','movable-pulley','incline-block'])SCENES[id].category='力学与运动';
  SCENES['series-circuit'].category='电与磁'; SCENES['convex-lens'].category='光、热与声';
  MANIFEST.sceneCount=Object.keys(SCENES).length;
  MANIFEST.categories=[...new Set(Object.values(SCENES).map(s=>s.category||'其他场景'))];
  MANIFEST.scenes=Object.values(SCENES).map(s=>({id:s.id,title:s.title,category:s.category||'其他场景',file:`scenes/${s.id}.json`}));

  function gallerySvg(type) {
    const p=Object.assign(defaultsFor(type),{x:90,y:57});
    if(type==='ceiling'||type==='ground')p.length=120;
    if(type==='wall')p.height=76;
    if(type==='incline'){p.length=115;p.angle=25;p.thickness=10;p.x=32;p.y=92;}
    if(type==='pulley')p.radius=26;
    if(type==='block'){p.width=62;p.height=38;p.mass='';p.label='';}
    if(type==='ball')p.radius=23;
    if(type==='spring')p.length=66;
    if(type==='lens'){p.height=80;p.bulge=14;}
    if(type==='mirror'||type==='screen')p.height=80;
    if(type==='battery')p.length=44;
    if(type==='resistor')p.length=70;
    if(type==='lamp')p.radius=20;
    if(type==='switch')p.length=54;
    if(type==='object-arrow')p.height=52;
    if(type==='text')p.text='标签';
    if(type==='force-arrow'){p.dx=0;p.dy=-35;p.label='F';}
    if(type==='dimension'){p.dx=62;p.dy=0;p.label='d';}
    if(type==='angle-arc'){p.radius=26;p.endAngle=35;}
    if(EXTRA_IDS.has(type)) {
      const d=META[type]; p.width=Math.min(86,d.defaultSize[0]); p.height=Math.min(68,d.defaultSize[1]);
      if(type==='lever'){p.width=142;p.length=132;p.height=22;p.thickness=8;}
      if(type==='ruler'){p.width=158;p.height=28;}
      if(type==='person'){p.width=54;p.height=82;}
      if(type==='wind-turbine'){p.width=64;p.height=88;}
      if(type==='spring-scale'||type==='thermometer'||type==='tripod'||type==='retort-stand'){p.width=54;p.height=86;}
    }
    const r=RENDERERS[type](p);return `<svg xmlns="${NS}" viewBox="0 0 180 112" role="img" aria-label="${esc(META[type].label)}"><rect width="180" height="112" rx="8" fill="#fff"/>${r.svg}</svg>`;
  }
  function validateScene(scene) {
    const errors=[],ids=new Set();
    if(!scene||!Array.isArray(scene.nodes))return ['scene.nodes must be an array'];
    for(const node of scene.nodes){if(!node.id)errors.push('Each node needs an id');if(ids.has(node.id))errors.push(`Duplicate node id: ${node.id}`);ids.add(node.id);if(!META[node.type])errors.push(`Unknown component type '${node.type}' on '${node.id}'`);if('x'in node||'y'in node)errors.push(`Node '${node.id}' must not specify pixel coordinates x/y`);}
    const refs=[];
    for(const r of scene.ropes||[]){if(r.pulley)refs.push([r.id,r.pulley]);for(const k of ['leftEnd','rightEnd','freeEnd'])if(r[k]){const p=parseRef(r[k]);refs.push([r.id,p.node]);}}
    for(const f of scene.forces||[])refs.push([f.on,f.on]);
    for(const [from,to] of refs)if(!ids.has(to))errors.push(`Reference '${from}' points to missing node '${to}'`);
    return errors;
  }
  function exportSceneSvg(scene, options={}) { const errors=validateScene(scene);if(errors.length&&options.strict)throw new Error(errors.join('\n'));return renderScene(scene,options); }

  return {version:'1.1.0',manifest:MANIFEST,components:Object.keys(RENDERERS),scenes:SCENES,renderComponent,renderScene,exportSceneSvg,placeScene,validateScene,drawPulley,drawBlock,drawIncline,drawCeiling,drawGround,drawBattery,drawResistor,drawLens,drawRay,drawForceArrow,drawExtraComponent,gallerySvg,colors:COLORS};
});
