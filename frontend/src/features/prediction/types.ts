export type PredictionPoint = {
  time: string; // contoh: "16:35"
  actual: number | null; // null setelah "Sekarang"
  predicted: number | null; // null sebelum "Sekarang"
};

export type OccupancyPrediction = {
  capacity: number;
  accuracy: number; // akurasi 7 hari, dalam persen
  now: { time: string; count: number };
  peakTime: string;
  peakCount: number;
  points: PredictionPoint[];
};