import { useEffect, useState, type JSX } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Clock3,
  Loader2,
  ShieldCheck,
  UserRound,
  BriefcaseBusiness,
} from "lucide-react";

type Answers = {
  display_name: string;
  age_range: string;
  country: string;
  life_stage: string;
  current_level: string;
  available_time_minutes: number | "";
};

const initialAnswers: Answers = {
  display_name: "",
  age_range: "",
  country: "",
  life_stage: "",
  current_level: "",
  available_time_minutes: "",
};

const inputClass =
  "w-full rounded-xl border border-slate-700/70 bg-slate-950/80 px-4 py-3.5 text-sm text-slate-100 outline-none transition placeholder:text-slate-600 focus:border-sky-400/60 focus:ring-2 focus:ring-sky-500/10";

const labelClass =
  "mb-2 block font-mono text-[10px] font-bold tracking-[0.16em] text-slate-400";

const steps = [
  { label: "IDENTITY", title: "Let's get to know you.", icon: UserRound },
  { label: "YOUR SITUATION", title: "Tell us about your day-to-day.", icon: BriefcaseBusiness },
  { label: "REVIEW", title: "Your profile is ready.", icon: ShieldCheck },
];

export default function Onboarding(): JSX.Element {
  const navigate = useNavigate();
  const [answers, setAnswers] = useState<Answers>(initialAnswers);
  const [step, setStep] = useState(1);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function csrf(): Promise<string> {
    const response = await fetch("/auth/csrf", {
      credentials: "same-origin",
      cache: "no-store",
    });
    if (!response.ok) throw new Error("Could not initialize a secure request.");
    const data = await response.json();
    return data.csrf_token;
  }

  useEffect(() => {
    let cancelled = false;

    async function load(): Promise<void> {
      try {
        const response = await fetch("/onboarding/progress", {
          credentials: "same-origin",
          cache: "no-store",
        });

        if (response.status === 401) {
          navigate("/login", { replace: true });
          return;
        }
        if (!response.ok) throw new Error("Could not load your profile.");

        const data = await response.json();
        if (cancelled) return;

        if (data.is_completed) {
          navigate("/dashboard", { replace: true });
          return;
        }

        setAnswers({ ...initialAnswers, ...(data.answers || {}) });
        setStep(Math.min(3, Math.max(1, data.current_step || 1)));
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Something went wrong.");
        }
      } finally {
        if (!cancelled) setLoaded(true);
      }
    }

    void load();
    return () => { cancelled = true; };
  }, [navigate]);

  async function save(stepToSave: number, markComplete: boolean): Promise<void> {
    const fields = stepToSave === 1
      ? {
          display_name: answers.display_name,
          age_range: answers.age_range,
          country: answers.country,
        }
      : {
          life_stage: answers.life_stage,
          current_level: answers.current_level,
          available_time_minutes: answers.available_time_minutes,
        };

    const response = await fetch("/onboarding/progress", {
      method: "PUT",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": await csrf(),
      },
      body: JSON.stringify({
        step: stepToSave,
        answers: fields,
        mark_complete: markComplete,
      }),
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.message || data.error || "Could not save your profile.");
    }

    if (markComplete) {
    }
  }

  function update<K extends keyof Answers>(key: K, value: Answers[K]): void {
    setAnswers((previous) => ({ ...previous, [key]: value }));
    setError("");
  }

  function validate(): string | null {
    if (step === 1) {
      if (!answers.display_name.trim()) return "Please enter your display name.";
      if (!answers.age_range) return "Please select your age range.";
      if (!answers.country.trim()) return "Please enter your country.";
    }

    if (step === 2) {
      if (!answers.life_stage) return "Please select your current life stage.";
      if (!answers.current_level) return "Please select your current experience level.";
      if (!answers.available_time_minutes) return "Please select your daily time availability.";
    }

    return null;
  }

  async function continueStep(): Promise<void> {
    if (busy) return;

    if (step < 3) {
      const validation = validate();
      if (validation) {
        setError(validation);
        return;
      }

      try {
        setBusy(true);
        await save(step, true);
        setStep((previous) => previous + 1);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not save your profile.");
      } finally {
        setBusy(false);
      }
      return;
    }

    try {
      setBusy(true);

      const response = await fetch("/onboarding/complete", {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": await csrf() },
      });
      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.message || data.error || "Could not complete onboarding.");
      }

      navigate(data.redirect_to || "/dashboard", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not complete onboarding.");
    } finally {
      setBusy(false);
    }
  }

  if (!loaded) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#030712] text-slate-300">
        <Loader2 className="mr-3 h-4 w-4 animate-spin text-sky-400" />
        <span className="font-mono text-xs tracking-widest">LOADING PROFILE...</span>
      </main>
    );
  }

  const active = steps[step - 1];
  const Icon = active.icon;

  return (
    <main className="min-h-screen bg-[#030712] px-4 py-8 text-white sm:px-6 sm:py-12">
      <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(ellipse_at_top,rgba(56,189,248,0.09),transparent_45%),radial-gradient(ellipse_at_bottom_right,rgba(139,92,246,0.08),transparent_40%)]" />

      <div className="relative mx-auto max-w-2xl">
        <header className="mb-8 flex items-center justify-between">
          <div>
            <div className="text-lg font-black tracking-[0.2em]">
              ASC<span className="text-sky-400">ND</span>
            </div>
            <p className="mt-1 font-mono text-[9px] tracking-[0.2em] text-slate-600">
              SYSTEM INITIALIZED // PROFILE SETUP
            </p>
          </div>
          <span className="font-mono text-xs text-sky-300">
            {String(step).padStart(2, "0")} / 03
          </span>
        </header>

        <div className="mb-7">
          <div className="mb-3 flex gap-2">
            {steps.map((item, index) => (
              <div
                key={item.label}
                className={`h-1 flex-1 rounded-full ${
                  index + 1 <= step
                    ? "bg-gradient-to-r from-sky-400 to-violet-400"
                    : "bg-slate-800"
                }`}
              />
            ))}
          </div>
          <div className="flex justify-between font-mono text-[9px] tracking-widest text-slate-600">
            <span>PERSONAL PROFILE</span>
            <span>{Math.round(step / 3 * 100)}% COMPLETE</span>
          </div>
        </div>

        <section className="rounded-3xl border border-slate-800/90 bg-slate-900/65 p-5 shadow-2xl shadow-black/30 backdrop-blur-xl sm:p-9">
          <div className="mb-8 flex items-start gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border border-sky-400/20 bg-sky-400/10 text-sky-300">
              <Icon className="h-5 w-5" />
            </div>
            <div>
              <p className="font-mono text-[9px] font-bold tracking-[0.2em] text-sky-300">
                STEP {String(step).padStart(2, "0")} // {active.label}
              </p>
              <h1 className="mt-2 text-2xl font-black tracking-tight sm:text-3xl">
                {active.title}
              </h1>
              <p className="mt-2 text-sm leading-6 text-slate-400">
                {step === 3
                  ? "Take a moment to review your details before entering ASCND."
                  : "This helps ASCND understand your circumstances and personalize your experience."}
              </p>
            </div>
          </div>

          {step === 1 && (
            <div className="space-y-5">
              <div>
                <label className={labelClass} htmlFor="display-name">DISPLAY NAME</label>
                <input
                  id="display-name"
                  className={inputClass}
                  autoComplete="name"
                  maxLength={100}
                  placeholder="What should we call you?"
                  value={answers.display_name}
                  onChange={(e) => update("display_name", e.target.value)}
                />
              </div>
              <div>
                <label className={labelClass} htmlFor="age-range">AGE RANGE</label>
                <select
                  id="age-range"
                  className={inputClass}
                  value={answers.age_range}
                  onChange={(e) => update("age_range", e.target.value)}
                >
                  <option value="">Select your age range</option>
                  <option value="Under 18">Under 18</option>
                  <option value="18–24">18–24</option>
                  <option value="25–34">25–34</option>
                  <option value="35–44">35–44</option>
                  <option value="45+">45+</option>
                </select>
              </div>
              <div>
                <label className={labelClass} htmlFor="country">COUNTRY</label>
                <input
                  id="country"
                  className={inputClass}
                  autoComplete="country-name"
                  maxLength={100}
                  placeholder="Where are you based?"
                  value={answers.country}
                  onChange={(e) => update("country", e.target.value)}
                />
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-5">
              <div>
                <label className={labelClass} htmlFor="life-stage">CURRENT LIFE STAGE</label>
                <select
                  id="life-stage"
                  className={inputClass}
                  value={answers.life_stage}
                  onChange={(e) => update("life_stage", e.target.value)}
                >
                  <option value="">Select your current situation</option>
                  <option value="Student">Student</option>
                  <option value="Working professional">Working professional</option>
                  <option value="Entrepreneur">Entrepreneur</option>
                  <option value="Freelancer">Freelancer</option>
                  <option value="Between opportunities">Between opportunities</option>
                  <option value="Other">Other</option>
                </select>
              </div>
              <div>
                <label className={labelClass} htmlFor="current-level">CURRENT EXPERIENCE LEVEL</label>
                <select
                  id="current-level"
                  className={inputClass}
                  value={answers.current_level}
                  onChange={(e) => update("current_level", e.target.value)}
                >
                  <option value="">Select your starting point</option>
                  <option value="Beginner">Beginner</option>
                  <option value="Developing">Developing</option>
                  <option value="Intermediate">Intermediate</option>
                  <option value="Advanced">Advanced</option>
                </select>
              </div>
              <div>
                <label className={labelClass} htmlFor="available-time">
                  <span className="inline-flex items-center gap-2">
                    <Clock3 className="h-3 w-3" /> DAILY TIME AVAILABILITY
                  </span>
                </label>
                <select
                  id="available-time"
                  className={inputClass}
                  value={answers.available_time_minutes}
                  onChange={(e) =>
                    update("available_time_minutes", e.target.value ? Number(e.target.value) : "")
                  }
                >
                  <option value="">How much time can you usually spare?</option>
                  <option value="15">15 minutes</option>
                  <option value="30">30 minutes</option>
                  <option value="45">45 minutes</option>
                  <option value="60">1 hour</option>
                  <option value="90">1.5 hours</option>
                  <option value="120">2 hours</option>
                  <option value="180">3 hours</option>
                  <option value="240">4+ hours</option>
                </select>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-3">
              {[
                ["DISPLAY NAME", answers.display_name],
                ["AGE RANGE", answers.age_range],
                ["COUNTRY", answers.country],
                ["LIFE STAGE", answers.life_stage],
                ["EXPERIENCE LEVEL", answers.current_level],
                ["DAILY TIME", answers.available_time_minutes ? `${answers.available_time_minutes} minutes` : ""],
              ].map(([label, value]) => (
                <div key={label} className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                  <p className="font-mono text-[9px] font-bold tracking-widest text-slate-500">
                    {label}
                  </p>
                  <p className="mt-1 text-sm text-slate-200">{value || "Not provided"}</p>
                </div>
              ))}
              <div className="rounded-xl border border-sky-400/20 bg-sky-400/[0.06] p-4">
                <p className="font-mono text-[10px] font-bold tracking-widest text-sky-300">
                  PROFILE READY
                </p>
                <p className="mt-2 text-xs leading-5 text-slate-400">
                  Your goals, ambitions and personalized roadmap will be explored later inside ASCND.
                </p>
              </div>
            </div>
          )}

          {error && (
            <p role="alert" className="mt-5 rounded-xl border border-red-500/20 bg-red-500/[0.07] px-4 py-3 text-xs text-red-300">
              {error}
            </p>
          )}

          <div className="mt-8 flex flex-col-reverse gap-3 border-t border-slate-800 pt-5 sm:flex-row sm:items-center sm:justify-between">
            <div>
              {step > 1 && (
                <button
                  type="button"
                  onClick={() => { setError(""); setStep((s) => s - 1); }}
                  disabled={busy}
                  className="inline-flex items-center gap-2 rounded-xl border border-slate-700 px-4 py-3 text-xs font-bold tracking-widest text-slate-300 hover:border-slate-500 disabled:opacity-50"
                >
                  <ArrowLeft className="h-4 w-4" /> BACK
                </button>
              )}
            </div>
            <button
              type="button"
              onClick={continueStep}
              disabled={busy}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 px-6 py-3.5 text-xs font-black tracking-widest text-white shadow-lg shadow-sky-950/30 transition hover:brightness-110 disabled:cursor-wait disabled:opacity-60"
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : step === 3 ? <Check className="h-4 w-4" /> : null}
              {busy ? "SAVING..." : step === 3 ? "COMPLETE PROFILE" : "SAVE & CONTINUE"}
              {!busy && step < 3 && <ArrowRight className="h-4 w-4" />}
            </button>
          </div>
        </section>

        <footer className="mt-6 flex items-center justify-center gap-2 font-mono text-[9px] tracking-widest text-slate-700">
          <ShieldCheck className="h-3.5 w-3.5" />
          YOUR PROFILE IS SAVED SECURELY
        </footer>
      </div>
    </main>
  );
}
