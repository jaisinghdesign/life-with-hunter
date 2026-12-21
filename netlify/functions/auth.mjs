// Sign-in window for the /admin writing desk. Uses GitHub's device flow, so no client secret is needed.
export default async (req) => {
  const origin = new URL(req.url).origin;
  return new Response(`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sign in · Life with Hunter</title>
<style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#F4EEE3;color:#17130F;font:16px/1.5 system-ui,sans-serif}
.card{width:min(380px,90vw);background:#FFFDF8;border:2px solid #17130F;border-radius:24px;box-shadow:6px 6px 0 #17130F;padding:28px;text-align:center}
h1{font:italic 400 30px/1.1 Georgia,serif;margin:0 0 6px}
.code{font:700 34px/1 ui-monospace,Menlo,monospace;letter-spacing:.12em;background:#D8F25C;border:2px solid #17130F;border-radius:14px;padding:14px 10px;margin:18px 0 10px;user-select:all}
button,a.btn{display:inline-flex;justify-content:center;align-items:center;gap:8px;width:100%;box-sizing:border-box;min-height:48px;margin-top:10px;border:2px solid #17130F;border-radius:999px;font:600 16px system-ui;cursor:pointer;text-decoration:none}
.go{background:#17130F;color:#FFFDF8}.copy{background:#FFFDF8;color:#17130F}
.muted{color:#6b6257;font-size:14px}.err{color:#b3261e}
</style>
<div class="card" id="c"><h1>Hi, rider 👋</h1><p class="muted" id="s">Getting your sign-in code from GitHub…</p></div>
<script>
(function () {
  var ORIGIN = ${JSON.stringify(origin)}, c = document.getElementById("c"), s = document.getElementById("s");
  function post(body) { return fetch("/api/device", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then(function (r) { return r.json(); }); }
  function fail(m) { s.className = "err"; s.textContent = m; if (window.opener) window.opener.postMessage("authorization:github:error:" + JSON.stringify({ message: m }), ORIGIN); }
  function done(token) {
    c.innerHTML = '<h1>You’re in ✨</h1><p class="muted">Opening the writing desk…</p>';
    if (!window.opener) { c.innerHTML += '<p class="err">Open this from the Login button on /admin.</p>'; return; }
    var msg = "authorization:github:success:" + JSON.stringify({ token: token, provider: "github" });
    window.addEventListener("message", function (e) { if (e.origin !== ORIGIN) return; window.opener.postMessage(msg, ORIGIN); setTimeout(function () { window.close(); }, 400); });
    window.opener.postMessage("authorizing:github", ORIGIN);
  }
  post({ action: "start" }).then(function (d) {
    if (!d.device_code) return fail(d.error || "GitHub didn’t start the sign-in.");
    c.innerHTML = '<h1>One quick step</h1><p class="muted">Enter this code on GitHub to unlock the writing desk.</p>' +
      '<div class="code" id="code"></div>' +
      '<button class="copy" id="cp">Copy code</button>' +
      '<button class="go" id="go">Open GitHub →</button>' +
      '<p class="muted" id="s" style="margin-top:16px">Keep this window open — it finishes by itself once you approve on GitHub.</p>';
    s = document.getElementById("s");
    document.getElementById("code").textContent = d.user_code;
    var vurl = d.verification_uri || "https://github.com/login/device";
    document.getElementById("go").onclick = function () {
      // open GitHub in its own window so this one keeps waiting for the approval
      var w = window.open(vurl, "lwh_github", "popup,width=520,height=720");
      if (!w) { this.textContent = "Open github.com/login/device in a new tab"; }
    };
    document.getElementById("cp").onclick = function () { var b = this; navigator.clipboard.writeText(d.user_code).then(function () { b.textContent = "Copied ✓"; }, function () { b.textContent = "Select the code above"; }); };
    var wait = (d.interval || 5) * 1000, until = Date.now() + (d.expires_in || 900) * 1000;
    (function poll() {
      if (Date.now() > until) return fail("The code expired. Close this window and click Login again.");
      setTimeout(function () {
        post({ action: "poll", device_code: d.device_code }).then(function (r) {
          if (r.token) return done(r.token);
          if (r.pending === "slow_down") wait += 5000;
          if (r.pending === "authorization_pending" || r.pending === "slow_down") return poll();
          if (r.pending === "access_denied") return fail("Sign-in was cancelled on GitHub.");
          if (r.pending === "expired_token") return fail("The code expired. Close this window and click Login again.");
          fail(r.message || r.error || ("GitHub said: " + r.pending));
        }, function () { poll(); });
      }, wait);
    })();
  }, function () { fail("Couldn’t reach the sign-in service. Try again in a minute."); });
})();
</script>`, { headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" } });
};

export const config = { path: "/api/auth" };
