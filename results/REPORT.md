# CSV header detection: sq vs DuckDB vs Python (replicating QDB'26 Table 1)

Generated 2026-12-29 02:28. Versions: `{"sq": "sq v0.59.0", "sq_bin": "/agent/repos/tmp-f8dd92cd0e1772e2/bin/sq", "duckdb": "2.0.1", "python": "3.12.3", "platform": "Linux-6.12.120+-x86_64-with-glibc2.39"}`

Method: each CSV is evaluated twice: as-is (truth: has header) and with its first 3 records removed (truth: no header), as in van Renen et al., *Improving Data Preparation for CSV Files with LLMs* (QDB'26), Section 2.4.


## Wiki (WikiDBs-10k): 42472 files (84944 labelled copies)

### This run

| Method | TP | FP | TN | FN | Err | FP rate | FN rate | Acc (strict) | Median ms |
|---|---|---|---|---|---|---|---|---|---|
| sq | 25899 | 81 | 42374 | 16573 | 17 | 0.19% | 39.02% | 80.37% | 92.4 |
| DuckDB | 42472 | 17370 | 25102 | 0 | 0 | 40.90% | 0.00% | 79.55% | 4.3 |
| Python Sniffer | 36192 | 486 | 41986 | 6280 | 0 | 1.14% | 14.79% | 92.03% | 1.0 |

### Paper's Table 1 (for reference)

| Method | TP | FP | TN | FN | FP rate | FN rate | Acc (strict) |
|---|---|---|---|---|---|---|---|
| Paper's method | 42462 | 108 | 42364 | 10 | 0.25% | 0.02% | 99.86% |
| DuckDB | 42471 | 17201 | 25271 | 1 | 40.50% | 0.00% | 79.75% |
| Python Sniffer | 38246 | 939 | 41533 | 4226 | 2.21% | 9.95% | 93.92% |

### Slice: all-string files (16403 files, no numeric cell in first 20 data rows)

This is where type-based sniffers are expected to struggle.

| Method | TP | FP | TN | FN | Err | FP rate | FN rate | Acc (strict) | Median ms |
|---|---|---|---|---|---|---|---|---|---|
| sq | 1 | 4 | 16399 | 16402 | 0 | 0.02% | 99.99% | 49.99% | 91.4 |
| DuckDB | 16403 | 15751 | 652 | 0 | 0 | 96.03% | 0.00% | 51.99% | 4.1 |
| Python Sniffer | 13551 | 128 | 16275 | 2852 | 0 | 0.78% | 17.39% | 90.92% | 0.9 |

**sq error kinds:** exit1: 17

### sq FP examples (no header, but sq said header)

- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__1965-super-prestige-pernod__tables__beginning.csv.noheader.csv`
  ```
  Murcia,municipality in Spain,+462979,130170035,6362997,4115291-8,Category:People from Murcia,mayor of Murcia,Murcia-Murcia-Spain,Spain,5c2c1…
  Monte Carlo,ward in the Principality of Monaco,,5728156677163233770006,2992741,4040153-4,Category:People from Monte Carlo,,,Monaco,dd1d37c5-…
  Ghent,"city in the province of East Flanders, Belgium",+265086,128544040,2797657,4020176-4,Category:People from Ghent,Mayor of Ghent,Ghent-B…
  Milan,Italian commune and capital city of Lombardy,+1366180,157818740,6542283,4037100-1,Category:People from Milan,mayor of Milan,Milan-Ital…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__1965-super-prestige-pernod__tables__location-or-destination-point.csv.noheader.csv`
  ```
  Bilbao,municipality and city in Spain,Category:Bilbao,Rosario,Spain,Bilbao,Greater Bilbao,Escudo de Bilbao (ovalado).svg,43.262222222222,Bil…
  Trieste,city and seaport in northeastern Italy,Category:Trieste,Beirut,Italy,Trieste,ente di decentramento regionale di Trieste,Trieste-Stem…
  Meerbeke,"section of Ninove, Belgium",,,Belgium,Meerbeke,Ninove,,50.8244,,municipality section,/m/0gxt1v,910cd833-1ca1-43db-968c-69ac1b0e142…
  Sanremo,Italian city and comune,Category:Sanremo,Helsingør,Italy,Sanremo,Province of Imperia,Sanremo-Stemma.svg,43.8175,San Remo banner.jpg,…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__1998-ncaa-division-i-mens-basketball-tournament__tables__physical-location.csv.noheader.csv`
  ```
  Hartford,"city in and capital of Connecticut, United States",41.763333333333,United States of America,Hartford County,Hartford CT.JPG,483579…
  "Washington, D.C.",capital city of the United States,38.895,United States of America,District of Columbia,DCmontage2.jpg,4140963,city in the…
  Greensboro,"city in North Carolina, United States of America",36.08,United States of America,Guilford County,Greensboro Skyline.jpg,4469146,…
  Oklahoma City,"city and state capital of Oklahoma, United States",35.4823,United States of America,Oklahoma County,Oklahoma City montage.png…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__2002-fifa-world-cup-qualification-uefa-group-8__tables__headquarters.csv.noheader.csv`
  ```
  Kutaisi,city in Georgia,Kutaisi,Georgia,Imereti,42.25,city,Category:Kutaisi,/m/0276zg,Downtown Kutaisi & White Bridge as seen from Mt Gora (…
  Almería,municipality in Spain,Almería,Spain,Almería Province,36.84,municipality of Spain,Category:Almería,/m/022358,Almería 2.jpg,350d79fe-d…
  Bucharest,capital and largest city of Romania,Bucharest,Romania,Romania,44.4,municipiu of Romania,Category:Bucharest,/m/096gm,Bucharest-Skyl…
  Wolfsburg,"city in Lower Saxony, Germany",Wolfsburg,Germany,Lower Saxony,52.423055555556,big city,Category:Wolfsburg,/m/013bkr,Schloss Wolfs…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__2011-wta-tour__tables__capital-city.csv.noheader.csv`
  ```
  Miami,"second-largest city in Florida, United States of America",2163879,+442241,153063179,4039108-5,Category:People from Miami,110148382341…
  Beijing,capital city of China,2709339,+21893095,312565158,4075971-4,Category:People of Beijing,110730292284790,Beijing-China-3,pekin-beijing…
  Moscow,capital and most populous city of Russia,2232312,+12455682,142519565,4074987-3,Category:People from Moscow,115085015172389,Moscow,mos…
  Madrid,capital and largest municipality of Spain,2155040,+3280782,155864429,4036862-2,Category:People from Madrid,106504859386230,Madrid-Spa…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__2013-uci-road-world-championships__tables__place-of-birth.csv.noheader.csv`
  ```
  Harmelen,"town and former municipality in Utrecht, the Netherlands",Woerden,Harmelen,Harmelen vlag.svg,Harmelen gemeentewapen.svg,Netherland…
  Châteaubriant,"commune in Loire-Atlantique, France",Loire-Atlantique,Châteaubriant,,Blason ville fr Châteaubriant (Loire-Atlantique).svg,Fra…
  Kastrup,"suburb of Copenhagen, Denmark",Tårnby Municipality,Kastrup (Amager),,,Denmark,55.6375,Category:Kastrup (Amager),quarter,2619030,234…
  Cottbus,"city in Brandenburg, Germany",Brandenburg,Cottbus,Hissflagge der Stadt Cottbus.svg,Wappen Cottbus.svg,Germany,51.76080555555556,Cat…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__2017-vuelta-a-guatemala__tables__followed-by.csv.noheader.csv`
  ```
  "2017 Vuelta a Guatemala, Stage 3 phase B",stage of  Vuelta a Guatemala,team time trial,2017 Vuelta a Guatemala,Guatemala,"2017 Vuelta a Gua…
  "2017 Vuelta a Guatemala, Stage 4",stage of  Vuelta a Guatemala,medium mountain stage,2017 Vuelta a Guatemala,Guatemala,"2017 Vuelta a Guate…
  "2017 Vuelta a Guatemala, Stage 5",stage of  Vuelta a Guatemala,hilly stage,2017 Vuelta a Guatemala,Guatemala,"2017 Vuelta a Guatemala, Stag…
  "2017 Vuelta a Guatemala, Stage 6",stage of  Vuelta a Guatemala,individual time trial,2017 Vuelta a Guatemala,Guatemala,"2017 Vuelta a Guate…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__25__tables__country.csv.noheader.csv`
  ```
  Poland,country in Central Europe,3177543,49.00263222,destination/poland,4046496-9,Category:People of Poland,112,Europlug,PL,00063279n,Prime …
  South Africa,country in Southern Africa,4931442,-34.834722222222,destination/south-africa,4078012-0,Category:South African people,112,Europl…
  Montenegro,country in southeastern Europe,4682866,41.84773005,destination/montenegro,4040163-7,Category:Montenegrin people,112,Europlug,MNE,…
  Turkey,transcontinental country straddling Western Asia and Southeastern Europe,4211458,35.808777777778,destination/turkey,4061163-2,Categor…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__air-to-surface-missile__tables__head-of-state.csv.noheader.csv`
  ```
  Mikhail Gorbachev,leader of the Soviet Union from 1985 to 1991,Russia,politician,Mikhail Gorbachev,n85050740,97859168,11874660X,0000 0001 20…
  Harald V of Norway,King of Norway,Norway,monarch,Harald V of Norway,n87904814,51672816,118901222,0000 0000 7860 4067,Monarch of Norway,nm045…
  Vladimir Putin,"President of Russian Federation (1999–2008, 2012–present)",Russia,politician,Vladimir Putin,n00093163,125145970358732252841,…
  Cyril Ramaphosa,President of South Africa,South Africa,politician,Cyril Ramaphosa,n85261750,43060849,135695104,0000 0001 1461 7798,member of…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__alcazaba__tables__jurisdiction.csv.noheader.csv`
  ```
  Cáceres,"town of Extremadura, Spain",Spain,Coat of Arms of Cáceres.svg,"10001–10005, 10195",39.473055555556,Luis Salaya,municipality of Spai…
  Alhaurín de la Torre,municipality of Spain,Spain,Escudo de Alhaurín de la Torre.svg,29130,36.661838,Joaquin Villanova Rueda,municipality of …
  Balconchán,municipality of Spain,Spain,Escudo de Balconchán.svg,50366,41.0875358,Jesús Saz Bello,municipality of Spain,/m/02z9sr4,Zaragoza P…
  Albuñán,municipality of Spain,Spain,,18518,37.2270817,Antonio Hidalgo Hidalgo,municipality of Spain,/m/02z7g6t,Granada Province,18005,+407,6…
  ```

### sq FN examples (has header, but sq said no header)

- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/1-acyl-sn-glycerol-3-phosphate-acyltransferase-domain-protein-family/tables/1-acyl-sn-glycerol-3-phosphate-acyltransferase-domain-protein-family.csv`
  ```
  label,description,encoded by,UniProt protein ID,cell component,molecular function,biological process,has part(s),found in taxon,RefSeq prote…
  1-acylglycerol-3-phosphate O-acyltransferase 2,mammalian protein found in Homo sapiens,AGPAT2,O15120,endoplasmic reticulum membrane,acyltran…
  1-acylglycerol-3-phosphate O-acyltransferase 1,mammalian protein found in Homo sapiens,AGPAT1,Q99943,integral component of membrane,transfer…
  1-acylglycerol-3-phosphate O-acyltransferase HP1348,microbial protein found in Helicobacter pylori 26695,1-acylglycerol-3-phosphate O-acyltr…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/1-deoxy-d-xylulose-5-phosphate-reductoisomerase-c-terminal-domain-protein-family/tables/1-deoxy-d-xylulose-5-phosphate-reductoisomerase-c-terminal-domain-protein-family.csv`
  ```
  label,description,UniProt protein ID,found in taxon,encoded by,subclass of,has part(s),molecular function,biological process,instance of,Ref…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase FTT_1574c,microbial protein found in Francisella tularensis subsp. tularensis SCHU S4,Q5NEP6…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase HP0216,microbial protein found in Helicobacter pylori 26695,P56139,Helicobacter pylori 26695…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase TTHA0856,microbial protein found in Thermus thermophilus HB8,Q5SJZ6,Thermus thermophilus HB8…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/1-deoxy-d-xylulose-5-phosphate-reductoisomerase-c-terminal-domain-protein-family/tables/encodes.csv`
  ```
  label,description,RefSeq protein ID,found in taxon,UniProt protein ID,biological process,molecular function,has part(s),encoded by,part of,i…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase    FTT_1574c,microbial protein found in Francisella tularensis subsp. tularensis SCHU S4,YP_…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase HP0216,microbial protein found in Helicobacter pylori 26695,NP_207014,Helicobacter pylori 26…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase TTHA0856,microbial protein found in Thermus thermophilus HB8,YP_144122,Thermus thermophilus …
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/1-deoxy-d-xylulose-5-phosphate-reductoisomerase-n-terminal-domain-protein-family/tables/1-deoxy-d-xylulose-5-phosphate-reductoisomerase-n-terminal-domain-protein-family.csv`
  ```
  label,description,UniProt protein ID,found in taxon,encoded by,subclass of,has part(s),molecular function,biological process,instance of,Ref…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase FTT_1574c,microbial protein found in Francisella tularensis subsp. tularensis SCHU S4,Q5NEP6…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase HP0216,microbial protein found in Helicobacter pylori 26695,P56139,Helicobacter pylori 26695…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase TTHA0856,microbial protein found in Thermus thermophilus HB8,Q5SJZ6,Thermus thermophilus HB8…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/1-deoxy-d-xylulose-5-phosphate-reductoisomerase/tables/1-deoxy-d-xylulose-5-phosphate-reductoisomerase.csv`
  ```
  label,description,UniProt protein ID,found in taxon,encoded by,subclass of,has part(s),molecular function,biological process,instance of,Ref…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase FTT_1574c,microbial protein found in Francisella tularensis subsp. tularensis SCHU S4,Q5NEP6…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase HP0216,microbial protein found in Helicobacter pylori 26695,P56139,Helicobacter pylori 26695…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase TTHA0856,microbial protein found in Thermus thermophilus HB8,Q5SJZ6,Thermus thermophilus HB8…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/1-deoxy-d-xylulose-5-phosphate-reductoisomerase/tables/encodes.csv`
  ```
  label,description,RefSeq protein ID,found in taxon,UniProt protein ID,biological process,molecular function,has part(s),encoded by,part of,i…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase    FTT_1574c,microbial protein found in Francisella tularensis subsp. tularensis SCHU S4,YP_…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase HP0216,microbial protein found in Helicobacter pylori 26695,NP_207014,Helicobacter pylori 26…
  1-deoxy-D-xylulose 5-phosphate reductoisomerase TTHA0856,microbial protein found in Thermus thermophilus HB8,YP_144122,Thermus thermophilus …
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/100-famous-japanese-mountains/tables/category-for-the-view-from-the-item.csv`
  ```
  label,description,instance of,category combines topics,Commons category
  Category:Views from Mount Fuji,Wikimedia category,Wikimedia category,view,Views from Mount Fuji
  Category:Views from Mount Zao,Wikimedia category,Wikimedia category,view,Views from Mount Zao
  Category:Views from Mount Kusatsu-Shirane,Wikimedia category,Wikimedia category,view,Views from Mount Kusatsu-Shirane
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/1000-guineas-stakes/tables/1000-guineas-stakes.csv`
  ```
  label,description,instance of,follows,followed by,point in time,country,location,sport,Freebase ID
  2013 1000 Guineas,horse race held at Newmarket Racecourse on Sunday 5 May 2013,"1,000 Guineas Stakes",2012 1000 Guineas,2014 1000 Guineas,+2…
  2003 1000 Guineas,"2003 horserace at Newmarket Racecourse, Suffolk, England","1,000 Guineas Stakes",2002 1000 Guineas,2004 1000 Guineas,+200…
  2004 1000 Guineas,"2004 horserace at Newmarket Racecourse, Suffolk, England","1,000 Guineas Stakes",2003 1000 Guineas,2005 1000 Guineas,+200…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/1000-guineas-stakes/tables/followed-by.csv`
  ```
  label,description,instance of,follows,followed by,point in time,country,location,sport,Freebase ID
  2014 1000 Guineas,"2014 horserace at Newmarket Racecourse, Suffolk, England","1,000 Guineas Stakes",2013 1000 Guineas,2015 1000 Guineas,+201…
  2004 1000 Guineas,"2004 horserace at Newmarket Racecourse, Suffolk, England","1,000 Guineas Stakes",2003 1000 Guineas,2005 1000 Guineas,+200…
  2005 1000 Guineas,192nd running of,"1,000 Guineas Stakes",2004 1000 Guineas,2006 1000 Guineas,+2005-00-00T00:00:00Z,United Kingdom,Newmarket…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/1000-guineas-stakes/tables/follows.csv`
  ```
  label,description,instance of,follows,followed by,point in time,country,location,sport,Freebase ID
  2012 1000 Guineas,"2012 horserace at Newmarket Racecourse, Suffolk, England","1,000 Guineas Stakes",2011 1000 Guineas,2013 1000 Guineas,+201…
  2002 1000 Guineas,"2002 horserace at Newmarket Racecourse, Suffolk, England","1,000 Guineas Stakes",2001 1000 Guineas,2003 1000 Guineas,+200…
  2003 1000 Guineas,"2003 horserace at Newmarket Racecourse, Suffolk, England","1,000 Guineas Stakes",2002 1000 Guineas,2004 1000 Guineas,+200…
  ```

## Data.gov: 8506 files (17012 labelled copies)

### This run

| Method | TP | FP | TN | FN | Err | FP rate | FN rate | Acc (strict) | Median ms |
|---|---|---|---|---|---|---|---|---|---|
| sq | 7203 | 31 | 8386 | 1188 | 204 | 0.37% | 14.16% | 91.64% | 104.3 |
| DuckDB | 8444 | 1061 | 7411 | 35 | 61 | 12.52% | 0.41% | 93.20% | 14.5 |
| Python Sniffer | 7964 | 337 | 8160 | 534 | 17 | 3.97% | 6.28% | 94.78% | 2.5 |

### Paper's Table 1 (for reference)

| Method | TP | FP | TN | FN | FP rate | FN rate | Acc (strict) |
|---|---|---|---|---|---|---|---|
| Paper's method | 7903 | 36 | 7907 | 40 | 0.45% | 0.50% | 99.52% |
| DuckDB | 7918 | 742 | 7201 | 25 | 9.34% | 0.31% | 95.17% |
| Python Sniffer | 7514 | 419 | 7524 | 429 | 5.28% | 5.40% | 94.66% |

### Slice: all-string files (577 files, no numeric cell in first 20 data rows)

This is where type-based sniffers are expected to struggle.

| Method | TP | FP | TN | FN | Err | FP rate | FN rate | Acc (strict) | Median ms |
|---|---|---|---|---|---|---|---|---|---|
| sq | 86 | 0 | 566 | 478 | 24 | 0.00% | 84.75% | 56.50% | 89.0 |
| DuckDB | 571 | 382 | 190 | 5 | 6 | 66.78% | 0.87% | 65.94% | 4.5 |
| Python Sniffer | 393 | 36 | 537 | 180 | 8 | 6.28% | 31.41% | 80.59% | 1.4 |

**sq error kinds:** exit1: 184, timeout: 20

### sq FP examples (no header, but sq said header)

- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/14da2207-9b6b-42a4-b471-b5688b9760e9.noheader.csv`
  ```
  "2019","23,045","1,987","6,176","13,070","1,812"
  "2020","40","0","40","0","0"
  "2021","6,525","276","1,016","5,029","204"
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/17f84b01-6cb4-4ca3-8c3e-ef505aa68eaa.noheader.csv`
  ```
  "FY23","8,805","10,002","6,353","6,703",,"6,612","7,810","17,162","18,211","10,162","6,495","7,142","2,869","1,628","15,994","9,367","1,193"…
  "FY22","3,236","1,605","32","167",,"230","1,291","451","3,319","2,838","1,297","1,798","1,142","773","6,410","1,445","280","1,856","6,676","…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/1a8aba47-ac73-425e-9081-db33810ddb39.noheader.csv`
  ```
  3,Cary Downtown Farmer's Market,135 W. Chatham Street,Cary,(919) 995-0926,https://www.caryfarmersmarket.com/,Cary,TC Mixed Use,April thru No…
  4,Growers Market of Fuquay-Varina,102 N. Main Street,Fuquay-Varina,(919) 552-0848,http://growers-market.com/,Fuquay-varina,DC-1 Downtown cen…
  5,Holly Spring's Farmer's Market,128 S. Main Street,Fuquay-Varina,(919) 567-4010,http://www.hollyspringsnc.us/319/Farmers-Market,Holly Sprin…
  6,Knightdale Farmer's Market,810 N. First Ave.,Knightdale,(919) 217-2234,http://www.knightdalenc.gov/index.aspx?page=786,Knightdale,OSP Open…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/1ae2fc6d-b9f5-4f6b-8f3c-09c5c327202b.noheader.csv`
  ```
  # RF1 and RF2 power (dBm),n=+1 step width maximum (mA),n=+1 step width minimum (mA),n=0 step/2 width maximum (mA),n=0 step/2 width minimum (…
  -12,2.30E+00,1.2,7.29E+00,6.35
  -11.5,2.46E+00,1.4,7.13E+00,6.24
  -11,2.58E+00,1.54,7.00E+00,6.12
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/25456211-176e-4473-8222-9bc6d86b23c2.noheader.csv`
  ```
  "5-11 years","3","281,266","5","1,139","VAX","2022"
  "5-11 years","3","281,266","6","669","VAX","2022"
  "5-11 years","3","281,266","7","344","VAX","2022"
  "5-11 years","3","281,266","8","164","VAX","2022"
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/29a91094-75f3-48f0-a738-f05caa785b98.noheader.csv`
  ```
  "Surviving parents","3,258","0.7%"
  "Unknown","28","0%"
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/5174fbc6-06ea-42c4-bc61-5a5f6b37030c.noheader.csv`
  ```
  -8583382.11148302,4711644.47707103,17283,DC Villages,Palisades Village,"5200 Cathedral Avenue, NW Washington, DC 20016",https://www.palisade…
  -8567350.43549924,4703095.36416791,17284,DC Villages,Pennsylvania Avenue Village East,"3130 Pennsylvania Avenue, SE Washington, DC 20020",ht…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/57caf2ab-e4ab-4c1c-98aa-f588dace47cd.noheader.csv`
  ```
  "NYCT","Express","Any Type","1,020","12","5%","N/A","N/A","N/A","N/A"
  "NYCT","New Standard","Any Type","N/A","N/A","N/A","758","0","0","0"
  "NYCT","New Standard","Zero Emissions","N/A","N/A","N/A","700","1,455","1,880","1,022"
  "NYCT","New Articulated","Any Type","N/A","N/A","N/A","425","0","0","0"
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/67e8b986-8dae-45b9-9a54-514ce7adac4d.noheader.csv`
  ```
  "1234","POINT (-112.135428 33.843805)",,,,,"12.455556","170.8625","nan"
  "1225","POINT (-112.135463 33.844024)",,,,,"11.922223","166.5","1413931756"
  "1234","POINT (-112.135418 33.84375)",,,,,"12.294445","171.5375","1413931756"
  "1229","POINT (-112.13557 33.844324)",,,,,"12.3","162.15","1413931756"
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/6c4c0b8a-becc-44ed-9287-c41970047c65.noheader.csv`
  ```
  3,4/30/2013 11:00,3,4/30/2013 11:00,4/30/2013,11:00,2013,NA,-12.228882,-0.022433,NA,NA,6.096304,-18.968631,NA,0
  4,4/30/2013 12:00,4,4/30/2013 12:00,4/30/2013,12:00,2013,1.850766,-12.412428,-0.318146,NA,NA,5.892364,-19.131783,NA,0
  5,4/30/2013 13:00,5,4/30/2013 13:00,4/30/2013,13:00,2013,1.187961,-12.77952,-0.54248,NA,NA,5.933152,-19.34592,NA,0
  6,4/30/2013 14:00,6,4/30/2013 14:00,4/30/2013,14:00,2013,1.218552,-12.47361,-0.460904,NA,NA,5.810788,-19.264344,-16.972659,0
  ```

### sq FN examples (has header, but sq said no header)

- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/000d63f7-02fe-4885-a99f-b5ce8d5365c7.csv`
  ```
  "Matter Name","Docket/Index.","Court Name","Judge","App Docket","App Court","Plaintiffs/Petitioners Firms","Defendants/Respondents & Firms",…
  "013 STREET WEST HOUSING CORP vs COMM OF FINANCE & TAX COM","206456/1995","Supreme Court - New York",,,,"Podell, Schwartz, Schechter & Banfi…
  "018-A TRUST & THE BANK OF NY MELLON VS CHARLOTTE GARDENS HOUSING DEVELOPMENT FUND CO, INC., ET AL.","022542/2019E","Supreme Court - Bronx",…
  "034-12 36TH AVENUE, LLC VS CITY OF NY","604339/2006","Supreme Court - New York","Kornreich, Shirley Werner","604339/2006","Appellate Divisi…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/0023c5c9-1505-4ac4-9a5d-ba4144054bb2.csv`
  ```
  "First Name","Last Name","Email Address","Organization","State","Comment","Additional Document"
  "Dayne","Delahoussaye ","Dayne.delahoussaye@neste.com","Neste",,,"https://data.oregon.gov/views/vfvi-6kt7/files/b17dde5d-0550-48bd-b72c-1d84…
  "Tracy","Richardson","tracyr@subutil.com","Springfield Utility Board","Oregon","SUB's Clean Fuels Program Rulemaking Comments","https://data…
  "Lindsay","Fitzgerald","ci@regi.com","REG",,,"https://data.oregon.gov/views/vfvi-6kt7/files/8b271604-38a5-428c-a69e-1a58d215e599?file_name=R…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/003f3c79-2ee2-4e70-a72a-4b93078e2e7d.csv`
  ```
  NPI,PROVIDER NAME,ADDRESS LINE 1,ADDRESS LINE 2,CITY,STATE,ZIP,MEDICARE ID EFFECTIVE DATE,PHONE
  1003081399 1013055110,BAART BEHAVIORAL HEALTH SERVICES IN,617 COMSTOCK RD,STE 5,BERLIN,VT,05602-8498,1/1/2020,8022232003
  1003150004,AMS OF WISCONSIN LLC,9532 E 16 FRONTAGE RD,STE 100,ONALASKA,WI,54650-6742,1/1/2020,9202322332
  1003362484,BHG XLII LLC,5715 PRINCESS ANNE RD,,VIRGINIA BEACH,VA,23462-3222,1/1/2020,7579620748
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/00ccb4d1-5f62-4006-a41b-c5b486f087ef.csv`
  ```
  "Date","State","COVID-19 tests reported","Total cases","Confirmed cases","Probable cases","Hospitalized cases","Total deaths","Confirmed dea…
  "06/24/2022","CONNECTICUT","14,738,996","825,075","738,855","86,220","229","11,034","9,025","2,009","74,782","104,154","137,619","133,336","…
  "06/23/2022","CONNECTICUT","14,729,240","824,295","738,168","86,127","233","11,034","9,025","2,009","74,724","104,113","137,520","133,173","…
  "06/22/2022","CONNECTICUT","14,720,602","823,625","737,598","86,027","233","11,033","9,024","2,009","74,674","104,073","137,414","133,077","…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/00ee9fea-6c9f-438c-b97f-1fe595b61dfa.csv`
  ```
  "Women ages 18 to 44 years who received a routine check up within the past year, 2018 BRFSS. ",,,,,,,
  ,,,,,,,
  Geography,Year,Strata,Strata Name,Percent,Lower 95% CL,Upper 95% CL,Standard Error
  California,2018,Total population,Total population,65.5,59.5,71.5,3.0
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/00ff81c6-9c97-4aa8-929d-d7078b977873.csv`
  ```
  "Clinic Name","Phone","Fax","County","Location 1"
  "Wicomico County Health Department","410-543-6962","410-548-5151","Wicomico","300 W. Carroll Street Salisbury MD 21801 (38.363276, -75.60304…
  "Planned Parenthood of Maryland - Owings Mills","410-363-1655","410-581-9105","Baltimore County","9129 Reisterstown Road Owings Mills MD 211…
  "Garrett County Clinic","301-334-7770","301-334-7771","Garrett","1025 Memorial Drive Oakland MD 21550 (39.414475, -79.393725)"
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/0132d561-0cdd-4c1f-b028-7234aec6bdd2.csv`
  ```
  ###METADATA###,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  #Title: Tracy Louvers EIS data,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  #Summary: EIS barrier properties,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  #Author: Allen Skaja,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/01dbccf3-45cc-4e6e-9cd9-a312381414bd.csv`
  ```
  Date,TMSIS Change Description
  3/6/2019,"Removed obsolete and non-implemented aid codes: 5G, 5M, 5N, 5X, 5Y, 6D, 7L, 65, 34, 37, 0C, 0S, 1D, 2D, 2X, 2Y, 4D, 5H, 5L, 7U, 7Y…
  3/6/2019,"Added ""Multiple"" category to metadata definitions in Medicaid or CHIP and TMSIS Type columns, due to aid code 38."
  3/6/2019,"Under Category column, change ""CN Mandatory"" category to ""Mandatory""."
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/01dc138f-dc93-4aa4-9d35-d9a68062c81b.csv`
  ```
  "Measure","Summary"
  "HB 2100 (https://olis.leg.state.or.us/liz/2017R1/Measures/Overview/HB2100)","Provides that portion of U.S. Highway 20 shall be known as Ore…
  ODVA Notes 01/20/17 -  Creates memorial signs for 26 Medal of Honor recipients on I-5 and I-205. No fiscal impact: state may not use public …
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/0254eede-5639-49a0-ad48-29f06fe95570.csv`
  ```
  Enrollment ID,Legal Business Name,Street Address Line 1,Street Address Line 2,City,State,ZIP Code,Practice Location Phone Number,Specialty N…
  "O20240906001286","OPTUM INFUSION SVCS 308 LLC","485 N JUNIPER DR","STE 2","CHANDLER","AZ","85226-2543","(888) 705-4470","HOME INFUSION THER…
  "O20210121000184","I V SOLUTIONS LLC","165 HANSEN CT","STE 106","WOOD DALE","IL","60191-1110","8479454444-1110","HOME INFUSION THERAPY SUPPL…
  "O20210116000092","OMNICARE HOME HEALTH, INC.","2430 AMSLER ST","STE A","TORRANCE","CA","90505-5302","(310) 228-3141","HOME INFUSION THERAPY…
  ```
