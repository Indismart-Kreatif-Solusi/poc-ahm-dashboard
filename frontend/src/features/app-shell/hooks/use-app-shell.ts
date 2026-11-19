import { useQuery } from "@tanstack/react-query";

import { getAppShell } from "@/features/app-shell/services/app-shell-service";

export function useAppShell() {
  return useQuery({
    queryKey: ["app-shell"],
    queryFn: getAppShell,
  });
}
