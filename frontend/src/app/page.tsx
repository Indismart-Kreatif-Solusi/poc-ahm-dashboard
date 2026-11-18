import { StatusBadge, type StatusType } from "@/components/shared/status-badge";
import { Button } from "@/components/ui/button";
import { ViolationsHourlyChart } from "@/features/violations/components/violations-hourly-chart";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

type Detection = {
  time: string;
  area: string;
  type: string;
  camera: string;
  status: StatusType;
};

// Data contoh (diambil dari desain), nanti diganti data dari API
const DETECTIONS: Detection[] = [
  {
    time: "16:31",
    area: "Area Tengah",
    type: "Tanpa APD (helm)",
    camera: "CAM-B07",
    status: "danger",
  },
  {
    time: "16:24",
    area: "Ramp Masuk",
    type: "Masuk zona terlarang",
    camera: "CAM-P02",
    status: "warning",
  },
  { time: "15:58", area: "Area Tengah", type: "Okupansi > 90%", camera: "CAM-B02", status: "safe" },
];

export default function Home() {
  return (
    <main className="mx-auto max-w-4xl space-y-8 p-8">
      <header>
        <h1 className="text-2xl font-semibold text-brand-navy">AHM Safety Dashboard</h1>
        <p className="text-muted-foreground">Halaman tes komponen dan token warna.</p>
      </header>

      {/* 1. Button */}
      <section className="space-y-3">
        <h2 className="font-semibold">Button</h2>
        <div className="flex flex-wrap gap-3">
          <Button>Primary (ungu)</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="outline">Outline</Button>
          <Button variant="destructive">Destructive</Button>
        </div>
      </section>

      {/* 2. Warna status (kriteria selesai) */}
      <section className="space-y-3">
        <h2 className="font-semibold">Warna Status</h2>
        <div className="flex flex-wrap gap-3">
          <StatusBadge status="danger" />
          <StatusBadge status="warning" />
          <StatusBadge status="safe" />
        </div>
        <div className="flex flex-wrap gap-3">
          <div className="rounded-md bg-status-danger px-4 py-2 text-white">bg-status-danger</div>
          <div className="rounded-md bg-status-warning px-4 py-2 text-white">bg-status-warning</div>
          <div className="rounded-md bg-status-safe px-4 py-2 text-white">bg-status-safe</div>
        </div>
      </section>

      {/* 3. Warna brand */}
      <section className="space-y-3">
        <h2 className="font-semibold">Warna Brand</h2>
        <div className="flex flex-wrap gap-3">
          <div className="rounded-md bg-brand-ungu px-4 py-2 text-white">Ungu</div>
          <div className="rounded-md bg-brand-lavender px-4 py-2 text-brand-navy">Lavender</div>
          <div className="rounded-md bg-brand-teal px-4 py-2 text-white">Teal</div>
          <div className="rounded-md bg-brand-mint px-4 py-2 text-brand-navy">Mint</div>
          <div className="rounded-md bg-brand-navy px-4 py-2 text-white">Navy</div>
        </div>
      </section>

      {/* 4. Card + Select */}
      <section className="space-y-3">
        <h2 className="font-semibold">Card & Select</h2>
        <Card className="max-w-sm">
          <CardHeader>
            <CardTitle>Okupansi Area</CardTitle>
            <CardDescription>Pilih area yang ingin dipantau</CardDescription>
          </CardHeader>
          <CardContent>
            <Select>
              <SelectTrigger>
                <SelectValue placeholder="Pilih area" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="tengah">Area Tengah</SelectItem>
                <SelectItem value="ramp">Ramp Masuk</SelectItem>
                <SelectItem value="utara">Blok Utara</SelectItem>
              </SelectContent>
            </Select>
          </CardContent>
        </Card>
      </section>

      {/* 5. Skeleton */}
      <section className="space-y-3">
        <h2 className="font-semibold">Skeleton</h2>
        <div className="space-y-2">
          <Skeleton className="h-6 w-1/3" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-2/3" />
        </div>
      </section>

      {/* 6. Table + StatusBadge */}
      <section className="space-y-3">
        <h2 className="font-semibold">Table</h2>
        <Card>
          <CardContent className="pt-6">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Waktu</TableHead>
                  <TableHead>Area</TableHead>
                  <TableHead>Jenis Deteksi</TableHead>
                  <TableHead>Kamera</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {DETECTIONS.map((item) => (
                  <TableRow key={`${item.time}-${item.camera}`}>
                    <TableCell>{item.time}</TableCell>
                    <TableCell>{item.area}</TableCell>
                    <TableCell>{item.type}</TableCell>
                    <TableCell>{item.camera}</TableCell>
                    <TableCell>
                      <StatusBadge status={item.status} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </section>
            {/* Chart dari mock via React Query */}
      <section className="space-y-3">
        <h2 className="font-semibold">Chart</h2>
        <ViolationsHourlyChart />
      </section>
    </main>
  );
}
