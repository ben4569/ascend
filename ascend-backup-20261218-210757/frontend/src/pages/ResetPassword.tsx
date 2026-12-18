import { useState, type FormEvent, type JSX } from "react";
import { Link, useSearchParams } from "react-router-dom";

export default function ResetPassword(): JSX.Element {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [show, setShow] = useState(false);
  const [success, setSuccess] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");

    if (!token) {
      setError("This reset link is invalid. Request another one.");
      return;
    }
    if (password !== confirm) {
      setError("Your passwords do not match.");
      return;
    }
    if (password.length < 15) {
      setError("Password must be at least 15 characters.");
      return;
    }

    setLoading(true);
    try {
      const csrf = await fetch("/auth/csrf", {
        credentials: "same-origin",
      });
      if (!csrf.ok) throw new Error("Could not start secure request.");

      const { csrf_token } = await csrf.json();

      const response = await fetch("/auth/reset-password", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrf_token,
        },
        body: JSON.stringify({ token, password }),
      });

      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Password reset failed.");

      setSuccess(true);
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
          SECURE ACCOUNT ACCESS
        </p>
        <h1 className="mt-2 text-2xl font-bold">Set a new password</h1>

        {success ? (
          <>
            <p className="mt-5 text-sm leading-6 text-slate-300">
              Your password has been reset successfully.
              You can now sign in with your new password.
            </p>
            <Link to="/login" className="mt-6 inline-block text-sky-400">
              Go to login →
            </Link>
          </>
        ) : (
          <form onSubmit={handleSubmit} className="mt-6 space-y-5">
            <div>
              <label htmlFor="new-password" className="mb-2 block text-xs text-slate-300">
                New password
              </label>
              <input
                id="new-password"
                type={show ? "text" : "password"}
                required
                minLength={15}
                maxLength={128}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 15 characters"
                className="w-full rounded-lg border border-slate-800 bg-slate-950 px-4 py-3 text-sm outline-none focus:border-violet-500"
              />
            </div>

            <div>
              <label htmlFor="confirm-password" className="mb-2 block text-xs text-slate-300">
                Confirm password
              </label>
              <input
                id="confirm-password"
                type={show ? "text" : "password"}
                required
                minLength={15}
                maxLength={128}
                autoComplete="new-password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                className="w-full rounded-lg border border-slate-800 bg-slate-950 px-4 py-3 text-sm outline-none focus:border-violet-500"
              />
            </div>

            <label className="flex items-center gap-2 text-xs text-slate-400">
              <input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} />
              Show password
            </label>

            {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}

            <button
              disabled={loading || !password || !confirm}
              className="w-full rounded-lg bg-sky-400 py-3 text-sm font-bold text-slate-950 disabled:opacity-50"
            >
              {loading ? "Updating..." : "Update password"}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}
