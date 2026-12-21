// GitHub device-flow sign-in for /admin: needs only the public Client ID, no secret.
const CLIENT_ID = process.env.GITHUB_CLIENT_ID || "Ov23liJ3jDHrNReAQURy";
const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });

async function gh(path, body) {
  const r = await fetch(`https://github.com${path}`, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify({ client_id: CLIENT_ID, ...body }),
  });
  return r.json();
}

export default async (req) => {
  if (req.method !== "POST") return json({ error: "method_not_allowed" }, 405);
  let b = {};
  try { b = await req.json(); } catch (e) {}
  try {
    if (b.action === "start") {
      const d = await gh("/login/device/code", { scope: "repo,user" });
      if (!d.device_code) return json({ error: d.error_description || d.error || "GitHub didn’t start the sign-in." }, 502);
      return json(d);
    }
    if (b.action === "poll" && typeof b.device_code === "string") {
      const t = await gh("/login/oauth/access_token", { device_code: b.device_code, grant_type: "urn:ietf:params:oauth:grant-type:device_code" });
      if (t.access_token) return json({ token: t.access_token });
      return json({ pending: t.error || "unknown", interval: t.interval, message: t.error_description });
    }
  } catch (e) {
    return json({ error: "Couldn’t contact GitHub. Try again in a minute." }, 502);
  }
  return json({ error: "bad_request" }, 400);
};

export const config = { path: "/api/device" };
