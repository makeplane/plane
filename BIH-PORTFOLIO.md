# Danh mục dự án (Portfolio) — BIH fork Plane CE v1.4.2

Bản tương đương **Plane Pro Initiatives + Project States + Project Updates**, làm sẵn trong Plane
Community (không app riêng). Menu trái → **Portfolios** (`/<workspace>/portfolios`).

## 1. So sánh với Plane Pro (đối chiếu docs.plane.so, 18/12/2026)

| Tính năng | Plane Pro | Plane CE gốc | BIH fork |
|---|---|---|---|
| Nhóm nhiều project (Initiatives) | Có; 1 project thuộc nhiều initiative | Không | **Có** — Portfolio, nhiều-nhiều |
| Trạng thái của nhóm | Draft/Planned/Active/Completed/Closed | — | **Có**, cùng 5 giá trị |
| Lead, mô tả, ngày bắt đầu/kết thúc nhóm | Có | — | **Có** |
| Trạng thái project (Project States) | 6 nhóm, tự đặt tên | Không (project không có trạng thái) | **Có** 6 nhóm cố định (Nháp/Lập kế hoạch/Thực hiện/Giám sát/Hoàn thành/Đã huỷ); **không** tự đặt tên |
| Ưu tiên, ngày bắt đầu/hạn của project | Có | Không | **Có** |
| Sức khoẻ project (Project Updates) | On track/At risk/Off track + nội dung + bình luận/reaction | Không | **Có** update + snapshot tiến độ; **không** bình luận/reaction |
| Tiến độ = việc hoàn thành ÷ (tổng − huỷ) | Có, tính theo người xem | — | **Có**, theo người xem, bỏ việc nháp/lưu trữ |
| Milestones | Thực thể riêng trong project | Không | **Thay bằng Module có hạn** (module có `target_date` hiện thành mốc, có % hoàn thành) |
| Layout | List / Board / Timeline | — | Tổng quan / Bảng dự án / Dòng thời gian / Tiến độ; **không** Board |
| Lọc / sắp xếp | Lead, ngày, state, label; group by | — | Tìm, lọc trạng thái/sức khoẻ/ưu tiên/trễ hạn, sắp theo mọi cột; **không** label, **không** group-by |
| Mở project, tạo việc từ nhóm | Có | — | **Có** — panel bên phải: mở project, tạo việc (modal gốc), sửa trạng thái/ngày, đăng update, xem thành viên/chu kỳ/module/hoạt động |
| Quyền | Owner/Admin quản lý; Member xem; Guest không | — | Như Pro (Workspace ADMIN quản lý; MEMBER xem; GUEST không) |
| Activity log của initiative | Có | — | **Không** (chỉ `created_by/updated_by`) |

## 2. Dữ liệu (migration `0125_bih_portfolio`, chỉ TẠO bảng mới)

| Bảng | Ý nghĩa |
|---|---|
| `portfolios` | tên, mô tả, logo, lead, state, start/target, archived_at, workspace |
| `portfolio_projects` | liên kết portfolio ↔ project (unique khi chưa xoá). Xoá = xoá link, **không** đụng project |
| `project_plannings` | 1–1 project: state, priority, start/target. Không có dòng = Nháp/Không ưu tiên/chưa ngày |
| `project_updates` | sức khoẻ + nội dung + snapshot `completed_issues/total_issues` |

Bảng `projects` gốc **không đổi** ⇒ nâng Plane ít xung đột. Tiến độ/việc trễ/mốc/hoạt động tính
trực tiếp từ `issues`/`modules`/`cycles` mỗi lần gọi (không sao chép) ⇒ một nguồn sự thật.
Thêm 1 khoá sidebar `portfolios` vào `WorkspaceUserPreference.UserPreferenceKeys` (TextChoices, không migration), ghim mặc định.

Đảo migration: `python manage.py migrate db 0124` (xoá 4 bảng — mất dữ liệu portfolio). Đã thử local.

## 3. API (session cookie, `/api/workspaces/<slug>/`)

| Method | Path | Quyền |
|---|---|---|
| GET | `portfolios/` | WS ADMIN/MEMBER |
| POST | `portfolios/` | WS ADMIN |
| GET | `portfolios/<id>/` (kèm `projects`) | WS ADMIN/MEMBER |
| PATCH / DELETE | `portfolios/<id>/` (`archived: true/false` để lưu trữ) | WS ADMIN |
| POST | `portfolios/<id>/projects/` `{project_ids}` | WS ADMIN **và** là thành viên mọi project đó |
| DELETE | `portfolios/<id>/projects/<project_id>/` | WS ADMIN |
| GET | `portfolio-projects/<project_id>/` (panel) | đọc được project |
| PATCH | `projects/<project_id>/planning/` | project ADMIN |
| GET / POST | `projects/<project_id>/health-updates/` | project ADMIN/MEMBER |
| PATCH / DELETE | `projects/<project_id>/health-updates/<id>/` | tác giả (sửa); tác giả hoặc project ADMIN (xoá) |

**Quy tắc hiển thị:** chỉ trả project người gọi đọc được trong Plane (ProjectMember active role ≥ MEMBER,
hoặc GUEST ở project bật `guest_view_all_features`). Project khác trong portfolio chỉ được **đếm**
(`hidden_project_count`), không lộ tên/id. Thêm project chưa là thành viên ⇒ 403 (cùng câu trả lời
cho id không tồn tại ⇒ không dò được id). Project bị xoá tự rơi khỏi portfolio.

Code: `apps/api/plane/db/models/bih_portfolio.py`, `apps/api/plane/app/views/workspace/bih_portfolio.py`,
URL trong `apps/api/plane/app/urls/workspace.py`. Web: `apps/web/core/components/portfolios/`,
`apps/web/core/services/bih-portfolio.service.ts`, route trong `apps/web/app/routes/core.ts`,
mục menu trong `packages/constants/src/workspace.ts`.

## 4. Kiểm tra đã chạy (18/12/2026, local)

- Backend: `plane/tests/contract/app/test_bih_portfolio.py` **20/20 pass** (CRUD, validate, quyền
  admin/member/guest/ngoài workspace, workspace khác 404, thêm/gỡ không đụng project, nhiều portfolio,
  ẩn project không đọc được, project bị xoá, số liệu tiến độ/sức khoẻ/trễ/mốc từ dữ liệu thật và cập
  nhật ngay khi đổi trong project, portfolio rỗng/thiếu ngày, quyền planning và health update).
  Toàn bộ suite: **669 pass / 36 fail**; 36 fail **giống hệt** nhánh gốc chưa sửa (môi trường: không
  Celery/MinIO) ⇒ không hồi quy. Migration 0125 lên/xuống/lên OK.
- Web: `check:types` OK, oxlint 0 lỗi, `timeline-math.test.mjs` 7/7, test Gantt cũ 87/87.
- Trình duyệt (Playwright, Chromium, dev server + API local, dữ liệu mẫu 5 project): 30/30 —
  tạo danh mục qua UI, thêm 2 project qua modal, sửa trạng thái inline ⇒ ghi `project_plannings`,
  mở panel, đăng update sức khoẻ, tạo work item bằng modal gốc ⇒ có trong `issues`, "Mở dự án" ⇒
  trang issues gốc, Back ⇒ về danh mục, gỡ project (project vẫn còn), lưu trữ, xoá (không project nào
  mất/nhân đôi); member: không nút tạo, không thấy project không thuộc, thấy ghi chú "2 dự án … không có
  quyền", API 403/404 đúng, đăng update được; guest: không có menu, API 403; 360px: 4 tab không tràn ngang.

## 5. Giới hạn còn lại

- Trạng thái project là 6 nhóm cố định (Pro cho tự đặt tên trong nhóm).
- Milestone = Module có hạn (không có thực thể Milestone riêng, không gán việc vào milestone).
- Không Board layout, không label/group-by cho portfolio, không activity log/bình luận/reaction.
- Không thông báo (notification) khi có update sức khoẻ.
- Danh sách/chi tiết tính số liệu mỗi lần gọi (vài truy vấn gộp theo project); ổn với vài chục project,
  chưa đo với hàng trăm.
- Chuỗi giao diện tiếng Việt viết cứng (quy ước fork); chỉ nhãn menu có i18n (en "Portfolios", vi "Danh mục dự án").
- "Quay lại danh mục" dựa vào nút Back của trình duyệt và panel bên phải (không có breadcrumb ngược trong trang project).

## 6. Deploy prod (18/12/2026, ~10:55)

- Image: web + backend `bih/plane-{frontend,backend}:v1.4.2-bih-pf.1`, build trên VM từ worktree
  `/opt/bih-plane-portfolio` (nhánh `bih/portfolio`, nền `f84cc75a3` = bản đang chạy `bih.9`/`bih.7`).
- Sao lưu: `/opt/bih-plane/plane-2026-12-18-portfolio.sql` (pg_dump đủ 112 bảng) +
  `/opt/bih-plane/plane.env.bak-2026-12-18-pre-portfolio`.
- `plane.env`: `PLANE_FRONTEND_IMAGE`/`PLANE_BACKEND_IMAGE` → `bih-pf.1`; `BIH_PORTFOLIO_URL=` (rỗng ⇒
  script `portfolio-link.js` ở plane-gate thoát, mục "Portfolio" cũ trỏ sang BIH-OPS biến mất; trang
  `/dashboard/projects/portfolio` của BIH-OPS vẫn mở được bằng URL).
- `plane-migrator` ⇒ "Applying db.0125_bih_portfolio... OK"; rồi `up -d --no-deps` api/worker/beat/web,
  `--force-recreate plane-gate`. Kiểm: API portfolio 200 (admin) / 401 (chưa đăng nhập), endpoint gốc
  projects/issues/cycles/modules/members 200, log api không traceback.

## 7. Rollback

```sh
E=/opt/bih-plane/plane.env
DC="docker compose -p bih-plane -f /opt/bih-app/docker/plane/docker-compose.plane.yml --env-file $E"
sudo cp -p /opt/bih-plane/plane.env.bak-2026-12-18-pre-portfolio $E      # về bih.9 / bih.7 + link Portfolio cũ
sudo $DC up -d --no-deps plane-api plane-worker plane-beat-worker plane-web
sudo $DC up -d --no-deps --force-recreate plane-gate
```

Không cần đảo DB: backend cũ bỏ qua 4 bảng mới. Muốn xoá hẳn dữ liệu portfolio: chạy
`python manage.py migrate db 0124` bằng image `bih-pf.1` **trước** khi đổi image (mất portfolio, update
sức khoẻ, ngày/trạng thái project). Khôi phục toàn bộ DB từ file sao lưu chỉ khi thật cần (mất mọi thay
đổi Plane sau 10:55 18/12).
