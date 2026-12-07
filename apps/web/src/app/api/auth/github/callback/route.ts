import { NextRequest, NextResponse } from "next/server";

const INTERNAL_API = process.env.SIRIUS_INTERNAL_API_URL || "http://127.0.0.1:8000";

export async function GET(request: NextRequest) {
  const code = request.nextUrl.searchParams.get("code");
  const state = request.nextUrl.searchParams.get("state");

  if (!code || !state) {
    return NextResponse.redirect(new URL("/dashboard/projects?github=error", request.url));
  }

  const cookieHeader = request.headers.get("cookie") || "";
  const csrfCookie = request.cookies.get("sirius_csrf")?.value || "";

  const upstream = await fetch(`${INTERNAL_API}/api/v1/projects/github/callback`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      cookie: cookieHeader,
      ...(csrfCookie ? { "X-CSRF-Token": csrfCookie } : {}),
    },
    body: JSON.stringify({ code, state }),
  });

  const redirectTarget = upstream.ok
    ? "/dashboard/projects?github=connected"
    : "/dashboard/projects?github=error";

  const res = NextResponse.redirect(new URL(redirectTarget, request.url));
  const setCookies = upstream.headers.getSetCookie?.() || [];
  for (const c of setCookies) {
    res.headers.append("set-cookie", c);
  }
  return res;
}
