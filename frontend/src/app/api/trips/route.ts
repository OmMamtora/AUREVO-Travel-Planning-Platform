import { NextRequest, NextResponse } from "next/server";

const UUID_PATTERN =/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;


async function handleRequest(request: NextRequest,method: "GET" | "POST") {
  const backendUrl = process.env.BACKEND_API_URL;

  const token = request.cookies.get("aurevo_access_token")?.value;

  if (!token) {
    return NextResponse.json(
      { detail: "Please log in to continue." },
      { status: 401 }
    );
  }

  if (!backendUrl) {
    return NextResponse.json(
      { detail: "Backend URL is not configured." },
      { status: 500 }
    );
  }

  const tripId =request.nextUrl.searchParams.get("trip_id");

  const operation =request.nextUrl.searchParams.get("operation");

  if (tripId !== null && !UUID_PATTERN.test(tripId)) {
    return NextResponse.json(
      { detail: "Invalid trip ID." },
      { status: 400 }
    );
  }

  if (operation !== null && operation !== "action" && operation !== "travel-details") {
    return NextResponse.json(
      { detail: "Invalid trip operation." },
      { status: 400 }
    );
  }



  if (operation !== null && (!tripId || method !== "POST")) {
    return NextResponse.json(
      { detail: "Invalid destination action request." },
      { status: 400 }
    );
  }

  const baseUrl = backendUrl.replace(/\/+$/, "");

  let endpoint = `${baseUrl}/trips/`;

  if (tripId) {
    endpoint =`${baseUrl}/trips/${tripId}/destinations`;
  }

  if (operation === "action") {
    endpoint += "/actions";
  }
  else if (operation === "travel-details") {
    endpoint = `${baseUrl}/trips/${tripId}/travel-details`;
  }

  let body: string | undefined;

  const requiresBody =method === "POST" && (!tripId || operation === "action" || operation === "travel-details");

  if (requiresBody) {
    try {
      const data = await request.json();

      if (!data || typeof data !== "object" || Array.isArray(data)) {
        return NextResponse.json(
          { detail: "Invalid request data." },
          { status: 400 }
        );
      }

      body = JSON.stringify(data);

    } catch {
      return NextResponse.json(
        { detail: "Invalid request data." },
        { status: 400 }
      );
    }
  }

  try {
    const backendResponse = await fetch(endpoint, {
      method,

      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body,
      cache: "no-store",
    });

    const data = await backendResponse.json().catch(() => null);

    if (data === null) {
      return NextResponse.json(
        {
          detail: "Invalid response from the backend.",
        },
        { status: 502 }
      );
    }

    return NextResponse.json(data, {
      status: backendResponse.status,

      headers: {"Cache-Control": "no-store",},
    });

  } catch {
    return NextResponse.json(
      {
        detail:"Unable to connect to the server. Please try again.",
      },
      { status: 503 }
    );
  }
}


export async function GET(request: NextRequest) {
  return handleRequest(request, "GET");
}


export async function POST(request: NextRequest) {
  return handleRequest(request, "POST");
}
