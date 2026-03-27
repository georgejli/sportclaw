import { Skeleton } from "@/components/ui/skeleton";

export default function LoadingMessage() {
  return (
    <div className="flex justify-start">
      <div className="max-w-[80%] space-y-3">
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-primary" />
          Analyzing your question...
        </div>
        <Skeleton className="h-4 w-[300px]" />
        <Skeleton className="h-4 w-[250px]" />
        <Skeleton className="h-4 w-[200px]" />
      </div>
    </div>
  );
}
