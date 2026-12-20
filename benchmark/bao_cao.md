# Báo cáo xây dựng bộ dữ liệu đánh giá truy xuất Điều luật

## 1. Giới thiệu

Hệ thống hỏi đáp pháp luật của đồ án hoạt động theo hai tầng. Tầng thứ nhất xây dựng kho luật theo thời gian. Tầng
thứ hai nhận câu hỏi của người dùng và truy xuất những Điều luật liên quan để làm căn cứ trả lời. Chất lượng của tầng
thứ hai phụ thuộc trước hết vào việc truy xuất có tìm đúng Điều luật hay không. Muốn đo được điều đó, cần một tập câu
hỏi thực tế mà với mỗi câu, tập Điều luật đúng đã được xác định trước.

Báo cáo này trình bày cách xây dựng tập câu hỏi đó (gọi là bộ benchmark) từ các tuyển tập và bộ dữ liệu hỏi đáp pháp luật có sẵn,
mô tả đặc điểm của bộ dữ liệu thu được và chỉ ra những hạn chế cần lưu ý khi dùng nó để đánh giá.

## 2. Dữ liệu nguồn

Dữ liệu nguồn gồm 7 tuyển tập hỏi đáp (1.257 câu) và một phần bộ hỏi đáp của Thư viện Pháp luật (595 câu):

| Tuyển tập | Số câu | Nguồn |
|---|---|---|
| Hỏi đáp pháp luật dân sự (3 tập) | 542 | VKSND tối cao, LuatVietnam, luatsuhcm.com |
| Hỏi đáp pháp luật hình sự (3 tập) | 523 | VKSND tối cao, LuatVietnam, luatsuhcm.com |
| Giải đáp vướng mắc của TANDTC và VKSNDTC | 192 | 19 công văn giải đáp nghiệp vụ |
| Hỏi đáp pháp luật Thư viện Pháp luật | 595 | thuvienphapluat.vn, chọn từ 109.543 câu (mục 3.5) |

Mỗi câu gồm phần câu hỏi (thường là một tình huống cụ thể), phần trả lời, thông tin nguồn, ngày trả lời và đường dẫn
tới bài gốc. Nguồn dữ liệu có hai loại:

- **Nguồn chính thống:** TANDTC, VKSNDTC và VKSND tối cao. Câu trả lời do cơ quan tư pháp soạn, trích dẫn chặt chẽ.
- **Nguồn tư vấn:** LuatVietnam, luatsuhcm.com, Thư viện Pháp luật. Câu trả lời do luật sư hoặc biên tập viên soạn,
  cách trích dẫn không thống nhất.

Dữ liệu nguồn không có trường nào ghi riêng các Điều luật được áp dụng. Thông tin này chỉ nằm trong nội dung câu trả
lời, dưới dạng những câu như "theo quy định tại điểm a khoản 2 Điều 173 Bộ luật Hình sự năm 2015".

## 3. Phương pháp xây dựng

Với 7 tuyển tập, bộ benchmark được tạo qua bốn bước: ba bước đầu tự động, bước cuối là lọc lại các câu dựa trên luật
cũ. Câu nào không qua được một bước thì bị loại khỏi bộ dữ liệu. Nguồn Thư viện Pháp luật được bổ sung sau, đi qua
cùng các bước với một số khác biệt nêu ở mục 3.5. Cuối cùng, các câu đáng ngờ của cả hai nhóm được rà soát lại (mục
3.6).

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
tắc 4, nhãn chỉ gồm `BLDS - 640; BLDS - 644`. (Câu này sau đó vẫn bị loại ở bước 3.4.)

### 3.3. Đối chiếu với kho luật

Mỗi nhãn được đối chiếu với kho luật của tầng thứ nhất. Nhãn trỏ tới Điều không tồn tại trong kho thì bị loại; câu không
còn nhãn nào thì bị loại.

### 3.4. Loại câu viện dẫn bộ luật bản cũ

Quy tắc 4 chỉ nhận ra bộ luật cũ khi câu trả lời ghi năm ban hành ngay sau tên. Nhiều câu trả lời, nhất là của nguồn tư
vấn, viết "Điều 139 Bộ luật Hình sự" mà không ghi năm, trong khi Điều 139 đó là của BLHS 1999 (tội lừa đảo, nay là Điều
174). Quy tắc gán nhầm thành Điều cùng số của bản 2015. Đồ án chỉ làm với bốn bộ luật 2015, nên những câu này bị loại
khỏi bộ benchmark. Một câu bị loại nếu câu trả lời:

1. nhắc tới bản cũ của một trong bốn bộ luật (năm 1985, 1999, 2003, 2004, 2005, kể cả "sửa đổi, bổ sung năm 2009"),
   kể cả khi đặt cạnh bản 2015 để so sánh;
2. không có ngày trả lời và viện dẫn bộ luật mà không ghi năm, vì không có căn cứ để biết là bản nào;
3. có ngày trả lời trước khi bản 2015 của bộ luật đó có hiệu lực (BLTTDS 01/7/2016, BLDS 01/01/2017, BLHS và BLTTHS
   01/01/2018) và viện dẫn bộ luật đó mà không ghi năm.

Câu không có ngày nhưng ghi rõ "năm 2015" sau tên bộ luật vẫn được giữ.

### 3.5. Nguồn Thư viện Pháp luật

Nguồn này lấy từ bộ dữ liệu công khai
[tmquan/thuvienphapluat-vn-hdpl](https://huggingface.co/datasets/tmquan/thuvienphapluat-vn-hdpl), gồm 109.543 bài
hỏi đáp của mục Hỏi đáp pháp luật trên thuvienphapluat.vn, đăng từ năm 2016 đến năm 2026. Câu hỏi do người dân gửi,
câu trả lời do biên tập viên soạn. Phần lớn thuộc các lĩnh vực ngoài phạm vi kho (hành chính, giáo dục, thuế, lao
động), nên trước khi gán nhãn đã chọn trước 595 câu:

1. câu trả lời có trích ít nhất một Điều của một trong bốn bộ luật (2.138 câu, theo trường trích dẫn có sẵn của bộ dữ
   liệu);
2. đăng từ năm 2018, khi cả bốn bộ luật 2015 đã có hiệu lực;
3. câu trả lời không nhắc bản cũ của bốn bộ luật (cùng tiêu chí như mục 3.4).

Trường trích dẫn có sẵn của bộ dữ liệu chỉ dùng để chọn câu, không dùng làm nhãn: kiểm tra thủ công cho thấy trường
này thiếu những Điều quan trọng và có cả Điều được nhắc trong lời luật. Nhãn được rút bằng chính các quy tắc ở mục 3.2.

Khác với các tuyển tập, câu trả lời của Thư viện Pháp luật chép nguyên văn điều luật mà không đặt trong ngoặc kép,
thường theo khuôn "Căn cứ Điều N Bộ luật … quy định … như sau:" rồi đến lời luật. Nếu để nguyên, quy tắc 5 không nhận
ra lời luật, và mọi tham chiếu chéo bên trong lời luật bị tính thành nhãn. Ví dụ câu trả lời về tội sản xuất, buôn bán
hàng cấm chép Điều 190 BLHS, trong đó có "các điều 232, 234, 244, …", và rút ra tới 96 nhãn. Vì vậy, khi tách câu,
lời luật được đánh dấu như một đoạn trích: bắt đầu sau dòng kết thúc bằng "như sau:" hoặc từ dòng tiêu đề "Điều N.",
kết thúc khi gặp dòng mở đầu lời người trả lời ("Căn cứ", "Theo", "Tại", "Như vậy", …) hoặc dòng câu hỏi. Sau khi đánh
dấu, câu nói trên còn 3 nhãn: `BLHS - 190; BLHS - 51; BLHS - 27`.

Lĩnh vực của câu Thư viện Pháp luật được suy từ nhãn: câu có nhãn BLHS hoặc BLTTHS thuộc hình sự, còn lại thuộc dân sự.

### 3.6. Rà soát câu và nhãn đáng ngờ

Quy tắc chỉ nhìn vào cách viện dẫn, không hiểu nội dung, nên một số câu có nhãn không khớp với điều được hỏi. Hai lượt
rà soát được thực hiện sau khi gán nhãn.

**Loại câu.** 194 câu được chọn để đọc lại: những câu mà hệ truy xuất không tìm thấy nhãn nào trong 50 kết quả đầu, và
những câu có từ 6 nhãn trở lên. Việc đọc và phân loại do một mô hình ngôn ngữ thực hiện, có kiểm tra lại vài câu. Câu
khó nhưng nhãn hợp lý vẫn được giữ. 121 câu bị loại vì một trong ba lý do:

1. căn cứ chính của câu trả lời nằm ở luật khác (Luật Hôn nhân và gia đình, Luật Nhà ở, …), bốn bộ luật chỉ được nhắc
   phụ: 53 câu;
2. phần lớn nhãn đến từ một danh sách Điều được chép lại, ví dụ "một trong các tội quy định tại các điều 168, 169, …,
   290", không liên quan tới câu hỏi: 39 câu;
3. không phải câu hỏi pháp lý, ví dụ xin mẫu hợp đồng, hỏi về dự thảo văn bản: 29 câu.

**Sửa nhãn.** Ở 17 câu khác, một số nhãn bị gán nhầm bộ luật: Điều thuộc văn bản khác như Luật Hôn nhân và gia đình 2014,
Luật sửa đổi BLHS 2017, BLHS 1999, hoặc người trả lời gõ nhầm số Điều. Sau khi đối chiếu với câu trả lời, nhãn sai được
bỏ; trường hợp gõ nhầm thì thay bằng Điều có nội dung được trích. Ví dụ câu HS-0314 ghi "Điều 104" nhưng trích lời của
tội hiếp dâm, nên nhãn được sửa thành `BLHS - 141`.

## 4. Kết quả

### 4.1. Quy mô

| | 7 tuyển tập | Thư viện Pháp luật | Tổng |
|---|---|---|---|
| Câu trong dữ liệu nguồn | 1.257 | 595 | 1.852 |
| Loại: câu trả lời không viện dẫn Điều nào của bốn bộ luật | 337 | 97 | 434 |
| Loại: Điều được viện dẫn không có trong kho | 2 | 0 | 2 |
| Loại: viện dẫn bộ luật bản cũ | 171 | 0 | 171 |
| Loại: căn cứ chính nằm ở luật khác | 21 | 32 | 53 |
| Loại: nhãn chép cả danh sách Điều | 19 | 20 | 39 |
| Loại: không phải câu hỏi pháp lý | 0 | 29 | 29 |
| **Còn lại trong bộ benchmark** | **707 (56,2%)** | **417 (70,1%)** | **1.124 (60,7%)** |

Với Thư viện Pháp luật, 595 câu là số câu đã chọn trước (mục 3.5), nên không có câu nào bị loại vì bộ luật bản cũ. 97
câu bị loại vì sau khi bỏ lời luật chép nguyên văn, câu trả lời không còn tự viện dẫn Điều nào của bốn bộ luật.
Thường gặp là Điều thuộc bốn bộ luật chỉ xuất hiện trong lời của một văn bản khác, ví dụ Điều 34 Bộ luật Lao động dẫn
chiếu Điều 328 BLTTHS.

![Số câu giữ lại theo nguồn](hinh/1_giu_theo_nguon.png)

| Nguồn | Số câu gốc | Số câu giữ lại | Tỉ lệ |
|---|---|---|---|
| TANDTC | 144 | 112 | 77,8% |
| VKSNDTC | 48 | 36 | 75,0% |
| VKSND tối cao | 189 | 136 | 72,0% |
| LuatVietnam | 548 | 370 | 67,5% |
| luatsuhcm.com | 328 | 53 | 16,2% |
| Thư viện Pháp luật | 595 | 417 | 70,1% |

Tỉ lệ giữ lại phản ánh mức độ trích dẫn chặt chẽ và độ mới của từng nguồn:

- Với hai cơ quan TANDTC và VKSNDTC, khoảng 77% câu được giữ. Câu trả lời luôn ghi rõ số Điều và tên bộ luật; phần bị
  loại chủ yếu là các công văn giải đáp những năm 2016–2017, khi BLHS 1999 vẫn đang được áp dụng.
- Với luatsuhcm.com, chỉ giữ được 16,2%. Nhiều câu trả lời mang tính hướng dẫn chung, hoặc dựa vào luật chuyên ngành
  (đất đai, hôn nhân và gia đình, thi hành án) nằm ngoài phạm vi kho. Nguồn này cũng không ghi ngày đăng và phần lớn
  câu trả lời viện dẫn bộ luật không ghi năm, nên bị loại ở bước 3.4.

Theo lĩnh vực, tính trên 7 tuyển tập:

- Hình sự giữ được 365/613 câu (59,5%).
- Dân sự giữ được 342/644 câu (53,1%). Tỉ lệ thấp hơn vì các vấn đề dân sự thường được giải quyết bằng luật chuyên
  ngành thay vì BLDS và BLTTDS.

Thư viện Pháp luật bổ sung 338 câu hình sự và 79 câu dân sự. Cả bộ benchmark có 703 câu hình sự (62,5%) và 421 câu
dân sự (37,5%).

### 4.2. Đặc điểm của nhãn

| Thông số | Giá trị |
|---|---|
| Tổng số cặp (câu, Điều) | 2.580 |
| Số Điều khác nhau | 837 |
| Số nhãn trung bình mỗi câu | 2,30 (trung vị 2) |
| Câu có đúng một nhãn | 405 (36,0%) |
| Câu có nhãn thuộc từ hai bộ luật trở lên | 136 (12,1%) |
| Số nhãn lớn nhất của một câu | 12 |

![Phân bố số nhãn mỗi câu](hinh/2_so_nhan_moi_cau.png)

Phần lớn câu hỏi có từ một đến ba nhãn, phù hợp với thực tế: một tình huống pháp lý thường xoay quanh một vài điều
luật chính.

Câu Thư viện Pháp luật có nhiều nhãn hơn (trung bình 2,65, trung vị 3) so với 7 tuyển tập (2,08, trung vị 2), vì mỗi
bài thường trả lời hai, ba câu hỏi nhỏ, mỗi câu hỏi nhỏ dẫn một Điều riêng.

Sau bước rà soát ở mục 3.6, chỉ còn 3 câu mang từ 10 nhãn trở lên: DS-0070 (12 nhãn), DS-0069 và TV-0328 (10 nhãn). Các
bài liệt kê hàng chục tội danh cùng lúc đã bị loại. 31 câu có từ 6 nhãn trở lên; với những câu này, chỉ số đo trên top-k
nhỏ sẽ thấp một cách tất yếu, nên khi đánh giá cần xét riêng.

### 4.3. Phân bố theo bộ luật và độ phủ

| Bộ luật | Số nhãn | Số câu | Số Điều khác nhau | Tổng số Điều | Độ phủ |
|---|---|---|---|---|---|
| BLHS | 1.309 | 665 | 309 | 428 | 72,2% |
| BLTTHS | 245 | 125 | 130 | 511 | 25,4% |
| BLDS | 813 | 382 | 276 | 689 | 40,1% |
| BLTTDS | 213 | 90 | 122 | 517 | 23,6% |

![Độ phủ theo bộ luật](hinh/3_do_phu_bo_luat.png)

Bộ benchmark nghiêng về luật nội dung (BLHS, BLDS) hơn luật tố tụng, đúng với những vấn đề người dân thường hỏi. Nguồn
Thư viện Pháp luật làm sự lệch này rõ hơn: phần lớn câu của nguồn này thuộc BLHS, đưa độ phủ của BLHS từ 37,6% lên 72,2%.
Tính trên cả bốn bộ luật, 837 trên 2.145 Điều (39,0%) xuất hiện trong ít nhất một nhãn, trong đó 252 Điều chỉ có nhờ
nguồn Thư viện Pháp luật. Bộ benchmark vẫn chưa đánh giá được khả năng truy xuất đối với khoảng 61% số Điều còn lại,
nhất là hai bộ luật tố tụng.

![15 Điều được hỏi nhiều nhất](hinh/4_top_dieu.png)

Các Điều được hỏi nhiều nhất chia thành ba nhóm:

- **Phần chung BLHS:** tình tiết giảm nhẹ và tăng nặng (Điều 51, 52), thời hiệu truy cứu (Điều 27), phân loại tội
  phạm (Điều 9), tuổi chịu trách nhiệm hình sự (Điều 12), miễn trách nhiệm hình sự (Điều 29), tử hình (Điều 40),
  nguyên tắc xử lý (Điều 3). Nhóm này tăng mạnh nhờ nguồn Thư viện Pháp luật, vốn hay trả lời kèm mức hình phạt, thời
  hiệu và tuổi chịu trách nhiệm.
- **Tội phạm phổ biến:** cố ý gây thương tích (Điều 134), đánh bạc (Điều 321), cho vay lãi nặng (Điều 201).
- **Dân sự:** thừa kế theo pháp luật (Điều 651 BLDS), bồi thường thiệt hại ngoài hợp đồng (Điều 584, 590), lãi suất
  (Điều 468).

### 4.4. Độ dài văn bản

| Số từ | Trung bình | Trung vị | Phân vị 90 | Lớn nhất |
|---|---|---|---|---|
| Câu hỏi | 73 | 54 | 138 | 1.068 |
| Câu trả lời | 719 | 706 | 1.270 | 3.323 |

Câu hỏi có độ dài vừa phải (trung vị 54 từ), phù hợp với giới hạn đầu vào của các mô hình embedding thông dụng.
Câu hỏi của Thư viện Pháp luật ngắn nhất (trung vị 32 từ) vì thường chỉ là câu hỏi chung ("Tội trộm cắp tài sản đi
tù nhiều nhất bao nhiêu năm?"), không mô tả tình huống; câu trả lời lại dài nhất (trung vị 1.046 từ) vì chép nguyên
văn điều luật. Câu hỏi từ VKSNDTC cũng ngắn (trung vị 55 từ) vì là câu hỏi nghiệp vụ cô đọng. Câu hỏi gửi tới VKSND
tối cao (trung vị 100 từ) và luatsuhcm.com (trung vị 120 từ, chỉ 53 câu) dài nhất vì thường mô tả tình huống nhiều
tình tiết.

### 4.5. Yếu tố thời gian

![Số câu theo năm trả lời](hinh/5_theo_nam.png)

Các câu trả lời trải từ năm 2016 đến năm 2026. Câu của 7 tuyển tập tập trung nhiều nhất vào 2020–2021; câu của Thư
viện Pháp luật phần lớn thuộc 2023–2026 (416/417 câu), nhiều nhất là năm 2025 (237 câu). Có 55 câu không xác định được
ngày: 53 câu từ luatsuhcm.com (nguồn này không ghi ngày đăng) và 2 câu từ LuatVietnam. Đây đều là những câu có ghi rõ
"năm 2015" sau tên bộ luật (mục 3.4). Câu thuộc các công văn giải đáp chỉ xác định được
năm, và được quy ước là ngày 31/12 của năm đó.

Do kho luật của đồ án lưu từng phiên bản của mỗi Điều theo thời gian, có thể kiểm tra Điều được viện dẫn tại thời điểm
trả lời có còn là phiên bản đang có hiệu lực hay không:

| Tình trạng của Điều được viện dẫn | Số nhãn |
|---|---|
| Không thay đổi đến nay | 2.232 |
| Đã được sửa đổi sau ngày trả lời | 235 |
| Đã bị bãi bỏ | 27 |
| Không có hiệu lực tại ngày trả lời | 9 |
| Không xác định được ngày | 77 |

Cả 9 nhãn "không có hiệu lực" thuộc các công văn giải đáp năm 2016–2017, viện dẫn rõ bộ luật năm 2015 trước ngày
bộ luật có hiệu lực, nên vẫn đúng là Điều của bản 2015.

Có 173 câu chứa ít nhất một Điều đã được sửa đổi sau ngày trả lời. Tập trung nhiều nhất ở:

- Điều 134 BLHS (cố ý gây thương tích): 30 câu;
- nhóm tội phạm về ma túy (Điều 249–251, 255 BLHS);
- Điều 40 BLHS (tử hình) và các tội tham ô, nhận hối lộ (Điều 353, 354 BLHS).

Với các câu này, câu trả lời mẫu có thể không còn đúng theo luật hiện hành. Đây là nhóm câu có giá trị riêng để đánh
giá khả năng trả lời theo đúng thời điểm của hệ thống, vốn là mục tiêu chính của đồ án.

## 5. Hạn chế

1. **Viện dẫn bộ luật cũ không ghi năm.** Bước 3.4 đã loại các câu có dấu hiệu dựa trên luật cũ, nhưng vẫn có thể còn
   sót câu có ngày trả lời sau năm 2018 mà vẫn viện dẫn số Điều của bản cũ không ghi năm. Ngược lại, bước này loại cả
   một số câu có nhãn đúng (ví dụ câu so sánh bản cũ với bản 2015), làm bộ benchmark nhỏ đi và mất gần hết nguồn
   luatsuhcm.com.
2. **Nhãn chưa đầy đủ.** Nhãn chỉ gồm những Điều người trả lời đã viện dẫn. Một Điều có liên quan mà không được viện
   dẫn thì không có trong nhãn. Do đó, kết quả đo trên bộ benchmark là cận dưới của chất lượng truy xuất thực tế.
3. **Mức chi tiết.** Nhãn dừng ở mức Điều, chưa xét tới khoản và điểm.
4. **Bước rà soát có thể làm kết quả đẹp hơn thực tế.** 72 trong 121 câu bị loại ở mục 3.6 được đưa vào diện xem xét chỉ
   vì hệ truy xuất không tìm thấy nhãn nào. Câu sai nhãn mà hệ truy xuất vẫn tìm thấy thì không được xem lại. Vì vậy điểm
   đo trên bộ 1.124 câu không so trực tiếp được với điểm đo trước khi rà soát. Việc phân loại lại do mô hình ngôn ngữ
   thực hiện, chưa được người đọc kiểm tra toàn bộ.
5. **Kiểm định thủ công còn ít.** Kết quả gán nhãn mới được kiểm tra thủ công trên khoảng 30 câu của 7 tuyển tập và
   vài câu của Thư viện Pháp luật. Các lỗi phát hiện được đã được sửa trong quy tắc. Cần kiểm tra trên một mẫu ngẫu
   nhiên lớn hơn để ước lượng độ chính xác của nhãn.
6. **Nguồn Thư viện Pháp luật.** Câu trả lời do biên tập viên soạn, không phải cơ quan tư pháp. Việc nhận ra lời luật
   chép nguyên văn dựa vào khuôn trình bày ("như sau:", "Điều N."), nên có thể sót đoạn lời luật không theo khuôn, hoặc
   bỏ nhầm viện dẫn của người trả lời nằm ngay sau lời luật. Câu hỏi của nguồn này ngắn và chung chung, khác với câu
   hỏi mô tả tình huống của các nguồn còn lại. 215/417 câu hỏi chứa sẵn số Điều ("Điều 190 Bộ luật Hình sự quy định
   … thế nào?"), làm việc truy xuất dễ hơn thực tế.

## 6. Kết luận

Bộ benchmark gồm 1.124 câu hỏi pháp luật thực tế, mỗi câu gắn với tập Điều luật đúng (trung bình 2,30 Điều), thuộc bốn
bộ luật 2015 nền tảng về hình sự và dân sự: 707 câu từ 7 tuyển tập hỏi đáp và 417 câu từ Thư viện Pháp luật. Nhãn
được rút tự động bằng quy tắc, sau đó loại các câu dựa trên bộ luật bản cũ và rà soát lại những câu đáng ngờ.

Khi đánh giá tầng truy xuất, mỗi câu hỏi được đưa vào hệ thống, và tập Điều truy xuất được so với nhãn theo hai chỉ số:

- **Recall@k:** tỉ lệ nhãn nằm trong k kết quả đầu.
- **MRR:** nghịch đảo thứ hạng của Điều đúng đầu tiên.

Từ những hạn chế đã nêu, kết quả nên được báo cáo trên toàn bộ 1.124 câu và trên các tập con:

- câu từ nguồn chính thống (284 câu), là tập có nhãn tin cậy nhất;
- câu của 7 tuyển tập (707 câu) và câu của Thư viện Pháp luật (417 câu), tách riêng vì hai nhóm khác nhau về cách hỏi;
- câu có không quá 5 nhãn (1.093 câu);
- 173 câu có Điều đã được sửa đổi sau ngày trả lời.
