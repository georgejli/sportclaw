"use client";

import { createContext, useContext } from "react";
import { useThreads, UseThreadsReturn } from "./use-threads";

const ThreadsContext = createContext<UseThreadsReturn | null>(null);

export function ThreadsProvider({ children }: { children: React.ReactNode }) {
  const value = useThreads();
  return (
    <ThreadsContext.Provider value={value}>{children}</ThreadsContext.Provider>
  );
}

export function useThreadsContext(): UseThreadsReturn {
  const ctx = useContext(ThreadsContext);
  if (!ctx) {
    throw new Error("useThreadsContext must be used inside <ThreadsProvider>");
  }
  return ctx;
}
