
function seats(id) {
  const c = cc(id);
  const S = sel();

  if (!c) {
    return hdr('d') + `
      <div class="panel">
        <p>Concert not found.</p>
      </div>
    `;
  }

  if (S.cid != id) {
    W(SS, 'enc_sel', { cid: id, items: [], end: 0 });
  }

  sv = { zone: null, zoom: 1 };

  return hdr('d') + `
    <div class="seatpage">
      <div class="panel map" id="mp">
        <h2>${c.title}</h2>
        <p class="sub" style="margin:4px 0 14px">
          Select your seats / ${c.venue} / ${fmtDate(c.date)}
        </p>
        <div class="zoom">
          <button id="zoomin">+</button>
          <button id="zoomout">−</button>
        </div>
        <div id="mc"></div>
      </div>
      <div class="panel" id="bk"></div>
    </div>
  `;
}

function drawMap() {
  const id = location.hash.split('/')[2];
  const c = cc(id);
  const m = $('#mc');

  if (!m || !c) return;

  // Chưa có dữ liệu trạng thái ghế
  if (!dbSeatStatuses[c.code]) {
    m.innerHTML = `
      <div style="text-align:center;padding:40px;color:#9aa6bd">
        Loading seat availability...
      </div>
    `;

    loadSeatStatuses(c)
      .then(() => {
        if (
          $('#mc') === m &&
          location.hash.split('/')[2] === id
        ) {
          drawMap();
        }
      })
      .catch(error => {
        console.error('Seat availability:', error);

        if ($('#mc') === m) {
          m.innerHTML = `
            <div style="text-align:center;padding:40px">
              <p>Unable to load seat availability.</p>
              <button id="retrySeats">Try again</button>
            </div>
          `;

          $('#retrySeats').onclick = () => {
            delete dbSeatStatuses[c.code];
            drawMap();
          };
        }
      });

    return;
  }

  const z = sv.zone && c.zones.find(x => x.k == sv.zone);

  if (z && !c.classes[z.cls]) {
    sv.zone = null;
  }

  const activeZone = sv.zone
    ? c.zones.find(x => x.k == sv.zone)
    : null;

   const activeClass = activeZone
    ? c.classes?.[activeZone.cls]
    : null;

  m.innerHTML = (
    activeZone
      ? `
        <div style="
          display:flex;
          justify-content:space-between;
          align-items:center;
          margin-bottom:10px
        ">
          <button class="back" id="bk0">
            ← Quay lại
          </button>

          <div style="font-weight:700">
            ${activeZone.label}
            <span style="color:#9aa6bd">
              ${money(activeClass?.p || 0)} / ticket
            </span>
          </div>
        </div>

        <div class="stage">${detail(c, activeZone)}</div>
      `
      : `<div class="stage">${overview(c)}</div>`
  ) + legend(c);

  const svg = m.querySelector('svg');

  if (svg) {
    svg.style.transform = `scale(${sv.zoom})`;
  }

  if (activeZone) {
    $('#bk0').onclick = () => {
      sv.zone = null;
      drawMap();
    };
  }

  m.querySelectorAll('[data-k]').forEach(g => {
    g.onclick = () => {
      const zz = c.zones.find(x => x.k == g.dataset.k);

      if (!zz) return;

      if (isOut(c, zz)) {
        return toast(
          c.vn
            ? 'Khu này đã bán hết'
            : 'This section is sold out'
        );
      }

      sv.zone = zz.k;
      drawMap();
    };
  });

  m.querySelectorAll('[data-s]').forEach(g => {
    g.onclick = () => {
      if (activeZone) {
        pick(c, activeZone, g.dataset.s);
      }
    };
  });

  drawBook();
}

const pendingSeats = new Set();
const pendingSeatHolds = new Set();
const seatStatusRequests = {};

async function loadSeatStatuses(c) {
  if (dbSeatStatuses[c.code]) return;

  if (seatStatusRequests[c.code]) {
    return seatStatusRequests[c.code];
  }

  seatStatusRequests[c.code] = (async () => {
    const res = await fetch(
      `/api/customer/concerts/${encodeURIComponent(c.code)}/seats`
    );

    const json = await res.json();

    if (!res.ok || !json.success || !Array.isArray(json.data)) {
      throw new Error(
        json.message || 'Unable to load seat availability.'
      );
    }

    const statuses = {};

    json.data.forEach(seat => {
      statuses[seat.SeatID] = seat.Status;
    });

    dbSeatStatuses[c.code] = statuses;
  })();

  try {
    await seatStatusRequests[c.code];
  } finally {
    delete seatStatusRequests[c.code];
  }
}

async function pick(c, z, sid) {
  const S = sel();
  const key = z.k + '-' + sid;
  const seatId = (z.dbZoneId || z.k) + '-' + sid;

  if (pendingSeats.has(key)) return;

  pendingSeats.add(key);

  try {
    const token = localStorage.getItem('enc_token');

    if (!token) {
      toast('Please log in again');
      return;
    }

    const index = S.items.findIndex(x => x.key === key);

    // BỎ GIỮ GHẾ
    if (index >= 0) {
      const item = S.items[index];

      if (item.holdId) {
        const res = await fetch(
          `/api/customer/seat-holds/${item.holdId}`,
          {
            method: 'DELETE',
            headers: {
              Authorization: 'Bearer ' + token
            }
          }
        );

        const json = await res.json();

        if (!res.ok || !json.success) {
          throw new Error(
            json.message || 'Unable to release seat.'
          );
        }

        dbSeatStatuses[c.code] ||= {};
        dbSeatStatuses[c.code][seatId] = 'Available';
      }

      // Đọc selection mới nhất trước khi cập nhật
      const latest = sel();
      const currentIndex = latest.items.findIndex(
        x => x.key === key
      );

      if (currentIndex >= 0) {
        latest.items.splice(currentIndex, 1);
      }

      const expiryTimes = latest.items
        .map(x => x.expiresAt)
        .filter(Number.isFinite);

      latest.end = expiryTimes.length
        ? Math.min(...expiryTimes)
        : 0;

      W(SS, 'enc_sel', latest);
      drawMap();
      return;
    }

    // KIỂM TRA TRẠNG THÁI GHẾ
    const status = st(c, z, sid);

    if (status === 'S' || status === 'H' || status === 'U') {
  toast(
    status === 'S'
      ? 'This seat is sold'
      : status === 'H'
        ? 'This seat is being held by another customer'
        : 'Seat availability is still loading. Please try again.'
  );
  return;
}

    // GIỚI HẠN 6 VÉ
    if (S.items.length + pendingSeatHolds.size >= 6) {
      toast('Maximum 6 tickets per order');
      return;
    }

    pendingSeatHolds.add(key);

    // GỌI API GIỮ GHẾ
    const res = await fetch('/api/customer/seat-holds', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: 'Bearer ' + token
      },
      body: JSON.stringify({
        SeatID: seatId
      })
    });

    const json = await res.json();

    if (!res.ok || !json.success) {
      throw new Error(
        json.message || 'Unable to hold seat.'
      );
    }

    dbSeatStatuses[c.code] ||= {};
    dbSeatStatuses[c.code][seatId] = 'Hold';

    const expiresAt = Date.parse(
      json.data.ExpiresAt.replace(' ', 'T') + 'Z'
    );

    if (!Number.isFinite(expiresAt)) {
      throw new Error('Invalid seat hold expiration time.');
    }

    // Đọc selection mới nhất sau khi API trả về
    const latest = sel();

    // Tránh thêm trùng ghế
    if (!latest.items.some(x => x.key === key)) {
      latest.items.push({
        key: key,
        seatId: seatId,
        zone: z.k,
        zl: z.label,
        cls: z.cls,
        row: sid[0],
        n: Number(sid.slice(1)),
        price: Number(c.classes[z.cls].p),
        holdId: json.data.HoldID,
        expiresAt: expiresAt
      });
    }

    const expiryTimes = latest.items
      .map(x => x.expiresAt)
      .filter(Number.isFinite);

    latest.end = expiryTimes.length
      ? Math.min(...expiryTimes)
      : 0;

    W(SS, 'enc_sel', latest);
    drawMap();

  } catch (error) {
    toast(error.message || 'Something went wrong.');
  } finally {
    pendingSeats.delete(key);
    pendingSeatHolds.delete(key);
  }
}

function drawBook() {
  const S = sel();
  const c = cc(S.cid);

  if (!c || !$('#bk')) return;

  const sub = S.items.reduce(
    (total, item) => total + Number(item.price || 0),
    0
  );

  const fee = S.items.length * Number(c.fee || 0);

  $('#bk').innerHTML = `
    <h2 style="margin:0">Your booking</h2>

    <p class="sub" style="margin:6px 0 16px;font-size:13px">
      ${c.title} • ${fmtDate(c.date)} • ${c.venue}
    </p>

    <b style="font-size:13px">Selected seats</b>

    <div style="margin-top:10px">
      ${
        S.items.map((x, i) => `
          <div class="sel">
            <div>
              <b>${x.cls} - Row ${x.row}, Seat ${x.n}</b>
              <small>${x.zl}</small>
            </div>
            <span>
              <b>${money(x.price)}</b>
              <button data-x="${i}">✕</button>
            </span>
          </div>
        `).join('')
        || '<p class="sub">No seats selected yet.</p>'
      }
    </div>

    <div class="tot">
      <span>Subtotal</span>
      <b>${money(sub)}</b>
    </div>

    <div class="tot">
      <span>Service fee</span>
      <b>${money(fee)}</b>
    </div>

    <div class="tot big">
      <span>Total</span>
      <b>${money(sub + fee)}</b>
    </div>

    <div class="chip">
      ● Seats held for
      <span id="hold">
        ${mmss(
          S.end
            ? Math.max(0, Math.round((S.end - Date.now()) / 1000))
            : 600
        )}
      </span>
    </div>

    <p class="sub" style="font-size:12px">
      Maximum 6 tickets per order
    </p>

    <br>

    <button
      class="btn"
      style="width:100%"
      id="pay"
      ${S.items.length ? '' : 'disabled'}
    >
      Continue to payment
    </button>
  `;

  $('#bk').querySelectorAll('[data-x]').forEach(b => {
    b.onclick = async () => {
      const current = sel();
      const item = current.items[Number(b.dataset.x)];

      if (!item) return;

      const zone = c.zones.find(z => z.k === item.zone);

      if (zone) {
        const sid = item.row + pad(item.n);
        await pick(c, zone, sid);
      }
    };
  });

  $('#pay').onclick = () => {
    if (!sel().items.length) return;

    location.hash = '#/checkout/' + c.id;
  };
}

function stimer() {
  drawMap();

  tmr = setInterval(() => {
    const S = sel();
    const h = $('#hold');

    if (!S.end || !h) return;

    const seconds = Math.round(
      (S.end - Date.now()) / 1000
    );

    if (seconds <= 0) {
      W(SS, 'enc_sel', {
        cid: S.cid,
        items: [],
        end: 0
      });

      toast('Hold expired – seats released');
      drawMap();
    } else {
      h.textContent = mmss(seconds);
    }
  }, 1000);
}
