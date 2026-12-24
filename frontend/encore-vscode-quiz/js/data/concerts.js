// All concert data comes from the database through the API.
const POSTER_FALLBACK = {CON01: 'assets/arirang.jpg', CON02: 'assets/skynote.jpg', CON03: 'assets/sketch.jpg'};

function toConcert(item) {
  const start = String(item.StartTime || '').replace('T', ' ');
  const name = item.ConcertName || 'Concert';
  const artist = item.Artist || '';
  const card = !artist || name.toLowerCase().includes(artist.toLowerCase()) ? name : `${name} - ${artist}`;
  return {
    id: item.ConcertID, code: item.ConcertID,
    title: esc(name), card: esc(card), artist: esc(artist), tag: esc(name),
    venue: esc(item.Venue), city: esc(item.Venue), addr: esc(item.Venue),
    venueType: item.VenueType || 'Theater',
    status: item.Status,
    date: start.slice(0, 10),        // YYYY-MM-DD, no timezone conversion
    time: start.slice(11, 16),
    poster: item.Poster || POSTER_FALLBACK[item.ConcertID] || '',
    fee: Number(item.ServiceFee || 0),
    from: item.MinPrice ? item.MinPrice.toLocaleString('de-DE') : 'Contact',
    classes: {}, zones: []
  };
}

async function apiGet(url) {
  const response = await fetch(url);
  const result = await response.json().catch(() => ({}));
  if (!response.ok || !result.success) throw new Error(result.message || 'Request failed.');
  return result.data;
}

async function loadPublicConcerts() {
  try {
    API_CONCERTS = (await apiGet('/api/concerts')).map(toConcert);
  } catch (error) {
    console.error('Load public concerts:', error);
    API_CONCERTS = [];
  }
}

async function loadPublicConcertDetail(id) {
  const concert = cc(id);
  if (!concert) return concert;
  const data = await apiGet(`/api/concerts/${encodeURIComponent(id)}`);
  const fresh = toConcert(data);
  delete fresh.from;
  Object.assign(concert, fresh);
  concert.classes = Object.fromEntries((data.Classes || []).map(c =>
    [c.ClassID, {p: Number(c.Price), c: c.ColorCode || '#7b51fc', name: esc(c.ClassName)}]));
  concert.zones = (data.Zones || []).map(z => ({k: z.ZoneID, cls: z.ClassID, label: z.ZoneName}));
  return concert;
}
