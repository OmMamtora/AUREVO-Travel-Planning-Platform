"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

type AuthFormProps = {
  mode: "login" | "register";
};

type ApiError = {
  detail?: string | Array<{ msg?: string }>;
};

export default function AuthForm({ mode }: AuthFormProps) {
  const router = useRouter();
  const isRegister = mode === "register";

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  function getErrorMessage(data: ApiError): string {
    if (typeof data.detail === "string") {
      return data.detail;
    }

    if (Array.isArray(data.detail) && data.detail.length > 0) {
      return data.detail
        .map((item) => item.msg)
        .filter(Boolean)
        .join(", ");
    }

    return "Something went wrong. Please try again.";
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");

    if (isRegister && name.trim().length < 2) {
      setError("Please enter your name (at least 2 characters).");
      return;
    }

    if (password.length < 8) {
      setError("Password must contain at least 8 characters.");
      return;
    }

    setLoading(true);

    try {
      const endpoint = isRegister
        ? "/api/auth/register"
        : "/api/auth/login";

      const payload = isRegister
        ? { name: name.trim(), email: email.trim(), password }
        : { email: email.trim(), password };

      const response = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });

      const data = await response.json();

      if (!response.ok) {
        setError(getErrorMessage(data));
        return;
      }

      if (isRegister) {
        router.push("/login?registered=true");
      } else {
        // router.push("/");
        // router.refresh();
        router.replace("/dashboard");
        router.refresh();
      }
    } catch {
      setError("Unable to connect. Please check your internet or server.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-visual">
        <Link href="/" className="auth-brand">
          AUREVO<span>.</span>
        </Link>

        <div className="auth-visual-content">
          <span className="auth-eyebrow">TRAVEL BEYOND ORDINARY</span>

          <h1>
            The world is
            <br />
            waiting for <em>you.</em>
          </h1>

          <p>
            Discover extraordinary places and create journeys
            that feel entirely your own.
          </p>
        </div>

        <span className="auth-image-caption">
          Find your next unforgettable journey.
        </span>
      </section>

      <section className="auth-form-section">
        <div className="auth-form-container">
          <Link href="/" className="auth-mobile-brand">
            AUREVO<span>.</span>
          </Link>

          <span className="auth-eyebrow">
            {isRegister ? "YOUR JOURNEY STARTS HERE" : "WELCOME BACK"}
          </span>

          <h2>
            {isRegister ? "Create your account." : "Welcome back."}
          </h2>

          <p className="auth-description">
            {isRegister
              ? "Join AUREVO and start discovering your world."
              : "Sign in to continue planning your next adventure."}
          </p>

          {isRegister && (
            <div className="auth-success-message">
              Create your personal travel account to get started.
            </div>
          )}

          <form className="auth-form" onSubmit={handleSubmit}>
            {isRegister && (
              <div className="auth-field">
                <label htmlFor="name">Full name</label>
                <input
                  id="name"
                  type="text"
                  placeholder="Enter your full name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  autoComplete="name"
                  minLength={2}
                  maxLength={100}
                  required
                />
              </div>
            )}

            <div className="auth-field">
              <label htmlFor="email">Email address</label>
              <input
                id="email"
                type="email"
                placeholder="you@example.com"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                autoComplete="email"
                required
              />
            </div>

            <div className="auth-field">
              <label htmlFor="password">Password</label>

              <div className="auth-password-wrap">
                <input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  placeholder="Enter your password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete={
                    isRegister ? "new-password" : "current-password"
                  }
                  minLength={8}
                  maxLength={128}
                  required
                />

                <button
                  type="button"
                  className="auth-password-toggle"
                  onClick={() => setShowPassword((previous) => !previous)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>
            </div>

            {error && (
              <div className="auth-error" role="alert">
                {error}
              </div>
            )}

            <button
              type="submit"
              className="auth-submit-button"
              disabled={loading}
            >
              {loading
                ? "Please wait..."
                : isRegister
                  ? "Create account"
                  : "Sign in"}

              {!loading && <span aria-hidden="true">↗</span>}
            </button>
          </form>

          <p className="auth-switch">
            {isRegister ? "Already have an account?" : "New to AUREVO?"}{" "}
            <Link href={isRegister ? "/login" : "/register"}>
              {isRegister ? "Sign in" : "Create an account"}
            </Link>
          </p>

          <Link href="/" className="auth-back-link">
            ← Back to AUREVO
          </Link>
        </div>
      </section>
    </main>
  );
}