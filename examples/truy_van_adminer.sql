-- Các câu SQL mẫu để dán vào Adminer (http://127.0.0.1:8081 -> "Lệnh SQL")
-- Đăng nhập Adminer: Hệ quản trị = PostgreSQL, Máy chủ = db, Tên = phapluat, Mật khẩu = phapluat,
-- CSDL = phapluat (chính) hoặc phapluat_test (thử).

-- 1. Mọi phiên bản của một Điều theo thời gian (đổi so_dieu để xem Điều khác)
SELECT so_dieu, loai, valid_from, valid_to, trang_thai, left(noi_dung, 120) AS dau_noi_dung,
       nguon_thay_doi->-1->>'so_hieu' AS tao_boi, lenh_ket_thuc->>'so_hieu' AS ket_thuc_boi
FROM dieu_luat WHERE so_hieu = '100/2015/QH13' AND so_dieu = '63'
ORDER BY valid_from, valid_to NULLS LAST;

-- 2. Luật tại một ngày: phiên bản của Điều 63 BLHS áp dụng cho hành vi ngày 15/3/2025
SELECT so_dieu, valid_from, valid_to, noi_dung FROM dieu_luat
WHERE so_hieu = '100/2015/QH13' AND so_dieu = '63'
  AND valid_from <= DATE '2025-03-15' AND (valid_to IS NULL OR DATE '2025-03-15' < valid_to);

-- 3. Một văn bản sửa đổi đã tạo ra / kết thúc những Điều nào
SELECT 'tao_ra' AS vai_tro, so_dieu, valid_from, valid_to FROM dieu_luat
WHERE nguon_thay_doi @> '[{"so_hieu": "86/2025/QH15"}]'
UNION ALL
SELECT 'ket_thuc', so_dieu, valid_from, valid_to FROM dieu_luat WHERE lenh_ket_thuc->>'so_hieu' = '86/2025/QH15'
ORDER BY 2;

-- 4. Chỉ dẫn của một văn bản sửa đổi và trạng thái nhận diện
SELECT id, thu_tu, vi_tri, trang_thai, la_cha, left(cau_dan, 100) AS cau_dan, loi
FROM chi_dan WHERE so_hieu_nguon = '12/2017/QH14' ORDER BY thu_tu;

-- 5. Hàng chờ duyệt
SELECT id, bang_dich, so_hieu, so_dieu, hanh_dong, valid_from, so_hieu_nguon, canh_bao
FROM de_xuat WHERE trang_thai = 'cho_duyet' ORDER BY valid_from, id;

-- 6. Kiểm tra ràng buộc "mỗi Điều tối đa 1 phiên bản tại mỗi ngày": câu này phải trả 0 dòng
SELECT a.so_hieu, a.so_dieu, a.valid_from, b.valid_from
FROM dieu_luat a JOIN dieu_luat b ON a.so_hieu = b.so_hieu AND a.so_dieu = b.so_dieu AND a.hash < b.hash
WHERE daterange(a.valid_from, a.valid_to, '[)') && daterange(b.valid_from, b.valid_to, '[)');

-- 7. Phiên bản "khoảng rỗng" (bị sửa cùng ngày có hiệu lực, ví dụ BLHS 2015 + Luật 12/2017 cùng 01/01/2018)
SELECT so_hieu, count(*) FROM dieu_luat WHERE valid_from = valid_to GROUP BY 1;

-- 8. Hướng dẫn (nghị quyết HĐTP) đang trỏ tới Điều 65 BLHS
SELECT so_hieu, so_dieu, tieu_de, can_ra_soat FROM huong_dan
WHERE huong_dan_cho @> '[{"so_hieu": "100/2015/QH13", "so_dieu": "65"}]' AND valid_to IS NULL;

-- 9. Sự kiện gửi cho tầng 2
SELECT loai, bang, count(*) FROM su_kien GROUP BY 1, 2;
