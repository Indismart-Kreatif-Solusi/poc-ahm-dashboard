export type OccupancyShare = {
  zone: string;
  percent: number;
};

export type OccupancyComposition = {
  total: number;
  byZone: OccupancyShare[];
};
