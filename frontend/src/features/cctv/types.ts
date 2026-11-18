export type CameraStatus = "online" | "offline";

export type Camera = {
  id: string;
  name: string;
  area: string;
  status: CameraStatus;
};
