-- DDL module dữ liệu (đặc tả mục 2). Chạy được trên Postgres 15+.
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- ===== Nhóm A: bộ truy xuất 4 bộ luật =====
CREATE TABLE IF NOT EXISTS bo_luat (
  so_hieu        text PRIMARY KEY,              -- '100/2015/QH13'
  ten            text NOT NULL,                 -- 'Bộ luật Hình sự'
  ten_ngan       text NOT NULL,                 -- 'BLHS'
  ngay_ban_hanh  date NOT NULL,
  ngay_hieu_luc  date NOT NULL,
  toan_van       text NOT NULL,
  file_goc       bytea NOT NULL
);

CREATE TABLE IF NOT EXISTS dieu_luat (
  hash            char(64) PRIMARY KEY,
  so_hieu         text NOT NULL REFERENCES bo_luat(so_hieu),
  so_dieu         text NOT NULL,                -- '123', '256a'
  tieu_de         text NOT NULL,
  phan            text,
  chuong          text,
  muc             text,
  noi_dung        text NOT NULL,                -- thân Điều, đã chuẩn hóa (mục 3)
  loai            text NOT NULL CHECK (loai IN ('goc','sua_doi')),
  valid_from      date NOT NULL,
  valid_to        date,
  trang_thai      text NOT NULL CHECK (trang_thai IN
                    ('chua_hieu_luc','hieu_luc','het_hieu_luc','bai_bo')),
  nguon_thay_doi  jsonb NOT NULL,               -- mảng lệnh (mục 5.3)
  lenh_ket_thuc   jsonb,                        -- một lệnh hoặc NULL
  chuyen_tiep     jsonb NOT NULL DEFAULT '[]',  -- [{so_hieu, vi_tri, trich_doan}]
  nguoi_duyet     text,
  ngay_duyet      timestamptz,
  CHECK (valid_to IS NULL OR valid_to >= valid_from),
  EXCLUDE USING gist (so_hieu WITH =, so_dieu WITH =,
                      daterange(valid_from, valid_to, '[)') WITH &&)
);
CREATE INDEX IF NOT EXISTS dieu_luat_tra_cuu ON dieu_luat (so_hieu, so_dieu, valid_from);
CREATE INDEX IF NOT EXISTS dieu_luat_nguon ON dieu_luat USING gin (nguon_thay_doi jsonb_path_ops);

-- ===== Nhóm B: văn bản liên quan =====
CREATE TABLE IF NOT EXISTS van_ban_sua_doi (
  so_hieu          text PRIMARY KEY,
  loai             text NOT NULL CHECK (loai IN
                     ('luat_sua_doi','luat_khac','dinh_chinh','nq_quoc_hoi','nq_hdtp_sua_doi')),
  ten              text NOT NULL,
  co_quan          text NOT NULL,
  ngay_ban_hanh    date,
  ngay_hieu_luc    date NOT NULL,               -- mốc chung trong Điều hiệu lực
  tac_dong_den     text[] NOT NULL,             -- so_hieu các bộ luật bị sửa
  toan_van         text NOT NULL,
  file_goc         bytea NOT NULL,
  chuyen_tiep      jsonb NOT NULL DEFAULT '[]', -- B4: điều khoản chuyển tiếp (mở rộng so với đặc tả)
  trang_thai_xu_ly text NOT NULL DEFAULT 'chua_xu_ly'
                     CHECK (trang_thai_xu_ly IN ('chua_xu_ly','dang_xu_ly','da_xu_ly'))
);

CREATE TABLE IF NOT EXISTS nghi_quyet_hdtp (
  so_hieu           text PRIMARY KEY,           -- '01/2021/NQ-HĐTP'
  ten               text NOT NULL,
  ngay_ban_hanh     date,
  ngay_hieu_luc     date NOT NULL,
  pham_vi           jsonb NOT NULL,             -- tham chiếu trong Điều 1 (mục 6.1)
  toan_van          text NOT NULL,
  file_goc          bytea NOT NULL,
  chuyen_tiep       jsonb NOT NULL DEFAULT '[]',
  trang_thai_xu_ly  text NOT NULL DEFAULT 'chua_xu_ly'
);

CREATE TABLE IF NOT EXISTS huong_dan (
  hash            char(64) PRIMARY KEY,
  so_hieu         text NOT NULL REFERENCES nghi_quyet_hdtp(so_hieu),
  so_dieu         text NOT NULL,
  tieu_de         text NOT NULL,
  noi_dung        text NOT NULL,
  loai            text NOT NULL CHECK (loai IN ('goc','sua_doi')),
  valid_from      date NOT NULL,
  valid_to        date,
  trang_thai      text NOT NULL CHECK (trang_thai IN
                    ('chua_hieu_luc','hieu_luc','het_hieu_luc','bai_bo')),
  nguon_thay_doi  jsonb NOT NULL,
  lenh_ket_thuc   jsonb,
  huong_dan_cho   jsonb NOT NULL,               -- [{so_hieu, so_dieu, khoan, diem}]
  can_ra_soat     boolean NOT NULL DEFAULT false,
  nguoi_duyet     text,
  ngay_duyet      timestamptz,
  EXCLUDE USING gist (so_hieu WITH =, so_dieu WITH =,
                      daterange(valid_from, valid_to, '[)') WITH &&)
);
CREATE INDEX IF NOT EXISTS huong_dan_cho_idx ON huong_dan USING gin (huong_dan_cho jsonb_path_ops);

CREATE TABLE IF NOT EXISTS an_le (
  so_hieu           text PRIMARY KEY,           -- '76/2025/AL'
  ten               text NOT NULL,
  nguon_an_le       text NOT NULL,
  vi_tri_noi_dung   text NOT NULL,
  tinh_huong        text NOT NULL,
  giai_phap         text NOT NULL,
  dieu_lien_quan    jsonb NOT NULL,             -- [{so_hieu, so_dieu, khoan, diem}]
  tu_khoa           text[] NOT NULL,
  ngay_cong_bo      date NOT NULL,
  ngay_ap_dung      date NOT NULL,
  ngay_het_ap_dung  date,
  trang_thai        text NOT NULL CHECK (trang_thai IN ('dang_ap_dung','bi_bai_bo')),
  can_ra_soat       boolean NOT NULL DEFAULT false,
  toan_van          text NOT NULL,
  file_goc          bytea NOT NULL
);
CREATE INDEX IF NOT EXISTS an_le_dieu_idx ON an_le USING gin (dieu_lien_quan jsonb_path_ops);

CREATE TABLE IF NOT EXISTS van_ban_hop_nhat (
  so_hieu       text PRIMARY KEY,               -- '135/VBHN-VPQH'
  bo_luat       text NOT NULL REFERENCES bo_luat(so_hieu),
  ngay_ky       date,
  ds_hop_nhat   jsonb NOT NULL,                 -- [{so_hieu, ngay_hieu_luc}]
  moc_hop_nhat  date NOT NULL,                  -- max(ngay_hieu_luc) trong ds_hop_nhat
  toan_van      text NOT NULL,
  file_goc      bytea NOT NULL,
  ket_qua       jsonb,                          -- benchmark: mỗi Điều {so_dieu, ket_qua, kho, vbhn, ...}
  ngay_doi_chieu timestamptz
);
ALTER TABLE van_ban_hop_nhat ADD COLUMN IF NOT EXISTS ket_qua jsonb;
-- Nghị quyết HĐTP sửa nghị quyết HĐTP cũng đi qua pipeline B (đặc tả 6.2)
ALTER TABLE van_ban_sua_doi DROP CONSTRAINT IF EXISTS van_ban_sua_doi_loai_check;
ALTER TABLE van_ban_sua_doi ADD CONSTRAINT van_ban_sua_doi_loai_check CHECK (loai IN
  ('luat_sua_doi','luat_khac','dinh_chinh','nq_quoc_hoi','nq_hdtp_sua_doi'));
-- Rà soát hướng dẫn / án lệ khi Điều luật được hướng dẫn bị sửa (lawdata/amendments/ra_soat_huong_dan.py):
-- da_ra_soat_den = ngày bắt đầu của lần sửa mới nhất người duyệt đã xem.
ALTER TABLE huong_dan ADD COLUMN IF NOT EXISTS da_ra_soat_den date;
ALTER TABLE huong_dan ADD COLUMN IF NOT EXISTS nguoi_ra_soat text;
ALTER TABLE huong_dan ADD COLUMN IF NOT EXISTS ngay_ra_soat timestamptz;
ALTER TABLE huong_dan ADD COLUMN IF NOT EXISTS ghi_chu_ra_soat text;
ALTER TABLE an_le ADD COLUMN IF NOT EXISTS da_ra_soat_den date;
ALTER TABLE an_le ADD COLUMN IF NOT EXISTS nguoi_ra_soat text;
ALTER TABLE an_le ADD COLUMN IF NOT EXISTS ngay_ra_soat timestamptz;
ALTER TABLE an_le ADD COLUMN IF NOT EXISTS ghi_chu_ra_soat text;
ALTER TABLE van_ban_hop_nhat ADD COLUMN IF NOT EXISTS ngay_doi_chieu timestamptz;

-- ===== Nhóm C: xử lý =====
CREATE TABLE IF NOT EXISTS chi_dan (
  id              bigserial PRIMARY KEY,
  so_hieu_nguon   text NOT NULL,                -- van_ban_sua_doi hoặc nghi_quyet_hdtp
  so_hieu_dich    text NOT NULL,                -- bộ luật / nghị quyết bị sửa
  vi_tri          text NOT NULL,                -- 'khoản 4 Điều 1', 'điểm a khoản 4 Điều 1'
  thu_tu          int  NOT NULL,                -- thứ tự xuất hiện trong văn bản
  cau_dan         text NOT NULL,                -- câu dẫn nguyên văn
  noi_dung_trich  text,                         -- nội dung trong ngoặc kép, nếu có
  ngay_hieu_luc   date,
  trang_thai      text NOT NULL CHECK (trang_thai IN
                    ('da_nhan_dien','khong_nhan_dien','nhap_tay','loi','da_ap_dung','tu_choi')),
  lenh            jsonb,                        -- mảng lệnh sinh ra từ chỉ dẫn này
  loi             jsonb NOT NULL DEFAULT '[]',  -- [{ma, chi_tiet}]
  la_cha          boolean NOT NULL DEFAULT false, -- chỉ dẫn cha (không sinh lệnh)
  ly_do           text,                         -- lý do từ chối
  UNIQUE (so_hieu_nguon, so_hieu_dich, vi_tri)
);

CREATE TABLE IF NOT EXISTS de_xuat (
  id                       bigserial PRIMARY KEY,
  bang_dich                text NOT NULL CHECK (bang_dich IN ('dieu_luat','huong_dan')),
  so_hieu                  text NOT NULL,
  so_dieu                  text NOT NULL,
  hanh_dong                text NOT NULL CHECK (hanh_dong IN
                             ('tao_moi','bai_bo','dinh_chinh','doi_ngay')),
  so_hieu_nguon            text NOT NULL,
  chi_dan_ids              bigint[] NOT NULL,
  hash_phien_ban_hien_tai  char(64),            -- NULL khi bổ sung Điều mới
  noi_dung_cu              text,
  noi_dung_de_xuat         text,                -- NULL khi bai_bo
  tieu_de_cu               text,
  tieu_de_de_xuat          text,
  vi_tri_de_xuat           jsonb,               -- {phan, chuong, muc}
  cac_lenh                 jsonb NOT NULL DEFAULT '[]',
  valid_from               date NOT NULL,
  valid_to                 date,
  chuyen_tiep              jsonb NOT NULL DEFAULT '[]',
  huong_dan_cho            jsonb,               -- chỉ khi bang_dich = 'huong_dan'
  canh_bao                 jsonb NOT NULL DEFAULT '[]',
  co_nhap_tay              boolean NOT NULL DEFAULT false,
  trang_thai               text NOT NULL DEFAULT 'cho_duyet'
                             CHECK (trang_thai IN ('cho_duyet','da_duyet','tu_choi','huy')),
  ly_do                    text,
  nguoi_duyet              text,
  ngay_duyet               timestamptz
);
CREATE UNIQUE INDEX IF NOT EXISTS de_xuat_cho_duyet ON de_xuat (bang_dich, so_hieu, so_dieu, valid_from)
  WHERE trang_thai = 'cho_duyet';

-- Kết quả duyệt đã lưu để dựng lại tầng 1 mà không phải duyệt lại (lawdata/dung_lai.py).
-- loai: de_xuat (khoa = dấu vết đề xuất) | nhap_tay | tu_choi_chi_dan (khoa = văn bản|bộ luật|vị trí|băm câu dẫn)
--       | ban_goc (khoa = bộ luật|Điều, để báo Điều gốc nào đổi nội dung)
CREATE TABLE IF NOT EXISTS duyet_da_luu (
  loai      text NOT NULL,
  khoa      text NOT NULL,
  du_lieu   jsonb NOT NULL,
  luu_luc   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (loai, khoa)
);

CREATE TABLE IF NOT EXISTS su_kien (
  id         bigserial PRIMARY KEY,
  loai       text NOT NULL CHECK (loai IN ('them_phien_ban','doi_hieu_luc')),
  bang       text NOT NULL,                     -- 'dieu_luat' / 'huong_dan'
  hash       char(64) NOT NULL,
  tao_luc    timestamptz NOT NULL DEFAULT now(),
  da_xu_ly   boolean NOT NULL DEFAULT false
);

-- Lần cuối job cập nhật trang_thai đã chạy (lawdata/truy_van/job_trang_thai.py: dam_bao_hom_nay).
-- Web và truy vấn gọi dam_bao_hom_nay() nên trang_thai luôn đúng theo hôm nay, kể cả khi chưa lập lịch job.
CREATE TABLE IF NOT EXISTS job_lan_chay (
  ten   text PRIMARY KEY,
  ngay  date NOT NULL,
  luc   timestamptz NOT NULL DEFAULT now()
);
