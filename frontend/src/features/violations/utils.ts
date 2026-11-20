import type { ViolationHourly } from "@/features/violations/types";
import { VIOLATION_SERIES } from "@/lib/chart-colors";

// Shift malam: jam 22 sampai 05 (pengaturan tampilan, bukan data)
const NIGHT_SHIFT_START_HOUR = 22;
const NIGHT_SHIFT_END_HOUR = 5;

const hourNumber = (hour: string) => parseInt(hour, 10);

// "17" atau "17:00" menjadi "17"
export const hourLabel = (hour: string) => hour.slice(0, 2);

// "17" atau "17:00" menjadi "17:00"
export const formatHour = (hour: string) => `${hourLabel(hour)}:00`;

export const isNightHour = (hour: string) => {
  const value = hourNumber(hour);
  return value >= NIGHT_SHIFT_START_HOUR || value <= NIGHT_SHIFT_END_HOUR;
};

export const isMidnight = (hour: string) => hourNumber(hour) === 0;

export const totalOf = (row: ViolationHourly) =>
  VIOLATION_SERIES.reduce((sum, series) => sum + row[series.key], 0);

export const peakOf = (row: ViolationHourly) =>
  Math.max(...VIOLATION_SERIES.map((series) => row[series.key]));

const sumOf = (rows: ViolationHourly[]) => rows.reduce((sum, row) => sum + totalOf(row), 0);

export function summarizeViolations(rows: ViolationHourly[]) {
  if (rows.length === 0) {
    return { total: 0, today: 0, peakHour: "", peakTotal: 0 };
  }

  // "Hari ini" dimulai dari jam 00
  const midnightIndex = rows.findIndex((row) => isMidnight(row.hour));
  const todayRows = midnightIndex === -1 ? rows : rows.slice(midnightIndex);
  const peakRow = rows.reduce((best, row) => (totalOf(row) > totalOf(best) ? row : best), rows[0]);

  return {
    total: sumOf(rows),
    today: sumOf(todayRows),
    peakHour: peakRow.hour,
    peakTotal: totalOf(peakRow),
  };
}
