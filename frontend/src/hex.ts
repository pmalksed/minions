// Pointy-top hex layout in axial coords.
export const SQRT3 = Math.sqrt(3)

export function axialToPixel(q: number, r: number, size: number): [number, number] {
  const x = size * SQRT3 * (q + r / 2)
  const y = size * 1.5 * r
  return [x, y]
}

export function hexCorners(cx: number, cy: number, size: number): [number, number][] {
  const pts: [number, number][] = []
  for (let i = 0; i < 6; i++) {
    const angle = (Math.PI / 180) * (60 * i - 30)
    pts.push([cx + size * Math.cos(angle), cy + size * Math.sin(angle)])
  }
  return pts
}

export function hexPolygon(cx: number, cy: number, size: number): string {
  return hexCorners(cx, cy, size)
    .map(([x, y]) => `${x.toFixed(2)},${y.toFixed(2)}`)
    .join(' ')
}

export function boardPixelSize(width: number, height: number, size: number): [number, number] {
  // compute bounding box over all corners
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
  for (let r = 0; r < height; r++) {
    for (let q = 0; q < width; q++) {
      const [cx, cy] = axialToPixel(q, r, size)
      for (const [x, y] of hexCorners(cx, cy, size)) {
        minX = Math.min(minX, x); minY = Math.min(minY, y)
        maxX = Math.max(maxX, x); maxY = Math.max(maxY, y)
      }
    }
  }
  return [maxX - minX, maxY - minY]
}

export function boardOrigin(width: number, height: number, size: number): [number, number] {
  let minX = Infinity, minY = Infinity
  for (let r = 0; r < height; r++) {
    for (let q = 0; q < width; q++) {
      const [cx, cy] = axialToPixel(q, r, size)
      for (const [x, y] of hexCorners(cx, cy, size)) {
        minX = Math.min(minX, x); minY = Math.min(minY, y)
      }
    }
  }
  return [minX, minY]
}

export function hexDistance(a: [number, number], b: [number, number]): number {
  const dq = a[0] - b[0]
  const dr = a[1] - b[1]
  return (Math.abs(dq) + Math.abs(dr) + Math.abs(dq + dr)) / 2
}

export function key(c: [number, number]): string {
  return `${c[0]},${c[1]}`
}
