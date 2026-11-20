export type OccupancyShare = {
  zone: string;
  count: number;
  percent: number;
  // color: string;
};

export type ViolationShare = {
  type: string;
  count: number;
  percent: number;
  color: string;
};

export type OccupancyComposition = {
  total: number;
  byZone: OccupancyShare[];
  // violationsTotal: number;
  // byViolationType: ViolationShare[];
};
