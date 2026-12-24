// One venue layout used by BOTH the admin preview and the customer seat map.
// venueMap(type, zones): type = 'Theater' | 'Arena' | 'Stadium'
// zones = [{id, name, sub, color, soldOut}] in saved order (first category = closest to stage)
function venueMap(type, zones) {
  const text = (x, y, label, sub) =>
    `<text x="${x}" y="${y}" text-anchor="middle" font-size="12" font-weight="700" fill="#10131c">${esc(label)}</text>` +
    (sub ? `<text x="${x}" y="${y + 13}" text-anchor="middle" font-size="10" fill="#10131c">${esc(sub)}</text>` : '');
  const shape = (z, tag, attrs, x, y) =>
    `<g class="z ${z.soldOut ? 'out' : ''}" data-k="${esc(z.id)}"><${tag} ${attrs} fill="${z.soldOut ? '#56607a' : esc(z.color)}" stroke="#0a0e17" stroke-width="3"/>` +
    text(x, y, z.soldOut ? 'Sold' : z.name, z.soldOut ? '' : z.sub) + '</g>';
  const stage = (x, y, w) =>
    `<rect x="${x - w / 2}" y="${y}" width="${w}" height="34" rx="8" fill="#850505"/><text x="${x}" y="${y + 22}" text-anchor="middle" font-size="14" font-weight="800" fill="#fff">STAGE</text>`;
  const svg = (w, h, body) =>
    `<svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto" role="img" aria-label="${type} seat map">${body}</svg>`;

  if (type !== 'Arena' && type !== 'Stadium') {          // Theater: rows of blocks facing the stage
    const body = zones.map((z, i) => {
      const x = 25 + (i % 3) * 220, y = 66 + Math.floor(i / 3) * 80;
      return shape(z, 'rect', `x="${x}" y="${y}" width="210" height="70" rx="8"`, x + 105, y + 33);
    }).join('');
    return svg(700, Math.max(170, 76 + Math.ceil(zones.length / 3) * 80), stage(350, 10, 260) + body);
  }

  // Arena = half rings in front of the stage, Stadium = full oval rings around a centre stage
  const full = type === 'Stadium';
  const rings = [];
  for (let i = 0, n = 0; i < zones.length; n++) {
    const size = full ? 8 + n * 6 : 4 + n * 3;
    rings.push(zones.slice(i, i + size));
    i += size;
  }
  const T = 62, rx0 = full ? 120 : 80, ry0 = full ? 70 : 80;
  const outer = Math.max(1, rings.length);
  const W_ = 2 * (rx0 + outer * T) + 20;
  const H_ = full ? 2 * (ry0 + outer * T) + 20 : 50 + ry0 + outer * T + 20;
  const cx = W_ / 2, cy = full ? H_ / 2 : 50;
  const pt = (rx, ry, a) => `${(cx + rx * Math.cos(a * Math.PI / 180)).toFixed(1)} ${(cy + ry * Math.sin(a * Math.PI / 180)).toFixed(1)}`;
  let body = stage(cx, full ? cy - 17 : 8, 140);
  rings.forEach((ring, n) => {
    const a = rx0 + n * T, b = ry0 + n * T, A = a + T - 6, B = b + T - 6;
    const span = (full ? 360 : 180) / ring.length;
    ring.forEach((z, i) => {
      const s = (full ? -90 : 0) + i * span + .8, e = s + Math.min(span - 1.6, 358);
      const big = e - s > 180 ? 1 : 0, mid = (s + e) / 2 * Math.PI / 180;
      body += shape(z, 'path',
        `d="M${pt(A, B, s)}A${A} ${B} 0 ${big} 1 ${pt(A, B, e)}L${pt(a, b, e)}A${a} ${b} 0 ${big} 0 ${pt(a, b, s)}Z"`,
        cx + (a + A) / 2 * Math.cos(mid), cy + (b + B) / 2 * Math.sin(mid));
    });
  });
  return svg(W_, H_, body);
}
