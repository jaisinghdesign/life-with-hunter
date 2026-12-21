// Finishes GitHub sign-in and hands the token to Decap CMS in the opener window.
const CLIENT_ID = process.env.GITHUB_CLIENT_ID || "Ov23liJ3jDHrNReAQURy";

function page(origin, status, payload, note) {
  const msg = `authorization:github:${status}:${JSON.stringify(payload)}`;
  return new Response(
    `<!doctype html><meta charset="utf-8"><title>Signing in…</title>
<body style="font:16px system-ui;background:#F4EEE3;color:#17130F;display:grid;place-items:center;min-height:100vh;margin:0">
<p style="max-width:420px;text-align:center">${note}</p>
<script>
(function () {
  var origin = ${JSON.stringify(origin)}, msg = ${JSON.stringify(msg)};
  if (!window.opener) return;
  window.addEventListener("message", function (e) {
    if (e.origin !== origin) return;
    window.opener.postMessage(msg, origin);
    ${status === "success" ? "setTimeout(function(){ window.close(); }, 300);" : ""}
  }, false);
  window.opener.postMessage("authorizing:github", origin);
})();
</script>`,
    { status: 200, headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store",
      "Set-Cookie": "lwh_oauth_state=; Path=/api; HttpOnly; Secure; SameSite=Lax; Max-Age=0" } }
  );
}

export default async (req) => {
  const url = new URL(req.url);
  const origin = url.origin;
  const fail = (why) => page(origin, "error", { message: why }, `Sign-in didn’t work: ${why.replace(/[<>&]/g, "")}`);

  if (url.searchParams.get("error")) return fail(url.searchParams.get("error_description") || url.searchParams.get("error"));
  const code = url.searchParams.get("code");
  const state = url.searchParams.get("state");
  const cookie = (req.headers.get("cookie") || "").match(/(?:^|;\s*)lwh_oauth_state=([^;]+)/);
  if (!code) return fail("GitHub didn’t send a sign-in code.");
  if (!cookie || cookie[1] !== state) return fail("The sign-in session expired. Close this window and try again.");
  const secret = process.env.GITHUB_CLIENT_SECRET;
  if (!secret) return fail("The site is missing GITHUB_CLIENT_SECRET in Netlify’s environment variables.");

  let data;
  try {
    const r = await fetch("https://github.com/login/oauth/access_token", {
      method: "POST",
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify({ client_id: CLIENT_ID, client_secret: secret, code, redirect_uri: `${origin}/api/callback` }),
    });
    data = await r.json();
  } catch (e) {
    return fail("Couldn’t contact GitHub. Try again in a minute.");
  }
  if (data.error === "incorrect_client_credentials") return fail("GitHub rejected the client secret. Re-copy it into GITHUB_CLIENT_SECRET in Netlify and redeploy.");
  if (!data.access_token) return fail(data.error_description || data.error || "GitHub didn’t return a token.");
  return page(origin, "success", { token: data.access_token, provider: "github" }, "Signed in ✓ You can close this window.");
};

export const config = { path: "/api/callback" };
