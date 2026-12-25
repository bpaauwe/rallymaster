// The club's Stripe onboarding (club_payments.html): Stripe's embedded components, styled with the site's
// colours. The account session comes from our server; the browser never names the account.
(function () {
  var box = document.getElementById('pay-onboarding');
  if (!box) return;
  var err = document.getElementById('pay-error');
  function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  function fail(msg) { err.textContent = msg; err.hidden = false; }

  function fetchClientSecret() {
    return fetch(box.dataset.session, {method: 'POST', headers: {'X-CSRF-Token': box.dataset.csrf}, credentials: 'same-origin'})
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || 'Stripe didn\'t answer.'); return j.client_secret; }); })
      .catch(function (e) { fail(e.message); return undefined; });
  }

  window.StripeConnect = window.StripeConnect || {};
  window.StripeConnect.onLoad = function () {
    var connect = window.StripeConnect.init({
      publishableKey: box.dataset.key,
      fetchClientSecret: fetchClientSecret,
      locale: 'en-US',
      appearance: {
        overlays: 'dialog',
        variables: {
          colorPrimary: css('--accent'), colorText: css('--ink'), colorSecondaryText: css('--muted'),
          colorBorder: css('--line2'), colorDanger: css('--danger'), colorBackground: css('--card'),
          buttonPrimaryColorBackground: css('--cta'), buttonPrimaryColorText: css('--on-fill'),
          borderRadius: css('--radius'), fontFamily: getComputedStyle(document.body).fontFamily
        }
      }
    });
    if (box.dataset.ready === '1') {       // Stripe's banner only has things to say once the club is set up
      document.getElementById('pay-banner').appendChild(connect.create('notification-banner'));
    }
    // A club that's set up gets Stripe's account management (its details, each with Edit); one that isn't
    // gets the onboarding form.
    var onboarding = connect.create(box.dataset.component || 'account-onboarding');
    if (box.dataset.component !== 'account-management') {
      // When the form closes, wait for Stripe's answer before reloading: reloading at once, while Stripe is
      // still checking, would only show the form's "Review and confirm" again.
      onboarding.setOnExit(function () { box.hidden = true; waitForStripe(15); });
    }
    onboarding.setOnLoaderStart(function () { var l = document.getElementById('pay-loading'); if (l) l.remove(); });
    onboarding.setOnLoadError(function (e) { fail('Stripe couldn\'t load: ' + ((e.error && e.error.message) || 'try again')); });
    box.appendChild(onboarding);
  };

  // Ask our server (which asks Stripe) where the club stands, every few seconds, `tries` times; reload when
  // it's ready or Stripe wants something from the club, or when we've waited long enough.
  function waitForStripe(tries) {
    var wait = document.getElementById('pay-wait');
    wait.hidden = false;
    fetch(box.dataset.status, {credentials: 'same-origin'})
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (j.ready || (j.from_club && j.from_club.length) || tries <= 1) { location.href = box.dataset.back; return; }
        setTimeout(function () { waitForStripe(tries - 1); }, 3000);
      })
      .catch(function () { location.href = box.dataset.back; });
  }

  // Set up, or while Stripe checks: the form stays folded away (Change the club's details opens it). While
  // Stripe checks, the page looks again every 20 seconds for two minutes.
  var change = document.getElementById('pay-change');
  if (change) change.addEventListener('click', function () { box.hidden = false; change.parentNode.remove(); });
  if (box.dataset.checking === '1') {
    var looks = 6;
    (function look() {
      if (looks-- <= 0 || !box.hidden) return;
      fetch(box.dataset.status, {credentials: 'same-origin'}).then(function (r) { return r.json(); }).then(function (j) {
        if (j.ready || (j.from_club && j.from_club.length)) location.href = box.dataset.back;
        else setTimeout(look, 20000);
      }).catch(function () {});
    })();
  }
})();
