# CSV header detection: sq vs DuckDB vs Python (replicating QDB'26 Table 1)

Generated 2026-12-29 04:21. Versions: `{"sq": "sq v0.59.0-147-gfd6fa77e", "sq_bin": "/agent/repos/tmp-f8dd92cd0e1772e2/bin/sq-master-fd6fa77e", "duckdb": "2.0.1", "python": "3.12.3", "platform": "Linux-6.12.120+-x86_64-with-glibc2.39"}`

Method: each CSV is evaluated twice: as-is (truth: has header) and with its first 3 records removed (truth: no header), as in van Renen et al., *Improving Data Preparation for CSV Files with LLMs* (QDB'26), Section 2.4.


## Wiki (WikiDBs-10k): 42472 files (84944 labelled copies)

### This run

| Method | TP | FP | TN | FN | Err | FP rate | FN rate | Acc (strict) | Median ms |
|---|---|---|---|---|---|---|---|---|---|
| sq | 41663 | 288 | 42184 | 809 | 0 | 0.68% | 1.90% | 98.71% | 99.5 |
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
| sq | 15594 | 186 | 16217 | 809 | 0 | 1.13% | 4.93% | 96.97% | 98.8 |
| DuckDB | 16403 | 15751 | 652 | 0 | 0 | 96.03% | 0.00% | 51.99% | 4.1 |
| Python Sniffer | 13551 | 128 | 16275 | 2852 | 0 | 0.78% | 17.39% | 90.92% | 0.9 |

### sq FP examples (no header, but sq said header)

- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__1906-intercalated-games__tables__properties-for-this-type.csv.noheader.csv`
  ```
  San Jose del Monte,city of the Philippines in the province of Bulacan,San Jose del Monte,component city,/m/01sn4r,Category:San Jose del Mont…
  1999,year,1999,calendar year,,Category:1999
  unbinilium,hypothetical chemical element with the atomic number 120,Unbinilium,chemical element,/m/0hr49,Category:Unbinilium
  Yaroslavl,"city in the Yaroslavl Oblast, Russia",Yaroslavl,subdivision of Russia,/m/0196_0,Category:Yaroslavl
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__1906-intercalated-games__tables__use.csv.noheader.csv`
  ```
  rope,"linear collection of plies, yarns or strands which are twisted or braided together",braid,Ropes,/m/01xc8d,Rope.jpg,04115362-n
  association football kit,equipment and attire worn by players,sports uniform,Association football equipment,/m/0dp8ry,Deportivo Nicolás Marí…
  rowing boat,oarspowered boat,boat,Rowboats,/m/056ks2,(Woman in Hat Rowing a Boat) - Google Art Project.jpg,04122550-n
  athletics track,running tracks found in track and field stadia,pitch,Athletics tracks,/m/09k4zf2,All-weather running track.jpg,04044101-n
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__1948-summer-olympics__tables__use.csv.noheader.csv`
  ```
  boxing glove,padded glove worn by boxers,combat sport,Boxing gloves,/m/025sx7z,sports glove,Boxing gloves.jpg
  barbell,exercise equipment used in weight training,weightlifting,Barbells,/m/03_163,exercise weight,Olympic barbell.jpg
  swimming pool,excavation or containment structure filled with water and used for swimming,swimming,Swimming pools,/m/0b_rs,sports venue,Fm s…
  association football kit,equipment and attire worn by players,association football,Association football equipment,/m/0dp8ry,sports uniform,D…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__1960-summer-olympics__tables__use.csv.noheader.csv`
  ```
  racing bicycle,type of bicycle used for road racing,/m/03hrb5,road bicycle racing,bicycle,Racing bicycles,ZOOMLP-5921-Xelius-EFI-400-CP-075.…
  athletics track,running tracks found in track and field stadia,/m/09k4zf2,athletics,pitch,Athletics tracks,All-weather running track.jpg
  barbell,exercise equipment used in weight training,/m/03_163,weightlifting,exercise weight,Barbells,Olympic barbell.jpg
  rowing boat,oarspowered boat,/m/056ks2,,boat,Rowboats,(Woman in Hat Rowing a Boat) - Google Art Project.jpg
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__1963-pan-american-games__tables__properties-for-this-type.csv.noheader.csv`
  ```
  Chamelet,"commune in Rhône, France",/m/03ql6d_,commune of France,Chamelet,Category:Chamelet
  10 Hygiea,main-belt asteroid,/m/035y_8,asteroid,10 Hygiea,
  Yaroslavl,"city in the Yaroslavl Oblast, Russia",/m/0196_0,subdivision of Russia,Yaroslavl,Category:Yaroslavl
  Daniel Morgan,"American pioneer, soldier, and politician (1736-1802)",/m/01jkp9,human,Daniel Morgan,Category:Daniel Morgan
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__1963-pan-american-games__tables__use.csv.noheader.csv`
  ```
  boxing glove,padded glove worn by boxers,Boxing gloves,/m/025sx7z,sports glove,Boxing gloves.jpg,02888703-n
  swimming pool,excavation or containment structure filled with water and used for swimming,Swimming pools,/m/0b_rs,sports venue,Fm stirling p…
  foil,fencing weapon and discipline,Foils,/m/026q93,cold weapon,Pariser.jpg,03380421-n
  judogi,Japanese name for the traditional uniform,Judogis,/m/06f_w4,keikogi,,
  ```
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
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__1975-mediterranean-games__tables__properties-for-this-type.csv.noheader.csv`
  ```
  San Jose del Monte,city of the Philippines in the province of Bulacan,San Jose del Monte,component city,/m/01sn4r,CSJDMjf.JPG
  Caligula,third Roman emperor (AD 12-41) (r. AD 37-41),Caligula,human,/m/01_31,Gaius Caligula Head.jpg
  10 Hygiea,main-belt asteroid,10 Hygiea,asteroid,/m/035y_8,SPHERE image of Hygiea.jpg
  Yaroslavl,"city in the Yaroslavl Oblast, Russia",Yaroslavl,subdivision of Russia,/m/0196_0,Yarolslav colage.png
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/pairs/wikidbs_10k__databases__1976-summer-olympics__tables__use.csv.noheader.csv`
  ```
  canoe,light boat that is paddled,/m/0ph39,rowing boat,Canoes,Boat on Euphrates.jpg,02954794-n
  swimming pool,excavation or containment structure filled with water and used for swimming,/m/0b_rs,sports venue,Swimming pools,Fm stirling p…
  association football kit,equipment and attire worn by players,/m/0dp8ry,sports uniform,Association football equipment,Deportivo Nicolás Marí…
  horse,domesticated four-footed mammal from the equine family,/m/03k3r,Equidae,Horses,Biandintz eta zaldiak - modified2.jpg,02377103-n
  ```

### sq FN examples (has header, but sq said no header)

- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/14-3-3-domain-superfamily/tables/14-3-3-domain-superfamily.csv`
  ```
  label,description,Ensembl protein ID,encoded by,UniProt protein ID,molecular function,has part(s),found in taxon,RefSeq protein ID,instance …
  Tyrosine 3-monooxygenase/tryptophan 5-monooxygenase activation protein beta,mammalian protein found in Homo sapiens,ENSP00000300161,YWHAB,P3…
  Tyrosine 3-monooxygenase/tryptophan 5-monooxygenase activation protein gamma,mammalian protein found in Homo sapiens,ENSP00000306330,YWHAG,P…
  Tyrosine 3-monooxygenase/tryptophan 5-monooxygenase activation protein epsilon,mammalian protein found in Homo sapiens,ENSP00000264335,YWHAE…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/14-3-3-domain-superfamily/tables/encodes.csv`
  ```
  label,description,Ensembl protein ID,encoded by,UniProt protein ID,molecular function,has part(s),found in taxon,RefSeq protein ID,instance …
  Tyrosine 3-monooxygenase/tryptophan 5-monooxygenase activation protein beta,mammalian protein found in Homo sapiens,ENSP00000300161,YWHAB,P3…
  Tyrosine 3-monooxygenase/tryptophan 5-monooxygenase activation protein gamma,mammalian protein found in Homo sapiens,ENSP00000306330,YWHAG,P…
  Tyrosine 3-monooxygenase/tryptophan 5-monooxygenase activation protein epsilon,mammalian protein found in Homo sapiens,ENSP00000264335,YWHAE…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/16s-rrna-processing-protein-rimm/tables/16s-rrna-processing-protein-rimm.csv`
  ```
  label,description,UniProt protein ID,found in taxon,encoded by,subclass of,has part(s),cell component,molecular function,biological process,…
  16S rRNA-processing protein RimM FTT_0151,microbial protein found in Francisella tularensis subsp. tularensis SCHU S4,Q5NIC5,Francisella tul…
  Ribosome maturation factor RimM HP1149,microbial protein found in Helicobacter pylori 26695,O25767,Helicobacter pylori 26695,ribosome matura…
  Ribosome maturation factor RimM PA3744,microbial protein found in Pseudomonas aeruginosa PAO1,Q9HXQ0,Pseudomonas aeruginosa PAO1,ribosome ma…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/2-oxoglutarate-dehydrogenase-e1-component-n-terminal-domain-protein-family/tables/2-oxoglutarate-dehydrogenase-e1-component-n-terminal-domain-protein-family.csv`
  ```
  label,description,UniProt protein ID,encoded by,biological process,molecular function,has part(s),found in taxon,RefSeq protein ID,instance …
  Oxoglutarate dehydrogenase L,mammalian protein found in Homo sapiens,Q9ULD0,OGDHL,glycolytic process,protein binding,"Multifunctional 2-oxog…
  Oxoglutarate dehydrogenase,mammalian protein found in Homo sapiens,Q02218,OGDH,glycolytic process,oxoglutarate dehydrogenase (NAD+) activity…
  2-oxoglutarate dehydrogenase subunit E1 PP_4189,microbial protein found in Pseudomonas putida KT2440,Q88FA9,2-oxoglutarate dehydrogenase sub…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/26s-proteasome-regulatory-subunit-4/tables/26s-proteasome-regulatory-subunit-4.csv`
  ```
  label,description,UniProt protein ID,encoded by,Ensembl protein ID,biological process,molecular function,cell component,has part(s),found in…
  "Proteasome 26S subunit, ATPase 1",mammalian protein found in Homo sapiens,P62191,PSMC1,ENSP00000261303,positive regulation of RNA polymeras…
  "Protease (prosome, macropain) 26S subunit, ATPase 1",mammalian protein found in Mus musculus,P62192,Psmc1,ENSMUSP00000021595,positive regul…
  Proteasome regulatory particle base subunit RPT2 YDL007W,fungal protein found in Saccharomyces cerevisiae S288c,P40327,RPT2,YDL007W,peptide …
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/26s-proteasome-regulatory-subunit-4/tables/encodes.csv`
  ```
  label,description,UniProt protein ID,encoded by,Ensembl protein ID,biological process,molecular function,cell component,has part(s),found in…
  "Proteasome 26S subunit, ATPase 1",mammalian protein found in Homo sapiens,P62191,PSMC1,ENSP00000261303,positive regulation of RNA polymeras…
  "Protease (prosome, macropain) 26S subunit, ATPase 1",mammalian protein found in Mus musculus,P62192,Psmc1,ENSMUSP00000021595,positive regul…
  Proteasome regulatory particle base subunit RPT2 YDL007W,fungal protein found in Saccharomyces cerevisiae S288c,P40327,RPT2,YDL007W,peptide …
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/35-cyclic-nucleotide-phosphodiesterase-catalytic-domain-protein-family/tables/35-cyclic-nucleotide-phosphodiesterase-catalytic-domain-protein-family.csv`
  ```
  label,description,UniProt protein ID,encoded by,Ensembl protein ID,biological process,cell component,molecular function,has part(s),found in…
  Phosphodiesterase 5A,mammalian protein found in Homo sapiens,O76074,PDE5A,ENSP00000347046,positive regulation of MAP kinase activity,cytosol…
  Phosphodiesterase 6A,mammalian protein found in Homo sapiens,P16499,PDE6A,ENSP00000255266,response to stimulus,membrane,phosphoric diester h…
  Phosphodiesterase 7A,mammalian protein found in Homo sapiens,Q13946,PDE7A,ENSP00000368730,cAMP catabolic process,cytosol,hydrolase activity,…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/35-cyclic-nucleotide-phosphodiesterase-catalytic-domain-protein-family/tables/encodes.csv`
  ```
  label,description,UniProt protein ID,encoded by,Ensembl protein ID,RefSeq protein ID,found in taxon,biological process,molecular function,ha…
  "Phosphodiesterase 5A, cGMP-specific",mammalian protein found in Mus musculus,Q8CG03,Pde5a,ENSMUSP00000069011,NP_700471,house mouse,positive…
  "Rod cGMP-specific 3',5'-cyclic phosphodiesterase subunit alpha",mouse protein (annotated by UniProtKB/Swiss-Prot P27664),P27664,Pde6a,,,hou…
  Phosphodiesterase 7A,mammalian protein found in Mus musculus,P70453,Pde7a,ENSMUSP00000088863,NP_001116231,house mouse,cAMP catabolic process…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/35-cyclic-nucleotide-phosphodiesterase-catalytic-domain-superfamily/tables/35-cyclic-nucleotide-phosphodiesterase-catalytic-domain-superfamily.csv`
  ```
  label,description,UniProt protein ID,encoded by,Ensembl protein ID,biological process,cell component,molecular function,has part(s),found in…
  Phosphodiesterase 5A,mammalian protein found in Homo sapiens,O76074,PDE5A,ENSP00000347046,positive regulation of MAP kinase activity,cytosol…
  Phosphodiesterase 6A,mammalian protein found in Homo sapiens,P16499,PDE6A,ENSP00000255266,response to stimulus,membrane,phosphoric diester h…
  Phosphodiesterase 7A,mammalian protein found in Homo sapiens,Q13946,PDE7A,ENSP00000368730,cAMP catabolic process,cytosol,hydrolase activity,…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/wiki/raw/wikidbs_10k/databases/35-cyclic-nucleotide-phosphodiesterase-catalytic-domain-superfamily/tables/encodes.csv`
  ```
  label,description,UniProt protein ID,encoded by,Ensembl protein ID,RefSeq protein ID,found in taxon,biological process,molecular function,ha…
  "Phosphodiesterase 5A, cGMP-specific",mammalian protein found in Mus musculus,Q8CG03,Pde5a,ENSMUSP00000069011,NP_700471,house mouse,positive…
  "Rod cGMP-specific 3',5'-cyclic phosphodiesterase subunit alpha",mouse protein (annotated by UniProtKB/Swiss-Prot P27664),P27664,Pde6a,,,hou…
  Phosphodiesterase 7A,mammalian protein found in Mus musculus,P70453,Pde7a,ENSMUSP00000088863,NP_001116231,house mouse,cAMP catabolic process…
  ```

## Data.gov: 8506 files (17012 labelled copies)

### This run

| Method | TP | FP | TN | FN | Err | FP rate | FN rate | Acc (strict) | Median ms |
|---|---|---|---|---|---|---|---|---|---|
| sq | 8210 | 66 | 8353 | 186 | 197 | 0.78% | 2.22% | 97.36% | 108.2 |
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
| sq | 538 | 31 | 535 | 26 | 24 | 5.48% | 4.61% | 92.98% | 91.6 |
| DuckDB | 571 | 382 | 190 | 5 | 6 | 66.78% | 0.87% | 65.94% | 4.5 |
| Python Sniffer | 393 | 36 | 537 | 180 | 8 | 6.28% | 31.41% | 80.59% | 1.4 |

**sq error kinds:** exit1: 176, timeout: 21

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
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/20d233e9-db1f-4220-9ddb-02b22ae40b64.noheader.csv`
  ```
  "POINT (-122.46048182447957 47.44738006448855)","Vashon"
  "POINT (-122.02350735888184 47.590306967328)","Sammamish"
  "POINT (-122.19459205810463 47.70165187501564)","Kirkland"
  "POINT (-121.90861723488956 47.64608058002064)","Carnation"
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/25456211-176e-4473-8222-9bc6d86b23c2.noheader.csv`
  ```
  "5-11 years","3","281,266","5","1,139","VAX","2022"
  "5-11 years","3","281,266","6","669","VAX","2022"
  "5-11 years","3","281,266","7","344","VAX","2022"
  "5-11 years","3","281,266","8","164","VAX","2022"
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/295d49b5-a415-410e-9783-ba21b3e6dd55.noheader.csv`
  ```
  APHN_WQ,OBRI_07,Field Msr/Obs,OBRI,NA,Daddys Creek near Hebbertsburg,6/14/2013,9:30,EDT,6/14/2013 9:30,90.0,2.08,7.00,20.94,74,8.2,92,
  APHN_WQ,OBRI_13,Field Msr/Obs,OBRI,0028,Little Obed at Crossville,10/28/15,14:00,EDT,10/28/2015 14:00,4.07,,7.47,15.00,252,8.2,81,
  APHN_WQ,OBRI_01,Field Msr/Obs,OBRI,0025,Clear Creek at Norris Ford,10/29/15,9:45,EDT,10/29/2015 9:45,38.3,,6.65,13.74,61,8.5,82,
  APHN_WQ,OBRI_02,Field Msr/Obs,OBRI,0026,White Creek near mouth,10/29/15,12:45,EDT,10/29/2015 12:45,4.92,4.66,6.74,13.90,51,7.0,68,
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/29a91094-75f3-48f0-a738-f05caa785b98.noheader.csv`
  ```
  "Surviving parents","3,258","0.7%"
  "Unknown","28","0%"
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/3f28bef4-66ac-4ba9-9cb8-47adc62c3ec9.noheader.csv`
  ```
  1454556.72417864,540415.522380054,93,Central,Phase A,B,
  1450433.68846147,545729.101647899,94,Graham,Phase A,N,
  1471792.90821014,530934.812995061,95,Sharon Amity,Phase A,Y,
  1463768.36257946,533841.713349223,96,Coliseum Ovens,Phase A,Y,
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/pairs/40b42f12-8584-4911-8ff5-ab0cb664966a.noheader.csv`
  ```
  "01M142","P.S. 142 Amalia Castro"
  "02M003","Fairmont Neighborhood School"
  "02M006","P.S. 006 Lillie D. Blake"
  "02M042","P.S. 042 Benjamin Altman"
  ```

### sq FN examples (has header, but sq said no header)

- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/00ee9fea-6c9f-438c-b97f-1fe595b61dfa.csv`
  ```
  "Women ages 18 to 44 years who received a routine check up within the past year, 2018 BRFSS. ",,,,,,,
  ,,,,,,,
  Geography,Year,Strata,Strata Name,Percent,Lower 95% CL,Upper 95% CL,Standard Error
  California,2018,Total population,Total population,65.5,59.5,71.5,3.0
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/0132d561-0cdd-4c1f-b028-7234aec6bdd2.csv`
  ```
  ###METADATA###,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  #Title: Tracy Louvers EIS data,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  #Summary: EIS barrier properties,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  #Author: Allen Skaja,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/0449c43a-d489-4fd5-93af-347ac6a8d35d.csv`
  ```
  ############################################################################,,,,,,,,,,
  The table contains calculated ideal-gas properties,,,,,,,,,,
  ,,,,,,,,,,
  Abbreviation,Meaning,Units,,,,,,,,
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/04858e0d-bea6-4e5d-9e9d-411092b9092c.csv`
  ```
  "Gender","2009","2010","2011","2012","2013","2014","2015","2016","2017","2018"
  "Female","614,363","653,908","677,790","743,056","779,581","798,610","837,747","873,799","959,512","1,078,739"
  "Male","8,026,429","8,172,580","8,266,314","8,540,857","8,522,580","8,617,344","8,752,844","8,863,827","8,942,443","9,030,055"
  "Total","8,640,792","8,826,488","8,944,104","9,283,913","9,302,161","9,415,954","9,590,591","9,737,626","9,901,955","10,108,794"
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/0664f071-6e43-41a0-81ae-2d0dbd5bf3f5.csv`
  ```
  Extraction Date:,3/5/2025,,,-8 Data suppressed due to small cell size,,,,,,,,,,,
  Updated:,,,,-9 Data suppressed due to data quality concerns ,,,,,,,,,,,
  Revised:,,,,,,,,,,,,,,,
  "Source: U.S. Department of Education, Office of Special Education Programs. EDFacts Data Warehouse (EDW): “IDEA Part B Exiting LEA Collecti…
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/083bb12d-0569-40c8-b396-3ffd0029bbc2.csv`
  ```
  Created,8/27/2012,,,,,,,,,,,,,,,,,,
  Updated,  ,,,,,,,,,,,,,,,,,,
  Revised(F),1/3/2013,,,,,,,,,,,,,,,,,,
  ,,,,,,,,,,,,,,,,,,,
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/0a6c2c67-4232-48c0-a76c-e1df3e9d8a8f.csv`
  ```
  1/11/2024 16:08,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  TIC monthly reports on Cross-Border Portfolio Financial Flows,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  Link: https://treasury.gov/resource-center/data-chart-center/tic/Documents/npr_history.txt,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  ,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/0c223f34-d48b-480a-b5db-262958bac981.csv`
  ```
  "Location","No","# of","Description"
  ,"Alarms","Alarms",
  "Ist District courthouse-DV","X",,
  "2nd District courthouse- Sk","X",,
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/0c806321-5269-4399-be8d-2e33802bff78.csv`
  ```
  Extraction Date:,7/8/2020,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  Updated:,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  Revised:,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  ,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  ```
- `/agent/repos/tmp-f8dd92cd0e1772e2/data/datagov/raw/0cf807d3-8a3a-4df1-b6db-2877111a40e5.csv`
  ```
  Extraction Date:,7/30/2025,, -  Data not available,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  Updated:,,,x Data suppressed due to small cell size,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  Revised:,,,* Data suppressed due to data quality concerns,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,,
  "Source: U.S. Department of Education, Office of Special Education Programs. EDPass: “IDEA Part B Child Count and Educational Environments C…
  ```
