from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.envelope import ok
from app.deps import CurrentUser, DbSession, use_repeatable_read
from app.schemas.common import ID_MAX, ID_MIN, IsoDate
from app.schemas.occupancy import (
    OccupancySummaryData,
    OccupancyTimeseriesData,
    OccupancyZonesResponse,
)
from app.schemas.responses import ErrorResponse, SuccessResponse
from app.services import master, occupancy
from app.services.periods import Granularity, PeriodName

router = APIRouter(
    prefix="/occupancy",
    tags=["occupancy"],
    dependencies=[Depends(use_repeatable_read)],
    responses={
        401: {
            "model": ErrorResponse,
            "description": "`TOKEN_EXPIRED`: bearer kedaluwarsa; `UNAUTHORIZED`: bearer, sesi, atau user ditolak.",
        },
        404: {"model": ErrorResponse, "description": "`NOT_FOUND`: zona filter tidak ditemukan atau tidak aktif"},
    },
)


@router.get(
    "/summary",
    response_model=None,
    responses={
        200: {"model": SuccessResponse[OccupancySummaryData], "description": "Ringkasan okupansi"},
    },
)
def occupancy_summary(
    _: CurrentUser,
    session: DbSession,
    period: Annotated[PeriodName, Query()] = "today",
    start_date: Annotated[IsoDate | None, Query()] = None,
    end_date: Annotated[IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ID_MIN, le=ID_MAX)] = None,
) -> dict:
    """`current_count` dan peringkat zona memakai isi pada `as_of`, dihitung
    dari titik tersepi 24 jam terakhir, terlepas dari periode terpilih. `peak`,
    `entries`, dan `exits` memakai periode terpilih hingga batas `as_of`.

    `peak` bernilai `null` jika tidak tersedia. Persentase perubahan 15 menit
    dan perubahan jumlah masuk terhadap periode pembanding bernilai `null`
    jika pembanding tidak ada atau nol. `highest_zone` tetap objek dengan
    `id=0`, `name="-"`, dan `utilization_pct=0.0` jika tidak ada zona.
    """
    if zone_id is not None:
        master.ensure_zone(session, zone_id)
    return ok(
        occupancy.summary(
            session,
            period=period,
            start_date=start_date,
            end_date=end_date,
            zone_id=zone_id,
        )
    )


@router.get(
    "/zones",
    response_model=None,
    responses={
        200: {"model": OccupancyZonesResponse, "description": "Okupansi per zona dan total zona dalam cakupan"},
    },
)
def occupancy_zones(
    _: CurrentUser,
    session: DbSession,
    period: Annotated[PeriodName, Query()] = "today",
    start_date: Annotated[IsoDate | None, Query()] = None,
    end_date: Annotated[IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ID_MIN, le=ID_MAX)] = None,
) -> dict:
    """Periode terpilih hanya memengaruhi `peak`, yang bernilai `null` jika
    tidak tersedia. `current_count` dan `meta.total_current` adalah isi pada
    `meta.as_of`, dihitung dari titik tersepi 24 jam terakhir. Tiap baris
    memakai titik tersepi zonanya, sedangkan `meta.total_current` memakai titik
    tersepi gabungan, sehingga bisa lebih kecil dari jumlah `current_count`
    tiap baris. `share_of_total_pct` memakai jumlah baris, dibagi dalam satuan
    0,1 poin persentase agar berjumlah 100% jika jumlahnya positif, atau 0% per
    zona jika nol.

    Zona diurutkan menurut rasio okupansi terhadap kapasitas sebelum
    pembulatan (tertinggi dulu), lalu `sort_order` dan ID jika sama.
    Kamera diurutkan menurut panjang kode, lalu kode. Tanpa zona dalam
    cakupan, `data` berupa array kosong dan `meta` tetap disertakan.
    """
    if zone_id is not None:
        master.ensure_zone(session, zone_id)
    data, meta = occupancy.zones(
        session,
        period=period,
        start_date=start_date,
        end_date=end_date,
        zone_id=zone_id,
    )
    return ok(data, meta)


@router.get(
    "/timeseries",
    response_model=None,
    responses={
        200: {"model": SuccessResponse[OccupancyTimeseriesData], "description": "Deret waktu okupansi"},
    },
)
def occupancy_timeseries(
    _: CurrentUser,
    session: DbSession,
    period: Annotated[PeriodName, Query()] = "today",
    start_date: Annotated[IsoDate | None, Query()] = None,
    end_date: Annotated[IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ID_MIN, le=ID_MAX)] = None,
    granularity: Annotated[Granularity | None, Query()] = None,
) -> dict:
    """`now` adalah waktu snapshot, bukan akhir periode terpilih. Bucket
    diurutkan dari awal ke akhir periode; `in` dan `out` adalah arus dalam
    bucket. `occupancy` adalah isi seluruh zona dalam cakupan pada akhir bucket
    (atau saat `now` untuk bucket berjalan), dihitung dari titik tersepi 24 jam
    terakhir. Bucket tanpa arus tetap disertakan. Pada tengah malam persis,
    satu bucket berisi isi saat itu ditambahkan untuk periode yang mengikuti
    hari ini, bukan periode historis yang sudah berakhir. Offset historis Jakarta yang
    bukan kelipatan menit direpresentasikan dalam UTC.
    """
    if zone_id is not None:
        master.ensure_zone(session, zone_id)
    return ok(
        occupancy.timeseries(
            session,
            period=period,
            start_date=start_date,
            end_date=end_date,
            zone_id=zone_id,
            granularity=granularity,
        )
    )