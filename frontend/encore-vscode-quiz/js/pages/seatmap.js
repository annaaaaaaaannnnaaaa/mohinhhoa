// Seat rows returned by the database, per concert
let dbSeats = {};

const zoneSeats = (c, z) => (dbSeats[c.code] || []).filter(s => s.ZoneID === z.k);
const isOut = (c, z) => {
  const list = zoneSeats(c, z);
  return list.length > 0 && list.every(s => s.Status === 'Sold');
};

function overview(c) {
  return venueMap(c.venueType, c.zones.map(z => ({
    id: z.k, name: z.label,
    sub: money(c.classes[z.cls]?.p || 0),
    color: c.classes[z.cls]?.c || '#7b51fc',
    soldOut: isOut(c, z)
  })));
}

function detail(c, z) {
  const seats = zoneSeats(c, z);
  if (!seats.length) return '<div class="empty">Seat layout is unavailable.</div>';
  const rows = {};
  seats.forEach(s => (rows[s.RowNumber] = rows[s.RowNumber] || []).push(s));
  const names = Object.keys(rows).sort();
  const cols = Math.max(...seats.map(s => s.SeatNumber));
  const mid = (cols - 1) / 2;
  const curve = c.venueType === 'Theater' || !mid ? 0 : Math.min(1.5, 40 / (mid * mid));
  const width = 90 + cols * 34, height = names.length * 46 + 90;
  const col = c.classes[z.cls]?.c || '#7b51fc';
  const chosen = new Set(sel().items.map(i => i.seatId));
  let s = `<svg viewBox="0 0 ${width} ${height}">`;
  names.forEach((row, r) => {
    const y0 = 36 + r * 46;
    s += `<text x="12" y="${y0 + 5}" fill="#9aa6bd" font-weight="700">${esc(row)}</text>`;
    rows[row].forEach(seat => {
      const x = 45 + (seat.SeatNumber - 1) * 34;
      const y = y0 + Math.pow(seat.SeatNumber - 1 - mid, 2) * curve;
      const mine = chosen.has(seat.SeatID), sold = seat.Status === 'Sold';
      const held = !mine && seat.Status === 'Hold';
      s += `<g class="z ${sold || held ? 'out' : ''}" data-s="${esc(seat.SeatID)}">
        <circle cx="${x}" cy="${y}" r="12" fill="${mine ? '#fff' : sold ? '#2a3250' : held ? 'none' : col}"
          ${held ? 'stroke="#9aa6bd" stroke-dasharray="3"' : mine ? 'stroke="#7553f7" stroke-width="4"' : ''}/>
        <text x="${x}" y="${y + 3}" text-anchor="middle" font-size="9" font-weight="700"
          fill="${mine ? '#7553f7' : sold || held ? '#6b7691' : '#10131c'}">${mine ? '✓' : seat.SeatNumber}</text></g>`;
    });
  });
  return s + '</svg>';
}

function legend(c) {
  return `<div class="leg">${Object.values(c.classes).map(o =>
    `<span><i style="background:${o.c}"></i>${o.name} ${money(o.p)}</span>`).join('')}</div>
    <div class="leg"><span><i style="background:#2a3250"></i>Sold</span>
    <span><i style="border:2px dashed #9aa6bd"></i>Held</span></div>`;
}
