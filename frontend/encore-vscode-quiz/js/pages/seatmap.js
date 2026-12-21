const PI = Math.PI;
// Real seat statuses loaded from the database API
let dbSeatStatuses = {};
const rad = d => d*PI/180;

const ell = (cx, cy, a, b, c, d, a1, a2) => {
  const p = (rx, ry, g) => [cx+rx*Math.cos(rad(g)), cy+ry*Math.sin(rad(g))].map(v => v.toFixed(1)).join(' ');
  return `M${p(a,b,a1)}A${a} ${b} 0 0 1 ${p(a,b,a2)}L${p(c,d,a2)}A${c} ${d} 0 0 0 ${p(c,d,a1)}Z`
};

const fan = (cx, cy, r1, r2, a1, a2) => {
  const p = (r, g) => [cx+r*Math.sin(rad(g)), cy+r*Math.cos(rad(g))].map(v => v.toFixed(1)).join(' ');
  return `M${p(r2,a1)}A${r2} ${r2} 0 0 0 ${p(r2,a2)}L${p(r1,a2)}A${r1} ${r1} 0 0 1 ${p(r1,a1)}Z`
};

function isOut(c, z) {
  const statuses = dbSeatStatuses[c.code];

  if (!statuses) return false;

  const prefix = z.dbZoneId + '-';
  const seats = Object.entries(statuses)
    .filter(([seatId]) => seatId.startsWith(prefix));

  return seats.length > 0 &&
    seats.every(([, status]) => status === 'Sold');
}

function zoneEl(c, z, tag, attrs, lx, ly, sub = '') {
  const o = isOut(c, z);
  const cls = c.classes?.[z.cls];
  const col = o ? '#2a3250' : (cls?.c || '#7b51fc');
  const label = o ? 'Sold' : (z.label || 'Zone');

  return `
    <g class="z ${o ? 'out' : ''}" data-k="${z.k}">
      <${tag}
        ${attrs}
        fill="${col}"
        stroke="#0a0e17"
        stroke-width="3"
      />
      <text
        x="${lx}"
        y="${ly}"
        text-anchor="middle"
        font-size="${c.map == 'ring' ? 14 : 15}"
        font-weight="700"
        fill="${o ? '#6b7691' : '#10131c'}"
      >${label}</text>
      ${
        sub && !o
          ? `<text x="${lx}" y="${ly + 17}"
              text-anchor="middle"
              font-size="12"
              font-weight="700"
              fill="#10131c">${sub}</text>`
          : ''
      }
    </g>
  `;
}


function overview(c) {
  // Dynamic concerts: render zones from database
  if (c.dbDynamic) {
    const zones = c.zones || [];
    const cols = 3;
    const cardW = 210, cardH = 100, gap = 14;
    const rows = Math.ceil(zones.length / cols);
    const height = Math.max(180, rows * (cardH + gap) + 70);

    let s = `<svg viewBox="0 0 700 ${height}">
      <rect x="240" y="8" width="220" height="42" rx="8" fill="#850505"/>
      <text x="350" y="35" text-anchor="middle" font-size="18"
        font-weight="800" fill="white">STAGE</text>`;

    zones.forEach((z, i) => {
      const x = 25 + (i % cols) * (cardW + gap);
      const y = 70 + Math.floor(i / cols) * (cardH + gap);
      const cls = c.classes[z.cls];
      const price = cls ? money(cls.p) : '';

      s += zoneEl(
        c, z, 'rect',
        `x="${x}" y="${y}" width="${cardW}" height="${cardH}" rx="10"`,
        x + cardW / 2,
        y + 42,
        `${z.seatCount || z.capacity || 0} seats · ${price}`
      );
    });

    return s + '</svg>';
  }

  const Zs = k => c.zones.find(z => z.k == k);

  if (c.map == 'ring') {
    let s = '<svg viewBox="0 0 1000 500"><g>', cx = 500, cy = 250;
    c.zones.forEach(z => {
      const n = +z.k, inner = n < 200, i = (n%100)-1,
        span = inner ? 30 : 22.5,
        mid = (inner ? 15 : 11.25)+span*i,
        a1 = mid-span/2+.8, a2 = mid+span/2-.8,
        R = inner ? [300, 150, 230, 85] : [392, 235, 318, 165],
        rm = (R[0]+R[2])/2, rym = (R[1]+R[3])/2;

      s += zoneEl(c, z, 'path', `d="${ell(cx,cy,...R,a1,a2)}"`,
        cx+rm*Math.cos(rad(mid)),
        cy+rym*Math.sin(rad(mid))+4);
    });

    return s+`<g stroke="#7553f7" stroke-width="22" stroke-linecap="round" pointer-events="none"><line x1="400" y1="170" x2="600" y2="330"/><line x1="600" y1="170" x2="400" y2="330"/></g><circle cx="500" cy="250" r="34" fill="#7553f7"/><text x="500" y="254" text-anchor="middle" font-size="12" font-weight="800">STAGE</text></g></svg>`;
  }

  if (c.map == 'fan') {
    let s = '<svg viewBox="0 0 700 410"><rect x="255" y="8" width="190" height="46" fill="#24523a"/><text x="350" y="37" text-anchor="middle" font-weight="700">Stage</text>', cx = 350, cy = 62;

    const ring = (ks, r1, r2, A) => ks.forEach((k, i) => {
      const z = Zs(k), w = 2*A/ks.length,
        a1 = -A+w*i+1, a2 = -A+w*(i+1)-1,
        m = rad((a1+a2)/2), r = (r1+r2)/2;

      s += zoneEl(c, z, 'path', `d="${fan(cx,cy,r1,r2,a1,a2)}"`,
        cx+r*Math.sin(m), cy+r*Math.cos(m)+4);
    });

    ring(['VIP'], 62, 120, 48);
    ring(['1C', '1B', '1A'], 125, 185, 60);
    ring(['2E', '2D', '2C', '2B', '2A'], 190, 250, 66);
    ring(['3G', '3F', '3E', '3D', '3C', '3B', '3A'], 255, 320, 72);

    return s+'</svg>';
  }

  const B = (k, x, y, w, h, sub) =>
    zoneEl(c, Zs(k), 'rect',
      `x="${x}" y="${y}" width="${w}" height="${h}" rx="9"`,
      x+w/2, y+h/2,
      sub ? money(c.classes[Zs(k).cls].p) : ''
    );

  return `<svg viewBox="0 0 700 430"><rect x="240" y="8" width="220" height="50" fill="#850505"/><text x="350" y="40" text-anchor="middle" font-size="22" font-weight="800">STAGE</text><text x="30" y="82" font-size="10" font-weight="700" fill="#9aa6bd">TẦNG 1 · TẦNG TRỆT</text>
 ${B('VL',30,92,150,44)+B('VC',190,92,320,44,1)+B('VR',520,92,150,44)+B('1L',28,144,152,102)+B('1C',186,144,328,102,1)+B('1R',520,144,152,102)}
 <line x1="30" x2="670" y1="262" y2="262" stroke="#2a3250" stroke-dasharray="4"/><rect x="265" y="252" width="170" height="20" rx="10" fill="#1b2437"/><text x="350" y="266" text-anchor="middle" font-size="10" font-weight="700">↑ TẦNG 2 · BAN CÔNG ↑</text>
 ${B('2L',30,284,150,62)+B('2C',190,284,320,62,1)+B('2R',520,284,150,62)+B('3L',30,354,150,70)+B('3C',190,354,320,70,1)+B('3R',520,354,150,70)}</svg>`;
}

const ROWS = 'ABCDEFGHIJ';

function st(c, z, id) {
  const k = z.k + '-' + id;

  // Ghế do chính người dùng đang giữ
  if (sel().items.some(i => i.key === k)) {
    return 'X';
  }

  const seatId = z.dbZoneId + '-' + id;
  const status = dbSeatStatuses[c.code]?.[seatId];

  if (status === 'Sold') return 'S';
  if (status === 'Hold') return 'H';
  if (status === 'Available') return 'A';

  // Không có dữ liệu hoặc không tìm thấy ghế
  return 'U';
}



function detail(c, z) {
  const cls = c.classes[z.cls];
  const col = cls ? cls.c : '#7b51fc';
  const cv = c.map == 'hall' ? 0 : 1.5;

  const cols = c.dbDynamic
    ? Number(z.seatsPerRow || 0)
    : 10;

  const rowCount = Number(z.rows || 0);

  const seatCount = c.dbDynamic
    ? Number(z.seatCount || z.capacity || rowCount * cols)
    : rowCount * cols;

  if (!cols || !rowCount || !seatCount) {
    return '<div class="empty">Seat layout is unavailable.</div>';
  }

  const spacing = c.dbDynamic ? 34 : 53;
  const left = c.dbDynamic ? 45 : 80;
  const radius = c.dbDynamic ? 12 : 16;

  const width = c.dbDynamic
    ? left * 2 + cols * spacing
    : 640;

  const height = rowCount * 46 + 50;

  let s = `<svg viewBox="0 0 ${width} ${height}">`;

  for (let r = 0; r < rowCount; r++) {
    const L = String.fromCharCode(65 + r);
    const y0 = 36 + r * 46;

    s += `
      <text x="15" y="${y0 + 5}"
        fill="#9aa6bd" font-weight="700">${L}</text>

      <text x="${width - 15}" y="${y0 + 5}"
        fill="#9aa6bd" font-weight="700"
        text-anchor="end">${L}</text>
    `;

    for (let i = 0; i < cols; i++) {
      // Không vẽ ghế vượt quá số ghế thực tế
      const seatIndex = r * cols + i;

      if (c.dbDynamic && seatIndex >= seatCount) {
        continue;
      }

      const n = i + 1;
      const id = L + pad(n);
      const S = st(c, z, id);

      const x = left + i * spacing;
      const y = y0 + Math.pow(i - (cols - 1) / 2, 2) * cv;

      const available = S === 'A' || S === 'X';
      const sold = S === 'S';
      const held = S === 'H' || S === 'U';
      const selected = S === 'X';

      s += `
        <g class="z ${available ? '' : 'out'}" data-s="${id}">
          <circle
            cx="${x}"
            cy="${y}"
            r="${radius}"
            fill="${
              sold
                ? '#2a3250'
                : selected
                  ? '#fff'
                  : held
                    ? 'none'
                    : col
            }"
            ${
              held
                ? 'stroke="#9aa6bd" stroke-dasharray="3"'
                : selected
                  ? 'stroke="#7553f7" stroke-width="4"'
                  : ''
            }
          />

          <text
            x="${x}"
            y="${y + 4}"
            text-anchor="middle"
            font-size="${c.dbDynamic ? 9 : 11}"
            font-weight="700"
            fill="${
              selected
                ? '#7553f7'
                : available
                  ? '#10131c'
                  : '#6b7691'
            }"
          >${selected ? '✓' : n}</text>
        </g>
      `;
    }
  }

  return s + '</svg>';
}


function legend(c) {
  const v = c.vn;

  return `
    <div class="leg">
      ${Object.entries(c.classes || {}).map(([k, o]) => `
        <span>
          <i style="background:${o.c || '#7b51fc'}"></i>
          ${o.name || k} ${money(o.p)}
        </span>
      `).join('')}
    </div>

    <div class="leg">
      <span>
        <i style="background:#2a3250"></i>
        ${v ? 'Đã bán' : 'Sold'}
      </span>
      <span>
        <i style="border:2px dashed #9aa6bd"></i>
        ${v ? 'Đang giữ' : 'Held'}
      </span>
    </div>
  `;
}
