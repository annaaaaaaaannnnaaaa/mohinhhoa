//  ADMIN – Concert management  +  Create concert

const ADC = {f: 'All', q: '', page: 1, sel: null, draft: null};
const AD_CPER = 5;
const clone = o => JSON.parse(JSON.stringify(o));
const num = v => +String(v).replace(/\D/g, '') || 0;

function adcFiltered() {
  const q = ADC.q.trim().toLowerCase();
  return adConcertList().filter(c => (ADC.f == 'All' || c.status == ADC.f) && (!q || (c.title+c.venue).toLowerCase().includes(q)))
}

function adcSel() {
  const l = adConcertList();
  return l.find(c => c.id == ADC.sel) || l[0] || null
}

function adcDraft() {
  const c = adcSel();
  if (!c) return null;
  if (!ADC.draft || ADC.draft.id != c.id) ADC.draft = clone(c);
  return ADC.draft
}

function adcTable() {
  const list = adcFiltered(), pages = Math.max(1, Math.ceil(list.length/AD_CPER));
  if (ADC.page > pages) ADC.page = 1;
  const rows = list.slice((ADC.page-1)*AD_CPER, ADC.page*AD_CPER), sel = adcSel()?.id;
  return `<div class="ad-t cn"><div class="th"><span>EVENT</span><span>DATE</span><span>TICKETS SOLD</span><span>STATUS</span></div>
${rows.map(c => `<div class="tr cr ${c.id==sel?'sel':''}" data-id="${c.id}" tabindex="0"><div class="evn"><i class="th2" style="background:linear-gradient(135deg,${c.g[0]},${c.g[1]})"></i><div><b>${adEsc(c.title)}</b><small>${adEsc(c.venue)}</small></div></div>
<div><b>${c.date}</b><small>${c.time}</small></div><div><b>${adNum(c.sold)} / ${adNum(c.total)}</b><div class="bar3"><i style="width:${Math.max(c.sold ? 4 : 2, Math.min(100, c.total ? c.sold/c.total*100 : 0))}%"></i></div></div><div>${adPill(c.status)}</div></div>`).join('') || '<div class="empty">No concerts match this filter.</div>'}
<div class="tf"><span class="mu">Showing ${rows.length} of ${list.length} concerts</span>${adPager(ADC.page, pages)}</div></div>`
}

function adcEdit() {
  const d = adcDraft();
  if (!d) return '<h3>Edit concert details</h3><p class="mu s">No concert selected. Create a concert to get started.</p>';
  const dateValue = d.startDate || '';
  return `<h3>Edit concert details</h3><p class="mu s">${adEsc(d.id || '')}</p>
<div class="fg one">
  <div class="f"><label for="ed-title">Concert title</label><input class="ai" id="ed-title" value="${adEsc(d.title || '')}"></div>
  <div class="f"><label for="ed-artist">Artist / performer</label><input class="ai" id="ed-artist" value="${adEsc(d.artist || '')}"></div>
  <div class="f"><label for="ed-venue">Venue</label><input class="ai" id="ed-venue" value="${adEsc(d.venue || '')}"></div>
  <div class="f"><label for="ed-vtype">Venue type (seat map)</label><select class="ai" id="ed-vtype">${['Theater','Arena','Stadium'].map(v => `<option ${d.venueType==v?'selected':''}>${v}</option>`).join('')}</select></div>
  <div class="f"><label for="ed-fee">Service fee per ticket (VND)</label><input class="ai" id="ed-fee" type="number" min="0" step="1000" value="${d.fee}"></div>
  <div class="f"><label for="ed-date">Event date</label><input class="ai" id="ed-date" type="date" value="${dateValue}"></div>
  <div class="f"><label for="ed-time">Start time</label><input class="ai" id="ed-time" type="time" value="${adEsc(d.time || '')}"></div>
  <div class="f"><label for="ed-status">Status</label><select class="ai" id="ed-status">${[['Draft','Draft'],['OnSale','On sale'],['SoldOut','Sold out'],['Cancelled','Cancelled'],['Finished','Finished']].map(([v,l])=>`<option value="${v}" ${String(d.status).toLowerCase()==l.toLowerCase() || (v==='OnSale' && d.status==='On sale')?'selected':''}>${l}</option>`).join('')}</select></div>
  <div class="f"><label for="ed-poster">Replace poster (optional)</label><input class="ai" id="ed-poster" type="file" accept="image/png,image/jpeg"></div>
</div>
<div class="btns"><button type="button" class="ab" id="dis">Reload</button><button type="button" class="ab pu" id="sav">Save concert details</button></div>
<p class="mu s">Changes are saved to the database, not only this browser.</p>
<div id="ed-map"></div>`
}

// Saved seat map, drawn with the same renderer the customer uses
async function adcMapPreview(d) {
  try {
    const res = await fetch(`/api/admin/concerts/${encodeURIComponent(d.id)}`, {headers: {Authorization: 'Bearer ' + localStorage.getItem('enc_token')}});
    const json = await res.json();
    if (!res.ok || !json.success || ADC.draft?.id !== d.id) return;
    const colors = Object.fromEntries(json.data.Classes.map(c => [c.ClassID, c]));
    const draw = () => {
      const box = $('#ed-map');
      if (box) box.innerHTML = `<p class="mu s">Seat map · ${$('#ed-vtype').value}</p>` + venueMap($('#ed-vtype').value, json.data.Zones.map(z =>
        ({id: z.ZoneID, name: z.ZoneName, sub: z.SeatCount + ' seats', color: colors[z.ClassID]?.ColorCode || '#7b51fc'})));
    };
    if ($('#ed-vtype')) $('#ed-vtype').onchange = draw;
    draw();
  } catch (error) {
    console.error('Seat map preview:', error);
  }
}
function adpConcerts() {
  return `<div class="ad-top"><div><h1>Concert management</h1><p class="sub">Create, edit and monitor concerts and seat availability.</p></div><div class="acts"><a class="ab pu" href="#/admin/concerts/new">+ New concert</a></div></div>
<div class="filters sp"><div class="pills" id="cf">${['All', 'On sale', 'Draft', 'Sold out', 'Cancelled', 'Finished'].map(x => `<button type="button" data-f="${x}" class="${x==ADC.f?'on':''}">${x}</button>`).join('')}</div><input class="ai" id="cq" placeholder="Search concerts…" value="${adEsc(ADC.q)}" style="width:290px"></div>
<div class="grid21 st"><div class="ad-card tbl" id="ct">${adcTable()}</div><div class="ad-card edit" id="ce">${adcEdit()}</div></div>`
}

function adBindConcertTable() {
  document.querySelectorAll('#ct .cr').forEach(r => {
    const go = () => {
      ADC.sel = r.dataset.id;
      ADC.draft = null;
      $('#ct').innerHTML = adcTable();
      $('#ce').innerHTML = adcEdit();
      adBindConcertTable();
      adBindConcertEdit()
    };
    r.onclick = go;
    r.onkeydown = e => {
      if (e.key == 'Enter' || e.key == ' ') {
        e.preventDefault();
        go()
      }
    }
  });
  document.querySelectorAll('#ct [data-p]').forEach(b => b.onclick = () => {
    ADC.page = +b.dataset.p;
    $('#ct').innerHTML = adcTable();
    adBindConcertTable()
  })
}

function adBindConcertEdit() {
  const d = adcDraft();
  if (!d) return;
  adcMapPreview(d);
  $('#dis').onclick = async () => {
    await adLoadConcerts();
    ADC.draft = null;
    adRefresh();
  };
  $('#sav').onclick = async () => {
    const token = localStorage.getItem('enc_token');
    const title = $('#ed-title').value.trim();
    const artist = $('#ed-artist').value.trim();
    const venue = $('#ed-venue').value.trim();
    const date = $('#ed-date').value;
    const time = $('#ed-time').value;
    const status = $('#ed-status').value;
    const feeText = $('#ed-fee').value.trim();
    const fee = Number(feeText), venueType = $('#ed-vtype').value;
    if (feeText === '' || !(fee >= 0)) return toast('Service fee must be 0 or more.');
    if (!title || !artist || !venue || !date || !time) return toast('Complete all required concert details.');
    let poster = d.poster || null;
    const file = $('#ed-poster').files[0];
    if (file) {
      if (!/^image\/(png|jpeg)$/.test(file.type) || file.size > 5*1024*1024) return toast('Poster must be JPG/PNG and 5 MB or smaller.');
      poster = await new Promise((resolve,reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
    }
    try {
      const response = await fetch(`/api/admin/concerts/${encodeURIComponent(d.id)}`, {
        method: 'PUT',
        headers: {'Content-Type':'application/json','Authorization':'Bearer '+token},
        body: JSON.stringify({
          ConcertName:title, Artist:artist, Venue:venue,
          StartTime:`${date} ${time}:00`, Status:status, Poster:poster,
          ServiceFee:fee, VenueType:venueType
        })
      });
      const result = await response.json();
      if (!response.ok || !result.success) throw new Error(result.message || 'Could not update concert.');
      toast('Concert details saved to database.');
      ADC.draft = null;
      await adLoadConcerts();
      adRefresh();
    } catch (error) {
      console.error('Update concert error:', error);
      toast(error.message || 'Could not update concert.');
    }
  };
}

function adbConcerts() {
  document.querySelectorAll('#cf button').forEach(b => b.onclick = () => {
    ADC.f = b.dataset.f;
    ADC.page = 1;
    document.querySelectorAll('#cf button').forEach(x => x.classList.toggle('on', x == b));
    $('#ct').innerHTML = adcTable();
    adBindConcertTable()
  });
  $('#cq').oninput = e => {
    ADC.q = e.target.value;
    ADC.page = 1;
    $('#ct').innerHTML = adcTable();
    adBindConcertTable()
  };
  adBindConcertTable();
  adBindConcertEdit()
}

//  Create concert  (#/admin/concerts/new)
const ADN0 = () => ({
  title:'', artist:'', date:'', start:'', venue:'', city:'',
  tpl:'', fee:'', cats:[], poster:null
});
let ADN = ADN0();

const AD_TPL = {
  arena: ['Arena', 'Ring-style arrangement', `<svg viewBox="0 0 110 62"><rect x="35" y="2" width="40" height="8" rx="3" fill="#3b2f7a"/><path d="M12 14A43 43 0 0 0 98 14" fill="none" stroke="#f5a623" stroke-width="7" stroke-linecap="round"/><path d="M24 14A31 31 0 0 0 86 14" fill="none" stroke="#2eccb0" stroke-width="7" stroke-linecap="round"/><path d="M36 14A19 19 0 0 0 74 14" fill="none" stroke="#ff5c77" stroke-width="7" stroke-linecap="round"/></svg>`],
  stadium: ['Stadium', 'Open stadium-style arrangement', `<svg viewBox="0 0 110 62"><ellipse cx="55" cy="31" rx="44" ry="26" fill="none" stroke="#f5a623" stroke-width="7"/><ellipse cx="55" cy="31" rx="32" ry="17" fill="none" stroke="#ff5c77" stroke-width="6"/><rect x="42" y="26" width="26" height="10" rx="4" fill="#7553f7"/></svg>`],
  theater: ['Theater', 'Stage and seating blocks', `<svg viewBox="0 0 110 62"><rect x="38" y="2" width="34" height="6" rx="3" fill="#3b2f7a"/><rect x="8" y="16" width="28" height="9" rx="3" fill="#7553f7"/><rect x="41" y="16" width="28" height="9" rx="3" fill="#ff5c77"/><rect x="74" y="16" width="28" height="9" rx="3" fill="#ff5c77"/><line x1="6" x2="104" y1="33" y2="33" stroke="#3a4468" stroke-dasharray="3 3"/><rect x="8" y="41" width="28" height="9" rx="3" fill="#2eccb0"/><rect x="41" y="41" width="28" height="9" rx="3" fill="#2eccb0"/><rect x="74" y="41" width="28" height="9" rx="3" fill="#f5a623"/></svg>`]
};

const ADN_PALETTE = ['#7553f7','#ff5c77','#2eccb0','#f5a623','#3b82f6','#a3e635'];
const adnTotal = () => ADN.cats.reduce((sum,c)=>sum+c.zones.reduce((zsum,z)=>zsum+(Number(z.rows)||0)*(Number(z.seatsPerRow)||0),0),0);

function adnCats() {
  if (!ADN.cats.length) return '<p class="mu s">No ticket categories yet. Add a category, then add one or more zones inside it.</p>';
  return ADN.cats.map((c,i)=>`<section class="ad-zone-editor">
    <div class="fg">
      <div class="f s3"><label>Ticket category name</label><input class="ai" data-cn="${i}" value="${adEsc(c.name)}" placeholder="e.g. VIP"></div>
      <div class="f s3"><label>Price (VND)</label><input class="ai" data-cp="${i}" inputmode="numeric" value="${adEsc(c.price)}" placeholder="Enter price"></div>
      <div class="f s3"><label>Color</label><input class="ai" data-cc="${i}" type="color" value="${c.color}"></div>
      <div class="f s3"><label>&nbsp;</label><button type="button" class="ab" data-rmclass="${i}">Remove category</button></div>
    </div>
    <div class="chd"><b>Ticket zones</b><button type="button" class="ab" data-addzone="${i}">+ Add zone</button></div>
    ${c.zones.length ? c.zones.map((z,j)=>`<div class="ad-zone-row">
      <input class="ai" data-zn="${i}:${j}" value="${adEsc(z.name)}" placeholder="Zone name">
      <input class="ai" data-zr="${i}:${j}" type="number" min="1" max="26" value="${adEsc(z.rows)}" placeholder="Rows">
      <input class="ai" data-zs="${i}:${j}" type="number" min="1" max="99" value="${adEsc(z.seatsPerRow)}" placeholder="Seats / row">
      <button type="button" class="ab" data-rmzone="${i}:${j}">×</button>
    </div>`).join('') : '<p class="mu s">No zones in this category.</p>'}
  </section>`).join('');
}

function adnPreview() {
  if (!ADN.tpl) return '<p class="mu s">Choose a venue type to preview the seat map.</p>';
  const zones = ADN.cats.flatMap((c,i)=>c.zones.map((z,j)=>({id:`${i}:${j}`, name:z.name||'Unnamed zone',
    sub:((Number(z.rows)||0)*(Number(z.seatsPerRow)||0))+' seats', color:c.color})));
  return `<div class="mu s" style="margin:8px 0">Layout: ${AD_TPL[ADN.tpl][0]}</div><div style="background:#0d1324;border-radius:12px">${venueMap(AD_TPL[ADN.tpl][0], zones)}</div>`
    + (zones.length ? '' : '<p class="mu s">Add ticket categories and zones to see them on the map.</p>');
}
function adpNew() {
  const f=(id,label,type='text',span=2,ph='')=>`<div class="f s${span}"><label for="${id}">${label}</label><input class="ai" id="${id}" type="${type}" placeholder="${ph}"></div>`;
  return `<div class="crumb"><a href="#/admin/concerts">Concerts</a> <span>/ New concert</span></div>
<div class="ad-top tight"><div><div class="ttl"><h1>Create concert</h1><span class="pill p-draft sm">Draft</span></div><p class="sub">Enter all concert information manually. No sample concert or seat counts are pre-filled.</p></div><div class="acts"><button type="button" class="ab" id="nd">Save draft</button><button type="button" class="ab pu" id="np">Publish concert</button></div></div>
<div class="grid21 st lg"><div class="col">
<div class="ad-card"><h3>Event details</h3><div class="fg">
${f('nt','Concert title','text',6,'Enter concert title')}${f('na','Artist / performer','text',3,'Enter artist')}
${f('nde','Event date','date',3)}${f('ns','Start time','time',3)}
${f('nv','Venue name','text',3,'Enter venue')}${f('nc','City','text',3,'Enter city')}
${f('nfee','Service fee per ticket (VND)','number',3,'0 if none')}
</div></div>
<div class="ad-card"><h3>Venue type</h3><p class="mu s">Decides the seat map layout that customers see. Zones fill the map from the stage outwards, in the order you add them.</p>
<div class="tpls" id="tp">${Object.entries(AD_TPL).map(([k,t])=>`<button type="button" class="tpl" data-t="${k}" aria-pressed="false">${t[2]}<b>${t[0]}</b><small>${t[1]}</small></button>`).join('')}</div></div>
<div class="ad-card"><h3>Seat map preview</h3><p class="mu s">Preview updates from the categories and zones you enter. This is a layout preview, not an interactive seat picker.</p><div id="map-preview">${adnPreview()}</div></div>
</div>
<div class="col">
<div class="ad-card"><h3>Poster</h3><label class="drop" id="drop"><input type="file" id="pf" accept="image/png,image/jpeg" hidden><span class="up">↑</span><b>Upload poster</b><small>JPG or PNG · max 5 MB</small></label></div>
<div class="ad-card"><div class="chd"><h3>Ticket categories and zones</h3><button type="button" class="ab" id="ac">+ Add category</button></div><p class="mu s" id="tot">0 seats in total</p><div id="nct">${adnCats()}</div></div>

</div></div>`;
}

function adnRead() {
  const v=id=>$('#'+id).value.trim();
  Object.assign(ADN,{title:v('nt'),artist:v('na'),date:v('nde'),start:v('ns'),venue:v('nv'),city:v('nc'),fee:v('nfee')});
}

function adnBindCats() {
  document.querySelectorAll('[data-cn]').forEach(i=>i.oninput=()=>{ADN.cats[+i.dataset.cn].name=i.value;adnUpdatePreview()});
  document.querySelectorAll('[data-cp]').forEach(i=>i.oninput=()=>ADN.cats[+i.dataset.cp].price=i.value);
  document.querySelectorAll('[data-cc]').forEach(i=>i.oninput=()=>{ADN.cats[+i.dataset.cc].color=i.value;adnUpdatePreview()});
  document.querySelectorAll('[data-zn]').forEach(i=>i.oninput=()=>{const [a,b]=i.dataset.zn.split(':').map(Number);ADN.cats[a].zones[b].name=i.value;adnUpdatePreview()});
  document.querySelectorAll('[data-zr]').forEach(i=>i.oninput=()=>{const [a,b]=i.dataset.zr.split(':').map(Number);ADN.cats[a].zones[b].rows=i.value;adnUpdatePreview();$('#tot').textContent=adNum(adnTotal())+' seats in total'});
  document.querySelectorAll('[data-zs]').forEach(i=>i.oninput=()=>{const [a,b]=i.dataset.zs.split(':').map(Number);ADN.cats[a].zones[b].seatsPerRow=i.value;adnUpdatePreview();$('#tot').textContent=adNum(adnTotal())+' seats in total'});
  document.querySelectorAll('[data-rmclass]').forEach(b=>b.onclick=()=>{ADN.cats.splice(+b.dataset.rmclass,1);adnRenderCats()});
  document.querySelectorAll('[data-addzone]').forEach(b=>b.onclick=()=>{ADN.cats[+b.dataset.addzone].zones.push({name:'',rows:'',seatsPerRow:''});adnRenderCats()});
  document.querySelectorAll('[data-rmzone]').forEach(b=>b.onclick=()=>{const [a,c]=b.dataset.rmzone.split(':').map(Number);ADN.cats[a].zones.splice(c,1);adnRenderCats()});
}
function adnUpdatePreview(){const el=$('#map-preview');if(el)el.innerHTML=adnPreview()}
function adnRenderCats(){$('#nct').innerHTML=adnCats();$('#tot').textContent=adNum(adnTotal())+' seats in total';adnBindCats();adnUpdatePreview()}

async function adnSubmit(draft) {
  adnRead();
  if(!ADN.title||!ADN.artist||!ADN.venue||!ADN.city||!ADN.date||!ADN.start) return toast('Complete all event details.');
  if(!ADN.tpl) return toast('Choose a venue type.');
  if(ADN.fee===''||!(Number(ADN.fee)>=0)) return toast('Enter the service fee (0 or more).');
  if(!ADN.cats.length) return toast('Add at least one ticket category.');
  for(const c of ADN.cats){
    if(!c.name.trim()||!Number(c.price)||Number(c.price)<=0) return toast('Each category needs a name and positive price.');
    if(!c.zones.length) return toast(`Add at least one zone to ${c.name}.`);
    for(const z of c.zones){
      const rows=Number(z.rows), seats=Number(z.seatsPerRow);
      if(!z.name.trim()||!Number.isInteger(rows)||rows<1||rows>26||!Number.isInteger(seats)||seats<1||seats>99)
        return toast('Each zone needs a name, 1–26 rows and 1–99 seats per row.');
    }
  }
  const token=localStorage.getItem('enc_token');
  if(!token) return toast('Please log in again.');
  const payload={
    ConcertName:ADN.title, Artist:ADN.artist,
    Venue:ADN.venue+' · '+ADN.city,
    StartTime:`${ADN.date} ${ADN.start}:00`,
    Status:draft?'Draft':'OnSale', Poster:ADN.poster||null,
    ServiceFee:Number(ADN.fee), VenueType:AD_TPL[ADN.tpl][0],
    Classes:ADN.cats.map(c=>({
      ClassName:c.name.trim(), ColorCode:c.color, Price:Number(c.price),
      Zones:c.zones.map(z=>({ZoneName:z.name.trim(),Rows:Number(z.rows),SeatsPerRow:Number(z.seatsPerRow)}))
    }))
  };
  try{
    const response=await fetch('/api/admin/concerts',{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+token},body:JSON.stringify(payload)});
    const result=await response.json();
    if(!response.ok||!result.success) throw new Error(result.message||'Could not create concert.');
    ADN=ADN0(); await adLoadConcerts(); ADC.sel=result.data?.ConcertID||null; ADC.draft=null;
    toast(draft?'Draft saved':'Concert published'); location.hash='#/admin/concerts';
  }catch(error){console.error('Create concert error:',error);toast(error.message||'Could not create concert.')}
}

function adbNew() {
  document.querySelectorAll('#tp .tpl').forEach(b=>b.onclick=()=>{
    ADN.tpl=b.dataset.t;
    document.querySelectorAll('#tp .tpl').forEach(x=>{x.classList.toggle('on',x===b);x.setAttribute('aria-pressed',x===b)});
    adnUpdatePreview();
  });
  $('#ac').onclick=()=>{ADN.cats.push({name:'',price:'',color:ADN_PALETTE[ADN.cats.length%ADN_PALETTE.length],zones:[]});adnRenderCats()};
  $('#pf').onchange=e=>{
    const file=e.target.files[0]; if(!file)return;
    if(!/^image\/(png|jpeg)$/.test(file.type)||file.size>5*1024*1024)return toast('Poster must be JPG/PNG and 5 MB or smaller.');
    const reader=new FileReader();
    reader.onload=()=>{ADN.poster=reader.result;$('#drop').style.backgroundImage=`url("${reader.result}")`;$('#drop').querySelector('b').textContent='Poster selected';};
    reader.readAsDataURL(file);
  };
  $('#nd').onclick=()=>adnSubmit(true);
  $('#np').onclick=()=>adnSubmit(false);
  adnBindCats();
}
