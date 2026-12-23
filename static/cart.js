const $ = id => document.getElementById(id);
let cart = {};
try { cart = JSON.parse(localStorage.getItem('cart')) || {}; } catch (e) {}

// Keep only items still on the menu, using the latest prices
const menu = {};
document.querySelectorAll('.add').forEach(b => {
  menu[b.dataset.id] = {name: b.dataset.name, price: Number(b.dataset.price)};
  b.onclick = () => change(b.dataset.id, 1);
});
Object.keys(cart).forEach(id => { if (!menu[id]) delete cart[id]; });

function change(id, step) {
  cart[id] = Math.min(20, (cart[id] || 0) + step);
  if (cart[id] <= 0) delete cart[id];
  show();
}

function button(text, id, step) {
  const b = document.createElement('button');
  b.className = 'btn btn-sm btn-outline-secondary mx-1';
  b.textContent = text;
  b.onclick = () => change(id, step);
  return b;
}

function show() {
  let total = 0, count = 0;
  $('lines').replaceChildren();
  for (const [id, qty] of Object.entries(cart)) {
    total += menu[id].price * qty;
    count += qty;
    const row = document.createElement('div');
    row.className = 'd-flex align-items-center mb-2';
    const label = document.createElement('span');
    label.className = 'flex-grow-1';
    label.textContent = menu[id].name;
    row.append(label, button('−', id, -1), qty, button('+', id, 1));
    $('lines').append(row);
  }
  if (!count) $('lines').textContent = 'Your cart is empty. Add something tasty.';
  $('total').textContent = total.toFixed(2);
  $('count').textContent = count;
  localStorage.setItem('cart', JSON.stringify(cart));
}

document.querySelectorAll('.cat').forEach(b => b.onclick = () => {
  document.querySelectorAll('.food').forEach(f =>
    f.classList.toggle('d-none', b.dataset.cat !== '' && f.dataset.cat !== b.dataset.cat));
});

$('place').onclick = async () => {
  $('place').disabled = true;
  $('error').textContent = '';
  try {
    const res = await fetch('/order', {
      method: 'POST',
      headers: {'Content-Type': 'application/json',
                'X-CSRF-Token': document.querySelector('meta[name=csrf]').content},
      body: JSON.stringify({name: $('name').value, table: $('table').value,
        cart: Object.entries(cart).map(([id, qty]) => ({id, qty}))})
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);
    cart = {};
    show();
    alert('Order placed! Your order number is ' + data.order_no);
    location.href = data.url;
  } catch (e) {
    $('error').textContent = e.message || 'Could not place the order. Refresh and try again.';
    $('place').disabled = false;
  }
};
show();
