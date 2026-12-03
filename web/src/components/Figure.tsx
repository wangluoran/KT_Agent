export default function Figure({ name }: { name: string }) {
  if (name !== 'balance_vs_interaction') return null
  return (
    <svg viewBox="0 0 720 360" className="force-svg" role="img" aria-label="平衡力与相互作用力对比">
      <rect x="150" y="252" width="420" height="14" rx="3" fill="#fff" stroke="#d3d0c7" strokeWidth="1.5" />
      <rect x="280" y="214" width="150" height="38" rx="4" fill="#e6f0ed" stroke="#175d55" strokeWidth="2" />
      <text x="355" y="239" textAnchor="middle" fontSize="12.5" fill="#0f4a43" fontWeight="600">
        书
      </text>
      <line x1="200" y1="214" x2="200" y2="156" stroke="#2f6f9f" strokeWidth="3.5" />
      <polygon points="200,150 194,162 206,162" fill="#2f6f9f" />
      <line x1="200" y1="252" x2="200" y2="316" stroke="#a93b30" strokeWidth="3.5" />
      <polygon points="200,322 194,310 206,310" fill="#a93b30" />
      <text x="212" y="174" fontSize="12.5" fill="#2f6f9f" fontWeight="600">
        N 支持力（桌→书）
      </text>
      <text x="212" y="308" fontSize="12.5" fill="#a93b30" fontWeight="600">
        G 重力（地球→书）
      </text>
      <text x="120" y="352" fontSize="12.5" fill="#191a1c" fontWeight="700">
        ① 都作用在「书」上 → 一对平衡力
      </text>
      <line x1="540" y1="214" x2="540" y2="156" stroke="#2f6f9f" strokeWidth="3.5" />
      <polygon points="540,150 534,162 546,162" fill="#2f6f9f" />
      <line x1="540" y1="266" x2="540" y2="330" stroke="#2c7a58" strokeWidth="3.5" />
      <polygon points="540,336 534,324 546,324" fill="#2c7a58" />
      <text x="400" y="174" fontSize="12.5" fill="#2f6f9f" fontWeight="600">
        N 桌对书（作用在书）
      </text>
      <text x="400" y="322" fontSize="12.5" fill="#2c7a58" fontWeight="600">
        P 书对桌（作用在桌面）
      </text>
      <text x="400" y="352" fontSize="12.5" fill="#191a1c" fontWeight="700">
        ② 作用在两个物体上 → 相互作用力
      </text>
    </svg>
  )
}
