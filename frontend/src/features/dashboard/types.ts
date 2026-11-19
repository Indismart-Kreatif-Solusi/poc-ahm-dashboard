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
  noPpe: number;
  restrictedZone: number;
  overLimit: number;
  series: number[];
};

export type ComplianceSummary = {
  rate: number;
  target: number;
  compliant: number;
  total: number;
};

export type DashboardSummary = {
  occupancy: OccupancySummary;
  livePeople: LivePeopleSummary;
  violations: ViolationsSummary;
  compliance: ComplianceSummary;
};

export type AreaZone = {
  id: number;
  name: string;
  occupancy: number;
  capacity: number;
  percent: number;
  riskScore: number;
};

export type AreaMapData = {
  floor: string;
  zones: AreaZone[];
};
