import { cn } from "@/lib/utils";

type InitialsAvatarProps = {
  initials: string;
  className?: string;
};

export function InitialsAvatar({ initials, className }: InitialsAvatarProps) {
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full bg-brand-lavender/30 font-medium text-brand-ungu",
        className,
      )}
    >
      {initials}
    </span>
  );
}
