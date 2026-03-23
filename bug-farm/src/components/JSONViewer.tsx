import React, { useState } from "react";
import { cn } from "./ui/button";

interface JSONViewerProps {
  data: unknown;
  className?: string;
  collapsed?: boolean;
}

export function JSONViewer({ data, className, collapsed = true }: JSONViewerProps) {
  const [isCollapsed, setIsCollapsed] = useState(collapsed);
  
  const jsonString = JSON.stringify(data, null, 2);
  const lines = jsonString.split("\n");
  
  if (lines.length > 20 && isCollapsed) {
    return (
      <div className={cn("relative rounded-md bg-muted p-4 font-mono text-sm", className)}>
        <button
          onClick={() => setIsCollapsed(false)}
          className="absolute top-2 right-2 text-xs text-muted-foreground hover:text-foreground"
        >
          Expand
        </button>
        <pre className="line-clamp-10">{jsonString.slice(0, 500)}...</pre>
      </div>
    );
  }
  
  return (
    <div className={cn("relative rounded-md bg-muted p-4 font-mono text-sm overflow-auto max-h-96", className)}>
      {lines.length > 20 && !isCollapsed && (
        <button
          onClick={() => setIsCollapsed(true)}
          className="absolute top-2 right-2 text-xs text-muted-foreground hover:text-foreground"
        >
          Collapse
        </button>
      )}
      <pre>{jsonString}</pre>
    </div>
  );
}

interface JSONDiffViewerProps {
  left: unknown;
  right: unknown;
  className?: string;
}

export function JSONDiffViewer({ left, right, className }: JSONDiffViewerProps) {
  const leftStr = JSON.stringify(left, null, 2);
  const rightStr = JSON.stringify(right, null, 2);
  
  const leftLines = leftStr.split("\n");
  const rightLines = rightStr.split("\n");
  const maxLines = Math.max(leftLines.length, rightLines.length);
  
  return (
    <div className={cn("grid grid-cols-2 gap-4", className)}>
      <div className="rounded-md bg-muted p-4 font-mono text-sm overflow-auto max-h-96">
        <div className="font-semibold mb-2 text-blue-600">Predicted</div>
        <pre>{leftStr}</pre>
      </div>
      <div className="rounded-md bg-muted p-4 font-mono text-sm overflow-auto max-h-96">
        <div className="font-semibold mb-2 text-green-600">Gold Standard</div>
        <pre>{rightStr}</pre>
      </div>
    </div>
  );
}
