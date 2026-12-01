# NotOnlyFans LC25 draft — NOT FOR FABRICATION

Active working board: `NotOnlyFans.kicad_pcb` in this directory. The original Altium sources remain intact. All eight channels have revised LC25 electrical connectivity, and the new/enlarged components are now placed inside the original outline. The board remains an unrouted engineering draft.

Original import source: `hardware-unrouted/46625236590-1`, commit `71a40943ffd967a5622ea8a50c256c51ea80c305`, PCB blob `2f4230d0484df26c8288518bffcf2eccca978daa`. Placement V2 starts from `bef0a44ac1e4dd3ff92f7feda7daccf0e9fa2d45`; exact source/result hashes and checks are recorded in `placement-report.json`.

## Симетричне компонування V2

![Компонування LC25 з обох сторін](placement-v2.png)

- Вісім дроселів розташовані у двох рядах по чотири, з точним кроком **20,8 мм**, симетрично відносно центру плати. Їхні центри по X: 117,3011 / 138,1011 / 158,9011 / 179,7011 мм; по Y: 88,0036 / 122,0036 мм.
- Драйвери, їхня обв’язка та вихідні конденсатори утворюють повторювані групи восьми каналів. Відповідні верхні й нижні групи віддзеркалені за положенням відносно Y = 105,0036 мм. Для обв’язки збережено крок каналів **24,2 мм**.
- Переміщено 195 компонентів разом із потрібною обв’язкою. `5R15` перенесено на верх, `6C6` — на низ, щоб сторони монтажу відповідали іншим каналам. Контур, усі зовнішні роз’єми, кнопка SW1 і модуль ESP32 збережені на своїх місцях.
- Прибрано накладання біля `8JP1` і звільнено заборонену зону антени ESP32. Для джамперів і Q4 додатково перевірено приблизні габарити корпусів, яких немає в імпортованих футпринтах.
- Підписи прив’язані до компонентів і вирівняні горизонтально: 203 — на шовкографії, 137 у щільних місцях — на шарах `F.Fab` / `B.Fab`. Для перегляду всіх позначень увімкни обидва Fab-шари. Старі рамки каналів і службові примітки перенесені на `Dwgs.User`; цей шар можна вимкнути для чистого огляду.

**Векторний перегляд:** [верх](placement-v2-front.svg) · [низ, дзеркальний вигляд зі зворотного боку](placement-v2-back.svg).

Перевірено збереження всіх 340 футпринтів, 948 майданчиків і 171 іменованої мережі; номери, розміри, отвори та електричні з’єднання майданчиків не змінені. Контур, налаштування плати та вбудовані моделі збережені.

Локальна перевірка KiCad 9.0.2 виконана на тимчасовій сумісній копії; робочий файл залишено у початковому форматі KiCad 10. DRC показує **8 попередніх помилок футпринта J4**: 4 annular-width і 4 hole-clearance. Нових замикань, накладань courtyard, порушень зони антени чи шовкографії немає. Залишаються 199 попереджень конфігурації бібліотек, 27 попереджень padstack та **499 нез’єднаних зв’язків**. Це завершене компонування для подальшого трасування, а не виробничий випуск.

## Native deliverables
- NotOnlyFans.kicad_pcb: 340 footprints, zero traces/arcs/vias.
- FanARGB_Channel_LC.kicad_sch: standalone editable label-connected channel circuit reconstructed from verified PCB pad nets, including unchanged TACH and ARGB. Root schematic is NOT imported. PCB refs are channel number + schematic ref; do not update PCB from this isolated sheet.
- channel-pad-netlist.csv and eco-report.json: exact pin mapping and changes. Structural checks are not ERC/DRC qualification.

## Circuit
U1 pin 6 PWM_INV -> R2 1k -> Q2 BSS138BK gate; R3 100k pulldown. Q2 drain DRV_IN, source GND. R5 4.7k pulls DRV_IN to +12V. U2 MCP1401T-E/OT inverting driver: 1,4 GND; 2 +12V; 3 DRV_IN; 5 DRV_OUT. R4 47R -> Q1 GATE. R14 100k gate-source. D2 BZT52C15-7-F cathode +12V. C4 repurposed to 100n/50V, C5 1u/50V local driver decoupling, C7 10u/25V at input switch loop. R7 10k pulls unused U1 pin 3 to ground, pin 4 NC. JP1 shorts Q2 gate to GND (closed = continuously ON supply for 4-pin fan); original Q4/R8/R9 remain unchanged. With +12V stable, Q2 off gives U2 input high, output low, Q1 ON. Actual reset and independent rail-loss cases still require validation.

Q1 drains and D1 cathode -> FAN_SW, D1 anode GND. L1 680uH between FAN_SW and FAN_VOUT. C2 47u/35V and C6 100n to GND on FAN_VOUT. J1.2 receives filtered voltage. D5 B340A-LS, anode FAN_VOUT, cathode +12V, returns overshoot to the input rail; verify that the PSU/bulk capacitance can absorb this energy. R15 rated 2512 0R bypass DNP in LC mode; raw PWM variant fits R15 instead of L1, omits C2 and C6. Never populate bypass and inductor together. No live switching of assembly modes.

## Parts and assumptions
- Coilcraft MSS1210-684KED (680uH, 12.3 x 12.3 x 10mm). DCR max 0.63 ohm, Isat 1.2 A at 10% drop / 1.6 A at 30%, Irms 0.69 A at 20 C rise or 0.91 A at 40 C rise. Land pattern 5.5 x 3.0mm pads on 9.5mm centers. Verify start/stall current and temperature; not a 1.6 A continuous part.
- C2 Panasonic EEE-FK1V470P, 47uF / 35V, 6.3mm diameter; generic capacitor/other land patterns require verification.
- 12V, 25kHz, 0.5A assumed, D=50%: ideal CCM delta IL=0.176 A peak-to-peak, capacitor ripple 18.8mV excluding ESR, f0=890Hz. DCR drop up to 0.315V at 0.5A (25 C). Open-loop buck is not regulated, especially in DCM/no-load. No current limit; validate short-circuit protection, LC damping, overshoot, rail reverse current, TACH, switching losses, thermal and eight-channel load on a current-limited bench. Do not power a damaged controller.
- Firmware defaults and FAN_DC_PWM_VALIDATED lock remain unchanged. Set 25kHz only for qualified test stage, then recalibrate.
- Placement V2 is recorded above. Routing, full schematic synchronization and manufacturing qualification are pending. No Gerbers or manufacturing approval.

Datasheets:
- https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ProductDocuments/DataSheets/20002052D.pdf
- https://www.diodes.com/datasheet/download/DMP6023LSS.pdf
- https://assets.nexperia.com/documents/data-sheet/BSS138BK.pdf
- https://www.coilcraft.com/en-us/products/power/shielded-inductors/ferrite-drum/mss-mos/mss1210/mss1210-684/
- https://www.digikey.com/en/products/detail/panasonic-electronic-components/EEE-FK1V470P/766010
