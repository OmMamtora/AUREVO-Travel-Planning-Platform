
import { NextRequest, NextResponse } from "next/server";

export async function POST(request: NextRequest) {
  const backendUrl = process.env.BACKEND_API_URL;

  const token = request.cookies.get("aurevo_access_token")?.value;

  if (!token) {
    return NextResponse.json(
      { detail: "Please log in to create a journey." },
      { status: 401 }
    );
  }

  if (!backendUrl) {
    return NextResponse.json(
      { detail: "Backend URL is not configured." },
      { status: 500 }
    );
  }

  let body;

  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { detail: "Invalid request data." },
      { status: 400 }
    );
  }

  try {
    const backendResponse = await fetch(
      `${backendUrl}/trips/`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(body),
        cache: "no-store",
      }
    );

    const data = await backendResponse.json().catch(
      () => null
    );

    return NextResponse.json(
      data ?? {
        detail: "Unable to create journey.",
      },
      {
        status: backendResponse.status,
      }
    );
  } catch {
    return NextResponse.json(
      {
        detail:
          "Unable to connect to the server. Please try again.",
      },
      { status: 503 }
    );
  }
}
