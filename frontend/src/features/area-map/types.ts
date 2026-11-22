// Posisi kotak zona di atas denah, dalam persen (0-100) terhadap lebar dan tinggi gambar
export type ZoneBounds = {
  x: number;
  y: number;
  width: number;
  height: number;
};

export type AreaZone = {
  id: number;
  name: string;
  occupancy: number;
  capacity: number;
  percent: number;
  bounds: ZoneBounds;
};

export type AreaMapData = {
  floor: string;
  zones: AreaZone[];
};