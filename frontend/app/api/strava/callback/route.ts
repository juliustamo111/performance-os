import { NextRequest, NextResponse } from "next/server";

import { exchangeStravaCodeForToken } from "@/lib/strava";

export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  const code = searchParams.get("code");
  const error = searchParams.get("error");

  if (error) {
    return NextResponse.json({ ok: false, error }, { status: 400 });
  }

  if (!code) {
    return NextResponse.json({ ok: false, error: "Missing Strava OAuth code." }, { status: 400 });
  }

  try {
    const tokenPayload = await exchangeStravaCodeForToken(code);
    return NextResponse.json({
      ok: true,
      message: "Strava OAuth connected successfully.",
      token: {
        expires_at: tokenPayload.expires_at,
        token_type: tokenPayload.token_type,
      },
    });
  } catch (error) {
    return NextResponse.json(
      {
        ok: false,
        error: error instanceof Error ? error.message : "Strava OAuth failed.",
      },
      { status: 500 },
    );
  }
}
