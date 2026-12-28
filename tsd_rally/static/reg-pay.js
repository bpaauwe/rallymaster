// Paying for a registration (reg_pay.html): Stripe's Payment Element for a PaymentIntent our server made.
// Only the publishable key and the PaymentIntent's client secret are on the page.
(function () {
  var form = document.getElementById('pay-form');
  if (!form || !window.Stripe) return;
  var button = document.getElementById('pay-button');
  var err = document.getElementById('pay-error');
  function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  function show(msg) { err.textContent = msg; err.hidden = !msg; }

  var stripe = window.Stripe(form.dataset.key);
  var elements = stripe.elements({
    clientSecret: form.dataset.secret,
    appearance: {
      theme: 'stripe',
      variables: {
        colorPrimary: css('--accent'), colorText: css('--ink'), colorDanger: css('--danger'),
        colorBackground: css('--card'), borderRadius: css('--radius'),
        fontFamily: getComputedStyle(document.body).fontFamily
      }
    }
  });
  var element = elements.create('payment', {layout: 'tabs'});
  element.on('ready', function () { button.disabled = false; });
  element.mount('#pay-element');

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    show('');
    button.disabled = true;
    var label = button.textContent;
    button.textContent = 'Paying…';
    function again(msg) { show(msg); button.disabled = false; button.textContent = label; }
    // Is the car still held for us? (The server keeps it a few more minutes while the bank checks.)
    fetch(form.dataset.check, {method: 'POST', headers: {'X-CSRF-Token': form.dataset.csrf}, credentials: 'same-origin'})
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (!j.ok) { again(j.error || 'This can\'t be paid now.'); return; }
        return stripe.confirmPayment({elements: elements, confirmParams: {return_url: form.dataset.return}})
          .then(function (res) {
            // Only reached on an error: on success Stripe goes to the return page.
            if (res.error) again(res.error.type === 'card_error' || res.error.type === 'validation_error'
              ? res.error.message : 'Something went wrong with the payment. Try again.');
          });
      })
      .catch(function () { again('No connection. Check your signal and try again.'); });
  });
})();
