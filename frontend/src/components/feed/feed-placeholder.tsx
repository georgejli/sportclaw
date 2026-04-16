import {
  Sparkles,
  Bookmark,
  AlertTriangle,
  TrendingUp,
  BarChart3,
  Zap,
  ArrowUpRight,
  User,
} from "lucide-react";

export default function FeedPlaceholder() {
  return (
    <div className="mx-auto max-w-7xl px-8 py-12">
      {/* Phase 2 banner */}
      <div className="mb-8 inline-flex items-center gap-2 rounded-full border border-primary/20 bg-primary/5 px-3 py-1 text-[10px] font-bold uppercase tracking-widest text-primary">
        <Sparkles className="h-3 w-3" />
        Phase 2 — Coming soon
      </div>

      {/* Hero */}
      <header className="mb-12 grid grid-cols-1 items-end gap-8 md:grid-cols-12">
        <div className="md:col-span-8">
          <span className="mb-4 block text-xs font-bold uppercase tracking-[0.2em] text-primary">
            Intelligence Report
          </span>
          <h1 className="max-w-3xl font-serif text-5xl leading-[1.1] text-on-surface md:text-7xl">
            The Mathematical Shift in{" "}
            <span className="font-serif italic">Modern Offense</span>
          </h1>
        </div>
        <div className="pb-2 md:col-span-4">
          <p className="mb-6 text-sm leading-relaxed text-on-surface-variant">
            How high-volume perimeter shooting is restructuring the market
            value of &ldquo;3-and-D&rdquo; specialists in the 2024 season.
          </p>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-surface-container-highest">
              <User className="h-5 w-5 text-on-surface-variant" />
            </div>
            <div>
              <p className="text-xs font-bold uppercase tracking-wider">
                Dr. Elias Vance
              </p>
              <p className="text-[10px] opacity-60">
                Lead Researcher, Synthetica
              </p>
            </div>
          </div>
        </div>
      </header>

      {/* Bento grid */}
      <div className="grid grid-cols-1 gap-8 md:grid-cols-3">
        {/* Featured analysis — staff pick */}
        <article className="group overflow-hidden rounded-xl bg-surface-container-low transition-colors duration-300 hover:bg-surface-container md:col-span-2">
          <div className="flex h-full flex-col justify-between p-8">
            <div>
              <div className="mb-6 flex items-start justify-between">
                <span className="rounded-full bg-tertiary-container px-3 py-1 text-[10px] font-bold uppercase tracking-widest text-white">
                  Growth Forecast
                </span>
                <span className="text-xs opacity-40">12 MIN READ</span>
              </div>
              <h2 className="mb-4 font-serif text-3xl transition-colors group-hover:text-primary">
                Defensive Efficiency: The New Arbitrage in Live Betting
              </h2>
              <p className="mb-8 max-w-lg text-sm leading-relaxed text-on-surface-variant">
                An empirical analysis of second-half defensive rotations and
                their correlation with under-marketed spread movements.
              </p>
            </div>
            <div className="grid grid-cols-1 items-end gap-8 md:grid-cols-2">
              <div className="rounded-lg bg-surface-container-lowest p-4 shadow-sm">
                <div className="mb-4 flex items-end justify-between">
                  <span className="text-[10px] uppercase tracking-tighter opacity-50">
                    Win Prob. Matrix
                  </span>
                  <span className="text-xs font-bold text-tertiary">
                    +14.2%
                  </span>
                </div>
                <div className="flex h-24 items-end gap-1">
                  <div className="h-[40%] w-full rounded-t-sm bg-tertiary/20" />
                  <div className="h-[60%] w-full rounded-t-sm bg-tertiary/20" />
                  <div className="h-[45%] w-full rounded-t-sm bg-tertiary/20" />
                  <div className="h-[80%] w-full rounded-t-sm bg-tertiary/20" />
                  <div className="h-[95%] w-full rounded-t-sm bg-tertiary" />
                </div>
              </div>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <div className="flex h-8 w-8 items-center justify-center rounded-full bg-surface-container-highest">
                    <User className="h-4 w-4 text-on-surface-variant" />
                  </div>
                  <span className="text-xs font-medium">Marcus Chen</span>
                </div>
                <button
                  type="button"
                  className="text-on-surface-variant transition-colors hover:text-primary"
                >
                  <Bookmark className="h-5 w-5" />
                </button>
              </div>
            </div>
          </div>
        </article>

        {/* Community alpha */}
        <article className="flex flex-col justify-between rounded-xl border-t-2 border-primary/10 bg-surface-container-low p-8">
          <div>
            <span className="mb-4 block text-[10px] font-black uppercase tracking-[0.2em] text-primary">
              Community Alpha
            </span>
            <h2 className="mb-4 font-serif text-2xl italic">
              The Overrated MVP Narrative
            </h2>
            <p className="mb-6 text-xs leading-relaxed text-on-surface-variant">
              Why voter fatigue is creating value in the &ldquo;Most
              Improved&rdquo; market versus the traditional headline races.
            </p>
          </div>
          <div>
            <div className="mb-6 aspect-video overflow-hidden rounded-lg bg-surface-container-highest">
              <div className="flex h-full w-full flex-col justify-center p-4">
                <div className="mb-1 flex items-baseline justify-between">
                  <span className="text-[9px] uppercase opacity-40">
                    Alpha Score
                  </span>
                  <span className="font-serif text-xl italic">92.4</span>
                </div>
                <div className="h-1 w-full rounded-full bg-outline-variant/20">
                  <div className="h-full w-[92%] rounded-full bg-primary" />
                </div>
              </div>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-[10px] italic opacity-60">
                Posted 4h ago
              </span>
              <div className="flex items-center gap-1 text-primary">
                <Zap className="h-4 w-4 fill-current" />
                <span className="text-xs font-bold">2.4k</span>
              </div>
            </div>
          </div>
        </article>

        {/* Secondary story 1 — risk alert */}
        <article className="rounded-xl border border-outline-variant/10 bg-background p-6 transition-all duration-300 hover:shadow-xl hover:shadow-on-surface/5">
          <div className="mb-4 flex items-center gap-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-destructive/10 text-destructive">
              <AlertTriangle className="h-5 w-5" />
            </div>
            <h3 className="font-serif text-lg">
              Market Risk Alert: Rookie Wall Impact
            </h3>
          </div>
          <p className="mb-6 text-xs text-on-surface-variant">
            Historical data suggests a 15% drop in efficiency for top-5 picks
            post All-Star break.
          </p>
          <div className="flex items-center gap-2">
            <div className="flex h-6 w-6 items-center justify-center rounded-full bg-surface-container-highest">
              <User className="h-3 w-3 text-on-surface-variant" />
            </div>
            <span className="text-[10px]">Sarah Jenkins</span>
          </div>
        </article>

        {/* Secondary story 2 — prospect value */}
        <article className="rounded-xl border border-outline-variant/10 bg-background p-6 transition-all duration-300 hover:shadow-xl hover:shadow-on-surface/5">
          <div className="mb-4 flex items-center gap-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-tertiary-container text-white">
              <TrendingUp className="h-5 w-5" />
            </div>
            <h3 className="font-serif text-lg">
              European Prospect Value Models
            </h3>
          </div>
          <p className="mb-6 text-xs text-on-surface-variant">
            Analyzing the transition efficiency from EuroLeague to Domestic
            leagues.
          </p>
          <div className="flex items-center gap-2">
            <div className="flex h-6 w-6 items-center justify-center rounded-full bg-surface-container-highest">
              <User className="h-3 w-3 text-on-surface-variant" />
            </div>
            <span className="text-[10px]">Leo Petrov</span>
          </div>
        </article>

        {/* Secondary story 3 — injury report */}
        <article className="rounded-xl border border-outline-variant/10 bg-background p-6 transition-all duration-300 hover:shadow-xl hover:shadow-on-surface/5">
          <div className="mb-4 flex items-center gap-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-primary-fixed text-primary">
              <BarChart3 className="h-5 w-5" />
            </div>
            <h3 className="font-serif text-lg">
              Injury Report: Strategic Fading
            </h3>
          </div>
          <p className="mb-6 text-xs text-on-surface-variant">
            Why the market overreacts to back-to-back rest schedules.
          </p>
          <div className="flex items-center gap-2">
            <div className="flex h-6 w-6 items-center justify-center rounded-full bg-surface-container-highest">
              <User className="h-3 w-3 text-on-surface-variant" />
            </div>
            <span className="text-[10px]">James Hu</span>
          </div>
        </article>
      </div>

      {/* Live prediction markets */}
      <section className="mt-20">
        <div className="mb-8 flex items-end justify-between border-b border-outline-variant/20 pb-4">
          <h2 className="font-serif text-3xl">Live Prediction Markets</h2>
          <button
            type="button"
            className="text-xs font-bold uppercase tracking-widest text-primary hover:underline"
          >
            View All Markets
          </button>
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          {[
            {
              label: "NBA Title",
              name: "Boston Celtics",
              value: "2.40",
              delta: "-0.15",
              tone: "tertiary" as const,
            },
            {
              label: "MVP Race",
              name: "Nikola Jokic",
              value: "1.85",
              delta: "+0.05",
              tone: "error" as const,
            },
            {
              label: "DPOY",
              name: "Rudy Gobert",
              value: "1.20",
              delta: "-0.02",
              tone: "tertiary" as const,
            },
            {
              label: "Rookie of Year",
              name: "Victor Wembanyama",
              value: "1.05",
              delta: "STABLE",
              tone: "muted" as const,
            },
          ].map((m) => (
            <div
              key={m.label}
              className="group cursor-pointer rounded-lg bg-surface-container-low p-5 transition-all hover:bg-surface-container"
            >
              <div className="mb-4 flex items-start justify-between">
                <span className="text-[9px] uppercase tracking-widest opacity-50">
                  {m.label}
                </span>
                <ArrowUpRight className="h-4 w-4 opacity-20 transition-opacity group-hover:opacity-100" />
              </div>
              <p className="mb-1 text-sm font-bold">{m.name}</p>
              <div className="flex items-center gap-2">
                <span className="font-serif text-xl italic">{m.value}</span>
                <span
                  className={
                    "text-[10px] font-bold " +
                    (m.tone === "tertiary"
                      ? "text-tertiary"
                      : m.tone === "error"
                        ? "text-destructive"
                        : "opacity-40")
                  }
                >
                  {m.delta}
                </span>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
