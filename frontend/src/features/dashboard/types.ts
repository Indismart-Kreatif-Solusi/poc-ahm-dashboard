export type DashboardSummary = {
  occupancy: {
    current: number;
    capacity: number;
    percent: number;
    busiestZone: string;
    busiestPercent: number;
  };
  livePeople: { count: number; trendPercent: number; peakCount: number; peakTime: string };
  violations: {
    total: number;
    trendPercent: number;
    noPpe: number;
    restrictedZone: number;
    overLimit: number;
  };
  compliance: { rate: number; target: number; compliant: number; total: number };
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
