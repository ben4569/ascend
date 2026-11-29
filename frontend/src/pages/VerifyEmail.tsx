import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowLeft,
  Check,
  Mail,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Zap,
  ChevronRight,
} from "lucide-react";
import { useEffect, useState, type JSX } from "react";
import { Link, useSearchParams } from "react-router-dom";

type Status =
  | "checking"
  | "confirming"
  | "success"
  | "expired"
  | "invalid"
  | "used";

export default function VerifyEmail(): JSX.Element {
  const reduceMotion = useReducedMotion();
  const [searchParams] = useSearchParams();

  const [status, setStatus] = useState<Status>("checking");
  const [token, setToken] = useState("");
  const [email, setEmail] = useState("");
  const [resending, setResending] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [resendMessage, setResendMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const urlToken = searchParams.get("token") || "";
    const urlStatus = searchParams.get("status");
    const urlEmail = searchParams.get("email") || "";

    setEmail(urlEmail);

    if (urlToken) {
      setToken(urlToken);
      setStatus("confirming");

      // Remove the sensitive token from the visible URL.
      window.history.replaceState(
        window.history.state,
        "",
        window.location.pathname
      );
      return;
    }

    if (
      urlStatus === "success" ||
      urlStatus === "expired" ||
      urlStatus === "invalid" ||
      urlStatus === "used"
    ) {
      setStatus(urlStatus);
      return;
    }

    setStatus("checking");
  }, [searchParams]);

  // Automatically synchronize verification with the backend.
  useEffect(() => {
    if (status !== "checking" || !email.trim()) return;

    let stopped = false;
    let requestInProgress = false;

    async function checkVerification(): Promise<void> {
      if (
        stopped ||
        requestInProgress ||
        document.visibilityState !== "visible"
      ) {
        return;
      }

      requestInProgress = true;

      try {
        const response = await fetch("/auth/verification-status", {
          method: "GET",
          credentials: "same-origin",
          cache: "no-store",
          headers: {
            Accept: "application/json",
          },
        });

        if (!response.ok) return;

        const data: {
          pending: boolean;
          verified: boolean;
        } = await response.json();

        if (!stopped && data.pending && data.verified) {
          setStatus("success");
          setError("");
        }
      } catch {
        // A temporary network error should not interrupt the page.
      } finally {
        requestInProgress = false;
      }
    }

    void checkVerification();

    const interval = window.setInterval(
      checkVerification,
      5000
    );

    function handleVisibilityChange(): void {
      if (document.visibilityState === "visible") {
        void checkVerification();
      }
    }

    document.addEventListener(
      "visibilitychange",
      handleVisibilityChange
    );

    return () => {
      stopped = true;
      window.clearInterval(interval);
      document.removeEventListener(
        "visibilitychange",
        handleVisibilityChange
      );
    };
  }, [status, email]);

  async function getCsrfToken(): Promise<string> {
    const response = await fetch("/auth/csrf", {
      credentials: "same-origin",
      cache: "no-store",
    });

    if (!response.ok) {
      throw new Error("Unable to initialize a secure request.");
    }

    const data: { csrf_token: string } = await response.json();
    return data.csrf_token;
  }

  async function handleVerify(): Promise<void> {
    if (!token || verifying) return;

    setVerifying(true);
    setStatus("confirming");
    setError("");

    try {
      const csrfToken = await getCsrfToken();

      const response = await fetch("/auth/verify-email", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ token }),
      });

      const data: { error?: string; status?: string; message?: string } =
        await response.json();

      if (!response.ok) {
        if (
          data.error === "expired" ||
          data.error === "invalid" ||
          data.error === "used"
        ) {
          setStatus(data.error);
          setToken("");
          return;
        }

        throw new Error(data.error || "Verification failed.");
      }

      setToken("");
      setStatus("success");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Verification failed."
      );
      setStatus("confirming");
    } finally {
      setVerifying(false);
    }
  }

  async function handleResend(): Promise<void> {
    const normalizedEmail = email.trim().toLowerCase();

    if (!normalizedEmail || resending) return;

    setResending(true);
    setResendMessage("");
    setError("");

    try {
      const csrfToken = await getCsrfToken();

      const response = await fetch("/auth/resend-verification", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ email: normalizedEmail }),
      });

      const data: { error?: string; message?: string } =
        await response.json();

      if (!response.ok) {
        throw new Error(data.error || "Unable to resend verification email.");
      }

      setResendMessage(
        data.message ||
          "If an account exists with this email, a verification email has been sent."
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to resend verification email."
      );
    } finally {
      setResending(false);
    }
  }


  const content = {
    checking: {
      eyebrow: "SYSTEM // AWAITING CONFIRMATION",
      title: "Your journey is almost ready.",
      description: "A verification signal has been sent to your inbox. Confirm your identity to unlock the next stage.",
      label: "AWAITING VERIFICATION",
    },
    confirming: {
      eyebrow: "SYSTEM // IDENTITY CHECK",
      title: "Confirm your identity.",
      description: "One final check stands between you and your next level. Confirm your email to activate your account.",
      label: "AUTHENTICATION REQUIRED",
    },
    success: {
      eyebrow: "SYSTEM // QUEST COMPLETE",
      title: "IDENTITY CONFIRMED.",
      description: "Your account is verified. The first gate has opened. Your ascension is getting closer.",
      label: "EMAIL VERIFICATION COMPLETE",
    },
    expired: {
      eyebrow: "SYSTEM // SIGNAL LOST",
      title: "This link has expired.",
      description: "This verification link has passed its 30-minute limit. Request a fresh link to continue.",
      label: "VERIFICATION EXPIRED",
    },
    invalid: {
      eyebrow: "SYSTEM // INVALID SIGNAL",
      title: "This link isn't valid.",
      description: "The verification link may be incorrect or unavailable. Request a new one to continue.",
      label: "VERIFICATION FAILED",
    },
    used: {
      eyebrow: "SYSTEM // QUEST ALREADY CLEARED",
      title: "This link was already used.",
      description: "Verification links can only be used once. Your email may already be verified.",
      label: "LINK ALREADY CONSUMED",
    },
  }[status];

  const isSuccess = status === "success";
  const canResend =
    status === "checking" ||
    status === "expired" ||
    status === "invalid";

  const stages = [
    "ACCOUNT CREATED",
    "EMAIL VERIFIED",
    "ONBOARDING",
    "ASCENSION",
  ];

  return (
    <main className="relative isolate flex min-h-screen items-center justify-center overflow-hidden bg-[#030712] px-4 py-10 text-slate-100 sm:px-6">

      {/* Dark RPG atmosphere */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_50%_0%,rgba(124,58,237,0.19),transparent_48%),radial-gradient(ellipse_at_100%_80%,rgba(56,189,248,0.08),transparent_38%)]" />

      <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 opacity-[0.13] [background-image:linear-gradient(rgba(148,163,184,0.16)_1px,transparent_1px),linear-gradient(90deg,rgba(148,163,184,0.16)_1px,transparent_1px)] [background-size:42px_42px]" />

      {!reduceMotion && (
        <>
          <motion.div
            aria-hidden="true"
            className="pointer-events-none absolute -left-24 top-1/3 -z-10 h-72 w-72 rounded-full bg-violet-700/10 blur-[100px]"
            animate={{ x: [0, 35, 0], y: [0, -25, 0] }}
            transition={{ duration: 12, repeat: Infinity }}
          />
          <motion.div
            aria-hidden="true"
            className="pointer-events-none absolute -right-24 bottom-0 -z-10 h-80 w-80 rounded-full bg-sky-500/10 blur-[110px]"
            animate={{ x: [0, -30, 0], y: [0, 20, 0] }}
            transition={{ duration: 14, repeat: Infinity }}
          />
        </>
      )}

      <motion.div
        initial={reduceMotion ? false : { opacity: 0, y: 24, scale: 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.65, ease: "easeOut" }}
        className="relative z-10 w-full max-w-[470px]"
      >
        <header className="mb-7 text-center">
          <Link to="/" className="inline-flex items-center gap-2 text-sm font-black tracking-[0.34em] text-white hover:text-violet-200">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-violet-400/30 bg-violet-500/10 text-violet-300">
              <Zap className="h-4 w-4" />
            </span>
            ASCND
          </Link>
          <p className="mt-5 font-mono text-[9px] font-semibold tracking-[0.28em] text-violet-300/80">
            {content.eyebrow}
          </p>
        </header>

        <section className="relative overflow-hidden rounded-[26px] border border-violet-300/15 bg-[#080d1b]/90 p-6 shadow-[0_28px_100px_rgba(0,0,0,0.55),0_0_55px_rgba(109,40,217,0.10)] backdrop-blur-2xl sm:p-8">

          <div aria-hidden="true" className="pointer-events-none absolute inset-x-10 top-0 h-px bg-gradient-to-r from-transparent via-violet-300/70 to-transparent" />

          {/* Holographic emblem */}
          <div className="relative mx-auto mb-7 flex h-36 w-36 items-center justify-center">
            {!reduceMotion && (
              <>
                <motion.div
                  className="absolute inset-1 rounded-full border border-violet-400/25"
                  animate={{ rotate: 360 }}
                  transition={{ duration: 24, repeat: Infinity, ease: "linear" }}
                />
                <motion.div
                  className="absolute inset-4 rounded-full border border-dashed border-sky-300/25"
                  animate={{ rotate: -360 }}
                  transition={{ duration: 32, repeat: Infinity, ease: "linear" }}
                />
                <motion.div
                  className="absolute inset-0 rounded-full bg-violet-500/10 blur-2xl"
                  animate={{ scale: [0.8, 1.15, 0.8], opacity: [0.35, 0.75, 0.35] }}
                  transition={{ duration: 3.5, repeat: Infinity }}
                />
              </>
            )}

            <motion.div
              key={status}
              initial={reduceMotion ? false : { scale: 0.75, opacity: 0, rotate: -12 }}
              animate={{ scale: 1, opacity: 1, rotate: 0 }}
              transition={{ type: "spring", stiffness: 170, damping: 16 }}
              className={`relative flex h-[82px] w-[82px] items-center justify-center rounded-[25px] border ${
                isSuccess
                  ? "border-emerald-300/40 bg-emerald-400/10 text-emerald-300 shadow-[0_0_45px_rgba(16,185,129,0.2)]"
                  : "border-violet-300/30 bg-gradient-to-br from-violet-500/20 to-sky-500/10 text-violet-200 shadow-[0_0_45px_rgba(139,92,246,0.16)]"
              }`}
            >
              {isSuccess ? (
                <Check className="h-10 w-10" strokeWidth={2.5} />
              ) : status === "confirming" ? (
                <ShieldCheck className="h-10 w-10" />
              ) : (
                <Mail className="h-10 w-10" />
              )}

              {!reduceMotion && isSuccess && (
                <motion.div
                  className="absolute -inset-3 rounded-[30px] border border-emerald-300/40"
                  initial={{ scale: 0.7, opacity: 0.9 }}
                  animate={{ scale: 1.5, opacity: 0 }}
                  transition={{ duration: 1.2 }}
                />
              )}
            </motion.div>

            <Sparkles className="absolute right-2 top-5 h-4 w-4 text-violet-300" />
            <Sparkles className="absolute bottom-5 left-2 h-3 w-3 text-sky-300" />
          </div>

          <div className="text-center">
            <div className={`mx-auto inline-flex items-center gap-2 rounded-full border px-3 py-1.5 font-mono text-[9px] font-bold tracking-[0.16em] ${
              isSuccess
                ? "border-emerald-400/25 bg-emerald-400/[0.07] text-emerald-300"
                : "border-violet-400/20 bg-violet-400/[0.06] text-violet-200/80"
            }`}>
              <span className={`h-1.5 w-1.5 rounded-full ${isSuccess ? "bg-emerald-300" : "bg-violet-300 animate-pulse"}`} />
              {content.label}
            </div>

            <motion.h1
              key={status + "-title"}
              initial={reduceMotion ? false : { opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35 }}
              className="mt-5 text-[27px] font-black leading-tight tracking-[-0.04em] text-white sm:text-[32px]"
            >
              {content.title}
            </motion.h1>

            <p className="mx-auto mt-3 max-w-[350px] text-sm leading-6 text-slate-400">
              {content.description}
            </p>

            {email && (
              <p className="mt-4 break-all font-mono text-xs text-sky-300/90">
                {email}
              </p>
            )}
          </div>

          {/* RPG progression tracker */}
          <div className="mt-8 rounded-2xl border border-slate-700/50 bg-slate-950/55 p-4 sm:p-5">
            <div className="mb-4 flex items-center justify-between">
              <span className="font-mono text-[9px] font-bold tracking-[0.2em] text-slate-500">
                ASCENSION PROTOCOL
              </span>
              <span className="font-mono text-[9px] text-violet-300">
                {isSuccess ? "02 / 04" : "01 / 04"}
              </span>
            </div>

            <div className="relative grid grid-cols-4 gap-1">
              <div className="absolute left-[12.5%] right-[12.5%] top-[5px] h-px bg-slate-700" />
              <motion.div
                className="absolute left-[12.5%] top-[5px] h-px bg-gradient-to-r from-violet-400 to-sky-300"
                initial={{ width: "0%" }}
                animate={{ width: isSuccess ? "25%" : "0%" }}
                transition={{ duration: 0.8 }}
              />

              {stages.map((stage, index) => {
                const complete = index < (isSuccess ? 2 : 1);
                const current = index === (isSuccess ? 2 : 1);

                return (
                  <div key={stage} className="relative flex flex-col items-center gap-2 text-center">
                    <div className={`relative z-[1] flex h-[11px] w-[11px] items-center justify-center rounded-full border ${
                      complete
                        ? "border-violet-300 bg-violet-300 shadow-[0_0_12px_rgba(167,139,250,0.8)]"
                        : current
                          ? "border-sky-300 bg-[#080d1b] shadow-[0_0_12px_rgba(56,189,248,0.45)]"
                          : "border-slate-700 bg-slate-900"
                    }`}>
                      {complete && <span className="h-1 w-1 rounded-full bg-[#080d1b]" />}
                    </div>
                    <span className={`text-[7px] font-bold leading-3 tracking-[0.08em] sm:text-[8px] ${
                      complete ? "text-violet-200" : current ? "text-sky-200" : "text-slate-600"
                    }`}>
                      {stage}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {status === "confirming" && token && (
            <button
              type="button"
              onClick={handleVerify}
              disabled={verifying}
              className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl border border-violet-300/30 bg-gradient-to-r from-violet-600 to-indigo-500 px-4 py-3.5 text-xs font-black tracking-[0.13em] text-white shadow-[0_8px_30px_rgba(124,58,237,0.25)] transition hover:brightness-110 disabled:cursor-wait disabled:opacity-60"
            >
              {verifying ? <RefreshCw className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}
              {verifying ? "VERIFYING IDENTITY..." : "CONFIRM MY EMAIL"}
            </button>
          )}

          {canResend && (
            <div className="mt-6 space-y-3">
              <label htmlFor="verification-email" className="block text-left font-mono text-[9px] font-bold tracking-[0.16em] text-slate-500">
                YOUR ACCOUNT EMAIL
              </label>
              <input
                id="verification-email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="Enter your email address"
                className="w-full rounded-xl border border-slate-700/70 bg-[#030712]/80 px-4 py-3.5 text-sm text-slate-200 outline-none transition placeholder:text-slate-600 focus:border-violet-400/60 focus:ring-2 focus:ring-violet-500/10"
              />
              <button
                type="button"
                onClick={handleResend}
                disabled={!email.trim() || resending}
                className="flex w-full items-center justify-center gap-2 rounded-xl border border-violet-300/25 bg-violet-500/10 px-4 py-3.5 text-xs font-black tracking-[0.12em] text-violet-100 transition hover:border-violet-300/50 hover:bg-violet-500/20 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <RefreshCw className={`h-4 w-4 ${resending ? "animate-spin" : ""}`} />
                {resending ? "SENDING SIGNAL..." : "RESEND VERIFICATION LINK"}
              </button>
              {resendMessage && (
                <p role="status" className="text-center text-xs leading-5 text-emerald-300">
                  {resendMessage}
                </p>
              )}
            </div>
          )}

          {isSuccess && (
            <div className="mt-6 space-y-3">
              <button
                type="button"
                disabled
                title="Available when onboarding and secure sign-in are connected"
                className="flex w-full cursor-not-allowed items-center justify-center gap-2 rounded-xl border border-violet-300/30 bg-gradient-to-r from-violet-600/70 to-indigo-500/70 px-4 py-4 text-xs font-black tracking-[0.14em] text-white/90 opacity-80"
              >
                <Zap className="h-4 w-4" />
                BEGIN YOUR ASCENSION
                <ChevronRight className="h-4 w-4" />
              </button>

              <p className="text-center font-mono text-[9px] tracking-[0.08em] text-slate-600">
                NEXT PHASE // ONBOARDING IS BEING PREPARED
              </p>

              <Link
                to="/"
                className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-700/70 bg-slate-800/35 px-4 py-3.5 text-xs font-bold tracking-[0.12em] text-slate-300 transition hover:border-slate-500 hover:bg-slate-800/70 hover:text-white"
              >
                <ArrowLeft className="h-4 w-4" />
                RETURN TO ASCND
              </Link>
            </div>
          )}

          {status === "used" && (
            <Link
              to="/"
              className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl border border-slate-700 bg-slate-800/50 px-4 py-3.5 text-xs font-bold tracking-[0.12em] text-slate-200 transition hover:bg-slate-800"
            >
              <ArrowLeft className="h-4 w-4" />
              RETURN TO ASCND
            </Link>
          )}

          {error && (
            <p role="alert" className="mt-4 rounded-lg border border-red-500/20 bg-red-500/[0.06] px-3 py-2 text-xs leading-5 text-red-300">
              {error}
            </p>
          )}

          {!isSuccess && (
            <Link
              to="/signup"
              className="mt-6 inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500 transition-colors hover:text-violet-200"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              BACK TO SIGNUP
            </Link>
          )}

          <div className="mt-6 flex items-center justify-center gap-2 border-t border-slate-800/80 pt-4 font-mono text-[9px] tracking-[0.12em] text-slate-600">
            <ShieldCheck className="h-3.5 w-3.5 text-violet-400/70" />
            ENCRYPTED VERIFICATION // SECURE SESSION
          </div>
        </section>

        <p className="mt-5 text-center font-mono text-[9px] tracking-[0.12em] text-slate-700">
          SYSTEM NOTICE // VERIFICATION LINKS EXPIRE AFTER 30 MINUTES
        </p>
      </motion.div>
    </main>
  );

}
