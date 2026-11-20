import { Maximize2, type LucideIcon } from "lucide-react";

import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

type DashboardCardProps = {
  title: string;
  icon: LucideIcon;
  meta?: string;
  action?: React.ReactNode; // kontrol tambahan di kanan atas, misalnya dropdown area
  className?: string;
  children: React.ReactNode;
};

export function DashboardCard({
  title,
  icon: Icon,
  meta,
  action,
  className,
  children,
}: DashboardCardProps) {
  return (
    <Card size="sm" className={cn("gap-3", className)}>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Icon className="size-4 text-muted-foreground" />
          {title}
        </CardTitle>
        <CardAction className="flex items-center gap-2">
          {meta && <span className="text-xs text-muted-foreground">{meta}</span>}
          {/* Visual saja, belum ada fungsi */}
          <button
            type="button"
            aria-label={`Perbesar ${title}`}
            className="text-muted-foreground hover:text-foreground"
          >
            <Maximize2 className="size-3.5" />
          </button>
          {action}
        </CardAction>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}
