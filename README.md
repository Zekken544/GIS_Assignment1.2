# Дэлгэрмөрөн голын өргөнийг хиймэл дагуулын зургаар хэмжих нь

Энэ Python апп өргөрөг, уртрагаас эхлээд Sentinel-2 L2A зураг хайж, усны харагдах өргөнийг нэг тогтмол хөндлөн огтлол дээр тооцоолно. Дэлгэрмөрөн голын жишээ цэг: 49.64254167, 100.12999722.

## Windows setup

### 1. Install Python

Open PowerShell and run the following. If Python 3.14 with Tkinter is already installed, continue to step 2.

```powershell
winget install --id Python.Python.3.14 --exact --source winget
```

Close and reopen PowerShell after installing Python so the new commands are available.

### 2. Download and run the app

Paste this into the new PowerShell window. It downloads the project to your Documents folder, installs the Python packages in a virtual environment, and opens the app. Internet access is required for setup and for **Analyze**.

```powershell
$documents = [Environment]::GetFolderPath('MyDocuments')
$project = Join-Path $documents 'GIS_Assignment1.2-main'
if (Test-Path -LiteralPath $project) {
    throw "Project already exists at $project. Use the existing-folder commands below."
}
$zip = Join-Path ([IO.Path]::GetTempPath()) ("GIS_Assignment1.2-" + [guid]::NewGuid() + ".zip")
Invoke-WebRequest -Uri 'https://github.com/Zekken544/GIS_Assignment1.2/archive/refs/heads/main.zip' -OutFile $zip -ErrorAction Stop
Expand-Archive -LiteralPath $zip -DestinationPath $documents -ErrorAction Stop
Set-Location -LiteralPath $project
python -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment.' }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Could not install the Python packages.' }
.\.venv\Scripts\python.exe app.py
```

If you already have the project files, open PowerShell in that folder and use the last five lines above. To reopen an installed copy, run `.\.venv\Scripts\python.exe app.py` from its folder.

Paste decimal latitude and longitude separated by a comma, or paste coordinates directly from Google Earth. Click **Analyze**. The default public imagery source works without credentials.

To use the optional Copernicus Process API, copy `.env.example` to `.env` and fill in both OAuth values. Git ignores `.env`. [Copernicus authentication](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/Authentication.html)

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
