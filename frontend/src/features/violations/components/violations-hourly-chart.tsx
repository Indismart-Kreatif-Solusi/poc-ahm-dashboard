"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useViolationsHourly } from "@/features/violations/hooks/use-violations-hourly";

export function ViolationsHourlyChart() {
  const { data, isLoading, isError, error } = useViolationsHourly();

  return (
    <Card>
      <CardHeader>
        <CardTitle>Pelanggaran per Jam</CardTitle>
        <CardDescription>Contoh chart: data dari mock lewat React Query</CardDescription>
      </CardHeader>
      <CardContent>
        {isLoading && <Skeleton className="h-72 w-full" />}

        {isError && (
          <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>
        )}

        {data && (
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
                <XAxis dataKey="hour" tickLine={false} axisLine={false} fontSize={12} />
                <YAxis allowDecimals={false} tickLine={false} axisLine={false} fontSize={12} />
                <Tooltip />
                <Legend />
                <Bar
                  dataKey="noPpe"
                  name="Tanpa APD"
                  fill="var(--brand-ungu)"
                  radius={[4, 4, 0, 0]}
                />
                <Bar
                  dataKey="restrictedZone"
                  name="Masuk zona terlarang"
                  fill="var(--brand-lavender)"
                  radius={[4, 4, 0, 0]}
                />
                <Bar
                  dataKey="overLimit"
                  name="Lewat batas aman"
                  fill="var(--brand-teal)"
                  radius={[4, 4, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
