// Starts GitHub sign-in for the /admin writing desk (replaces Netlify's OAuth service).
const CLIENT_ID = process.env.GITHUB_CLIENT_ID || "Ov23liJ3jDHrNReAQURy";

export default async (req) => {
  const url = new URL(req.url);
  const state = crypto.randomUUID();
  const gh = new URL("https://github.com/login/oauth/authorize");
  gh.searchParams.set("client_id", CLIENT_ID);
  gh.searchParams.set("redirect_uri", `${url.origin}/api/callback`);
  gh.searchParams.set("scope", url.searchParams.get("scope") || "repo,user");
  gh.searchParams.set("state", state);
  return new Response(null, {
    status: 302,
    headers: {
      Location: gh.toString(),
      "Set-Cookie": `lwh_oauth_state=${state}; Path=/api; HttpOnly; Secure; SameSite=Lax; Max-Age=600`,
      "Cache-Control": "no-store",
    },
  });
};

export const config = { path: "/api/auth" };
