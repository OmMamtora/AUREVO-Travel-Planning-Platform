import { NextResponse } from "next/server";

export async function POST(request: Request) {
  const backendUrl = process.env.BACKEND_API_URL;

  if (!backendUrl) {
    return NextResponse.json(
      { detail: "Backend URL is not configured." },
      { status: 500 }
    );
  }

  try {
    const body = await request.json();

    const backendResponse = await fetch(`${backendUrl}/auth/login`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
      cache: "no-store",
    });

    const data = await backendResponse.json().catch(() => null);

    if (!backendResponse.ok) {
      return NextResponse.json(
        data ?? { detail: "Login failed." },
        { status: backendResponse.status }
      );
    }

    if (!data?.access_token) {
      return NextResponse.json(
        { detail: "Backend did not return an access token." },
        { status: 502 }
      );
    }

    const response = NextResponse.json({
      message: "Login successful.",
    });

    response.cookies.set("aurevo_access_token", data.access_token, {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "lax",
      path: "/",
    });

    return response;
  } catch {
    return NextResponse.json(
      { detail: "Unable to connect to the authentication server." },
      { status: 503 }
    );
  }
}