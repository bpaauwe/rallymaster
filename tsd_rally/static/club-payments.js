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
    var onboarding = connect.create('account-onboarding');
    onboarding.setOnExit(function () { location.href = box.dataset.back; });   // the page checks with Stripe again
    onboarding.setOnLoaderStart(function () { var l = document.getElementById('pay-loading'); if (l) l.remove(); });
    onboarding.setOnLoadError(function (e) { fail('Stripe couldn\'t load: ' + ((e.error && e.error.message) || 'try again')); });
    box.appendChild(onboarding);
  };
})();
