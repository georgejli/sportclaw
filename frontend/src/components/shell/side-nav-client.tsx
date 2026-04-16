"use client";

import { useThreadsContext } from "@/lib/threads-context";
import SideNav from "./side-nav";

export default function SideNavClient() {
  const { threads, activeThreadId, setActive, createThread } =
    useThreadsContext();

  return (
    <SideNav
      threads={threads.map((t) => ({
        id: t.id,
        title: t.title,
        updatedAt: t.updatedAt,
      }))}
      activeThreadId={activeThreadId}
      onNewChat={() => {
        createThread();
      }}
      onSelectThread={(id) => setActive(id)}
    />
  );
}
