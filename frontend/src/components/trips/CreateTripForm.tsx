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
  "beaches" | "mountains" | "adventure" | "nature" | "heritage" | "luxury";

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

function formatTravelDate(value: string | null | undefined) {
  if (!value) {
    return "Not selected";
  }

  const date = new Date(`${value}T00:00:00Z`);

  if (Number.isNaN(date.getTime())) {
    return "Not selected";
  }

  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
}

type CityLocation = {
  geoname_id: number;
  city: string;
  state: string | null;
  country: string;
  country_code: string;
};

type TravelDetails = {
  departure_geoname_id?: number | null;
  departure_city: string | null;
  departure_country_code: string | null;
  start_date: string | null;
  end_date: string | null;
  travellers: number | null;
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
  travel_details?: TravelDetails | null;
  message: string;
  destination_feasibility?: { status: string } | null;
  exploration: {
    status: string;
    generation_count: number;
    preferences: Preferences;
    recommendation_history: DestinationBatch[];
  };
};

const budgetOptions = [10000, 25000, 50000, 100000];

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
function DestinationPhoto({
  destination,
}: {
  destination: Pick<Destination, "destination" | "country"> & { country_code?: string | null };
}) {
  const [photo, setPhoto] = useState<{ url: string; page: string } | null>(
    null,
  );
  useEffect(() => {
    const controller = new AbortController();
    setPhoto(null);
    const params = new URLSearchParams({
      action: "query",
      generator: "search",
      gsrsearch: `${destination.destination} ${destination.country}`,
      gsrnamespace: "0",
      gsrlimit: "1",
      prop: "pageimages|info",
      inprop: "url",
      piprop: "thumbnail",
      pithumbsize: "1200",
      format: "json",
      origin: "*",
    });
    fetch(`https://en.wikipedia.org/w/api.php?${params}`, {
      signal: controller.signal,
    })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        const page = Object.values(data?.query?.pages ?? {})[0] as
          { thumbnail?: { source: string }; fullurl?: string } | undefined;
        if (
          !controller.signal.aborted &&
          page?.thumbnail?.source &&
          page.fullurl
        )
          setPhoto({ url: page.thumbnail.source, page: page.fullurl });
      })
      .catch(() => {});
    return () => controller.abort();
  }, [destination.destination, destination.country]);
  return (
    <div className="aurevo-photo">
      {photo && (
        <>
          <img src={photo.url} alt="" onError={() => setPhoto(null)} />
          <a
            className="aurevo-photo-credit"
            href={photo.page}
            target="_blank"
            rel="noreferrer"
          >
            Image source · Wikipedia ↗
          </a>
        </>
      )}
      <div className="aurevo-photo-title">
        <span><JourneyFlag code={destination.country_code} /> {destination.country}</span>
        <strong>{destination.destination}</strong>
      </div>
    </div>
  );
}

function JourneyFlag({ code }: { code?: string | null }) {
  return code && /^[A-Z]{2}$/i.test(code) ? (
    <span className={`fi fi-${code.toLowerCase()}`} aria-hidden="true" style={{ marginRight: 6, borderRadius: 2 }} />
  ) : null;
}

function countryName(code?: string | null) {
  return code ? new Intl.DisplayNames(["en"], { type: "region" }).of(code) ?? code : "";
}

export default function CreateTripForm() {
  const router = useRouter();

  const [budget, setBudget] = useState("");
  const [duration, setDuration] = useState("5");

  const [departureCity, setDepartureCity] = useState("");

  const [selectedCity, setSelectedCity] = useState<CityLocation | null>(null);
  const [citySuggestions, setCitySuggestions] = useState<CityLocation[]>([]);
  const [citySearchLoading, setCitySearchLoading] = useState(false);
  const [citySearchError, setCitySearchError] = useState("");
  const [startDate, setStartDate] = useState("");
  const [travellers, setTravellers] = useState("1");

  const [loading, setLoading] = useState(false);
  const [loadingMessage, setLoadingMessage] = useState("");
  const [error, setError] = useState("");

  const [trip, setTrip] = useState<SavedTrip | null>(null);

  const [planning, setPlanning] = useState<PlanningResponse | null>(null);

  useEffect(() => {
    const details = planning?.travel_details;

    setDepartureCity(details?.departure_city ?? "");
    setSelectedCity(null);
    setStartDate(details?.start_date ?? "");
    setTravellers(String(details?.travellers ?? 1));
  }, [planning]);

  const [editing, setEditing] = useState(false);
  const [preview, setPreview] = useState<Destination | null>(null);
  const [customPreview, setCustomPreview] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = dialogRef.current;
    if ((preview || customPreview) && dialog && !dialog.open)
      dialog.showModal();
    if (!preview && !customPreview && dialog?.open) dialog.close();
  }, [preview, customPreview]);

  const [showFilters, setShowFilters] = useState(false);

  const [showCustom, setShowCustom] = useState(false);

  const [showHistory, setShowHistory] = useState(true);

  const [customDestination, setCustomDestination] = useState("");

  const [scope, setScope] = useState<Scope>("both");

  const [interests, setInterests] = useState<Interest[]>([]);

  // Search only while the user is entering travel details.
  useEffect(() => {
    const query = departureCity.trim();
    setCitySuggestions([]);
    setCitySearchError("");
    setCitySearchLoading(false);

    if (planning?.current_stage !== "travel_details" ||
        planning.workflow_status !== "waiting_for_user" ||
        query.length < 2 || selectedCity) return;

    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setCitySearchLoading(true);
      try {
        const response = await fetch(
          `/api/locations/search?q=${encodeURIComponent(query)}`,
          { signal: controller.signal, cache: "no-store" },
        );
        if (controller.signal.aborted) return;
        if (response.status === 401) {
          router.replace("/login");
          return;
        }
        if (!response.ok) throw new Error("City search is temporarily unavailable.");
        const data: CityLocation[] = await response.json();
        if (controller.signal.aborted) return;
        if (!Array.isArray(data)) throw new Error("Invalid location response.");
        setCitySuggestions(data);
        if (!data.length) setCitySearchError("No matching cities found.");
      } catch (err) {
        if (!controller.signal.aborted) {
          setCitySearchError(err instanceof Error ? err.message : "Unable to search cities.");
        }
      } finally {
        if (!controller.signal.aborted) setCitySearchLoading(false);
      }
    }, 400);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [departureCity, selectedCity, planning, router]);

  function selectDepartureCity(location: CityLocation) {
    setSelectedCity(location);
    setDepartureCity(location.city);
    setCitySuggestions([]);
    setCitySearchError("");
    setError("");
  }

  async function readResponse(response: Response) {
    const data = await response.json().catch(() => null);

    if (response.status === 401) {
      router.replace("/login");

      throw new Error("Please log in to continue.");
    }

    if (!response.ok) {
      throw new Error(
        typeof data?.detail === "string"
          ? data.detail
          : "Unable to complete your request.",
      );
    }

    return data;
  }

  function applyPlanningResponse(data: PlanningResponse) {
    if (
      !data ||
      typeof data.trip_id !== "string" ||
      !Array.isArray(data.recommendations) ||
      !data.exploration
    ) {
      throw new Error("Invalid planning response received.");
    }

    setPlanning(data);

    setScope(data.exploration.preferences.scope);

    setInterests(data.exploration.preferences.interests);

    setEditing(false);

    if (data.exploration.status === "limit_reached") {
      setError("The destination exploration limit has been reached.");
    }
  }

  // Restore an existing journey using its URL.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);

    const tripId = params.get("trip_id");

    if (!tripId) return;

    let cancelled = false;

    async function restoreTrip() {
      setLoading(true);
      setLoadingMessage("Restoring your saved journey...");

      try {
        const tripsResponse = await fetch("/api/trips", { cache: "no-store" });

        if (tripsResponse.status === 401) {
          router.replace("/login");
          return;
        }

        if (!tripsResponse.ok) {
          throw new Error("Unable to retrieve your journeys.");
        }

        const trips: SavedTrip[] = await tripsResponse.json();

        const savedTrip = trips.find((item) => item.id === tripId);

        if (!savedTrip) {
          throw new Error("Trip not found.");
        }

        if (cancelled) return;

        setTrip(savedTrip);
        setBudget(String(savedTrip.budget));
        setDuration(String(savedTrip.duration_days));

        const response = await fetch(
          `/api/trips?trip_id=${encodeURIComponent(savedTrip.id)}`,
          { cache: "no-store" },
        );

        if (response.status === 401) {
          router.replace("/login");
          return;
        }

        if (response.status === 404) {
          return;
        }

        if (!response.ok) {
          throw new Error("Unable to restore destination planning.");
        }

        const data: PlanningResponse = await response.json();

        if (cancelled) return;

        setPlanning(data);

        setScope(data.exploration.preferences.scope);

        setInterests(data.exploration.preferences.interests);
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to restore your journey.",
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

  async function generateDestinations(tripId: string) {
    setLoadingMessage("AUREVO is discovering destinations for you...");

    const response = await fetch(
      `/api/trips?trip_id=${encodeURIComponent(tripId)}`,
      {
        method: "POST",
      },
    );

    const data = await readResponse(response);

    applyPlanningResponse(data);
  }

  async function sendAction(
    action: string,
    payload: Record<string, unknown> = {},
    message = "Updating your journey...",
  ): Promise<boolean> {
    if (!trip || !planning?.request_id || loading) {
      return false;
    }

    setLoading(true);
    setLoadingMessage(message);
    setError("");

    try {
      const response = await fetch(
        `/api/trips?trip_id=${encodeURIComponent(trip.id)}&operation=action`,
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
        },
      );

      const data = await readResponse(response);

      applyPlanningResponse(data);

      return true;
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to update your journey.",
      );

      return false;
    } finally {
      setLoading(false);
      setLoadingMessage("");
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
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
      setError("Please enter a valid travel budget.");

      return;
    }

    if (
      !Number.isInteger(durationDays) ||
      durationDays < 1 ||
      durationDays > 365
    ) {
      setError("Trip duration must be between 1 and 365 days.");

      return;
    }

    // Update the same trip through the existing workflow.
    if (editing && trip && planning) {
      if (trip.budget === totalBudget && trip.duration_days === durationDays) {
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
        "Updating your travel preferences...",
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
        setLoadingMessage("Saving your travel preferences...");

        const response = await fetch("/api/trips", {
          method: "POST",

          headers: {
            "Content-Type": "application/json",
          },

          body: JSON.stringify({
            budget: totalBudget,
            duration_days: durationDays,
          }),
        });

        const data = await readResponse(response);

        if (typeof data?.id !== "string") {
          throw new Error("Invalid trip response received.");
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
        `/plan-trip?trip_id=${encodeURIComponent(activeTrip.id)}`,
      );

      await generateDestinations(activeTrip.id);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to connect to the server.",
      );
    } finally {
      setLoading(false);
      setLoadingMessage("");
    }
  }

  async function selectDestination(destination: Destination) {
    const success = await sendAction(
      "select_destination",
      {
        selected_destination: {
          destination: destination.destination,
          country_code: destination.country_code,
          state: destination.state,
        },
      },
      `Selecting ${destination.destination}...`,
    );
    if (success) setPreview(null);
  }

  async function exploreMore() {
    setShowHistory(true);
    await sendAction("explore_more", {}, "Discovering more destinations...");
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
      "Finding destinations matching your preferences...",
    );

    if (success) {
      setShowFilters(false);
    }
  }

  function toggleInterest(interest: Interest) {
    setInterests((previous) =>
      previous.includes(interest)
        ? previous.filter((item) => item !== interest)
        : [...previous, interest],
    );
  }

  async function selectCustomDestination() {
    const destination = customDestination.trim();

    if (!destination) {
      setError("Please enter a destination.");

      return;
    }

    const success = await sendAction(
      "select_custom_destination",
      {
        custom_destination: {
          destination,
        },
      },
      "Saving your preferred destination...",
    );
    if (success) setCustomPreview(null);
  }

  async function submitTravelDetails(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (
      loading ||
      !trip ||
      !planning?.request_id ||
      planning.current_stage !== "travel_details" ||
      planning.workflow_status !== "waiting_for_user"
    ) {
      return;
    }

    setError("");

    const city = departureCity.trim();

    const travellerCount = Number(travellers);

    if (!city) {
      setError("Please enter your departure city.");
      return;
    }

    if (!selectedCity || selectedCity.city.trim() !== city) {
      setError("Please select your departure city from the search suggestions.");
      return;
    }

    if (!startDate || startDate < minimumTravelDate) {
      setError("Please select a valid travel date.");
      return;
    }

    if (!Number.isSafeInteger(travellerCount) || travellerCount < 1) {
      setError("Please enter a valid number of travellers.");
      return;
    }

    setLoading(true);

    setLoadingMessage("AUREVO is assessing your destination...");

    try {
      const response = await fetch(
        `/api/trips?trip_id=${encodeURIComponent(
          trip.id,
        )}&operation=travel-details`,
        {
          method: "POST",

          headers: {
            "Content-Type": "application/json",
          },

          body: JSON.stringify({
            request_id: planning.request_id,
            input_revision: planning.input_revision,
            departure_city: city,
            departure_country_code: selectedCity.country_code,
            departure_geoname_id: selectedCity.geoname_id,
            start_date: startDate,
            travellers: travellerCount,
          }),
        },
      );

      const data = await readResponse(response);

      applyPlanningResponse(data);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to assess your destination. Please try again.",
      );
    } finally {
      setLoading(false);
      setLoadingMessage("");
    }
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

  const tripDuration = trip?.duration_days ?? Number(duration);

  const today = new Date();

  const minimumTravelDate = [
    today.getFullYear(),
    String(today.getMonth() + 1).padStart(2, "0"),
    String(today.getDate()).padStart(2, "0"),
  ].join("-");

  const endDate = (() => {
    if (!startDate || !Number.isInteger(tripDuration) || tripDuration < 1) {
      return "";
    }

    const date = new Date(`${startDate}T00:00:00Z`);

    if (Number.isNaN(date.getTime())) {
      return "";
    }

    date.setUTCDate(date.getUTCDate() + tripDuration - 1);
    return date.toISOString().slice(0, 10);
  })();

  const canSubmitTravelDetails =
    planning?.workflow_status === "waiting_for_user" &&
    planning?.current_stage === "travel_details" &&
    Boolean(planning?.request_id);

  const totalTripBudget = trip?.budget ?? Number(budget);
  const travellerCount = Number(travellers);
  const validTravellerCount =
    Number.isSafeInteger(travellerCount) && travellerCount > 0;
  const budgetPerTraveller = validTravellerCount
    ? totalTripBudget / travellerCount
    : null;

  // Premium AI Travel Concierge workspace.
  if (planning && selectedName && !editing) {
    const hasSavedDetails = Boolean(planning.travel_details?.start_date);

    const destinationCode = planning.selected_destination?.country_code ?? planning.custom_destination?.country_code;
    const originCode = selectedCity?.country_code ?? (!canSubmitTravelDetails ? planning.travel_details?.departure_country_code : null);
    const originName = selectedCity?.city ?? (!canSubmitTravelDetails ? planning.travel_details?.departure_city : null);
    const destinationCountry = planning.selected_destination?.country ?? countryName(destinationCode);
    const feasible = planning.destination_feasibility?.status === "preliminarily_feasible";
    const activeStep = canSubmitTravelDetails ? 1 : feasible ? 3 : hasSavedDetails ? 2 : 1;
    const routeSummary = (
      <div className="av-route-summary">
        <div><small>FROM</small><strong><JourneyFlag code={originCode} />{originName ?? "Select departure"}</strong><span>{[selectedCity?.state, countryName(originCode)].filter(Boolean).join(", ")}</span></div>
        <span className="av-route-arrow" aria-hidden="true">→</span>
        <div><small>TO</small><strong><JourneyFlag code={destinationCode} />{selectedName}</strong><span>{[planning.selected_destination?.state ?? planning.custom_destination?.state, destinationCountry].filter(Boolean).join(", ")}</span></div>
      </div>
    );

    const planningSteps = [
      "Destination",
      "Travel details",
      "Feasibility",
      "Transport",
      "Hotels",
      "Itinerary",
    ];

    return (
      <section className="aurevo-planning-workspace">
        {/* Journey progress */}

        <nav
          className="aurevo-planning-progress"
          aria-label="Journey planning progress"
        >
          {planningSteps.map((stage, index) => (
            <div
              key={stage}
              className={`aurevo-progress-step ${
                index < activeStep
                  ? "completed"
                  : index === activeStep
                    ? "active"
                    : "pending"
              }`}
              aria-current={index === activeStep ? "step" : undefined}
            >
              <span className="aurevo-progress-number">
                {index < activeStep ? "\u2713" : index + 1}
              </span>

              <span className="aurevo-progress-label">{stage}</span>
            </div>
          ))}
        </nav>

        <div className="aurevo-workspace-grid">
          {/* Editorial journey sidebar */}

          <aside className="aurevo-journey-sidebar">
            <div className="aurevo-sidebar-heading">
              <p className="dashboard-eyebrow">YOUR SELECTED JOURNEY</p>
            </div>

            <DestinationPhoto
              destination={{
                destination: selectedName,
                country: destinationCountry,
                country_code: destinationCode,
              }}
            />

            <div className="aurevo-sidebar-body">
              {routeSummary}
              <div className="aurevo-sidebar-budget">
                <span>Total trip budget</span>

                <strong>{formatCurrency(totalTripBudget)}</strong>

                <p>Your complete budget for this journey.</p>
              </div>

              <div className="aurevo-sidebar-facts">
                <div>
                  <span>Duration</span>
                  <strong>{tripDuration} days</strong>
                </div>

                <div>
                  <span>Travellers</span>
                  <strong>{validTravellerCount ? travellerCount : "—"}</strong>
                </div>
              </div>

              <div className="aurevo-per-traveller">
                <span>Budget per traveller</span>

                <strong>
                  {budgetPerTraveller !== null
                    ? formatCurrency(Math.round(budgetPerTraveller))
                    : "—"}
                </strong>
              </div>

              {startDate && endDate && (
                <div className="aurevo-sidebar-dates">
                  <span>Travel dates</span>

                  <strong>
                    {formatTravelDate(startDate)}
                    {" — "}
                    {formatTravelDate(endDate)}
                  </strong>
                </div>
              )}

              {/* AI Concierge guidance */}

              <div className="aurevo-intelligence">
                <div className="aurevo-intelligence-heading">
                  <span className="aurevo-intelligence-icon" aria-hidden="true">
                    ✦
                  </span>

                  <div>
                    <strong>AUREVO Intelligence</strong>
                    <small>Your AI travel concierge</small>
                  </div>
                </div>

                <p>
                  {canSubmitTravelDetails
                    ? "Your departure location, travel dates and traveller count help us assess your journey before exploring transportation and accommodation."
                    : "Your journey information will guide the next stages of personalized travel planning."}
                </p>
              </div>
            </div>
          </aside>

          {/* Main planning panel */}

          <div className="plan-trip-form aurevo-travel-details">
            <div className="plan-form-heading">
              <p className="dashboard-eyebrow">YOUR PERSONALIZED JOURNEY</p>

              <h2>
                {canSubmitTravelDetails
                  ? "Your journey starts here."
                  : "Your journey assessment."}
              </h2>

              <p>
                {canSubmitTravelDetails
                  ? `Personalize your trip to ${selectedName} with a few essential details.`
                  : `Continue planning your personalized journey to ${selectedName}.`}
              </p>
            </div>

            {error && (
              <div className="plan-form-error" role="alert">
                {error}
              </div>
            )}

            {canSubmitTravelDetails ? (
              <form
                className="aurevo-details-form"
                onSubmit={submitTravelDetails}
              >
                {/* Departure location */}

                <div className="aurevo-form-section">
                  <div className="aurevo-section-heading">
                    <span>01</span>

                    <div>
                      <h3>Departure location</h3>
                      <p>Where will your journey begin?</p>
                    </div>
                  </div>

                <div className="plan-form-group">
                  <label htmlFor="departure-city">Departure city</label>

                  <input
                    id="departure-city"
                    type="text"
                    placeholder="Search your departure city"
                    value={departureCity}
                    disabled={loading}
                    autoComplete="off"
                    maxLength={100}
                    required
                    onChange={(event) => {
                      setDepartureCity(event.target.value);
                      setSelectedCity(null);
                      setCitySuggestions([]);
                      setCitySearchError("");
                      setError("");
                    }}
                  />

                  {/* City search loading */}
                  {citySearchLoading && (
                    <p className="aurevo-field-hint" role="status">
                      Searching cities...
                    </p>
                  )}

                  {/* City search suggestions */}
                  {!selectedCity && citySuggestions.length > 0 && (
                    <div
                      aria-label="Matching cities"
                      style={{
                        border: "1px solid var(--border)",
                        borderRadius: "12px",
                        maxHeight: "280px",
                        overflowY: "auto",
                      }}
                    >
                      {citySuggestions.map((location) => (
                        <button
                          key={location.geoname_id}
                          type="button"
                          disabled={loading}
                          onClick={() => selectDepartureCity(location)}
                          style={{
                            display: "flex",
                            alignItems: "center",
                            gap: "14px",
                            width: "100%",
                            padding: "12px 16px",
                            textAlign: "left",
                            background: "transparent",
                            border: "none",
                            borderBottom: "1px solid var(--border)",
                            color: "var(--primary)",
                            cursor: "pointer",
                          }}
                        >
                          {/* Country flag */}
                          <span
                            className={`fi fi-${location.country_code.toLowerCase()}`}
                            style={{
                              width: "32px",
                              height: "24px",
                              flexShrink: 0,
                              borderRadius: "4px",
                              backgroundSize: "contain",
                              backgroundRepeat: "no-repeat",
                              backgroundPosition: "center",
                            }}
                            aria-hidden="true"
                          />

                          {/* City information */}
                          <div style={{ flex: 1 }}>
                            <strong>{location.city}</strong>

                            <div
                              style={{
                                fontSize: "13px",
                                color: "var(--muted)",
                                marginTop: "4px",
                              }}
                            >
                              {[location.state, location.country]
                                .filter(Boolean)
                                .join(", ")}
                            </div>
                          </div>
                        </button>
                      ))}
                    </div>
                  )}

                  {/* City search error */}
                  {citySearchError && (
                    <p className="aurevo-field-hint" role="status">
                      {citySearchError}
                    </p>
                  )}

                  {/* Selected departure city */}
                  {selectedCity && (
                    <div
                      className="aurevo-field-hint"
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "10px",
                        color: "var(--primary)",
                        marginTop: "8px",
                      }}
                    >
                      <span aria-hidden="true">✓</span>

                      <span
                        className={`fi fi-${selectedCity.country_code.toLowerCase()}`}
                        style={{
                          width: "24px",
                          height: "18px",
                          flexShrink: 0,
                          borderRadius: "3px",
                          backgroundSize: "contain",
                          backgroundRepeat: "no-repeat",
                          backgroundPosition: "center",
                        }}
                        aria-hidden="true"
                      />

                      <span>
                        {[selectedCity.city, selectedCity.state, selectedCity.country]
                          .filter(Boolean)
                          .join(", ")}
                      </span>
                    </div>
                  )}
                </div>
                </div>
                
                {/* Travel dates */}

                <div className="aurevo-form-section">
                  <div className="aurevo-section-heading">
                    <span>02</span>

                    <div>
                      <h3>Travel dates</h3>
                      <p>Choose when your adventure begins.</p>
                    </div>
                  </div>

                  <div className="aurevo-field-grid">
                    <div className="plan-form-group">
                      <label htmlFor="travel-start">Departure date</label>

                      <input
                        id="travel-start"
                        type="date"
                        min={minimumTravelDate}
                        value={startDate}
                        disabled={loading}
                        required
                        onChange={(event) => setStartDate(event.target.value)}
                      />
                    </div>

                    <div className="plan-form-group">
                      <label htmlFor="travel-end">Return date</label>

                      <input
                        id="travel-end"
                        className="aurevo-readonly-field"
                        type="text"
                        value={
                          endDate
                            ? formatTravelDate(endDate)
                            : "Calculated automatically"
                        }
                        readOnly
                      />
                    </div>
                  </div>

                  <p className="aurevo-field-hint">
                    {tripDuration} days · Your return date is calculated
                    automatically.
                  </p>
                </div>

                {/* Travellers */}

                <div className="aurevo-form-section">
                  <div className="aurevo-section-heading">
                    <span>03</span>

                    <div>
                      <h3>Travel companions</h3>
                      <p>Who is joining your adventure?</p>
                    </div>
                  </div>

                  <div className="aurevo-traveller-row">
                    <div>
                      <label htmlFor="traveller-count">Travellers</label>

                      <p>Include yourself in the total.</p>
                    </div>

                    <div className="aurevo-traveller-counter">
                      <button
                        type="button"
                        aria-label="Remove traveller"
                        disabled={
                          loading || !validTravellerCount || travellerCount <= 1
                        }
                        onClick={() =>
                          setTravellers((previous) =>
                            String(Math.max(1, Number(previous) - 1)),
                          )
                        }
                      >
                        −
                      </button>

                      <input
                        id="traveller-count"
                        type="number"
                        min={1}
                        step={1}
                        value={travellers}
                        disabled={loading}
                        required
                        onChange={(event) => setTravellers(event.target.value)}
                      />

                      <button
                        type="button"
                        aria-label="Add traveller"
                        disabled={loading}
                        onClick={() =>
                          setTravellers((previous) => {
                            const count = Number(previous);

                            return String(
                              Number.isSafeInteger(count) && count > 0
                                ? count + 1
                                : 1,
                            );
                          })
                        }
                      >
                        +
                      </button>
                    </div>
                  </div>
                </div>

                {/* Assessment action */}

                <div className="aurevo-concierge-actions">
                  <button
                    type="submit"
                    className="plan-submit-button aurevo-assess-button"
                    disabled={loading}
                  >
                    <span aria-hidden="true">✦</span>

                    <span>
                      {loading ? loadingMessage : "Assess my journey"}
                    </span>

                    {!loading && <span aria-hidden="true">→</span>}
                  </button>

                  <p
                    className="aurevo-action-caption"
                    role={loading ? "status" : undefined}
                    aria-live="polite"
                  >
                    {loading
                      ? "Evaluating your destination and estimated affordability."
                      : "Preliminary AI-powered assessment. No booking commitment."}
                  </p>
                </div>
              </form>
            ) : (
              <div className="av-assessment">
                {hasSavedDetails && <p className="av-saved">✓ Travel details saved</p>}
                {routeSummary}
                <div className="av-facts">
                  <div><small>Total budget</small><strong>{formatCurrency(totalTripBudget)}</strong></div>
                  <div><small>Duration</small><strong>{tripDuration} days</strong></div>
                  <div><small>Travellers</small><strong>{planning.travel_details?.travellers ?? "—"}</strong></div>
                </div>
                <p className="av-dates">Travel dates · {formatTravelDate(planning.travel_details?.start_date)} — {formatTravelDate(planning.travel_details?.end_date)}</p>
                <div className="aurevo-assessment-note">
                  <strong>✦ AI Feasibility Assessment</strong>
                  <p className="av-status">{feasible ? "Preliminarily feasible" : planning.destination_feasibility ? "Review required" : "Assessment pending"}</p>
                  <p>{planning.message || "Your journey is being prepared."}</p>
                  <p>Transportation, accommodation and itinerary are not confirmed.</p>
                </div>
              </div>
            )}

            <Link href="/dashboard" className="aurevo-workspace-back">
              ← Back to my journeys
            </Link>
          </div>
        </div>
      </section>
    );
  }

  // Destination exploration screen.
  if (planning && trip && !editing) {
    const history = (planning.exploration.recommendation_history ?? []).filter(
      (batch) => batch.input_revision === planning.input_revision,
    );

    const allDestinations = [
      ...planning.recommendations,
      ...[...history].reverse().flatMap((batch) => batch.recommendations),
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
      planning.workflow_status === "waiting_for_user" &&
      planning.current_stage === "destination_selection" &&
      Boolean(planning.request_id);

    const limitReached = planning.exploration.status === "limit_reached";

    return (
      <section className="plan-trip-form aurevo-discovery">
        <div className="plan-form-heading">
          <p className="dashboard-eyebrow">CURATED FOR YOUR JOURNEY</p>

          <h2>Discover your next destination.</h2>

          <p>
            {formatCurrency(trip.budget)}
            {" · "}
            {trip.duration_days} days
          </p>
        </div>

        {error && (
          <div className="plan-form-error" role="alert">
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
          Preliminary estimates for one traveller. Actual prices depend on
          departure city, travel dates and traveller count.
        </p>

        <div className="plan-duration-options" style={{ marginBottom: "24px" }}>
          <button
            type="button"
            className="plan-duration-option"
            disabled={loading || !canAct}
            onClick={() => setShowFilters(!showFilters)}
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
            onClick={() => setShowHistory(!showHistory)}
          >
            {showHistory ? "Latest recommendations" : "View all explored"}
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
                    aria-pressed={scope === option.value}
                    className={
                      scope === option.value
                        ? "plan-duration-option selected"
                        : "plan-duration-option"
                    }
                    onClick={() => setScope(option.value)}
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
                    aria-pressed={interests.includes(interest)}
                    className={
                      interests.includes(interest)
                        ? "plan-duration-option selected"
                        : "plan-duration-option"
                    }
                    onClick={() => toggleInterest(interest)}
                  >
                    {interest.charAt(0).toUpperCase() + interest.slice(1)}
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
              Explore previous recommendations or adjust your travel
              preferences.
            </p>
          </div>
        ) : (
          <div className="aurevo-destination-grid">
            {destinations.map((destination, index) => (
              <article
                className="aurevo-destination-card"
                key={`${destination.country_code}-${destination.destination}-${index}`}
              >
                <DestinationPhoto destination={destination} />
                <div className="aurevo-card-body">
                  <p className="dashboard-eyebrow">
                    {destination.trip_type.toUpperCase()} ·{" "}
                    {destination.duration_days} DAYS
                  </p>
                  <h3>{destination.destination}</h3>
                  <p className="aurevo-muted">
                    {[destination.state, destination.country]
                      .filter(Boolean)
                      .join(", ")}
                  </p>
                  <p className="aurevo-price">
                    {formatCurrency(destination.estimated_budget_inr)}
                  </p>
                  <p className="aurevo-muted">Estimated trip cost</p>
                  <button
                    type="button"
                    className="plan-submit-button"
                    disabled={loading || !canAct}
                    onClick={() => {
                      setError("");
                      setPreview(destination);
                    }}
                  >
                    Explore destination →
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}

        <dialog
          ref={dialogRef}
          className="aurevo-preview"
          aria-labelledby="aurevo-preview-title"
          onCancel={(event) => {
            event.preventDefault();
            if (!loading) {
              setPreview(null);
              setCustomPreview(null);
            }
          }}
          onClose={() => {
            setPreview(null);
            setCustomPreview(null);
          }}
        >
          {preview && (
            <>
              <div className="aurevo-preview-hero">
                <DestinationPhoto destination={preview} />
                <button
                  type="button"
                  className="aurevo-close"
                  aria-label="Close destination preview"
                  disabled={loading}
                  onClick={() => setPreview(null)}
                >
                  ×
                </button>
              </div>
              <div className="aurevo-preview-body">
                <p className="dashboard-eyebrow">AUREVO · CURATED FOR YOU</p>
                <h2 id="aurevo-preview-title">
                  Discover {preview.destination}.
                </h2>
                <p className="aurevo-muted">
                  {preview.country} · {preview.trip_type} ·{" "}
                  {preview.duration_days} days
                </p>
                <div className="aurevo-budget-grid">
                  <div>
                    <small>Estimated trip cost</small>
                    <strong>
                      {formatCurrency(preview.estimated_budget_inr)}
                    </strong>
                  </div>
                  <div>
                    <small>Remaining estimated budget</small>
                    <strong>
                      {formatCurrency(
                        trip.budget - preview.estimated_budget_inr,
                      )}
                    </strong>
                  </div>
                </div>
                <progress
                  className="aurevo-budget-meter"
                  max={100}
                  value={Math.min(
                    100,
                    Math.max(
                      0,
                      (preview.estimated_budget_inr / trip.budget) * 100,
                    ),
                  )}
                  aria-label="Estimated budget utilization"
                />
                <p className="aurevo-muted">
                  {Math.round(
                    (preview.estimated_budget_inr / trip.budget) * 100,
                  )}
                  % of your budget · preliminary estimate for one traveller
                </p>
                <h3>Why AUREVO recommends this</h3>
                <p className="aurevo-reason">{preview.reason}</p>
                <h3>Experiences awaiting you</h3>
                <div className="aurevo-experiences">
                  {preview.highlights.map((highlight, i) => (
                    <div key={i}>
                      <span aria-hidden="true">✧</span>
                      {highlight}
                    </div>
                  ))}
                </div>
                {error && (
                  <div className="plan-form-error" role="alert">
                    {error}
                  </div>
                )}
                <button
                  type="button"
                  className="plan-submit-button"
                  disabled={loading || !canAct}
                  onClick={() => void selectDestination(preview)}
                >
                  {loading
                    ? loadingMessage
                    : `Choose ${preview.destination} & continue →`}
                </button>
                <button
                  type="button"
                  className="aurevo-back"
                  disabled={loading}
                  onClick={() => setPreview(null)}
                >
                  ← Explore other destinations
                </button>
                <p className="aurevo-muted">
                  Actual prices depend on travel dates, departure city and
                  traveller count.
                </p>
              </div>
            </>
          )}
          {customPreview && (
            <>
              <div className="aurevo-preview-hero">
                <DestinationPhoto
                  destination={{ destination: customPreview, country: "" }}
                />
                <button
                  type="button"
                  className="aurevo-close"
                  aria-label="Close custom destination preview"
                  disabled={loading}
                  onClick={() => setCustomPreview(null)}
                >
                  ×
                </button>
              </div>
              <div className="aurevo-preview-body">
                <p className="dashboard-eyebrow">
                  AUREVO · YOUR PERSONAL CHOICE
                </p>
                <h2 id="aurevo-preview-title">Discover {customPreview}.</h2>
                <div className="aurevo-budget-grid">
                  <div>
                    <small>Your available budget</small>
                    <strong>{formatCurrency(trip.budget)}</strong>
                  </div>
                  <div>
                    <small>Trip duration</small>
                    <strong>{trip.duration_days} days</strong>
                  </div>
                </div>
                <h3>Make this journey yours</h3>
                <p className="aurevo-reason">
                  Your destination is a personal choice, not an AI-verified
                  recommendation. For a country or broad region, enter a
                  specific city if you know where you want to go.
                </p>
                <h3>Budget assessment pending</h3>
                <p className="aurevo-muted">
                  Estimated cost, experiences and feasibility require further
                  assessment after your departure city, dates and traveller
                  count are known.
                </p>
                {error && (
                  <div className="plan-form-error" role="alert">
                    {error}
                  </div>
                )}
                <button
                  type="button"
                  className="plan-submit-button"
                  disabled={loading || !canAct}
                  onClick={() => void selectCustomDestination()}
                >
                  {loading
                    ? loadingMessage
                    : `Choose ${customPreview} & continue →`}
                </button>
                <button
                  type="button"
                  className="aurevo-back"
                  disabled={loading}
                  onClick={() => setCustomPreview(null)}
                >
                  ← Edit my destination
                </button>
              </div>
            </>
          )}
        </dialog>

        <div className="plan-form-actions">
          <button
            type="button"
            className="plan-submit-button"
            disabled={loading || !canAct || limitReached}
            onClick={exploreMore}
          >
            Explore More Destinations →
          </button>

          <button
            type="button"
            className="plan-duration-option"
            disabled={loading || !canAct}
            onClick={() => setShowCustom(!showCustom)}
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
                onChange={(event) => setCustomDestination(event.target.value)}
              />

              <button
                type="button"
                className="plan-submit-button"
                disabled={loading || !customDestination.trim()}
                onClick={() => {
                  setError("");
                  setCustomPreview(customDestination.trim());
                }}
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

          <Link href="/dashboard" className="plan-cancel-link">
            Back to my journeys
          </Link>
        </div>
      </section>
    );
  }

  // Initial planning form and edit trip form.
  return (
    <form className="plan-trip-form" onSubmit={handleSubmit}>
      <div className="plan-form-heading">
        <p className="dashboard-eyebrow">
          {editing ? "REFINE YOUR JOURNEY" : "YOUR NEXT ADVENTURE"}
        </p>

        <h2>
          {editing ? "Edit your trip details." : "You dream it. We plan it."}
        </h2>

        <p>
          Tell us your budget and available days. Let AUREVO discover the
          possibilities for your next journey.
        </p>
      </div>

      {error && (
        <div className="plan-form-error" role="alert">
          {error}
        </div>
      )}

      <div className="plan-form-group">
        <label htmlFor="budget">Total travel budget</label>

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
            onChange={(event) => setBudget(event.target.value)}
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
              aria-pressed={budget === String(amount)}
              className={
                budget === String(amount)
                  ? "plan-duration-option selected"
                  : "plan-duration-option"
              }
              onClick={() => setBudget(String(amount))}
            >
              ₹{amount.toLocaleString("en-IN")}
            </button>
          ))}
        </div>

        <span>
          Include transportation, accommodation, food and activities in your
          total budget.
        </span>
      </div>

      <div className="plan-form-group">
        <label htmlFor="duration">How many days do you have?</label>

        <div className="plan-duration-input">
          <input
            id="duration"
            type="number"
            min={1}
            max={365}
            step={1}
            value={duration}
            onChange={(event) => setDuration(event.target.value)}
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
              aria-pressed={duration === String(days)}
              className={
                duration === String(days)
                  ? "plan-duration-option selected"
                  : "plan-duration-option"
              }
              onClick={() => setDuration(String(days))}
            >
              {days} days
            </button>
          ))}
        </div>
      </div>

      <div className="plan-form-actions">
        <button type="submit" className="plan-submit-button" disabled={loading}>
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
            AUREVO is preparing your journey. This may take a moment.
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

        <Link href="/dashboard" className="plan-cancel-link">
          Back to my journeys
        </Link>
      </div>
    </form>
  );
}
