"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Bell, User } from "lucide-react";

type Tab = { label: string; href: string; matchPrefix: string };

const TABS: Tab[] = [
  { label: "Markets", href: "/markets", matchPrefix: "/markets" },
  { label: "Research", href: "/research", matchPrefix: "/research" },
  { label: "Feed", href: "/feed", matchPrefix: "/feed" },
  { label: "Portfolio", href: "/portfolio", matchPrefix: "/portfolio" },
];

export default function TopNav() {
  const pathname = usePathname() ?? "/";

  return (
    <header className="fixed top-0 w-full z-50 bg-background/80 backdrop-blur-xl flex justify-between items-center px-8 h-16 border-b border-outline-variant/20 shadow-sm">
      <div className="flex items-center gap-8">
        <Link
          href="/research"
          className="text-2xl font-serif italic text-on-surface tracking-tight"
        >
          Synthetica V4
        </Link>
        <nav className="hidden md:flex gap-6 items-center h-full">
          {TABS.map((tab) => {
            const isActive =
              pathname === tab.href || pathname.startsWith(tab.matchPrefix + "/");
            return (
              <Link
                key={tab.href}
                href={tab.href}
                className={
                  isActive
                    ? "text-primary border-b-2 border-primary font-medium text-sm tracking-tight py-5"
                    : "text-on-surface/60 hover:text-on-surface transition-colors text-sm tracking-tight"
                }
              >
                {tab.label}
              </Link>
            );
          })}
        </nav>
      </div>
      <div className="flex items-center gap-4">
        <button
          type="button"
          aria-label="Notifications"
          className="p-2 hover:bg-surface-container-low rounded-full transition-colors text-on-surface"
        >
          <Bell className="h-5 w-5" strokeWidth={1.5} />
        </button>
        <div className="h-8 w-8 rounded-full bg-surface-container-high flex items-center justify-center text-on-surface-variant">
          <User className="h-4 w-4" strokeWidth={1.5} />
        </div>
      </div>
    </header>
  );
}
