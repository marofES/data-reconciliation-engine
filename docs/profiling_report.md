# Profiling report

Generated from the raw staging tables before any cleaning. Null rate counts empty cells; patterns replace digits with `9` and letters with `A`.

## S1 · Voltek Supply GmbH (DE, CSV)

8 weekly files, 25,925 rows. Decimal separator `,`, date format `%d/%m/%Y`, weight unit `kg`.

| Field | Source column | Null rate | Distinct | Top pattern (share) | Min | Max | IQR outliers |
|---|---|---:|---:|---|---:|---:|---:|
| item_id | `item_number` | 0.0% | 3,315 | `AA-999999` (91%) |  |  |  |
| name | `description` | 3.9% | 3,227 | `AAAAAAA AAAAA A99 99A` (2%) |  |  |  |
| brand | `brand` | 0.0% | 96 | `AAAAAAAA` (30%) |  |  |  |
| ean | `ean` | 12.4% | 2,848 | `9999999999999` (92%) |  |  |  |
| weight | `mass` | 2.9% | 746 | `9,99` (97%) | 0.05 | 39.88 | 129.00 |
| price | `unit_cost` | 2.0% | 3,720 | `99,99` (59%) | 0.00 | 2,608.45 | 129.00 |
| currency | `currency` | 0.0% | 1 | `AAA` (100%) |  |  |  |
| qty | `qty` | 0.0% | 923 | `999` (79%) | -889.00 | 1,151.00 | 1,084.00 |
| date | `price_date` | 0.0% | 8 | `99/99/9999` (100%) |  |  |  |

## S2 · Nordic Components AB (SE, XLSX)

8 weekly files, 24,234 rows. Decimal separator `.`, date format `%m/%d/%Y`, weight unit `lb`.

| Field | Source column | Null rate | Distinct | Top pattern (share) | Min | Max | IQR outliers |
|---|---|---:|---:|---|---:|---:|---:|
| item_id | `SKU` | 0.0% | 3,096 | `AA999999` (90%) |  |  |  |
| name | `item_title` | 5.9% | 3,024 | `AAAAAAA AAAAA A99 99A` (1%) |  |  |  |
| brand | `manufacturer` | 0.0% | 96 | `AAAAAAAA` (32%) |  |  |  |
| ean | `ean` | 57.2% | 1,305 | `9999999999999` (91%) |  |  |  |
| mpn | `mpn` | 42.7% | 1,749 | `AA-99999` (100%) |  |  |  |
| weight | `product_weight` | 11.8% | 1,092 | `9.99` (87%) | 0.11 | 64.97 | 123.00 |
| price | `selling_price` | 2.8% | 14,522 | `99.99` (58%) | 0.00 | 2,614.61 | 131.00 |
| currency | `cur` | 0.0% | 1 | `AAA` (100%) |  |  |  |
| qty | `quantity` | 0.0% | 947 | `999` (80%) | -974.00 | 1,211.00 | 1,052.00 |
| date | `valid_from` | 0.0% | 8 | `99/99/9999` (100%) |  |  |  |

## S3 · Iberia Electro SL (ES, CSV)

8 weekly files, 22,887 rows. Decimal separator `.`, date format `%Y-%m-%d`, weight unit `g`.

| Field | Source column | Null rate | Distinct | Top pattern (share) | Min | Max | IQR outliers |
|---|---|---:|---:|---|---:|---:|---:|
| item_id | `code` | 0.0% | 2,924 | `AA-999999` (92%) |  |  |  |
| name | `name` | 3.1% | 2,866 | `AAAAAAA AAAAA A99 99A` (2%) |  |  |  |
| brand | `brand` | 0.0% | 96 | `AAAAAAAA` (32%) |  |  |  |
| ean | `gtin` | 81.2% | 542 | `9999999999999` (91%) |  |  |  |
| mpn | `mpn` | 19.3% | 2,320 | `AA-99999` (100%) |  |  |  |
| weight | `weight_g` | 5.1% | 1,798 | `9999` (57%) | 50.00 | 31,534.00 | 76.00 |
| price | `price` | 8.0% | 12,604 | `99.99` (63%) | 0.00 | 2,451.79 | 103.00 |
| currency | `currency` | 0.0% | 1 | `AAA` (100%) |  |  |  |
| qty | `stock` | 0.0% | 927 | `999` (80%) | -936.00 | 1,215.00 | 995.00 |
| date | `date` | 0.0% | 8 | `9999-99-99` (100%) |  |  |  |

## S4 · Polska Hurt Sp. z o.o. (PL, JSON)

8 weekly files, 20,849 rows. Decimal separator `.`, date format `%Y%m%d`, weight unit `mixed`.

| Field | Source column | Null rate | Distinct | Top pattern (share) | Min | Max | IQR outliers |
|---|---|---:|---:|---|---:|---:|---:|
| item_id | `id` | 0.0% | 2,668 | `AA999999` (92%) |  |  |  |
| name | `title` | 12.0% | 2,612 | `AAAAAAA AAAAA A99 99A` (2%) |  |  |  |
| brand | `brand` | 0.0% | 96 | `AAAAAAAA` (33%) |  |  |  |
| weight | `mass` | 9.0% | 3,308 | `9.99 AA` (61%) | 0.05 | 27,251.00 | 0.00 |
| price | `price` | 5.1% | 3,026 | `99.99` (58%) | 0.00 | 2,580.33 | 75.00 |
| currency | `currency` | 0.0% | 1 | `AAA` (100%) |  |  |  |
| qty | `qty` | 0.0% | 856 | `999` (81%) | -788.00 | 1,161.00 | 1,025.00 |
| date | `as_of` | 0.0% | 8 | `99999999` (100%) |  |  |  |

## S5 · Benelux Distri BV (NL, XML)

8 weekly files, 23,801 rows. Decimal separator `.`, date format `%d-%m-%Y`, weight unit `kg`.

| Field | Source column | Null rate | Distinct | Top pattern (share) | Min | Max | IQR outliers |
|---|---|---:|---:|---|---:|---:|---:|
| item_id | `sku` | 0.0% | 3,046 | `AA/999999` (91%) |  |  |  |
| name | `item_name` | 8.1% | 2,980 | `AAAAAAA AAAAA A99 99A` (1%) |  |  |  |
| brand | `make` | 0.0% | 96 | `AAAAAAAA` (32%) |  |  |  |
| ean | `barcode` | 33.2% | 1,997 | `9999999999999` (92%) |  |  |  |
| mpn | `part_no` | 71.0% | 871 | `AA-99999` (100%) |  |  |  |
| weight | `weight` | 6.8% | 745 | `9.99` (96%) | 0.05 | 39.98 | 98.00 |
| price | `cost` | 4.0% | 9,673 | `99.99` (59%) | 0.00 | 2,491.80 | 104.00 |
| currency | `ccy` | 0.0% | 2 | `AAA` (100%) |  |  |  |
| qty | `on_hand` | 0.0% | 907 | `999` (80%) | -846.00 | 1,136.00 | 953.00 |
| date | `updated` | 0.0% | 8 | `99-99-9999` (100%) |  |  |  |
