export type OccupancyPoint = {
  time: string;
  actual: number | null;
  predicted: number | null;
};

export type OccupancyPrediction = {
  capacity: number;
  peakTime: string;
  peakCount: number;
  accuracy: number;
  points: OccupancyPoint[];
};
