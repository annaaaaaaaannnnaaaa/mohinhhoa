function qr(code) {
  let h = 0;
  for (const ch of code) h = (h*31+ch.charCodeAt(0))>>>0;
  const N = 25;
  let s = `<svg viewBox="0 0 ${N} ${N}" shape-rendering="crispEdges">`;
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    let on;
    const f = (x < 8 && y < 8) || (x > 16 && y < 8) || (x < 8 && y > 16);
    if (f) {
      const ex = x > 16 ? x-17 : x, ey = y > 16 ? y-17 : y;
      on = ex < 7 && ey < 7 && (ex == 0 || ex == 6 || ey == 0 || ey == 6 || (ex > 1 && ex < 5 && ey > 1 && ey < 5))
    } else {
      h = (h*1664525+1013904223)>>>0;
      on = (h>>>28)&1
    }
    if (on) s += `<rect x="${x}" y="${y}" width="1" height="1" fill="#141a2b"/>`
  } return s+'</svg>'
}
let customerTicketData = null;

function tickets() {
  const all = customerTicketData || [];

  if (customerTicketData === null) {
    return hdr('t') + `
      <div class="wrap">
        <h1 style="font-size:34px">My tickets</h1>
        <p class="sub">Loading your tickets...</p>
      </div>`;
  }

  if (!all.length) {
    return hdr('t') + `
      <div class="wrap">
        <h1 style="font-size:34px">My tickets</h1>
        <p class="sub">You have no tickets yet.</p>
        <a class="btn" href="#/">Discover concerts</a>
      </div>`;
  }

  const i = ((+SS.getItem('enc_ti') || 0) % all.length);
  const k = all[i];
  const c = cc(k.cid) || k.concert;

  if (!c) {
    return hdr('t') + `
      <div class="wrap">
        <h1 style="font-size:34px">My tickets</h1>
        <p class="sub">Concert information could not be loaded.</p>
      </div>`;
  }

  return hdr('t')+`<div class="wrap"><h1 style="font-size:34px">My tickets</h1><p class="sub">Your concert passes are ready. Present the QR code at entry.</p><div class="panel tk" style="padding:30px">
 <div class="pic" style="background-image:${c.poster ? `linear-gradient(#0003,#000a),url(${c.poster})` : 'linear-gradient(135deg,#21143d,#493078)'}"><small>ENCORE PRESENTS</small><div><h2>${c.tag=='SKETCH A ROSE'?'Sketch a Rose':c.tag}</h2><p>${fmtDate(c.date)} &middot; ${c.time}</p><p style="font-weight:400;color:#cbd5e1">${c.venue}, ${c.city}</p></div><p>${k.cls} · SEAT ${k.row}${k.n}</p></div>
 <div style="position:relative"><small class="sub" style="font-weight:700">E-TICKET / ORDER #${k.order}</small><span class="vd">VALID</span><div style="display:flex;gap:46px;margin-top:20px;align-items:center;flex-wrap:wrap"><div class="qr">${qr(k.code+k.tid)}</div>
 <div><small class="sub">Ticket holder</small><h3>${k.name}</h3><br><small class="sub">Ticket ID</small><h3>${k.tid}</h3><br><small class="sub">Check-in status</small><h3 style="color:var(--g)">${k.checked?'Checked in':'Not checked in'}</h3></div></div>
 <p style="color:var(--or);font-size:13px;margin-top:20px">QR illustration — live app must generate a unique valid token. (${k.code})</p></div></div>${all.length>1?`<button class="nx" id="nx">➜</button>`:''}</div>`;
}

async function loadCustomerTickets() {
  const token = localStorage.getItem('enc_token');

  try {
    const res = await fetch('/api/customer/tickets', {
      headers: {
        Authorization: 'Bearer ' + token
      }
    });

    const json = await res.json();

    if (!res.ok || !json.success) {
      throw new Error(json.message || 'Unable to load tickets');
    }

    const concertMap = {
  CON01: 'arirang',
  CON02: 'skynote',
  CON03: 'sketch'
};

customerTicketData = json.data.map(t => ({
  cid: concertMap[t.ConcertID] || t.ConcertID,
  cls: t.ClassName || t.ZoneName,
  row: t.RowNumber,
  n: Number(t.SeatNumber),
  code: t.UniqueCode,
  tid: t.TicketID,
  order: t.BillID,
  name: user().name,
  checked: t.CheckinStatus === 'CheckedIn',
  concert: (() => {
    const dt = t.StartTime ? new Date(String(t.StartTime).replace(' ', 'T')) : null;
    return {
      id: concertMap[t.ConcertID] || t.ConcertID,
      title: t.ConcertName || 'Concert',
      card: t.ConcertName || 'Concert',
      tag: t.ConcertName || 'ENCORE',
      artist: t.Artist || '',
      venue: t.Venue || '',
      city: t.Venue || '',
      date: dt && !Number.isNaN(dt.getTime()) ? `${dt.getFullYear()}-${String(dt.getMonth()+1).padStart(2,'0')}-${String(dt.getDate()).padStart(2,'0')}` : '',
      time: dt && !Number.isNaN(dt.getTime()) ? `${String(dt.getHours()).padStart(2,'0')}:${String(dt.getMinutes()).padStart(2,'0')}` : '',
      poster: t.Poster || ''
    };
  })()
}));

    $('#app').innerHTML = tickets();

    const n = $('#nx');
    if (n) {
      n.onclick = () => {
        SS.setItem(
          'enc_ti',
          (+SS.getItem('enc_ti') || 0) + 1
        );
        $('#app').innerHTML = tickets();

        const next = $('#nx');
        if (next) next.onclick = n.onclick;
      };
    }

  } catch (err) {
    console.error('Load tickets error:', err);
    $('#app').innerHTML = hdr('t') + `
      <div class="wrap">
        <h1 style="font-size:34px">My tickets</h1>
        <p class="sub">Unable to load your tickets. Please try again.</p>
      </div>`;
  }
}

// Trang Help
function help() {
  return hdr('h')+`<div class="wrap"><h1 style="font-size:34px">Help</h1><p class="sub">Demo accounts: nguoimua@gmail.com / admin@concert.vn · password <b>${PASSWORD}</b>. Payments are simulated; no real money is charged.</p><p class="sub"><a class="lnk" href="#" onclick="if(confirm('Delete all demo orders and settings?'))resetDemo();return false">Reset demo data</a></p></div>`
}
