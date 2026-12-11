"use client";

import { useState, useEffect, useRef } from "react";
import type { FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";

type Destination = {
  destination: string;
  country: string;
  country_code: string;
  state: string | null;
  trip_type: "domestic" | "international";
  duration_days: number;
  estimated_budget_inr: number;
  local_currency: string;
  visa_required: boolean | null;
  passport_required: boolean | null;
  highlights: string[];
  reason: string;
};

type SavedTrip = {
  id: string;
  budget: number;
  duration_days: number;
};

type Scope = "both" | "domestic" | "international";

type Interest =
  | "beaches"
  | "mountains"
  | "adventure"
  | "nature"
  | "heritage"
  | "luxury";

type Preferences = {
  scope: Scope;
  interests: Interest[];
};

type DestinationBatch = {
  batch_id: string;
  input_revision: number;
  recommendations: Destination[];
  planning_input: {
    budget: string | number;
    duration_days: number;
  };
};

type PlanningResponse = {
  trip_id: string;
  recommendations: Destination[];
  selected_destination: Destination | null;
  custom_destination: {
    destination: string;
    country_code?: string | null;
    state?: string | null;
  } | null;
  request_id: string | null;
  input_revision: number;
  workflow_status: string;
  current_stage: string;
  message: string;
  exploration: {
    status: string;
    generation_count: number;
    preferences: Preferences;
    recommendation_history: DestinationBatch[];
  };
};

const budgetOptions = [
  10000,
  25000,
  50000,
  100000,
];

const durationOptions = [3, 5, 7, 10, 14];

const interestOptions: Interest[] = [
  "beaches",
  "mountains",
  "adventure",
  "nature",
  "heritage",
  "luxury",
];

const scopeOptions: {
  value: Scope;
  label: string;
}[] = [
  { value: "both", label: "All destinations" },
  { value: "domestic", label: "Domestic" },
  { value: "international", label: "International" },
];

const formatCurrency = (amount: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(amount);


// Wikimedia page thumbnails are optional; the destination name remains visible on failure.
function DestinationPhoto({ destination }: { destination: Pick<Destination, "destination" | "country"> }) {
  const [photo, setPhoto] = useState<{ url: string; page: string } | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    setPhoto(null);
    const params = new URLSearchParams({ action: "query", generator: "search", gsrsearch: `${destination.destination} ${destination.country}`, gsrnamespace: "0", gsrlimit: "1", prop: "pageimages|info", inprop: "url", piprop: "thumbnail", pithumbsize: "1200", format: "json", origin: "*" });
    fetch(`https://en.wikipedia.org/w/api.php?${params}`, { signal: controller.signal })
      .then(r => r.ok ? r.json() : null)
      .then(data => {
        const page = Object.values(data?.query?.pages ?? {})[0] as { thumbnail?: { source: string }; fullurl?: string } | undefined;
        if (!controller.signal.aborted && page?.thumbnail?.source && page.fullurl) setPhoto({ url: page.thumbnail.source, page: page.fullurl });
      }).catch(() => {});
    return () => controller.abort();
  }, [destination.destination, destination.country]);
  return <div className="aurevo-photo">
    {photo && <><img src={photo.url} alt="" onError={() => setPhoto(null)} /><a className="aurevo-photo-credit" href={photo.page} target="_blank" rel="noreferrer">Image source · Wikipedia ↗</a></>}
    <div className="aurevo-photo-title"><span>{destination.country}</span><strong>{destination.destination}</strong></div>
  </div>;
}

export default function CreateTripForm() {
  const router = useRouter();

  const [budget, setBudget] = useState("");
  const [duration, setDuration] = useState("5");

  const [loading, setLoading] = useState(false);
  const [loadingMessage, setLoadingMessage] = useState("");
  const [error, setError] = useState("");

  const [trip, setTrip] = useState<SavedTrip | null>(null);

  const [planning, setPlanning] =
    useState<PlanningResponse | null>(null);

  const [editing, setEditing] = useState(false);
  const [preview, setPreview] = useState<Destination | null>(null);
  const [customPreview, setCustomPreview] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = dialogRef.current;
    if ((preview || customPreview) && dialog && !dialog.open) dialog.showModal();
    if (!preview && !customPreview && dialog?.open) dialog.close();
  }, [preview, customPreview]);

  const [showFilters, setShowFilters] = useState(false);

  const [showCustom, setShowCustom] = useState(false);

  const [showHistory, setShowHistory] = useState(true);

  const [customDestination, setCustomDestination] =
    useState("");

  const [scope, setScope] = useState<Scope>("both");

  const [interests, setInterests] =
    useState<Interest[]>([]);


  async function readResponse(response: Response) {
    const data = await response.json().catch(
      () => null
    );

    if (response.status === 401) {
      router.replace("/login");

      throw new Error(
        "Please log in to continue."
      );
    }

    if (!response.ok) {
      throw new Error(
        typeof data?.detail === "string"
          ? data.detail
          : "Unable to complete your request."
      );
    }

    return data;
  }


  function applyPlanningResponse(
    data: PlanningResponse
  ) {
    if (
      !data ||
      typeof data.trip_id !== "string" ||
      !Array.isArray(data.recommendations) ||
      !data.exploration
    ) {
      throw new Error(
        "Invalid planning response received."
      );
    }

    setPlanning(data);

    setScope(
      data.exploration.preferences.scope
    );

    setInterests(
      data.exploration.preferences.interests
    );

    setEditing(false);

    if (data.exploration.status === "limit_reached") {
      setError(
        "The destination exploration limit has been reached."
      );
    }
  }


  // Restore an existing journey using its URL.
  useEffect(() => {
    const params = new URLSearchParams(
      window.location.search
    );

    const tripId = params.get("trip_id");

    if (!tripId) return;

    let cancelled = false;

    async function restoreTrip() {
      setLoading(true);
      setLoadingMessage(
        "Restoring your saved journey..."
      );

      try {
        const tripsResponse = await fetch(
          "/api/trips",
          { cache: "no-store" }
        );

        if (tripsResponse.status === 401) {
          router.replace("/login");
          return;
        }

        if (!tripsResponse.ok) {
          throw new Error(
            "Unable to retrieve your journeys."
          );
        }

        const trips: SavedTrip[] =
          await tripsResponse.json();

        const savedTrip = trips.find(
          (item) => item.id === tripId
        );

        if (!savedTrip) {
          throw new Error("Trip not found.");
        }

        if (cancelled) return;

        setTrip(savedTrip);
        setBudget(String(savedTrip.budget));
        setDuration(
          String(savedTrip.duration_days)
        );

        const response = await fetch(
          `/api/trips?trip_id=${encodeURIComponent(
            savedTrip.id
          )}`,
          { cache: "no-store" }
        );

        if (response.status === 401) {
          router.replace("/login");
          return;
        }

        if (response.status === 404) {
          return;
        }

        if (!response.ok) {
          throw new Error(
            "Unable to restore destination planning."
          );
        }

        const data: PlanningResponse =
          await response.json();

        if (cancelled) return;

        setPlanning(data);

        setScope(
          data.exploration.preferences.scope
        );

        setInterests(
          data.exploration.preferences.interests
        );

      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to restore your journey."
          );
        }

      } finally {
        if (!cancelled) {
          setLoading(false);
          setLoadingMessage("");
        }
      }
    }

    void restoreTrip();

    return () => {
      cancelled = true;
    };

  }, [router]);


  async function generateDestinations(
    tripId: string
  ) {
    setLoadingMessage(
      "AUREVO is discovering destinations for you..."
    );

    const response = await fetch(
      `/api/trips?trip_id=${encodeURIComponent(tripId)}`,
      {
        method: "POST",
      }
    );

    const data = await readResponse(response);

    applyPlanningResponse(data);
  }


  async function sendAction(
    action: string,
    payload: Record<string, unknown> = {},
    message = "Updating your journey..."
  ): Promise<boolean> {

    if (
      !trip ||
      !planning?.request_id ||
      loading
    ) {
      return false;
    }

    setLoading(true);
    setLoadingMessage(message);
    setError("");

    try {
      const response = await fetch(
        `/api/trips?trip_id=${encodeURIComponent(
          trip.id
        )}&operation=action`,
        {
          method: "POST",

          headers: {
            "Content-Type": "application/json",
          },

          body: JSON.stringify({
            action_id: crypto.randomUUID(),
            request_id: planning.request_id,
            input_revision: planning.input_revision,
            action,
            ...payload,
          }),
        }
      );

      const data = await readResponse(response);

      applyPlanningResponse(data);

      return true;

    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to update your journey."
      );

      return false;

    } finally {
      setLoading(false);
      setLoadingMessage("");
    }
  }


  async function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    if (loading) return;

    setError("");

    const totalBudget = Number(budget);
    const durationDays = Number(duration);

    if (
      !Number.isInteger(totalBudget) ||
      totalBudget <= 0 ||
      totalBudget > 2147483647
    ) {
      setError(
        "Please enter a valid travel budget."
      );

      return;
    }

    if (
      !Number.isInteger(durationDays) ||
      durationDays < 1 ||
      durationDays > 365
    ) {
      setError(
        "Trip duration must be between 1 and 365 days."
      );

      return;
    }

    // Update the same trip through the existing workflow.
    if (editing && trip && planning) {
      if (
        trip.budget === totalBudget &&
        trip.duration_days === durationDays
      ) {
        setEditing(false);
        return;
      }

      const success = await sendAction(
        "edit_trip_details",
        {
          updated_planning_input: {
            budget: totalBudget,
            duration_days: durationDays,
          },
        },
        "Updating your travel preferences..."
      );

      if (success) {
        setTrip({
          ...trip,
          budget: totalBudget,
          duration_days: durationDays,
        });
      }

      return;
    }

    setLoading(true);

    try {
      let activeTrip = trip;

      if (
        !activeTrip ||
        activeTrip.budget !== totalBudget ||
        activeTrip.duration_days !== durationDays
      ) {
        setLoadingMessage(
          "Saving your travel preferences..."
        );

        const response = await fetch(
          "/api/trips",
          {
            method: "POST",

            headers: {
              "Content-Type": "application/json",
            },

            body: JSON.stringify({
              budget: totalBudget,
              duration_days: durationDays,
            }),
          }
        );

        const data = await readResponse(response);

        if (typeof data?.id !== "string") {
          throw new Error(
            "Invalid trip response received."
          );
        }

        activeTrip = {
          id: data.id,
          budget: totalBudget,
          duration_days: durationDays,
        };

        setTrip(activeTrip);
      }

      window.history.replaceState(
        null,
        "",
        `/plan-trip?trip_id=${encodeURIComponent(
          activeTrip.id
        )}`
      );

      await generateDestinations(activeTrip.id);

    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to connect to the server."
      );

    } finally {
      setLoading(false);
      setLoadingMessage("");
    }
  }


  async function selectDestination(
    destination: Destination
  ) {
    const success = await sendAction(
      "select_destination",
      {
        selected_destination: {
          destination: destination.destination,
          country_code: destination.country_code,
          state: destination.state,
        },
      },
      `Selecting ${destination.destination}...`
    );
    if (success) setPreview(null);
  }


  async function exploreMore() {
    setShowHistory(true);
    await sendAction(
      "explore_more",
      {},
      "Discovering more destinations..."
    );
  }


  async function applyFilters() {
    const success = await sendAction(
      "refine_preferences",
      {
        preferences: {
          scope,
          interests,
        },
      },
      "Finding destinations matching your preferences..."
    );

    if (success) {
      setShowFilters(false);
    }
  }


  function toggleInterest(interest: Interest) {
    setInterests((previous) =>
      previous.includes(interest)
        ? previous.filter(
            (item) => item !== interest
          )
        : [...previous, interest]
    );
  }


  async function selectCustomDestination() {
    const destination = customDestination.trim();

    if (!destination) {
      setError(
        "Please enter a destination."
      );

      return;
    }

    const success = await sendAction(
      "select_custom_destination",
      {
        custom_destination: {
          destination,
        },
      },
      "Saving your preferred destination..."
    );
    if (success) setCustomPreview(null);
  }


  function editTripDetails() {
    if (!trip) return;

    setBudget(String(trip.budget));
    setDuration(String(trip.duration_days));
    setError("");
    setEditing(true);
  }


  const selectedName =
    planning?.selected_destination?.destination ??
    planning?.custom_destination?.destination;


  // Destination successfully selected.
  if (
    planning &&
    selectedName &&
    !editing
  ) {
    return (
      <section className="plan-trip-form">

        <div className="plan-form-heading">

          <p className="dashboard-eyebrow">
            YOUR DESTINATION IS SELECTED
          </p>

          <h2>{selectedName}</h2>

          <p>
            Your destination has been saved.
            Your journey is taking shape.
          </p>

        </div>

        {planning.custom_destination && !planning.selected_destination && (
          <div className="aurevo-preview-body" style={{ padding: 0 }}>
            <DestinationPhoto destination={{ destination: selectedName, country: "" }} />
            <div className="aurevo-budget-grid"><div><small>Your available budget</small><strong>{formatCurrency(trip?.budget ?? Number(budget))}</strong></div><div><small>Trip duration</small><strong>{trip?.duration_days ?? duration} days</strong></div></div>
            <h3>Destination assessment pending</h3>
            <p className="aurevo-muted">Your choice is saved, but its location and affordability have not yet been verified.</p>
          </div>
        )}
        {planning.selected_destination && (
          <div
            style={{
              border: "1px solid var(--border)",
              borderRadius: "16px",
              padding: "24px",
              background: "var(--background)",
            }}
          >

            <p className="dashboard-eyebrow">
              {
                planning.selected_destination.country
              }
            </p>

            <h3
              style={{
                color: "var(--primary)",
                fontSize: "26px",
                margin: "12px 0",
              }}
            >
              {formatCurrency(
                planning.selected_destination
                  .estimated_budget_inr
              )}
            </h3>

            <p>
              Preliminary estimated trip cost
            </p>

            <p
              style={{
                color: "var(--muted)",
                marginTop: "12px",
              }}
            >
              {trip?.duration_days} days
            </p>

          </div>
        )}

        <div
          style={{
            marginTop: "24px",
            color: "var(--muted)",
            fontSize: "14px",
            lineHeight: 1.8,
          }}
        >
          Next, AUREVO will need your departure
          city, travel dates and traveller count
          to assess destination feasibility.
          This step is not connected yet.
        </div>

        <div className="plan-form-actions">

          <Link
            href="/dashboard"
            className="plan-submit-button"
            style={{
              display: "block",
              textAlign: "center",
              textDecoration: "none",
            }}
          >
            Back to my journeys
          </Link>

        </div>

      </section>
    );
  }


  // Destination exploration screen.
  if (planning && trip && !editing) {

    const history =
      (planning.exploration.recommendation_history ?? [])
        .filter(
          (batch) =>
            batch.input_revision ===
            planning.input_revision
        );

    const allDestinations = [
      ...planning.recommendations,
      ...[...history].reverse().flatMap(
        (batch) => batch.recommendations
      ),
    ];
    const seen = new Set<string>();
    const uniqueDestinations = allDestinations.filter((destination) => {
      const key = JSON.stringify([
        destination.destination.trim().toLowerCase(),
        destination.country_code.toUpperCase(),
        (destination.state ?? "").trim().toLowerCase(),
      ]);
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
    const destinations = showHistory
      ? uniqueDestinations
      : planning.recommendations;

    const canAct =
      planning.workflow_status ===
        "waiting_for_user" &&
      planning.current_stage ===
        "destination_selection" &&
      Boolean(planning.request_id);

    const limitReached =
      planning.exploration.status ===
      "limit_reached";

    return (
      <section className="plan-trip-form aurevo-discovery">

        <div className="plan-form-heading">

          <p className="dashboard-eyebrow">
            CURATED FOR YOUR JOURNEY
          </p>

          <h2>Discover your next destination.</h2>

          <p>
            {formatCurrency(trip.budget)}
            {" · "}
            {trip.duration_days} days
          </p>

        </div>

        {error && (
          <div
            className="plan-form-error"
            role="alert"
          >
            {error}
          </div>
        )}

        <p
          style={{
            fontSize: "12px",
            color: "var(--muted)",
            lineHeight: 1.7,
            marginBottom: "20px",
          }}
        >
          Preliminary estimates for one traveller.
          Actual prices depend on departure city,
          travel dates and traveller count.
        </p>

        <div
          className="plan-duration-options"
          style={{ marginBottom: "24px" }}
        >

          <button
            type="button"
            className="plan-duration-option"
            disabled={loading || !canAct}
            onClick={() =>
              setShowFilters(!showFilters)
            }
          >
            Refine preferences
          </button>

          <button
            type="button"
            className="plan-duration-option"
            disabled={loading || !canAct}
            onClick={editTripDetails}
          >
            Edit trip details
          </button>

          <button
            type="button"
            className="plan-duration-option"
            disabled={loading}
            onClick={() =>
              setShowHistory(!showHistory)
            }
          >
            {showHistory
              ? "Latest recommendations"
              : "View all explored"}
          </button>

        </div>

        {showFilters && canAct && (
          <div
            style={{
              border: "1px solid var(--border)",
              borderRadius: "16px",
              padding: "20px",
              marginBottom: "24px",
            }}
          >

            <div className="plan-form-group">

              <label>Destination type</label>

              <div className="plan-duration-options">

                {scopeOptions.map((option) => (
                  <button
                    key={option.value}
                    type="button"
                    disabled={loading}
                    aria-pressed={
                      scope === option.value
                    }
                    className={
                      scope === option.value
                        ? "plan-duration-option selected"
                        : "plan-duration-option"
                    }
                    onClick={() =>
                      setScope(option.value)
                    }
                  >
                    {option.label}
                  </button>
                ))}

              </div>

            </div>

            <div className="plan-form-group">

              <label>What interests you?</label>

              <div className="plan-duration-options">

                {interestOptions.map((interest) => (
                  <button
                    key={interest}
                    type="button"
                    disabled={loading}
                    aria-pressed={
                      interests.includes(interest)
                    }
                    className={
                      interests.includes(interest)
                        ? "plan-duration-option selected"
                        : "plan-duration-option"
                    }
                    onClick={() =>
                      toggleInterest(interest)
                    }
                  >
                    {interest.charAt(0).toUpperCase() +
                      interest.slice(1)}
                  </button>
                ))}

              </div>

            </div>

            <button
              type="button"
              className="plan-submit-button"
              disabled={loading}
              onClick={applyFilters}
            >
              Apply preferences
            </button>

          </div>
        )}

        {destinations.length === 0 ? (
          <div className="plan-form-heading">

            <h2>No new destinations found.</h2>

            <p>
              Explore previous recommendations or
              adjust your travel preferences.
            </p>

          </div>
        ) : (
          <div className="aurevo-destination-grid">
            {destinations.map((destination, index) => (
              <article className="aurevo-destination-card" key={`${destination.country_code}-${destination.destination}-${index}`}>
                <DestinationPhoto destination={destination} />
                <div className="aurevo-card-body">
                  <p className="dashboard-eyebrow">{destination.trip_type.toUpperCase()} · {destination.duration_days} DAYS</p>
                  <h3>{destination.destination}</h3>
                  <p className="aurevo-muted">{[destination.state, destination.country].filter(Boolean).join(", ")}</p>
                  <p className="aurevo-price">{formatCurrency(destination.estimated_budget_inr)}</p>
                  <p className="aurevo-muted">Estimated trip cost</p>
                  <button type="button" className="plan-submit-button" disabled={loading || !canAct} onClick={() => { setError(""); setPreview(destination); }}>Explore destination →</button>
                </div>
              </article>
            ))}
          </div>
        )}

        <dialog ref={dialogRef} className="aurevo-preview" aria-labelledby="aurevo-preview-title" onCancel={event => { event.preventDefault(); if (!loading) { setPreview(null); setCustomPreview(null); } }} onClose={() => { setPreview(null); setCustomPreview(null); }}>
          {preview && <>
            <div className="aurevo-preview-hero">
              <DestinationPhoto destination={preview} />
              <button type="button" className="aurevo-close" aria-label="Close destination preview" disabled={loading} onClick={() => setPreview(null)}>×</button>
            </div>
            <div className="aurevo-preview-body">
              <p className="dashboard-eyebrow">AUREVO · CURATED FOR YOU</p>
              <h2 id="aurevo-preview-title">Discover {preview.destination}.</h2>
              <p className="aurevo-muted">{preview.country} · {preview.trip_type} · {preview.duration_days} days</p>
              <div className="aurevo-budget-grid">
                <div><small>Estimated trip cost</small><strong>{formatCurrency(preview.estimated_budget_inr)}</strong></div>
                <div><small>Remaining estimated budget</small><strong>{formatCurrency(trip.budget - preview.estimated_budget_inr)}</strong></div>
              </div>
              <progress className="aurevo-budget-meter" max={100} value={Math.min(100, Math.max(0, preview.estimated_budget_inr / trip.budget * 100))} aria-label="Estimated budget utilization" />
              <p className="aurevo-muted">{Math.round(preview.estimated_budget_inr / trip.budget * 100)}% of your budget · preliminary estimate for one traveller</p>
              <h3>Why AUREVO recommends this</h3><p className="aurevo-reason">{preview.reason}</p>
              <h3>Experiences awaiting you</h3>
              <div className="aurevo-experiences">{preview.highlights.map((highlight, i) => <div key={i}><span aria-hidden="true">✧</span>{highlight}</div>)}</div>
              {error && <div className="plan-form-error" role="alert">{error}</div>}
              <button type="button" className="plan-submit-button" disabled={loading || !canAct} onClick={() => void selectDestination(preview)}>{loading ? loadingMessage : `Choose ${preview.destination} & continue →`}</button>
              <button type="button" className="aurevo-back" disabled={loading} onClick={() => setPreview(null)}>← Explore other destinations</button>
              <p className="aurevo-muted">Actual prices depend on travel dates, departure city and traveller count.</p>
            </div>
          </>}
          {customPreview && <>
            <div className="aurevo-preview-hero">
              <DestinationPhoto destination={{ destination: customPreview, country: "" }} />
              <button type="button" className="aurevo-close" aria-label="Close custom destination preview" disabled={loading} onClick={() => setCustomPreview(null)}>×</button>
            </div>
            <div className="aurevo-preview-body">
              <p className="dashboard-eyebrow">AUREVO · YOUR PERSONAL CHOICE</p>
              <h2 id="aurevo-preview-title">Discover {customPreview}.</h2>
              <div className="aurevo-budget-grid"><div><small>Your available budget</small><strong>{formatCurrency(trip.budget)}</strong></div><div><small>Trip duration</small><strong>{trip.duration_days} days</strong></div></div>
              <h3>Make this journey yours</h3>
              <p className="aurevo-reason">Your destination is a personal choice, not an AI-verified recommendation. For a country or broad region, enter a specific city if you know where you want to go.</p>
              <h3>Budget assessment pending</h3>
              <p className="aurevo-muted">Estimated cost, experiences and feasibility require further assessment after your departure city, dates and traveller count are known.</p>
              {error && <div className="plan-form-error" role="alert">{error}</div>}
              <button type="button" className="plan-submit-button" disabled={loading || !canAct} onClick={() => void selectCustomDestination()}>{loading ? loadingMessage : `Choose ${customPreview} & continue →`}</button>
              <button type="button" className="aurevo-back" disabled={loading} onClick={() => setCustomPreview(null)}>← Edit my destination</button>
            </div>
          </>}
        </dialog>

        <div className="plan-form-actions">

          <button
            type="button"
            className="plan-submit-button"
            disabled={
              loading ||
              !canAct ||
              limitReached
            }
            onClick={exploreMore}
          >
            Explore More Destinations →
          </button>

          <button
            type="button"
            className="plan-duration-option"
            disabled={loading || !canAct}
            onClick={() =>
              setShowCustom(!showCustom)
            }
          >
            I have a destination in mind
          </button>

          {showCustom && canAct && (
            <div className="plan-form-group">

              <label htmlFor="custom-destination">
                Your preferred destination
              </label>

              <input
                id="custom-destination"
                type="text"
                maxLength={150}
                placeholder="e.g. Bali, Indonesia"
                value={customDestination}
                disabled={loading}
                onChange={(event) =>
                  setCustomDestination(
                    event.target.value
                  )
                }
              />

              <button
                type="button"
                className="plan-submit-button"
                disabled={
                  loading ||
                  !customDestination.trim()
                }
                onClick={() => { setError(""); setCustomPreview(customDestination.trim()); }}
              >
                Explore my destination →
              </button>

            </div>
          )}

          {loading && (
            <p
              role="status"
              aria-live="polite"
              style={{
                color: "var(--primary)",
                textAlign: "center",
                fontSize: "14px",
              }}
            >
              {loadingMessage}
            </p>
          )}

          <Link
            href="/dashboard"
            className="plan-cancel-link"
          >
            Back to my journeys
          </Link>

        </div>

      </section>
    );
  }


  // Initial planning form and edit trip form.
  return (
    <form
      className="plan-trip-form"
      onSubmit={handleSubmit}
    >

      <div className="plan-form-heading">

        <p className="dashboard-eyebrow">
          {editing
            ? "REFINE YOUR JOURNEY"
            : "YOUR NEXT ADVENTURE"}
        </p>

        <h2>
          {editing
            ? "Edit your trip details."
            : "You dream it. We plan it."}
        </h2>

        <p>
          Tell us your budget and available days.
          Let AUREVO discover the possibilities
          for your next journey.
        </p>

      </div>

      {error && (
        <div
          className="plan-form-error"
          role="alert"
        >
          {error}
        </div>
      )}

      <div className="plan-form-group">

        <label htmlFor="budget">
          Total travel budget
        </label>

        <div className="plan-budget-input">

          <span>₹</span>

          <input
            id="budget"
            type="number"
            placeholder="Enter your budget"
            min={1}
            max={2147483647}
            step={1}
            value={budget}
            onChange={(event) =>
              setBudget(event.target.value)
            }
            disabled={loading}
            required
          />

          <span>INR</span>

        </div>

        <div className="plan-duration-options">

          {budgetOptions.map((amount) => (
            <button
              key={amount}
              type="button"
              disabled={loading}
              aria-pressed={
                budget === String(amount)
              }
              className={
                budget === String(amount)
                  ? "plan-duration-option selected"
                  : "plan-duration-option"
              }
              onClick={() =>
                setBudget(String(amount))
              }
            >
              ₹{amount.toLocaleString("en-IN")}
            </button>
          ))}

        </div>

        <span>
          Include transportation, accommodation,
          food and activities in your total budget.
        </span>

      </div>

      <div className="plan-form-group">

        <label htmlFor="duration">
          How many days do you have?
        </label>

        <div className="plan-duration-input">

          <input
            id="duration"
            type="number"
            min={1}
            max={365}
            step={1}
            value={duration}
            onChange={(event) =>
              setDuration(event.target.value)
            }
            disabled={loading}
            required
          />

          <span>Days</span>

        </div>

        <div className="plan-duration-options">

          {durationOptions.map((days) => (
            <button
              key={days}
              type="button"
              disabled={loading}
              aria-pressed={
                duration === String(days)
              }
              className={
                duration === String(days)
                  ? "plan-duration-option selected"
                  : "plan-duration-option"
              }
              onClick={() =>
                setDuration(String(days))
              }
            >
              {days} days
            </button>
          ))}

        </div>

      </div>

      <div className="plan-form-actions">

        <button
          type="submit"
          className="plan-submit-button"
          disabled={loading}
        >
          {loading
            ? loadingMessage
            : editing
              ? "Update my journey →"
              : "Discover my journey →"}
        </button>

        {loading && (
          <p
            role="status"
            aria-live="polite"
            style={{
              textAlign: "center",
              color: "var(--muted)",
              fontSize: "13px",
              lineHeight: 1.7,
            }}
          >
            AUREVO is preparing your journey.
            This may take a moment.
          </p>
        )}

        {editing && (
          <button
            type="button"
            className="plan-duration-option"
            disabled={loading}
            onClick={() => {
              setEditing(false);
              setError("");
            }}
          >
            Cancel editing
          </button>
        )}

        <Link
          href="/dashboard"
          className="plan-cancel-link"
        >
          Back to my journeys
        </Link>

      </div>

    </form>
  );
}