"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { flushSync } from "react-dom";

type ViewTransitionDocument = Document & {
  startViewTransition?: (update: () => void) => unknown;
};

// Jalankan perubahan dengan animasi bawaan browser. Tanpa dukungan atau bila animasi dimatikan, langsung berganti.
function runWithTransition(update: () => void) {
  const doc = document as ViewTransitionDocument;
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  if (!doc.startViewTransition || reduceMotion) {
    update();
    return;
  }

  doc.startViewTransition(() => {
    flushSync(update);
  });
}

type ExpandState = {
  expandedId: string | null;
  setExpandedId: (id: string | null) => void;
};

const ExpandContext = createContext<ExpandState | null>(null);
const CardIdContext = createContext<string | null>(null);

// Menyimpan kartu mana yang sedang diperbesar (hanya satu pada satu waktu)
export function ExpandableCardsProvider({ children }: { children: React.ReactNode }) {
  const [expandedId, setExpandedIdState] = useState<string | null>(null);

  const setExpandedId = useCallback((id: string | null) => {
    runWithTransition(() => setExpandedIdState(id));
  }, []);

  // Tekan Esc untuk memperkecil lagi
  useEffect(() => {
    if (!expandedId) return;

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setExpandedId(null);
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [expandedId, setExpandedId]);

  const value = useMemo(() => ({ expandedId, setExpandedId }), [expandedId, setExpandedId]);

  return <ExpandContext.Provider value={value}>{children}</ExpandContext.Provider>;
}

export function useExpandedCardId() {
  return useContext(ExpandContext)?.expandedId ?? null;
}

// Pembungkus yang memberi "nama" pada kartu di dalamnya
export function ExpandableCard({ id, children }: { id: string; children: React.ReactNode }) {
  return <CardIdContext.Provider value={id}>{children}</CardIdContext.Provider>;
}

// Dipakai DashboardCard dan isi kartu. Di luar ExpandableCard: canExpand false, tombol tidak berfungsi.
export function useCardExpand() {
  const state = useContext(ExpandContext);
  const id = useContext(CardIdContext);

  const canExpand = state !== null && id !== null;
  const expanded = state !== null && id !== null && state.expandedId === id;

  const toggle = useCallback(() => {
    if (!state || !id) return;
    state.setExpandedId(state.expandedId === id ? null : id);
  }, [state, id]);

  return { id, canExpand, expanded, toggle };
}