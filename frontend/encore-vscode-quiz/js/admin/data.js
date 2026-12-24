//  DỮ LIỆU DEMO CHO TRANG ADMIN  (số liệu lấy đúng theo PDF thiết kế)
//  Muốn đổi số liệu hiển thị → sửa.

const AD_COL = {pu: '#7553f7', pk: '#ff5c77', tl: '#2eccb0', or: '#f5a623'};

// ---- Doanh thu theo thời gian (triệu VND) ----
const AD_REV = {
  '7D':  {labels: ['Oct 13', 'Oct 14', 'Oct 15', 'Oct 16', 'Oct 17', 'Oct 18', 'Oct 19'], v: [150, 192, 174, 262, 244, 322, 294], sub: 'Last 7 days · Simulated payments'},
  '30D': {labels: ['Sep 20', 'Sep 23', 'Sep 26', 'Sep 29', 'Oct 02', 'Oct 05', 'Oct 08', 'Oct 11', 'Oct 14', 'Oct 17', 'Oct 19'], v: [90, 130, 110, 160, 140, 190, 170, 230, 210, 290, 294], sub: 'Last 30 days · Simulated payments'},
  'All': {labels: ['Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct'], v: [40, 85, 120, 150, 210, 180, 260, 294], sub: 'All time · Simulated payments'},
};

const AD_SETTINGS0 = {org: 'Encore Entertainment', email: 'support@encore.vn', tz: '(GMT+7) Hanoi, Bangkok', cur: 'VND (₫)',
  pay: {visa: true, momo: true, zalo: true, vnpay: true}, notif: {order: true, daily: false}};

// =====================================================================
//  NỐI API: lấy danh sách concert từ MySQL (Flask) thay cho dữ liệu demo
//  Dán vào CUỐI file này. Nếu API lỗi thì vẫn dùng AD_CONCERTS ở trên.
// =====================================================================

// Status trong database -> status hiển thị ở frontend
const AD_API_STATUS = {OnSale: 'On sale', Draft: 'Draft', Finished: 'Finished', SoldOut: 'Sold out', Cancelled: 'Cancelled'};

const AD_MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

// "2026-11-22 19:00:00" -> {date: '22 Nov 2026', time: '19:00'}
function adSplitDateTime(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(String(s || ''));
  if (!m) return {date: String(s || ''), time: ''};
  return {date: `${m[3]} ${AD_MON[+m[2] - 1]} ${m[1]}`, time: `${m[4]}:${m[5]}`};
}

// 1 dòng từ API -> 1 object concert đúng cấu trúc frontend
function adFromApi(c) {
  const dt = adSplitDateTime(c.StartTime);
  return {
    id: c.ConcertID,
    title: c.ConcertName,
    artist: c.Artist || '',
    venue: c.Venue,
    venueType: c.VenueType || 'Theater',
    fee: Number(c.ServiceFee || 0),
    startDate: String(c.StartTime).slice(0, 10),
    date: dt.date,
    time: dt.time,
    status: AD_API_STATUS[c.Status] || c.Status,
    poster: c.Poster || '',
    sold: Number(c.TicketsSold || 0),
    total: Number(c.TotalSeats || 0),
    g: ['#8b5cf6', '#c026d3'],
    cats: [],
    seatSel: true,
  };
}

// Gọi API, lưu vào cache (localStorage) để adConcertList() đọc được
async function adLoadConcerts() {
  const token = localStorage.getItem('enc_token');
  if (!token || user()?.role !== 'Administrator') return;
  try {
    const res = await fetch('/api/admin/concerts', {
      headers: {Authorization: 'Bearer ' + token}
    });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const json = await res.json();
    if (!json.success || !Array.isArray(json.data)) throw new Error('Dữ liệu API không hợp lệ');
    adSave({concerts: json.data.map(adFromApi)});
    if (location.hash.startsWith('#/admin')) window.dispatchEvent(new HashChangeEvent('hashchange'));
  } catch (e) {
    console.error('Could not load concerts from API.', e);
    adSave({concerts: []});
    toast('Could not load concerts from the database. Check the API connection.');
  }
}

adLoadConcerts();