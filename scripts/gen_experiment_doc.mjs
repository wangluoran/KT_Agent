/* 生成逐实验说明文档：源码位置、关键源文件、物理模型/公式、数值方法、假设、验收状态。
   用法：node scripts/gen_experiment_doc.mjs */
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const LAB = path.join(ROOT, 'public', 'physics-lab');
const registry = JSON.parse(await readFile(path.join(LAB, 'registry.json'), 'utf8'));

const NOTES = {
  'bending-light': ['斯涅尔定律 n₁sin i = n₂sin r；临界角 sin θc = n₂/n₁；菲涅耳反射率取 s/p 平均', '解析计算 + 逐帧重绘；角度由指针拖动', '均匀各向同性介质、界面无限大、单色光'],
  'optical-tweezers': ['过阻尼朗之万方程 γẋ = −kx + √(2γkT)ξ，OU 精确解 x(t+dt)=x·e^(−k/γ·dt)+σ√(1−e^(−2k/γ·dt))·N(0,1)，σ=√(kT/k)', 'OU 精确解（无条件稳定）', '小球远小于波长、瑞利区、忽略流体惯性'],
  'geometric-optics': ['薄透镜 1/f = 1/u + 1/v，放大率 m = −v/u', '解析', '近轴光线、薄透镜'],
  'lasers': ['三能级归一化速率方程：dn₂/dt = W(n₁−n₂) − n₂/τ，dn₁/dt = −W(n₁−n₂) + n₂/τ + γn₂，dq/dt = βn₂/τ + γn₂q − q/τ_c', '显式欧拉，dt=1/120 s，变量归一化到 O(1)', '均匀展宽、单模、忽略空间烧孔；阈值 W_th=1/τ'],
  'color-vision': ['S/M/L 三种视锥响应曲线加权求和 → RGB；亮度 Y = 0.2126R+0.7152G+0.0722B', '解析（高斯型响应）', '标准观察者近似、sRGB'],
  'forces-1d': ['ΣF = F_app − f，f = μN·sign(v)，静摩擦取 |f| ≤ μ_s N；a = ΣF/m，v、x 依次积分', '半隐式欧拉，dt=1/120 s', '地面水平、干摩擦库仑模型'],
  'motion-2d': ['x(t+dt)=x+v dt+½a dt²，v(t+dt)=v+a dt', '半隐式欧拉', '匀加速、忽略阻力'],
  'forces-and-motion-basics': ['ΣF = F_L − F_R − f，a = ΣF/m', '半隐式欧拉', '一维平动、刚体不转动'],
  'work-energy': ['W = ∫F·ds，Q = ∫μmg cosθ·|ds|，功能关系 W − Q = ΔKE + ΔPE', '8 子步半隐式积分；热量由能量差回算保证 W−Q=ΔE', '恒力沿斜面、顶端为等速折返挡板'],
  'pendulum-lab': ['θ̈ = −(g/L)sinθ − bθ̇；小角 T = 2π√(L/g)；周期用过零点计时', '半隐式欧拉，dt=1/120 s', '刚性无质量摆杆、阻尼与角速度成正比'],
  'density-and-buoyancy': ['F_b = ρ_液 g V_排，G = ρ_物 g V；漂浮时 V_排/V = ρ_物/ρ_液', '半隐式欧拉 + 线性阻尼，初始置于平衡位置', '立方体、液面恒定、忽略表面张力'],
  'balance-and-torque': ['τ = m g d，Στ = 0 判平衡', '解析', '轻质横杆、支点无摩擦'],
  'gravity-and-orbits': ['a = −GM r̂/r²，比能量 ε = v²/2 − GM/r，a = −GM/(2ε)', '辛欧拉（先更新 v 再更新 x），子步长 h=dt/60', '质点、二体问题、忽略其他天体'],
  'force-law-lab': ['F = G m₁m₂/r²，G = 6.674×10⁻¹¹', '解析', '质点、两球静止'],
  'my-solar-system': ['a = −GM r̂/r²，开普勒第三定律 T² = 4π²a³/GM', '辛欧拉，40 子步，1 AU 约 20 s 一圈', '恒星固定、行星质量可忽略'],
  'projectile-motion': ['x = v₀cosθ·t，y = v₀sinθ·t − ½gt²；含阻力时 a = −kv|v|', '半隐式欧拉', '重力均匀、阻力与速度平方成正比（可关闭）'],
  'the-ramp': ['a = g(sinθ − μcosθ)，v² = 2as', '半隐式欧拉', '斜面刚性、摩擦因数恒定'],
  'lunar-lander': ['a = g_月 − T/m（燃料按流量消耗），v、h 积分', '半隐式欧拉', '月球重力 1.62 m/s²、忽略姿态'],
  'fluid-pressure-and-flow': ['p = ρgh，v = √(2gh)，Q = Av，射程 x = v√(2h/g)', '解析', '理想不可压流体、托里拆利近似'],
  'ladybug-motion-2d': ['v = ωr，a_c = ω²r = v²/r，a_t = αr', '解析（给定 ω、α）', '圆周运动、半径不变'],
  'vector-addition': ['A+B 分量相加，|R| = √(Rx²+Ry²)，方向 atan2(Ry,Rx)', '解析', '平面矢量'],
  'collision-lab': ['动量守恒 p = m₁u₁+m₂u₂；恢复系数 e = −(v₂−v₁)/(u₂−u₁)；一维碰撞解', '事件检测 + 解析碰撞；帧内半隐式欧拉', '球在直线上、碰撞瞬时、无转动'],
  'collision-lab-air': ['同上，另加阻力 a = −k v', '事件检测 + 解析碰撞', '阻力与速度成正比、碰撞瞬时'],
  'moving-man': ['x = x₀+v₀t+½at²，v = v₀+at', '解析/半隐式欧拉', '一维匀加速'],
  'mass-spring-lab': ['mÿ = −ky − cẏ，T = 2π√(m/k)', '半隐式欧拉', '线性弹簧、阻尼与速度成正比'],
  'rotation': ['τ = Iα，I = ½mr²（圆盘），L = Iω，E = ½Iω²', '半隐式欧拉', '刚体绕固定轴、转动惯量恒定'],
  'motion-series': ['F → a=F/m → v=∫a dt → x=∫v dt，p=mv，E_k=½mv²', '半隐式欧拉', '一维、质量恒定'],
  'maze-game': ['a = a_ctrl − k v，位置由速度积分；与墙体碰撞按轴分离处理', '半隐式欧拉 + AABB 碰撞', '俯视二维、无重力'],
  'fourier': ['方波/锯齿的傅里叶级数 Σ aₙsin(nωt+φₙ)，RMS 由采样计算', '解析叠加', '有限谐波数、理想周期信号'],
  'sound': ['拍频 f_beat = |f₁−f₂|，拍周期 1/f_beat，λ = c/f', '解析 + 波形叠加', '同振幅、同位置、线性叠加'],
  'wave-interference': ['双缝波程差 Δr = d sinθ，相位差 Δφ = 2πΔr/λ；合振幅 2A|cos(Δφ/2)|', '解析（逐点求和）', '相干单色波、远场近似'],
  'wave-on-a-string': ['v = √(T/μ)，λ = v/f，驻波 fₙ = nv/2L', '解析 + 波形动画', '理想柔性弦、两端固定'],
  'microwaves': ['Q = mcΔT，P_abs = ηP，ΔT/Δt = ηP/(mc)', '解析 + 欧拉升温', '水比热 4186 J/(kg·K)、忽略散热'],
  'friction': ['f = μmg，a = −μg，s = v₀²/(2μg)，Q = f·s', '半隐式欧拉', '干摩擦、水平面'],
  'greenhouse': ['吸收 S(1−α)/4，发射 εσT⁴，平衡时二者相等；温室气体提高有效发射率的光学厚度', '迭代求平衡温度 + 一阶弛豫', '单层大气模型、忽略环流'],
  'states-of-matter': ['相态由 T 与熔点/沸点判定；v_rms = √(3RT/M)，平均动能 3kT/2', '解析', '常压相变点、理想气体近似'],
  'ideal-gas': ['p = NkT/V；每个显示粒子代表 10²¹ 个分子；v_rms = √(3kT/m)', '压强一阶弛豫 + 粒子弹性碰壁', '理想气体、忽略分子间作用'],
  'energy-forms-and-changes': ['P_有用 = ηP_in，P_损失 = (1−η)P_in，累计能量积分', '解析积分', '稳态功率、忽略瞬态'],
  'travoltage': ['Q 随摩擦累积、按湿度泄漏；V = Q/C，放电能量 ½CV²', '一阶累积/泄漏', '人体电容恒定、放电阈值 3 kV'],
  'semiconductor': ['n_i ∝ T^(3/2)e^(−Eg/2kT)；PN 结 I = I₀(e^(qV/kT)−1)', '解析（Shockley 方程）', '理想 diode、忽略串联电阻'],
  'conductivity': ['ρ(T) = ρ₀[1+α(T−T₀)]（金属）；半导体取指数型；R = ρL/A', '解析', '均匀材料、忽略尺寸效应'],
  'resistance-in-a-wire': ['R = ρL/A，A = πd²/4', '解析', '均匀截面、温度恒定'],
  'radio-waves': ['f₀ = 1/(2π√(LC))，λ = c/f₀；失谐度 = |f₀−f_台|/f_台', '解析', '理想 LC、忽略辐射阻尼'],
  'ohms-law': ['串联 R = R₁+R₂，并联 1/R = 1/R₁+1/R₂；I = V/R，分压/分流', '解析', '理想导线与电源、忽略温度效应'],
  'balloons': ['F = k q₁q₂/d²，k = 8.99×10⁹；感应电荷使气球被墙面吸引', '解析', '点电荷近似、悬挂平衡'],
  'faradays-law': ['ε = −N dΦ/dt，Φ = B·A·e^(−(x/w)²)', '半隐式欧拉 + 数值微分', '线圈面积恒定、磁场高斯型分布'],
  'faraday': ['ε = NBAω sin(ωt)，ε_rms = ε₀/√2', '解析（正弦）', '匀强磁场、匀速转动'],
  'efield': ['E = kΣqᵢr̂ᵢ/rᵢ²，V = kΣqᵢ/rᵢ', '解析叠加', '点电荷、静电场'],
  'electric-hockey': ['F = kqQ/r²，冰球在电场中运动并与墙壁弹性碰撞', '半隐式欧拉 + 碰撞反射', '点电荷、忽略磁场与摩擦'],
  'capacitor-lab': ['C = ε₀ε_r A/d，Q = CV，U = ½CV²，E = V/d', '解析', '平行板、边缘效应忽略'],
  'battery-resistor-circuit': ['I = ε/(R+r)，U = ε−Ir，P = I²R', '解析', '理想电池 + 恒定内阻'],
  'battery-voltage': ['U = ε−Ir，短路电流 ε/r，最大输出功率条件 R = r', '解析', '同上'],
  'charges-and-fields-scala': ['E = kΣqᵢr̂ᵢ/rᵢ²，V = kΣqᵢ/rᵢ', '解析叠加', '点电荷、二维平面'],
  'charges-and-fields': ['同上', '解析叠加', '同上'],
  'signal-circuit': ['U_C = ε(1−e^(−t/RC))，I = (ε/R)e^(−t/RC)，τ = RC', '解析（RC 充电）', '理想电容与电阻'],
  'circuit-construction-kit': ['串并联等效电阻 + KCL/KVL 求解各支路电流', '解析（线性电路）', '理想元件、稳态'],
  'inside-magnets': ['条形磁铁内外磁场方向；B 随距离衰减', '解析（偶极近似）', '静态磁场、探针无扰动'],
  'radiating-charge': ['拉莫尔公式 P = q²a²/(6πε₀c³)，a = Aω²', '解析', '非相对论、偶极近似'],
  'optical-quantum-control': ['二能级拉比振荡 P_e = (Ω²/Ω′²)sin²(Ω′t/2)，Ω′ = √(Ω²+Δ²)', '解析', '旋转波近似、无退相干'],
  'photoelectric': ['E_k,max = hc/λ − W，U_s = E_k/e，λ₀ = hc/W', '解析', '单光子吸收、逸出功恒定'],
  'molecules-and-light': ['红外吸收带按分子振动模式匹配；吸收率随光强线性', '解析（谱带查表）', '忽略压力展宽与多普勒展宽'],
  'rutherford-scattering': ['库仑散射 tan(θ/2) = q₁q₂/(2Eb)，r_min = C(1+1/sin(θ/2))', '速度 Verlet，12 子步，无量纲化 C=q₁q₂/(2E)', '点核、忽略电子屏蔽与核力'],
  'stern-gerlach': ['Δz = ½a(L/v)²，a = μ_B ∂B/∂z / m_Ag；自旋投影只有 ±½', '解析', '银原子、磁场线性梯度、小偏转'],
  'nuclear-physics': ['N = N₀e^(−λt)，T½ = ln2/λ，A = λN', '解析', '单一衰变模式、核数统计近似'],
  'mri': ['f₀ = (γ/2π)B₀ = 42.58 MHz/T；信号 ∝ (1−e^(−TE/T₁))e^(−TE/T₂)', '解析（自旋回波）', '质子成像、单组织体素'],
  'discharge-lamps': ['电子碰撞激发 → 自发辐射，谱线由能级差决定', '解析（谱线查表）', '低压气体、忽略自吸收'],
  'hydrogen-atom': ['Eₙ = −13.6/n² eV；1/λ = R(1/n₁²−1/n₂²)', '解析', '玻尔模型、无限核质量近似'],
  'bound-states': ['Eₙ = n²π²ħ²/(2mL²)（无限深阱），只统计 Eₙ < V₀ 的态', '解析（近似）', '无限深阱近似有限深阱，界面已注明'],
  'quantum-wave-interference': ['λ = h/p ≈ 1.226/√V nm，条纹间距 Δy = λL/d', '解析', '非相对论电子、单缝衍射忽略'],
  'quantum-tunneling': ['κ = √(2m(V₀−E))/ħ，T ≈ 16E(V₀−E)/V₀²·e^(−2κa)', '解析（WKB 近似）', '矩形势垒、单粒子、忽略多次反射'],
  'blackbody-spectrum': ['普朗克定律 B_λ = 2hc²/λ⁵·1/(e^(hc/λkT)−1)，λ_maxT = 2.898×10⁻³，M = σT⁴', '解析', '理想黑体、热平衡'],
};

const status = (s) => (s === 'pass' ? '✓' : s === 'done' || s === 'ported' || s === 'implemented' ? '✓' : '✗');
const lines = [
  '# 71 个实验：源码、模型与验收对照',
  '',
  `生成时间：${registry.updated_at}`,
  '',
  '说明：`源码` 列为交接包内 PhET 原项目路径；`关键源文件` 为原实现中的主要类/脚本（用于逐条对照算法），不代表本实现复制了这些代码。本实现是按其物理模型用 JavaScript 重写。',
  '',
];
let i = 0;
for (const e of registry.experiments) {
  i++;
  const note = NOTES[e.id] || ['—', '—', '—'];
  lines.push(`## ${i}. ${e.title}（\`${e.id}\`）`);
  lines.push('');
  lines.push(`- 分类：${e.category}　源码：${e.source.platform} \`${e.source.path}\`（${e.source_inventory?.file_count ?? 0} 个文件）`);
  if (e.source_inventory?.key_files?.length) lines.push(`- 关键源文件：${e.source_inventory.key_files.map(f => '`' + f + '`').join('、')}`);
  lines.push(`- 物理模型/公式：${note[0]}`);
  lines.push(`- 数值方法：${note[1]}`);
  lines.push(`- 主要假设/简化：${note[2]}`);
  lines.push(`- 验收：源码盘点 ${status(e.status.inventory)}　模型迁移 ${status(e.status.model)}　交互 ${status(e.status.interaction)}　数值 ${status(e.status.numeric)}　浏览器 ${status(e.status.browser)}`);
  lines.push(`- 入口：\`${e.url}\``);
  lines.push('');
}
await mkdir(path.join(ROOT, 'docs'), { recursive: true });
await writeFile(path.join(ROOT, 'docs', 'physics-lab-experiments.md'), lines.join('\n'), 'utf8');
console.log(`写入 docs/physics-lab-experiments.md，共 ${i} 个实验`);
