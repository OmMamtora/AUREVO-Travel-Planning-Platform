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
};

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
                        <p className="dashboard-journey-label">
                        YOUR JOURNEY
                        </p>

                        <h3>
                            {journey.title ?? "Your next adventure"}
                        </h3>

                        <div className="dashboard-journey-meta">

                        <span>
                            ◎ {journey.destination ?? "To be discovered"}
                        </span>

                        <span>
                            ◷ {journey.duration_days}{" "}
                            {journey.duration_days === 1
                            ? "day"
                            : "days"}
                        </span>

                        <span>
                            {journey.budget !== null
                            ? `₹${journey.budget.toLocaleString("en-IN")}`
                            : "Budget not specified"}
                        </span>

                        </div>

                        <span className="dashboard-journey-unavailable">
                            {journey.status === "pending"
                                ? "Awaiting AI recommendations"
                                : "Journey details coming soon"}
                        </span>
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
