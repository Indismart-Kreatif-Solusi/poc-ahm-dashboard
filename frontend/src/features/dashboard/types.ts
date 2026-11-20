export type OccupancySummary = {
  current: number;
  capacity: number;
  percent: number;
  busiestZone: string;
  busiestPercent: number;
  startTime: string;
};

export type LivePeopleSummary = {
  count: number;
  trendPercent: number;
  trendWindowMinutes: number;
  peakCount: number;
  peakTime: string;
  series: number[];
};

export type ViolationsSummary = {
  total: number;
  trendPercent: number;
  restrictedZone: number;
  overLimit: number;
  series: number[];
};

export type DashboardSummary = {
  occupancy: OccupancySummary;
  violations: ViolationsSummary;
};
