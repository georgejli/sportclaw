"use client";

import { useCallback, useMemo, useState, useSyncExternalStore } from "react";
import { ChatMessage } from "@/types/query";

export type Thread = {
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  messages: ChatMessage[];
};

const STORAGE_KEY = "sportclaw.threads.v1";
const TITLE_MAX_LEN = 40;

function deriveTitle(messages: ChatMessage[]): string {
  const firstUser = messages.find((m) => m.role === "user");
  if (!firstUser) return "New research";
  const collapsed = firstUser.content.trim().replace(/\s+/g, " ");
  if (!collapsed) return "New research";
  return collapsed.length > TITLE_MAX_LEN
    ? collapsed.slice(0, TITLE_MAX_LEN - 1).trimEnd() + "…"
    : collapsed;
}

function sortByUpdatedAtDesc(a: Thread, b: Thread) {
  return b.updatedAt - a.updatedAt;
}

function readFromStorage(): Thread[] {
  if (typeof window === "undefined") return EMPTY_THREADS;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return EMPTY_THREADS;
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return EMPTY_THREADS;
    return (parsed as Thread[])
      .filter((t) => t && typeof t.id === "string" && Array.isArray(t.messages))
      .sort(sortByUpdatedAtDesc);
  } catch {
    return EMPTY_THREADS;
  }
}

function writeToStorage(threads: Thread[]): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(threads));
    // Notify every subscriber in this tab. The native `storage` event only
    // fires on _other_ tabs — this is the standard pattern for local mutation.
    storeListeners.forEach((listener) => listener());
  } catch {
    /* swallow quota errors */
  }
}

// -- External store: one shared source of truth keyed by STORAGE_KEY --

const EMPTY_THREADS: Thread[] = [];
const storeListeners = new Set<() => void>();
let cachedSnapshot: Thread[] | null = null;

function subscribe(listener: () => void): () => void {
  storeListeners.add(listener);
  const onStorage = (e: StorageEvent) => {
    if (e.key === STORAGE_KEY) {
      cachedSnapshot = null;
      listener();
    }
  };
  if (typeof window !== "undefined") {
    window.addEventListener("storage", onStorage);
  }
  return () => {
    storeListeners.delete(listener);
    if (typeof window !== "undefined") {
      window.removeEventListener("storage", onStorage);
    }
  };
}

function getSnapshot(): Thread[] {
  if (cachedSnapshot === null) {
    cachedSnapshot = readFromStorage();
  }
  return cachedSnapshot;
}

function getServerSnapshot(): Thread[] {
  return EMPTY_THREADS;
}

function mutate(updater: (prev: Thread[]) => Thread[]): Thread[] {
  const next = updater(getSnapshot()).slice().sort(sortByUpdatedAtDesc);
  cachedSnapshot = next;
  writeToStorage(next);
  return next;
}

export function useThreads() {
  const threads = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);

  // On first render after hydration, if no active thread is set and we have
  // threads loaded from localStorage, auto-select the most recent one.
  // This is computed from current state during render — no effect needed.
  const effectiveActiveId = useMemo(() => {
    if (activeThreadId && threads.some((t) => t.id === activeThreadId)) {
      return activeThreadId;
    }
    return threads[0]?.id ?? null;
  }, [activeThreadId, threads]);

  const activeThread = useMemo(
    () => threads.find((t) => t.id === effectiveActiveId) ?? null,
    [threads, effectiveActiveId],
  );

  const createThread = useCallback((): string => {
    const now = Date.now();
    const id =
      typeof crypto !== "undefined" && "randomUUID" in crypto
        ? crypto.randomUUID()
        : `t_${now}_${Math.random().toString(36).slice(2, 10)}`;
    const fresh: Thread = {
      id,
      title: "New research",
      createdAt: now,
      updatedAt: now,
      messages: [],
    };
    mutate((prev) => [fresh, ...prev]);
    setActiveThreadId(id);
    return id;
  }, []);

  const setActive = useCallback((id: string | null) => {
    setActiveThreadId(id);
  }, []);

  const appendMessage = useCallback(
    (threadId: string, message: ChatMessage) => {
      mutate((prev) => {
        const now = Date.now();
        return prev.map((t) => {
          if (t.id !== threadId) return t;
          const messages = [...t.messages, message];
          return {
            ...t,
            messages,
            title:
              t.title === "New research" || !t.title
                ? deriveTitle(messages)
                : t.title,
            updatedAt: now,
          };
        });
      });
    },
    [],
  );

  const updateMessage = useCallback(
    (
      threadId: string,
      messageId: string,
      updater: (prev: ChatMessage) => ChatMessage,
    ) => {
      mutate((prev) => {
        const now = Date.now();
        return prev.map((t) => {
          if (t.id !== threadId) return t;
          return {
            ...t,
            messages: t.messages.map((m) =>
              m.id === messageId ? updater(m) : m,
            ),
            updatedAt: now,
          };
        });
      });
    },
    [],
  );

  const renameThread = useCallback((id: string, title: string) => {
    mutate((prev) =>
      prev.map((t) =>
        t.id === id ? { ...t, title, updatedAt: Date.now() } : t,
      ),
    );
  }, []);

  const deleteThread = useCallback(
    (id: string) => {
      mutate((prev) => prev.filter((t) => t.id !== id));
      setActiveThreadId((curr) => (curr === id ? null : curr));
    },
    [],
  );

  return {
    threads,
    activeThread,
    activeThreadId: effectiveActiveId,
    setActive,
    createThread,
    appendMessage,
    updateMessage,
    renameThread,
    deleteThread,
  };
}

export type UseThreadsReturn = ReturnType<typeof useThreads>;
