# -*- coding: utf-8 -*-
"""
CHƯƠNG TRÌNH LẬP LỊCH BAY UAV BẰNG INTERVAL TREE TĂNG CƯỜNG KÉP (`max_end` + `min_end`)
(BẢN V2 HOÀN CHỈNH — NHẬP NGÀY/THÁNG/NĂM GIỜ:PHÚT, KIỂM TRA ĐIỂM BAY & TỰ ĐỘNG XÓA LỊCH QUÁ GIỜ)

1. Cách kiểm tra trùng lịch kết hợp Thời gian + Điểm bay + Độ cao:
   - Bước 1 (Lọc Thời gian O(log n + k) trên Interval Tree): Dựa vào nhãn `max_end` để tìm nhanh
     tất cả các chuyến bay giao cắt khoảng ngày giờ `[start_time, end_time]`.
   - Bước 2 (Kiểm tra Không gian - Điểm bay & Độ cao): Trong các chuyến trùng ngày giờ vừa lấy ra,
     kiểm tra xem có chuyến nào bay CÙNG ĐIỂM BAY (`location`, VD: Khu-A) VÀ CÙNG ĐỘ CAO (`altitude`)
     hay không. Nếu khác điểm bay (VD chiếc ở Khu-A, chiếc ở Khu-B) thì hoàn toàn không va chạm!

2. Cơ chế tự động xóa lịch quá giờ hiện tại (`auto_purge_expired`):
   - Kích hoạt tự động ngay khi đồng hồ hệ thống tiến sang thời điểm mới (lúc nhận đơn đăng ký mới,
     lúc truy vấn, hoặc khi bấm đồng bộ giờ thực của máy tính `datetime.now()` trên Menu CMD).
   - Dùng nhãn `min_end` cắt tỉa O(1) mọi nhánh còn hạn (`min_end >= current_time`), chỉ thu thập
     đúng các chuyến có `end < current_time` rồi gọi hàm xóa chuẩn AVL `_delete` an toàn tuyệt đối.
"""

import math
import os
import sys
import time
from datetime import datetime, timedelta

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_V2_ROOT = os.path.join(BASE_DIR, "uav_v2_cmd_datasets")

LOCATIONS = ["Khu-A", "Khu-B", "Khu-C"]
ALTITUDE_LEVELS = [60, 90, 120]

# Mốc gốc cố định để quy đổi 1-1 giữa Ngày/Tháng/Năm Giờ:Phút và số nguyên phút
EPOCH_ORIGIN = datetime(2020, 1, 1, 0, 0)


# =====================================================================
# 1. CHUYỂN ĐỔI NGÀY/THÁNG/NĂM GIỜ:PHÚT <-> SỐ NGUYÊN PHÚT CHO CÂY
# =====================================================================
def parse_datetime_to_minutes(dt_str):
    """Chuyển chuỗi 'DD/MM/YYYY HH:MM' (hoặc 'YYYY-MM-DD HH:MM') sang số nguyên phút."""
    s = dt_str.strip()
    if len(s) == 16 and s[2] == "/" and s[5] == "/" and s[10] == " " and s[13] == ":":
        dt = datetime(int(s[6:10]), int(s[3:5]), int(s[0:2]), int(s[11:13]), int(s[14:16]))
        return int((dt - EPOCH_ORIGIN).total_seconds() // 60)
    for fmt in ("%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M", "%d-%m-%Y %H:%M"):
        try:
            dt = datetime.strptime(s, fmt)
            return int((dt - EPOCH_ORIGIN).total_seconds() // 60)
        except ValueError:
            pass
    raise ValueError(f"Sai định dạng ngày giờ '{dt_str}'! Vui lòng nhập DD/MM/YYYY HH:MM (VD: 04/12/2026 10:30).")


def format_minutes_to_str(total_minutes):
    """Chuyển số nguyên phút ngược lại thành chuỗi 'DD/MM/YYYY HH:MM'."""
    dt = EPOCH_ORIGIN + timedelta(minutes=int(total_minutes))
    return dt.strftime("%d/%m/%Y %H:%M")


def get_system_now_minutes():
    """Lấy thời điểm thực tế hiện tại từ đồng hồ máy tính (quy ra số nguyên phút)."""
    now = datetime.now().replace(second=0, microsecond=0)
    return int((now - EPOCH_ORIGIN).total_seconds() // 60)


# =====================================================================
# 2. LỚP CHUYẾN BAY UAV (CÓ NGÀY GIỜ BAY + ĐIỂM BAY + ĐỘ CAO)
# =====================================================================
class UAVFlightV2:
    def __init__(self, uav_id, submit_min, start_min, end_min, location="Khu-A",
                 altitude=60, mission="Tuần tra", auto_resolve=True):
        self.uav_id = uav_id
        self.submit_time = int(submit_min)
        self.start = int(start_min)
        self.end = int(end_min)
        self.location = location.strip()
        self.altitude = int(altitude)
        self.mission = mission
        self.auto_resolve = bool(auto_resolve)

    def overlaps(self, l, r):
        return self.start <= r and self.end >= l

    def is_expired(self, current_time_min):
        return self.end < current_time_min

    def time_range_str(self):
        return f"{format_minutes_to_str(self.start)} -> {format_minutes_to_str(self.end)}"

    def __repr__(self):
        return f"{self.uav_id}[{self.time_range_str()}, {self.location}, {self.altitude}m]"


# =====================================================================
# 3. ĐỌC / GHI FILE CSV NGÀY/GIỜ & ĐIỂM BAY (KHÔNG DÙNG PANDAS)
# =====================================================================
def load_v2_flights_from_csv(filepath):
    flights = []
    with open(filepath, "r", encoding="utf-8-sig") as f:
        skip_header = True
        for raw_line in f:
            line = raw_line.strip()
            if not line:
                continue
            if skip_header:
                skip_header = False
                continue
            parts = line.split(",")
            uav_id = parts[0].strip()
            sub_m = parse_datetime_to_minutes(parts[1])
            st_m = parse_datetime_to_minutes(parts[2])
            en_m = parse_datetime_to_minutes(parts[3])
            loc = parts[4].strip() if len(parts) > 4 and parts[4].strip() else "Khu-A"
            alt = int(float(parts[5].strip())) if len(parts) > 5 and parts[5].strip() else 60
            mission = parts[6].strip() if len(parts) > 6 and parts[6].strip() else "Tuần tra"
            auto_flag = True
            if len(parts) > 7 and parts[7].strip() in ("0", "false", "False", "n", "N"):
                auto_flag = False
            flights.append(UAVFlightV2(uav_id, sub_m, st_m, en_m, loc, alt, mission, auto_flag))
    return flights


def load_v2_queries_from_csv(filepath):
    queries = []
    with open(filepath, "r", encoding="utf-8-sig") as f:
        skip_header = True
        for raw_line in f:
            line = raw_line.strip()
            if not line:
                continue
            if skip_header:
                skip_header = False
                continue
            parts = line.split(",")
            ql = parse_datetime_to_minutes(parts[1])
            qr = parse_datetime_to_minutes(parts[2])
            loc = parts[3].strip() if len(parts) > 3 and parts[3].strip() else None
            queries.append((ql, qr, loc))
    return queries


def save_v2_flights_to_csv(filepath, flights):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8-sig") as f:
        f.write("uav_id,submit_time,start_time,end_time,location,altitude_m,mission\n")
        for fl in flights:
            f.write(
                f"{fl.uav_id},{format_minutes_to_str(fl.submit_time)},"
                f"{format_minutes_to_str(fl.start)},{format_minutes_to_str(fl.end)},"
                f"{fl.location},{fl.altitude},{fl.mission}\n"
            )


# =====================================================================
# 4. CẤU TRÚC CÂY INTERVAL TREE BẢN V2 (`max_end` + `min_end` TỪ ĐẦU)
# =====================================================================
class IntervalNodeV2:
    def __init__(self, flight):
        self.flight = flight
        self.max_end = flight.end
        self.min_end = flight.end
        self.height = 1
        self.left = None
        self.right = None


class IntervalTreeV2:
    def __init__(self):
        self.root = None
        self.size = 0
        self.last_visited_nodes = 0
        self.last_purge_visited = 0

    def _height(self, node):
        return node.height if node is not None else 0

    # Chặn Lỗi 2: Nút rỗng None có max_end = -inf và min_end = +inf
    def _max_end(self, node):
        return node.max_end if node is not None else float("-inf")

    def _min_end(self, node):
        return node.min_end if node is not None else float("inf")

    def _max3(self, a, b, c):
        m = a
        if b > m:
            m = b
        if c > m:
            m = c
        return m

    def _min3(self, a, b, c):
        m = a
        if b < m:
            m = b
        if c < m:
            m = c
        return m

    def _update_node(self, node):
        if node is None:
            return
        hl = self._height(node.left)
        hr = self._height(node.right)
        node.height = 1 + (hl if hl > hr else hr)
        node.max_end = self._max3(node.flight.end, self._max_end(node.left), self._max_end(node.right))
        node.min_end = self._min3(node.flight.end, self._min_end(node.left), self._min_end(node.right))

    def _balance_factor(self, node):
        return (self._height(node.left) - self._height(node.right)) if node is not None else 0

    def _compare_key(self, f1, f2):
        if f1.start != f2.start:
            return -1 if f1.start < f2.start else 1
        if f1.end != f2.end:
            return -1 if f1.end < f2.end else 1
        if f1.uav_id != f2.uav_id:
            return -1 if f1.uav_id < f2.uav_id else 1
        return 0

    # Chặn Lỗi 3: Luôn cập nhật nút con A trước rồi mới cập nhật nút cha mới B sau
    def _right_rotate(self, A):
        B = A.left
        B_R = B.right
        B.right = A
        A.left = B_R
        self._update_node(A)
        self._update_node(B)
        return B

    def _left_rotate(self, A):
        B = A.right
        B_L = B.left
        B.left = A
        A.right = B_L
        self._update_node(A)
        self._update_node(B)
        return B

    def _rebalance(self, node):
        self._update_node(node)
        balance = self._balance_factor(node)
        if balance > 1 and self._balance_factor(node.left) >= 0:
            return self._right_rotate(node)
        if balance > 1 and self._balance_factor(node.left) < 0:
            node.left = self._left_rotate(node.left)
            return self._right_rotate(node)
        if balance < -1 and self._balance_factor(node.right) <= 0:
            return self._left_rotate(node)
        if balance < -1 and self._balance_factor(node.right) > 0:
            node.right = self._right_rotate(node.right)
            return self._left_rotate(node)
        return node

    def insert(self, flight):
        self.root = self._insert(self.root, flight)
        self.size += 1

    def _insert(self, node, flight):
        if node is None:
            return IntervalNodeV2(flight)
        if self._compare_key(flight, node.flight) < 0:
            node.left = self._insert(node.left, flight)
        else:
            node.right = self._insert(node.right, flight)
        return self._rebalance(node)

    def find_by_id(self, uav_id):
        return self._find_by_id(self.root, uav_id)

    def _find_by_id(self, node, uav_id):
        if node is None:
            return None
        if node.flight.uav_id.upper() == uav_id.upper():
            return node.flight
        left_hit = self._find_by_id(node.left, uav_id)
        return left_hit if left_hit is not None else self._find_by_id(node.right, uav_id)

    def delete_by_id(self, uav_id):
        target = self.find_by_id(uav_id)
        if target is None:
            return None
        self.root = self._delete(self.root, target)
        self.size -= 1
        return target

    def _min_node(self, node):
        curr = node
        while curr.left is not None:
            curr = curr.left
        return curr

    def _delete(self, node, target_flight):
        if node is None:
            return None
        cmp_val = self._compare_key(target_flight, node.flight)
        if cmp_val < 0:
            node.left = self._delete(node.left, target_flight)
        elif cmp_val > 0:
            node.right = self._delete(node.right, target_flight)
        else:
            if node.left is None:
                return node.right
            if node.right is None:
                return node.left
            succ = self._min_node(node.right)
            node.flight = succ.flight
            node.right = self._delete(node.right, succ.flight)
        return self._rebalance(node)

    # Chặn Lỗi 1: Tự động xóa lịch quá giờ theo 2 pha cơ bản (Thu thập có cắt tỉa O(1) -> Xóa chuẩn AVL)
    def auto_purge_expired(self, current_time_min, removed_out=None):
        self.last_purge_visited = 0
        expired_list = []
        self._collect_expired(self.root, current_time_min, expired_list)
        for fl in expired_list:
            self.root = self._delete(self.root, fl)
            self.size -= 1
            if removed_out is not None:
                removed_out.append(fl)
        return len(expired_list)

    def _collect_expired(self, node, current_time_min, expired_list):
        # Cắt tỉa O(1): Nếu nhánh rỗng hoặc `min_end >= current_time_min` -> Cả nhánh còn hạn, bỏ qua ngay!
        if node is None or node.min_end >= current_time_min:
            return
        self.last_purge_visited += 1
        self._collect_expired(node.left, current_time_min, expired_list)
        if node.flight.is_expired(current_time_min):
            expired_list.append(node.flight)
        if node.flight.start < current_time_min:
            self._collect_expired(node.right, current_time_min, expired_list)

    def search_one(self, l, r):
        self.last_visited_nodes = 0
        curr = self.root
        while curr is not None:
            self.last_visited_nodes += 1
            if curr.flight.overlaps(l, r):
                return curr.flight
            if curr.left is not None and curr.left.max_end >= l:
                curr = curr.left
            else:
                curr = curr.right
        return None

    def search_all(self, l, r, location=None):
        """
        Bước 1: Dùng nhãn `max_end` lọc nhanh theo Thời gian [l, r] trong O(log n + k).
        Bước 2: Nếu truyền `location` (Điểm bay), lọc giữ lại đúng các chuyến bay tại điểm bay đó.
        """
        self.last_visited_nodes = 0
        out = []
        self._search_all(self.root, l, r, location, out)
        return out

    def _search_all(self, node, l, r, location, out):
        if node is None or node.max_end < l:
            return
        self.last_visited_nodes += 1
        if node.left is not None and node.left.max_end >= l:
            self._search_all(node.left, l, r, location, out)
        if node.flight.overlaps(l, r):
            if location is None or node.flight.location.upper() == location.upper():
                out.append(node.flight)
        if node.flight.start <= r and node.right is not None:
            self._search_all(node.right, l, r, location, out)

    def inorder_flights(self):
        out = []
        self._inorder(self.root, out)
        return out

    def _inorder(self, node, out):
        if node is None:
            return
        self._inorder(node.left, out)
        out.append(node.flight)
        self._inorder(node.right, out)

    def count_expired_remaining(self, current_time_min):
        cnt = 0
        for f in self.inorder_flights():
            if f.is_expired(current_time_min):
                cnt += 1
        return cnt

    def tree_height(self):
        return self._height(self.root)

    def verify_invariants(self):
        ok, _, _, _, sz = self._verify_node(self.root, None, None)
        return ok and (sz == self.size)

    def _verify_node(self, node, lower_f, upper_f):
        if node is None:
            return True, 0, float("-inf"), float("inf"), 0
        if lower_f is not None and self._compare_key(node.flight, lower_f) <= 0:
            return False, 0, 0, 0, 0
        if upper_f is not None and self._compare_key(node.flight, upper_f) >= 0:
            return False, 0, 0, 0, 0
        ok_l, h_l, max_l, min_l, sz_l = self._verify_node(node.left, lower_f, node.flight)
        ok_r, h_r, max_r, min_r, sz_r = self._verify_node(node.right, node.flight, upper_f)
        if not ok_l or not ok_r or abs(h_l - h_r) > 1:
            return False, 0, 0, 0, 0
        exp_h = 1 + (h_l if h_l > h_r else h_r)
        exp_max = self._max3(node.flight.end, max_l, max_r)
        exp_min = self._min3(node.flight.end, min_l, min_r)
        if node.height != exp_h or node.max_end != exp_max or node.min_end != exp_min:
            return False, 0, 0, 0, 0
        return True, exp_h, exp_max, exp_min, 1 + sz_l + sz_r

    def print_tree(self):
        if self.root is None:
            print("  (Cây đang rỗng)")
            return
        self._print_node(self.root, "  ", True, "ROOT")

    def _print_node(self, node, prefix, is_last, tag):
        branch = "└── " if is_last else "├── "
        f = node.flight
        print(
            f"{prefix}{branch}{tag}: [{f.time_range_str()}] ({f.uav_id}, {f.location}, {f.altitude}m) "
            f"| min_end={format_minutes_to_str(node.min_end)}, max_end={format_minutes_to_str(node.max_end)}"
        )
        next_prefix = prefix + ("    " if is_last else "│   ")
        if node.left is not None or node.right is not None:
            children = [("L", node.left), ("R", node.right)]
            for idx in range(2):
                c_tag, child = children[idx]
                last = (idx == 1)
                if child is None:
                    print(f"{next_prefix}{'└── ' if last else '├── '}{c_tag}: None")
                else:
                    self._print_node(child, next_prefix, last, c_tag)


# =====================================================================
# 5. CTDL ĐỐI CHỨNG: DANH SÁCH TUYẾN TÍNH O(n) (LINEAR SCAN)
# =====================================================================
class LinearFlightListV2:
    def __init__(self):
        self.flights = []
        self.last_visited_nodes = 0

    def insert(self, flight):
        self.flights.append(flight)

    def search_all_active(self, l, r, current_time_min, location=None):
        self.last_visited_nodes = 0
        out = []
        for f in self.flights:
            self.last_visited_nodes += 1
            if not f.is_expired(current_time_min) and f.overlaps(l, r):
                if location is None or f.location.upper() == location.upper():
                    out.append(f)
        return out


# =====================================================================
# 6. THUẬT TOÁN LẬP LỊCH TRỰC TUYẾN (KIỂM TRA GIỜ + ĐIỂM BAY + ĐỘ CAO & AUTO-PURGE)
# =====================================================================
class UAVSchedulerV2:
    def __init__(self, initial_time_min=None, safety_gap_mins=15):
        self.tree = IntervalTreeV2()
        if initial_time_min is None:
            initial_time_min = get_system_now_minutes()
        self.current_time = int(initial_time_min)
        self.safety_gap = int(safety_gap_mins)
        self.total_purged_count = 0
        self.expired_archive = []

    def sync_realtime(self, record_archive=True, verbose=True):
        """Đồng bộ đồng hồ trạm theo đúng giờ thực tế của máy tính (`datetime.now()`) và tự xóa lịch quá giờ."""
        now_m = get_system_now_minutes()
        if now_m > self.current_time:
            self.advance_to_time(now_m, record_archive=record_archive, verbose=verbose)
        return self.current_time

    def advance_to_time(self, new_time_min, record_archive=False, verbose=False):
        """Khi đồng hồ tiến sang mốc giờ mới -> Tự động dọn sạch mọi chuyến bay đã quá giờ (`end < current_time`)."""
        new_time_min = int(new_time_min)
        if new_time_min > self.current_time:
            self.current_time = new_time_min
            removed_buf = [] if record_archive else None
            purged_now = self.tree.auto_purge_expired(self.current_time, removed_out=removed_buf)
            self.total_purged_count += purged_now
            if record_archive and removed_buf:
                for item in removed_buf:
                    self.expired_archive.append(item)
            if verbose and purged_now > 0:
                ids_str = ", ".join(f"{x.uav_id}[{x.location}, hạ cánh {format_minutes_to_str(x.end)}]" for x in (removed_buf or []))
                print(
                    f"\n  >>> [ĐỒNG HỒ = {format_minutes_to_str(self.current_time)}] "
                    f"Tự động xóa {purged_now} lịch đã quá giờ (kiểm tra {self.tree.last_purge_visited} nút, "
                    f"cây còn {self.tree.size} nút): {ids_str}"
                )

    def find_conflicts_at_location_and_altitude(self, start_m, end_m, location, altitude):
        """
        Kiểm tra trùng lịch 2 bước:
        - Bước 1: `tree.search_all(start_m, end_m, location)` dùng `max_end` lọc các chuyến trùng Ngày/Giờ tại đúng `location`.
        - Bước 2: Lọc tiếp các chuyến bay trùng cả tầng độ cao `altitude`.
        """
        same_loc_overlaps = self.tree.search_all(start_m, end_m, location=location)
        conflicts = []
        for f in same_loc_overlaps:
            if f.altitude == altitude:
                conflicts.append(f)
        return conflicts

    def suggest_alternative(self, start_m, end_m, location, preferred_alt):
        same_loc_overlaps = self.tree.search_all(start_m, end_m, location=location)
        free_alts = []
        for alt in ALTITUDE_LEVELS:
            busy = False
            for f in same_loc_overlaps:
                if f.altitude == alt:
                    busy = True
                    break
            if not busy:
                free_alts.append(alt)

        duration = end_m - start_m
        cand_start = start_m if start_m >= self.current_time else self.current_time
        while True:
            cand_end = cand_start + duration
            hits = self.find_conflicts_at_location_and_altitude(cand_start, cand_end, location, preferred_alt)
            if not hits:
                break
            latest_end = hits[0].end
            for f in hits:
                if f.end > latest_end:
                    latest_end = f.end
            cand_start = latest_end + self.safety_gap

        return free_alts, (cand_start, cand_start + duration)

    def schedule_uav(self, uav_id, submit_m=None, start_m=0, end_m=0, location="Khu-A", altitude=60,
                     mission="Tuần tra", auto_resolve=False, record_archive=False, verbose=True):
        # 1. Nếu không truyền `submit_m` (thêm trực tiếp) -> Tự lấy đúng thời gian thực máy tính!
        if submit_m is None:
            submit_m = get_system_now_minutes()
        submit_m = int(submit_m)

        # Tự động cập nhật đồng hồ và xóa sạch lịch quá giờ ngay trước khi xét đơn mới!
        if submit_m > self.current_time:
            self.advance_to_time(submit_m, record_archive=record_archive, verbose=verbose)

        if end_m <= start_m:
            if verbose:
                print(f"  [LỖI] {uav_id}: Thời điểm hạ cánh phải sau thời điểm cất cánh!")
            return "INVALID"
        if self.tree.find_by_id(uav_id) is not None:
            if verbose:
                print(f"  [LỖI] Mã '{uav_id}' đã tồn tại trên cây!")
            return "DUPLICATE"
        if start_m < self.current_time:
            if verbose:
                print(
                    f"  [TỪ CHỐI - QUÁ KHỨ] {uav_id}: Giờ cất cánh ({format_minutes_to_str(start_m)}) "
                    f"nhỏ hơn thời gian hiện tại ({format_minutes_to_str(self.current_time)})!"
                )
            return "PAST_START"
        if end_m < self.current_time:
            if verbose:
                print(f"  [BỎ QUA] {uav_id}: Thời điểm hạ cánh đã qua giờ hiện tại ({format_minutes_to_str(self.current_time)})!")
            return "EXPIRED_INPUT"

        # 2. Kiểm tra va chạm theo (Ngày/Giờ + Điểm bay + Độ cao)
        conflicts = self.find_conflicts_at_location_and_altitude(start_m, end_m, location, altitude)
        if not conflicts:
            flight = UAVFlightV2(uav_id, submit_m, start_m, end_m, location, altitude, mission, auto_resolve)
            self.tree.insert(flight)
            if verbose:
                print(
                    f"  [OK - CẤP PHÉP] {flight} - {mission} "
                    f"(Đăng ký lúc {format_minutes_to_str(submit_m)} | Cây có {self.tree.size} nút)"
                )
            return "APPROVED_DIRECT"

        free_alts, (new_s, new_e) = self.suggest_alternative(start_m, end_m, location, altitude)
        conflict_str = ", ".join(str(c) for c in conflicts)
        new_slot_str = f"{format_minutes_to_str(new_s)} -> {format_minutes_to_str(new_e)}"

        if auto_resolve:
            if free_alts:
                new_alt = free_alts[0]
                flight = UAVFlightV2(uav_id, submit_m, start_m, end_m, location, new_alt, mission, auto_resolve)
                self.tree.insert(flight)
                if verbose:
                    print(f"  [ĐỔI TẦNG TỰ ĐỘNG] {uav_id} trùng tại {location} với {conflict_str} -> Chuyển sang tầng {new_alt}m (Cây có {self.tree.size} nút)!")
                return "CHANGED_ALTITUDE"
            else:
                flight = UAVFlightV2(uav_id, submit_m, new_s, new_e, location, altitude, mission, auto_resolve)
                self.tree.insert(flight)
                if verbose:
                    print(f"  [DỜI LỊCH TỰ ĐỘNG] {uav_id} kín cả 3 tầng tại {location} -> Dời sang [{new_slot_str}, {location}, {altitude}m]!")
                return "DELAYED_TIME"

        if verbose:
            alt_hint = f"Đổi sang tầng {free_alts[0]}m tại {location}" if free_alts else f"Kín cả 3 tầng tại {location}"
            print(f"  [TỪ CHỐI - XUNG ĐỘT] {uav_id} trùng tại {location} với {conflict_str} -> Gợi ý: {alt_hint} hoặc [{new_slot_str}]")
        return "REJECTED"

    def schedule_sequential_stream(self, flights_list, auto_resolve=True, record_archive=False):
        stats = [0, 0, 0, 0]
        for f in flights_list:
            st = self.schedule_uav(
                f.uav_id, f.submit_time, f.start, f.end, f.location, f.altitude, f.mission,
                auto_resolve=auto_resolve, record_archive=record_archive, verbose=False
            )
            if st == "APPROVED_DIRECT":
                stats[0] += 1
            elif st == "CHANGED_ALTITUDE":
                stats[1] += 1
            elif st == "DELAYED_TIME":
                stats[2] += 1
            else:
                stats[3] += 1
        return stats

    def print_schedule_table(self, limit=None):
        flights = self.tree.inorder_flights()
        total = len(flights)
        shown = flights if (limit is None or total <= limit) else flights[:limit]
        print(f"\n  [Giờ hiện tại = {format_minutes_to_str(self.current_time)} | Đã tự động xóa = {self.total_purged_count} lịch quá giờ]")
        print("  +------------+--------------------------------------+----------+---------+------------------------+")
        print("  | Mã UAV     | Thời gian bay [Cất cánh -> Hạ cánh]  | Điểm bay | Độ cao  | Nhiệm vụ               |")
        print("  +------------+--------------------------------------+----------+---------+------------------------+")
        if not shown:
            print("  | (Không có chuyến bay nào còn hiệu lực trên cây)                                                 |")
        for f in shown:
            print(f"  | {f.uav_id:<10} | {f.time_range_str():<36} | {f.location:<8} | {f.altitude:<6}m | {f.mission:<22} |")
        if limit is not None and total > limit:
            print(f"  | ... (Còn {total - limit} chuyến bay đang hiệu lực nữa trong file CSV)                               |")
        print("  +------------+--------------------------------------+----------+---------+------------------------+")


# =====================================================================
# 7. ĐÁNH GIÁ THỰC NGHIỆM TRÊN KHO CSV (NHIỀU KÍCH THƯỚC N & NHIỀU LẦN CHẠY)
# =====================================================================
def _ensure_v2_csv_datasets_exist():
    if not os.path.exists(os.path.join(DATASET_V2_ROOT, "demo_v2_multiday.csv")):
        from generate_uav_v2_csv_datasets import generate_all_v2_csv_datasets
        generate_all_v2_csv_datasets(verbose=True)


def _mean_and_std(values):
    n = len(values)
    if n == 0:
        return 0.0, 0.0
    total = 0.0
    for v in values:
        total += v
    mean = total / n
    var_sum = 0.0
    for v in values:
        diff = v - mean
        var_sum += diff * diff
    return mean, math.sqrt(var_sum / n)


def evaluate_v2_by_sizes(sizes=(100, 500, 1000, 5000, 10000), num_runs=5):
    """
    ĐÁNH GIÁ 1: Đánh giá trực tiếp CTDL `IntervalTreeV2` (có tự xóa quá giờ) đối chiếu với
    duyệt tuần tự `LinearScan` trên 5 kích thước N = 100 -> 10,000 (mỗi kích thước 5 bộ CSV khác nhau).
    """
    _ensure_v2_csv_datasets_exist()
    by_size_dir = os.path.join(DATASET_V2_ROOT, "by_size")
    queries_dir = os.path.join(by_size_dir, "queries")
    out_csv = os.path.join(DATASET_V2_ROOT, "results", "eval1_v2_multi_size_summary.csv")
    os.makedirs(os.path.dirname(out_csv), exist_ok=True)

    print("\n" + "=" * 104)
    print(f"  [ĐÁNH GIÁ 1] HIỆU NĂNG INTERVAL TREE BẢN V2 TRÊN NHIỀU KÍCH THƯỚC ({num_runs} BỘ CSV / KÍCH THƯỚC)")
    print("=" * 104)
    print(
        f"  {'Kích thước N':<12} | {'Đã tự xóa':<10} | {'Nút còn lại':<11} | {'Cao cây':<7} | "
        f"{'Query IT (ms)':<16} | {'Query Linear':<14} | {'Tăng tốc'}"
    )
    print("  " + "-" * 100)

    rows = []
    for n in sizes:
        purged_cnts, active_sz, heights, q_it_times, q_lin_times = [], [], [], [], []
        for run_idx in range(1, num_runs + 1):
            flights = load_v2_flights_from_csv(os.path.join(by_size_dir, f"uav_v2_N{n}_run{run_idx}.csv"))
            queries = load_v2_queries_from_csv(os.path.join(queries_dir, f"queries_v2_N{n}_run{run_idx}.csv"))
            final_t = flights[-1].submit_time

            linear_ref = LinearFlightListV2()
            for fl in flights:
                linear_ref.insert(fl)

            tree = IntervalTreeV2()
            cur_t = flights[0].submit_time
            purged_total = 0
            for fl in flights:
                if fl.submit_time > cur_t:
                    cur_t = fl.submit_time
                    purged_total += tree.auto_purge_expired(cur_t)
                tree.insert(fl)
            purged_total += tree.auto_purge_expired(final_t)

            assert tree.verify_invariants() and tree.count_expired_remaining(final_t) == 0
            purged_cnts.append(purged_total)
            active_sz.append(tree.size)
            heights.append(tree.tree_height())

            t0 = time.perf_counter()
            c_it = [len(tree.search_all(ql, qr, loc)) for ql, qr, loc in queries]
            q_it_times.append((time.perf_counter() - t0) * 1000.0)

            t0 = time.perf_counter()
            c_lin = [len(linear_ref.search_all_active(ql, qr, final_t, loc)) for ql, qr, loc in queries]
            q_lin_times.append((time.perf_counter() - t0) * 1000.0)

            assert c_it == c_lin, "Sai lệch kết quả truy vấn!"

        pm, _ = _mean_and_std(purged_cnts)
        am, _ = _mean_and_std(active_sz)
        hm, _ = _mean_and_std(heights)
        qitm, qitsd = _mean_and_std(q_it_times)
        qlinm, _ = _mean_and_std(q_lin_times)
        sp = qlinm / qitm if qitm > 1e-9 else 1.0

        print(
            f"  N = {n:<8} | {pm:>9.1f}  | {am:>10.1f}  | {hm:>5.1f}   | "
            f"{qitm:>6.3f} ± {qitsd:<5.3f}  | {qlinm:>9.2f} ms  | {sp:>6.1f}x"
        )
        rows.append(f"{n},{num_runs},{pm:.1f},{am:.1f},{hm:.2f},{qitm:.4f},{qitsd:.4f},{qlinm:.3f},{sp:.2f}")

    with open(out_csv, "w", encoding="utf-8-sig") as f:
        f.write("n_flights,num_runs,avg_purged,avg_active_nodes,avg_height,query_it_ms,query_it_std,query_linear_ms,speedup_x\n")
        for r in rows:
            f.write(r + "\n")
    print("  " + "-" * 100)


def evaluate_v2_across_scenarios(num_runs=5):
    _ensure_v2_csv_datasets_exist()
    by_scenario_dir = os.path.join(DATASET_V2_ROOT, "by_scenario")
    out_csv = os.path.join(DATASET_V2_ROOT, "results", "eval2_v2_multi_scenario.csv")
    os.makedirs(os.path.dirname(out_csv), exist_ok=True)

    scenarios = [
        ("scenario_A_ngan_han",  "Kịch bản A: Vận hành 1 năm - Chuyến ngắn (2 giờ - 1 ngày, N=500)"),
        ("scenario_B_trung_han", "Kịch bản B: Vận hành 1 năm - Chuyến vừa  (1 - 3 ngày, N=500)"),
        ("scenario_C_dai_han",   "Kịch bản C: Vận hành 180 ngày - Cao điểm (2 - 5 ngày, N=500)"),
    ]
    print("\n" + "=" * 104)
    print("  [ĐÁNH GIÁ 2] CHẠY THUẬT TOÁN NHIỀU LẦN VỚI CÁC BỘ SỐ LIỆU CSV KHÁC NHAU (NGÀY GIỜ & ĐIỂM BAY)")
    print("=" * 104)

    rows = []
    for code, title in scenarios:
        print(f"\n  * {title}:")
        t_ms, purged_l, rem_l = [], [], []
        for run_idx in range(1, num_runs + 1):
            csv_name = f"{code}_run{run_idx}.csv"
            flights = load_v2_flights_from_csv(os.path.join(by_scenario_dir, csv_name))
            scheduler = UAVSchedulerV2(initial_time_min=flights[0].submit_time, safety_gap_mins=15)
            t0 = time.perf_counter()
            stats = scheduler.schedule_sequential_stream(flights, auto_resolve=True, record_archive=False)
            ms = (time.perf_counter() - t0) * 1000.0
            assert scheduler.tree.verify_invariants() and scheduler.tree.count_expired_remaining(scheduler.current_time) == 0
            t_ms.append(ms)
            purged_l.append(scheduler.total_purged_count)
            rem_l.append(scheduler.tree.size)
            print(f"    - `{csv_name:<28}`: {ms:>6.2f} ms | Tự xóa={scheduler.total_purged_count:>3} | Cây còn={scheduler.tree.size:>3} | Cấp thẳng={stats[0]}, Đổi tầng={stats[1]}, Dời lịch={stats[2]}")
            rows.append(f"{code},{csv_name},{len(flights)},{ms:.3f},{scheduler.total_purged_count},{scheduler.tree.size},{stats[0]},{stats[1]},{stats[2]}")
        tm, tsd = _mean_and_std(t_ms)
        pm, _ = _mean_and_std(purged_l)
        nm, _ = _mean_and_std(rem_l)
        print(f"    => TRUNG BÌNH {num_runs} FILE CSV: {tm:.2f} ± {tsd:.2f} ms | Đã xóa TB={pm:.1f} lịch quá giờ | Cây chỉ giữ TB={nm:.1f}/500 nút!")

    with open(out_csv, "w", encoding="utf-8-sig") as f:
        f.write("scenario_code,csv_file,n_requests,runtime_ms,auto_purged,active_remaining,approved_direct,changed_alt,delayed\n")
        for r in rows:
            f.write(r + "\n")


# =====================================================================
# 8. DEMO TỪ `demo_v2_multiday.csv` & MENU CMD TƯƠNG TÁC
# =====================================================================
def run_v2_demo_from_csv():
    _ensure_v2_csv_datasets_exist()
    demo_csv = os.path.join(DATASET_V2_ROOT, "demo_v2_multiday.csv")
    active_out = os.path.join(DATASET_V2_ROOT, "results", "demo_v2_active_schedule.csv")
    expired_out = os.path.join(DATASET_V2_ROOT, "results", "demo_v2_purged_expired_log.csv")

    print("=" * 104)
    print("  CHƯƠNG TRÌNH LẬP LỊCH BAY UAV (NGÀY/GIỜ THỰC TẾ + ĐIỂM BAY + TỰ ĐỘNG XÓA LỊCH QUÁ GIỜ)")
    print("=" * 104)
    demo_flights = load_v2_flights_from_csv(demo_csv)
    scheduler = UAVSchedulerV2(initial_time_min=demo_flights[0].submit_time, safety_gap_mins=15)
    for fl in demo_flights:
        scheduler.schedule_uav(
            fl.uav_id, fl.submit_time, fl.start, fl.end, fl.location, fl.altitude,
            fl.mission, fl.auto_resolve, record_archive=True, verbose=True
        )

    save_v2_flights_to_csv(active_out, scheduler.tree.inorder_flights())
    save_v2_flights_to_csv(expired_out, scheduler.expired_archive)
    scheduler.print_schedule_table()
    print("\n  Cấu trúc cây IntervalTreeV2 hiện tại (hiển thị `min_end` và `max_end`):")
    scheduler.tree.print_tree()
    return scheduler


def interactive_v2_cmd_menu(scheduler):
    # Đồng bộ ngay về thời gian thực của máy tính khi bắt đầu tương tác trên Menu CMD
    scheduler.sync_realtime(record_archive=True, verbose=True)

    while True:
        # Luôn tự động cập nhật theo thời gian thực của máy tính trước mỗi thao tác
        scheduler.sync_realtime(record_archive=True, verbose=True)
        now_sys_str = format_minutes_to_str(get_system_now_minutes())
        print("\n" + "-" * 96)
        print(f"  MENU ĐIỀU KHIỂN UAV (Thời gian hệ thống = {format_minutes_to_str(scheduler.current_time)} | Giờ máy tính = {now_sys_str})")
        print("  1.Xem lịch & Cây | 2.Giả lập/Đồng bộ giờ | 3.Đăng ký UAV (Giờ thực) | 4.Truy vấn | 5.Lịch đã xóa | 6.Nạp CSV | 7.Đánh giá | 0.Thoát")
        choice = input("  Chọn (0-7): ").strip()
        if choice == "1":
            scheduler.sync_realtime(record_archive=True, verbose=True)
            scheduler.print_schedule_table(limit=25)
            if scheduler.tree.size <= 25:
                scheduler.tree.print_tree()
        elif choice == "2":
            inp = input(f"  - Nhập 'DD/MM/YYYY HH:MM' giả lập tương lai (hoặc Enter để đồng bộ về giờ thực {now_sys_str}): ").strip()
            try:
                if not inp:
                    real_m = get_system_now_minutes()
                    before_sz = scheduler.tree.size
                    if real_m > scheduler.current_time:
                        scheduler.advance_to_time(real_m, record_archive=True, verbose=True)
                    else:
                        scheduler.current_time = real_m
                    if scheduler.tree.size == before_sz:
                        print(f"  -> Đã đồng bộ về đúng giờ thực máy tính: {format_minutes_to_str(scheduler.current_time)}")
                    continue
                new_m = parse_datetime_to_minutes(inp)
            except ValueError as err:
                print(f"  [LỖI] {err}")
                continue
            before_sz = scheduler.tree.size
            scheduler.advance_to_time(new_m, record_archive=True, verbose=True)
            if scheduler.tree.size == before_sz:
                print(f"  -> Đồng hồ trạm = {format_minutes_to_str(scheduler.current_time)} (Chưa có thêm chuyến nào quá giờ).")
        elif choice == "3":
            # MỖI LẦN THÊM MỚI: Luôn đồng bộ & lấy đúng thời gian thực tế hiện tại của máy tính!
            now_m = get_system_now_minutes()
            if now_m > scheduler.current_time:
                scheduler.advance_to_time(now_m, record_archive=True, verbose=True)
            elif scheduler.current_time > now_m:
                scheduler.current_time = now_m
            now_str = format_minutes_to_str(now_m)
            print(f"  [Giờ đăng ký thực tế hiện tại = {now_str}]")
            uid = input("  - Mã UAV (VD: UAV-11): ").strip() or "UAV-NEW"
            try:
                s_str = input(f"  - Giờ cất cánh (DD/MM/YYYY HH:MM, >= {now_str}): ").strip()
                e_str = input("  - Giờ hạ cánh  (DD/MM/YYYY HH:MM): ").strip()
                s_m = parse_datetime_to_minutes(s_str)
                e_m = parse_datetime_to_minutes(e_str)
                loc = input("  - Điểm bay (VD: Khu-A / Khu-B / Khu-C, Enter=Khu-A): ").strip() or "Khu-A"
                alt = int(input("  - Độ cao (60/90/120, Enter=60): ").strip() or "60")
            except ValueError as err:
                print(f"  [LỖI] {err}")
                continue
            mis = input("  - Nhiệm vụ (Enter=Tuần tra): ").strip() or "Tuần tra"
            auto_s = input("  - Tự đổi tầng/dời lịch nếu trùng? (y/n, Enter=y): ").strip().lower()
            # Lấy lại đúng giờ thực tế ngay tại khoảnh khắc bấm xác nhận thêm vào cây!
            submit_real_m = get_system_now_minutes()
            scheduler.schedule_uav(uid, submit_real_m, s_m, e_m, loc, alt, mis, (auto_s != "n"), True, True)
        elif choice == "4":
            scheduler.sync_realtime(record_archive=True, verbose=True)
            try:
                ql = parse_datetime_to_minutes(input("  - Từ thời điểm (DD/MM/YYYY HH:MM): ").strip())
                qr = parse_datetime_to_minutes(input("  - Đến thời điểm (DD/MM/YYYY HH:MM): ").strip())
            except ValueError as err:
                print(f"  [LỖI] {err}")
                continue
            loc_q = input("  - Điểm bay cần lọc (Enter = tất cả điểm bay): ").strip() or None
            if qr < ql:
                ql, qr = qr, ql
            print(f"  -> Kết quả trùng tại {loc_q or 'mọi điểm bay'}: {scheduler.tree.search_all(ql, qr, loc_q)}")
        elif choice == "5":
            print(f"  Đã tự động xóa {scheduler.total_purged_count} lịch quá giờ:")
            for idx, item in enumerate(scheduler.expired_archive[:25], start=1):
                print(f"    {idx:2d}. {item} - {item.mission}")
        elif choice == "6":
            default_p = os.path.join(DATASET_V2_ROOT, "by_scenario", "scenario_A_ngan_han_run1.csv")
            p = input(f"  - Đường dẫn CSV (Enter={default_p}): ").strip() or default_p
            if os.path.exists(p):
                fls = load_v2_flights_from_csv(p)
                scheduler = UAVSchedulerV2(initial_time_min=fls[0].submit_time, safety_gap_mins=15)
                scheduler.schedule_sequential_stream(fls, True, True)
                scheduler.print_schedule_table(limit=15)
            else:
                print("  [LỖI] File không tồn tại!")
        elif choice == "7":
            evaluate_v2_by_sizes()
            evaluate_v2_across_scenarios()
        elif choice == "0":
            break


if __name__ == "__main__":
    sched_v2 = run_v2_demo_from_csv()
    evaluate_v2_by_sizes(sizes=(100, 500, 1000, 5000, 10000), num_runs=5)
    evaluate_v2_across_scenarios(num_runs=5)
    if "--demo" not in sys.argv and sys.stdin.isatty():
        interactive_v2_cmd_menu(sched_v2)
