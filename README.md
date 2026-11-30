# Дэлгэрмөрөн голын өргөнийг хиймэл дагуулын зургаар хэмжих нь

Энэ Python апп өргөрөг, уртрагаас эхлээд Sentinel-2 L2A зураг хайж, усны харагдах өргөнийг нэг тогтмол хөндлөн огтлол дээр тооцоолно. Дэлгэрмөрөн голын жишээ цэг: 49.64254167, 100.12999722.

## Windows setup

1. Install Python with Tkinter and run the following in this folder.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

2. For the default public imagery route, leave both .env values blank. To use the Copernicus Process API instead, create an OAuth client and put both values in the local .env file. Git ignores that file. [Copernicus authentication](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/Authentication.html)
3. Start the app.

   ```powershell
   .\.venv\Scripts\python.exe app.py
   ```

4. Paste decimal latitude and longitude separated by a comma, or paste degrees, minutes, and seconds from Google Earth. Then select **Analyze**. The initial location is the Дэлгэрмөрөн bend. Processing several dates can take a few minutes.

## Аргачлал

- STAC каталогоос координатын эргэн тойрон дахь Sentinel-2 L2A зургийн огноог хайна. 2021 болон ойрын жилүүдийн харьцуулах улирлын зургийг хугацааны цонхоор сонгоно. Мөн сүүлийн 45 хоногийн хамгийн сүүлийн найм хүртэлх зургийг шалгана.
- Нээлттэй Sentinel-2 COG зургаас эсвэл Copernicus Process API-аар тухайн хэсгийг авч, ижил UTM торонд 10 м алхамтай буулгана. Ногоон ба ойрын хэт улаан туяаны сувгаар NDWI тооцож, индексийн босго эсвэл SCL-ийн усны ангиллаар боломжит усны пикселийг тогтооно. Үүл, үүлний сүүдэр, цас болон өгөгдөлгүй пикселийг SCL ба dataMask давхаргаар хасна.
- Олон зурагт давтан харагдах, цэгээс 120 м доторх уснаас сувгийн чиглэлийг тооцож, түүнд хөндлөн шугам үүсгэнэ. Усны төв цэгийг дайрсан, хоёр талдаа харагдах хуурай газраар хязгаарлагдсан усан хэсгийн өргөнийг тухайн шугам дээр хэмжинэ.
- Ижил улирлын гурваас доошгүй хэмжилтийн медиан, хамгийн өргөн ажиглалт, хамгийн сүүлийн ашиглах боломжтой зураг болон CSV гаргана. Медианд хамгийн ойр бодит зургийг ердийн төлөвийн жишээ болгон үзүүлнэ.

Хэмжилт нь 10 м пиксел бүхий оптик зургаас гарсан ойролцоо утга. 2 м алхмаар шугамыг дээжлэх нь эх өгөгдлийн нарийвчлалыг нэмэхгүй. Мөстэй болон үүлтэй зураг, салаалсан суваг, нарийн гол эсвэл ус бүрхсэн сүүдэр үр дүнд нөлөөлнө. Хамгийн өргөн ажиглалт нь зөвхөн шалгасан өдрүүдийн хамгийн их утга. Үерийн оргилыг тогтоохын тулд усны түвшний бие даасан мэдээ шаардлагатай.

[Copernicus STAC](https://documentation.dataspace.copernicus.eu/APIs/STAC.html) · [Sentinel-2 L2A bands and masks](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/S2L2A.html)




## Дэлгэрмөрөн голын туршилт

2021 оны таван зургийн туршилтад дөрөв дээр нь нэг хөндлөн огтлолын өргөнийг хэмжив. 8 сарын 11-ний зураг дээр огтлолын орчимд үүлний нөлөөтэй тул хэмжилт гараагүй.

| Зураг авсан огноо (UTC) | Харагдах усны өргөн (м, ойролцоогоор) |
| --- | ---: |
| 2021-07-07 | 28 |
| 2021-07-30 | 166 |
| 2021-09-15 | 42 |
| 2021-09-20 | 28 |

Туршсан зургуудын медиан 35 м, хамгийн их ажиглагдсан өргөн 166 м байв. Аппын ердийн хайлт олон жил хамардаг учир огтлолын чиглэл болон гарсан үр дүн өөр байж болно.

Мэдээллийн эх сурвалж: [Copernicus Sentinel-2](https://dataspace.copernicus.eu/data-collections/copernicus-sentinel-missions/sentinel-2), нээлттэй растер хуулбарын түгээлт [Earth Search](https://github.com/Element84/earth-search/blob/main/docs/collections/sentinel-2-l2a.md).
