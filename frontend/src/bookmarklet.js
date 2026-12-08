// "Add to Cask & Cup" collector. Runs on a roaster's product page in the
// user's own browser (as a bookmarklet, or an iOS Shortcut's "Run JavaScript
// on Web Page" step), so sites that block server-side lookups still work.
// It gathers the page's structured product data and opens Cask & Cup with it
// in the URL fragment (#import=…); the server does the actual extraction, the
// same way it does for links it fetches itself (see api/scrape.py).
//
// The collector body must be self-contained: it's stringified into a
// javascript: URL, so it can't reference anything outside itself.

function collector(appUrl, done) {
  const MAX_TEXT = 15000;
  const page = { meta: {}, ld: [], title: document.title };

  document.querySelectorAll("meta[property], meta[name], meta[itemprop]").forEach((el) => {
    const key = (el.getAttribute("property") || el.getAttribute("name") || el.getAttribute("itemprop") || "").toLowerCase();
    const content = el.getAttribute("content");
    if (key && content && !(key in page.meta) && /^(og:|product:|twitter:|description)/.test(key)) {
      page.meta[key] = content.slice(0, 3000);
    }
  });

  document.querySelectorAll('script[type="application/ld+json"]').forEach((el) => {
    try {
      const data = JSON.parse(el.textContent);
      const items = Array.isArray(data) ? data : data["@graph"] || [data];
      items.forEach((item) => {
        const type = [].concat(item && item["@type"]);
        if (type.includes("Product") || type.includes("ProductGroup")) page.ld.push(item);
      });
    } catch (e) {
      /* ignore malformed JSON-LD */
    }
  });

  const next = document.getElementById("__NEXT_DATA__");
  if (next) {
    try {
      const pdp = JSON.parse(next.textContent).props.pageProps.pdpData;
      if (pdp) page.beanz = { productAttributes: pdp.productAttributes || {}, mainSkuData: pdp.mainSkuData || {} };
    } catch (e) {
      /* not a Beanz page */
    }
  }

  const main = document.querySelector("main") || document.body;
  page.text = (main.innerText || "").slice(0, MAX_TEXT);

  const finish = () => {
    const json = JSON.stringify({ url: location.href.split("#")[0], page });
    const bytes = new TextEncoder().encode(json);
    let binary = "";
    for (let i = 0; i < bytes.length; i += 0x8000) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    }
    const payload = btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    done(appUrl + "?view=inventory#import=" + payload);
  };

  // Shopify stores serve clean product JSON next to the page, same-origin.
  const handle = location.pathname.match(/\/products\/([^/?#]+)/);
  if (handle && window.Shopify) {
    fetch("/products/" + handle[1] + ".js", { headers: { Accept: "application/json" } })
      .then((r) => (r.ok ? r.json() : null))
      .then((product) => {
        if (product) {
          delete product.media;
          page.shopify = product;
        }
      })
      .catch(() => {})
      .then(finish);
  } else {
    finish();
  }
}

// javascript: URL for a bookmark (Orion, desktop browsers, Safari).
export function bookmarkletCode(appUrl) {
  return (
    "javascript:(" +
    collector.toString() +
    ")(" +
    JSON.stringify(appUrl) +
    ",function(u){location.href=u});void 0"
  );
}

// Body for an iOS Shortcut "Run JavaScript on Web Page" action; it returns
// the import URL for a following "Open URLs" action.
export function shortcutScript(appUrl) {
  return "(" + collector.toString() + ")(" + JSON.stringify(appUrl) + ", completion);";
}

// Decodes the #import=… fragment the collector produces.
export function decodeImportFragment(hash) {
  const match = /^#import=([A-Za-z0-9_-]+)$/.exec(hash || "");
  if (!match) return null;
  try {
    const b64 = match[1].replace(/-/g, "+").replace(/_/g, "/");
    const binary = atob(b64 + "===".slice((b64.length + 3) % 4));
    const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
    const data = JSON.parse(new TextDecoder().decode(bytes));
    if (!data || typeof data.url !== "string" || typeof data.page !== "object") return null;
    return { url: data.url, page: data.page };
  } catch (e) {
    return null;
  }
}
