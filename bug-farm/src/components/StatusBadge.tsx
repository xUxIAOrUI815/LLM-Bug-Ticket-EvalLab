import { Badge } from "./ui/badge";
import type { BadgeProps } from "./ui/badge";
import type { RunStatus, SampleStatus } from "../lib/runs";

interface StatusBadgeProps extends BadgeProps {
  status: RunStatus | SampleStatus | string;
}

const statusConfig: Record<string, { variant: BadgeProps["variant"]; label: string }> = {
  pending: { variant: "secondary", label: "Pending" },
  running: { variant: "info", label: "Running" },
  processing: { variant: "info", label: "Processing" },
  completed: { variant: "success", label: "Completed" },
  failed: { variant: "destructive", label: "Failed" },
  cancelled: { variant: "warning", label: "Cancelled" },
  skipped: { variant: "secondary", label: "Skipped" },
};

export function StatusBadge({ status, ...props }: StatusBadgeProps) {
  const config = statusConfig[status] || { variant: "outline", label: status };
  
  return (
    <Badge variant={config.variant} {...props}>
      {config.label}
    </Badge>
  );
}
