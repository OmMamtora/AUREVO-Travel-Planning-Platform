
"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";

export default function CreateTripForm() {
  const router = useRouter();

  const [budget, setBudget] = useState("");
  const [duration, setDuration] = useState("5");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const budgetOptions = [
    10000,
    25000,
    50000,
    100000,
  ];

  const durationOptions = [3, 5, 7, 10, 14];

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
      setError("Please enter a valid travel budget.");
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

    setLoading(true);

    try {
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

      const data = await response.json().catch(
        () => null
      );

      if (response.status === 401) {
        router.replace("/login");
        return;
      }

      if (!response.ok) {
        const message =
          typeof data?.detail === "string"
            ? data.detail
            : "Unable to save your travel preferences.";

        setError(message);
        return;
      }

      router.replace("/dashboard");
      router.refresh();

    } catch {
      setError(
        "Unable to connect to the server. Please try again."
      );

    } finally {
      setLoading(false);
    }
  }

  return (
    <form
      className="plan-trip-form"
      onSubmit={handleSubmit}
    >
      <div className="plan-form-heading">

        <p className="dashboard-eyebrow">
          YOUR NEXT ADVENTURE
        </p>

        <h2>You dream it. We plan it.</h2>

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

      {/* Travel Budget */}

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

      {/* Travel Duration */}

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
            ? "Saving your preferences..."
            : "Discover my journey →"}
        </button>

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
