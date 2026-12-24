const user = () => J(LS, 'enc_user', null);


const orders = () => J(LS, 'enc_orders', []);


let API_CONCERTS = [];

const cc = id => API_CONCERTS.find(c => c.id === id);

let sel = () => J(SS, 'enc_sel', {cid: null, items: [], end: 0});

let tmr = null;

let sv = {zone: null, zoom: 1};
