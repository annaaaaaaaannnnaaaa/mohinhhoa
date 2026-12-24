// Customer seat selection and booking summary
const MAX_TICKETS = 6;
const pendingSeats = new Set();

function seats(id) {
  const c = cc(id);
  if (!c) return hdr('d') + '<div class="panel"><p>Concert not found.</p></div>';
  if (c.status !== 'OnSale') {
    return hdr('d') + `<div class="wrap"><h2>${c.card}</h2><p class="sub">${c.status === 'SoldOut' ? 'This concert is sold out.' : 'Tickets are not on sale.'}</p><a class="btn" href="#/">Back</a></div>`;
  }
  if (sel().cid !== id) W(SS, 'enc_sel', {cid: id, items: [], end: 0});
  delete dbSeats[c.code];          // always reload availability
  sv = {zone: null, zoom: 1};
  return hdr('d') + `
    <div class="seatpage">
      <div class="panel map" id="mp">
        <h2>${c.title}</h2>
        <p class="sub" style="margin:4px 0 14px">Select your seats / ${c.venue} / ${fmtDate(c.date)} · ${c.time}</p>
        <div class="zoom"><button id="zoomin">+</button><button id="zoomout">−</button></div>
        <div id="mc"></div>
      </div>
      <div class="panel" id="bk"></div>
    </div>`;
}

async function loadSeatStatuses(c) {
  dbSeats[c.code] = await apiGet(`/api/customer/concerts/${encodeURIComponent(c.code)}/seats`);
}

function drawMap() {
  const id = location.hash.split('/')[2];
  const c = cc(id), m = $('#mc');
  if (!m || !c) return;
  if (!dbSeats[c.code]) {
    m.innerHTML = '<div class="empty">Loading seat availability...</div>';
    drawBook();
    loadSeatStatuses(c)
      .then(() => { if ($('#mc') === m) drawMap(); })
      .catch(error => {
        console.error('Seat availability:', error);
        if ($('#mc') !== m) return;
        m.innerHTML = '<div class="empty"><p>Unable to load seat availability.</p><button id="retrySeats">Try again</button></div>';
        $('#retrySeats').onclick = drawMap;
      });
    return;
  }
  const zone = sv.zone && c.zones.find(z => z.k === sv.zone);
  m.innerHTML = (zone
    ? `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
         <button class="back" id="bk0">← Back</button>
         <div style="font-weight:700">${esc(zone.label)} <span style="color:#9aa6bd">${money(c.classes[zone.cls]?.p || 0)} / ticket</span></div>
       </div><div class="stage">${detail(c, zone)}</div>`
    : `<div class="stage">${overview(c)}</div>`) + legend(c);
  const svg = m.querySelector('svg');
  if (svg) svg.style.transform = `scale(${sv.zoom})`;
  if (zone) $('#bk0').onclick = () => { sv.zone = null; drawMap(); };
  m.querySelectorAll('[data-k]').forEach(g => g.onclick = () => {
    const z = c.zones.find(x => x.k === g.dataset.k);
    if (!z) return;
    if (isOut(c, z)) return toast('This section is sold out');
    sv.zone = z.k;
    drawMap();
  });
  m.querySelectorAll('[data-s]').forEach(g => g.onclick = () => pick(c, g.dataset.s));
  drawBook();
}

function saveSelection(S) {
  S.end = S.items.length ? Math.min(...S.items.map(x => x.expiresAt)) : 0;
  W(SS, 'enc_sel', S);
}

async function pick(c, seatId) {
  if (pendingSeats.has(seatId)) return;
  const token = localStorage.getItem('enc_token');
  if (!token) return toast('Please log in again');
  const seat = (dbSeats[c.code] || []).find(s => s.SeatID === seatId);
  const existing = sel().items.find(x => x.seatId === seatId);
  if (!existing) {
    if (!seat || seat.Status !== 'Available') {
      return toast(seat?.Status === 'Sold' ? 'This seat is sold' : 'This seat is being held');
    }
    if (sel().items.length + pendingSeats.size >= MAX_TICKETS) return toast(`Maximum ${MAX_TICKETS} tickets per order`);
  }
  pendingSeats.add(seatId);
  try {
    const res = await fetch(existing ? `/api/customer/seat-holds/${existing.holdId}` : '/api/customer/seat-holds', {
      method: existing ? 'DELETE' : 'POST',
      headers: {'Content-Type': 'application/json', Authorization: 'Bearer ' + token},
      body: existing ? undefined : JSON.stringify({SeatID: seatId})
    });
    const json = await res.json();
    if (!res.ok || !json.success) throw new Error(json.message || 'Unable to update this seat.');
    const S = sel();
    if (existing) {
      S.items = S.items.filter(x => x.seatId !== seatId);
      if (seat) seat.Status = 'Available';
    } else {
      const z = c.zones.find(x => x.k === seat.ZoneID);
      S.items.push({
        key: seatId, seatId, zone: z.k, zl: z.label, cls: z.cls, cn: c.classes[z.cls].name,
        row: seat.RowNumber, n: seat.SeatNumber, price: c.classes[z.cls].p,
        holdId: json.data.HoldID,
        expiresAt: Date.now() + json.data.ExpiresInSeconds * 1000   // server time, not the device clock
      });
      seat.Status = 'Hold';
    }
    saveSelection(S);
    drawMap();
  } catch (error) {
    toast(error.message || 'Something went wrong.');
    delete dbSeats[c.code];
    drawMap();
  } finally {
    pendingSeats.delete(seatId);
  }
}

function drawBook() {
  const S = sel(), c = cc(S.cid);
  if (!c || !$('#bk')) return;
  const qty = S.items.length;
  const sub = S.items.reduce((a, x) => a + x.price, 0);
  const fee = qty * c.fee;
  $('#bk').innerHTML = `
    <h2 style="margin:0">Your booking</h2>
    <p class="sub" style="margin:6px 0 16px;font-size:13px">${c.title} • ${fmtDate(c.date)} • ${c.venue}</p>
    <b style="font-size:13px">Selected seats</b>
    <div style="margin-top:10px">${S.items.map((x, i) => `
      <div class="sel"><div><b>${x.cn} - Row ${x.row}, Seat ${x.n}</b><small>${esc(x.zl)} · Ticket price</small></div>
      <span><b>${money(x.price)}</b> <button data-x="${i}">✕</button></span></div>`).join('')
      || '<p class="sub">No seats selected yet.</p>'}</div>
    <div class="tot"><span>Quantity</span><b>${qty}</b></div>
    <div class="tot"><span>Subtotal (tickets)</span><b>${money(sub)}</b></div>
    <div class="tot"><span>Service fee (${money(c.fee)} × ${qty})</span><b>${money(fee)}</b></div>
    <div class="tot big"><span>Total amount</span><b>${money(sub + fee)}</b></div>
    ${qty ? `<div class="chip">● Seats held for <span id="hold">${mmss(Math.max(0, Math.round((S.end - Date.now()) / 1000)))}</span></div>` : ''}
    <p class="sub" style="font-size:12px">Maximum ${MAX_TICKETS} tickets per order · seats are held for 10 minutes</p>
    <br><button class="btn" style="width:100%" id="pay" ${qty ? '' : 'disabled'}>Continue to payment</button>`;
  $('#bk').querySelectorAll('[data-x]').forEach(b => b.onclick = () => pick(c, sel().items[+b.dataset.x].seatId));
  $('#pay').onclick = () => { if (sel().items.length) location.hash = '#/checkout/' + c.id; };
}

function stimer() {
  drawMap();
  tmr = setInterval(() => {
    const S = sel(), h = $('#hold');
    if (!S.end || !h) return;
    const seconds = Math.round((S.end - Date.now()) / 1000);
    if (seconds <= 0) {
      W(SS, 'enc_sel', {cid: S.cid, items: [], end: 0});
      delete dbSeats[cc(S.cid)?.code];
      toast('Hold expired – seats released');
      drawMap();
    } else {
      h.textContent = mmss(seconds);
    }
  }, 1000);
}
