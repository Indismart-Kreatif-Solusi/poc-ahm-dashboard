"use client";

import { useState } from "react";

import { useCameras } from "@/features/cctv/hooks/use-cameras";
import type { Camera } from "@/features/cctv/types";
import { useAreaFilter } from "@/features/dashboard/components/area-filter-provider";
import type { Detection } from "@/features/detection-history/types";
import { CameraFormDialog } from "@/features/live-view/components/camera-form-dialog";
import { CameraGridCard } from "@/features/live-view/components/camera-grid-card";
import { LatestViolationCard } from "@/features/live-view/components/latest-violation-card";
import { CameraTableCard, ZoneTableCard } from "@/features/live-view/components/manage-tables";
import { RecentViolationsCard } from "@/features/live-view/components/recent-violations-card";
import { SnapshotDialog } from "@/features/detection-history/components/snapshot-dialog";
import { ZoneFormDialog } from "@/features/live-view/components/zone-form-dialog";
import { useZones } from "@/features/zones/hooks/use-zones";
import type { Zone } from "@/features/zones/types";

type DialogState<T> = { open: boolean; item: T | null };

export function LiveViewContent() {
  const { areaId } = useAreaFilter();
  const [snapshotItem, setSnapshotItem] = useState<Detection | null>(null);
  const [cameraDialog, setCameraDialog] = useState<DialogState<Camera>>({
    open: false,
    item: null,
  });
  const [zoneDialog, setZoneDialog] = useState<DialogState<Zone>>({ open: false, item: null });

  // C1 — satu request untuk grid & tabel; filter area grid dihitung di sini.
  const cameras = useCameras();
  // Z1 — cache yang sama dengan chip filter area di atas.
  const zones = useZones();

  const gridCameras = cameras.data?.filter(
    (camera) => areaId === null || camera.zone.id === areaId,
  );

  return (
    <>
      <div className="flex flex-col gap-3 xl:flex-row xl:items-stretch xl:gap-4">
        <CameraGridCard
          cameras={gridCameras}
          error={cameras.error}
          onRetry={() => cameras.refetch()}
          className="min-w-0 flex-1"
        />
        <div className="flex w-full shrink-0 flex-col gap-3 xl:w-[400px] 2xl:w-[480px]">
          <LatestViolationCard zoneId={areaId} onOpenSnapshot={setSnapshotItem} />
          <RecentViolationsCard
            zoneId={areaId}
            onOpenSnapshot={setSnapshotItem}
            className="xl:flex-1"
          />
        </div>
      </div>

      <div className="grid gap-3 xl:grid-cols-2">
        <CameraTableCard
          data={cameras.data}
          meta={cameras.meta}
          error={cameras.error}
          onRetry={() => cameras.refetch()}
          onAdd={() => setCameraDialog({ open: true, item: null })}
          onEdit={(camera) => setCameraDialog({ open: true, item: camera })}
        />
        <ZoneTableCard
          data={zones.data}
          meta={zones.meta}
          error={zones.error}
          onRetry={() => zones.refetch()}
          onAdd={() => setZoneDialog({ open: true, item: null })}
          onEdit={(zone) => setZoneDialog({ open: true, item: zone })}
        />
      </div>

      <CameraFormDialog
        open={cameraDialog.open}
        onOpenChange={(open) => setCameraDialog((state) => ({ ...state, open }))}
        camera={cameraDialog.item}
        zones={zones.data ?? []}
      />
      <ZoneFormDialog
        open={zoneDialog.open}
        onOpenChange={(open) => setZoneDialog((state) => ({ ...state, open }))}
        zone={zoneDialog.item}
      />
      <SnapshotDialog detection={snapshotItem} onClose={() => setSnapshotItem(null)} />
    </>
  );
}
