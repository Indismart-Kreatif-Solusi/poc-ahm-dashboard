export type AreaZone = {
  id: number;
  name: string;
  occupancy: number;
  capacity: number;
  percent: number;
};

export type AreaMapData = {
  floor: string;
  zones: AreaZone[];
};
