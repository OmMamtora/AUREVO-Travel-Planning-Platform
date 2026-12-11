
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import Link from "next/link";

import CreateTripForm from "@/components/trips/CreateTripForm";
import "./plan-trip.css";


export default async function PlanTripPage() {

  const cookieStore = await cookies();

  const token = cookieStore.get(
    "aurevo_access_token"
  )?.value;

  if (!token) {
    redirect("/login");
  }

  const backendUrl = process.env.BACKEND_API_URL;

  if (!backendUrl) {
    return (
      <main className="dashboard-error">
        Backend URL is not configured.
      </main>
    );
  }

  let response: Response;

  try {

    response = await fetch(
      `${backendUrl.replace(/\/+$/, "")}/auth/me`,
      {
        headers: {
          Authorization: `Bearer ${token}`,
        },
        cache: "no-store",
      }
    );

  } catch {

    return (
      <main className="dashboard-error">
        Unable to connect to the server.
        Please try again.
      </main>
    );

  }

  if (
    response.status === 401 ||
    response.status === 403
  ) {
    redirect("/login");
  }

  if (!response.ok) {
    return (
      <main className="dashboard-error">
        Unable to verify your account.
      </main>
    );
  }

  return (

    <main className="plan-trip-page">

      <header className="plan-trip-header">

        <Link
          href="/"
          className="plan-trip-brand"
        >
          AUREVO<span>.</span>
        </Link>

        <Link
          href="/dashboard"
          className="plan-back-link"
        >
          ← Back to dashboard
        </Link>

      </header>

      <section className="plan-trip-layout">

        <div className="plan-trip-intro">

          <p className="dashboard-eyebrow">
            YOUR WORLD. YOUR JOURNEY.
          </p>

          <h1>
            Less planning.
            <br />
            More
            <br />
            <span>exploring.</span>
          </h1>

          <p className="plan-intro-description">
            Your budget. Your time. Endless
            possibilities. Discover journeys
            designed around you, with the power
            of artificial intelligence.
          </p>

          <div className="plan-intro-divider" />

          <div className="plan-intro-feature">

            <span>01</span>

            <div>
              <h3>Discover your destination</h3>
              <p>
                Find extraordinary places within
                your travel budget.
              </p>
            </div>

          </div>

          <div className="plan-intro-feature">

            <span>02</span>

            <div>
              <h3>Travel smarter</h3>
              <p>
                Compare flights, trains and
                accommodation options.
              </p>
            </div>

          </div>

          <div className="plan-intro-feature">

            <span>03</span>

            <div>
              <h3>Make every moment count</h3>
              <p>
                Enjoy personalized itineraries
                and seamless hotel booking.
              </p>
            </div>

          </div>

        </div>

        <CreateTripForm />

      </section>

      <footer className="plan-trip-footer">

        <span>AUREVO.</span>

        <p>
          Made for the journeys that stay with you.
        </p>

      </footer>

    </main>

  );
}
