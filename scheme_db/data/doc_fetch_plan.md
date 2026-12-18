# Document Fetch Plan

- **Total schemes in DB:** 174
- **Schemes lacking `documents_required` or `scheme_documents` rows:** 174
- **Existing `scheme_documents` rows:** 0
- **Existing `source_documents` rows:** 0
- **Schemes with `official_url`:** 0
- **Schemes with `source_url` only (`api.data.gov.in/resource/...` JSON endpoints):** 174
- **Schemes with no URL/source at all:** 0
- **Local CSV/PDF/TXT files in `scheme_db/`:** ['scheme_db/import/manual_import.csv']

## Distinct `source_url` Values in DB

- `https://api.data.gov.in/resource/00c32f72-2ea7-498c-a696-4182ad1d17ea`
- `https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d`
- `https://api.data.gov.in/resource/4b5d8637-e7cc-4580-a302-b9b6ad8e41bf`
- `https://api.data.gov.in/resource/5fa9764d-22f4-42e3-a36f-3ec42046c836`
- `https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1`
- `https://api.data.gov.in/resource/77d80e62-46f2-4145-83ba-a12fdecbe06c`
- `https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368`
- `https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17`
- `https://api.data.gov.in/resource/f74301fd-8f97-4641-b51b-31b4f3e205b5`

## Pilot Schemes Missing Document Entries (10)

| ID | Level / State | official_url | source_url | Name |
|---:|---|---|---|---|
| 3 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Supply of Power Tillers Pumps etc |
| 5 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Special Development Programme for Areas Bordering Assam |
| 12 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Organic Manures including Vermicompost and Compost Pit |
| 21 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Land Reclamation |
| 22 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Basic Agriculture Training Centre |
| 39 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Indigenous Crops Development |
| 41 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Vegetable Development Scheme |
| 48 | Central / All India | NULL | https://api.data.gov.in/resource/00c32f72-2ea7-498c-a696-4182ad1d17ea | Janani Suraksha Yojana (JSY) - Financial Assistance for Institutional Delivery (Low Performing States (LPS)) |
| 49 | Central / All India | NULL | https://api.data.gov.in/resource/00c32f72-2ea7-498c-a696-4182ad1d17ea | Janani Suraksha Yojana (JSY) - Financial Assistance for Institutional Delivery (High Performing States (HPS)) |
| 50 | Central / All India | NULL | https://api.data.gov.in/resource/00c32f72-2ea7-498c-a696-4182ad1d17ea | Janani Suraksha Yojana (JSY) - Financial Assistance for Home Delivery (Low Performing States (LPS)) |

## All Other Schemes Missing Document Entries (164)

| ID | Level / State | official_url | source_url | Name |
|---:|---|---|---|---|
| 2 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Bio Control Laboratory |
| 4 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Implementation of e -Governance |
| 6 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Seed Farm - Production of Cereals, Pulses, Oilseeds etc |
| 7 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | State Rice Mission |
| 8 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Winter Cropping and Development of Cultivable Land |
| 9 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Seed Testing Lab and Seed Certification |
| 10 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Fertilizer Distribution |
| 11 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Soil Testing Lab |
| 13 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Plant Protection including IPM |
| 14 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Rice Development through Cluster Approach |
| 15 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Maize Development through Cluster Approach |
| 16 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Agriculture Information Unit |
| 17 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Farmers Training Institute |
| 18 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Popularising of Improved Agriculture Implements etc. |
| 19 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Corpus Fund on Crop Insurance |
| 20 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Jute Technology Mission |
| 23 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Agriculture Engineering (Mechanical) |
| 24 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Integrated Farming in Micro Watershed |
| 25 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Development of Micro Irrigation ( Drip Sprinklers) General Areas |
| 26 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Vegetable Garden Development Scheme |
| 27 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Integrated Basin Development ( Horticulture) |
| 28 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Development and Maintenance of Orchard cum Horti Nurseries |
| 29 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Implementation of e -Governance |
| 30 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Grant in Aid to Agri and Horti Soceity |
| 31 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Fertiliser Distribution |
| 32 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Organic Manures including Vermicompost and Compost Pit |
| 33 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Plant Protection including IPM |
| 34 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Plantation Development (Areacanut, Cashewnut, Coconut) |
| 35 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Spices Development - Ginger, Tumeric, Black Pepper, Cardamon, Coriander, Cinnamon and Chillies |
| 36 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Tuber Crops Development - Potato, Tapioca, Colocasia |
| 37 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Mushroom Development |
| 38 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Tea Development |
| 40 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Horticulture Information Scheme |
| 42 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Fruit Development Scheme |
| 43 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Floriculture Development Scheme |
| 44 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Development of Strawberry Cultivation |
| 45 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Post Harvest Marketing |
| 46 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Fruit Processing |
| 47 | State / Meghalaya | NULL | https://api.data.gov.in/resource/6cccc3b5-992a-4f00-846a-530209ea56f1 | Integrated Tribal Development |
| 51 | Central / All India | NULL | https://api.data.gov.in/resource/00c32f72-2ea7-498c-a696-4182ad1d17ea | Janani Suraksha Yojana (JSY) - Financial Assistance for Home Delivery (High Performing States (HPS)) |
| 52 | Central / All India | NULL | https://api.data.gov.in/resource/77d80e62-46f2-4145-83ba-a12fdecbe06c | Promotion of Organic Farming (NMSA) - 1. Setting up of mechanized Fruit/Vegetable market waste/ Agro waste compost production unit. |
| 53 | Central / All India | NULL | https://api.data.gov.in/resource/77d80e62-46f2-4145-83ba-a12fdecbe06c | Promotion of Organic Farming (NMSA) - 2.Setting up of State of art liquid/ carrier based Biofertilizer/ Biopesticide units |
| 54 | Central / All India | NULL | https://api.data.gov.in/resource/77d80e62-46f2-4145-83ba-a12fdecbe06c | Promotion of Organic Farming (NMSA) - 3. Setting up of Bio-fertilizer and Organic fertilizer testing Quality Control Laboratory (BOQCL) or Strengthening of existing Laboratory under FCO. |
| 55 | Central / All India | NULL | https://api.data.gov.in/resource/77d80e62-46f2-4145-83ba-a12fdecbe06c | Promotion of Organic Farming (NMSA) - NA |
| 56 | Central / All India | NULL | https://api.data.gov.in/resource/77d80e62-46f2-4145-83ba-a12fdecbe06c | Promotion of Organic Farming (NMSA) - 5. Adoption of organic farming through cluster approach under Participatory Guarantee System (PGS) certification. |
| 57 | Central / All India | NULL | https://api.data.gov.in/resource/77d80e62-46f2-4145-83ba-a12fdecbe06c | Promotion of Organic Farming (NMSA) - 6.Support to research for development of organic package of practices specific to state and cropping system |
| 58 | Central / All India | NULL | https://api.data.gov.in/resource/77d80e62-46f2-4145-83ba-a12fdecbe06c | Promotion of Organic Farming (NMSA) - 7.Setting up of separate Organic Agriculture Research and Teaching Department |
| 59 | Central / All India | NULL | https://api.data.gov.in/resource/77d80e62-46f2-4145-83ba-a12fdecbe06c | Promotion of Organic Farming (MIDH) - 1. Adoption of Organic Farming. |
| 60 | Central / All India | NULL | https://api.data.gov.in/resource/77d80e62-46f2-4145-83ba-a12fdecbe06c | Promotion of Organic Farming (MIDH) - 2. Organic Certification |
| 61 | Central / All India | NULL | https://api.data.gov.in/resource/77d80e62-46f2-4145-83ba-a12fdecbe06c | Promotion of Organic Farming (MIDH) - 3. Vermi compost Units/organic input production |
| 62 | Central / All India | NULL | https://api.data.gov.in/resource/5fa9764d-22f4-42e3-a36f-3ec42046c836 | Promotion of Organic Farming (NMSA) - Setting up of mechanized Fruit/Vegetable market waste/ Agro waste compost production unit. |
| 63 | Central / All India | NULL | https://api.data.gov.in/resource/5fa9764d-22f4-42e3-a36f-3ec42046c836 | Promotion of Organic Farming (NMSA) - Setting up of State of art liquid/ carrier based Biofertilizer/ Biopesticide units |
| 64 | Central / All India | NULL | https://api.data.gov.in/resource/5fa9764d-22f4-42e3-a36f-3ec42046c836 | Promotion of Organic Farming (NMSA) - Setting up of Bio-fertilizer and Organic fertilizer testing Quality Control Laboratory (BOQCL) or Strengthening of existing Laboratory under FCO. |
| 65 | Central / All India | NULL | https://api.data.gov.in/resource/5fa9764d-22f4-42e3-a36f-3ec42046c836 | Promotion of Organic Farming (NMSA) - NA |
| 66 | Central / All India | NULL | https://api.data.gov.in/resource/5fa9764d-22f4-42e3-a36f-3ec42046c836 | Promotion of Organic Farming (NMSA) - Paramparagat Krishi Vikas Yojana- (PKVY) Adoption of organic farming through cluster approach under Participatory Guarantee System (PGS) Certification. |
| 67 | Central / All India | NULL | https://api.data.gov.in/resource/5fa9764d-22f4-42e3-a36f-3ec42046c836 | Promotion of Organic Farming (NMSA) - Support to research for development of organic package of practices specific to state and cropping system |
| 68 | Central / All India | NULL | https://api.data.gov.in/resource/5fa9764d-22f4-42e3-a36f-3ec42046c836 | Promotion of Organic Farming (NMSA) - Setting up of separate Organic Agriculture Research and Teaching Department |
| 69 | Central / All India | NULL | https://api.data.gov.in/resource/5fa9764d-22f4-42e3-a36f-3ec42046c836 | Promotion of Organic Farming (MIDH) - Vermi compost Units/organic input production |
| 70 | Central / All India | NULL | https://api.data.gov.in/resource/5fa9764d-22f4-42e3-a36f-3ec42046c836 | Promotion of Organic Farming (NA) - NMOOP |
| 71 | Central / All India | NULL | https://api.data.gov.in/resource/5fa9764d-22f4-42e3-a36f-3ec42046c836 | Promotion of Organic Farming (NA) - RKVY |
| 72 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Cluster formation |
| 73 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Meetings and discussions of farmers. |
| 74 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Exposure visit for farmer |
| 75 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Training of cluster member (3 Trainings) |
| 76 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Total |
| 77 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Training on PGS certification (2 days) |
| 78 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Training of Trainers (LRP) (3 days) |
| 79 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Online Registration of farmer |
| 80 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Soil sample collection and testing (21 samples/year/cluster) |
| 81 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - NA |
| 82 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Inspection of cluster member fields (3 inspections) |
| 83 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Residue analysis of samples in NABL ( 8 Samples/year/cluster) |
| 84 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Certification charges |
| 85 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Administrative expenses for certification. |
| 86 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Total |
| 87 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Conversion of land to organic. |
| 88 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Organic seed/nursery raising, procurement |
| 89 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Production Units i.e. Pachagavya/ Beejamruth /Jeevamruth etc. |
| 90 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Green Manuring/ Biological Nitrogen Harvest Planting. |
| 91 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Botanical extracts production units |
| 92 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Total |
| 93 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Liquid Bio- fertilizers |
| 94 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Liquid Bi- pesticides |
| 95 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Natural Pest control mechanism |
| 96 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Phosphate Rich Organic Manure (PROM) |
| 97 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - NA |
| 98 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Total |
| 99 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Agriculture implements |
| 100 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Walk in tunnels for Horticulture crops |
| 101 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Cattle shed/Poultry/Piggery for animal compost |
| 102 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Total |
| 103 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Packing material with PGS Logo +Hologram |
| 104 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Transportation of organic products ( four Wheeler 1.5 Ton Capacity) |
| 105 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Organic Fairs |
| 106 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Total |
| 107 | Central / All India | NULL | https://api.data.gov.in/resource/b4777ac5-0d64-4552-a8ba-d189033fb368 | Paramparagat Krishi Vikas Yojana (PKVY) - Grand Total |
| 108 | Central / All India | NULL | https://api.data.gov.in/resource/4b5d8637-e7cc-4580-a302-b9b6ad8e41bf | ISOPOM - Planting material |
| 109 | Central / All India | NULL | https://api.data.gov.in/resource/4b5d8637-e7cc-4580-a302-b9b6ad8e41bf | ISOPOM - Cultivation cost |
| 110 | Central / All India | NULL | https://api.data.gov.in/resource/4b5d8637-e7cc-4580-a302-b9b6ad8e41bf | ISOPOM - Development of waste land |
| 111 | Central / All India | NULL | https://api.data.gov.in/resource/4b5d8637-e7cc-4580-a302-b9b6ad8e41bf | ISOPOM - Drip-irrigation |
| 112 | Central / All India | NULL | https://api.data.gov.in/resource/4b5d8637-e7cc-4580-a302-b9b6ad8e41bf | ISOPOM - Distribution of pump-sets |
| 113 | Central / All India | NULL | https://api.data.gov.in/resource/4b5d8637-e7cc-4580-a302-b9b6ad8e41bf | ISOPOM - Establishment of seed garden |
| 114 | Central / All India | NULL | https://api.data.gov.in/resource/4b5d8637-e7cc-4580-a302-b9b6ad8e41bf | ISOPOM - NA |
| 115 | Central / All India | NULL | https://api.data.gov.in/resource/4b5d8637-e7cc-4580-a302-b9b6ad8e41bf | ISOPOM - Training of Extension worker/ officers/inputs dealers |
| 116 | Central / All India | NULL | https://api.data.gov.in/resource/4b5d8637-e7cc-4580-a302-b9b6ad8e41bf | ISOPOM - Demonstration |
| 117 | Central / All India | NULL | https://api.data.gov.in/resource/4b5d8637-e7cc-4580-a302-b9b6ad8e41bf | ISOPOM - Research & Development (R&D) Schemes |
| 118 | Central / All India | NULL | https://api.data.gov.in/resource/4b5d8637-e7cc-4580-a302-b9b6ad8e41bf | ISOPOM - Local initiative, contingency including monitoring & evaluation and operational costs including consultant services |
| 119 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - A.1.1. Clusters development and formation of Farmer producer Companies, as per SFAC norms. For 100 FPCs each comprising of 500 farmers @ Rs. 20.375 lakh/FPC |
| 120 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - A.1.2 Assistance for on-farm input production infrastructure (@ Rs 3750/ha) and off-farm inputs (@ Rs 3750/ha) |
| 121 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - A.1.3 Assistance for quality seed and planting material (50% of maximum Rs. 35000/ha limited to the actual cost as per crop) |
| 122 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - A.2.1 Assistance for setting up of input delivery, distribution and argil-machinery custom hiring centre through state lead agencies |
| 123 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - A.2.2 Support and extension services for training, handholding and certification at production stage - A.2.2.1 Training, hand holding, documentation and certification of crop production through service providers (As per MIDH) |
| 124 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - B.1.1 Setting up of functional infrastructure for collection, aggregation and grading units @ Rs. 15 lakh (75% subsidy) |
| 125 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - B.2.1 Financial assistance for setting up of integrated processing units With TFO of Rs. 800 lakh or more limited to75% to FPCs and 50% to private as credit linked back ended subsidy |
| 126 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - B.3.1 Integrated pack house 75% subsidy to FPCs on TFO of Rs. 50 lakh or more and 50% to private limited to Rs. 37.50 lakh |
| 127 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - B.3.2 Transportation/ 4 wheeler up to TFO of Rs. 12 lakh (50%) |
| 128 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - B.3.3.1 Refrigerated transport vehicle up to TFO of Rs. 25 lakh (75% subsidy to FPC and 50% to private) |
| 129 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - B.3.3.2 Pre-cooling/ cold stores/ ripening chambers. FPOs |
| 130 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - C.1 Branding, labelling, packaging, publicity and certification of processing units etc. |
| 131 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - C.2 Seminars/ conferences, workshops, Buyer-seller meets, Auction meetings, festivals. |
| 132 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - C.3 Consumer awareness Information dissemination through publicity, printed literature films and local advertisements |
| 133 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - C.4 Hiring of space in prime markets |
| 134 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - D.1.1 Staff, Manpower, Travel and contingencies, Institutional strengthening and hire/ purchase of machinery and equipments |
| 135 | Central / North Eastern Region | NULL | https://api.data.gov.in/resource/da2368f1-c882-4a19-a4d4-711f897fce17 | MOVCDNER - D.1.2 Setting up of organic certification bodies. One time assistance will be provided for hiring consultants for preparation of operating manuals, training and exposure of manpower and facilitating institutional set up. Cost of manpower to be borne by the state. |
| 136 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - i. Production of breeder seed of Oilseeds, pulses and maize |
| 137 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - ii) Purchase of breeder seed of Oilseeds, pulses and maize |
| 138 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - iii. Production of Foundation seed of Oilseeds, pulses and maize |
| 139 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - iv. Production of certified seed of Oilseeds, pulses and maize (Seed Village Scheme) |
| 140 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - v. Distribution of certified seed of Oilseeds, pulses and maize. |
| 141 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - vi. Distribution of Minikit (Varietal Diversification) |
| 142 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - vii. Infrastructure Development |
| 143 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - i. Block demonstrations |
| 144 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - ii) Block demonstrations of Polythene Mulch Technology in Groundnut. |
| 145 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - iii) Integrated Pest Management (IPM) |
| 146 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - iv) (a) Frontline demonstrations (b) Frontline demonstration of Polythene Mulch |
| 147 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - iv) (b) Frontline demonstration of Polythene Mulch Technology in Groundnut |
| 148 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Plant protection Chemicals |
| 149 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Plant Protection Equipments |
| 150 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Weedicides |
| 151 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Nuclear Polyhedrosis Virus(NPV) |
| 152 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Supply of Rhyzobium culture/Phospahate Solubilishing Bacteria |
| 153 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Distribution of gypsum/pyrite/liming/dolomite |
| 154 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Distribution of Sprinkler Sets |
| 155 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Farmers Training |
| 156 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Staff & Contingencies |
| 157 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Evaluation of ISOPOM |
| 158 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Pipes for carrying water from source to the field. |
| 159 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Officers training |
| 160 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Officers training |
| 161 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Foreign training of officials |
| 162 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Publicity |
| 163 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Involvement of private sector in other activities |
| 164 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Supply of Improved farm implements |
| 165 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Supply of micronutrients |
| 166 | Central / All India | NULL | https://api.data.gov.in/resource/4308a559-3ff1-42a2-ae79-c1f5535b515d | ISOPOM - Contract Research |
| 167 | Central / All India | NULL | https://api.data.gov.in/resource/f74301fd-8f97-4641-b51b-31b4f3e205b5 | MHA Housing Assistance Norms - Fully damaged/ destroyed houses (i) Pucca house) |
| 168 | Central / All India | NULL | https://api.data.gov.in/resource/f74301fd-8f97-4641-b51b-31b4f3e205b5 | MHA Housing Assistance Norms - Fully damaged/ destroyed houses (i) Pucca house) |
| 169 | Central / All India | NULL | https://api.data.gov.in/resource/f74301fd-8f97-4641-b51b-31b4f3e205b5 | MHA Housing Assistance Norms - Fully damaged/ destroyed houses (ii) Kutcha House) |
| 170 | Central / All India | NULL | https://api.data.gov.in/resource/f74301fd-8f97-4641-b51b-31b4f3e205b5 | MHA Housing Assistance Norms - Severely damaged houses (i) Pucca House) |
| 171 | Central / All India | NULL | https://api.data.gov.in/resource/f74301fd-8f97-4641-b51b-31b4f3e205b5 | MHA Housing Assistance Norms - Severely damaged houses (ii) Kutcha House) |
| 172 | Central / All India | NULL | https://api.data.gov.in/resource/f74301fd-8f97-4641-b51b-31b4f3e205b5 | MHA Housing Assistance Norms - NA (i) Pucca (other than huts) where the damage is at least 15 %) |
| 173 | Central / All India | NULL | https://api.data.gov.in/resource/f74301fd-8f97-4641-b51b-31b4f3e205b5 | MHA Housing Assistance Norms - NA (ii) Kutcha (other than huts) where the damage is at least 15 %) |
| 174 | Central / All India | NULL | https://api.data.gov.in/resource/f74301fd-8f97-4641-b51b-31b4f3e205b5 | MHA Housing Assistance Norms - Damaged/ destroyed huts: (Damaged/ destroyed huts:) |
| 175 | Central / All India | NULL | https://api.data.gov.in/resource/f74301fd-8f97-4641-b51b-31b4f3e205b5 | MHA Housing Assistance Norms - Cattle shed attached with house (Cattle shed attached with house) |
