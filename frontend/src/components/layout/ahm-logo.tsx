import Image from "next/image";

export function AhmLogo() {
  return (
    <div className="flex size-10 shrink-0 items-center justify-center rounded-xl border bg-card p-1 shadow-xs">
      <Image
        src="/images/ahm-logo.png"
        alt="AHM Logo"
        width={32}
        height={32}
        className="object-contain"
        priority
      />
    </div>
  );
}

