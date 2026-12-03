# Báo cáo xây dựng bộ dữ liệu đánh giá truy xuất Điều luật

## 1. Giới thiệu

Hệ thống hỏi đáp pháp luật của đồ án hoạt động theo hai tầng. Tầng thứ nhất xây dựng kho luật theo thời gian. Tầng
thứ hai nhận câu hỏi của người dùng và truy xuất những Điều luật liên quan để làm căn cứ trả lời. Chất lượng của tầng
thứ hai phụ thuộc trước hết vào việc truy xuất có tìm đúng Điều luật hay không. Muốn đo được điều đó, cần một tập câu
hỏi thực tế mà với mỗi câu, tập Điều luật đúng đã được xác định trước.

Báo cáo này trình bày cách xây dựng tập câu hỏi đó (gọi là bộ benchmark) từ các tuyển tập hỏi đáp pháp luật có sẵn,
mô tả đặc điểm của bộ dữ liệu thu được và chỉ ra những hạn chế cần lưu ý khi dùng nó để đánh giá.

## 2. Dữ liệu nguồn

Dữ liệu nguồn gồm 7 tuyển tập hỏi đáp, tổng cộng 1.257 câu:

| Tuyển tập | Số câu | Nguồn |
|---|---|---|
| Hỏi đáp pháp luật dân sự (3 tập) | 542 | VKSND tối cao, LuatVietnam, luatsuhcm.com |
| Hỏi đáp pháp luật hình sự (3 tập) | 523 | VKSND tối cao, LuatVietnam, luatsuhcm.com |
| Giải đáp vướng mắc của TANDTC và VKSNDTC | 192 | 19 công văn giải đáp nghiệp vụ |

Mỗi câu gồm phần câu hỏi (thường là một tình huống cụ thể), phần trả lời, thông tin nguồn, ngày trả lời và đường dẫn
tới bài gốc. Nguồn dữ liệu có hai loại:

- **Nguồn chính thống:** TANDTC, VKSNDTC và VKSND tối cao. Câu trả lời do cơ quan tư pháp soạn, trích dẫn chặt chẽ.
- **Nguồn tư vấn:** LuatVietnam, luatsuhcm.com. Câu trả lời do luật sư hoặc biên tập viên soạn, cách trích dẫn
  không thống nhất.

Dữ liệu nguồn không có trường nào ghi riêng các Điều luật được áp dụng. Thông tin này chỉ nằm trong nội dung câu trả
lời, dưới dạng những câu như "theo quy định tại điểm a khoản 2 Điều 173 Bộ luật Hình sự năm 2015".

## 3. Phương pháp xây dựng

Bộ benchmark được tạo tự động qua ba bước. Câu nào không qua được một bước thì bị loại khỏi bộ dữ liệu.

### 3.1. Tách câu

Mỗi tuyển tập được cắt thành từng câu theo cấu trúc cố định của tài liệu: số câu, câu hỏi, câu trả lời, nguồn, đường
dẫn. Ở bước này, văn bản được làm sạch:

- loại bỏ các phần không thuộc nội dung pháp lý như lời chào, quảng cáo dịch vụ, số điện thoại tư vấn, chữ ký ban biên
  tập;
- chuẩn hóa mã Unicode, vì một phần tài liệu gốc (764 đoạn) dùng kiểu dấu tổ hợp khiến cùng một chữ có hai cách mã
  hóa khác nhau.

### 3.2. Gán nhãn

Nhãn của một câu là tập các Điều thuộc bốn bộ luật trong kho mà câu trả lời đã viện dẫn: Bộ luật Hình sự (BLHS), Bộ
luật Tố tụng hình sự (BLTTHS), Bộ luật Dân sự (BLDS), Bộ luật Tố tụng dân sự (BLTTDS), đều là bản năm 2015. Nhãn
được ghi ở mức Điều, ví dụ `BLHS - 173`.

Việc gán nhãn dựa trên quy tắc, không dùng mô hình ngôn ngữ:

1. Mỗi lần nhắc tới "Điều N" (kể cả dạng liệt kê như "Điều 51 và Điều 52", "các điều 134, 135 và 226") được gắn với
   văn bản có tên đứng ngay sau.
2. Nếu không có tên văn bản đi kèm, hoặc văn bản được gọi là "Bộ luật này", thì lấy văn bản được nhắc gần nhất phía
   trước.
3. Dạng "Tội … (Điều 251)" và "Điều 134: Tội …" được xác định là BLHS.
4. Chỉ giữ các Điều của bốn bộ luật bản 2015. Điều của bộ luật cũ (BLDS 2005, BLHS 1999) và của văn bản khác (nghị
   quyết, nghị định, các luật khác) bị loại.
5. Phần nằm trong ngoặc kép là lời trích nguyên văn điều luật. Các tham chiếu "Điều N" bên trong nó là tham chiếu nội
   bộ của điều luật, không phải viện dẫn của người trả lời, nên không được tính.

Ví dụ, câu trả lời của câu DS-0016 viện dẫn Điều 663, 664, 668, 669 BLDS 2005 và Điều 640, 644 BLDS 2015. Theo quy
tắc 4, nhãn chỉ gồm `BLDS - 640; BLDS - 644`.

### 3.3. Đối chiếu với kho luật

Mỗi nhãn được đối chiếu với kho luật của tầng thứ nhất. Nhãn trỏ tới Điều không tồn tại trong kho thì bị loại; câu không
còn nhãn nào thì bị loại.

## 4. Kết quả

### 4.1. Quy mô

| | Số câu |
|---|---|
| Câu trong dữ liệu nguồn | 1.257 |
| Loại: câu trả lời không viện dẫn Điều nào của bốn bộ luật | 337 |
| Loại: Điều được viện dẫn không có trong kho | 2 |
| **Còn lại trong bộ benchmark** | **918 (73,0%)** |

![Số câu giữ lại theo nguồn](hinh/1_giu_theo_nguon.png)

| Nguồn | Số câu gốc | Số câu giữ lại | Tỉ lệ |
|---|---|---|---|
| TANDTC | 144 | 137 | 95,1% |
| VKSNDTC | 48 | 44 | 91,7% |
| VKSND tối cao | 189 | 152 | 80,4% |
| LuatVietnam | 548 | 412 | 75,2% |
| luatsuhcm.com | 328 | 173 | 52,7% |

Tỉ lệ giữ lại phản ánh mức độ trích dẫn chặt chẽ của từng nguồn:

- Với hai cơ quan TANDTC và VKSNDTC, trên 90% câu được giữ, vì câu trả lời luôn ghi rõ số Điều và tên bộ luật.
- Với luatsuhcm.com, chỉ giữ được khoảng một nửa. Nhiều câu trả lời mang tính hướng dẫn chung, hoặc dựa vào luật
  chuyên ngành (đất đai, hôn nhân và gia đình, thi hành án) nằm ngoài phạm vi kho.

Theo lĩnh vực:

- Hình sự giữ được 499/613 câu (81,4%).
- Dân sự giữ được 419/644 câu (65,1%). Tỉ lệ thấp hơn vì các vấn đề dân sự thường được giải quyết bằng luật chuyên
  ngành thay vì BLDS và BLTTDS.

### 4.2. Đặc điểm của nhãn

| Thông số | Giá trị |
|---|---|
| Tổng số cặp (câu, Điều) | 2.252 |
| Số Điều khác nhau | 749 |
| Số nhãn trung bình mỗi câu | 2,45 (trung vị 2) |
| Câu có đúng một nhãn | 405 (44,1%) |
| Câu có nhãn thuộc từ hai bộ luật trở lên | 133 (14,5%) |
| Số nhãn lớn nhất của một câu | 72 |

![Phân bố số nhãn mỗi câu](hinh/2_so_nhan_moi_cau.png)

Phần lớn câu hỏi có từ một đến ba nhãn, phù hợp với thực tế: một tình huống pháp lý thường xoay quanh một vài điều
luật chính.

Có 24 câu mang từ 10 nhãn trở lên, ví dụ VM-0192 có 72 nhãn và HS-0342 có 31 nhãn. Đây là các bài tổng hợp, liệt kê
nhiều tội danh cùng lúc. Với những câu này, chỉ số đo trên top-k nhỏ sẽ thấp một cách tất yếu, nên khi đánh giá cần
xét riêng nhóm này.

### 4.3. Phân bố theo bộ luật và độ phủ

| Bộ luật | Số nhãn | Số câu | Số Điều khác nhau | Tổng số Điều | Độ phủ |
|---|---|---|---|---|---|
| BLHS | 1.064 | 493 | 212 | 428 | 49,5% |
| BLTTHS | 282 | 122 | 151 | 511 | 29,5% |
| BLDS | 708 | 355 | 265 | 689 | 38,5% |
| BLTTDS | 198 | 84 | 121 | 517 | 23,4% |

![Độ phủ theo bộ luật](hinh/3_do_phu_bo_luat.png)

Bộ benchmark nghiêng về luật nội dung (BLHS, BLDS) hơn luật tố tụng, đúng với những vấn đề người dân thường hỏi.
Tính trên cả bốn bộ luật, 749 trên 2.145 Điều (34,9%) xuất hiện trong ít nhất một nhãn. Nghĩa là bộ benchmark không
đánh giá được khả năng truy xuất đối với khoảng hai phần ba số Điều còn lại.

![15 Điều được hỏi nhiều nhất](hinh/4_top_dieu.png)

Các Điều được hỏi nhiều nhất chia thành ba nhóm:

- **Tội phạm phổ biến:** cố ý gây thương tích, lừa đảo và lạm dụng tín nhiệm chiếm đoạt tài sản, trộm cắp, đánh bạc,
  ma túy.
- **Tình tiết giảm nhẹ và tăng nặng:** Điều 51, 52 BLHS.
- **Dân sự:** thừa kế theo pháp luật, bồi thường thiệt hại ngoài hợp đồng (Điều 651, 584, 590 BLDS).

### 4.4. Độ dài văn bản

| Số từ | Trung bình | Trung vị | Phân vị 90 | Lớn nhất |
|---|---|---|---|---|
| Câu hỏi | 98 | 83 | 160 | 1.068 |
| Câu trả lời | 500 | 407 | 926 | 12.911 |

Câu hỏi có độ dài vừa phải (trung vị 83 từ), phù hợp với giới hạn đầu vào của các mô hình embedding thông dụng.
Câu hỏi từ VKSNDTC ngắn nhất (trung vị 51 từ) vì là câu hỏi nghiệp vụ cô đọng. Câu hỏi gửi tới VKSND tối cao dài
nhất (trung vị 101 từ) vì thường mô tả tình huống nhiều tình tiết.

### 4.5. Yếu tố thời gian

![Số câu theo năm trả lời](hinh/5_theo_nam.png)

Các câu trả lời trải từ năm 2016 đến năm 2026, tập trung nhiều nhất vào 2020–2021. Có 176 câu không xác định được
ngày, phần lớn từ luatsuhcm.com (nguồn này không ghi ngày đăng). Câu thuộc các công văn giải đáp chỉ xác định được
năm, và được quy ước là ngày 31/12 của năm đó.

Do kho luật của đồ án lưu từng phiên bản của mỗi Điều theo thời gian, có thể kiểm tra Điều được viện dẫn tại thời điểm
trả lời có còn là phiên bản đang có hiệu lực hay không:

| Tình trạng của Điều được viện dẫn | Số nhãn |
|---|---|
| Không thay đổi đến nay | 1.648 |
| Đã được sửa đổi sau ngày trả lời | 219 |
| Đã bị bãi bỏ | 24 |
| Chưa có hiệu lực tại ngày trả lời (câu trả lời dựa trên luật cũ) | 23 |
| Không xác định được ngày | 338 |

Có 135 câu chứa ít nhất một Điều đã được sửa đổi sau ngày trả lời. Tập trung nhiều nhất ở:

- Điều 134 BLHS (cố ý gây thương tích): 35 câu;
- nhóm tội phạm về ma túy (Điều 248–251, 255 BLHS).

Với các câu này, câu trả lời mẫu có thể không còn đúng theo luật hiện hành. Đây là nhóm câu có giá trị riêng để đánh
giá khả năng trả lời theo đúng thời điểm của hệ thống, vốn là mục tiêu chính của đồ án.

## 5. Hạn chế

1. **Viện dẫn bộ luật cũ không ghi năm.** Một số câu trả lời, chủ yếu từ nguồn tư vấn, viện dẫn theo số Điều của BLHS
   1999 nhưng không ghi năm ban hành, ví dụ "Điều 202 Bộ luật Hình sự". Phương pháp dựa trên quy tắc không phân biệt
   được trường hợp này nên gán nhầm sang Điều cùng số của bản 2015. Lỗi này hầu như không xuất hiện ở nguồn chính
   thống.
2. **Nhãn chưa đầy đủ.** Nhãn chỉ gồm những Điều người trả lời đã viện dẫn. Một Điều có liên quan mà không được viện
   dẫn thì không có trong nhãn. Do đó, kết quả đo trên bộ benchmark là cận dưới của chất lượng truy xuất thực tế.
3. **Mức chi tiết.** Nhãn dừng ở mức Điều, chưa xét tới khoản và điểm.
4. **Kiểm định thủ công còn ít.** Kết quả gán nhãn mới được kiểm tra thủ công trên khoảng 30 câu. Các lỗi phát hiện
   được đã được sửa trong quy tắc. Cần kiểm tra trên một mẫu ngẫu nhiên lớn hơn để ước lượng độ chính xác của nhãn.

## 6. Kết luận

Bộ benchmark gồm 918 câu hỏi pháp luật thực tế, mỗi câu gắn với tập Điều luật đúng (trung bình 2,45 Điều), thuộc bốn
bộ luật nền tảng về hình sự và dân sự. Bộ dữ liệu được xây dựng hoàn toàn tự động bằng quy tắc và có thể tái tạo khi
bổ sung dữ liệu nguồn.

Khi đánh giá tầng truy xuất, mỗi câu hỏi được đưa vào hệ thống, và tập Điều truy xuất được so với nhãn theo hai chỉ số:

- **Recall@k:** tỉ lệ nhãn nằm trong k kết quả đầu.
- **MRR:** nghịch đảo thứ hạng của Điều đúng đầu tiên.

Từ những hạn chế đã nêu, kết quả nên được báo cáo trên toàn bộ 918 câu và trên ba tập con:

- câu từ nguồn chính thống (333 câu), là tập có nhãn tin cậy nhất;
- câu có không quá 5 nhãn;
- 135 câu có Điều đã được sửa đổi sau ngày trả lời.
