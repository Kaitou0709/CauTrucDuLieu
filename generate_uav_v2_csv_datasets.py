# -*- coding: utf-8 -*-
"""
SCRIPT KHỞI TẠO KHO DỮ LIỆU CSV CHO CHƯƠNG TRÌNH LẬP LỊCH BAY UAV (BẢN V2 HOÀN CHỈNH)
Mỗi chuyến bay gồm: Mã UAV, Giờ nộp đơn, Giờ cất cánh, Giờ hạ cánh (DD/MM/YYYY HH:MM),
Điểm bay (Khu-A / Khu-B / Khu-C), Độ cao (60m / 90m / 120m) và Nhiệm vụ.
"""

import os
import random
import sys
from datetime import datetime, timedelta

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_V2_ROOT = os.path.join(BASE_DIR, "uav_v2_cmd_datasets")

LOCATIONS = ["Khu-A", "Khu-B", "Khu-C"]
ALTITUDE_LEVELS = [60, 90, 120]
MISSIONS = [
    "Giao thuốc y tế",
    "Cứu hộ khẩn cấp",
    "Vận chuyển máu",
    "Giao hàng liên trạm",
    "Kiểm tra đường điện",
    "Khảo sát bản đồ",
    "Tuần tra an ninh",
    "Quan trắc môi trường",
    "Giám sát nông nghiệp",
]

BASE_V2_DT = datetime(2026, 12, 1, 8, 0)


def fmt_dt(dt):
    return dt.strftime("%d/%m/%Y %H:%M")


def _merge_sort_by_submit_min(rows):
    """Sắp xếp nhật ký sự kiện mô phỏng theo thời điểm khách nộp đơn `submit_min` tăng dần."""
    n = len(rows)
    if n <= 1:
        return rows
    mid = n // 2
    left = _merge_sort_by_submit_min(rows[:mid])
    right = _merge_sort_by_submit_min(rows[mid:])
    merged = []
    i = 0
    j = 0
    while i < len(left) and j < len(right):
        if left[i][0] <= right[j][0]:
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1
    while i < len(left):
        merged.append(left[i])
        i += 1
    while j < len(right):
        merged.append(right[j])
        j += 1
    return merged


def write_demo_v2_csv(filepath):
    rows = [
        # Đợt 1: Lúc 01/12/2026 08:00
        ("UAV-01", "01/12/2026 08:00", "01/12/2026 08:30", "01/12/2026 11:00", "Khu-A", 60,  "Giao thuốc y tế",      0),
        ("UAV-02", "01/12/2026 08:05", "01/12/2026 09:00", "01/12/2026 10:30", "Khu-B", 60,  "Tuần tra an ninh",     0),  # Cùng giờ & cùng 60m với UAV-01 nhưng KHÁC điểm bay (Khu-B) -> OK!
        ("UAV-03", "01/12/2026 08:10", "01/12/2026 09:00", "03/12/2026 16:00", "Khu-A", 90,  "Khảo sát bản đồ",      0),  # Cùng Khu-A nhưng khác độ cao (90m) -> OK!
        ("UAV-04", "01/12/2026 08:15", "01/12/2026 09:30", "01/12/2026 10:30", "Khu-A", 60,  "Giao hàng liên trạm",  0),  # Trùng cả Giờ + Điểm bay Khu-A + Độ cao 60m với UAV-01 -> Từ chối!
        # Đợt 2: Sang ngày 03/12/2026 08:00 -> UAV-01 & UAV-02 (hạ cánh ngày 01/12) TỰ ĐỘNG BỊ XÓA!
        ("UAV-05", "03/12/2026 08:00", "03/12/2026 08:30", "03/12/2026 18:00", "Khu-A", 60,  "Kiểm tra đường điện",  1),  # Khu-A 60m đã trống nhờ xóa UAV-01 -> OK!
        ("UAV-06", "03/12/2026 08:10", "03/12/2026 09:00", "04/12/2026 08:00", "Khu-A", 90,  "Cứu hộ khẩn cấp",      1),  # Trùng Khu-A 90m với UAV-03 -> Tự đổi sang tầng 120m tại Khu-A!
        ("UAV-07", "03/12/2026 08:20", "03/12/2026 10:00", "05/12/2026 15:00", "Khu-A", 90,  "Quan trắc môi trường", 1),  # Khu-A kín cả 3 tầng 60/90/120m -> Tự dời giờ tại Khu-A!
        # Đợt 3: Sang ngày 04/12/2026 10:00 -> UAV-03, UAV-05, UAV-06 đều đã hạ cánh (< 04/12 10:00) -> TỰ ĐỘNG BỊ XÓA!
        ("UAV-08", "04/12/2026 10:00", "04/12/2026 10:30", "05/12/2026 12:00", "Khu-A", 60,  "Vận chuyển máu",       1),
        ("UAV-09", "04/12/2026 10:05", "04/12/2026 11:00", "06/12/2026 09:00", "Khu-A", 90,  "Khảo sát bản đồ",      1),
        ("UAV-10", "04/12/2026 10:10", "05/12/2026 08:00", "06/12/2026 17:00", "Khu-B", 60,  "Giám sát nông nghiệp", 1),
    ]
    with open(filepath, "w", encoding="utf-8-sig") as f:
        f.write("uav_id,submit_time,start_time,end_time,location,altitude,mission,auto_resolve\n")
        for r in rows:
            f.write(f"{r[0]},{r[1]},{r[2]},{r[3]},{r[4]},{r[5]},{r[6]},{r[7]}\n")


def write_multiday_flights_csv(filepath, n_flights, total_days, min_dur_mins, max_dur_mins, seed):
    rng = random.Random(seed)
    total_mins = int(total_days * 1440)
    raw_rows = []
    for _ in range(n_flights):
        submit_m = (rng.randint(0, total_mins // 15)) * 15
        lead_m = (rng.randint(0, (4 * 1440) // 15)) * 15
        start_m = submit_m + lead_m
        dur_m = (rng.randint(max(1, min_dur_mins // 15), max(2, max_dur_mins // 15))) * 15
        end_m = start_m + dur_m
        loc = LOCATIONS[rng.randint(0, len(LOCATIONS) - 1)]
        alt = ALTITUDE_LEVELS[rng.randint(0, len(ALTITUDE_LEVELS) - 1)]
        mission = MISSIONS[rng.randint(0, len(MISSIONS) - 1)]
        raw_rows.append((submit_m, start_m, end_m, loc, alt, mission))

    sorted_rows = _merge_sort_by_submit_min(raw_rows)
    with open(filepath, "w", encoding="utf-8-sig") as f:
        f.write("uav_id,submit_time,start_time,end_time,location,altitude,mission,auto_resolve\n")
        for idx, r in enumerate(sorted_rows, start=1):
            sub_s = fmt_dt(BASE_V2_DT + timedelta(minutes=r[0]))
            st_s = fmt_dt(BASE_V2_DT + timedelta(minutes=r[1]))
            en_s = fmt_dt(BASE_V2_DT + timedelta(minutes=r[2]))
            f.write(f"UAV-{idx:05d},{sub_s},{st_s},{en_s},{r[3]},{r[4]},{r[5]},1\n")
    return sorted_rows[-1][0] if sorted_rows else 0


def write_active_queries_csv(filepath, n_queries, final_submit_m, horizon_ahead_mins, seed):
    rng = random.Random(seed)
    with open(filepath, "w", encoding="utf-8-sig") as f:
        f.write("query_id,q_start_time,q_end_time,q_location\n")
        for i in range(1, n_queries + 1):
            ql_m = final_submit_m + rng.randint(-1440, int(horizon_ahead_mins))
            qd_m = rng.randint(60, 720)
            loc = LOCATIONS[rng.randint(0, len(LOCATIONS) - 1)]
            ql_s = fmt_dt(BASE_V2_DT + timedelta(minutes=ql_m))
            qr_s = fmt_dt(BASE_V2_DT + timedelta(minutes=ql_m + qd_m))
            f.write(f"Q-{i:04d},{ql_s},{qr_s},{loc}\n")


def generate_all_v2_csv_datasets(
    sizes=(100, 500, 1000, 5000, 10000),
    num_runs=5,
    num_queries=200,
    scenario_n=500,
    verbose=True,
):
    by_size_dir = os.path.join(DATASET_V2_ROOT, "by_size")
    queries_dir = os.path.join(by_size_dir, "queries")
    by_scenario_dir = os.path.join(DATASET_V2_ROOT, "by_scenario")
    results_dir = os.path.join(DATASET_V2_ROOT, "results")

    for d in (DATASET_V2_ROOT, by_size_dir, queries_dir, by_scenario_dir, results_dir):
        os.makedirs(d, exist_ok=True)

    write_demo_v2_csv(os.path.join(DATASET_V2_ROOT, "demo_v2_multiday.csv"))

    for n in sizes:
        total_days = max(30, n // 15)
        for run_idx in range(1, num_runs + 1):
            last_sub_m = write_multiday_flights_csv(
                os.path.join(by_size_dir, f"uav_v2_N{n}_run{run_idx}.csv"),
                n, total_days, 1440, 8640, 2000 * n + run_idx
            )
            write_active_queries_csv(
                os.path.join(queries_dir, f"queries_v2_N{n}_run{run_idx}.csv"),
                num_queries, last_sub_m, 14400, 7000 * n + run_idx
            )

    scenarios = [
        ("scenario_A_ngan_han",   365, 120,  1440),  # Chuyến ngắn 2 giờ - 1 ngày
        ("scenario_B_trung_han",  365, 1440, 4320),  # Chuyến vừa 1 - 3 ngày
        ("scenario_C_dai_han",    180, 2880, 7200),  # Chuyến dài cao điểm 2 - 5 ngày
    ]
    for code, total_days, min_m, max_m in scenarios:
        for run_idx in range(1, num_runs + 1):
            write_multiday_flights_csv(
                os.path.join(by_scenario_dir, f"{code}_run{run_idx}.csv"),
                scenario_n, total_days, min_m, max_m, total_days * 100 + run_idx
            )

    if verbose:
        print(f"Đã tạo xong kho dữ liệu CSV (Ngày/Giờ + Điểm bay) tại: {DATASET_V2_ROOT}")


if __name__ == "__main__":
    generate_all_v2_csv_datasets()
