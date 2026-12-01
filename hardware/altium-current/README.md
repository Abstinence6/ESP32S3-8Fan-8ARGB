# Актуальні джерела Altium

**Робоча ревізія, не для виготовлення або складання.** Трасування ще
не завершене. Див. також [обмеження для кутового FAN-роз’єму](FAN_RA_3PLUS1_LAYOUT_ONLY_DFM_HOLD.txt).

Відкрий `NotOnlyFans.PrjPcb` в Altium Designer. Коренева схема —
`Sheet1.SchDoc`, повторюваний аркуш — `FanARGB_Channel.SchDoc`, плата —
`PCB1.PcbDoc`. `import.json` вибирає ці вихідники для окремої спроби імпорту в KiCad.

Окрім бібліотек, перелічених у проєкті, тут є локальні бібліотеки посадкових
місць, на які посилаються збережені документи. Окремі сторонні бібліотеки
BRAS (`SchLib_0.schlib`, `standard.PcbLib`) і [issus/altium-library](https://github.com/issus/altium-library)
(`PCB - LEADED - SOP - TI TSSOP-20 PW.PCBLIB`), а також окремі завантажені
моделі виробників не копіювалися. Для редагування, що потребує цих джерел,
підключи оригінальні бібліотеки чи моделі локально. Архів у `hardware/NotOnlyFans/` не змінено.
