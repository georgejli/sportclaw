"use client";

import {
  PlusCircle,
  MessageSquare,
  Bookmark,
  Settings,
  HelpCircle,
} from "lucide-react";

// Kept deliberately loose so the other agent owning `useThreads` can wire
// this up without a type collision. Minimal shape: id + title, timestamps
// optional. SideNav never mutates a thread — it only displays + emits events.
export type SideNavThread = {
  id: string;
  title: string;
  updatedAt?: number;
};

export type SideNavProps = {
  threads?: SideNavThread[];
  activeThreadId?: string | null;
  onNewChat?: () => void;
  onSelectThread?: (id: string) => void;
};

export default function SideNav({
  threads = [],
  activeThreadId = null,
  onNewChat,
  onSelectThread,
}: SideNavProps) {
  return (
    <aside className="hidden lg:flex h-[calc(100vh-64px)] w-64 bg-surface-container-low sticky top-16 flex-col p-4 space-y-2 overflow-y-auto border-r border-outline-variant/20">
      <div className="px-2 py-4">
        <h3 className="text-on-surface font-serif italic text-lg leading-tight">
          Research Hub
        </h3>
        <p className="text-on-surface/60 text-[10px] uppercase tracking-widest mt-1">
          AI Assistant History
        </p>
      </div>

      <button
        type="button"
        onClick={onNewChat}
        className="flex items-center gap-2 w-full p-3 bg-primary text-primary-foreground rounded-lg shadow-sm hover:opacity-90 transition-all text-xs font-semibold mb-4"
      >
        <PlusCircle className="h-4 w-4" strokeWidth={1.75} />
        <span>New Research Chat</span>
      </button>

      <div className="px-2">
        <p className="text-on-surface/60 text-[10px] uppercase tracking-widest mb-2">
          Recent Research
        </p>
      </div>

      <nav className="space-y-1 flex-1">
        {threads.length === 0 ? (
          <p className="px-3 py-2 text-xs text-on-surface/50 italic font-serif">
            No recent research yet.
          </p>
        ) : (
          threads.map((thread) => {
            const isActive = thread.id === activeThreadId;
            return (
              <button
                key={thread.id}
                type="button"
                onClick={() => onSelectThread?.(thread.id)}
                className={
                  (isActive
                    ? "bg-surface-container-highest text-on-surface shadow-sm "
                    : "text-on-surface/70 hover:bg-surface-container-highest/50 ") +
                  "flex items-center gap-3 p-3 rounded-lg transition-all cursor-pointer w-full text-left"
                }
              >
                <MessageSquare
                  className="h-4 w-4 flex-shrink-0"
                  strokeWidth={1.5}
                />
                <span className="text-xs font-medium truncate">
                  {thread.title || "New research"}
                </span>
              </button>
            );
          })
        )}
      </nav>

      <div className="mt-auto pt-4 border-t border-outline-variant/20 space-y-1">
        <div className="text-on-surface/70 hover:bg-surface-container-highest/50 flex items-center gap-3 p-3 rounded-lg transition-all cursor-pointer">
          <Bookmark className="h-4 w-4" strokeWidth={1.5} />
          <span className="text-xs font-medium uppercase tracking-widest">
            Saved
          </span>
        </div>
        <div className="text-on-surface/70 hover:bg-surface-container-highest/50 flex items-center gap-3 p-3 rounded-lg transition-all cursor-pointer">
          <Settings className="h-4 w-4" strokeWidth={1.5} />
          <span className="text-xs font-medium uppercase tracking-widest">
            Settings
          </span>
        </div>
        <div className="text-on-surface/70 hover:bg-surface-container-highest/50 flex items-center gap-3 p-3 rounded-lg transition-all cursor-pointer">
          <HelpCircle className="h-4 w-4" strokeWidth={1.5} />
          <span className="text-xs font-medium uppercase tracking-widest">
            Help
          </span>
        </div>
      </div>
    </aside>
  );
}
