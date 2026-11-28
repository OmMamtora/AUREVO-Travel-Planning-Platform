import { NextRequest, NextResponse } from "next/server";

export async function GET(request: NextRequest) {
  const backendUrl = process.env.BACKEND_API_URL;
  const token = request.cookies.get("aurevo_access_token")?.value;

  if (!token) {
    return NextResponse.json(
      { detail: "Not authenticated." },
      { status: 401 }
    );
  }

  if (!backendUrl) {
    return NextResponse.json(
      { detail: "Backend URL is not configured." },
      { status: 500 }
    );
  }

  try {
    const backendResponse = await fetch(`${backendUrl}/auth/me`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${token}`,
      },
      cache: "no-store",
    });

    const data = await backendResponse.json().catch(() => null);

    const response = NextResponse.json(
      data ?? { detail: "Unable to retrieve user profile." },
      { status: backendResponse.status }
    );

    if (backendResponse.status === 401) {
      response.cookies.set("aurevo_access_token", "", {
        httpOnly: true,
        secure: process.env.NODE_ENV === "production",
        sameSite: "lax",
        path: "/",
        maxAge: 0,
      });
    }

    return response;
  } catch {
    return NextResponse.json(
      { detail: "Unable to connect to the authentication server." },
      { status: 503 }
    );
  }
}