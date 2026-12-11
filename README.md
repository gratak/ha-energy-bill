# Energy Bill dla Home Assistant

[![Validate](https://github.com/gratak/ha-energy-bill/actions/workflows/validate.yml/badge.svg)](https://github.com/gratak/ha-energy-bill/actions/workflows/validate.yml)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

Symulacja rachunku za prąd **w okresie rozliczeniowym operatora**, a nie w miesiącu kalendarzowym. Jeśli operator czyta licznik 16. dnia miesiąca, integracja liczy rachunek od 16. do 16. Prognozuje kwotę do zapłaty na koniec okresu, prowadzi depozyt prosumencki (net-billing) albo magazyn energii (net-metering) i zapisuje historię okresów do porównań.

<p>
  <img src="docs/card-light.png" alt="Karta Energy Bill w jasnym motywie" width="49%">
  <img src="docs/card-dark.png" alt="Karta Energy Bill w ciemnym motywie" width="49%">
</p>

*English summary at the bottom.*

## Instalacja

Przez HACS jako repozytorium niestandardowe:

1. HACS, menu (trzy kropki), *Niestandardowe repozytoria*: adres `https://github.com/gratak/ha-energy-bill`, typ *Integracja*.
2. Wyszukaj **Energy Bill**, pobierz i zrestartuj Home Assistant.
3. *Ustawienia → Urządzenia i usługi → Dodaj integrację → Energy Bill*.
4. Kartę dodajesz na dashboardzie: *Edytuj → Dodaj kartę → Energy Bill*. Jeśli zobaczysz „Custom element doesn't exist”, odśwież stronę z pominięciem pamięci podręcznej (Ctrl+Shift+R) albo wyczyść pamięć podręczną frontendu w aplikacji.

Ręcznie: skopiuj `custom_components/energy_bill` do katalogu `config/custom_components/` i zrestartuj Home Assistant.

## Co robi

- Czyta **dwa narastające liczniki**: pobór z sieci i oddanie do sieci. Mogą pochodzić z dowolnego licznika lub falownika, np. Supla/Zamel MEW-01 (`..._balanced`) albo Deye `TotalEnergyBuy` / `TotalEnergySell`.
- Dane bierze ze **statystyk recordera HA** (godzinowych, a bieżącą godzinę z 5-minutowych). Dzięki temu okres, który już trwa, liczy się od razu od jego początku, a nie od chwili instalacji.
- Każdą godzinę przypisuje do **przedziału cenowego zdefiniowanego przez Ciebie**. Integracja nie zawiera żadnych taryf: wpisujesz ceny z własnej faktury.
  - **koszt zmienny** = cena energii przedziału + dystrybucja zmienna przedziału (+ opcjonalne opłaty za kWh wspólne dla wszystkich przedziałów),
  - **opłaty stałe** = jedna kwota miesięczna (handlowa, sieciowa stała, abonamentowa, mocowa…),
  - ceny wpisujesz netto (VAT zostanie doliczony) albo brutto.
- Rozlicza energię oddaną:
  - **Net-billing**: wartość = energia × RCE (15-minutowa z API PSE, uśredniona do godziny) albo RCEm, × współczynnik 1,23. Ujemne ceny liczone są jako 0. Depozyt pokrywa **tylko koszt energii**, a dystrybucja i opłaty stałe zostają do zapłaty. Każda wpłata do depozytu jest ważna 12 miesięcy (zużywana od najstarszej). Po tym czasie liczony jest zwrot do 30% (RCE) lub 20% (RCEm).
  - **Net-metering**: do magazynu trafia 0,8 lub 0,7 oddanej energii na 12 miesięcy. Energia rozliczona z magazynu nie płaci ani za energię, ani za dystrybucję zmienną. W taryfach strefowych odliczenie rozkłada się proporcjonalnie do poboru w strefach.
- **Bilansowanie godzinowe**, tak jak u operatora (w eLiczniku TAURON „energia po zbilansowaniu”): w każdej pełnej godzinie pobór i oddanie znoszą się i liczy się tylko nadwyżka. Domyślnie włączone, z przełącznikiem w kroku rozliczenia. Bez tego oddanie wychodzi zawyżone w dni, kiedy w tej samej godzinie był i pobór, i eksport.
- **Letnie nadwyżki** nie giną: przechodzą jako saldo depozytu lub magazynu na kolejne okresy. Sensor *Bilans okresu* pokazuje, czy w danym okresie PV „zarobiło” więcej, niż kosztowała energia z sieci.
- **Drugi licznik do porównania**, opcjonalnie: np. Zamel jako licznik rozliczeniowy i Deye jako kontrola. Sensor pokazuje rozbieżność w kWh, a atrybuty dają procenty dla każdego okresu.

## Sensory

| Sensor | Opis |
|---|---|
| Prognoza rachunku | Kwota do zapłaty za cały bieżący okres (jak liczona: niżej). Atrybuty: pełne rozbicie prognozy i stanu bieżącego, w tym ile kWh jest szacowanych. |
| Do zapłaty dotychczas | Rachunek za dni, które już minęły (opłaty stałe proporcjonalnie). |
| Koszt energii / Dystrybucja zmienna / Opłaty stałe | Składniki bieżącego okresu, brutto. |
| Pobór / Oddanie w okresie | kWh. Pobór ma atrybut `by_zone`. |
| Wartość energii oddanej, Depozyt prosumencki | Net-billing. |
| Średnia cena sprzedaży w okresie | Net-billing: wartość oddanej energii na kWh (z mnożnikiem depozytu). Atrybuty: `period_avg_price` (średnia cena wszystkich godzin okresu), `timing_gain` (ile więcej niż przy sprzedaży tych samych kWh po średniej), `best_hours` (3 najlepsze godziny). Pokazuje, jak dobrze EMS trafia w drogie godziny. |
| Energia rozliczona, Magazyn energii | Net-metering. |
| Bilans okresu | Wartość z PV minus koszt energii z sieci. |
| Poprzedni rachunek | Ostatni zamknięty okres. Atrybut `history` zawiera do 24 okresów do porównań i wykresów. |
| Rozbieżność liczników | Tylko gdy wskazano licznik porównawczy. Oba liczniki są sumowane za te same godziny: gdy porównawczy ma dane z opóźnieniem (eLicznik TAURON), porównanie kończy się na jego ostatniej godzinie (atrybut `compared_until`). |
| Strefa taryfowa, Cena zakupu teraz, Cena sprzedaży teraz | Bieżąca strefa i ceny brutto. Ceny można podpiąć w Energy Dashboard. |

Usługi:

- `energy_bill.get_bills` zwraca wszystkie policzone okresy, prognozę i dane porównawcze, np. do kart lub automatyzacji.
- `energy_bill.refresh` przelicza wszystko od razu.
- `energy_bill.add_reading` / `energy_bill.remove_reading` dodają lub usuwają datę odczytu licznika, czyli granicę okresu.

## Karta

Integracja sama rejestruje kartę `custom:energy-bill-card` i dodaje ją do wyboru kart w edytorze dashboardu.

```yaml
type: custom:energy-bill-card
entity: sensor.rachunek_za_prad_prognoza_rachunku   # opcjonalnie, inaczej pierwsza znaleziona
history_count: 12
show_breakdown: true
show_zones: true
show_sales: true
show_history: true
```

Co pokazuje:

- **Na górze kwota rachunku**: prognoza na cały okres albo „dotychczas” (przełącznik) z paskiem postępu okresu.
- **Pod nią** zużycie z sieci, bilans PV (zysk lub strata, ze znacznikiem) oraz depozyt albo magazyn energii.
- **Rozbicie rachunku**: energia, dystrybucja, opłaty stałe, kwota pokryta z depozytu i suma do zapłaty.
- **Pobór w przedziałach cenowych.**
- **Sprzedaż na RCE** (net-billing): Twoja średnia cena sprzedaży obok średniej ceny w okresie, zysk z trafienia w drogie godziny i trzy najlepsze godziny sprzedaży.
- **Historię rachunków**: słupki okresów, prognoza bieżącego okresu jako kreskowany słupek, kropka przy okresach z zyskiem. Po najechaniu widać szczegóły, a kliknięcie otwiera dany okres. Strzałkami przechodzisz między okresami.
- Przycisk **Odczyt** otwiera okno do wpisania daty odczytu licznika (patrz niżej).
- Wygląd glassmorphism dopasowany do jasnego i ciemnego motywu HA. Animacje wyłączają się przy `prefers-reduced-motion`.

### Mała karta

`custom:energy-bill-mini-card` to jeden wiersz wielkości zwykłego kafelka: prognoza („≈ 408 zł”) i ile wyszło dotychczas („teraz 315 zł”). Wygląd bierze z motywu dashboardu, więc pasuje między inne kafelki. Kliknięcie otwiera szczegóły sensora prognozy.

```yaml
type: custom:energy-bill-mini-card
entity: sensor.rachunek_za_prad_prognoza_rachunku   # opcjonalnie
name: Prąd                                          # opcjonalnie
icon: mdi:flash                                     # opcjonalnie
details: true                                       # więcej informacji, patrz niżej
popup: true                                         # kliknięcie: pełna karta w oknie (domyślnie)
```

Kliknięcie w małą kartę otwiera okno z pełną kartą Energy Bill: prognozą, rozbiciem, strefami, sprzedażą na RCE, historią i przyciskiem odczytu. Okno zamyka krzyżyk, klawisz Esc albo kliknięcie w tło. `popup: false` przywraca zwykłe okno szczegółów encji, a `popup_card:` przekazuje ustawienia pełnej karcie w oknie, np. `popup_card: {history_count: 6, show_zones: false}`.

Z `details: true` karta zajmuje dwa rzędy kafelków na pełną szerokość. Pokazuje okres i dzień okresu, dużą prognozę z prawdopodobnym zakresem, pasek postępu okresu, kwotę dotychczas, pobór w kWh oraz aktualną strefę z ceną zakupu.

## Konfiguracja

1. **Liczniki.** Integracja podpowiada je sama: najpierw z ustawień Energy Dashboard, potem po nazwach. Liczniki z bilansowaniem faz (`balanced`) mają pierwszeństwo, bo tak liczy licznik operatora. Jako porównawczy integracja proponuje najpierw dane z eLicznika TAURON (statystyki `tauron_amiplus:…_netto` i `…_netto_oze` z integracji Tauron AMIplus), a gdy ich nie ma, licznik z innego urządzenia, np. falownika. Pole porównawcze przyjmuje dowolną encję albo statystykę.
2. **Umowa i opłaty stałe.** System rozliczeń, **dzień rozpoczęcia okresu** (np. 16), długość okresu (1, 2, 6 lub 12 miesięcy), **data rozpoczęcia taryfy/umowy**, ceny netto lub brutto, opłaty stałe na miesiąc, opcjonalne opłaty za kWh wspólne dla wszystkich przedziałów i saldo na start. Okres przecięty datą rozpoczęcia umowy jest liczony od tej daty, a opłaty stałe proporcjonalnie do liczby dni, tak jak na fakturze (np. „0,7 mc” za 10–30.11).
3. **Rozliczenie energii oddanej**: RCE albo RCEm, współczynnik depozytu, ujemne ceny, limit zwrotu, opcjonalnie własny sensor RCE i oficjalne wartości RCEm. W net-meteringu zamiast tego współczynnik opustu.
4. **Przedziały cenowe.** Dodajesz je, edytujesz i usuwasz z menu. Każdy przedział ma:
   - nazwę,
   - cenę energii i dystrybucję zmienną (zł/kWh),
   - **miesiące** (np. październik–marzec dla sezonu zimowego),
   - **dni**: wszystkie, robocze (pn–pt bez świąt) albo wolne (soboty, niedziele, święta, w tym Wigilia),
   - **godziny**, np. `7-13`, `16-21` albo `22-6`. Puste pole oznacza całą dobę.

   Gdy przedziały się nakładają, **wygrywa węższy**. Wystarczy więc jeden przedział „Pozostałe” na cały rok i całą dobę, a szczyty dodajesz osobno. Przed zapisem integracja sprawdza, czy każda godzina roku należy do jakiegoś przedziału, i pokazuje, czego brakuje (np. „X–III, dni wolne: 0-24”).

   Przykład taryfy trójstrefowej z sezonami:

   | Przedział | Miesiące | Dni | Godziny |
   |---|---|---|---|
   | Szczyt przedpołudniowy | cały rok | robocze | 7-13 |
   | Szczyt popołudniowy zima | X–III | robocze | 16-21 |
   | Szczyt popołudniowy lato | IV–IX | robocze | 19-22 |
   | Pozostałe | cały rok | wszystkie | (puste) |

   Jeśli w weekendy obowiązuje inna cena, dodaj przedział z dniami „wolne”.

### Daty odczytów licznika

Regularny zakres (dzień rozliczeniowy i długość okresu) ustawiasz raz. Gdy operator odczyta licznik w inny dzień, np. 14. zamiast 16., dopisz datę odczytu. Zrobisz to przyciskiem **Odczyt** na karcie albo usługą:

```yaml
action: energy_bill.add_reading
data:
  date: "2026-11-14"
  # config_entry_id: ...   # tylko gdy masz kilka konfiguracji
```

- Data odczytu to **pierwszy dzień nowego okresu**. Regularna granica w pobliżu (do 15 dni) jest pomijana, więc odczyt 14.11 daje okresy 16.10–13.11 i 14.11–15.12, a dalej znowu co 16.
- Możesz wpisać też planowany odczyt z przyszłości: bieżący okres i prognoza skończą się wtedy w tym dniu.
- Pomyłkę usuniesz w tym samym oknie (ikona kosza) albo usługą `energy_bill.remove_reading`.
- Odczyty są zapisywane osobno od konfiguracji, więc ich dodanie nie przeładowuje integracji.

<img src="docs/reading-dialog.png" alt="Okno dodawania daty odczytu" width="49%">

Wszystko zmienisz później w opcjach integracji (menu: Liczniki / Umowa / Rozliczenie / Przedziały / Zapisz).

## Jak liczona jest prognoza

1. Godziny, które już minęły i mają dane z licznika, liczą się tak, jak zmierzono.
2. Każda godzina okresu **bez danych** (reszta okresu i luki, np. przerwa w pracy HA) dostaje **typową wartość dla tej godziny doby**. Jest to średnia z ostatnich 14 dni, liczona osobno dla dni roboczych i wolnych, także z danych sprzed początku okresu.
3. Szacowane godziny trafiają do przedziałów cenowych według kalendarza, tak jak prawdziwe. Weekendy, święta, szczyty i sezony liczą się więc same.
4. Szacowana energia oddana jest wyceniana po RCE, jeśli PSE już ją opublikowało (dziś, jutro), a dalej po średniej cenie, jaką faktycznie uzyskałeś w tych 14 dniach.
5. Opłaty stałe są liczone za cały okres, a całość przechodzi przez normalne rozliczenie (VAT, depozyt lub magazyn).

**Zakres („prawdopodobnie 618–694 zł”).** Prognoza to średni scenariusz. Zakres powstaje z 200 symulacji reszty okresu: za każdy brakujący dzień wstawiany jest **prawdziwy, losowo wybrany dzień z ostatnich 14 dni** tego samego rodzaju (roboczy albo wolny). Każda symulacja przechodzi pełne rozliczenie, a zakres obejmuje 8 na 10 wyników (10. i 90. percentyl). Losowanie jest powtarzalne, więc liczby nie skaczą przy odświeżaniu. Gdy Twoje dni są do siebie podobne, zakres jest wąski.

**Prognoza PV (opcjonalnie).** W kroku „Prognoza PV” wskaż licznik produkcji paneli (np. dzienna produkcja falownika) i integrację z prognozą produkcji: Forecast.Solar, Solcast albo Open-Meteo Solar Forecast. Odczytuję ją tym samym mechanizmem co Energy Dashboard. Z ostatnich 14 dni integracja uczy się:
- jaka część produkcji trafia do sieci: oddanie w dniach objętych prognozą = prognoza × ten udział,
- o ile każda dodatkowa kWh produkcji obniża pobór, porównując dni słoneczne z pochmurnymi tego samego rodzaju. Gdy dni za mało się różnią, pobór zostaje bez korekty.

Poza horyzontem prognozy (zwykle 2–7 dni) liczy się zwykły profil.

Gdy w ostatnich 14 dniach nie ma choćby doby danych, prognoza skaluje zmierzone zużycie proporcjonalnie do liczby godzin z danymi. Karta pokazuje pod paskiem postępu, ile kWh prognozy to szacunek i z ilu dni.

## Ograniczenia

- **Sprawdź swój licznik z eLicznikiem.** Przekładniki falowników (np. Deye) potrafią mylić się przy małym przepływie i dużym prądzie biernym, bo falownik reguluje sieć „na zero” według własnego pomiaru. W jednej instalacji Deye zaniżał pobór o 13% względem licznika TAURON, a licznik Zamel MEW-01 z bilansowaniem faz i godzin trafiał w oddanie co do 0,01 kWh, a w pobór z dokładnością do 3%. Porównaj kilka dni w eLiczniku z sensorem „Rozbieżność liczników”, zanim zaufasz prognozie.

- **Prognoza nie widzi trendu sezonowego** poza horyzontem prognozy PV. Przy szybkich zmianach (jesienią rośnie zużycie) 14 dni wstecz lekko się spóźnia. Zakres pokazuje zmienność dni, nie pomyłkę samego trendu.

- **Licznik w HA ≠ licznik operatora.** Najbliżej faktury jest licznik z bilansowaniem wektorowym faz na przyłączu. Falownik potrafi mierzyć inaczej, stąd licznik porównawczy.
- **Rozdzielczość godzinowa.** Energia oddana w danej godzinie jest wyceniana średnią z czterech kwadransów RCE. Granice przedziałów najlepiej ustawiać na pełnych godzinach, bo w takiej rozdzielczości trafiają dane z recordera.
- **RCEm do czasu publikacji jest szacunkiem.** PSE publikuje oficjalną RCEm około 11. dnia następnego miesiąca i tylko na stronie (nie ma jej w API). Do tego czasu integracja liczy RCE ważoną kwadratem krajowej generacji PV z raportu PSE (his-wlk-cal), bo RCEm to RCE ważona energią oddaną przez prosumentów. Dla czerwca–października 2026 szacunek mieścił się w ok. 3% od wartości oficjalnych (zwykła średnia była wyższa nawet o 70%). Oficjalne wartości wpisz w opcjach, w kroku „Rozliczenie energii oddanej”, pole „Oficjalne RCEm”, np. `2026-10: 439,78` (zł/MWh, jeden miesiąc w linii). Wpisana wartość zastępuje szacunek.
- To symulacja: kolejność zaliczania depozytu, zaokrąglenia i korekty prognoz sprzedawcy mogą się nieco różnić od faktury.

## English summary

Energy Bill simulates your electricity bill for the operator's billing period (e.g. 16th to 16th), not calendar months. It reads grid import/export meters from Home Assistant's long-term statistics, prices every hour by price zones you define yourself (months, working/free days, hours; no tariff data is bundled) and settles exports under Polish net-billing (RCE/RCEm deposit, ×1.23, 12-month validity) or net-metering (0.8/0.7 bank). It forecasts the current bill, keeps per-period history, can compare two meters, and ships a glassmorphism Lovelace card.

## Licencja / License

GNU General Public License v3.0, zob. [LICENSE](LICENSE).
