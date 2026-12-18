import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight, Eye, EyeOff, ShieldCheck } from "lucide-react";
import { useState, type FormEvent, type JSX } from "react";
import { Link, useNavigate } from "react-router-dom";

type LoginResponse = {
  error?: string;
  message?: string;
  redirect_to?: string;
};

export default function Login(): JSX.Element {
  const reduceMotion = useReducedMotion();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ): Promise<void> {
    event.preventDefault();

    if (loading) return;

    setLoading(true);
    setError("");

    try {
      const csrfResponse = await fetch("/auth/csrf", {
        method: "GET",
        credentials: "same-origin",
        cache: "no-store",
      });

      if (!csrfResponse.ok) {
        throw new Error("Unable to initialize secure login.");
      }

      const csrfData: { csrf_token: string } =
        await csrfResponse.json();

      const response = await fetch("/auth/login", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
          "X-CSRFToken": csrfData.csrf_token,
        },
        credentials: "same-origin",
        body: JSON.stringify({
          email: email.trim(),
          password,
        }),
      });

      const data: LoginResponse = await response.json();

      if (!response.ok) {
        throw new Error(
          data.error || "Unable to sign in. Check your credentials."
        );
      }

      navigate(
        data.redirect_to === "/dashboard"
          ? "/dashboard"
          : "/onboarding",
        { replace: true }
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Something went wrong. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }

  function handleSocial(
    provider: "google" | "apple" | "facebook"
  ): void {
    window.location.href = `/auth/${provider}`;
  }

  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden bg-slate-950 px-5 py-8">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-grid opacity-50"
      />

      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-1/2 top-[-240px] h-[520px] w-[720px] -translate-x-1/2 rounded-full bg-violet-600/10 blur-[130px]"
      />

      <div
        aria-hidden="true"
        className="pointer-events-none absolute bottom-[-260px] left-1/2 h-[420px] w-[650px] -translate-x-1/2 rounded-full bg-cyan-500/8 blur-[130px]"
      />

      <motion.div
        initial={reduceMotion ? undefined : { opacity: 0, y: 16 }}
        animate={reduceMotion ? undefined : { opacity: 1, y: 0 }}
        transition={{ duration: 0.4, ease: "easeOut" }}
        className="relative z-10 w-full max-w-[410px]"
      >
        <div className="mb-6 text-center">
          <Link
            to="/"
            className="inline-flex text-sm font-extrabold tracking-[0.22em] text-slate-100 transition-colors hover:text-violet-300"
          >
            ASCEND
          </Link>

          <p className="mt-5 text-[10px] font-bold uppercase tracking-[0.25em] text-violet-400">
            Welcome back
          </p>

          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-50 sm:text-[28px]">
            Continue your ascent.
          </h1>

          <p className="mt-2 text-sm text-slate-500">
            Sign in and pick up where you left off.
          </p>
        </div>

        <div className="rounded-2xl border border-slate-800/80 bg-slate-900/65 p-5 shadow-[0_24px_80px_rgba(0,0,0,0.35)] backdrop-blur-xl sm:p-6">
          <form onSubmit={handleSubmit} className="space-y-4">
            {error && (
              <div
                role="alert"
                className="rounded-lg border border-red-500/20 bg-red-500/10 px-3.5 py-3 text-sm leading-5 text-red-300"
              >
                {error}
              </div>
            )}

            <div>
              <label
                htmlFor="login-email"
                className="mb-1.5 block text-xs font-semibold text-slate-300"
              >
                Email
              </label>

              <input
                id="login-email"
                name="email"
                type="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                autoComplete="email"
                autoCapitalize="none"
                spellCheck={false}
                placeholder="you@example.com"
                className="w-full rounded-lg border border-slate-800 bg-slate-950/70 px-3.5 py-3 text-sm text-slate-100 outline-none transition-all placeholder:text-slate-600 focus:border-violet-500/60 focus:ring-2 focus:ring-violet-500/10"
              />
            </div>

            <div>
              <label
                htmlFor="login-password"
                className="mb-1.5 block text-xs font-semibold text-slate-300"
              >
                Password
              </label>

              <div className="relative">
                <input
                  id="login-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  className="w-full rounded-lg border border-slate-800 bg-slate-950/70 px-3.5 py-3 pr-11 text-sm text-slate-100 outline-none transition-all placeholder:text-slate-600 focus:border-violet-500/60 focus:ring-2 focus:ring-violet-500/10"
                />

                <button
                  type="button"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-slate-500 transition-colors hover:text-slate-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-500"
                >
                  {showPassword
                    ? <EyeOff className="h-4 w-4" />
                    : <Eye className="h-4 w-4" />}
                </button>
              </div>
              <div className="mt-2 flex justify-end">
                <Link to="/forgot-password" className="text-xs font-semibold text-sky-400 hover:text-sky-300">
                  Forgot password?
                </Link>
              </div>
            </div>

            <motion.button
              type="submit"
              disabled={!email.trim() || !password || loading}
              whileHover={
                reduceMotion || loading
                  ? undefined
                  : { y: -1 }
              }
              whileTap={
                reduceMotion || loading
                  ? undefined
                  : { scale: 0.985 }
              }
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-violet-500 px-4 py-3 text-sm font-bold text-white shadow-lg shadow-violet-500/15 transition-all hover:bg-violet-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500 disabled:shadow-none"
            >
              {loading ? "Signing in..." : "Sign in"}
              {!loading && <ArrowRight className="h-4 w-4" />}
            </motion.button>
          </form>

          <div className="my-5 flex items-center gap-3">
            <div className="h-px flex-1 bg-slate-800" />
            <span className="text-[10px] font-medium uppercase tracking-[0.16em] text-slate-600">
              or continue with
            </span>
            <div className="h-px flex-1 bg-slate-800" />
          </div>

          <div className="flex justify-center gap-2.5">
            <SocialButton
              label="Continue with Google"
              onClick={() => handleSocial("google")}
            >
              <span className="text-base font-bold text-slate-100">G</span>
            </SocialButton>

            <SocialButton
              label="Continue with Apple"
              onClick={() => handleSocial("apple")}
            >
              <span className="text-lg leading-none text-slate-100"></span>
            </SocialButton>

            <SocialButton
              label="Continue with Facebook"
              onClick={() => handleSocial("facebook")}
            >
              <span className="text-base font-bold text-slate-100">f</span>
            </SocialButton>
          </div>

          <p className="mt-5 text-center text-xs text-slate-500">
            Don't have an account?{" "}
            <Link
              to="/signup"
              className="font-semibold text-violet-400 transition hover:text-violet-300"
            >
              Create account
            </Link>
          </p>

          <div className="mt-4 flex items-center justify-center gap-1.5 text-[10px] text-slate-600">
            <ShieldCheck className="h-3 w-3" />
            <span>Secure sign in</span>
          </div>
        </div>
      </motion.div>
    </main>
  );
}

function SocialButton({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: () => void;
  children: JSX.Element;
}): JSX.Element {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className="flex h-11 w-14 items-center justify-center rounded-lg border border-slate-800 bg-slate-950/60 transition hover:border-slate-600 hover:bg-slate-800/70"
    >
      {children}
    </button>
  );
}
