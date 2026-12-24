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

  return hdr('t')+`<div class="wrap"><h1 style="font-size:34px">My tickets</h1><p class="sub">Your concert passes are ready. Give your ticket code to the staff at the entrance.</p><div class="panel tk" style="padding:30px">
 <div class="pic" style="background-image:${c.poster ? `linear-gradient(#0003,#000a),url(${c.poster})` : 'linear-gradient(135deg,#21143d,#493078)'}"><small>ENCORE PRESENTS</small><div><h2>${c.tag}</h2><p>${fmtDate(c.date)} &middot; ${c.time}</p><p style="font-weight:400;color:#cbd5e1">${c.venue}</p></div><p>${k.cls} · SEAT ${k.row}${k.n}</p></div>
 <div style="position:relative"><small class="sub" style="font-weight:700">E-TICKET / ORDER #${k.order}</small><span class="vd">VALID</span><div style="display:flex;gap:46px;margin-top:20px;align-items:center;flex-wrap:wrap"><div><small class="sub">Ticket code</small><h2 style="font-size:32px;letter-spacing:3px">${k.code}</h2></div>
 <div><small class="sub">Ticket holder</small><h3>${k.name}</h3><br><small class="sub">Ticket ID</small><h3>${k.tid}</h3><br><small class="sub">Check-in status</small><h3 style="color:var(--g)">${k.checked?'Checked in':'Not checked in'}</h3></div></div></div></div>${all.length>1?`<button class="nx" id="nx">➜</button>`:''}</div>`;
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

    
customerTicketData = json.data.map(t => ({
  cid: t.ConcertID,
  cls: esc(t.ClassName || t.ZoneName),
  row: t.RowNumber,
  n: Number(t.SeatNumber),
  code: t.UniqueCode,
  tid: t.TicketID,
  order: t.BillID,
  name: user().name,
  checked: t.CheckinStatus === 'CheckedIn',
  concert: toConcert(t)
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
  return hdr('h')+`<div class="wrap"><h1 style="font-size:34px">Help</h1><p class="sub">Tickets are checked by their ticket code. Payments are simulated; no real money is charged.</p></div>`
}
