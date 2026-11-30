# Energy Bill dla Home Assistant

Symulacja rachunku za prąd **w okresie rozliczeniowym operatora**, a nie w miesiącu kalendarzowym. Jeśli TAURON czyta licznik 16. dnia miesiąca, integracja liczy rachunek od 16. do 16. Prognozuje kwotę do zapłaty na koniec okresu, prowadzi depozyt prosumencki (net-billing) albo magazyn energii (net-metering) i zapisuje historię okresów do porównań.

*English summary at the bottom.*

## Co robi

- Czyta **dwa narastające liczniki**: pobór z sieci i oddanie do sieci. Mogą pochodzić z dowolnego licznika lub falownika, np. Supla/Zamel MEW-01 (`..._balanced`) albo Deye `TotalEnergyBuy` / `TotalEnergySell`.
- Dane bierze ze **statystyk recordera HA** (godzinowych, a bieżącą godzinę z 5-minutowych). Dzięki temu okres, który już trwa, liczy się od razu od jego początku, a nie od chwili instalacji.
- Każdą godzinę przypisuje do **strefy taryfy** (G11, G12, G12w, G13, G13s albo własny harmonogram) i wycenia ją:
  - **energia** = cena sprzedawcy dla strefy (+ akcyza, jeśli nie ma jej w cenie),
  - **dystrybucja zmienna** = sieciowa zmienna strefy + jakościowa + OZE + kogeneracyjna,
  - **opłaty stałe** = handlowa + sieciowa stała + abonamentowa + mocowa (+ inne),
  - wszystko powiększone o VAT.
- Rozlicza energię oddaną:
  - **Net-billing**: wartość = energia × RCE (15-minutowa z API PSE, uśredniona do godziny) albo RCEm, × współczynnik 1,23. Ujemne ceny liczone są jako 0. Depozyt pokrywa **tylko koszt energii**, a dystrybucja i opłaty stałe zostają do zapłaty. Każda wpłata do depozytu jest ważna 12 miesięcy (zużywana od najstarszej). Po tym czasie liczony jest zwrot do 30% (RCE) lub 20% (RCEm).
  - **Net-metering**: do magazynu trafia 0,8 lub 0,7 oddanej energii na 12 miesięcy. Energia rozliczona z magazynu nie płaci ani za energię, ani za dystrybucję zmienną. W taryfach strefowych odliczenie rozkłada się proporcjonalnie do poboru w strefach.
- **Letnie nadwyżki** nie giną: przechodzą jako saldo depozytu lub magazynu na kolejne okresy. Sensor *Bilans okresu* pokazuje, czy w danym okresie PV „zarobiło” więcej, niż kosztowała energia z sieci.
- **Drugi licznik do porównania**, opcjonalnie: np. Zamel jako licznik rozliczeniowy i Deye jako kontrola. Sensor pokazuje rozbieżność w kWh, a atrybuty dają procenty dla każdego okresu.

## Sensory

| Sensor | Opis |
|---|---|
| Prognoza rachunku | Kwota do zapłaty za cały bieżący okres (zużycie dotąd przeskalowane na cały okres). Atrybuty: pełne rozbicie prognozy i stanu bieżącego. |
| Do zapłaty dotychczas | Rachunek za dni, które już minęły (opłaty stałe proporcjonalnie). |
| Koszt energii / Dystrybucja zmienna / Opłaty stałe | Składniki bieżącego okresu, brutto. |
| Pobór / Oddanie w okresie | kWh. Pobór ma atrybut `by_zone`. |
| Wartość energii oddanej, Depozyt prosumencki | Net-billing. |
| Energia rozliczona, Magazyn energii | Net-metering. |
| Bilans okresu | Wartość z PV minus koszt energii z sieci. |
| Poprzedni rachunek | Ostatni zamknięty okres. Atrybut `history` zawiera do 24 okresów do porównań i wykresów. |
| Rozbieżność liczników | Tylko gdy wskazano licznik porównawczy. |
| Strefa taryfowa, Cena zakupu teraz, Cena sprzedaży teraz | Bieżąca strefa i ceny brutto. Ceny można podpiąć w Energy Dashboard. |

Usługi:

- `energy_bill.get_bills` zwraca wszystkie policzone okresy, prognozę i dane porównawcze, np. do kart lub automatyzacji.
- `energy_bill.refresh` przelicza wszystko od razu.

## Konfiguracja

1. **Liczniki.** Integracja podpowiada je sama: najpierw z ustawień Energy Dashboard, potem po nazwach. Liczniki z bilansowaniem faz (`balanced`) mają pierwszeństwo, bo tak liczy licznik operatora. Licznik z innego urządzenia trafia jako porównawczy.
2. **Umowa.** Operator i taryfa, system rozliczeń, **dzień rozpoczęcia okresu** (np. 16), długość okresu (1, 2, 6 lub 12 miesięcy) i **data rozpoczęcia taryfy/umowy**. Dane sprzed tej daty są pomijane, a depozyt liczy się od niej. Do tego liczba faz, próg rocznego zużycia (opłata mocowa) i opcjonalne saldo na start, przepisane z ostatniej faktury.
3. **Ceny netto.** Ceny energii dla stref i opłatę handlową przepisujesz z umowy. Stawki dystrybucji wypełniają się z taryfy operatora.

Wszystko można zmienić później w opcjach integracji. Zmiana taryfy podmienia stawki dystrybucji i usuwa stawki stref, których już nie ma.

### Własny harmonogram stref

Jedna reguła w linii, pierwsza pasująca wygrywa, a ostatnia musi obejmować cały czas:

```
przedpoludniowa: dni=robocze godz=7-13
popoludniowa: msc=4-9 dni=robocze godz=19-22
popoludniowa: msc=10-3 dni=robocze godz=16-21
pozostala: *
```

`msc` przyjmuje zakresy miesięcy (`10-3` przechodzi przez Nowy Rok), `dni` przyjmuje `robocze` / `wolne` / `wszystkie` (dni wolne to soboty, niedziele i święta, w tym Wigilia od 2025 r.), a `godz` okna godzin, np. `13-15,22-6`. `energia=<strefa>` pozwala mieć osobne stawki dystrybucji przy wspólnej cenie energii (tak jest zbudowany preset G13s).

## Dane taryf

| | Strefy | Stawki dystrybucji | Źródło |
|---|---|---|---|
| TAURON G11, G12, G12w, G13 | ✅ | ✅ 2026 | [stawki brutto TAURON Dystrybucja 2026](https://www.tauron-dystrybucja.pl/-/media/offer-documents/dystrybucja/aktualna-taryfa/stawki-brutto-w-grupach-g-na-rok-2026.ashx), przeliczone /1,23 |
| TAURON G13s | ⚠️ godziny z zapowiedzi taryfy (GLOBEnergia, 06.2025) | ✅ 2026 (lato/zima × dzień roboczy/wolny) | jw. |

Opłaty wspólne TAURON 2026 (netto): jakościowa 0,0332, OZE 0,0073, kogeneracyjna 0,0030 zł/kWh. Sieciowa stała wynosi 7,38 zł (1f) lub 10,86 zł (3f) miesięcznie. Abonamentowa zależy od cyklu: 4,56 / 2,28 / 0,76 / 0,38 zł. Mocowa zależy od progu: 4,29 / 10,31 / 17,18 / 24,05 zł.

Innych operatorów (PGE, Enea, Energa, Stoen) obsłużysz własnym harmonogramem i stawkami. PR-y z presetami są mile widziane.

## Ograniczenia

- **Licznik w HA ≠ licznik operatora.** Najbliżej faktury jest licznik z bilansowaniem wektorowym faz na przyłączu. Falownik potrafi mierzyć inaczej, stąd licznik porównawczy.
- **Rozdzielczość godzinowa.** Energia oddana w danej godzinie jest wyceniana średnią z czterech kwadransów RCE. Strefy taryf zmieniają się na pełnych godzinach, więc strefy liczą się dokładnie.
- **Prognoza jest liniowa**: zużycie dotąd skalowane na cały okres. Uwzględnianie dni tygodnia i sezonowości to plan na później.
- RCEm jest szacowana jako średnia dziennych średnich RCE z miesiąca.
- To symulacja: kolejność zaliczania depozytu, zaokrąglenia i korekty prognoz sprzedawcy mogą się nieco różnić od faktury.

## English summary

Energy Bill simulates your electricity bill for the operator's billing period (e.g. 16th to 16th), not calendar months. It reads grid import/export meters from Home Assistant's long-term statistics, prices every hour by tariff zone (TAURON G11/G12/G12w/G13/G13s presets or a custom schedule) and settles exports under Polish net-billing (RCE/RCEm deposit, ×1.23, 12-month validity) or net-metering (0.8/0.7 bank). It forecasts the current bill, keeps per-period history, and can compare two meters.
