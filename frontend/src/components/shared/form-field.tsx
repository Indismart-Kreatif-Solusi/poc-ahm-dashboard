import { cn } from "@/lib/utils";
import { Label } from "@/components/ui/label";

type FormFieldProps = {
  id: string;
  label: string;
  hint?: string;
  error?: string;
  className?: string;
  children: React.ReactNode;
};

/** Label + input + teks bantuan/error di bawahnya (pola form di modal Figma). */
export function FormField({ id, label, hint, error, className, children }: FormFieldProps) {
  return (
    <div className={cn("grid gap-1.5", className)}>
      <Label htmlFor={id}>{label}</Label>
      {children}
      {(error || hint) && (
        <p
          id={`${id}-hint`}
          className={cn("text-xs", error ? "text-status-danger" : "text-muted-foreground")}
        >
          {error ?? hint}
        </p>
      )}
    </div>
  );
}

/** Banner error umum di atas tombol form. */
export function FormError({ message }: { message?: string }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-lg bg-status-danger/10 px-3 py-2 text-xs text-status-danger">
      {message}
    </p>
  );
}
