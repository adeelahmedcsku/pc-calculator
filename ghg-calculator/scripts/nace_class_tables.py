"""Reviewed choices for nace_classes.py: which NACE Rev. 2.1 class (4 digits) a source's code or name belongs to.

Format of the text tables: one entry per line, "key | classes" or "key classes"; "-" means reviewed and too general
for a class. These choices are this project's own reading of the official titles and explanatory notes, not an
official correspondence (DECISIONS.md D-014).
"""

# ─── NAICS 2017 codes that the official tables link to more than one class ────
# Each choice lies inside what the official chain allows, unless it starts with "!" (then the chain has no fitting
# class: a partial link of the US table that points somewhere else, or a code the table leaves out).
NAICS_CHOICE = """
111219 01.13
111335 01.25
111336 !01.24 !01.25
111339 01.24 01.25
111419 01.13
111421 01.30
111422 01.19
111940 01.19
111998 -
112111 01.42
112112 01.42
112120 01.41
112130 01.41 01.42
112390 01.47
112511 03.21 03.22
112512 03.21
112519 03.21 03.22
112910 01.48
112930 01.48
112990 01.48
113210 02.10 02.30
113310 02.20
114111 03.11 03.12
114112 03.11
114119 03.11
115116 01.61 01.62
115210 01.62
211130 06.20
212291 07.21
212299 07.29
212311 08.11
212312 08.11
212313 08.11
212319 08.11
212321 08.12
212322 08.12
212324 08.12
212325 08.12
212393 08.91 08.93
212399 08.99
213113 09.90
213114 09.90
213115 09.90
221111 35.12
221112 35.11
221113 35.11
221114 35.12
221115 35.12
221116 35.12
221117 35.12
221118 35.11 35.12
221121 35.13
221122 35.14 35.15
221210 35.22 35.23
221310 36.00
236115 41.00
236116 41.00
236117 41.00
236118 41.00
236210 41.00
236220 41.00
237110 42.21
237120 42.21
237130 42.22
237210 68.12
237310 42.11 42.13
237990 42.91 42.99
238110 43.99
238120 43.99
238130 43.99
238140 43.91
238150 43.34
238160 43.41
238170 43.99
238190 43.99
238220 43.22
238290 43.24
238310 43.23 43.31
238320 43.34
238330 43.33
238340 43.33
238350 43.32
238390 43.35
238910 43.11 43.12
238990 43.99
311111 10.92
311119 10.91
311211 10.61
311213 11.06
311221 10.62
311224 10.41
311225 10.41 10.42
311411 10.31 10.32 10.39
311412 10.85
311421 10.32 10.39
311422 10.85 10.89
311423 10.39 10.89
311511 10.51
311512 10.51
311513 10.51
311514 10.51
311520 10.52
311611 10.11
311612 10.11 10.13
311613 10.11
311615 10.12
311710 10.20
311811 10.71
311812 10.71
311813 10.71
311821 10.72
311824 10.61 10.73
311830 10.71
311911 10.39
311919 10.31 10.72
311920 10.83
311930 10.89
311941 10.84
311942 10.84
311991 10.89
311999 10.89
312120 11.05
312130 11.02 11.03
312140 11.01
313210 13.20
313220 13.96
313230 13.95
313240 13.91
313310 13.30
313320 13.30
314120 13.92
314910 13.92
314994 13.94 13.96
314999 13.92 13.99
315210 14.21
315220 14.21 14.22
315240 14.21 14.22
315280 14.21 14.24 14.29
315990 14.29
316998 15.12
321113 16.11
321114 16.12
321211 16.21
321212 16.21
321213 16.21 16.23
321214 16.23
321219 16.21
321911 16.25
321912 16.11
321918 16.22 16.23
321920 16.24
321991 16.23
321992 16.23
321999 16.28
322110 17.11
322121 17.12
322122 17.12
322130 17.12
322219 17.21
322220 17.21 17.25
322230 17.23
322291 17.22
322299 17.25
323111 18.12
323113 18.12
323117 18.12
323120 18.13 18.14
324121 23.99
324122 23.99
324199 19.10 19.20
325110 20.14
325120 20.11
325130 20.12
325180 20.13
325193 20.14 20.51
325194 20.14
325199 20.14
325211 20.16
325212 20.17
325220 20.60
325312 20.15
325411 21.10
325412 21.20
325413 21.20
325414 21.20
325520 20.59
325611 20.41
325612 20.41
325613 20.41
325620 20.42
325920 20.51
325991 20.16
325992 20.59
325998 20.59
326111 22.22
326112 22.22 22.21
326113 22.21
326121 22.21
326122 22.21
326130 22.21
326140 22.21 22.22 22.26
326150 22.21 22.26
326160 22.22
326191 22.24
326199 22.26
326211 22.11
326220 22.12 22.21
326291 22.12
326299 22.12
327110 23.41 23.42
327120 23.20 23.31 23.32
327211 23.11
327212 23.13
327213 23.13
327215 23.12
327310 23.51
327320 23.63
327331 23.61
327332 23.61
327390 23.61 23.66
327410 23.52
327420 23.52 23.62
327910 23.91
327991 23.70
327992 23.99
327993 23.14 23.99
327999 23.99
331110 24.10
331210 !24.20
331221 24.31 24.32 24.33
331222 24.34
331313 24.42
331314 24.42
331315 24.42
331318 24.42
331410 24.41 24.43 24.44 24.45
331420 24.44
331491 24.41 24.43 24.45
331492 24.41 24.43 24.44 24.45
331511 24.51
331512 24.52
331513 24.52
331523 24.53 24.54
331524 24.53
331529 24.54
332119 25.40 25.92
332215 25.61 25.99
332216 25.63
332311 25.11
332312 25.11
332313 25.11
332321 25.12
332322 25.11
332323 25.11
332410 25.21
332420 25.22
332431 25.92
332439 25.91 25.92
332510 25.62
332613 25.93
332618 25.93
332710 25.53
332721 25.94
332722 25.94
332811 25.52
332812 25.51
332813 25.51
332911 28.14
332912 28.12
332913 28.14
332919 28.14
332992 25.30
332993 25.30
332996 24.20
332999 25.99
333111 28.30
333112 28.30
333120 28.92
333131 28.92
333132 28.92
333241 28.93
333242 28.99
333243 28.42 28.95
333244 28.99
333249 28.94 28.96 28.99
333316 26.70 28.23
333318 28.23 28.29 28.99
333413 28.25 28.29
333414 25.21 28.21
333415 28.25
333511 25.63
333514 25.63
333515 25.63
333517 28.41 28.42
333519 28.41 28.91
333611 28.11
333618 28.11
333912 28.13
333914 28.13
333922 28.22
333923 28.22
333924 28.22
333991 28.24
333992 28.29
333993 28.29
333994 28.21
333997 28.29
333999 28.29
334111 26.20
334112 26.20
334118 26.20
334210 26.30
334220 26.30
334290 26.30
334412 26.11
334413 26.11
334416 26.11
334417 26.11
334418 26.12
334419 26.11
334514 26.51
334519 26.51 26.52
335129 27.40
335210 27.51
335220 27.51 27.52
335311 27.11
335312 27.11
335313 27.12
335314 27.12
335991 27.90
335999 27.90
336211 29.20
336310 29.32
336320 29.31
336330 29.32
336340 29.32
336350 29.32
336360 29.32
336390 29.32
336411 30.31 30.32
336412 30.31 30.32
336413 30.31 30.32
336414 30.31 30.32
336415 30.31 30.32
336419 30.31 30.32
336510 30.20
336611 30.11 30.13 33.15
336991 30.91 30.92
336992 30.40
336999 30.99
337127 31.00
337215 31.00
337910 31.00
337920 16.28 22.26 25.99
339112 32.50
339113 32.50
339114 32.50
339115 32.50
339116 32.50
339910 32.12 32.13
339920 32.30
339930 32.40
339940 32.99
339950 25.99 !27.40 32.99
339991 22.12 28.29
339993 32.99
339994 32.91
339995 32.99
339999 32.99
423110 46.71
423120 46.72
423130 46.72
423140 46.72
423210 46.47
423220 46.47 46.44 46.41
423310 46.83
423320 46.83
423330 46.83
423390 46.83
423410 46.49
423420 46.64
423430 46.50
423440 46.64
423450 46.46
423460 46.46
423490 46.64
423510 46.82
423520 46.81 46.82
423610 46.64
423620 46.43
423690 46.50
423710 46.84
423720 46.84
423730 46.84
423740 46.64
423810 46.63
423820 46.61
423830 46.62 46.64
423840 46.64 46.86
423850 46.64
423860 46.64
423910 46.49
423920 46.49
423930 46.87
423940 46.48
423990 -
424110 46.86
424120 46.49
424130 46.86
424210 46.45 46.46
424310 46.41
424320 46.42
424330 46.42
424340 46.42
424410 46.39
424420 46.38
424430 46.33
424440 46.32 46.33
424450 46.36
424460 46.32
424470 46.32
424480 46.31
424490 46.37 46.38
424510 46.21
424520 46.23
424590 46.21 46.24
424610 46.86
424690 46.85
424810 46.34
424820 46.34
424910 46.21 46.85
424920 46.49
424930 46.22
424940 46.35
424950 46.83
424990 -
425110 -
425120 -
441110 47.81
441120 47.81
441210 47.81
441222 47.63
441228 47.83
441310 47.82
441320 47.82
442110 47.55
442210 47.53
442291 47.53
442299 47.55
443141 47.54
443142 47.40
444110 47.52
444120 47.52
444130 47.52
444190 47.52
444210 47.52
444220 47.76
445110 47.11
445120 47.11
445210 47.22
445220 47.23
445230 47.21
445291 47.24
445292 47.24
445299 47.27
445310 47.25
446110 47.73
446120 47.75
446130 47.74
446191 47.27
446199 47.74
447110 47.30
447190 47.30
448110 47.71
448120 47.71
448130 47.71
448140 47.71
448150 47.71
448190 47.71
448210 47.72
448310 47.77
448320 47.72
451110 47.63
451120 47.64
451130 47.51
451140 47.69
451211 47.61
451212 47.62
452210 47.12
452311 47.11 47.12
452319 47.12
453110 47.76
453210 47.62
453220 47.78
453310 47.79
453910 47.76
453920 47.69
453930 47.78
453991 47.26
453998 47.78
454110 -
454210 -
454310 47.78
454390 -
481112 51.21
481212 51.21
482111 49.11 49.20
482112 49.20
484110 49.41
484121 49.41
484122 49.41
484210 49.42
484220 49.41
484230 49.41
485111 49.12 49.31
485112 49.12
485113 49.31
485119 49.12 49.31
485210 49.31
485310 49.33
485320 49.33
485410 49.31
485510 49.32
485991 49.32
485999 49.32 49.39
487110 49.32 49.39
487210 50.10 50.30
487990 49.39 51.10
488119 52.23
488190 33.16 52.23
488210 33.17 52.21
488320 52.24
488390 52.22
488490 52.21
488510 52.25 52.31
488991 52.26
488999 52.26
493110 52.10
493120 52.10
493130 52.10
493190 52.10
511110 58.12
511120 58.13
511199 58.19
511210 58.21 58.29
512199 59.12
515111 60.10
515112 60.10
515120 60.20
515210 60.20
517312 61.10
517410 61.10
517911 61.20
517919 61.90
518210 63.10
519110 60.31
519120 91.11 91.12
519130 60.39 63.91
519190 63.92
522210 64.92
522220 64.91 64.92
522291 64.92
522292 64.92
522293 64.92
522294 64.92 64.99
522298 64.92
522310 66.19
522320 66.19
523110 64.99
523130 66.12
523910 64.99
523930 66.19
523991 66.19
523999 66.19
525120 !65.30
525190 -
525910 64.31
525920 64.32
525990 64.31 64.32
531110 68.20
531120 68.20
531130 68.20
531190 68.20
531210 68.31
531311 68.32
531312 68.32
531320 68.32
531390 68.32
532111 77.11
532112 77.11
532120 77.12
532284 77.21
532310 77.22 77.39
532411 77.34 77.35 77.39
532412 77.32 77.39
532420 77.33
532490 77.31 77.39
541310 71.11
541320 71.11
541330 71.12
541340 71.12
541350 71.12
541360 71.12
541370 71.12
541410 74.13
541420 74.11
541430 74.12
541490 74.14
541611 70.20
541612 70.20
541613 70.20
541614 70.20
541618 !70.20
541620 74.99
541690 74.99
541810 73.11
541820 73.30
541830 73.12
541840 73.12
541850 73.11
541860 73.11
541870 73.11
541890 73.11
541921 74.20
541922 74.20
541930 74.30
541990 74.99
561210 81.10
561410 82.10
561431 82.10
561439 82.10
561440 82.91
561491 82.99
561492 82.99
561499 82.99
561510 79.11
561591 79.90
561599 79.90
561710 81.22 81.23
561720 81.21
561740 !81.23 96.10
561790 81.22
561920 82.30
561990 82.99
562211 38.22 38.31 38.33
562212 38.32
562213 38.22 38.31
562219 38.21 38.33
562920 38.21
611110 85.20 85.31
611210 85.40
611310 85.40
611420 85.59
611430 85.59
611512 85.32 85.53
611620 85.51
611630 85.59
611691 85.59
611692 85.53
611699 85.59
621111 86.21 86.22
621112 86.22
621210 86.23
621310 86.96
621320 86.99
621330 86.93
621340 86.95
621391 86.99
621399 86.99
621410 86.99
621420 86.22 86.93
621491 86.21 86.22
621492 86.99
621493 86.22
621498 86.99
621511 86.91
621512 86.91
621610 86.94
621910 86.92
621991 86.99
621999 86.99
624110 88.99
624190 88.99
624210 88.99
624221 88.99
624229 88.99
624230 88.99
624310 88.99
624410 88.91
711110 90.20
711120 90.20
711130 90.20
711190 90.20
711212 93.11
711219 93.19
711310 90.31 90.39 93.19
711320 90.39 93.19
711410 74.99
711510 90.11 90.12 90.13 90.20
712110 91.21
712120 91.22
712130 91.41
712190 91.42
713110 93.21
713120 93.29
713910 93.11
713920 93.11
713930 93.29
713940 93.13
713950 93.11
713990 93.29
721110 55.10
721120 55.10
721191 55.10 55.20
721199 55.20
722330 56.12
722511 56.11
722513 56.11
722514 56.11
722515 56.11
811121 95.31
811198 95.31
811211 95.21
811212 95.10
811213 95.10
811219 33.13
811310 33.12
811411 95.22
811490 95.29
812111 96.21
812112 96.21 96.22
812113 96.22
812191 96.99
812199 96.23 96.99
812310 96.10
812320 96.10
812331 96.10
812332 96.10
812910 96.99
812921 74.20
812922 74.20
812930 52.21
812990 96.99
813990 94.99
921150 -
922110 84.23
922120 84.24
922130 84.23
922140 84.23
922150 84.23
922160 84.25
922190 -
923110 84.12
923120 84.12
923130 -
924120 -
926110 -
926120 -
927110 -
928110 84.22
928120 84.21
"""

# ─── BEA sector codes (US input-output tables: Open CEDA, EPA v1.1.1) that are not a plain NAICS prefix ────
# Values are NAICS prefixes ("n:"), or classes. Definitions: BEA, "2012 Use tables, NAICS codes" sheet.
BEA_CODES = """
1111A0 n:11111 11112
1111B0 n:11113 11114 11115 11116 11119
1121A0 n:11211 11213
112A00 n:1122 1124 1125 1129
2122A0 n:21221 21222 21229
2123A0 n:21232 21239
21311A 09.10 09.90
213111 09.10
230301 41.00
230302 41.00
233210 41.00
233230 41.00
233240 42.21 42.22
233262 41.00
233411 41.00
233412 41.00
2332A0 41.00
2332C0 42.11 42.12 42.13
2332D0 -
2334A0 41.00
31151A n:311511 311512
31161A n:311611 311612 311613
3118A0 n:31182 31183
3219A0 n:32192 32199
3252A0 n:325212 32522
3259A0 n:32592 32599
33131A n:331313
33131B n:331315 331318
33211A 25.40
33291A n:332911 332912 332919
33299A 25.30
33329A n:333241 333243 333244 333249
33351B n:333515 333519
33391A n:333914
33399A n:333992 333997 333999
33399B 28.12
33441A n:334412 334416 334417 334419
33451A n:334519
3363A0 n:33633 33634
33641A n:336415 336419
33712N 31.00
33721A 31.00
4200ID -
423A00 -
424A00 -
425000 -
48A000 -
4B0000 -
491000 53.10
5111A0 n:51114 51119
517A00 n:5174 5179
5191A0 n:51911 51912 51919
522A00 n:5222 5223
523A00 n:5231 5232
5241XX 65.12 65.20
52A000 64.11 64.19
531HSO 68.20
531HST 68.20
531ORE n:5311 5312 5313
532A00 n:5322 5323
54151A n:541513 541519
5416A0 n:54162 54169
5419A0 n:54191 54193 54199
550000 70.10 64.21
611A00 n:6112 6113
611B00 n:6114 6115 6116 6117
623A00 n:6231 6233
623B00 n:6232 6239
624A00 n:6242 6243
711A00 n:7113 7114
722A00 n:7223 7224
813A00 n:8132 8133
813B00 -
GSLGE 85.20 85.31 85.40
GSLGH 86.10
GSLGO 84.11
S00102 -
S00203 -
S00500 84.22
S00600 84.11
"""

# ─── EXIOBASE 3 products and industries (names in lower case, matched in this order) ────
EXIOBASE = r"""
paddy rice$ | 01.12
(cultivation of )?wheat$ | 01.11
cereal grains nec$ | 01.11
oil seeds$ | 01.11 01.26
sugar cane, sugar beet$ | 01.13 01.14
plant-based fibers$ | 01.16
^cattle( farming)?$ | 01.42
^pigs( farming)?$ | 01.46
^poultry( farming)?$ | 01.47
^raw milk$ | 01.41
^wool, silk-worm | 01.45 01.48
\buranium and thorium ores | 07.21
\biron ores$ | 07.10
\b(copper|nickel|aluminium|precious metal|lead, zinc and tin|other non-ferrous metal) ores | 07.29
^(anthracite|coking coal|other bituminous coal|sub-bituminous coal)$ | 05.10
^lignite/brown coal$ | 05.20
^peat$ | 08.92
crude petroleum | 06.10
natural gas and services|extraction of natural gas|natural gas liquids|extraction, liquefaction | 06.20
^(quarrying of )?stone$ | 08.11
sand and clay$ | 08.12
chemical and fertilizer minerals | 08.91 08.93 08.99
meat cattle|meat pigs | 10.11
meat poultry | 10.12
meat products nec | 10.13
fish products$ | 10.20
vegetable oils and fats | 10.41 10.42
dairy products | 10.51 10.52
processed rice | 10.61
^(sugar|sugar refining)$ | 10.81
tobacco products | 12.00
^(re-processing of secondary paper|secondary paper|pulp$) | 17.11
^(paper|paper and paper products)$ | -
^(manufacture of )?coke oven products|^(coke oven coke|gas coke|coal tar|coke oven gas)$ | 19.10
^(motor gasoline|aviation gasoline|gasoline type jet fuel|kerosene type jet fuel|kerosene|gas/diesel oil|heavy fuel oil|refinery gas|liquefied petroleum gases \(lpg\)|refinery feedstocks|ethane|naphtha|white spirit & sbp|lubricants|bitumen|paraffin waxes|petroleum coke|non-specified petroleum products|patent fuel|bkb/peat briquettes|petroleum refinery)$ | 19.20
nuclear fuel$ | 24.46
^(blast furnace gas|oxygen steel furnace gas)$ | 24.10
^plastics, basic$|secondary plastic | 20.16
fertiliser$ | 20.15
^charcoal$ | 20.14
^additives/blending components$ | 20.59
^(biogasoline|biodiesels|other liquid biofuels)$ | 20.51
secondary glass | 23.11 23.13
ceramic goods$ | 23.41 23.42 23.43 23.44 23.45
bricks, tiles and construction products | 23.32
cement, lime and plaster$ | 23.51 23.52
ash into clinker|^ash for treatment | 23.51
basic iron and steel|secondary steel | 24.10
preciuos metals|precious metals | 24.41
aluminium | 24.42
lead, zinc and tin|secondary lead | 24.43
copper | 24.44
other non-ferrous metal | 24.45
casting of metals|foundry work | 24.51 24.52 24.53 24.54
^wood material for treatment|secondary wood material | 16.21
^(furniture|manufacture of furniture) | -
electricity by (coal|gas|nuclear|petroleum) | 35.11
electricity by (hydro|wind|biomass|solar|tide|geothermal) | 35.12
^(production of )?electricity nec$ | 35.11 35.12
^transmission (services )?of electricity | 35.13
^distribution and trade (services )?of electricity | 35.14 35.15
^(gas works gas|biogas)$ | 35.21
^distribution services of gaseous fuels|^manufacture of gas; | 35.21 35.22 35.23
^steam and hot water supply | 35.30
distribution (services )?of water | 36.00
waste water treatment | 37.00
incineration | 38.22 38.31
landfill | 38.32
composting|biogasification|^bottles for treatment|recycling of (waste|bottles)|^secondary raw materials$ | 38.21
^secondary construction material|secondary construction material into | 38.21
^construction( work)? \(45\) | -
^retail (sale|trade services) of (automotive|motor) fuel | 47.30
railway transportation|transport via railways | 49.11 49.20
pipelines$ | 49.50
^sea and coastal water | 50.10 50.20
^inland water | 50.30 50.40
^air transport | 51.10 51.21
^(hotel and restaurant|hotels and restaurants) | -
^private households | 97.00
^extra-territorial | 99.00
"""

# ─── OpenIO-Canada commodities (Statistics Canada supply and use tables), names in lower case ────
CANADA = r"""
^wheat$|^grains \(except wheat\)|^canola|^oilseeds | 01.11
^fresh potatoes|^fresh vegetables | 01.13
^fresh fruits? and nuts|^fresh fruit and nuts | 01.24 01.25
^(floriculture and nursery|nursery and floriculture) products | 01.19 01.30
^cannabis (plants|seeds) | 01.28
^cattle and calves | 01.42
^unprocessed (fluid )?milk | 01.41
^hogs$ | 01.46
^(eggs in shell|poultry)$ | 01.47
^raw furskins|^other live animals | 01.48
^support services for crop production | 01.61
^(custom work|support) services for forestry | 02.40
^logs|^pulpwood|^fuel wood$|^rough untreated poles | 02.20
^support services for oil and gas extraction | 09.10
^support services for mining and quarrying | 09.90
^coal$ | 05.10 05.20
^conventional crude oil|^synthetic crude oil|^crude and diluted bitumen | 06.10
^natural gas$|^natural gas liquids | 06.20
^iron ores | 07.10
^radioactive ores | 07.21
^(copper|gold and silver|lead and zinc|nickel|other metal) ores | 07.29
^potash$ | 08.91
^sand, gravel | 08.12
^stone$ | 08.11
^uncut and industrial diamonds | 08.99
^flour and other grain|^breakfast cereal | 10.61
^flour mixes | 10.61 10.73
^bread, rolls | 10.71
^cookies, crackers | 10.72
^(butter|cheese|processed fluid milk) | 10.51
^ice cream | 10.52
^(chocolate|confectionery) | 10.82
^dog and cat food | 10.92
^other animal feed | 10.91
^fresh and frozen (beef|pork) | 10.11
^fresh and frozen poultry | 10.12
^processed meat | 10.13
^prepared and packaged seafood | 10.20
^margarine and cooking oils | 10.41 10.42
^prepared meals | 10.85
^snack food | 10.31 10.72
^sugar and sugar mill | 10.81
^coffee and tea | 10.83
^flavouring syrups | 10.84 10.89
^preserved fruit and vegetables | 10.31 10.32 10.39
^(fresh, frozen|frozen, fresh) and canned fruit and vegetable juices | 10.32
^beer$ | 11.05
^wine and brandy | 11.01 11.02
^distilled liquor | 11.01
^(bottled water|carbonated) | 11.07
^cigarettes|^stemmed, redried | 12.00
^(fibre, yarn and thread) | 13.10
^fabrics$ | 13.20 13.91
^carpets | 13.93
^other textile furnishings | 13.92
^(textile and fabric finishing) | 13.30
^artificial and synthetic fibres | 20.60
^footwear$ | 15.20
^leather and dressed furs | 15.11
^suitcases | 15.12
^(hardwood|softwood) lumber|^wood chips|^other sawmill | 16.11
^(veneer and plywood|reconstituted wood) | 16.21
^wood trusses|^prefabricated wood | 16.23
^wood windows and doors | 16.25
^wood containers | 16.24
^wood products, n | 16.28
^wood (kitchen )?cabinets | 31.00
^wood pulp | 17.11
^(newsprint|paper \(except newsprint\)|paperboard)$ | 17.12
^paperboard containers | 17.21
^(sanitary paper|disposable diapers) | 17.22
^paper office supplies | 17.23
^other converted paper | 17.25
^printed products$ | 18.11 18.12
^(printing )?support services( for printing)?$|^printing support services | 18.13 18.14
^coke and other coke | 19.10
^(gasoline|motor gasoline|jet fuel|light fuel|heavy fuel|diesel and biodiesel|lubricants|aviation fuel) | 19.20
^asphalt | 23.99
^industrial gases | 20.11
^dyes and pigments | 20.12
^other basic inorganic chemicals$ | 20.13
^(petrochemicals|basic organic chemicals) | 20.14
^ammonia and chemical fertilizers | 20.15
^plastic resins | 20.16
^rubber and rubber compounds | 20.17
^pesticides | 20.20
^paints, coatings and adhesive | 20.30 20.59
^soaps and cleaning | 20.41
^perfumes and toiletries | 20.42
^chemical products, n | 20.59
^pharmaceutical | 21.10 21.20
^tires | 22.11
^rubber products, n | 22.12
^rubber and plastic hoses | 22.12 22.21
^plastic (films?|profile) | 22.21
^plastic (bags|bottles) | 22.22
^plastic and foam building | 22.23 22.24
^cement$ | 23.51
^ready-mixed concrete | 23.63
^concrete products | 23.61 23.66
^lime and gypsum | 23.52 23.62
^iron, steel and ferro|^iron and steel basic | 24.10
^iron (and|or) steel pipes | 24.20
^cold-rolled | 24.32
^wire and other rolled | 24.31 24.34
^unwrought (gold|precious) | 24.41
^(unwrought aluminum|bauxite and aluminum oxide|basic and semi-finished products of aluminum) | 24.42
^unwrought copper | 24.44
^unwrought nickel | 24.45
^ferrous metal castings | 24.51 24.52
^non-ferrous metal castings | 24.53 24.54
^(prefabricated metal|fabricated steel plate|other architectural metal) | 25.11
^metal windows and doors | 25.12
^boilers | 25.21 25.22
^(guns|forged and stamped) | -
^coating, engraving | 25.51 25.52
^light.gauge metal containers | 25.92
^springs and wire products | 25.93
^threaded metal fasteners | 25.94
^hardware$ | 25.62
^hand tools | 25.61 25.63
^printed and integrated circuits | 26.11 26.12
^other electronic components | 26.11
^computers | 26.20
^(telephone apparatus|other communications equipment) | 26.30
^(audio and video equipment|televisions) | 26.40
^(navigational|measuring, control) | 26.51
^(electric motors|power, distribution) | 27.11
^switchgear | 27.12
^batteries | 27.20
^communication and electric wire | 27.32
^wiring devices | 27.33
^(electric lamps|lighting fixtures|electric light bulbs) | 27.40
^(small electric|major) appliances | 27.51
^other electrical equipment | 27.90
^turbines | 28.11
^pumps and compressors | 28.13
^metal valves | 28.14
^ball and roller bearings | 28.15
^materials? handling (machinery|equipment) | 28.22
^(industrial and commercial fans|heating and cooling equipment) | 28.25
^agricultural, lawn | 28.30
^(logging, construction|logging, mining) | 28.92
^(passenger cars|light-duty trucks|medium and heavy-duty|buses|motor homes)$|^light-duty|^medium and heavy | 29.10
^(motor vehicle bodies|freight and utility trailers|motor homes) | 29.20
^motor vehicle electrical | 29.31
^(motor vehicle (gasoline engines|brakes|steering|transmission|metal stamping|interior|plastic)|other (miscellaneous )?motor vehicle parts) | 29.32
^ships$ | 30.11 30.13
^(boats and personal|personal watercraft) | 30.12
^(locomotives|parts of railway) | 30.20
^aircraft$|^aircraft (engines|parts) | 30.31 30.32
^(household furniture|office furniture|institutional|mattresses|partitions|office and store fixtures|wood furniture) | 31.00
^jewell?ery | 32.12 32.13
^sporting and athletic goods | 32.30
^toys and games | 32.40
^medical (devices|equipment) | 32.50
^aircraft maintenance | 33.16
^electricity$ | 35.11 35.12 35.13 35.14 35.15
^natural gas distribution | 35.22
^steam and heated | 35.30
^water delivered | 36.00
^sewage and dirty water | 37.00
^waste and scrap | 38.21
^(residential|industrial|office|other commercial|other institutional|health care|schools|residential construction).*buildings|^residential construction|^shopping cent | 41.00
^highways | 42.11 42.13
^(sewage|waterworks|pipelines and other oil) .*(works|construction) | 42.21
^(electric power engineering|communication engineering|communications networks) | 42.22
^marine engineering | 42.91
^wholesale margins - (petroleum) | 46.81
^wholesale margins - building materials | 46.83 46.84
^wholesale margins - motor vehicles | 46.71 46.72
^retail margins - automotive fuels | 47.30
^retail margins - food and beverages | 47.11 47.21 47.22 47.23 47.24 47.25 47.27
^retail margins - building materials | 47.52 47.76
^retail margins - health and personal | 47.73 47.74 47.75
^retail margins - electronics and appliances | 47.40 47.54
^retail margins - motor | 47.81 47.82
^rail passenger | 49.11
^rail freight | 49.20
^urban transit | 49.12 49.31
^(interurban and rural bus|school bus) | 49.31
^taxi and limousine | 49.33
^(road|truck) transportation services for | 49.41
^moving services | 49.42
^transportation of (crude oil|natural gas) | 49.50
^water passenger | 50.10 50.30
^water freight | 50.20 50.40
^air passenger | 51.10
^air freight | 51.21
^(grain storage|warehousing and storage) | 52.10
^(parking services|road transportation support) | 52.21
^water transportation support | 33.15 52.22
^air transportation support | 52.23
^freight transportation arrangement | 52.25 52.31
^postal services | 53.10
^courier | 53.20
^room or unit accommodation | 55.10 55.20
^recreational vehicle park | 55.30
^rooming and boarding | 55.90
^alcoholic beverages for immediate | 56.30
^books$ | 58.11
^(newspapers|advertising space in printed newspapers)$ | 58.12
^(periodicals|advertising space in printed periodicals) | 58.13
^general purpose software|^software and software licensing | 58.29
^movie, television program | 59.11 59.12
^admissions to motion picture | 59.14
^(recorded music|audio recording) | 59.20
^advertising air time on radio | 60.10
^advertising air time on television | 60.20
^(fixed internet|fixed telecom|mobile telecom) | 61.10
^(custom|own-account) software | 62.10
^computer systems design | 62.10 62.20 62.90
^data processing, hosting | 63.10
^central banking | 64.11
^(banking and other depository|credit union|local credit union|deposit intermediation) | 64.19
^holding company services( \(imputed\))?$ | 64.21
^(non-depository credit|residential mortgage intermediation) | 64.92
^mutual funds | 64.31
^life insurance | 65.11
^(automotive|vehicle|property|liability|accident and sickness|health and accident).* insurance services | 65.12
^trusteed pension | 65.30
^(security|securities).*(brokerage|dealing) | 66.12
^(portfolio management|investment counselling) | 66.19 66.30
^(brokerage and other insurance|insurance brokerage) | 66.22 66.29
^(rental of (non-)?residential|imputed rental) | 68.20
^real estate brokerage | 68.31 68.32
^legal services | 69.10
^accounting | 69.20
^head office | 70.10
^architectural, engineering | 71.11 71.12 71.20
^(research and|own-account research) | 72.10 72.20
^(advertising, public relations|internet advertising) | 73.11 73.12 73.30
^photographic services | 74.20
^specialized design | 74.11 74.12 74.13 74.14
^career management | 74.99
^veterinary | 75.00
^(motor vehicle rental|rental and operating leasing services of motor) | 77.11 77.12
^(computer equipment rental|office machinery and equipment \(except computer equipment\) rental) | 77.33
^employment services | 78.10 78.20
^travel arrangement | 79.11 79.12 79.90
^(investigation and security|security and investigation) | 80.01 80.09
^services (for|to) buildings and dwellings | 81.21 81.22 81.23 81.30
^office administrative | 82.10
^defence services | 84.22
^elementary and secondary school|^tuition and similar fees for elementary | 85.20 85.31
^(community college|university services)|^tuition and similar fees for (colleges|universities) | 85.40
^hospital services | 86.10
^physician services | 86.21 86.22
^dental services | 86.23
^medical laboratory | 86.91
^ambulance services | 86.92
^nursing and residential|^residential (and nursing )?care | 87.10 87.20 87.30 87.99
^(child day-care|babysitting) | 88.91
^admissions to live performing | 90.20
^heritage institution | 91.21 91.22 91.41 91.42
^gambling | 92.00
^admissions to live sporting | 93.12 93.19
^labour organization | 94.20
^religious services | 94.91
^political organization | 94.92
^motor vehicle (maintenance and repair|repair and maintenance) | 95.31
^laundry | 96.10
^hair care | 96.21 96.22
^funeral | 96.30
^private household services | 97.00
"""

# ─── FAOSTAT items: farm-gate and per-head factors belong to the farming class of the animal or crop ────
FAOSTAT = r"""
cereals excluding rice | 01.11
rice | 01.12
meat of cattle|cattle, non-dairy | 01.42
raw milk of (cattle|buffalo)|cattle, dairy | 01.41
^cattle, livestock | 01.41 01.42
buffalo | 01.42
camel|llama | 01.44
sheep|goat | 01.45
pig|swine | 01.46
chicken|hen eggs|poultry|duck|turkey | 01.47
horses|mules|asses | 01.43
maize|: wheat | 01.11
sugar cane | 01.14
all animals | -
"""

# ─── CBAM goods: Combined Nomenclature heading (4 digits, or a longer prefix first) ────
CBAM_CN = """
2507 08.12
2523 23.51
2601 07.10
2716 35.11 35.12
2804 20.11
2808 20.15
2814 20.15
2834 20.15
3102 20.15
3105 20.15
7201 24.10
7202 24.10
7203 24.10
7204 38.21
7205 24.10
7206 24.10
7207 24.10
7208 24.10
7209 24.10
7210 24.10
7211 24.10 24.32
7212 24.10 24.32
7213 24.10
7214 24.10
7215 24.31
7216 24.10 24.33
7217 24.34
7218 24.10
7219 24.10
7220 24.10 24.32
7221 24.10
7222 24.10 24.31
7223 24.34
7224 24.10
7225 24.10
7226 24.10 24.32
7227 24.10
7228 24.10 24.31
7229 24.34
7301 24.10
7302 24.10
7303 24.51
7304 24.20
7305 24.20
7306 24.20
7307 24.20 24.51 24.52
7308 25.11 25.12
7309 25.22
7310 25.91 25.92
7311 25.22
7318 25.94
7326 25.99
7601 24.42
7603 24.42
7604 24.42
7605 24.42
7606 24.42
7607 24.42
7608 24.42
7609 24.42
7610 25.11 25.12
7611 25.22
7612 25.92
7613 25.22
7614 25.93
7616 25.99
"""

# ─── Sources with a dependable category tree: "source prefix ~ category" -> classes ────
# The category decides, so a factor whose division disagrees moves to the class's division.
CATEGORIES = r"""
climate_trace.*~cement plants | 23.51
climate_trace.*~lime plants | 23.52
climate_trace.*~glass plants | 23.11 23.13 23.14
climate_trace.*~iron and steel plants | 24.10
climate_trace.*~alumina refineries and aluminium | 24.42
climate_trace.*~pulp and paper mills | 17.11 17.12
climate_trace.*~steam crackers | 20.14
climate_trace.*~chemical plants | 20.15
climate_trace.*~coal mines | 05.10 05.20
climate_trace.*~oil refineries | 19.20
climate_trace.*~iron ore mines | 07.10
climate_trace.*~(copper|bauxite) mines | 07.29
climate_trace.*~power plant emission intensity \(biomass\) | 35.12
climate_trace.*~power plant emission intensity \((coal|gas|oil|other fossil|, )+\) | 35.11
climate_trace.*~power plant emission intensity | 35.11 35.12
es_miteco.*~comercializadora | 35.15
us_epa_smartway.*~carriers > truck | 49.41
us_epa_smartway.*~carriers > rail | 49.20
us_epa_smartway.*~carriers > barge | 50.40
us_epa_smartway.*~carriers > air | 51.21
us_epa_smartway.*~carriers > (logistics|multi) | 52.25 52.31
oekobaudat.*~end of life|> use >|^others | -
oekobaudat.*~electrical > lighting | 27.40
oekobaudat.*~electrical > batteries | 27.20
oekobaudat.*~electrical > switches and sockets | 27.33
oekobaudat.*~conveyance > (elevator|escalator) | 28.22
oekobaudat.*~ventilation > ventilator | 28.25
oekobaudat.*~doors > (aluminium|steel) | 25.12
oekobaudat.*~doors > wood | 16.25
oekobaudat.*~doors > plastic | 22.23
oekobaudat.*~windows > metal windows | 25.12
oekobaudat.*~windows > plastic windows | 22.23
oekobaudat.*~windows > timber | 16.25
oekobaudat.*~window fittings > | 25.62
oekobaudat.*~infill > transparent infill | 23.12
oekobaudat.*~mineral wool > glass wool | 23.14
oekobaudat.*~mineral wool > rock wool | 23.99
oekobaudat.*~mineral wool > mineral wool | 23.14 23.99
oekobaudat.*~foam glass > | 23.15
oekobaudat.*~expanded perlit > granulate | 23.99
oekobaudat.*~insulation materials > (expanded|extruded) polystyrene | 22.21
oekobaudat.*~insulation materials > (polyethylene|polyurethane rigid foam|rigid phenolic foam) | 22.21
oekobaudat.*~insulation materials > rubber | 22.12
oekobaudat.*~insulation materials > wood fibre > wood fibre insulation boards | 16.21
oekobaudat.*~insulation materials > expanded cork | 16.28
oekobaudat.*~wood wool panels|wood cement boards | 23.65
oekobaudat.*~metals > aluminium > | 24.42
oekobaudat.*~metals > copper > | 24.44
oekobaudat.*~metals > (lead|zinc) > | 24.43
oekobaudat.*~stainless steel > stainless steel tap water tubes | 24.20
oekobaudat.*~(stainless steel > fastener|steel and iron > fixing material) | 25.94
oekobaudat.*~steel and iron > steel reinforcement mesh | 25.93
oekobaudat.*~steel and iron > (steel reinforcing bar|steel sheets) | 24.10
oekobaudat.*~surface treatment and coating of metals | 25.51
oekobaudat.*~mineral building products > asphalt | 23.99
oekobaudat.*~binder > lime | 23.52
oekobaudat.*~elements > (aerated conc|concrete roo|precast conc|sand lime|sand-lime|light concre) | 23.61
oekobaudat.*~elements > (ceramic roof|fired brick|stoneware) | 23.32
oekobaudat.*~elements > (tiles and cl) | 23.31
oekobaudat.*~elements > fibre cement | 23.65
oekobaudat.*~elements > gypsum plast | 23.62
oekobaudat.*~elements > (natural cut|slate) | 23.70
oekobaudat.*~concrete aggregates > (natural stone|sand and gravel) | 08.12
oekobaudat.*~concrete aggregates > expanded clay | 23.99
oekobaudat.*~mortar and concrete > (mortar|renders|screed dry) | 23.64
oekobaudat.*~mortar and concrete > ready mixed concrete | 23.63
oekobaudat.*~mortar and concrete > concrete additive | 20.59
oekobaudat.*~coverings > (bituminous paint) | -
oekobaudat.*~coverings > (facade paint|varnishes and stains|primer)|interior covering > interior paint | 20.30
oekobaudat.*~interior covering > dispersion glue | 20.59
oekobaudat.*~floorings > (linoleum|pvc) flooring | 22.24
oekobaudat.*~floorings > textile flooring | 13.93
oekobaudat.*~foils and fleeces > (sealing foils|secondary water|vapour barriers) | 22.21
oekobaudat.*~roofing membranes > bituminous | 23.99
oekobaudat.*~roofing membranes > elastomer | 22.12
oekobaudat.*~roofing membranes > (pvc|tpo|eva|pib|ecb) | 22.21
oekobaudat.*~plastics > tubes > | 22.21
oekobaudat.*~sealing materials > (acrylate|polysulphide|polyurethane|silicone) | 20.30
oekobaudat.*~derived timber products > (3- and|oriented|particle|plywood|veneer layer|wood fibre boards) | 16.21
oekobaudat.*~solid wood > (glue-laminated timber$|duo and trio) | 16.23
oekobaudat.*~solid wood > (structural timber|solid structural) | 16.11
oekobaudat.*~wooden floor > parquet | 16.22
"""

# ─── Food databases: "category | name", first match wins; only used inside the factor's own division ────
# Crops and animals as they leave the farm. PROCESSED names never count as crops.
PROCESSED = (r"cann?ed|tinned|frozen|dried|cooked|boiled|roasted|fried|baked|grilled|puree|paste|pickled|sauce|soup|juice|jam\b|"
             r"syrup|flour|starch|salad|pasta|gratin|mashed|flakes|prepared|processed|salted|smoked|cheese|\boil\b|powder|"
             r"parboiled|bulgur|semolina|sprouted|duchesse|gnocchi|ready|brine|drink|chocolate|crushing|meal\b|\bcan\b|"
             r"rice milk|\bmeat\b|\bfoot\b|ground|drip|cakes?\b|croissant|basil|\bsole\b|prickly|tapioca|for beverage")
CROPS = r"""
grass|hay\b|silage|straw\b|alfalfa|rose \(cut | 01.19
\bgrapes?\b | 01.21
sugar ?beet | 01.13
sugar ?cane | 01.14
\brice\b | 01.12
cow milk|cow's milk|buffalo milk|^milk, organic, system | 01.41
(goat|sheep|ewe).?s? milk | 01.45
\b(beef cattle|cull cow|calf|calves|heifer|suckler)\b.*(farm|system) | 01.41 01.42
\b(pig|sow|piglet|fattened pig)\b.*(farm|system) | 01.46
\b(lamb|ewe|sheep|goat|kid)\b.*(farm|system) | 01.45
\b(hen|broiler|chicken|turkey|duck|goose)\b.*(farm gate|system) | 01.47
\beggs?\b | 01.47
\brabbit\b.*farm | 01.48
\b(wheat|barley|oats?|maize|corn grain|rye|triticale|sorghum|rapeseed|colza|sunflower|soybeans?|soya|linseed|chickpeas?|lentils?|faba beans?|broad beans?|\bpeas?|dry beans?|black eyed|cowpeas?|groundnuts?|peanuts?|legume)\b | 01.11
\b(potato(?:es)?|tomato(?:es)?|onions?|carrots?|cauliflowers?|broccoli|cabbages?|lettuces?|spinach|cucumbers?|courgettes?|zucchini|aubergines?|leeks?|garlic|asparagus|celery|celeriac|beetroots?|melons?|watermelons?|pumpkins?|squash|eggplants?|chicory|brussels? sprouts?|cassava|mushrooms?|artichokes?|radish|turnips?|swedes|fennel|kale|endive|green beans?|french beans?|shallots?|peppers? \(conv|sweet peppers?|okra|yam)\b | 01.13
\b(oranges?|lemons?|citrus|mandarins?|clementines?|grapefruits?|satsumas?|limes?)\b | 01.23
\b(bananas?|pineapples?|mango(?:es)?|avocados?|papayas?|dates|figs?|guavas?)\b | 01.22
\b(apples?|pears?|stone fruit|cherr(?:y|ies)|peach(?:es)?|plums?|apricots?|nectarines?|quinces?)\b | 01.24
\b(strawberr(?:y|ies)|raspberr(?:y|ies)|blackberr(?:y|ies)|blueberr(?:y|ies)|gooseberr(?:y|ies)|cranberr(?:y|ies)|redcurrants?|kiwi\w*|almonds?|walnuts?|hazelnuts?|chestnuts?)\b | 01.25
\bolives?\b|palm fruit | 01.26
\b(coffee|tea|cocoa)\b | 01.27
"""
# Made food and drink.
MADE = r"""
at (farm|orchard|vineyard|plant)\b|at farm|field grown|intercrop|systems?\)|aggregated\)|seed \(|grain \(|, (fruit|root|tuber|leaf)$|\bcull\b|dilution|sugar beet roots | -
gebak en koek|appeltaart | 10.71 10.72
aliments infantiles|\bbaby (food|milk)|for baby|toddler|infant|zuigeling | 10.86
dogfood|cat food | 10.92
vegetarian|vegetable hot-dog|vegan|plant-based|soy-based|soy patty|meat-free|quorn|seitan|substituts de|meat substitutes - | 10.89
\btofu|tahoe|soya curd | 10.39
\| ?(coconut|soy|soya|almond|oat|rice|pea|hazelnut) |yogurt substitutes|soy dessert|substitutes \(peris | -
soupes|\bsoups?\b|bouillon|\bbroth, | 10.89
> sandwichs|\bsandwich made | 10.89
plats compos|pizzas, tartes|plats v[ée]g|salades compos|feuillet[ée]es et autres|\bpizza\b|ready meals?\b|lasagn|spring rolls | 10.85
gazpacho|stew\b | 10.85
\bpindakaas|peanut butter | 10.39
glaces et sorbets|\bice cream|sorbet|ice lolly | 10.52
fast food|smoothie|compote | -
(beef|pork|poultry|vegetarian|chicken) pasta | 10.85
squash, | -
> huiles de poissons | 10.41
poissons|mollusques|> fish\b|fish -|shellfish|seafood|> vis\b | 10.20
beer sausage | 10.13
\| ?(beer|bier)\b|> beer | 11.05
\| ?[^|]*\bcider\b(?! apple) | 11.03
\| ?(whisky|vodka|gin|rum|liqueur|brandy|spirit made|pastis|clear fruit brandy|cognac) | 11.01
\| ?(wine|red wine|white wine|rose wine|wijn|sparkling wine|port wine|champagne)\b(?!.*sauce)|> wine - | 11.02
(boissons sans alcool|non-alcoholic|niet-alcohol|beverages|drinks flavoured).*\b(cola|soda|lemonade|soft drink|frisdrank|energy drink|iced? tea|tonic)\b|\bbottled water|water, bottled|mineral ?water | 11.07
margarine | 10.42
> huiles|oils edible|oils/fats edible|\| ?[^|]*\boil\b *(,|$|\(|refined|crude) | 10.41
fromages|cheese \(perish|\| ?cheese\b|> cheese|> kaas|butter \(peris|> beurres|yogurt \(peris|cream \(peris|milk \(peris|> laits|cr[èe]mes et sp|produits laitiers frais|milk and milk products|melk en melkproducten|\| ?(yoghurt|yogurt|camembert|skyr) | 10.51
charcuteries|cold meat cuts|vleeswaren|autres produits [àa] base de viande|\b(sausages?|salami|bacon|\bham\b|ham,|mortadella|p[âa]t[ée]|rillettes)\b | 10.13
(poultry|viandes|meat|vlees|chicken -|turkey -|duck -)[^|]*\| ?[^|]*\b(chicken|turkey|duck|goose|poultry|hen|guinea fowl|quail|capon|kip|kalkoen)\b | 10.12
viandes (crues|cuites)|(beef|pork|lamb|mutton) -|(meat/poultry|meat and poultry|animal husbandry)[^|]*\| ?[^|]*\b(beef|pork|lamb|veal|calf|mutton|horse|ox)\b | 10.11
\| ?[^|]*\b(biscuits?|cookies?|crackers?|crispbakes?|crispbread|rusks?|wafers?|breadcrumbs)\b|gebak en koek | 10.72
g[âa]teaux et p|pains et viennoiseries|> bread|bread \(perish|> brood\b|bread/bakery[^|]*\| ?[^|]*\b(bread|rolls?|bun|bagels?|croissants?|cakes?|pastr(?:y|ies)|baguette)\b | 10.71
\| ?[^|]*\b(pasta|spaghetti|macaroni|noodles?|couscous)\b | 10.73
\| ?[^|]*\bstarch\b | 10.62
\| ?[^|]*(\bflour\b|breakfast cereals?|muesli|granola|oat ?meal|oat flakes|oats\b.*(bag|flakes)|semolina)|\| ?rice\b(?!.*(farm|/us)) | 10.61
\| ?cakes | 10.71
chocolate cereals | 10.61
chocolats|chocolate|confiseries|candy \(|\bcand(?:y|ies)\b|liquorice|marzipan | 10.82
confitures|\bjam\b|marmalade | 10.39
\| ?[^|]*\bsugar, |\| ?(sugar|cane sugar|beet sugar|kristalsuiker|sugar \(field)\b | 10.81
> sauces|savoury sauces|sauces -|hartige sauzen|dressings/dips|> condiments|> sels|> [ée]pices|ketchup|mayonnaise|mustard|vinegar|\| ?salt, | 10.84
potato[^|]*(chips|fries|crisps|flakes|puree|mashed|frozen|pre-fried|snack)|french fries|\bchips,|aardappel.*friet | 10.31
(lentil|bean|pea|chickpea|pulse)s?\b[^|]*\bdried\b(?!.*(canned|frozen))|dried[^|]*(beans|peas|lentils) | -
(l[ée]gumes|vegetable|fruit|tomato|beans|peas|carrots|onions|cabbage|spinach|broccoli|cauliflower|mushroom|olives|peppers|sweetcorn|sprouts|lentils|berries|apples|nuts|coque)[^|]*\| ?[^|]*\b(canned|tinned|frozen|dried|pickled|puree|paste|concentrated|in brine|in syrup|roasted|salted|processed)\b | 10.39
"""

# ─── Chemicals named one by one (Cullen et al. petrochemicals), matched from the start of the name ────
CHEMICALS = r"""
(hydrogen|oxygen|nitrogen|argon|carbon dioxide|carbon monoxide|syngas)( \([^)]*\))?\.?(,|$) | 20.11
(ammonia|urea|ammonium nitrate|ammonium sul\w+|nitric acid|ammonium nitrate fertilizer|diammonium phosphate)( \([^)]*\))?\.?(,|$) | 20.15
(chlorine|sodium hydroxide|soda ash|titanium dioxide|sul\w+ic acid|hydrogen (peroxide|cyanide|chloride)|calcium carbide|carbon black|phosphoric acid|hydrochloric acid|hydrogen fluoride|bromine|fluorine)( \([^)]*\))?\.?(,|$) | 20.13
(\w+-)*(polyethylene|polypropylene|polystyrene|polyvinyl|pvc|polycarbonate|polyamide resin|nylon \d+ resin|abs|pet|polyester resin|epoxy|hdpe|ldpe|lldpe|ps beads|polyol|polyurethane)\b(?!.*fib(re|er)) | 20.16
.*(fibres?|fibers?), | 20.60
(sbr|polybutadiene|nitrile rubber|butyl rubber|epdm|styrene.butadiene rubber|neoprene) | 20.17
.*route: .*(pesticide|insecticide|herbicide|fungicide) | 20.20
(ethylene|propylene|benzene|toluene|(mixed |p-|o-|m-|para-|ortho-)?xylenes?|butadiene|styrene|methanol|acetone|phenol|acrylonitrile|cumene|ethylbenzene|cyclohexane|caprolactam|adipic acid|terephthalic acid|dimethyl terephthalate|acetic acid|vinyl acetate|vinyl chloride|ethylene (oxide|glycol|dichloride)|propylene (oxide|glycol)|formaldehyde|bisphenol|aniline|acrylic acid|maleic anhydride|phthalic anhydride|acetylene|acetaldehyde|isopropanol|butanol|n-butanol)( \([^)]*\))?\.?(,|$) | 20.14
"""

# ─── Words that place a factor inside its own division: division -> rules ("category | activity", first match wins) ────
# Only used when the factor already sits in that division, so the words need not exclude other industries.
WORDS_SKIP = r"us_fueleconomy|uk_vca|ca_nrcan|es_miteco|oekobaudat|climate_trace|jp_moe"  # vehicles and plants named freely
WORDS_BUILDING = r"boverket|co2data|dk_br18"  # building products: only the material divisions below are dependable
BUILDING_DIVISIONS = {"16", "23", "24"}
DIVISION_WORDS = {
    "05": r"""
power|coal tar | -
lignite|brown coal|braunkohle|bruinkool | 05.20
anthracit|bituminous|hard coal|steinkohle|coking coal|black coal|steenkool|houille | 05.10
\bcoal\b|charbon|kohle|kolen | 05.10 05.20
""",
    "06": "crude oil|crude petroleum|rohöl|pétrole brut | 06.10\nnatural gas|erdgas | 06.20",
    "08": r"""
asphalt|brick | -
torf\b|\bpeat\b | 08.92
\bsalz\b | 08.93
""",
    "16": r"""
kessel|boiler | -
wood pellets|wooden pellets|holz-?pellets|houtpellets|^[^|]*\| ?pellets|\(wood pellets|wood briquette | 16.26
plywood|particle ?board|chipboard|\bosb\b|fibre ?board|\bmdf\b|\bhdf\b|spanplatte|sperrholz|\blvl\b|hartfaser | 16.21
glue-?laminated|glulam|cross-?laminated|\bclt\b|brettsperrholz|brettschichtholz | 16.23
sawn timber|schnittholz | 16.11
wooden exchange \(pooled\) pallet | 16.24
""",
    "17": r"""
printed|closed.loop|open.loop|waste|liquor | -
corrugated|cardboard box|wellpappe|carton ondul | 17.21
tissue|toilet paper|diaper|nappies | 17.22
\bpaper\b|\bpaperboard\b|kraftpapier | 17.12
""",
    "19": r"""
renewable|biodiesel|\bhvo\b|bio-|biom|\bbio\b|coking coal | -
coke oven|coal coke|coke de houille|kokereigas|steinkohlenkoks|metallurgical coke|coal tar|cokesoven|gas coke | 19.10
asphalt|membrane|mastic|roof|insulation | -
petrol|gasoline|benzin|bensin|essence|diesel|gazole|gasoil|gas oil|heiz[öo]l|fuel oil|fioul|kerosen|k[ée]ros|\bjet\b|naphtha|\blpg\b|\bgpl\b|propan|butan|lubric|residual|white spirit|burning oil|\bavgas\b|stookolie|eldningsolja | 19.20
""",
    "20": r"""
\bwood\b|spreading | -
\| ?[^|]*(sul(ph|f)ur hexafluoride|\bsf6\b|sf₆|nitrogen trifluoride) | 20.11
\b(?:r-?\d{2,3}[a-z]?|hfc|cfc|hcfc|pfc|hfo|halon|hfe)\b[- ]?\d*|refrigerant|k[äa]ltemittel | 20.14
ethanol\b|biodiesel|\bfame\b|\bhvo\b|biofuel|biogasoline|biopetrol|bioheiz[öo]l|bio-?methanol|bio-?propane|renewable (diesel|naphtha) | 20.51
nitric acid prod|ammonia prod|urea prod | 20.15
carbide prod|titanium dioxide prod|soda ash prod | 20.13
adipic acid prod|caprolactam|glyox|methanol prod|ethylene (oxide|dichloride|prod)|acrylonitrile | 20.14
(insecticide|herbicide|fungicide) \( | 20.20
""",
    "22": r"""
\| ?(tyres?|tires?)\b | 22.11
pet preforms|\bbottle\b | 22.22
""",
    "23": r"""
wood wool | -
glass wool|glaswolle | 23.14
stone wool|rock ?wool|steinwolle | 23.99
plasterboard|gypsum board|gipsplatte|gipskarton | 23.62
mineral ?wool|mineralwolle | 23.14 23.99
insulating glass|isolierglas | 23.12
flachglas|flat glass|float glass | 23.11
ready-?mix|transportbeton | 23.63
calcium silicate|aerated concrete|porenbeton|precast concrete|concrete pipe|kalksandstein|sand lime brick|betonpflaster|hollow-?core | 23.61
fibre cement|faserzement | 23.65
masonry mortar|mauerm[öo]rtel | 23.64
\| ?bricks?\b|mauerziegel|dachziegel|clay roof tile | 23.32
ceramic tile|steinzeugfliesen | 23.31
sanit[äa]rkeramik | 23.42
natural stone|natursteinplatte | 23.70
clinker production|cement production|portland cement|\| ?cement\b | 23.51
lime production|quicklime | 23.52
container glass prod|glass bottle | 23.13
""",
    "24": r"""
incl\.|fence|turnout|cable|sign | -
ferro-?alloy|ferro(?:silicon|manganese|chrom)|pig iron|crude steel|roheisen|steel production|coke production|sinter|rebar|betonstahl | 24.10
manhole|cast iron|gusseisen | 24.51
stainless steel tube|steel pipe|stahlrohr | 24.20
alumini?um | 24.42
copper|kupfer|messing | 24.44
\bzinc\b|\bzink\b|\blead prod|\blead sheet|\bblei\b | 24.43
\bgold\b|palladium|\bplatin\b | 24.41
nickel|\btitan\b|magnesium prod | 24.45
""",
    "26": r"""
solar panel|e - series solar | 26.11
laptop|notebook|desktop|monitor|tablet|workstation|thin client|docking|thinkpad|elitebook|latitude|thinkvision|optiplex|macbook | 26.20
smartphone|iphone|\bpixel \d | 26.30
\| ?television\b | 26.40
""",
    "27": r"""
\bbatter(?:y|ies)\b | 27.20
\| ?[^|]*(fridge|refrigerator|washing machine|dishwasher|\boven\b|freezer|vacuum cleaner) | 27.51
electric motor \( | 27.11
""",
    "28": "\\bescalator\\b | 28.22\numw[äa]lzpumpe | 28.13\n\\btractor, | 28.30",
    "38": r"""
landfill|d[ée]charge|enfouissement | 38.32
incineration without | 38.31
with energy recovery|valorisation [ée]nerg | 38.22
combust|incin[ée]rat | 38.22 38.31
closed.loop|open.loop|recycled$|recycling|composting|compost source|anaerobic|m[ée]thanis | 38.21
""",
    "49": r"""
natural gas-(non-)?metro|upstream | -
subway, tram, trolley | 49.12 49.31
fret ferroviaire|marchandises > ferroviaire|rail freight|freight train|train \(freight|goods train|g[üu]terzug | 49.20
\bhgvs?\b|\blorr(?:y|ies)\b|\blkw\b|sattelzug|marchandises > routier|freighting goods > vans|vrachtauto | 49.41
\btaxis?\b | 49.33
turnout|railway|concrete|\brail, | -
\bcoach\b|reisebus|fernbus|autocar|touringcar | 49.31 49.32
\bbus\b|\bbuses\b|autobus|linienbus|stadsbus|streekbus | 49.31
\btram\b|light rail|\bmetro\b|underground|u-bahn|tramway|transit rail | 49.12
national rail|international rail|intercity|\btrains?\b|\btgv\b|fernverkehr|\btrein\b|eurostar | 49.11
""",
    "50": r"""
power barge|jet | -
inland|barge|binnenschiff|fluvial|binnenvaart|pushed convoy|pushboat | 50.40
ropax|ro-?ro|ferry|cruise|foot passenger|car passenger|all passenger | 50.10
cargo|tanker|container ship|bulk carrier|vraquier|porte-conteneur|maritime > | 50.20
""",
    "51": r"""
gasoline|kerosene|carburant | -
freight flight|air freight|avion cargo|cargo|marchandises > a[ée]rien|luftfracht | 51.21
flight|economy class|business class|first class|average passenger|avion passagers|personnes > a[ée]rien|individual aircraft | 51.10
""",
    "55": r"^(?!.*restaurant).*\bh[ôo]tel | 55.10",
    "56": r"restaurants? *$ | 56.11",
    "63": r"^[^|]*cloud|data cent | 63.10",
    "68": r"dwelling | 68.20",
}

# ─── Division 35: electricity factors by the fuel the source names ────
FOSSIL = (r"coal|lignite|natural gas|\bgas\b|\boil\b|diesel|petroleum|nuclear|fossil|peat|coke|kerosene|ethane|kohle|erdgas|"
          r"charbon|gaz naturel|nucl[ée]aire|\bfioul|kernenergie|kömür|doğalgaz|methane")
RENEWABLE = (r"solar|photovolt|wind|hydro|biomass|geothermal|bagasse|landfill gas|biogas|biofuel|renewable|\bwave\b|tidal|"
             r"[ée]olien|solaire|biomasse|wasserkraft|光伏|风电|水电|光热")
