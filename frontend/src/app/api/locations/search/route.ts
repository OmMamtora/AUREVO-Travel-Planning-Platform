import { NextRequest, NextResponse } from "next/server";

export async function GET(request: NextRequest) {
    const token = request.cookies.get(
        "aurevo_access_token"
    )?.value;

    if (!token) {
        return NextResponse.json(
            {
                detail: "Authentication required.",
            },
            {
                status: 401,
            }
        );
    }

    const query = (
        request.nextUrl.searchParams.get("q") ?? ""
    ).trim();

    if (query.length < 2 || query.length > 100) {
        return NextResponse.json(
            {
                detail:
                    "Search query must contain between 2 and 100 characters.",
            },
            {
                status: 400,
            }
        );
    }

    const backendUrl = process.env.BACKEND_API_URL;

    if (!backendUrl) {
        return NextResponse.json(
            {
                detail:
                    "Location service is not configured.",
            },
            {
                status: 503,
            }
        );
    }

    const endpoint =
        `${backendUrl.replace(/\/+$/, "")}` +
        `/locations/search?${new URLSearchParams({
            q: query,
        }).toString()}`;

    try {
        const response = await fetch(endpoint, {
            method: "GET",

            headers: {
                Authorization: `Bearer ${token}`,
                Accept: "application/json",
            },

            cache: "no-store",

            signal: AbortSignal.timeout(15000),
        });

        let data;

        try {
            data = await response.json();
        } catch {
            return NextResponse.json(
                {
                    detail:
                        "Invalid response from the location service.",
                },
                {
                    status: 502,
                }
            );
        }

        return NextResponse.json(data, {
            status: response.status,

            headers: {
                "Cache-Control": "no-store",
            },
        });

    } catch {
        return NextResponse.json(
            {
                detail:
                    "Location service is temporarily unavailable. Please try again.",
            },
            {
                status: 503,
            }
        );
    }
}