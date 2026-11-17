import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export type StatusType = "danger" | "warning" | "safe";

const STATUS_CONFIG: Record<StatusType, { label: string; className: string }> = {
  danger: {
    label: "Terbuka",
    className: "bg-status-danger/10 text-status-danger",
  },
  warning: {
    label: "Diproses",
    className: "bg-status-warning/10 text-status-warning",
  },
  safe: {
    label: "Selesai",
    className: "bg-status-safe/10 text-status-safe",
  },
};

type StatusBadgeProps = {
  status: StatusType;
  label?: string; // opsional, kalau mau teks lain (misal "Kritis")
  className?: string;
};

export function StatusBadge({ status, label, className }: StatusBadgeProps) {
  const config = STATUS_CONFIG[status];

  return <Badge className={cn(config.className, className)}>{label ?? config.label}</Badge>;
}
