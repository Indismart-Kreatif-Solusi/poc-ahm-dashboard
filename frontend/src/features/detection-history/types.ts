export type DetectionStatus = "open" | "processing" | "done";

export type Detection = {
  id: string;
  time: string;
  area: string;
  type: string;
  detail: string;
  camera: string;
  status: DetectionStatus;
};
