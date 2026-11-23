"use client";

import { createContext, useContext, useState } from "react";

type AreaFilterValue = {
  areaId: number | null; // null = semua area
  setAreaId: (areaId: number | null) => void;
};

const AreaFilterContext = createContext<AreaFilterValue | null>(null);

export function AreaFilterProvider({ children }: { children: React.ReactNode }) {
  const [areaId, setAreaId] = useState<number | null>(null);

  return <AreaFilterContext value={{ areaId, setAreaId }}>{children}</AreaFilterContext>;
}

export function useAreaFilter() {
  const context = useContext(AreaFilterContext);

  if (!context) {
    throw new Error("useAreaFilter harus dipakai di dalam AreaFilterProvider");
  }

  return context;
}
