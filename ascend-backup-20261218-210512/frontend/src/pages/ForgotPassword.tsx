import { useState, type FormEvent, type JSX } from "react";
import { Link } from "react-router-dom";

export default function ForgotPassword(): JSX.Element {
  const [email, setEmail] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setLoading(true);
    setError("");

    try {
      const csrf = await fetch("/auth/csrf", {
        credentials: "same-origin",
      });
      if (!csrf.ok) throw new Error("Could not start secure request.");

      const { csrf_token } = await csrf.json();

      const response = await fetch("/auth/forgot-password", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrf_token,
        },
        body: JSON.stringify({ email }),
      });

      if (!response.ok) throw new Error("Please try again.");
      setSubmitted(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-950 px-5 text-slate-100">
      <section className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900 p-8">
        <Link to="/login" className="text-sm text-slate-400 hover:text-white">
          ← Back to login
        </Link>

        <p className="mt-8 text-xs font-bold tracking-widest text-sky-400">
          ACCOUNT RECOVERY
        </p>
        <h1 className="mt-2 text-2xl font-bold">Forgot your password?</h1>

        {submitted ? (
          <>
            <p className="mt-5 text-sm leading-6 text-slate-400">
              If an eligible account exists for that email, a reset link
              will arrive shortly. Check your inbox.
            </p>
            <Link to="/login" className="mt-6 inline-block text-sky-400">
              Return to login →
            </Link>
          </>
        ) : (
          <form onSubmit={handleSubmit} className="mt-6 space-y-5">
            <p className="text-sm text-slate-400">
              Enter your account email and we'll send you a secure reset link.
            </p>
            <input
              type="email"
              required
              maxLength={255}
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full rounded-lg border border-slate-800 bg-slate-950 px-4 py-3 text-sm outline-none focus:border-violet-500"
            />
            {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
            <button
              disabled={loading || !email.trim()}
              className="w-full rounded-lg bg-sky-400 py-3 text-sm font-bold text-slate-950 disabled:opacity-50"
            >
              {loading ? "Sending..." : "Send reset link"}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}
