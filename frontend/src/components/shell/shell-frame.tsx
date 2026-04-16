"use client";

import { ThreadsProvider } from "@/lib/threads-context";
import TopNav from "./top-nav";
import SideNavClient from "./side-nav-client";

export default function ShellFrame({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <ThreadsProvider>
      <div className="min-h-screen flex flex-col bg-background text-on-surface">
        <TopNav />
        <div className="flex flex-1 pt-16">
          <SideNavClient />
          <main className="flex-1 overflow-y-auto bg-background">
            {children}
          </main>
        </div>
      </div>
    </ThreadsProvider>
  );
}
