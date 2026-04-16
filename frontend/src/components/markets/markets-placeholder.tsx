import {
  Sparkles,
  TrendingUp,
  Zap,
  Brain,
  History,
  Activity,
} from "lucide-react";

export default function MarketsPlaceholder() {
  return (
    <div className="mx-auto max-w-[1440px] px-8 py-12">
      {/* Phase 2 banner */}
      <div className="mb-8 inline-flex items-center gap-2 rounded-full border border-primary/20 bg-primary/5 px-3 py-1 text-[10px] font-bold uppercase tracking-widest text-primary">
        <Sparkles className="h-3 w-3" />
        Phase 2 — Coming soon
      </div>

      {/* Header & editorial */}
      <section className="mb-12 grid grid-cols-1 gap-8 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <p className="mb-2 text-xs font-semibold uppercase tracking-widest text-primary">
            Market Intelligence Report
          </p>
          <h1 className="mb-6 font-serif text-5xl font-bold leading-tight tracking-tight text-on-surface lg:text-7xl">
            The Q4 Volatility Shift:{" "}
            <span className="font-normal italic">Macro Analysis</span>
          </h1>
          <div className="relative overflow-hidden rounded-xl bg-surface-container-low p-6">
            <div className="relative z-10">
              <h3 className="mb-3 font-serif text-xl font-semibold italic">
                &ldquo;Institutional volume is pivoting towards low-probability
                upsets in the Premiership markets.&rdquo;
              </h3>
              <p className="max-w-2xl text-sm leading-relaxed text-on-surface-variant">
                Our AI liquidity engines have identified a 14% increase in
                hedging activity within the mid-table European football
                bracket. This signals a broader trend of risk reallocation as
                the primary season narratives begin to solidify.
              </p>
            </div>
          </div>
        </div>

        <div className="flex flex-col justify-end lg:col-span-4">
          <div className="rounded-xl bg-surface-container-highest p-6">
            <p className="mb-4 text-[10px] font-bold uppercase tracking-tighter text-on-surface/40">
              Signal Strength
            </p>
            <div className="mb-2 flex items-baseline gap-2">
              <span className="font-serif text-4xl font-bold">88.4%</span>
              <span className="text-xs font-bold text-tertiary">
                +2.1% from baseline
              </span>
            </div>
            <div className="h-1 w-full overflow-hidden rounded-full bg-surface-container">
              <div className="h-full w-[88%] bg-primary" />
            </div>
          </div>
        </div>
      </section>

      {/* Bento grid */}
      <div className="grid grid-cols-1 gap-6 md:grid-cols-12">
        {/* Live contract card */}
        <div className="flex min-h-[400px] flex-col justify-between rounded-xl bg-surface-container-lowest p-8 shadow-[0_12px_32px_rgba(26,28,25,0.04)] md:col-span-8 lg:col-span-6">
          <div>
            <div className="mb-8 flex items-start justify-between">
              <div className="rounded-full bg-surface-container-low px-3 py-1 text-[10px] font-bold uppercase tracking-widest text-on-surface-variant">
                Live Contract
              </div>
              <TrendingUp className="h-5 w-5 text-outline-variant" />
            </div>
            <h2 className="mb-8 font-serif text-3xl font-semibold leading-tight">
              Will Manchester City win the UCL with a clean sheet in the final?
            </h2>
            <div className="grid grid-cols-2 gap-4">
              <button
                type="button"
                className="group flex flex-col items-center justify-center rounded-lg bg-surface-container-low p-6 transition-all duration-300 hover:bg-primary"
              >
                <span className="mb-2 text-xs font-bold uppercase tracking-widest text-on-surface-variant group-hover:text-white">
                  Yes
                </span>
                <span className="font-serif text-3xl font-bold group-hover:text-white">
                  42¢
                </span>
              </button>
              <button
                type="button"
                className="group flex flex-col items-center justify-center rounded-lg bg-surface-container-low p-6 transition-all duration-300 hover:bg-destructive"
              >
                <span className="mb-2 text-xs font-bold uppercase tracking-widest text-on-surface-variant group-hover:text-white">
                  No
                </span>
                <span className="font-serif text-3xl font-bold group-hover:text-white">
                  58¢
                </span>
              </button>
            </div>
          </div>
          <div className="mt-8 flex items-center justify-between border-t border-outline-variant/10 pt-6">
            <div className="flex gap-4">
              <div>
                <p className="text-[10px] font-bold uppercase text-on-surface-variant/60">
                  Vol (24h)
                </p>
                <p className="text-xs font-semibold">$1.42M</p>
              </div>
              <div>
                <p className="text-[10px] font-bold uppercase text-on-surface-variant/60">
                  Open Interest
                </p>
                <p className="text-xs font-semibold">$8.9M</p>
              </div>
            </div>
            <p className="text-[10px] font-bold uppercase tracking-widest text-primary">
              Expires May 31
            </p>
          </div>
        </div>

        {/* Heatmap card */}
        <div className="flex flex-col rounded-xl bg-surface-container-low p-6 md:col-span-4 lg:col-span-3">
          <h3 className="mb-6 text-xs font-bold uppercase tracking-widest text-on-surface-variant">
            Efficiency Cluster
          </h3>
          <div className="grid flex-grow grid-cols-4 gap-2">
            <div className="rounded-sm bg-tertiary-container/40" />
            <div className="rounded-sm bg-tertiary-container/60" />
            <div className="rounded-sm bg-tertiary-container/20" />
            <div className="rounded-sm bg-tertiary-container/80" />
            <div className="rounded-sm bg-tertiary-container/30" />
            <div className="rounded-sm bg-primary-container/20" />
            <div className="rounded-sm bg-primary-container/40" />
            <div className="rounded-sm bg-tertiary-container/50" />
            <div className="rounded-sm bg-tertiary-container/10" />
            <div className="rounded-sm bg-primary-container/60" />
            <div className="rounded-sm bg-primary-container/80" />
            <div className="rounded-sm bg-tertiary-container/20" />
            <div className="rounded-sm bg-tertiary-container/50" />
            <div className="rounded-sm bg-tertiary-container/30" />
            <div className="rounded-sm bg-tertiary-container/10" />
            <div className="rounded-sm bg-destructive/20" />
          </div>
          <div className="mt-6">
            <p className="text-xs leading-tight text-on-surface-variant">
              Current distribution shows high liquidity density in{" "}
              <span className="font-bold text-tertiary">
                Optimistic Outcomes
              </span>
              .
            </p>
          </div>
        </div>

        {/* Network load card (dark) */}
        <div className="flex flex-col justify-between rounded-xl bg-on-surface p-6 md:col-span-6 lg:col-span-3">
          <div className="flex items-center justify-between text-background/40">
            <span className="text-[10px] font-bold uppercase tracking-widest">
              Network Load
            </span>
            <Zap className="h-4 w-4" />
          </div>
          <div>
            <h4 className="mb-1 font-serif text-3xl font-bold text-background">
              0.02ms
            </h4>
            <p className="text-xs leading-relaxed text-background/60">
              Execution latency on current tier matching.
            </p>
          </div>
          <div className="border-t border-background/10 pt-4">
            <svg
              viewBox="0 0 200 48"
              className="h-12 w-full opacity-50"
              aria-hidden="true"
            >
              <defs>
                <linearGradient
                  id="net-grad"
                  x1="0"
                  y1="0"
                  x2="1"
                  y2="0"
                >
                  <stop offset="0%" stopColor="#ffffff" stopOpacity="0" />
                  <stop offset="50%" stopColor="#ffffff" stopOpacity="0.9" />
                  <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
                </linearGradient>
              </defs>
              <path
                d="M0 30 L20 20 L40 32 L60 10 L80 26 L100 14 L120 30 L140 18 L160 28 L180 12 L200 24"
                stroke="url(#net-grad)"
                strokeWidth="1.2"
                fill="none"
              />
              <path
                d="M0 36 L20 30 L40 38 L60 24 L80 34 L100 26 L120 36 L140 28 L160 34 L180 22 L200 30"
                stroke="url(#net-grad)"
                strokeWidth="0.8"
                fill="none"
                opacity="0.5"
              />
            </svg>
          </div>
        </div>

        {/* News strip */}
        <div className="grid grid-cols-1 gap-6 md:col-span-6 lg:col-span-12 lg:grid-cols-3">
          <div className="flex items-center gap-4 rounded-xl bg-surface-container-low p-6">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-surface-container-highest">
              <Brain className="h-5 w-5 text-primary" />
            </div>
            <div>
              <p className="mb-1 text-[10px] font-bold uppercase tracking-widest text-primary">
                Quick Take
              </p>
              <p className="text-sm font-semibold italic leading-snug text-on-surface">
                &ldquo;Formula 1 markets are pricing in a wet race in
                Monaco—over 72% probability.&rdquo;
              </p>
            </div>
          </div>
          <div className="flex items-center gap-4 rounded-xl border-l-4 border-tertiary bg-surface-container-low p-6">
            <div>
              <p className="mb-1 text-[10px] font-bold uppercase tracking-widest text-tertiary">
                Alpha Alert
              </p>
              <p className="text-sm font-semibold italic leading-snug text-on-surface">
                &ldquo;Historical trends favor underdog tennis seeds in
                first-round grass tournaments.&rdquo;
              </p>
            </div>
          </div>
          <div className="flex items-center gap-4 rounded-xl bg-surface-container-low p-6">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-surface-container-highest">
              <History className="h-5 w-5 text-on-surface-variant" />
            </div>
            <div>
              <p className="mb-1 text-[10px] font-bold uppercase tracking-widest text-on-surface-variant">
                Last Update
              </p>
              <p className="text-sm font-semibold italic leading-snug text-on-surface">
                Syncing global exchanges... 100% complete. All bookies
                reconciled.
              </p>
            </div>
          </div>
        </div>

        {/* Top research streams */}
        <div className="flex flex-col gap-8 border-r border-outline-variant/10 bg-background p-8 md:col-span-12 lg:col-span-4">
          <h3 className="font-serif text-2xl font-bold italic">
            Top Research Streams
          </h3>
          <div className="space-y-6">
            <div className="group cursor-pointer">
              <p className="mb-1 text-[10px] font-bold uppercase tracking-widest text-primary">
                Drafts
              </p>
              <h4 className="font-serif text-lg font-semibold group-hover:underline">
                The Impact of Weather on ATP Service Efficiency
              </h4>
              <p className="mt-1 text-xs text-on-surface-variant">
                Updated 2m ago
              </p>
            </div>
            <div className="group cursor-pointer">
              <p className="mb-1 text-[10px] font-bold uppercase tracking-widest text-on-surface-variant/40">
                NBA Predictions
              </p>
              <h4 className="font-serif text-lg font-semibold group-hover:underline">
                Three-Point Variance in High Altitude Arenas
              </h4>
              <p className="mt-1 text-xs text-on-surface-variant">
                Updated 4h ago
              </p>
            </div>
            <div className="group cursor-pointer">
              <p className="mb-1 text-[10px] font-bold uppercase tracking-widest text-on-surface-variant/40">
                Market Analysis
              </p>
              <h4 className="font-serif text-lg font-semibold group-hover:underline">
                Arbitrage Gaps: Pinnacle vs. Local Exchanges
              </h4>
              <p className="mt-1 text-xs text-on-surface-variant">
                Updated 12h ago
              </p>
            </div>
          </div>
        </div>

        {/* Right column pair */}
        <div className="grid grid-cols-1 gap-6 md:col-span-12 md:grid-cols-2 lg:col-span-8">
          <div className="group relative overflow-hidden rounded-xl bg-surface-container-low p-6">
            <div
              aria-hidden="true"
              className="absolute inset-0 bg-[radial-gradient(circle_at_30%_30%,rgba(0,88,190,0.18),transparent_60%),radial-gradient(circle_at_70%_80%,rgba(24,106,34,0.18),transparent_55%)] opacity-40 transition-opacity duration-500 group-hover:opacity-70"
            />
            <div className="relative z-10 flex h-full flex-col justify-between">
              <div>
                <div className="mb-4 flex items-center gap-2">
                  <span className="h-2 w-2 animate-pulse rounded-full bg-primary" />
                  <span className="text-[10px] font-bold uppercase tracking-[0.2em] text-on-surface-variant">
                    F1 Sprint Markets
                  </span>
                </div>
                <h3 className="font-serif text-2xl font-bold">
                  Hamilton vs. Verstappen:
                  <br />
                  Lap 1 Lead Index
                </h3>
              </div>
              <button
                type="button"
                className="mt-6 self-start rounded bg-on-surface px-4 py-2 text-[10px] font-bold uppercase tracking-widest text-background transition-colors group-hover:bg-primary"
              >
                Analyze Alpha
              </button>
            </div>
          </div>

          {/* Market health */}
          <div className="flex flex-col justify-between rounded-xl bg-surface-container-highest p-8">
            <h3 className="mb-6 flex items-center gap-2 text-xs font-bold uppercase tracking-widest">
              <Activity className="h-4 w-4" />
              Market Health
            </h3>
            <div className="space-y-4">
              <div className="flex items-end justify-between border-b border-on-surface/5 pb-2">
                <span className="text-sm font-medium">Liquidity Score</span>
                <span className="font-serif text-xl font-bold">9.2</span>
              </div>
              <div className="flex items-end justify-between border-b border-on-surface/5 pb-2">
                <span className="text-sm font-medium">Spreads (Avg)</span>
                <span className="font-serif text-xl font-bold">0.4%</span>
              </div>
              <div className="flex items-end justify-between border-b border-on-surface/5 pb-2">
                <span className="text-sm font-medium">Oracle Sync</span>
                <span className="font-serif text-xl font-bold text-tertiary">
                  Live
                </span>
              </div>
              <div className="flex items-end justify-between border-b border-on-surface/5 pb-2">
                <span className="text-sm font-medium">Sentiment Shift</span>
                <span className="font-serif text-xl font-bold text-destructive">
                  -0.12
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
