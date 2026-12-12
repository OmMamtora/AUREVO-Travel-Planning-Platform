import JourneyCoverPhoto from "./JourneyCoverPhoto";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import Link from "next/link";
import LogoutButton from "@/components/auth/LogoutButton";

type User = {
  id: string;
  name: string;
  email: string;
};

type Trip = {
  id: string;
  user_id: string;
  title: string | null;
  destination: string | null;
  duration_days: number;
  budget: number | null;
  status: string;
  destination_country_code?: string | null;
  destination_country?: string | null;
  destination_state?: string | null;
  feasibility_status?: string | null;
  current_stage?: string | null;
  travel_details?: {
    departure_city?: string | null;
    departure_country_code?: string | null;
    start_date?: string | null;
    end_date?: string | null;
    travellers?: number | null;
  } | null;
};

function countryName(code?: string | null) {
  return code ? new Intl.DisplayNames(["en"], { type: "region" }).of(code) ?? code : "";
}

function Flag({ code }: { code?: string | null }) {
  if (!code || !/^[A-Z]{2}$/i.test(code)) return null;
  return <img src={`https://flagcdn.com/w40/${code.toLowerCase()}.png`} alt={code} width={22} style={{ display: "inline-block", verticalAlign: "middle", marginRight: 6 }} />;
}

function dateLabel(date?: string | null) {
  return date ? new Date(`${date}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : "Not set";
}

function journeyAction(journey: Trip) {
  if (journey.feasibility_status === "potentially_infeasible") return "Review journey";
  if (journey.current_stage === "travel_details") return "Complete travel details";
  if (journey.status === "pending" || !journey.current_stage || journey.current_stage === "destination_selection") return "Explore destinations";
  return "Continue planning";
}

export default async function DashboardPage() {
  const cookieStore = await cookies();
  const token = cookieStore.get("aurevo_access_token")?.value;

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

  const headers = {
    Authorization: `Bearer ${token}`,
  };

  let profileResponse: Response;
  let tripsResponse: Response;

  try {
    [profileResponse, tripsResponse] = await Promise.all([
      fetch(`${backendUrl}/auth/me`, {
        method: "GET",
        headers,
        cache: "no-store",
      }),

      fetch(`${backendUrl}/trips/`, {
        method: "GET",
        headers,
        cache: "no-store",
      }),
    ]);
  } catch {
    return (
      <main className="dashboard-error">
        Unable to connect to the server. Please try again.
      </main>
    );
  }

  if (
    profileResponse.status === 401 ||
    tripsResponse.status === 401
  ) {
    redirect("/login");
  }

  if (!profileResponse.ok) {
    return (
      <main className="dashboard-error">
        Unable to load your profile.
      </main>
    );
  }

  const user: User = await profileResponse.json();

  const tripsError = !tripsResponse.ok;

  const journeys: Trip[] = tripsError
    ? []
    : await tripsResponse.json();

  const firstName =
    user.name?.trim().split(" ")[0] || "Traveller";

  const totalJourneys = journeys.length;

  const totalDestinations = new Set(
    journeys.map((journey) =>
    journey.destination?.trim().toLowerCase()).filter(Boolean)).size;

  const totalTravelDays = journeys.reduce(
    (total, journey) => total + journey.duration_days,
    0
  );

  return (
    <main className="dashboard-layout">
      <aside className="dashboard-sidebar">
        <Link href="/" className="dashboard-brand">
          AUREVO<span>.</span>
        </Link>

        <p className="dashboard-nav-label">WORKSPACE</p>

        <nav className="dashboard-nav">
          <Link
            href="/dashboard"
            className="dashboard-nav-link active"
          >
            <span>⌂</span> Overview
          </Link>

          <Link
            href="#journeys"
            className="dashboard-nav-link"
          >
            <span>✈</span> My Journeys
          </Link>

          <Link
            href="#saved"
            className="dashboard-nav-link"
          >
            <span>♡</span> Saved Places
          </Link>

          <Link
            href="#profile"
            className="dashboard-nav-link"
          >
            <span>◉</span> My Profile
          </Link>
        </nav>

        <div className="dashboard-sidebar-bottom">
          <div className="dashboard-sidebar-note">
            <span className="dashboard-note-icon">✦</span>

            <p>
              Every journey begins with a little inspiration.
            </p>

            <Link href="/plan-trip">
              Start planning ↗
            </Link>
          </div>

          <LogoutButton />
        </div>
      </aside>

      <section className="dashboard-main">
        <header
          className="dashboard-topbar"
          id="profile"
        >
          <div>
            <p className="dashboard-eyebrow">
              YOUR PERSONAL TRAVEL SPACE
            </p>

            <p className="dashboard-topbar-email">
              {user.email}
            </p>
          </div>

          <Link
            href="/#destinations"
            className="dashboard-explore-link"
          >
            Explore destinations ↗
          </Link>
        </header>

        <div className="dashboard-content">
          <section className="dashboard-welcome">
            <div>
              <p className="dashboard-eyebrow">
                YOUR NEXT CHAPTER AWAITS
              </p>

              <h1>
                Welcome back,
                <br />
                <span>{firstName}.</span>
              </h1>

              <p className="dashboard-welcome-description">
                The world is full of places waiting to be
                discovered. Where will your next journey
                take you?
              </p>

              <Link
                href="/plan-trip"
                className="dashboard-primary-button"
              >
                + Create a new journey
              </Link>
            </div>

            <div className="dashboard-welcome-art">
              <span className="dashboard-art-caption">
                THE WORLD IS YOURS
              </span>

              <span className="dashboard-art-symbol">
                ✳
              </span>
            </div>
          </section>

          <section className="dashboard-stats">
            <article className="dashboard-stat-card">
              <span className="dashboard-stat-icon">
                ✈
              </span>

              <div>
                <p>My journeys</p>

                <h2>
                  {tripsError
                    ? "—"
                    : String(totalJourneys).padStart(2, "0")}
                </h2>
              </div>
            </article>

            <article className="dashboard-stat-card">
              <span className="dashboard-stat-icon">
                ◎
              </span>

              <div>
                <p>Unique destinations</p>

                <h2>
                  {tripsError
                    ? "—"
                    : String(totalDestinations).padStart(2, "0")}
                </h2>
              </div>
            </article>

            <article className="dashboard-stat-card">
              <span className="dashboard-stat-icon">
                ◷
              </span>

              <div>
                <p>Planned travel days</p>

                <h2>
                  {tripsError
                    ? "—"
                    : String(totalTravelDays).padStart(2, "0")}
                </h2>
              </div>
            </article>
          </section>

          <section
            className="dashboard-journeys"
            id="journeys"
          >
            <div className="dashboard-section-heading">
              <div>
                <p className="dashboard-eyebrow">
                  YOUR TRAVEL COLLECTION
                </p>

                <h2>My journeys</h2>
              </div>

              <Link href="/plan-trip">
                Plan another trip ↗
              </Link>
            </div>

            {tripsError ? (
              <div className="dashboard-empty-state">
                <h3>Unable to load your journeys</h3>

                <p>
                  We couldn't retrieve your journeys.
                  Please refresh the page and try again.
                </p>
              </div>
            ) : journeys.length === 0 ? (
              <div className="dashboard-empty-state">
                <span className="dashboard-empty-icon">
                  ✈
                </span>

                <p className="dashboard-eyebrow">
                  THE BEGINNING OF SOMETHING BEAUTIFUL
                </p>

                <h3>Your adventure starts here.</h3>

                <p>
                  You haven't created any journeys yet.
                  Discover a destination and let AUREVO
                  help you plan your first adventure.
                </p>

                <Link
                  href="/plan-trip"
                  className="dashboard-primary-button"
                >
                  + Plan your first journey
                </Link>
              </div>
            ) : (
              
            <div className="dashboard-journey-grid">
                {journeys.map((journey) => (
                    <article className="dashboard-journey-card" key={journey.id} >
                    <div className="dashboard-journey-image dashboard-journey-cover">
                        <JourneyCoverPhoto destination={journey.title ?? journey.destination ?? ""} country={journey.destination_country} />
                        <span className="dashboard-journey-status">
                            {journey.status === "pending"
                                ? "Awaiting AI planning"
                                : journey.status}
                        </span>

                        <div className="dashboard-cover-content">
                            <span>YOUR NEXT ADVENTURE</span>

                            <h3>
                                {journey.destination ?? "Destination pending"}
                            </h3>
                        </div>
                    </div>

                    <div className="dashboard-journey-details">
  <p className="dashboard-journey-label">YOUR JOURNEY</p>
  <div style={{ display: "grid", gridTemplateColumns: "1fr auto 1fr", gap: 10, alignItems: "center", margin: "16px 0" }}>
    <div><small>FROM</small><div><Flag code={journey.travel_details?.departure_country_code} /><strong>{journey.travel_details?.departure_city ?? "Not set"}</strong></div><small>{countryName(journey.travel_details?.departure_country_code)}</small></div>
    <span aria-hidden="true">→</span>
    <div style={{ textAlign: "right" }}><small>TO</small><div><Flag code={journey.destination_country_code} /><strong>{journey.destination ?? "Not selected"}</strong></div><small>{journey.destination_country ?? countryName(journey.destination_country_code)}</small></div>
  </div>
  <div className="dashboard-journey-meta" style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 8 }}>
    <div><small>Budget</small><div><strong>{journey.budget == null ? "Not set" : `₹${Number(journey.budget).toLocaleString("en-IN")}`}</strong></div></div>
    <div><small>Duration</small><div><strong>{journey.duration_days} {journey.duration_days === 1 ? "day" : "days"}</strong></div></div>
    <div><small>Travellers</small><div><strong>{journey.travel_details?.travellers ?? "Not set"}</strong></div></div>
  </div>
  <p style={{ fontSize: 13, marginTop: 16 }}>Travel dates: {dateLabel(journey.travel_details?.start_date)} — {dateLabel(journey.travel_details?.end_date)}</p>
  <span className="dashboard-journey-unavailable">{journey.feasibility_status === "potentially_infeasible" ? "Review required" : journey.feasibility_status === "preliminarily_feasible" ? "Preliminarily feasible" : "Assessment pending"}</span>
  <div className="dashboard-card-actions">
    {journey.travel_details?.departure_country_code && journey.destination_country_code && (
      <p className="dashboard-trip-kind">{journey.travel_details.departure_country_code.toUpperCase() === journey.destination_country_code.toUpperCase() ? "Domestic journey" : "International journey"}</p>
    )}
    <Link className="dashboard-card-primary" href={`/plan-trip?trip_id=${encodeURIComponent(journey.id)}`}>{journeyAction(journey)} →</Link>
    <details className="dashboard-card-view">
      <summary>View journey details</summary>
      <p>Destination: {[journey.destination, journey.destination_state, journey.destination_country].filter(Boolean).join(", ") || "Not selected"}</p>
      <p>Planning stage: {journey.current_stage?.replaceAll("_", " ") ?? "Not started"}</p>
      <p>Budget per traveller: {journey.budget != null && journey.travel_details?.travellers ? `₹${(journey.budget / journey.travel_details.travellers).toLocaleString("en-IN", { maximumFractionDigits: 0 })}` : "Not set"}</p>
    </details>
  </div>
</div>
</article>
            ))}
        </div>

            )}
          </section>

          <section
            className="dashboard-inspiration"
            id="saved"
          >
            <div>
              <p className="dashboard-eyebrow">
                A LITTLE INSPIRATION    
              </p>

              <h2>
                Not all those who wander are lost.
              </h2>

              <p>
                Discover somewhere new, find your next
                favourite place, and let AUREVO help
                bring your plans to life.
              </p>

              <Link
                href="/#destinations"
                className="dashboard-inspiration-link"
              >
                Discover destinations ↗
              </Link>
            </div>
          </section>

          <footer className="dashboard-footer">
            <span>AUREVO.</span>

            <p>
              Made for the journeys that stay with you.
            </p>
          </footer>
        </div>
      </section>
    </main>
  );
}
