function home() {
  const q = (SS.getItem('enc_q') || '').toLowerCase();
const list = API_CONCERTS.filter(c =>
  (c.title + c.artist + c.city).toLowerCase().includes(q)
);
  return hdr('d')+`<div class="wrap"><div class="kick">FIND YOUR NEXT</div><h1>UNFORGETTABLE NIGHT.</h1><p class="sub">Explore upcoming concerts, choose your seat and secure your ticket.</p>
<div class="search"><input id="q" placeholder="âŒ• Search concerts, artists, or cities..." value="${SS.getItem('enc_q')||''}"><button class="btn" id="sq">Search events</button></div>
<h2>Upcoming concerts</h2><div class="grid">${list.map(c=>`<div class="card"><div class="poster"><img src="${c.poster}" alt="${c.title}"><small>LIVE MUSIC â€¢ ${c.date.slice(0, 4)}</small><b>${c.tag}</b></div>
<h3>${c.card}</h3><p>${c.city} Â· ${fmtDate(c.date)}</p><div class="row"><span class="price">From ${c.from} VND</span>${c.status === 'SoldOut' ? '<span class="chip">Sold out</span>' : `<a class="btn" href="#/verify/${c.id}">View seats</a>`}</div></div>`).join('')||'<div class="empty">No concerts found.</div>'}</div></div>`
}

