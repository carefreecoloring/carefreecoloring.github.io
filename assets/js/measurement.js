/* M5 preparation. Activation requires owner approval and verified GA account settings.
 * Existing GA collection is unchanged. "unknown" never means automatic clicks are off.
 */
(function () {
  'use strict';
  if (window.CarefreeMeasurement) return;
  const deployment = Object.freeze({enabled: false, automaticOutbound: 'unknown'});
  let installed = null;
  function initialize(config = deployment) {
    if (installed) return installed;
    // Enhanced-measurement outbound clicks are an account setting, not a gtag flag.
    // Fail closed until they are independently verified disabled before activation.
    if (config.enabled !== true || config.automaticOutbound !== 'disabled') return false;
    const handler = function (event) {
      if (event.defaultPrevented || event.button !== 0) return;
      const link = event.target instanceof Element ? event.target.closest('a[data-book-id][data-placement][data-retailer-asin]') : null;
      if (!link) return;
      const url = new URL(link.href, document.baseURI);
      if (url.protocol !== 'https:' || url.hostname !== 'www.amazon.com' || url.pathname !== '/dp/' + link.dataset.retailerAsin || url.search || url.hash) return;
      if (typeof window.gtag !== 'function') return;
      window.gtag('event', 'amazon_click', {book_id: link.dataset.bookId, placement: link.dataset.placement});
    };
    document.addEventListener('click', handler);
    installed = handler;
    return handler;
  }
  window.CarefreeMeasurement = Object.freeze({deployment, initialize});
  initialize();
})();
