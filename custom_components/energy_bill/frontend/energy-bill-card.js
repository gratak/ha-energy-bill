/*
 * Energy Bill card: the bill for the operator's billing period, in glass.
 *
 * Data comes from the energy_bill.get_bills service (all periods, forecast,
 * meter comparison); the forecast sensor only tells the card which config
 * entry to read and when the data changed.
 */

const CARD_VERSION = "0.8.1";

const I18N = {
  pl: {
    title: "Rachunek za prąd",
    forecast: "Prognoza rachunku",
    so_far: "Do zapłaty dotychczas",
    closed: "Rachunek za okres",
    tab_forecast: "Prognoza",
    tab_so_far: "Dotychczas",
    current: "bieżący okres",
    day_of: (d, n) => `dzień ${d} z ${n}`,
    so_far_short: "dotychczas",
    usage: "Zużycie z sieci",
    exported: (v) => `oddano ${v}`,
    profit: "Zysk",
    loss: "Strata",
    balance: "Bilans PV",
    balance_hint: "wartość oddanej energii minus koszt energii z sieci",
    export_value: (v) => `za oddaną ${v}`,
    offset_value: (v) => `rozliczono ${v}`,
    deposit: "Depozyt",
    bank: "Magazyn energii",
    avg_price: "Średnia cena",
    deposit_used: (v) => `użyto ${v}`,
    deposit_added: (v) => `wpłynęło ${v}`,
    breakdown: "Na co idą pieniądze",
    energy: "Energia",
    distribution: "Dystrybucja",
    fixed: "Opłaty stałe",
    deposit_minus: "Pokryte z depozytu",
    offset_minus: "Rozliczone z magazynu",
    to_pay: "Do zapłaty",
    zones: "Pobór w strefach",
    history: "Historia rachunków",
    history_hint: "Kliknij słupek, żeby zobaczyć okres",
    forecast_bar: "prognoza",
    profit_dot: "okres z zyskiem",
    compare: (d, p) => `Licznik porównawczy: ${d} (${p})`,
    compare_until: (d) => `dane do ${d}`,
    loading: "Ładowanie rachunku…",
    no_entity: "Wskaż sensor „Prognoza rachunku” z integracji Energy Bill.",
    error: "Nie udało się pobrać rachunków",
    schemes: { net_billing: "Net-billing", net_metering: "Net-metering", none: "Bez PV" },
    prev: "Poprzedni okres",
    next: "Następny okres",
    unpriced: (v) => `${v} bez ceny RCE`,
    refund: (v) => `zwrot ${v}`,
    estimate_profile: (kwh, days) => `w tym ${kwh} szacowane z typowego dnia roboczego i wolnego (ostatnie ${days} dni)`,
    estimate_linear: (kwh) => `w tym ${kwh} szacowane proporcjonalnie do dotychczasowego zużycia`,
    range: (lo, hi) => `prawdopodobnie ${lo} – ${hi}`,
    range_hint: "8 na 10 symulacji z prawdziwymi dniami z ostatnich 2 tygodni mieści się w tym zakresie",
    pv_note: (kwh, days) => `z prognozą PV: ${kwh} na ${days}`,
    days_word: (n) => (n === 1 ? "1 dzień" : `${n} dni`),
    reading_btn: "Odczyt",
    reading_title: "Odczyt licznika",
    reading_desc: "Podaj dzień, w którym operator odczytał licznik. Od tego dnia zaczyna się nowy okres rozliczeniowy, a regularny termin w pobliżu zostanie pominięty.",
    reading_date: "Data odczytu",
    reading_preview: (d) => `Nowy okres od ${d}`,
    reading_saved: "Zapisane odczyty",
    reading_none: "Brak zapisanych odczytów: okresy liczą się według regularnego zakresu.",
    reading_remove: (d) => `Usuń odczyt z ${d}`,
    cancel: "Anuluj",
    save: "Zapisz",
    close: "Zamknij",
    reading_exists: "Ten odczyt jest już zapisany.",
    sales: "Sprzedaż na RCE",
    sold: (v) => `oddano ${v}`,
    sale_avg: "Twoja średnia cena",
    rce_avg: "Średnia cena w okresie",
    sales_hint: "Ceny z mnożnikiem depozytu (np. ×1,23), średnia ze wszystkich godzin okresu",
    sale_gain: (v) => `${v} więcej niż przy sprzedaży po średniej cenie`,
    sale_loss: (v) => `${v} mniej niż przy sprzedaży po średniej cenie`,
    best_hours: "Najlepsze godziny",
  },
  en: {
    title: "Electricity bill",
    forecast: "Bill forecast",
    so_far: "To pay so far",
    closed: "Bill for",
    tab_forecast: "Forecast",
    tab_so_far: "So far",
    current: "current period",
    day_of: (d, n) => `day ${d} of ${n}`,
    so_far_short: "so far",
    usage: "Grid usage",
    exported: (v) => `exported ${v}`,
    profit: "Profit",
    loss: "Loss",
    balance: "PV balance",
    balance_hint: "exported energy value minus grid energy cost",
    export_value: (v) => `exports ${v}`,
    offset_value: (v) => `offset ${v}`,
    deposit: "Deposit",
    bank: "Energy bank",
    avg_price: "Average price",
    deposit_used: (v) => `used ${v}`,
    deposit_added: (v) => `added ${v}`,
    breakdown: "Where the money goes",
    energy: "Energy",
    distribution: "Distribution",
    fixed: "Fixed charges",
    deposit_minus: "Paid from deposit",
    offset_minus: "Offset from bank",
    to_pay: "To pay",
    zones: "Usage by zone",
    history: "Bill history",
    history_hint: "Click a bar to open that period",
    forecast_bar: "forecast",
    profit_dot: "period with profit",
    compare: (d, p) => `Comparison meter: ${d} (${p})`,
    compare_until: (d) => `data until ${d}`,
    loading: "Loading the bill…",
    no_entity: "Pick the “Bill forecast” sensor of the Energy Bill integration.",
    error: "Could not load bills",
    schemes: { net_billing: "Net-billing", net_metering: "Net-metering", none: "No PV" },
    prev: "Previous period",
    next: "Next period",
    unpriced: (v) => `${v} without RCE price`,
    refund: (v) => `refund ${v}`,
    estimate_profile: (kwh, days) => `incl. ${kwh} estimated from a typical working day and day off (last ${days} days)`,
    estimate_linear: (kwh) => `incl. ${kwh} estimated in proportion to usage so far`,
    range: (lo, hi) => `likely ${lo} – ${hi}`,
    range_hint: "8 in 10 simulations using real days from the last 2 weeks fall in this range",
    pv_note: (kwh, days) => `with PV forecast: ${kwh} over ${days}`,
    days_word: (n) => (n === 1 ? "1 day" : `${n} days`),
    reading_btn: "Reading",
    reading_title: "Meter reading",
    reading_desc: "Enter the day the operator read the meter. A new billing period starts that day and a regular boundary nearby is skipped.",
    reading_date: "Reading date",
    reading_preview: (d) => `New period from ${d}`,
    reading_saved: "Saved readings",
    reading_none: "No saved readings: periods follow the regular range.",
    reading_remove: (d) => `Remove reading of ${d}`,
    cancel: "Cancel",
    save: "Save",
    close: "Close",
    reading_exists: "This reading is already saved.",
    sales: "RCE sales",
    sold: (v) => `exported ${v}`,
    sale_avg: "Your average price",
    rce_avg: "Period average price",
    sales_hint: "Prices include the deposit multiplier (e.g. ×1.23); the average covers every hour of the period",
    sale_gain: (v) => `${v} more than selling at the average price`,
    sale_loss: (v) => `${v} less than selling at the average price`,
    best_hours: "Best hours",
  },
};

/* Categorical slots in fixed order (validated palette), light / dark steps. */
const SERIES = {
  light: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
  dark: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"],
};

const STYLE = `
  :host { display: block; }
  ha-card {
    --eb-text: var(--primary-text-color, #191919);
    --eb-text-2: var(--secondary-text-color, #666);
    --eb-good: #0aac23;
    --eb-good-ink: #006c10;
    --eb-bad: #dc3c3d;
    --eb-glass: rgba(255, 255, 255, 0.5);
    --eb-glass-strong: rgba(255, 255, 255, 0.72);
    --eb-glass-border: rgba(255, 255, 255, 0.75);
    --eb-hairline: rgba(25, 25, 25, 0.08);
    --eb-track: rgba(25, 25, 25, 0.07);
    --eb-shadow: 0 10px 30px rgba(31, 52, 92, 0.12), inset 0 1px 0 rgba(255, 255, 255, 0.8);
    --eb-orb-1: rgba(37, 125, 224, 0.55);
    --eb-orb-2: rgba(106, 76, 226, 0.42);
    --eb-orb-3: rgba(0, 184, 148, 0.4);
    --eb-base: linear-gradient(160deg, #f4f7fd 0%, #eef1fb 55%, #f6f3fd 100%);
    display: block;
    position: relative;
    overflow: hidden;
    isolation: isolate;
    padding: 0;
    border-radius: var(--ha-card-border-radius, 20px);
    background: var(--eb-base);
    border: 1px solid var(--eb-glass-border);
    box-shadow: var(--eb-shadow);
    color: var(--eb-text);
    font-family: var(--paper-font-body1_-_font-family, inherit);
  }
  ha-card.dark {
    --eb-good-ink: #4cd964;
    --eb-bad: #ff6b6b;
    --eb-glass: rgba(255, 255, 255, 0.06);
    --eb-glass-strong: rgba(255, 255, 255, 0.09);
    --eb-glass-border: rgba(255, 255, 255, 0.12);
    --eb-hairline: rgba(255, 255, 255, 0.08);
    --eb-track: rgba(255, 255, 255, 0.08);
    --eb-shadow: 0 12px 36px rgba(0, 0, 0, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.06);
    --eb-orb-1: rgba(51, 140, 237, 0.5);
    --eb-orb-2: rgba(152, 135, 239, 0.38);
    --eb-orb-3: rgba(0, 168, 136, 0.34);
    --eb-base: linear-gradient(160deg, #10141f 0%, #141225 55%, #0e1a1c 100%);
  }
  .orbs { position: absolute; inset: 0; z-index: -1; pointer-events: none; overflow: hidden; }
  .orb { position: absolute; border-radius: 50%; filter: blur(46px); }
  .orb.o4 { width: 45%; aspect-ratio: 1; top: 48%; right: -18%; background: var(--eb-orb-1); opacity: .7; animation: drift2 30s ease-in-out infinite alternate-reverse; }
  .orb.o1 { width: 60%; aspect-ratio: 1; top: -22%; left: -14%; background: var(--eb-orb-1); animation: drift1 18s ease-in-out infinite alternate; }
  .orb.o2 { width: 55%; aspect-ratio: 1; top: 8%; right: -22%; background: var(--eb-orb-2); animation: drift2 22s ease-in-out infinite alternate; }
  .orb.o3 { width: 70%; aspect-ratio: 1; bottom: -35%; left: 15%; background: var(--eb-orb-3); animation: drift1 26s ease-in-out infinite alternate-reverse; }
  @keyframes drift1 { to { transform: translate(8%, 6%) scale(1.08); } }
  @keyframes drift2 { to { transform: translate(-10%, 8%) scale(0.94); } }
  @media (prefers-reduced-motion: reduce) { .orb { animation: none; } }

  /* minmax(0, 1fr): a wide row (e.g. with enlarged system fonts) must not widen the whole card */
  .wrap { padding: 18px 18px 16px; display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; }
  .glass {
    background: var(--eb-glass);
    border: 1px solid var(--eb-glass-border);
    border-radius: 16px;
    backdrop-filter: blur(18px) saturate(150%);
    -webkit-backdrop-filter: blur(18px) saturate(150%);
  }

  .head { display: flex; align-items: center; gap: 10px; min-width: 0; }
  .logo {
    width: 34px; height: 34px; border-radius: 11px; flex: none;
    display: grid; place-items: center;
    background: linear-gradient(135deg, #257de0, #6a4ce2);
    color: #fff; box-shadow: 0 4px 14px rgba(37, 125, 224, 0.35);
  }
  .logo svg { width: 20px; height: 20px; }
  .titles { min-width: 0; flex: 1; }
  .title { font-size: 15px; font-weight: 600; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .chip {
    font-size: 11px; font-weight: 600; letter-spacing: 0.02em; padding: 4px 9px; border-radius: 999px;
    background: var(--eb-glass-strong); border: 1px solid var(--eb-glass-border); color: var(--eb-text-2); white-space: nowrap; flex: none;
  }

  .nav { display: flex; align-items: center; gap: 6px; }
  .nav .label { flex: 1; min-width: 0; text-align: center; font-size: 13px; color: var(--eb-text-2); font-variant-numeric: tabular-nums; }
  .nav .label b { color: var(--eb-text); font-weight: 600; }
  .icon-btn {
    width: 30px; height: 30px; border-radius: 10px; display: grid; place-items: center; cursor: pointer; flex: none;
    background: var(--eb-glass); border: 1px solid var(--eb-glass-border); color: var(--eb-text);
    padding: 0; font: inherit;
  }
  .icon-btn:disabled { opacity: 0.35; cursor: default; }
  .icon-btn svg { width: 16px; height: 16px; }
  button:focus-visible { outline: 2px solid #257de0; outline-offset: 2px; }

  .hero { padding: 18px 18px 16px; text-align: center; position: relative; }
  .seg {
    display: inline-flex; padding: 3px; gap: 2px; border-radius: 999px; margin-bottom: 10px;
    background: var(--eb-track);
  }
  .seg button {
    border: 0; background: transparent; color: var(--eb-text-2); font: inherit; font-size: 12px; font-weight: 600;
    padding: 5px 12px; border-radius: 999px; cursor: pointer;
  }
  .seg button[aria-pressed="true"] { background: var(--eb-glass-strong); color: var(--eb-text); box-shadow: 0 1px 4px rgba(0,0,0,0.08); }
  .hero .k { font-size: 13px; color: var(--eb-text-2); }
  .amount { font-size: clamp(40px, 11vw, 54px); font-weight: 650; letter-spacing: -0.02em; line-height: 1.08; margin: 4px 0 2px; }
  .amount .cur { font-size: 0.45em; font-weight: 600; color: var(--eb-text-2); margin-left: 4px; letter-spacing: 0; }
  .hero .sub { font-size: 12.5px; color: var(--eb-text-2); }
  .progress { margin: 14px auto 0; max-width: 340px; }
  .range {
    display: inline-block; margin: 2px 0 6px; padding: 3px 10px; border-radius: 999px; font-size: 12.5px; font-weight: 600;
    background: var(--eb-track); color: var(--eb-text); font-variant-numeric: tabular-nums;
  }
  .hero .note { font-size: 11.5px; color: var(--eb-text-2); margin: 8px auto 0; max-width: 340px; line-height: 1.35; }
  .bar { height: 6px; border-radius: 999px; background: var(--eb-track); overflow: hidden; }
  .bar > span { display: block; height: 100%; border-radius: 999px; background: linear-gradient(90deg, #257de0, #6a4ce2); }

  .tiles { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
  .tile { padding: 12px 12px 11px; min-width: 0; }
  .tile .k { font-size: 11.5px; color: var(--eb-text-2); display: flex; align-items: center; gap: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tile .v { font-size: 19px; font-weight: 650; margin-top: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tile .v small { font-size: 12px; font-weight: 600; color: var(--eb-text-2); margin-left: 2px; }
  .tile .s { font-size: 11.5px; color: var(--eb-text-2); margin-top: 2px; line-height: 1.3; }
  .status { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; font-weight: 650; padding: 2px 7px; border-radius: 999px; margin-top: 6px; }
  .status svg { width: 12px; height: 12px; }
  .status.good { color: var(--eb-good-ink); background: rgba(10, 172, 35, 0.14); }
  .status.bad { color: var(--eb-bad); background: rgba(220, 60, 61, 0.13); }
  .tile.profit { position: relative; }

  .section { padding: 14px 14px 12px; }
  .section h3 { margin: 0 0 10px; font-size: 13px; font-weight: 600; display: flex; justify-content: space-between; gap: 8px; }
  .section h3 span { font-weight: 500; color: var(--eb-text-2); font-size: 11.5px; }

  .stack { display: flex; height: 12px; gap: 2px; border-radius: 6px; overflow: hidden; background: var(--eb-track); }
  .stack > div { height: 100%; min-width: 3px; cursor: default; transition: filter .15s; }
  .stack > div:first-child { border-radius: 6px 0 0 6px; }
  .stack > div:last-child { border-radius: 0 6px 6px 0; }
  .stack > div:only-child { border-radius: 6px; }
  .stack > div:hover { filter: brightness(1.12); }
  .legend { display: grid; grid-template-columns: minmax(0, 1fr); gap: 6px; margin-top: 11px; }
  .row { display: flex; align-items: center; gap: 8px; font-size: 12.5px; }
  .row .sw { width: 10px; height: 10px; border-radius: 3px; flex: none; }
  .row .n { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .row .pct { color: var(--eb-text-2); font-variant-numeric: tabular-nums; width: 42px; text-align: right; }
  .row .val { font-variant-numeric: tabular-nums; font-weight: 600; text-align: right; min-width: 82px; }
  .row.minus .val { color: var(--eb-good-ink); }
  .row.total { border-top: 1px solid var(--eb-hairline); padding-top: 7px; margin-top: 2px; font-weight: 650; }
  .row.total .val { font-weight: 700; }
  .row .sw.hollow { background: transparent !important; border: 2px dashed var(--eb-good); box-sizing: border-box; }

  .cmp { display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; }
  .cmp .r { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 3px 10px; align-items: center; font-size: 12.5px; }
  .cmp .r .n { color: var(--eb-text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .cmp .r .val { font-weight: 650; font-variant-numeric: tabular-nums; }
  .cmp .track { grid-column: 1 / -1; height: 8px; border-radius: 999px; background: var(--eb-track); overflow: hidden; }
  .cmp .track > span { display: block; height: 100%; border-radius: 999px; min-width: 4px; }
  .best { display: grid; grid-template-columns: minmax(0, 1fr); gap: 5px; margin-top: 10px; }
  .best h4 { margin: 0; font-size: 12px; font-weight: 600; color: var(--eb-text-2); }
  .best .row .n { font-variant-numeric: tabular-nums; }
  .best .row .pct { width: auto; min-width: 92px; }
  .chart { position: relative; }
  .chart svg { display: block; width: 100%; height: auto; overflow: visible; }
  .chart .gridline { stroke: var(--eb-hairline); stroke-width: 1; }
  .chart .tick { fill: var(--eb-text-2); font-size: 10px; font-variant-numeric: tabular-nums; }
  .chart .hit { fill: transparent; cursor: pointer; }
  .chart .col:hover .b, .chart .col:focus .b { filter: brightness(1.12); }
  .chart .col:focus { outline: none; }
  .chart .col.sel .xl { font-weight: 700; fill: var(--eb-text); }
  .chart .dot { stroke-width: 2; }
  .keys { display: flex; gap: 14px; justify-content: center; margin-top: 6px; font-size: 11px; color: var(--eb-text-2); }
  .keys span { display: inline-flex; align-items: center; gap: 5px; }
  .k-fc { width: 10px; height: 10px; border-radius: 2px; border: 1.5px dashed var(--c); background: repeating-linear-gradient(45deg, transparent 0 2px, var(--c) 2px 3px); opacity: .8; }
  .k-dot { width: 7px; height: 7px; border-radius: 50%; background: #0aac23; }

  .tip {
    position: absolute; z-index: 5; pointer-events: none; min-width: 150px; max-width: 220px;
    padding: 9px 11px; border-radius: 12px; font-size: 12px; line-height: 1.45;
    background: var(--eb-glass-strong); border: 1px solid var(--eb-glass-border);
    backdrop-filter: blur(20px) saturate(160%); -webkit-backdrop-filter: blur(20px) saturate(160%);
    box-shadow: 0 8px 24px rgba(0,0,0,0.16); color: var(--eb-text);
    opacity: 0; transform: translateY(4px); transition: opacity .12s, transform .12s;
  }
  ha-card.dark .tip { background: rgba(28, 30, 42, 0.86); }
  .tip.on { opacity: 1; transform: none; }
  .tip b { font-weight: 650; }
  .tip .tr { display: flex; justify-content: space-between; gap: 12px; }
  .tip .tr span:last-child { font-variant-numeric: tabular-nums; font-weight: 600; }

  .pill {
    display: inline-flex; align-items: center; gap: 6px; height: 30px; padding: 0 11px 0 9px; border-radius: 999px; cursor: pointer; flex: none;
    background: var(--eb-glass-strong); border: 1px solid var(--eb-glass-border); color: var(--eb-text); font: inherit; font-size: 12px; font-weight: 600;
  }
  .pill svg { width: 16px; height: 16px; }
  @container (max-width: 380px) { .pill span { display: none; } .pill { padding: 0 7px; } }

  dialog {
    width: min(380px, calc(100vw - 32px)); padding: 0; border: 1px solid var(--eb-glass-border); border-radius: 22px;
    color: var(--eb-text); background: var(--eb-dialog-bg, rgba(248, 250, 255, 0.82));
    backdrop-filter: blur(24px) saturate(160%); -webkit-backdrop-filter: blur(24px) saturate(160%);
    box-shadow: 0 24px 60px rgba(15, 25, 50, 0.28); overflow: hidden;
  }
  ha-card.dark dialog { --eb-dialog-bg: rgba(26, 28, 40, 0.86); box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55); }
  dialog::backdrop { background: rgba(10, 14, 28, 0.35); backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px); }
  dialog[open] { animation: pop .16s ease-out; }
  @keyframes pop { from { opacity: 0; transform: translateY(8px) scale(.98); } }
  @media (prefers-reduced-motion: reduce) { dialog[open] { animation: none; } }
  .dlg { position: relative; padding: 20px 20px 18px; display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; isolation: isolate; }
  .dlg .orbs .orb { filter: blur(40px); }
  .dlg-head { display: flex; align-items: center; gap: 10px; }
  .dlg-head h2 { margin: 0; font-size: 17px; font-weight: 650; flex: 1; }
  .dlg p { margin: 0; font-size: 13px; line-height: 1.45; color: var(--eb-text-2); }
  .field { display: grid; grid-template-columns: minmax(0, 1fr); gap: 6px; }
  .field label { font-size: 12px; font-weight: 600; color: var(--eb-text-2); }
  .field input {
    font: inherit; font-size: 15px; padding: 10px 12px; border-radius: 12px; color: var(--eb-text);
    background: var(--eb-glass-strong); border: 1px solid var(--eb-glass-border); color-scheme: light;
  }
  ha-card.dark .field input { color-scheme: dark; }
  .field input:focus { outline: 2px solid #257de0; outline-offset: 1px; }
  .preview { font-size: 12.5px; font-weight: 600; color: var(--eb-text); min-height: 1em; }
  .err { font-size: 12.5px; color: var(--eb-bad); }
  .err:empty { display: none; }
  .saved { display: grid; grid-template-columns: minmax(0, 1fr); gap: 6px; }
  .saved h4 { margin: 0; font-size: 12px; font-weight: 600; color: var(--eb-text-2); }
  .saved ul { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 6px; max-height: 168px; overflow: auto; }
  .saved li {
    display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 7px 8px 7px 12px; border-radius: 12px;
    background: var(--eb-glass); border: 1px solid var(--eb-glass-border); font-size: 13.5px; font-variant-numeric: tabular-nums;
  }
  .saved .none { font-size: 12.5px; color: var(--eb-text-2); }
  .actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 2px; }
  .btn { font: inherit; font-size: 13px; font-weight: 600; padding: 9px 16px; border-radius: 12px; cursor: pointer; border: 1px solid var(--eb-glass-border); background: var(--eb-glass-strong); color: var(--eb-text); }
  .btn.primary { border-color: transparent; color: #fff; background: linear-gradient(135deg, #257de0, #6a4ce2); box-shadow: 0 6px 16px rgba(37, 125, 224, 0.35); }
  .btn:disabled { opacity: .55; cursor: default; }

  .foot { font-size: 11.5px; color: var(--eb-text-2); text-align: center; }
  .msg { padding: 28px 18px; text-align: center; color: var(--eb-text-2); font-size: 13px; }
  .skeleton { height: 54px; width: 60%; margin: 8px auto; border-radius: 12px; background: var(--eb-track); animation: pulse 1.4s ease-in-out infinite; }
  @keyframes pulse { 50% { opacity: .45; } }

  @container (max-width: 460px) {
    .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .tile.wide { grid-column: span 2; }
  }
  .cq { container-type: inline-size; }
`;

const ICONS = {
  calendar: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M8 3v4M16 3v4M3.5 10h17M12 13v4M10 15h4"/></svg>',
  close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>',
  trash: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M9 7V4.5h6V7M6.5 7l1 12.5h9l1-12.5"/></svg>',
  bolt: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M13 2 4.5 13.2c-.4.5 0 1.3.6 1.3H11l-1 7.5 8.5-11.2c.4-.5 0-1.3-.6-1.3H12l1-7.5Z"/></svg>',
  left: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m15 18-6-6 6-6"/></svg>',
  right: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 18 6-6-6-6"/></svg>',
  up: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="m6 15 6-6 6 6"/></svg>',
  down: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>',
};

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class EnergyBillCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = null;
    this._error = null;
    this._selected = null; // period key; null = current
    this._view = "forecast";
    this._lastStamp = null;
    this._fetching = null;
  }

  static getConfigElement() {
    return document.createElement("energy-bill-card-editor");
  }

  static getStubConfig(hass) {
    return { entity: EnergyBillCard.findEntity(hass) || "" };
  }

  static findEntity(hass) {
    if (!hass) return null;
    return Object.keys(hass.states).find((id) => {
      const a = hass.states[id].attributes || {};
      return id.startsWith("sensor.") && a.entry_id && "so_far" in a;
    });
  }

  setConfig(config) {
    this._config = { history_count: 12, show_breakdown: true, show_zones: true, show_sales: true, show_history: true, ...config };
    this._render();
  }

  getCardSize() {
    return 9;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  set hass(hass) {
    this._hass = hass;
    const entity = this._entityId();
    const state = entity && hass.states[entity];
    const dark = !!(hass.themes && hass.themes.darkMode);
    const themeChanged = dark !== this._dark;
    this._dark = dark;
    if (state) {
      const stamp = state.last_updated;
      if (stamp !== this._lastStamp) {
        this._lastStamp = stamp;
        this._fetch();
      }
    }
    if (themeChanged || !this.shadowRoot.firstChild) this._render();
  }

  connectedCallback() {
    this._timer = setInterval(() => this._fetch(), 10 * 60 * 1000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  get _t() {
    const lang = (this._hass && (this._hass.locale?.language || this._hass.language)) || "pl";
    return I18N[lang.startsWith("pl") ? "pl" : "en"];
  }

  _entityId() {
    return (this._config && this._config.entity) || EnergyBillCard.findEntity(this._hass);
  }

  async _fetch() {
    const hass = this._hass;
    const entity = this._entityId();
    if (!hass || !entity || !hass.states[entity]) return;
    if (this._fetching) {
      // Fetch again once the running request is done, so no change is missed.
      this._refetch = true;
      return this._fetching;
    }
    const entryId = hass.states[entity].attributes.entry_id;
    let done;
    this._fetching = new Promise((resolve) => (done = resolve));
    try {
      const res = await hass.callWS({
        type: "call_service",
        domain: "energy_bill",
        service: "get_bills",
        service_data: entryId ? { config_entry_id: entryId } : {},
        return_response: true,
      });
      const resp = res.response || {};
      this._data = resp[entryId] || Object.values(resp)[0] || null;
      this._error = null;
    } catch (err) {
      this._error = err && err.message ? err.message : String(err);
    } finally {
      this._fetching = null;
      done();
    }
    this._render();
    // An open dialog is not re-rendered; refresh its list of readings instead.
    if (this._dialogOpen) this._fillDialog();
    if (this._refetch) {
      this._refetch = false;
      await this._fetch();
    }
  }

  /* -- formatting ------------------------------------------------------ */

  _locale() {
    return (this._hass && (this._hass.locale?.language || this._hass.language)) || "pl";
  }

  _num(v, digits = 2) {
    return new Intl.NumberFormat(this._locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(v || 0);
  }

  _money(v, signed = false) {
    const s = this._num(Math.abs(v), 2) + " zł";
    if (!signed) return (v < 0 ? "−" : "") + s;
    return (v > 0.004 ? "+" : v < -0.004 ? "−" : "") + s;
  }

  _kwh(v) {
    return this._num(v, v >= 100 ? 0 : 1) + " kWh";
  }

  _short(iso) {
    const [y, m, d] = iso.split("-").map(Number);
    return `${String(d).padStart(2, "0")}.${String(m).padStart(2, "0")}`;
  }

  _monthLabel(bill) {
    const [y, m] = bill.start.split("-").map(Number);
    const name = new Intl.DateTimeFormat(this._locale(), { month: "short" }).format(new Date(y, m - 1, 15));
    return name.replace(".", "");
  }

  /* -- view model -------------------------------------------------------- */

  _bills() {
    return (this._data && this._data.bills) || [];
  }

  _current() {
    const bills = this._bills();
    const last = bills[bills.length - 1];
    return last && !last.complete ? last : null;
  }

  _shown() {
    const bills = this._bills();
    if (this._selected) {
      const found = bills.find((b) => b.period === this._selected);
      if (found) return { bill: found, current: !found.complete };
    }
    const cur = this._current();
    if (cur) {
      const useForecast = this._view === "forecast" && this._data.forecast;
      return { bill: useForecast ? this._data.forecast : cur, soFar: cur, current: true, forecast: !!useForecast };
    }
    return bills.length ? { bill: bills[bills.length - 1], current: false } : null;
  }

  /* -- rendering --------------------------------------------------------- */

  _render() {
    if (!this._config) return;
    if (this._dialogOpen) {
      // Re-rendering would destroy the open dialog; render once it closes.
      this._pendingRender = true;
      return;
    }
    const t = this._t;
    const root = this.shadowRoot;
    const dark = this._dark;
    let body;
    if (!this._entityId()) body = `<div class="msg">${esc(t.no_entity)}</div>`;
    else if (this._error && !this._data) body = `<div class="msg">${esc(t.error)}: ${esc(this._error)}</div>`;
    else if (!this._data) body = `<div class="wrap"><div class="skeleton"></div><div class="msg" style="padding:6px">${esc(t.loading)}</div></div>`;
    else body = this._body();

    root.innerHTML = `
      <style>${STYLE}</style>
      <ha-card class="${dark ? "dark" : ""}">
        <div class="orbs" aria-hidden="true"><div class="orb o1"></div><div class="orb o2"></div><div class="orb o3"></div><div class="orb o4"></div></div>
        <div class="cq">${body}</div>
        <div class="tip" role="tooltip"></div>
        <dialog aria-labelledby="eb-dlg-title"></dialog>
      </ha-card>`;
    this._wire();
  }

  _body() {
    const t = this._t;
    const data = this._data;
    const shown = this._shown();
    const scheme = data.scheme || "net_billing";
    const title = this._config.title || data.title || t.title;
    const head = `
      <div class="head">
        <div class="logo" aria-hidden="true">${ICONS.bolt}</div>
        <div class="titles"><div class="title">${esc(title)}</div></div>
        <div class="chip">${esc(t.schemes[scheme] || scheme)}</div>
        <button class="pill" data-reading aria-haspopup="dialog" title="${esc(t.reading_title)}">${ICONS.calendar}<span>${esc(t.reading_btn)}</span></button>
      </div>`;
    if (!shown) return `<div class="wrap">${head}<div class="msg">${esc(t.loading)}</div></div>`;
    return `<div class="wrap">
      ${head}
      ${this._nav(shown)}
      ${this._hero(shown)}
      ${this._tiles(shown, scheme)}
      ${this._config.show_breakdown ? this._breakdown(shown, scheme) : ""}
      ${this._config.show_zones ? this._zones(shown) : ""}
      ${this._config.show_sales !== false && scheme === "net_billing" ? this._sales(shown) : ""}
      ${this._config.show_history ? this._history(shown) : ""}
      ${this._compare(shown)}
    </div>`;
  }

  _nav(shown) {
    const t = this._t;
    const bills = this._bills();
    const idx = bills.findIndex((b) => b.period === shown.bill.period);
    const b = shown.bill;
    const last = new Date(b.end);
    last.setDate(last.getDate() - 1);
    const endIso = `${last.getFullYear()}-${String(last.getMonth() + 1).padStart(2, "0")}-${String(last.getDate()).padStart(2, "0")}`;
    const label = `<b>${this._short(b.start)} – ${this._short(endIso)}.${endIso.slice(0, 4)}</b>${shown.current ? ` · ${esc(t.current)}` : ""}`;
    return `<div class="nav">
      <button class="icon-btn" data-nav="-1" ${idx <= 0 ? "disabled" : ""} aria-label="${esc(t.prev)}">${ICONS.left}</button>
      <div class="label">${label}</div>
      <button class="icon-btn" data-nav="1" ${idx < 0 || idx >= bills.length - 1 ? "disabled" : ""} aria-label="${esc(t.next)}">${ICONS.right}</button>
    </div>`;
  }

  _hero(shown) {
    const t = this._t;
    const b = shown.bill;
    let label;
    let sub = "";
    let progress = "";
    let range = "";
    let seg = "";
    if (shown.current && shown.soFar) {
      const hasForecast = !!this._data.forecast;
      if (hasForecast) {
        seg = `<div class="seg" role="group">
          <button data-view="forecast" aria-pressed="${this._view === "forecast"}">${esc(t.tab_forecast)}</button>
          <button data-view="so_far" aria-pressed="${this._view !== "forecast"}">${esc(t.tab_so_far)}</button>
        </div>`;
      }
      label = shown.forecast ? t.forecast : t.so_far;
      const days = this._periodDays(b);
      const elapsed = this._elapsedDays(b);
      const parts = [t.day_of(Math.min(days, elapsed + 1), days)];
      if (shown.forecast) parts.unshift(`${t.so_far_short} ${this._money(shown.soFar.to_pay)}`);
      sub = parts.join(" · ");
      if (shown.forecast && b.to_pay_low != null && b.to_pay_high - b.to_pay_low >= 0.5) {
        range = `<div class="range" title="${esc(t.range_hint)}">${esc(t.range(this._money(b.to_pay_low), this._money(b.to_pay_high)))}</div>`;
      }
      if (shown.forecast && b.estimated_imp_kwh > 0.05) {
        const kwh = this._kwh(b.estimated_imp_kwh);
        let note = b.forecast_method === "profile" ? t.estimate_profile(kwh, b.profile_days) : t.estimate_linear(kwh);
        if (b.pv_forecast_kwh > 0.05) note += ` · ${t.pv_note(this._kwh(b.pv_forecast_kwh), t.days_word(Math.max(1, Math.round(b.pv_forecast_hours / 24))))}`;
        progress += `<div class="note">${esc(note)}</div>`;
      }
      progress = `<div class="progress"><div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="${days}" aria-valuenow="${elapsed}"><span style="width:${Math.min(100, (elapsed / days) * 100).toFixed(1)}%"></span></div></div>` + progress;
    } else {
      label = t.closed;
      sub = b.label || "";
    }
    const [int, frac] = this._num(b.to_pay, 2).split(/([,.]\d+)$/).filter(Boolean).concat([""]);
    return `<div class="hero glass">
      ${seg}
      <div class="k">${esc(label)}</div>
      <div class="amount">${esc(int)}<span style="font-size:.6em">${esc(frac)}</span><span class="cur">zł</span></div>
      ${range}
      <div class="sub">${esc(sub)}</div>
      ${progress}
    </div>`;
  }

  _periodDays(b) {
    return Math.round((new Date(b.end) - new Date(b.start)) / 86400000);
  }

  _elapsedDays(b) {
    const now = new Date();
    const start = new Date(b.start + "T00:00:00");
    return Math.max(0, Math.min(this._periodDays(b), Math.floor((now - start) / 86400000)));
  }

  _tiles(shown, scheme) {
    const t = this._t;
    const b = shown.bill;
    const usage = `<div class="tile glass">
      <div class="k">${esc(t.usage)}</div>
      <div class="v">${this._num(b.imp_kwh, b.imp_kwh >= 100 ? 0 : 1)}<small>kWh</small></div>
      <div class="s">${scheme !== "none" ? esc(t.exported(this._kwh(b.exp_kwh))) : "&nbsp;"}</div>
    </div>`;

    let profit = "";
    if (scheme !== "none") {
      const bal = b.balance || 0;
      const good = bal >= 0;
      const detail = scheme === "net_metering" ? t.offset_value(this._money(b.offset_value)) : t.export_value(this._money(b.export_value));
      profit = `<div class="tile glass profit" title="${esc(t.balance_hint)}">
        <div class="k">${esc(t.balance)}</div>
        <div class="v">${this._money(bal, true)}</div>
        <div class="s">${esc(detail)}</div>
        <span class="status ${good ? "good" : "bad"}">${good ? ICONS.up : ICONS.down}${esc(good ? t.profit : t.loss)}</span>
      </div>`;
    }

    let third;
    if (scheme === "net_billing") {
      third = `<div class="tile glass wide">
        <div class="k">${esc(t.deposit)}</div>
        <div class="v">${this._money(b.carry_balance)}</div>
        <div class="s">${esc(t.deposit_used(this._money(b.deposit_used)))}</div>
      </div>`;
    } else if (scheme === "net_metering") {
      third = `<div class="tile glass wide">
        <div class="k">${esc(t.bank)}</div>
        <div class="v">${this._num(b.carry_balance, 1)}<small>kWh</small></div>
        <div class="s">${esc(t.deposit_added(this._kwh(b.bank_added_kwh)))}</div>
      </div>`;
    } else {
      const avg = b.imp_kwh ? (b.energy + b.distribution) / b.imp_kwh : 0;
      third = `<div class="tile glass wide">
        <div class="k">${esc(t.avg_price)}</div>
        <div class="v">${this._num(avg, 2)}<small>zł/kWh</small></div>
        <div class="s">&nbsp;</div>
      </div>`;
    }
    return `<div class="tiles">${usage}${profit}${third}</div>`;
  }

  _palette() {
    return SERIES[this._dark ? "dark" : "light"];
  }

  _breakdown(shown, scheme) {
    const t = this._t;
    const b = shown.bill;
    const pal = this._palette();
    const parts = [
      { n: t.energy, v: b.energy, c: pal[0] },
      { n: t.distribution, v: b.distribution, c: pal[1] },
      { n: t.fixed, v: b.fixed, c: pal[2] },
    ];
    const gross = parts.reduce((s, p) => s + p.v, 0) || 1;
    const segs = parts
      .filter((p) => p.v > 0)
      .map((p) => `<div style="flex:${p.v};background:${p.c}" data-tip="${esc(`<b>${p.n}</b><br>${this._money(p.v)} · ${this._num((p.v / gross) * 100, 0)}%`)}"></div>`)
      .join("");
    const rows = parts
      .map((p) => `<div class="row"><span class="sw" style="background:${p.c}"></span><span class="n">${esc(p.n)}</span><span class="pct">${this._num((p.v / gross) * 100, 0)}%</span><span class="val">${this._money(p.v)}</span></div>`)
      .join("");
    let minus = "";
    const covered = scheme === "net_billing" ? b.deposit_used : scheme === "net_metering" ? b.offset_value : 0;
    if (covered > 0.004) {
      const label = scheme === "net_billing" ? t.deposit_minus : t.offset_minus;
      minus = `<div class="row minus"><span class="sw hollow"></span><span class="n">${esc(label)}</span><span class="pct"></span><span class="val">−${this._money(covered)}</span></div>`;
    }
    return `<div class="section glass">
      <h3>${esc(t.breakdown)}</h3>
      <div class="stack" role="img" aria-label="${esc(t.breakdown)}">${segs}</div>
      <div class="legend">${rows}${minus}
        <div class="row total"><span class="sw" style="visibility:hidden"></span><span class="n">${esc(t.to_pay)}</span><span class="pct"></span><span class="val">${this._money(b.to_pay)}</span></div>
      </div>
    </div>`;
  }

  _zones(shown) {
    const t = this._t;
    const b = shown.bill;
    const byZone = b.imp_by_zone || {};
    const order = (this._data.zones || []).filter((z) => byZone[z] > 0);
    Object.keys(byZone).forEach((z) => order.includes(z) || !(byZone[z] > 0) || order.push(z));
    if (order.length < 2) return "";
    const pal = this._palette();
    const allZones = this._data.zones || order;
    // Color follows the zone (its position in the configuration), not its rank.
    const color = (z) => pal[Math.max(0, allZones.indexOf(z)) % pal.length];
    const total = order.reduce((s, z) => s + byZone[z], 0) || 1;
    const segs = order
      .filter((z) => byZone[z] > 0)
      .map((z) => `<div style="flex:${byZone[z]};background:${color(z)}" data-tip="${esc(`<b>${esc(z)}</b><br>${this._kwh(byZone[z])} · ${this._num((byZone[z] / total) * 100, 0)}%`)}"></div>`)
      .join("");
    const rows = order
      .map((z) => `<div class="row"><span class="sw" style="background:${color(z)}"></span><span class="n">${esc(z)}</span><span class="pct">${this._num((byZone[z] / total) * 100, 0)}%</span><span class="val">${this._kwh(byZone[z])}</span></div>`)
      .join("");
    return `<div class="section glass">
      <h3>${esc(t.zones)}<span>${this._kwh(total)}</span></h3>
      <div class="stack" role="img" aria-label="${esc(t.zones)}">${segs}</div>
      <div class="legend">${rows}</div>
    </div>`;
  }

  _sales(shown) {
    const t = this._t;
    // Sales are measured, so the current period always shows "so far".
    const b = shown.soFar || shown.bill;
    if (b.sale_avg_price == null || !(b.sale_kwh > 0)) return "";
    const pal = this._palette();
    const avg = b.rce_avg_price;
    const top = Math.max(b.sale_avg_price, avg || 0) || 1;
    const bar = (name, value, color) => `<div class="r">
        <span class="n">${esc(name)}</span><span class="val">${this._num(value, 2)} zł/kWh</span>
        <div class="track"><span style="width:${Math.max(0, (value / top) * 100).toFixed(1)}%;background:${color}"></span></div>
      </div>`;
    let rows = bar(t.sale_avg, b.sale_avg_price, pal[0]);
    if (avg != null) rows += bar(t.rce_avg, avg, this._dark ? "#7a7f8c" : "#9aa0ab");
    let status = "";
    if (avg != null && Math.abs(b.sale_bonus) >= 0.01) {
      const good = b.sale_bonus >= 0;
      const v = this._money(Math.abs(b.sale_bonus));
      status = `<span class="status ${good ? "good" : "bad"}">${good ? ICONS.up : ICONS.down}${esc(good ? t.sale_gain(v) : t.sale_loss(v))}</span>`;
    }
    let best = "";
    if ((b.best_sales || []).length) {
      const fmt = (iso) => {
        const d = new Date(iso);
        const p = (n) => String(n).padStart(2, "0");
        const h = d.getHours();
        return `${p(d.getDate())}.${p(d.getMonth() + 1)} ${p(h)}:00–${p((h + 1) % 24)}:00`;
      };
      best = `<div class="best"><h4>${esc(t.best_hours)}</h4>${b.best_sales
        .map((x) => `<div class="row"><span class="n">${esc(fmt(x.start))}</span><span class="pct">${this._kwh(x.kwh)} × ${this._num(x.price, 2)}</span><span class="val">${this._money(x.value)}</span></div>`)
        .join("")}</div>`;
    }
    return `<div class="section glass" title="${esc(t.sales_hint)}">
      <h3>${esc(t.sales)}<span>${esc(t.sold(this._kwh(b.sale_kwh)))}</span></h3>
      <div class="cmp">${rows}</div>
      ${status}
      ${best}
    </div>`;
  }

  _history(shown) {
    const t = this._t;
    const bills = this._bills().slice(-Math.max(2, Number(this._config.history_count) || 12));
    if (bills.length < 2) return "";
    const forecast = this._data.forecast;
    const values = bills.map((b) => (!b.complete && forecast ? forecast.to_pay : b.to_pay));
    const max = Math.max(...values, 1);
    const nice = this._niceMax(max);
    const W = 320;
    const H = 132;
    const top = 8;
    const bottom = 22;
    const left = 0;
    const gutter = 44;
    const plotW = W - gutter;
    const plotH = H - top - bottom;
    const n = bills.length;
    const slot = (plotW - left) / n;
    const bw = Math.min(30, slot * 0.62);
    const pal = this._palette();
    const accent = pal[0];
    const y = (v) => top + plotH - (Math.max(0, v) / nice) * plotH;
    const grid = [0.5, 1]
      .map((f) => `<line class="gridline" x1="0" x2="${plotW}" y1="${y(nice * f)}" y2="${y(nice * f)}"/><text class="tick" x="${W}" y="${y(nice * f) + 3.5}" text-anchor="end">${this._num(nice * f, 0)} zł</text>`)
      .join("");
    const cols = bills
      .map((b, i) => {
        const v = values[i];
        const x = left + slot * i + (slot - bw) / 2;
        const yy = y(v);
        const h = Math.max(2, top + plotH - yy);
        const isForecast = !b.complete && forecast;
        const sel = b.period === shown.bill.period;
        const r = Math.min(4, bw / 2);
        // Rounded data-end, square at the baseline.
        const path = `M${x},${top + plotH} V${yy + r} Q${x},${yy} ${x + r},${yy} H${x + bw - r} Q${x + bw},${yy} ${x + bw},${yy + r} V${top + plotH} Z`;
        const fill = isForecast ? "url(#eb-hatch)" : accent;
        const stroke = isForecast ? `stroke="${accent}" stroke-width="1.5" stroke-dasharray="3 2"` : "";
        const profitDot = b.balance > 0.004
          ? `<circle class="dot" cx="${x + bw / 2}" cy="${yy - 7}" r="3.5" fill="#0aac23" stroke="var(--eb-glass-strong)"/>`
          : "";
        const tipRows = [
          [t.to_pay + (isForecast ? ` (${t.forecast_bar})` : ""), this._money(v)],
          [t.usage, this._kwh(isForecast ? forecast.imp_kwh : b.imp_kwh)],
        ];
        if (this._data.scheme !== "none") tipRows.push([b.balance >= 0 ? t.profit : t.loss, this._money(isForecast ? forecast.balance : b.balance, true)]);
        const tip = `<b>${esc(b.label)}</b>` + tipRows.map(([k, val]) => `<div class="tr"><span>${esc(k)}</span><span>${esc(val)}</span></div>`).join("");
        return `<g class="col ${sel ? "sel" : ""}" tabindex="0" role="button" data-period="${esc(b.period)}" data-tip="${esc(tip)}" aria-label="${esc(`${b.label}: ${this._money(v)}`)}">
          <rect class="hit" x="${left + slot * i}" y="0" width="${slot}" height="${H}"/>
          <path class="b" d="${path}" fill="${fill}" ${stroke} opacity="${sel || !shown.bill ? 1 : 0.55}"/>
          ${profitDot}
          <text class="tick xl" x="${x + bw / 2}" y="${H - 6}" text-anchor="middle">${esc(this._monthLabel(b))}</text>
        </g>`;
      })
      .join("");
    return `<div class="section glass">
      <h3>${esc(t.history)}</h3>
      <div class="chart">
        <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(`${t.history}. ${t.history_hint}`)}">
          <defs><pattern id="eb-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill="${accent}" opacity="0.18"/><line x1="0" y1="0" x2="0" y2="6" stroke="${accent}" stroke-width="2" opacity="0.6"/>
          </pattern></defs>
          ${grid}
          <line class="gridline" x1="0" x2="${plotW}" y1="${top + plotH}" y2="${top + plotH}"/>
          ${cols}
        </svg>
      </div>
      <div class="keys">
        ${forecast ? `<span><i class="k-fc" style="--c:${accent}"></i>${esc(t.forecast_bar)}</span>` : ""}
        ${this._data.scheme !== "none" ? `<span><i class="k-dot"></i>${esc(t.profit_dot)}</span>` : ""}
      </div>
    </div>`;
  }

  _niceMax(v) {
    const exp = Math.pow(10, Math.floor(Math.log10(v)));
    for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * exp >= v * 1.04) return m * exp;
    return 10 * exp;
  }

  _compare(shown) {
    const t = this._t;
    const cmp = (this._data.compare || {})[shown.bill.period];
    if (!cmp || !cmp.imp_kwh) return "";
    // Both summed over the same hours: a comparison source may lag (eLicznik).
    const b = shown.current ? shown.soFar || shown.bill : shown.bill;
    const mine = cmp.main_imp_kwh ?? b.imp_kwh;
    const diff = mine - cmp.imp_kwh;
    const pct = (mine / cmp.imp_kwh - 1) * 100;
    const sign = (v) => (v > 0 ? "+" : v < 0 ? "−" : "");
    let text = t.compare(`${sign(diff)}${this._kwh(Math.abs(diff))}`, `${sign(pct)}${this._num(Math.abs(pct), 1)}%`);
    if (cmp.until && new Date(cmp.until) < new Date(b.end + "T00:00:00")) {
      const u = new Date(cmp.until);
      const p = (n) => String(n).padStart(2, "0");
      text += ` · ${t.compare_until(`${p(u.getDate())}.${p(u.getMonth() + 1)} ${p(u.getHours())}:00`)}`;
    }
    return `<div class="foot">${esc(text)}</div>`;
  }

  /* -- interaction ------------------------------------------------------- */

  _wire() {
    const root = this.shadowRoot;
    root.querySelectorAll("[data-reading]").forEach((el) => el.addEventListener("click", () => this._openReading()));
    const dlg = root.querySelector("dialog");
    // A click on the backdrop (the dialog element itself) closes it.
    dlg?.addEventListener("click", (ev) => ev.target === dlg && dlg.close());
    root.querySelectorAll("[data-view]").forEach((el) =>
      el.addEventListener("click", () => {
        this._view = el.dataset.view;
        this._render();
      })
    );
    root.querySelectorAll("[data-nav]").forEach((el) =>
      el.addEventListener("click", () => {
        const bills = this._bills();
        const shown = this._shown();
        const idx = bills.findIndex((b) => b.period === shown.bill.period) + Number(el.dataset.nav);
        if (idx >= 0 && idx < bills.length) this._select(bills[idx].period);
      })
    );
    root.querySelectorAll(".col").forEach((el) => {
      el.addEventListener("click", () => this._select(el.dataset.period));
      el.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          this._select(el.dataset.period);
        }
      });
    });
    const tip = root.querySelector(".tip");
    const card = root.querySelector("ha-card");
    if (!tip || !card) return;
    const show = (el, x, y) => {
      tip.innerHTML = el.dataset.tip;
      tip.classList.add("on");
      const box = card.getBoundingClientRect();
      const tw = tip.offsetWidth;
      const th = tip.offsetHeight;
      let left = x - box.left - tw / 2;
      left = Math.max(8, Math.min(box.width - tw - 8, left));
      let top = y - box.top - th - 12;
      if (top < 8) top = y - box.top + 16;
      tip.style.left = `${left}px`;
      tip.style.top = `${top}px`;
    };
    const hide = () => tip.classList.remove("on");
    root.querySelectorAll("[data-tip]").forEach((el) => {
      el.addEventListener("pointermove", (ev) => show(el, ev.clientX, ev.clientY));
      el.addEventListener("pointerleave", hide);
      el.addEventListener("focus", () => {
        const r = el.getBoundingClientRect();
        show(el, r.left + r.width / 2, r.top);
      });
      el.addEventListener("blur", hide);
    });
  }

  /* -- meter reading dialog -------------------------------------------- */

  _today() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  }

  _fmtDate(iso) {
    const [y, m, d] = iso.split("-");
    return `${d}.${m}.${y}`;
  }

  _openReading() {
    const dlg = this.shadowRoot.querySelector("dialog");
    if (!dlg) return;
    this._dialogValue = this._dialogValue || this._today();
    this._dialogError = "";
    this._fillDialog();
    this._dialogOpen = true;
    dlg.showModal();
    dlg.querySelector("input")?.focus();
    dlg.addEventListener("close", () => this._closed(), { once: true });
  }

  _closed() {
    this._dialogOpen = false;
    this._dialogValue = null;
    if (this._pendingRender) {
      this._pendingRender = false;
      this._render();
    }
  }

  _fillDialog() {
    const t = this._t;
    const dlg = this.shadowRoot.querySelector("dialog");
    const readings = ((this._data && this._data.readings) || []).slice().sort().reverse();
    const value = this._dialogValue || this._today();
    const list = readings.length
      ? `<ul>${readings
          .map((d) => `<li><span>${esc(this._fmtDate(d))}</span><button class="icon-btn" data-remove="${esc(d)}" aria-label="${esc(t.reading_remove(this._fmtDate(d)))}">${ICONS.trash}</button></li>`)
          .join("")}</ul>`
      : `<div class="none">${esc(t.reading_none)}</div>`;
    dlg.innerHTML = `
      <form method="dialog" class="dlg">
        <div class="orbs" aria-hidden="true"><div class="orb o1"></div><div class="orb o2"></div></div>
        <div class="dlg-head">
          <div class="logo" aria-hidden="true">${ICONS.calendar}</div>
          <h2 id="eb-dlg-title">${esc(t.reading_title)}</h2>
          <button type="button" class="icon-btn" data-close aria-label="${esc(t.close)}">${ICONS.close}</button>
        </div>
        <p>${esc(t.reading_desc)}</p>
        <div class="field">
          <label for="eb-reading-date">${esc(t.reading_date)}</label>
          <input id="eb-reading-date" type="date" required value="${esc(value)}">
          <div class="preview">${value ? esc(t.reading_preview(this._fmtDate(value))) : ""}</div>
        </div>
        <div class="err" role="alert">${esc(this._dialogError || "")}</div>
        <div class="saved"><h4>${esc(t.reading_saved)}</h4>${list}</div>
        <div class="actions">
          <button type="button" class="btn" data-close>${esc(t.cancel)}</button>
          <button type="submit" class="btn primary" value="save">${esc(t.save)}</button>
        </div>
      </form>`;
    const input = dlg.querySelector("input");
    input.addEventListener("input", () => {
      this._dialogValue = input.value;
      dlg.querySelector(".preview").textContent = input.value ? t.reading_preview(this._fmtDate(input.value)) : "";
    });
    dlg.querySelectorAll("[data-close]").forEach((el) => el.addEventListener("click", () => dlg.close()));
    dlg.querySelector("form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      this._saveReading(input.value);
    });
    dlg.querySelectorAll("[data-remove]").forEach((el) => el.addEventListener("click", () => this._removeReading(el.dataset.remove)));
  }

  async _callReading(service, date) {
    const entity = this._entityId();
    const entryId = entity && this._hass.states[entity]?.attributes.entry_id;
    await this._hass.callService("energy_bill", service, entryId ? { date, config_entry_id: entryId } : { date });
    await this._fetch();
  }

  async _saveReading(date) {
    const t = this._t;
    if (!date) return;
    if (((this._data && this._data.readings) || []).includes(date)) {
      this._dialogError = t.reading_exists;
      this._fillDialog();
      return;
    }
    const dlg = this.shadowRoot.querySelector("dialog");
    dlg.querySelectorAll("button").forEach((b) => (b.disabled = true));
    try {
      await this._callReading("add_reading", date);
      this._selected = null;
      dlg.close();
    } catch (err) {
      this._dialogError = err && err.message ? err.message : String(err);
      this._fillDialog();
    }
  }

  async _removeReading(date) {
    const dlg = this.shadowRoot.querySelector("dialog");
    dlg.querySelectorAll("button").forEach((b) => (b.disabled = true));
    try {
      await this._callReading("remove_reading", date);
      this._dialogError = "";
    } catch (err) {
      this._dialogError = err && err.message ? err.message : String(err);
    }
    this._selected = null;
    this._fillDialog();
  }

  _select(period) {
    const cur = this._current();
    this._selected = cur && cur.period === period ? null : period;
    this._render();
    const focus = this.shadowRoot.querySelector(`.col[data-period="${CSS.escape(period)}"]`);
    if (focus && document.activeElement === this) focus.focus();
  }
}

class EnergyBillCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._form) this._form.hass = hass;
    else this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => ({
        entity: "Sensor „Prognoza rachunku”",
        title: "Tytuł",
        history_count: "Liczba okresów w historii",
        show_breakdown: "Pokaż rozbicie rachunku",
        show_zones: "Pokaż strefy",
        show_sales: "Pokaż sprzedaż na RCE",
        show_history: "Pokaż historię",
      })[s.name] || s.name;
      this._form.addEventListener("value-changed", (ev) => {
        this._config = ev.detail.value;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = [
      { name: "entity", selector: { entity: { domain: "sensor", integration: "energy_bill" } } },
      { name: "title", selector: { text: {} } },
      { name: "history_count", selector: { number: { min: 2, max: 24, mode: "slider" } } },
      {
        type: "grid",
        name: "",
        schema: [
          { name: "show_breakdown", selector: { boolean: {} } },
          { name: "show_zones", selector: { boolean: {} } },
          { name: "show_sales", selector: { boolean: {} } },
          { name: "show_history", selector: { boolean: {} } },
        ],
      },
    ];
    this._form.data = { history_count: 12, show_breakdown: true, show_zones: true, show_sales: true, show_history: true, ...this._config };
  }
}

/*
 * Mini card: one tile-sized row with the forecast and the bill so far. Reads
 * the forecast sensor's state and attributes only (no service call) and takes
 * its look from the dashboard theme, so it sits among ordinary tiles.
 */
const MINI_I18N = {
  pl: { name: "Rachunek za prąd", now: "teraz", so_far: "dotychczas", none: "brak danych", day: (d, n) => `dzień ${d} z ${n}`, likely: "prawdopodobnie", close: "Zamknij" },
  en: { name: "Electricity bill", now: "now", so_far: "so far", none: "no data", day: (d, n) => `day ${d} of ${n}`, likely: "likely", close: "Close" },
};

const MINI_STYLE = `
  :host { display: block; height: 100%; }
  ha-card {
    height: 100%; min-height: 56px; box-sizing: border-box; padding: 0 12px;
    display: flex; align-items: center; gap: 10px; cursor: pointer;
  }
  ha-card:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
  .ic {
    width: 36px; height: 36px; border-radius: 50%; flex: none; display: grid; place-items: center;
    color: var(--eb-mini-color, var(--amber-color, #ffc107));
    background: color-mix(in srgb, var(--eb-mini-color, var(--amber-color, #ffc107)) 20%, transparent);
  }
  .ic ha-icon { --mdc-icon-size: 22px; }
  .txt { min-width: 0; flex: 1; line-height: 1.3; }
  .name, .sub { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .name { font-size: 14px; font-weight: 500; color: var(--primary-text-color); letter-spacing: .1px; }
  .sub { font-size: 12px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .sub b { font-weight: 600; color: var(--primary-text-color); }

  /* details: two tile rows, full width */
  ha-card.details { flex-direction: column; align-items: stretch; justify-content: center; gap: 8px; padding: 10px 14px; min-height: 120px; }
  .top { display: flex; align-items: center; gap: 10px; min-width: 0; }
  .amt { text-align: right; flex: none; line-height: 1.15; }
  .amt .v { font-size: 26px; font-weight: 650; color: var(--primary-text-color); font-variant-numeric: tabular-nums; letter-spacing: -.01em; white-space: nowrap; }
  .amt .r { font-size: 11.5px; color: var(--secondary-text-color); white-space: nowrap; }
  .bar { height: 4px; border-radius: 999px; background: color-mix(in srgb, var(--primary-text-color) 12%, transparent); overflow: hidden; }
  .bar > span { display: block; height: 100%; border-radius: 999px; background: var(--eb-mini-color, var(--amber-color, #ffc107)); }
  .facts { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .facts b { font-weight: 600; color: var(--primary-text-color); }

  /* popup with the full card */
  dialog.eb-pop {
    padding: 0; border: 0; background: transparent; color: inherit; overflow: visible;
    width: min(520px, calc(100vw - 16px)); max-width: none; max-height: calc(100vh - 16px);
  }
  dialog.eb-pop::backdrop { background: rgba(4, 10, 20, .6); backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px); }
  dialog.eb-pop[open] { animation: eb-pop .16s ease-out; }
  @keyframes eb-pop { from { opacity: 0; transform: translateY(10px) scale(.98); } }
  @media (prefers-reduced-motion: reduce) { dialog.eb-pop[open] { animation: none; } }
  .pop-head { display: flex; justify-content: flex-end; margin-bottom: 8px; }
  .pop-x {
    width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center; cursor: pointer; padding: 0;
    color: #fff; background: rgba(255, 255, 255, .14); border: 1px solid rgba(255, 255, 255, .25); font: inherit;
  }
  .pop-x:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .pop-x svg { width: 18px; height: 18px; }
  .pop-body { max-height: calc(100vh - 80px); overflow: auto; border-radius: var(--ha-card-border-radius, 20px); overscroll-behavior: contain; }
`;

class EnergyBillMiniCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._key = null;
  }

  static getStubConfig(hass) {
    return { entity: EnergyBillCard.findEntity(hass) || "" };
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", selector: { entity: { domain: "sensor", integration: "energy_bill" } } },
        { name: "name", selector: { text: {} } },
        { name: "icon", selector: { icon: {} } },
        { name: "details", selector: { boolean: {} } },
        { name: "popup", selector: { boolean: {} } },
      ],
      computeLabel: (s) =>
        ({
          entity: "Sensor „Prognoza rachunku”",
          name: "Nazwa",
          icon: "Ikona",
          details: "Więcej informacji (2 rzędy, pełna szerokość)",
          popup: "Kliknięcie otwiera pełną kartę (wyłączone: szczegóły encji)",
        })[s.name],
    };
  }

  setConfig(config) {
    this._config = { icon: "mdi:flash", popup: true, ...config };
    this._key = null;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._full) this._full.hass = hass;
    const id = this._entityId();
    const st = id && hass.states[id];
    const extra = this._config?.details ? ["grid_import", "tariff_zone", "buy_price"].map((k) => this._sibling(k)?.state).join("|") : "";
    const key = st ? `${st.state}|${st.last_updated}|${extra}|${hass.locale?.language}` : `none|${hass.locale?.language}`;
    if (key !== this._key) {
      this._key = key;
      this._render();
    }
  }

  getCardSize() {
    return this._config?.details ? 2 : 1;
  }

  getGridOptions() {
    return this._config?.details
      ? { columns: 12, rows: 2, min_columns: 6, min_rows: 2 }
      : { columns: 6, rows: 1, min_columns: 3, min_rows: 1 };
  }

  /* Another sensor of the same Energy Bill entry, by its translation key. */
  _sibling(key) {
    const ents = this._hass?.entities || {};
    const me = ents[this._entityId()];
    if (!me) return null;
    const hit = Object.values(ents).find(
      (e) => e.platform === "energy_bill" && e.translation_key === key && e.device_id === me.device_id,
    );
    return hit ? this._hass.states[hit.entity_id] : null;
  }

  _num(v, digits) {
    const lang = this._hass?.locale?.language || "pl";
    return new Intl.NumberFormat(lang, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(v);
  }

  _entityId() {
    return (this._config && this._config.entity) || EnergyBillCard.findEntity(this._hass);
  }

  _t() {
    const lang = (this._hass?.locale?.language || this._hass?.language || "pl").slice(0, 2);
    return MINI_I18N[lang] || MINI_I18N.en;
  }

  _money(v) {
    const lang = this._hass?.locale?.language || "pl";
    return `${new Intl.NumberFormat(lang, { maximumFractionDigits: 0 }).format(Math.round(v))} zł`;
  }

  _render() {
    if (!this._config) return;
    const t = this._t();
    const id = this._entityId();
    const st = id && this._hass ? this._hass.states[id] : null;
    const forecast = st ? parseFloat(st.state) : NaN;
    const soFar = st?.attributes?.so_far?.to_pay;
    let sub;
    if (Number.isFinite(forecast)) {
      sub = `<b>≈ ${esc(this._money(forecast))}</b>`;
      if (typeof soFar === "number") sub += ` · ${esc(t.now)} ${esc(this._money(soFar))}`;
    } else {
      sub = esc(t.none);
    }
    const name = this._config.name || t.name;
    const a = st?.attributes || {};
    const hasRange = a.range_low != null && a.range_high - a.range_low >= 0.5;
    const range = hasRange ? ` (${this._money(a.range_low)}–${this._money(a.range_high)})` : "";
    const icon = `<div class="ic"><ha-icon icon="${esc(this._config.icon)}"></ha-icon></div>`;
    let body;
    if (this._config.details && Number.isFinite(forecast)) {
      const days = a.days_total || 0;
      const day = Math.min(days, (a.days_elapsed || 0) + 1);
      const short = (a.period || "").replace(/\.(\d{4})(?=–|$)/g, "");
      const meta = [short, days ? t.day(day, days) : ""].filter(Boolean).join(" · ");
      const facts = [];
      if (typeof soFar === "number") facts.push(`${esc(t.so_far)} <b>${esc(this._money(soFar))}</b>`);
      const imp = this._sibling("grid_import");
      if (imp && Number.isFinite(parseFloat(imp.state))) facts.push(`<b>${esc(this._num(parseFloat(imp.state), 0))}</b> kWh`);
      const zone = this._sibling("tariff_zone");
      const price = this._sibling("buy_price");
      if (zone && zone.state && zone.state !== "unknown") {
        let z = esc(zone.state);
        if (price && Number.isFinite(parseFloat(price.state))) z += ` <b>${esc(this._num(parseFloat(price.state), 2))}</b> zł/kWh`;
        facts.push(z);
      }
      const pct = days ? Math.min(100, ((a.days_elapsed || 0) / days) * 100) : 0;
      body = `
        <div class="top">
          ${icon}
          <div class="txt"><div class="name">${esc(name)}</div><div class="sub">${esc(meta)}</div></div>
          <div class="amt"><div class="v">≈ ${esc(this._money(forecast))}</div>${hasRange ? `<div class="r">${esc(t.likely)} ${esc(this._num(Math.round(a.range_low), 0))}–${esc(this._money(a.range_high))}</div>` : ""}</div>
        </div>
        <div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="${days}" aria-valuenow="${a.days_elapsed || 0}"><span style="width:${pct.toFixed(1)}%"></span></div>
        <div class="facts">${facts.map((f) => `<span>${f}</span>`).join("")}</div>`;
    } else {
      body = `${icon}<div class="txt"><div class="name">${esc(name)}</div><div class="sub">${sub}</div></div>`;
    }
    // The ha-card is created once and only its content changes: card-mod adds
    // its styles next to it in the shadow root, and they must survive updates.
    if (!this._card) {
      this.shadowRoot.innerHTML = `<style>${MINI_STYLE}</style><ha-card tabindex="0" role="button"></ha-card>
        <dialog class="eb-pop"><div class="pop-head"><button class="pop-x" type="button">${ICONS.close}</button></div><div class="pop-body"></div></dialog>`;
      this._card = this.shadowRoot.querySelector("ha-card");
      const dlg = this.shadowRoot.querySelector("dialog");
      dlg.querySelector(".pop-x").addEventListener("click", () => dlg.close());
      // A click on the backdrop lands on the dialog itself.
      dlg.addEventListener("click", (ev) => ev.target === dlg && dlg.close());
      dlg.addEventListener("close", () => {
        // Drop the full card so it stops rendering and fetching while closed.
        dlg.querySelector(".pop-body").replaceChildren();
        this._full = null;
      });
      const open = () => {
        const target = this._entityId();
        if (!target) return;
        if (this._config.popup === false) {
          this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: target }, bubbles: true, composed: true }));
          return;
        }
        const full = document.createElement("energy-bill-card");
        full.setConfig({ ...(this._config.popup_card || {}), entity: target });
        full.hass = this._hass;
        dlg.querySelector(".pop-body").replaceChildren(full);
        this._full = full;
        dlg.querySelector(".pop-x").setAttribute("aria-label", this._t().close);
        dlg.showModal();
      };
      this._card.addEventListener("click", open);
      this._card.addEventListener("keydown", (ev) => (ev.key === "Enter" || ev.key === " ") && (ev.preventDefault(), open()));
    }
    this._card.classList.toggle("details", !!this._config.details);
    this._card.title = name + range;
    this._card.innerHTML = body;
  }
}

if (!customElements.get("energy-bill-card")) {
  customElements.define("energy-bill-card", EnergyBillCard);
  customElements.define("energy-bill-card-editor", EnergyBillCardEditor);
  customElements.define("energy-bill-mini-card", EnergyBillMiniCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "energy-bill-card",
    name: "Energy Bill",
    description: "Rachunek za prąd w okresie rozliczeniowym: prognoza, zużycie, zysk, historia.",
    preview: true,
    documentationURL: "https://github.com/gratak/ha-energy-bill",
  });
  window.customCards.push({
    type: "energy-bill-mini-card",
    name: "Energy Bill mini",
    description: "Kwota rachunku w jednym wierszu: prognoza i ile dotychczas.",
    preview: true,
    documentationURL: "https://github.com/gratak/ha-energy-bill",
  });
  console.info(`%c ENERGY-BILL-CARD %c ${CARD_VERSION} `, "color:#fff;background:#257de0;border-radius:3px 0 0 3px", "color:#257de0;background:#eef4fd;border-radius:0 3px 3px 0");
}
